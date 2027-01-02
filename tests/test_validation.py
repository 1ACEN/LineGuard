"""Fast regression tests. Industrial data remain outside Git and CI."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.metrics import f1_score

from lineguard import service
from lineguard.data import REPORT, TARGET
from lineguard.fault import run_slices
from lineguard.forecast import benchmark
from lineguard.monitor import fit_monitor, quality_check
from lineguard.validation.stats import circular_means, drift, hac_cov, paired, residuals
from lineguard.validation.study import ablations, splits, walk
from lineguard.validation.transfer import cluster_scores, one_step


def test_grouped_cnn_validation_does_not_bridge_runs():
    groups = np.repeat(np.arange(48, 60), 800)
    blocks = run_slices(groups)
    assert len(blocks) == 12
    assert all(len(np.unique(groups[s])) == 1 for s in blocks)
    assert sum(len(groups[s]) - 15 for s in blocks) == 12 * 785
    assert len(run_slices(np.array([1, 2, 1]))) == 3


def test_split_uses_only_mature_labels_and_poison_is_harmless():
    y = np.random.default_rng(7).normal(size=1000).cumsum()
    p, idx = splits(y, [0, 700, 850, 1000])
    assert [block["windows"] for block in idx] == [665, 115, 115]
    assert idx[0]["last_label"] == 699 and idx[1]["first_label"] == 735
    model, _ = benchmark(p)
    expected = walk(y, 850)
    y[850:] = 1e6
    assert benchmark(splits(y, [0, 700, 850, 1000])[0])[0] == model
    assert walk(y, 850) == expected
    assert len(expected) == 5 and expected[-1]["eval_stop"] == 850
    with pytest.raises(ValueError):
        splits(y, [0, 40, 60])


def test_circular_means_trim_tail_and_keep_pairs():
    x = np.arange(11, dtype=float)
    vals = np.column_stack([x, 2 * x + 4])
    out = circular_means(vals, 4, reps=513)
    np.testing.assert_allclose(out[:, 1], 2 * out[:, 0] + 4)
    np.testing.assert_allclose(circular_means(x, 11, 25), 5.0)
    np.testing.assert_array_equal(out, circular_means(vals, 4, 513))
    with pytest.raises(ValueError):
        circular_means(x, 12)


def test_hac_and_paired_direction():
    x = np.arange(24, dtype=float)
    assert hac_cov(x, 0)[0, 0] == pytest.approx(x.var() / len(x))
    r = paired(x, x + 1, (4,))
    assert r["mae_gain"] == pytest.approx(1)
    np.testing.assert_allclose(r["blocks"]["4"]["gain_ci95"], [1.0, 1.0])
    assert r["blocks"]["4"]["p_two_sided"] is None
    with pytest.raises(ValueError):
        paired(x, x[1:], (4,))


def test_drifts_and_residual_orientation():
    rng = np.random.default_rng(9)
    x = rng.normal(size=(1200, 24))
    y = x[:, -1] + rng.normal(0, 0.1, len(x))
    model = {"method": "persistence"}
    assert drift(model, (x, y), (x, y))["p"] == pytest.approx(1)
    assert drift(model, (x, y), (x, y), intervention=1)["p"] < 0.001
    assert residuals(np.array([-1.0, 2.0, 2.0]))["bias"] == 1


def test_quality_api_and_legacy(monkeypatch):
    x = np.linspace(530, 550, 500)
    df = pd.DataFrame({TARGET: x, "other": np.sin(x)})
    m = fit_monitor(df.iloc[:300], df.iloc[300:400])
    h = np.linspace(535, 535.5, 60)
    assert quality_check(h, m)["guidance_available"]
    h[-1] += 5
    assert quality_check(h, m)["status"] == "abrupt step"
    old = {k: v for k, v in m.items() if k != "quality_limits"}
    assert quality_check(h, old)["guidance_available"]
    monkeypatch.setattr(service, "active", lambda: "fixture")
    monkeypatch.setattr(service, "bundle", lambda _: {"monitor": m})
    monkeypatch.setattr(service, "replay", lambda _: pd.DataFrame({TARGET: h}))
    assert (
        TestClient(service.app).get("/reliability").json()["guidance_available"]
        is False
    )
    h[-12:] = 535.0
    assert quality_check(h, m)["status"] == "frozen"
    h[-1] = np.nan
    assert quality_check(h, m)["status"] == "missing"
    with pytest.raises(ValueError):
        quality_check(h[:-1], m)


def test_coarse_proxy_horizon_and_ablation():
    a = np.arange(300, dtype=float)
    x, y = one_step(a)
    np.testing.assert_array_equal(y, x[:, -1] + 1)
    p, _ = splits(a, [0, 150, 300])
    scores = ablations(*p)
    assert scores["persistence"] == 12
    assert scores["full_24"] == pytest.approx(0.0)


def test_macro_bootstrap_resamples_whole_campaign_runs():
    y = np.array([[0, 0, 1], [1, 1, 0]])
    p = np.array([[0, 1, 0], [1, 1, 0]])
    samples = np.array([[0, 0], [0, 1], [1, 1]])
    scores = cluster_scores(y, p, samples)
    for idx, score in zip(samples, scores):
        assert score == pytest.approx(
            f1_score(y[idx].ravel(), p[idx].ravel(), average="macro")
        )


def test_published_results_match_scoring_and_splits():
    r = json.loads((REPORT / "validation.json").read_text())
    p = r["primary"]
    b = json.loads((REPORT / "benchmark.json").read_text())
    assert p["persistence_comparison"]["mae"] == pytest.approx(
        b["forecast_scores"]["ridge"]["test_mae"]
    )
    assert p["leakage"]["shared_partition_rows"] == 0
    assert p["leakage"]["test_windows"] == 12925
    assert sum(d["n"] for d in p["by_load"].values()) == 12925
    assert sum(d["n"] for d in p["drift"]["test_intervals"]) == 12925
    assert p["walk_forward"][-1]["eval_stop"] == p["partitions"][-1]["start"]
    assert r["shipboard"]["test_runs"] == 24
    assert len(r["equipment"]) == 3
