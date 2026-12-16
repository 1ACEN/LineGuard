"""Exercise the running API, dashboard, fallback behavior, new modules, and warm API latency."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import requests


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8765")
    parser.add_argument("--dashboard", default="http://127.0.0.1:8501")
    args = parser.parse_args()
    report = {}
    session = requests.Session()

    def call(path, payload=None, **params):
        if payload is None:
            r = session.get(args.api + path, params=params, timeout=15)
        else:
            r = session.post(args.api + path, json=payload, timeout=15)
        r.raise_for_status()
        return r.json()

    report["health"] = call("/health")
    call("/models")
    replay = call("/replay", count=60)
    history = {"temperature_c": [r["temperature_c"] for r in replay["trace"][-24:]]}
    report["forecast"] = call("/predict/forecast", history)
    durations = []
    for _ in range(100):
        start = perf_counter()
        call("/predict/forecast", history)
        durations.append((perf_counter() - start) * 1000)
    report["warm_http_forecast_p95_ms"] = float(np.quantile(durations, 0.95))
    report["anomaly"] = call("/predict/anomaly", {"sensors": replay["last_reading"]})
    incidents = call("/incidents")
    report["incidents_in_test_period"] = len(incidents)
    report["sample_incident_correlation"] = incidents[0]["affected_subsystem"] if incidents else None
    report["subsystems_checked"] = len(call("/subsystems")["subsystems"])

    report["scenarios"] = {}
    for name, expected in [("missing", "missing"), ("frozen", "frozen"), ("bias", "distribution shift")]:
        result = call("/reliability", scenario=name)
        assert result["status"] == expected and not result["guidance_available"], result
        report["scenarios"][name] = result

    report["drift_bias"] = call("/aiops/drift", scenario="bias")
    assert report["drift_bias"]["drifted_columns_count"] >= 1

    report["annual_scenario"] = call("/simulate", {})
    report["efficiency"] = call(
        "/calculate/efficiency",
        {"steam_tph": 10, "enthalpy_rise_kj_kg": 2450, "fuel_kg_h": 1256.41, "fuel_lhv_mj_kg": 25},
    )
    report["coolprop_efficiency"] = call(
        "/calculate/efficiency",
        {
            "steam_tph": 10,
            "steam_temp_c": 540.0,
            "steam_pressure_mpa": 9.4,
            "feedwater_temp_c": 180.0,
            "fuel_kg_h": 1380.0,
            "fuel_lhv_mj_kg": 25.0,
            "flue_gas_temp_c": 145.0,
            "flue_o2_pct": 3.5,
        },
    )
    assert call("/optimize", {})["lowest_assumed_fuel_cost"] == "alternative"
    assert call("/calculate/cost", {}) == report["annual_scenario"]
    plant_opt = call(
        "/optimize",
        {
            "steam_demand_tph": 10.0,
            "enthalpy_rise_kj_kg": 2450.0,
            "carbon_cap_kg_h": 3500.0,
            "fuels": [
                {"name": "Coal", "lhv_mj_kg": 25, "efficiency": 0.78, "price_inr_kg": 8, "emission_kg_co2_kg": 2.4, "available_kg_h": 2000},
                {"name": "Biomass", "lhv_mj_kg": 18, "efficiency": 0.80, "price_inr_kg": 9, "emission_kg_co2_kg": 0.2, "available_kg_h": 2000},
            ],
        },
    )
    assert plant_opt["feasible"] and "cost_breakdown_inr_h" in plant_opt
    report["plant_optimization"] = plant_opt

    base = Path(__file__).resolve().parents[1]
    example = json.loads((base / "reports/fault_benchmark.json").read_text())["example"]
    report["simulated_fault"] = call("/predict/fault", {"sensors": example})
    report["simulated_multifault"] = call("/predict/multifault", {"sensors": example})

    sev_example = json.loads((base / "reports/severity_benchmark.json").read_text())["example_fouling"]
    report["simulated_severity"] = call("/predict/severity", {"sensors": sev_example})

    sec_example = json.loads((base / "reports/security_benchmark.json").read_text())["example_nominal"]
    sec_attack = dict(sec_example)
    sec_attack["TS42"] += 25.0
    report["simulated_security_attack"] = call("/predict/security", {"sensors": sec_attack})
    assert report["simulated_security_attack"]["cyber_or_loop_alert"] == 1

    twin_defaults = json.loads((base / "reports/twin_benchmark.json").read_text())["default_inputs"]
    report["twin_simulation"] = call("/simulate/twin", {"inputs": twin_defaults})
    report["promotion_gates"] = call("/benchmarks/gates")
    assert report["promotion_gates"]["all_passed"]

    assert session.get(args.dashboard + "/_stcore/health", timeout=5).text.strip() == "ok"
    assert "lineguard_request_seconds" in session.get(args.api + "/metrics", timeout=5).text
    (base / "reports/demo_verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
