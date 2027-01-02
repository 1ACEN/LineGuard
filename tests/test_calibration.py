"""Check causal feedback, bias limits and separation of benchmark assets."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from lineguard import service
from lineguard.calibration import (
    adaptive_widths,
    check_bias,
    fit_destination,
    online_transfer,
    replay_widths,
    route_history,
    width_from_history,
)
from lineguard.data import HORIZON, REPORT, ROOT, TARGET, WINDOW
from lineguard.validation.transfer import destination_splits
from scripts.calibrate_recording import overlay


def test_delayed_feedback_scores_the_band_actually_issued():
    errors = [2.0, 1.02, np.nan, 0.0, 1.0, 0.0]
    # The second error misses its own original width, even though the latest
    # width would contain it. Missing feedback leaves the width unchanged.
    np.testing.assert_allclose(
        adaptive_widths(errors, 1.0, horizon=2), [1.0, 1.0, 1.036, 1.072, 1.072, 1.068]
    )
    with pytest.raises(ValueError):
        adaptive_widths(errors, 0.0)


def test_arbitrary_history_matches_replay_without_future_rows():
    model = {"method": "persistence", "interval90": 0.3}
    actual = 540 + np.random.default_rng(76).normal(size=220)
    estimates = np.full(len(actual), np.nan)
    estimates[WINDOW + HORIZON - 1 :] = actual[WINDOW - 1 : -HORIZON]
    expected = replay_widths(actual, estimates, 0.3)
    for end in (36, 60, 121, 220):
        assert width_from_history(model, actual[:end]) == pytest.approx(
            expected[end - 1]
        )
    with pytest.raises(ValueError):
        width_from_history(model, actual[:35])


def test_future_poisoning_cannot_change_earlier_intervals():
    errors = np.random.default_rng(74).normal(size=200)
    expected = adaptive_widths(errors, 0.5)
    actual = np.r_[np.zeros(HORIZON), errors]
    estimates = np.r_[np.full(HORIZON, np.nan), np.zeros(len(errors))]
    np.testing.assert_array_equal(
        replay_widths(actual, estimates, 0.5)[:-HORIZON], expected
    )
    errors[94:] = 1e7
    until = 94 + HORIZON
    np.testing.assert_array_equal(
        adaptive_widths(errors, 0.5)[:until], expected[:until]
    )


@pytest.mark.parametrize("shift", [-2.0, 2.0])
def test_sustained_jump_and_startup_bias(shift):
    h = np.linspace(537, 538, 120)
    injected = h.copy()
    injected[60:] += shift
    assert check_bias(injected, 0.36)["detected"]
    assert check_bias(h + shift, 0.36)["status"] == "absolute bias unknown"
    assert check_bias(h + shift, 0.36, h[-60:])["detected"]
    assert not check_bias(h + shift, 0.36, h[-60:] + shift)["detected"]
    injected = h.copy()
    injected[50] += shift
    assert not check_bias(injected, 0.36)["detected"]
    assert not check_bias(h, None)["detected"]


def test_reference_requires_alignment_and_consistent_direction():
    ref = np.zeros(60)
    x = np.r_[np.ones(47), -np.ones(13)]
    assert not check_bias(x, None, ref)["detected"]
    x[47] = 1
    assert check_bias(x, None, ref)["detected"]
    assert not check_bias(x, None, ref, tolerance=1)["detected"]
    for bad in (ref[1:], ref + np.nan):
        with pytest.raises(ValueError):
            check_bias(x, 0.36, bad)


def test_validation_fallback_and_separate_test_period():
    series = np.arange(1000, dtype=float)
    train, val, test = destination_splits(series, HORIZON)
    assert train[1][-1] < val[0][0, 0] and val[1][-1] < test[0][0, 0]
    assert fit_destination(train, val)[0]["method"] == "ridge"
    assert fit_destination(train, (val[0], val[0][:, -1]))[0]["method"] == "persistence"


@pytest.mark.parametrize("horizon", [1, 12])
def test_online_api_algorithm_matches_backtest_over_available_prefixes(horizon):
    values = np.random.default_rng(18).normal(size=1200)
    x = np.lib.stride_tricks.sliding_window_view(values, WINDOW)[:-horizon]
    y = values[WINDOW - 1 + horizon :]
    source = {"method": "ridge", "weights": [0.02] * WINDOW, "intercept": 0.1}
    forecasts, _ = online_transfer(source, x, y, horizon)
    for i in (0, 12, 36, 100, 742, 1001):
        known = values[max(0, i - 720 - horizon + 1) : i + WINDOW]
        assert route_history(source, known, horizon)[0] == pytest.approx(forecasts[i])


def test_online_choice_only_uses_matured_errors():
    x = np.tile(np.arange(WINDOW, dtype=float), (120, 1))
    source = {"method": "moving average"}
    y = x.mean(axis=1)
    expected, routes = online_transfer(source, x, y, HORIZON, memory=24)
    np.testing.assert_array_equal(routes[: HORIZON + WINDOW - 1], 0)
    assert routes[-1] == 3
    y[50:] = x[50:, -1]
    actual, chosen = online_transfer(source, x, y, HORIZON, memory=24)
    np.testing.assert_array_equal(actual[: 50 + HORIZON], expected[: 50 + HORIZON])
    assert chosen[-1] == 0


@pytest.fixture
def client(monkeypatch):
    values = 540.0 + 0.05 * np.sin(np.arange(240))
    frame = pd.DataFrame({TARGET: values, "forecast_c": values + 1.0})
    frame.loc[: WINDOW + HORIZON - 2, "forecast_c"] = np.nan
    monitor = {
        "tags": [TARGET],
        "center": [540.0],
        "scale": [4.0],
        "quality_limits": {"step_c": 0.36, "flat_samples": 12, "span_c": 17.7},
    }
    model = {
        "monitor": monitor,
        "forecast": {"method": "persistence", "interval90": 0.25},
    }
    monkeypatch.setattr(service, "active", lambda: "test-band")
    monkeypatch.setattr(service, "replay", lambda _: frame)
    monkeypatch.setattr(service, "bundle", lambda _: model)
    service.calibrated_widths.cache_clear()
    with TestClient(service.app) as c:
        yield c, values
    service.calibrated_widths.cache_clear()


def test_bias_api_and_non_destructive_replay(client):
    c, values = client
    history = values[100:160]
    original = c.get("/reliability?offset=100").json()
    assert original["guidance_available"]
    blocked = c.get("/reliability?offset=100&scenario=offset").json()
    assert blocked["bias_check"]["detected"] and not blocked["guidance_available"]
    early = c.get("/reliability?offset=0&scenario=offset").json()
    assert early["status"] == "offset unresolved" and not early["guidance_available"]
    assert not early["bias_check"]["detected"]
    assert c.get("/reliability?offset=100").json() == original
    body = {"temperature_c": (history + 2).tolist(), "reference_c": history.tolist()}
    data = c.post("/reliability/bias", json=body).json()
    assert data["reference"]["detected"] and not data["onset"]["detected"]
    assert not data["guidance_available"]
    body["reference_c"].pop()
    assert c.post("/reliability/bias", json=body).status_code == 422


def test_forecast_api_rejects_mismatched_replay_and_equipment(client):
    c, values = client
    body = {"temperature_c": values[77:101].tolist()}
    route = "/predict/forecast"
    fixed = c.post(route, json=body).json()
    assert fixed["prediction_interval90_c"] == fixed["validation_interval90_c"]
    assert c.post(route, json=dict(body, asset_id="unknown")).status_code == 422
    for offset in (98, 500):
        assert c.post(route, json=dict(body, replay_offset=offset)).status_code == 422
    adjusted = c.post(route, json=dict(body, replay_offset=100)).json()
    assert adjusted["interval_method"] == "adaptive replay"
    assert adjusted["temperature_c"] == fixed["temperature_c"]
    extended = dict(body, prior_temperature_c=values[:77].tolist())
    live = c.post(route, json=extended).json()
    assert live["interval_method"] == "adaptive history"
    assert live["prediction_interval90_c"][1] < fixed["prediction_interval90_c"][1]
    assert c.post(route, json=dict(extended, replay_offset=100)).status_code == 422
    assert adjusted["prediction_interval90_c"][1] > fixed["validation_interval90_c"][1]


def test_equipment_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "OUT", tmp_path)
    route = "/predict/equipment"
    asset = "D01_to_D06_60s"
    body = {"asset_id": asset, "sample_seconds": 5, "readings": list(range(WINDOW))}
    c = TestClient(service.app)
    assert c.post(route, json=body).status_code == 503
    profiles = {
        asset: {
            "units": "degC",
            "sample_seconds": 5,
            "horizon_s": 60,
            "model": {"method": "persistence"},
            "source_model": {"method": "moving average"},
        }
    }
    (tmp_path / "equipment_profiles.json").write_text(json.dumps(profiles))
    assert c.post(route, json=dict(body, sample_seconds=60)).status_code == 422
    assert c.post(route, json=dict(body, asset_id="unknown")).status_code == 422
    r = c.post(route, json=body).json()
    assert r["benchmark_only"] and r["forecast"] == 23 and r["horizon_s"] == 60
    comparison = c.post(route, json=dict(body, prior_readings=[0.0] * 10)).json()
    assert comparison["online_comparison"] == {
        "method": "persistence",
        "forecast": 23.0,
    }
    assert "online_comparison" not in r


def test_report_aligns_with_published_split_and_equipment():
    base = json.loads((REPORT / "validation.json").read_text())
    r = json.loads((REPORT / "followup.json").read_text())
    assert r["source"]["profile_match"]
    bias = r["sensor_bias"]
    for delta in ("-2.0", "2.0"):
        offset = bias["by_offset_c"][delta]
        assert offset["observable_onset"] == bias["n_with_prior"]
        assert offset["paired_reference"] == bias["n_baseline_allowed"]
        assert offset["common_mode"] == offset["preexisting_no_reference"] == 0
    assert bias["sensor_proxy"]["inputs"] == r["source"]["sensors"] - 1
    bands = r["intervals"]
    assert (
        bands["adaptive"]["n"]
        == bands["fixed"]["n"]
        == base["primary"]["leakage"]["test_windows"]
    )
    assert abs(bands["adaptive"]["coverage"] - 0.9) < abs(
        bands["fixed"]["coverage"] - 0.9
    )
    assert bands["adaptive"]["interval_score"] < bands["fixed"]["interval_score"]
    assert len(bands["walk_forward"]) == 5
    for name, row in r["equipment"].items():
        assert (
            row["n"]
            == sum(row["online_choices"].values())
            == base["equipment"][name]["n"]
        )
        assert row["test_mae"]["unchanged"] == pytest.approx(
            base["equipment"][name]["mae"]
        )
        assert row["test_mae"]["persistence"] == pytest.approx(
            base["equipment"][name]["baseline_mae"]
        )


def test_offline_overlay_is_reproducible():
    front = ROOT / "frontend"
    data = json.loads((front / "public/demo/replay.json").read_text(encoding="utf-8"))
    expected = json.loads((front / "src/calibration.json").read_text())
    assert overlay(data) == expected
    assert 300 in expected["offsetAlerts"] and 59 not in expected["offsetAlerts"]
