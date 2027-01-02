"""LineGuard FastAPI inference, diagnostics, thermodynamics, optimization, and AIOps API."""
import json
from functools import lru_cache
from time import perf_counter
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from .aiops import compute_drift_summary
from .calibration import check_bias, replay_widths, route_history, width_from_history
from .data import HORIZON, OUT, REPORT, TARGET, WINDOW
from .diagnostics import correlate_incident, subsystem_status
from .economics import Scenario, compare
from .forecast import predict
from .monitor import assess, quality_check
from .optimization import Allocation, PlantOptimization, allocate, optimize_plant
from .physics import (
    direct_efficiency,
    excess_air_percent,
    indirect_dry_flue_loss_percent,
    steam_properties,
)
from .security import assess_security
from .telemetry import router as telemetry_router
from .twin import simulate_process_response

app = FastAPI(title="LineGuard", version="2.0")
app.include_router(telemetry_router)
latency = Histogram("lineguard_request_seconds", "Request duration", ["route"])
requests = Counter("lineguard_responses", "Completed requests", ["status"])


@app.middleware("http")
async def metrics(request: Request, call_next):
    start = perf_counter()
    try:
        result = await call_next(request)
    except Exception:
        requests.labels("500").inc()
        raise
    route = request.scope.get("route")
    latency.labels(getattr(route, "path", "unmatched")).observe(perf_counter() - start)
    requests.labels(str(result.status_code)).inc()
    return result


def active():
    try:
        return (OUT / "current").read_text().strip()
    except FileNotFoundError:
        raise HTTPException(503, "Run python -m lineguard.train")


@lru_cache(maxsize=2)
def bundle(version):
    return json.loads((OUT / version / "model.json").read_text())


@lru_cache(maxsize=2)
def replay(version):
    return pd.read_parquet(OUT / version / "replay.parquet")


class BiasRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperature_c: list[FiniteFloat] = Field(min_length=60, max_length=120)
    reference_c: list[FiniteFloat] | None = Field(
        default=None, min_length=60, max_length=60
    )
    tolerance_c: FiniteFloat = Field(default=0.5, gt=0)


class EquipmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: Literal["D01_to_D06_60s", "D01_to_D02_600s", "D04_boiler1_to_boiler2_60s"]
    sample_seconds: int = Field(gt=0)
    prior_readings: list[FiniteFloat] | None = Field(
        default=None,
        min_length=1,
        max_length=720 + HORIZON - 1,
        description="Optional samples directly before readings, enables online comparison",
    )
    readings: list[FiniteFloat] = Field(min_length=WINDOW, max_length=WINDOW)


