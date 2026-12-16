import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from lineguard import service
from lineguard.data import TARGET, WINDOW, HORIZON, build_feature_matrix, validate_boiler_schema, windows
from lineguard.diagnostics import correlate_incident
from lineguard.economics import Scenario, compare
from lineguard.forecast import benchmark, predict
from lineguard.monitor import assess, fit_monitor
from lineguard.optimization import Allocation, PlantOptimization, allocate, optimize_plant
from lineguard.physics import direct_efficiency, steam_properties


def test_forecast_alignment_and_selection():
    series = np.arange(400, dtype=float)
    splits = [windows(series, a, b) for a, b in [(0, 200), (200, 300), (300, 400)]]
    for (x, y), lower in zip(splits, (0, 200, 300)):
        assert x[0, 0] == lower
        np.testing.assert_array_equal(y, x[:, -1] + HORIZON)
    model, scores = benchmark(splits)
    assert scores[model["method"]]["validation_mae"] <= scores["persistence"]["validation_mae"]
    assert predict(model, splits[-1][0]).shape == splits[-1][1].shape


def test_monitor_missing_and_tag_alignment():
    rng = np.random.default_rng(43)
    df = pd.DataFrame(rng.normal(size=(200, 10)), columns=list("abcdefghij"))
    model = fit_monitor(df.iloc[:120], df.iloc[120:])
    row = df.iloc[0].to_dict()
    assert assess(model, row) == assess(model, dict(reversed(list(row.items()))))
    with pytest.raises(ValueError):
        assess(model, {"absent": 1})
    row["a"] = None
    assert assess(model, row)["status"] == "data quality"


def test_pandera_and_feature_engineering():
    tags = pd.read_csv("data/metadata/sensor_dictionary.csv").tag.tolist()
    idx = pd.date_range("2022-03-27 14:28:54", periods=30, freq="5s")
    df = pd.DataFrame(np.full((30, len(tags)), 100.0), index=idx, columns=tags)
    df[TARGET] = 540.0 + np.linspace(0, 1, 30)
    validate_boiler_schema(df, tags)
    feats = build_feature_matrix(df)
    for col in ("rolling_median", "o2_imbalance", "return_airflow_balance", "furnace_pressure_mean", "fft_spectral_energy"):
        assert col in feats.columns
    bad = df.copy()
    bad.loc[idx[0], TARGET] = -5.0
    with pytest.raises(Exception):
        validate_boiler_schema(bad, tags)


def test_energy_balance_and_cost():
    result = compare(Scenario())
    assert result["current_fuel_kg_h"] == pytest.approx(1256.41026)
    assert result["gross_savings_inr_year"] == pytest.approx(6622021.12, rel=0.001)
    assert compare(Scenario(alternative_efficiency=0.78))["gross_savings_inr_year"] == 0
    assert compare(Scenario(alternative_efficiency=0.70))["gross_savings_inr_year"] < 0


def test_coolprop_physics_and_efficiency():
    props = steam_properties(steam_temp_c=540.0, steam_pressure_mpa=9.4, feedwater_temp_c=180.0)
    assert 2600.0 < props["enthalpy_rise_kj_kg"] < 2800.0
    assert props["superheat_c"] > 200.0
    eff = direct_efficiency(10.0, 2450.0, 1256.410256, 25.0)
    assert eff == pytest.approx(0.78, rel=1e-4)


def test_http_contract(monkeypatch):
    client = TestClient(service.app)
    monkeypatch.setattr(service, "active", lambda: "fixture")
    monkeypatch.setattr(service, "bundle", lambda _: {"forecast": {"method": "persistence", "interval90": 1}})
    assert client.post("/predict/forecast", json={"temperature_c": [540] * WINDOW}).json()["temperature_c"] == 540
    assert client.post("/predict/forecast", json={"temperature_c": [540]}).status_code == 422
    assert client.post("/simulate", json={"current_efficiency": 0}).status_code == 422
    assert client.post("/calculate/efficiency", json={"steam_tph": 10, "enthalpy_rise_kj_kg": 2450,
                                                      "fuel_lhv_mj_kg": 25, "fuel_kg_h": 1}).status_code == 422
    assert "lineguard_request_seconds" in client.get("/metrics").text


def test_constrained_fuel_mix_and_plant_optimization():
    payload = {
        "steam_tph": 1,
        "enthalpy_rise_kj_kg": 1000,
        "carbon_cap_kg_h": 75,
        "fuels": [
            {"name": "A", "lhv_mj_kg": 10, "efficiency": 1, "price_inr_kg": 1, "emission_kg_co2_kg": 1, "available_kg_h": 100},
            {"name": "B", "lhv_mj_kg": 10, "efficiency": 1, "price_inr_kg": 2, "emission_kg_co2_kg": 0.5, "available_kg_h": 100},
        ],
    }
    result = allocate(Allocation(**payload))
    assert result["feasible"]
    assert result["cost_inr_h"] == pytest.approx(150)
    assert [f["kg_h"] for f in result["fuel_allocation"]] == pytest.approx([50, 50])
    assert not allocate(Allocation(**{**payload, "carbon_cap_kg_h": 40}))["feasible"]

    plant = optimize_plant(PlantOptimization(steam_demand_tph=1.0, min_capacity_tph=0.5, enthalpy_rise_kj_kg=1000.0, carbon_cap_kg_h=75.0, fuels=payload["fuels"]))
    assert plant["feasible"]
    assert set(plant["cost_breakdown_inr_h"]) == {"fuel", "electricity", "water", "carbon", "maintenance"}
    assert plant["total_operating_cost_inr_h"] > plant["cost_breakdown_inr_h"]["fuel"]
    assert not optimize_plant(PlantOptimization(steam_demand_tph=1.0, min_capacity_tph=2.0, enthalpy_rise_kj_kg=1000.0, carbon_cap_kg_h=75.0, fuels=payload["fuels"]))["feasible"]


def test_equipment_incident_correlation():
    corr = correlate_incident([{"tag": "AIR_8301A.AV_0#", "share": 0.65}, {"tag": "TE_8319A.AV_0#", "share": 0.25}], 1.2, 0.3)
    assert corr["affected_subsystem"] == "economizer_flue"
    assert 0.05 <= corr["uncertainty"] <= 0.95
