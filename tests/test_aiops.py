"""Sprint 7 AIOps failure-injection & OT security tests covering all 8 failure scenarios."""
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from lineguard import service
from lineguard.aiops import compute_drift_summary
from lineguard.data import TARGET
from lineguard.monitor import fit_monitor
from lineguard.security import SLIDE_SIGNALS, assess_security, fit_security_monitor


def _fixture_replay_and_bundle():
    tags = pd.read_csv("data/metadata/sensor_dictionary.csv").tag.tolist()
    rng = np.random.default_rng(7)
    idx = pd.date_range("2022-04-01 00:00:00", periods=400, freq="5s")
    # Correlated low-rank plant load modes + sensor noise so PCA captures physical relationships.
    latent = rng.normal(0.0, 1.0, size=(400, 3))
    proj = rng.normal(0.0, 1.0, size=(3, len(tags)))
    signals = 100.0 + latent @ proj + rng.normal(0.0, 0.05, size=(400, len(tags)))
    df = pd.DataFrame(signals, index=idx, columns=tags)
    df[TARGET] = 540.0 + 0.5 * latent[:, 0] + rng.normal(scale=0.05, size=400)
    monitor = fit_monitor(df.iloc[:200], df.iloc[200:300])
    bundle = {"version": "test", "forecast": {"method": "persistence", "interval90": 0.5}, "monitor": monitor}
    return df, bundle


def test_aiops_failure_injection_scenarios(monkeypatch):
    df, bundle = _fixture_replay_and_bundle()
    client = TestClient(service.app)
    monkeypatch.setattr(service, "active", lambda: "test-version")
    monkeypatch.setattr(service, "bundle", lambda _: bundle)
    monkeypatch.setattr(service, "replay", lambda _: df)

    # 1. Missing sensor values -> data-quality alert
    row = df.iloc[0].to_dict()
    row[TARGET] = None
    assert client.post("/predict/anomaly", json={"sensors": row}).json()["status"] == "data quality"
    assert client.get("/reliability", params={"scenario": "missing"}).json()["guidance_available"] is False

    # 2. Sensor becomes frozen -> frozen reliability incident & guidance suspended
    frozen = client.get("/reliability", params={"scenario": "frozen"}).json()
    assert frozen["status"] == "frozen" and frozen["guidance_available"] is False

    # 3. Gradual sensor bias -> statistical drift & distribution-shift detection
    bias = client.get("/reliability", params={"scenario": "bias"}).json()
    assert bias["status"] == "distribution shift" and bias["guidance_available"] is False
    drift_bias = client.get("/aiops/drift", params={"scenario": "bias"}).json()
    assert TARGET in drift_bias["drifted_tags"]

    # 4. New operating regime -> distribution-shift warning
    drift_regime = client.get("/aiops/drift", params={"scenario": "regime_shift"}).json()
    assert drift_regime["dataset_drift_detected"] is True

    # 5. API latency histogram exported cleanly to Prometheus metrics
    metrics_text = client.get("/metrics").text
    assert "lineguard_request_seconds_bucket" in metrics_text

    # 6. Model service unavailable -> controlled HTTP 503 recovery behavior
    monkeypatch.setattr(service, "active", lambda: (_ for _ in ()).throw(service.HTTPException(503, "missing")))
    assert client.get("/health").status_code == 503

    # 7 & 8. Industrial process anomaly -> correlated subsystem incident + evidence
    monkeypatch.setattr(service, "active", lambda: "test-version")
    anom_row = df.iloc[0].to_dict()
    anom_row["AIR_8301A.AV_0#"] += 25.0
    resp = client.post("/predict/anomaly", json={"sensors": anom_row}).json()
    assert resp["status"] == "investigate"
    assert resp["affected_subsystem"] == "economizer_flue"


def test_statistical_drift_detector_directly():
    rng = np.random.default_rng(11)
    ref = pd.DataFrame({"a": rng.normal(0, 1, 250), "b": rng.normal(10, 1, 250)})
    shifted = pd.DataFrame({"a": rng.normal(5, 1, 250), "b": rng.normal(15, 1, 250)})
    res = compute_drift_summary(ref, shifted)
    assert res["engine"] in ("evidently", "scipy-ks-wasserstein")
    assert res["dataset_drift_detected"] is True
    assert set(res["drifted_tags"]) == {"a", "b"}


def test_slide_ot_security_loop_isolation():
    rng = np.random.default_rng(99)
    n = 400
    base = pd.DataFrame(rng.normal(100.0, 0.5, size=(n, len(SLIDE_SIGNALS))), columns=SLIDE_SIGNALS)
    base["TS42"] = 1.2 * base["TS41"] + 0.5 * base["B"] + rng.normal(0, 0.1, size=n)
    model = fit_security_monitor(base.iloc[:250], base.iloc[250:])
    clean = assess_security(model, base.iloc[300].to_dict())
    assert clean["cyber_or_loop_alert"] == 0
    attacked = base.iloc[300].to_dict()
    attacked["TS42"] += 20.0
    alert = assess_security(model, attacked)
    assert alert["cyber_or_loop_alert"] == 1
    assert alert["suspected_loop"] == "loop_4_2"