class History(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: Literal["zhejiang-boiler-01"] = "zhejiang-boiler-01"
    replay_offset: int | None = Field(default=None, ge=WINDOW - 1)
    prior_temperature_c: list[FiniteFloat] | None = Field(
        default=None,
        min_length=HORIZON,
        max_length=86400 - WINDOW,
        description="Contiguous 5-second readings immediately before the 24 forecast inputs",
    )
    temperature_c: list[FiniteFloat] = Field(min_length=WINDOW, max_length=WINDOW)


class Reading(BaseModel):
    sensors: dict[str, FiniteFloat | None]


class Efficiency(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    steam_tph: float = Field(gt=0)
    enthalpy_rise_kj_kg: float | None = Field(default=None, gt=0)
    steam_temp_c: float | None = Field(default=None, gt=100, le=700)
    steam_pressure_mpa: float | None = Field(default=None, gt=0.1, le=30)
    feedwater_temp_c: float | None = Field(default=None, gt=0, le=350)
    feedwater_pressure_mpa: float | None = Field(default=None, gt=0.1, le=35)
    fuel_kg_h: float = Field(gt=0)
    fuel_lhv_mj_kg: float = Field(gt=0)
    flue_gas_temp_c: float | None = Field(default=None, gt=20, le=600)
    flue_o2_pct: float | None = Field(default=None, ge=0, le=20.5)
    ambient_temp_c: float = Field(default=25.0, ge=-20, le=60)


class TwinInput(BaseModel):
    inputs: dict[str, FiniteFloat]


@app.get("/health")
def health():
    version = active()
    bundle(version)
    return {"status": "ready", "version": version}


@app.get("/metrics")
def prometheus():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/models")
def models():
    m = bundle(active())
    return {
        "version": m["version"],
        "training_source": m.get("training_source"),
        "sensors": m["monitor"]["tags"],
        **m["evaluation"],
    }


@lru_cache(maxsize=2)
def calibrated_widths(version):
    frame = replay(version)
    return replay_widths(
        frame[TARGET], frame["forecast_c"], bundle(version)["forecast"]["interval90"]
    )


@app.post("/predict/forecast")
def forecast(history: History):
    version = active()
    m = bundle(version)["forecast"]
    width = m["interval90"]
    method = "fixed validation"
    i = history.replay_offset
    if history.prior_temperature_c is not None:
        if i is not None:
            raise HTTPException(
                422, "Supply prior temperatures or a replay offset, never both"
            )
        width = width_from_history(
            m, history.prior_temperature_c + history.temperature_c
        )
        method = "adaptive history"
    elif i is not None:
        df = replay(version)
        if i >= len(df) or not np.allclose(
            df[TARGET].iloc[i - WINDOW + 1 : i + 1],
            history.temperature_c,
            rtol=0,
            atol=1e-7,
        ):
            raise HTTPException(
                422, "Replay origin and submitted temperatures do not agree"
            )
        width = float(calibrated_widths(version)[i])
        method = "adaptive replay"
    result = float(predict(m, history.temperature_c)[0])
    return {
        "temperature_c": result,
        "horizon_s": 60,
        "model": m["method"],
        "interval_method": method,
        "validation_interval90_c": [result - m["interval90"], result + m["interval90"]],
        "prediction_interval90_c": [result - width, result + width],
    }


@app.post("/predict/equipment")
def predict_equipment(req: EquipmentRequest):
    try:
        profiles = json.loads(
            (OUT / "equipment_profiles.json").read_text(encoding="utf-8")
        )
        spec = profiles[req.asset_id]
    except (FileNotFoundError, KeyError, json.JSONDecodeError) as exc:
        raise HTTPException(503, "Build validated equipment profiles first") from exc
    if req.sample_seconds != spec["sample_seconds"]:
        raise HTTPException(422, "Wrong sample spacing for this equipment profile")
    result = {
        "asset_id": req.asset_id,
        "units": spec["units"],
        "horizon_s": spec["horizon_s"],
        "method": spec["model"]["method"],
        "benchmark_only": True,
        "forecast": float(predict(spec["model"], req.readings)[0]),
    }
    if req.prior_readings is not None:
        if "source_model" not in spec:
            raise HTTPException(
                503, "Rebuild equipment profiles for the online comparison"
            )
        value, expert = route_history(
            spec["source_model"],
            req.prior_readings + req.readings,
            spec["horizon_s"] // req.sample_seconds,
        )
        result["online_comparison"] = {"method": expert, "forecast": value}
    return result


@app.post("/reliability/bias")
def sensor_bias(req: BiasRequest):
    m = bundle(active())["monitor"]
    step = m.get("quality_limits", {}).get("step_c")
    onset = check_bias(req.temperature_c, step)
    paired = (
        check_bias(req.temperature_c, step, req.reference_c, req.tolerance_c)
        if req.reference_c is not None
        else None
    )
    quality = quality_check(req.temperature_c[-60:], m)
    return {
        "onset": onset,
        "reference": paired,
        "input_status": quality["status"],
        "guidance_available": quality["guidance_available"]
        and not onset["detected"]
        and not (paired and paired["detected"]),
    }


@app.post("/predict/anomaly")
def anomaly(reading: Reading):
    try:
        model = bundle(active())["monitor"]
        result = assess(model, reading.sensors)
        if result["status"] in ("investigate", "within reference"):
            result.update(correlate_incident(result["evidence"], result["score"], result["threshold"]))
        return result
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@lru_cache(maxsize=1)
def fault_model():
    import joblib
    path = OUT / "fault.joblib"
    if not path.exists():
        raise HTTPException(503, "Run python -m lineguard.fault with LG-D03")
    return joblib.load(path)


@lru_cache(maxsize=1)
def multifault_model():
    import joblib
    path = OUT / "multifault.joblib"
    if not path.exists():
        raise HTTPException(503, "Run python -m lineguard.fault with LG-D03")
    return joblib.load(path)


@lru_cache(maxsize=1)
def severity_model():
    import joblib
    path = OUT / "severity.joblib"
    if not path.exists():
        raise HTTPException(503, "Run python -m lineguard.severity with LG-D04")
    return joblib.load(path)


@lru_cache(maxsize=1)
def security_model():
    path = OUT / "security.json"
    if not path.exists():
        raise HTTPException(503, "Run python -m lineguard.security with LG-D06")
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def twin_model():
    import joblib
    path = OUT / "twin.joblib"
    if not path.exists():
        raise HTTPException(503, "Run python -m lineguard.twin with LG-D02")
    return joblib.load(path)


@app.post("/predict/fault")
def fault(reading: Reading):
    tags, label, model = fault_model()
    values = reading.sensors
    if set(values) != set(tags) or any(v is None for v in values.values()):
        raise HTTPException(422, "Expected complete LG-D03 shipboard signals")
    score = float(model.predict_proba([[values[k] for k in tags]])[0, 1])
    return {"benchmark": "LG-D03 simulation", "label": label, "model_probability": score}


@app.post("/predict/multifault")
def multifault(reading: Reading):
    tags, fault_names, multi_clf, deg_reg = multifault_model()
    values = reading.sensors
    if set(values) != set(tags) or any(v is None for v in values.values()):
        raise HTTPException(422, "Expected complete LG-D03 shipboard signals")
    row = [[values[k] for k in tags]]
    probs = [float(p[0, 1]) if p.shape[1] > 1 else float(p[0, 0]) for p in multi_clf.predict_proba(row)]
    ranked = sorted(
        [{"fault": name, "probability": round(prob, 4)} for name, prob in zip(fault_names, probs)],
        key=lambda item: -item["probability"],
    )
    degradation = float(deg_reg.predict(row)[0])
    ent = [-p * np.log2(max(p, 1e-9)) - (1 - p) * np.log2(max(1 - p, 1e-9)) for p in probs]
    return {
        "benchmark": "LG-D03 multi-fault simulation",
        "top_faults": ranked[:5],
        "predicted_degradation_index": round(degradation, 4),
        "mean_binary_entropy": round(float(np.mean(ent)), 4),
    }


@app.post("/predict/severity")
def severity(reading: Reading):
    tags, clf, reg = severity_model()
    values = reading.sensors
    if set(values) != set(tags) or any(v is None for v in values.values()):
        raise HTTPException(422, "Expected complete 22 LG-D04 LBNL signals")
    row = [[values[k] for k in tags]]
    probs = clf.predict_proba(row)[0]
    best_idx = int(np.argmax(probs))
    return {
        "benchmark": "LG-D04 LBNL simulation",
        "predicted_fault_family": str(clf.classes_[best_idx]),
        "confidence": round(float(probs[best_idx]), 4),
        "estimated_severity": round(float(reg.predict(row)[0]), 3),
    }


@app.post("/predict/security")
def security(reading: Reading):
    values = reading.sensors
    if any(v is None for v in values.values()):
        raise HTTPException(422, "Expected non-null SLIDe signals")
    try:
        return assess_security(security_model(), {k: float(v) for k, v in values.items()})
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/calculate/efficiency")
def efficiency(reading: Efficiency):
    props = None
    if reading.enthalpy_rise_kj_kg is not None:
        dh = reading.enthalpy_rise_kj_kg
    elif reading.steam_temp_c is not None and reading.steam_pressure_mpa is not None and reading.feedwater_temp_c is not None:
        props = steam_properties(
            reading.steam_temp_c,
            reading.steam_pressure_mpa,
            reading.feedwater_temp_c,
            reading.feedwater_pressure_mpa,
        )
        dh = props["enthalpy_rise_kj_kg"]
    else:
        raise HTTPException(422, "Provide enthalpy_rise_kj_kg or steam_temp_c, steam_pressure_mpa, and feedwater_temp_c")

    value = direct_efficiency(reading.steam_tph, dh, reading.fuel_kg_h, reading.fuel_lhv_mj_kg)
    if value > 1:
        raise HTTPException(422, "Thermal output exceeds fuel input on the specified basis")
    out = {"efficiency_fraction": value, "enthalpy_rise_kj_kg": dh}
    if props is not None:
        out["thermodynamics"] = props
    if reading.flue_gas_temp_c is not None and reading.flue_o2_pct is not None:
        out["excess_air_pct"] = excess_air_percent(reading.flue_o2_pct)
        out["dry_flue_loss_pct"] = indirect_dry_flue_loss_percent(
            reading.flue_gas_temp_c, reading.ambient_temp_c, reading.flue_o2_pct
        )
    return out


@app.post("/simulate")
@app.post("/calculate/cost")
def simulate(scenario: Scenario):
    return compare(scenario)


@app.post("/simulate/twin")
def simulate_twin(payload: TwinInput):
    model = twin_model()
    if set(payload.inputs) != set(model["inputs"]):
        raise HTTPException(422, "Expected complete LG-D02 operating input fields")
    return simulate_process_response(model, payload.inputs)


@app.post("/optimize")
def alternatives(scenario: PlantOptimization | Allocation | Scenario):
    if isinstance(scenario, PlantOptimization):
        return optimize_plant(scenario)
    if isinstance(scenario, Allocation):
        return allocate(scenario)
    result = compare(scenario)
    return {
        **result,
        "lowest_assumed_fuel_cost": "alternative" if result["gross_savings_inr_year"] > 0 else "current",
        "feasibility": "Requires plant-specific constraints and engineering review",
    }


@app.get("/incidents")
def incidents():
    version = active()
    detected = json.loads((OUT / version / "incidents.json").read_text())
    history = replay(version)
    model = bundle(version)["monitor"]
    for event in detected:
        if "affected_subsystem" in event:
            continue
        interval = history.loc[event["started"]:event["ended"]]
        sample = interval.loc[interval["anomaly_score"].idxmax(), model["tags"]]
        evidence = assess(model, sample.to_dict())
        event["leading_tag"] = evidence["evidence"][0]["tag"]
        event["leading_residual_share"] = evidence["evidence"][0]["share"]
        event["review_priority"] = "high" if event["peak"] >= 2 * model["threshold"] else "standard"
        event.update(correlate_incident(evidence["evidence"], float(event["peak"]), float(model["threshold"])))
    return detected


@app.get("/subsystems")
def subsystems(offset: int = 0):
    version = active()
    df = replay(version)
    if not 0 <= offset < len(df):
        raise HTTPException(422, "Offset outside replay range")
    model = bundle(version)["monitor"]
    row = df.iloc[offset][model["tags"]].to_dict()
    from .monitor import residuals
    res = residuals(model, np.array([row[k] for k in model["tags"]]))[0]
    total = float(max(res.sum(), 1e-12))
    shares = {tag: float(val / total) for tag, val in zip(model["tags"], res)}
    score = float(res.mean())
    return {
        "anomaly_score": score,
        "threshold": model["threshold"],
        "subsystems": subsystem_status(shares, score > model["threshold"]),
    }


@app.get("/replay")
def history(offset: int = 0, count: int = 240):
    version = active()
    df = replay(version)
    if not 0 <= offset < len(df) or not 1 <= count <= 720:
        raise HTTPException(422, "Offset or count outside replay range")
    rows = df.iloc[offset:offset + count]
    trace = rows[[TARGET, "forecast_c", "anomaly_score"]].rename(columns={TARGET: "temperature_c"}).reset_index()
    return {
        "total": len(df),
        "trace": json.loads(trace.to_json(orient="records", date_format="iso")),
        "last_reading": rows.iloc[-1][bundle(version)["monitor"]["tags"]].to_dict(),
    }


@app.get("/reliability")
def reliability(offset: int = 0, scenario: str = "historical"):
    version = active()
    df = replay(version)
    if not 0 <= offset <= len(df) - 60:
        raise HTTPException(422, "A complete 60-sample window is required")
    values = df[TARGET].iloc[offset : offset + 60].to_numpy(copy=True)
    if scenario == "missing":
        values[-1] = np.nan
    elif scenario == "frozen":
        values[:] = values[0]
    elif scenario == "bias":
        values += np.linspace(0, 20, len(values))
    elif scenario == "offset":
        values += 2.0
    elif scenario != "historical":
        raise HTTPException(422, "Unknown replay scenario")
    m = bundle(version)["monitor"]
    result = quality_check(values, m, scenario)
    if np.isfinite(values).all():
        prior = df[TARGET].iloc[max(0, offset - 60) : offset].to_numpy()
        bias = check_bias(
            np.r_[prior, values], m.get("quality_limits", {}).get("step_c")
        )
        result["bias_check"] = bias
        if bias["detected"] and result["guidance_available"]:
            result.update(status="suspected offset", guidance_available=False)
    if scenario == "offset" and result["guidance_available"]:
        # A simulated input never authorizes guidance, even without enough history.
        result.update(status="offset unresolved", guidance_available=False)
    return result


@app.get("/aiops/drift")
def drift(offset: int = 0, scenario: str = "historical"):
    version = active()
    df = replay(version)
    if not 0 <= offset <= len(df) - 300:
        raise HTTPException(422, "At least 300 samples required from offset")
    tags = bundle(version)["monitor"]["tags"]
    ref = df[tags].iloc[:300].copy()
    cur = df[tags].iloc[offset:offset + 300].copy()
    if scenario == "bias":
        cur[TARGET] += 15.0
    elif scenario == "regime_shift":
        for tag in tags[:10]:
            cur[tag] += 3.5 * max(float(ref[tag].std()), 1.0)
    elif scenario != "historical":
        raise HTTPException(422, "Unknown drift scenario")
    summary = compute_drift_summary(ref, cur, tags=tags)
    return {"scenario": scenario, **summary}


@app.get("/benchmarks/{name}")
def benchmark_report(name: str):
    reports = {
        "fault": "fault_benchmark.json",
        "multifault": "multifault_benchmark.json",
        "deep": "deep_benchmark.json",
        "severity": "severity_benchmark.json",
        "security": "security_benchmark.json",
        "twin": "twin_benchmark.json",
        "gates": "promotion_gates.json",
    }
    if name not in reports or not (REPORT / reports[name]).exists():
        raise HTTPException(404, "Benchmark unavailable")
    return json.loads((REPORT / reports[name]).read_text())
