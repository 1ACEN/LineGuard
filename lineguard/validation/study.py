"""Primary LG-D01 validation. Only inspect mature labels in disjoint evaluation blocks."""

import itertools
import json

import numpy as np
import pandas as pd
from scipy.stats import wasserstein_distance

from ..data import HORIZON, REPORT, TARGET, WINDOW, build_feature_matrix, windows
from ..forecast import benchmark, fit_ridge, predict
from ..monitor import evaluate_monitor, fit_monitor
from .stats import drift, paired, residuals
from .stress import robustness

FLOW = "ZZQBCHLL.AV_0#"


def splits(values, bounds):
    records, parts = [], []
    for a, b in itertools.pairwise(bounds):
        if a < 0 or b > len(values) or b - a < WINDOW + HORIZON:
            raise ValueError("Invalid partitions")
        x, y = windows(values, a, b)
        ix, iy = windows(np.arange(len(values)), a, b)
        np.testing.assert_array_equal(ix[:, -1] + HORIZON, iy)
        np.testing.assert_array_equal(ix[:, 0], np.arange(a, b - WINDOW - HORIZON + 1))
        np.testing.assert_array_equal(iy, np.arange(a + WINDOW - 1 + HORIZON, b))
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Missing history or label")
        records.append(
            {
                "start": a,
                "stop": b,
                "windows": len(y),
                "first_label": int(iy[0]),
                "last_label": int(iy[-1]),
            }
        )
        parts.append((x, y))
    return parts, records


def walk(values, stop):
    edges = np.linspace(stop // 2, stop, 6, dtype=int)
    folds = []
    for a, b in itertools.pairwise(edges):
        (train, (x, y)), _ = splits(values, [0, int(a), int(b)])
        e = y - predict(fit_ridge(*train), x)
        folds.append(
            {
                "train_stop": int(a),
                "eval_stop": int(b),
                "n": len(y),
                "ridge_mae": float(abs(e).mean()),
                "rmse": float(np.sqrt(np.mean(e**2))),
                "persistence_mae": float(abs(y - x[:, -1]).mean()),
                "moving_average_mae": float(abs(y - x[:, -6:].mean(1)).mean()),
            }
        )
    return folds


def leakage(df, bounds, parts, model, pca):
    """Perturb every holdout value. Check earlier features, selected model and PCA state."""
    _, a, b, n = bounds
    changed = df.copy()
    changed.iloc[b:] = np.random.default_rng(123).normal(
        1000, 100, (n - b, len(df.columns))
    )
    modified = changed.ffill().fillna(changed.iloc[:a].median())
    clean = df.ffill().fillna(df.iloc[:a].median())
    pd.testing.assert_frame_equal(modified.iloc[:b], clean.iloc[:b])
    pd.testing.assert_frame_equal(
        build_feature_matrix(modified).iloc[:b], build_feature_matrix(clean).iloc[:b]
    )
    alt, _ = splits(modified[TARGET].to_numpy(), bounds)
    other, _ = benchmark(alt)
    other_pca = fit_monitor(modified.iloc[:a], modified.iloc[a:b])
    if model != other or pca != other_pca:
        raise AssertionError("Model changed when test was perturbed")
    probe = clean.iloc[:1024].copy()
    probe.iloc[512:] *= -1
    pd.testing.assert_frame_equal(
        build_feature_matrix(probe).iloc[:512],
        build_feature_matrix(clean.iloc[:1024]).iloc[:512],
    )

    def intersection(left, right):
        return int(
            pd.util.hash_pandas_object(left, index=False)
            .isin(pd.util.hash_pandas_object(right, index=False))
            .sum()
        )

    return {
        "test_perturbation_invariant": True,
        "feature_prefix_invariant": True,
        "duplicate_timestamps": int(df.index.duplicated().sum()),
        "test_rows_seen_in_train": intersection(clean.iloc[b:], clean.iloc[:a]),
        "test_sequences_seen_in_train": intersection(
            pd.DataFrame(np.c_[parts[2][0], parts[2][1]]),
            pd.DataFrame(np.c_[parts[0][0], parts[0][1]]),
        ),
        "test_rows": n - b,
        "test_windows": len(parts[2][1]),
        "shared_partition_rows": int(
            sum(
                len(df.index[i:j].intersection(df.index[k:l]))
                for (i, j), (k, l) in itertools.combinations(
                    itertools.pairwise(bounds), 2
                )
            )
        ),
        "preprocessing": "forward fill, training median fallback",
        "inputs": "24 temperature values",
    }


def ablations(train, test):
    out = {}
    for name, selection in {
        "full_24": np.arange(24),
        "recent_12": np.arange(12, 24),
        "recent_6": np.arange(18, 24),
        "recent_2": np.arange(22, 24),
        "without_recent_5_lags": np.r_[0:18, 23],
        "sparse": [0, 11, 17, 22, 23],
    }.items():
        model = fit_ridge(train[0][:, selection], train[1])
        error = test[1] - predict(model, test[0][:, selection])
        out[name] = float(abs(error).mean())
    out["persistence"] = float(abs(test[1] - test[0][:, -1]).mean())
    return out


def study(raw):
    n = len(raw)
    a, b = n * 70 // 100, n * 85 // 100
    bounds = [0, a, b, n]
    clean = raw.ffill().fillna(raw.iloc[:a].median())
    series = clean[TARGET].to_numpy()
    parts, indices = splits(series, bounds)
    train, val, (x, y) = parts
    forecast, scores = benchmark(parts)
    report = json.loads((REPORT / "benchmark.json").read_text())
    if (
        forecast["method"] != "ridge"
        or report["forecast_selected"] != forecast["method"]
    ):
        raise AssertionError("Study expects the selected production Ridge")
    for method, score in scores.items():
        for key, value in score.items():
            np.testing.assert_allclose(
                value, report["forecast_scores"][method][key], rtol=1e-7
            )
    monitor = fit_monitor(clean.iloc[:a], clean.iloc[a:b])
    audit = leakage(raw, bounds, parts, forecast, monitor)
    bench = evaluate_monitor(
        monitor,
        clean.iloc[:a].to_numpy(),
        clean.iloc[a:b].to_numpy(),
        clean.iloc[b:].to_numpy(),
    )
    err = y - predict(forecast, x)
    prev = y - x[:, -1]
    lower, upper = clean[FLOW].iloc[:a].quantile([0.33, 0.67])
    load = clean[FLOW].to_numpy()[b + WINDOW - 1 : -HORIZON]
    regimes = {
        "low": load <= lower,
        "normal": (load > lower) & (load <= upper),
        "high": load > upper,
    }
    strata = {k: residuals(err[mask]) for k, mask in regimes.items() if mask.any()}
    half = forecast["interval90"]
    periods = []
    for group in np.array_split(np.arange(len(err)), 6):
        periods.append(
            {
                "first_target": str(clean.index[b + WINDOW - 1 + HORIZON + group[0]]),
                "n": len(group),
                "mae": float(abs(err[group]).mean()),
                "coverage": float((abs(err[group]) <= half).mean()),
            }
        )
    shift = {
        tag: float(wasserstein_distance(clean[tag].iloc[:a], clean[tag].iloc[b:]) / s)
        for tag, s in zip(clean.columns, monitor["scale"])
    }
    output = {
        "partitions": indices,
        "leakage": audit,
        "forecast_scores": scores,
        "walk_forward": walk(series, b),
        "persistence_comparison": paired(err, prev),
        "moving_average_comparison": paired(err, y - x[:, -6:].mean(1)),
        "residuals": residuals(err),
        "by_load": strata,
        "load_cutoffs": [lower, upper],
        "prediction_interval": {
            "nominal": 0.90,
            "half_width_c": half,
            "coverage": float((abs(err) <= half).mean()),
        },
        "ablation": ablations(train, parts[-1]),
        "robustness": robustness(forecast, monitor, clean.iloc[b:]),
        "injected_monitor": bench,
        "drift": {
            "feature_distance_in_train_sd": shift,
            "conditional_error_test": drift(forecast, val, parts[-1]),
            "positive_control": drift(forecast, val, parts[-1], intervention=1.0),
            "validation_mae": scores["ridge"]["validation_mae"],
            "test_intervals": periods,
        },
    }
    return output, forecast
