"""Repeatable follow-up to the initial validation. Optional benchmark profiles are separate from the production bundle."""

import json
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from scripts.restore_validation import sources

from ..calibration import (
    EXPERTS,
    adaptive_widths,
    check_bias,
    fit_destination,
    online_transfer,
)
from ..data import HORIZON, OUT, REPORT, TARGET, WINDOW, windows
from ..forecast import predict, select_forecast
from ..monitor import fit_monitor, quality_check
from .__main__ import boiler, verified
from .stats import circular_means, interval, paired
from .transfer import RAW, destination_splits, destinations


def score_interval(errors, widths, block):
    residual = np.abs(errors)
    hit = residual <= widths
    return {
        "n": len(errors),
        "coverage": float(hit.mean()),
        "coverage_ci95": interval(circular_means(hit.astype(float), block)[:, 0]),
        "mean_width": float(2 * widths.mean()),
        "interval_score": float(
            (2 * widths + 20 * np.maximum(0, residual - widths)).mean()
        ),
        "six_period_coverage": [
            float(chunk.mean()) for chunk in np.array_split(hit, 6)
        ],
    }


def sensor_proxy(clean, a, b):
    """Try an independent input set without using any target lags in the estimate."""
    x = clean.drop(columns=TARGET).to_numpy()
    y = clean[TARGET].to_numpy()
    estimator = make_pipeline(StandardScaler(), Ridge(alpha=1))
    estimator.fit(x[:a], y[:a])
    validation = y[a:b] - estimator.predict(x[a:b])
    test = y[b:] - estimator.predict(x[b:])

    def rolling_median(e):
        return np.median(np.lib.stride_tricks.sliding_window_view(e, 60), axis=1)

    cut = np.quantile(abs(rolling_median(validation)), 0.99, method="higher")
    return {
        "inputs": x.shape[1],
        "validation_median_abs_limit_c": float(cut),
        "test_mae_c": float(abs(test).mean()),
    }, rolling_median(test)


def bias_study(test, monitor, proxy):
    readings = test[TARGET].to_numpy()
    limit = monitor["quality_limits"]["step_c"]
    # Reproduce the previous 180 windows. Exclude the first from the onset comparison
    # because there is no history before the beginning of the evaluation split.
    starts = np.arange(0, len(readings) - 59 - HORIZON, 60 + HORIZON)
    eligible = [
        i
        for i in starts
        if quality_check(readings[i : i + 60], monitor)["guidance_available"]
    ]
    full = [i for i in eligible if i >= 60]
    proxy_info, proxy_medians = proxy
    residuals = proxy_medians[eligible]
    proxy_cut = proxy_info["validation_median_abs_limit_c"]
    pre = np.stack([readings[i - 60 : i + 60] for i in full])
    x = np.stack([readings[i : i + 60] for i in eligible])
    rng = np.random.default_rng(403)
    # Separate synthetic reference noise stream. Never present this as real redundancy.
    reference = x + rng.normal(0, 0.20, x.shape)

    def hit(h):
        return check_bias(h, limit)["detected"]

    results = {}
    for delta in (-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0):
        step = pre.copy()
        step[:, 60:] += delta
        results[str(delta)] = {
            "original_gate": sum(
                not quality_check(h + delta, monitor)["guidance_available"] for h in x
            ),
            "sensor_proxy": int((abs(residuals + delta) > proxy_cut).sum()),
            "observable_onset": sum(hit(h) for h in step),
            "preexisting_no_reference": sum(hit(h + delta) for h in pre),
            "paired_reference": sum(
                check_bias(h + delta, limit, r)["detected"]
                for h, r in zip(x, reference)
            ),
            "common_mode": sum(
                check_bias(h + delta, limit, r + delta)["detected"]
                for h, r in zip(x, reference)
            ),
        }
    windows = np.lib.stride_tricks.sliding_window_view(readings, 120)
    old = np.array(
        [quality_check(h[-60:], monitor)["guidance_available"] for h in windows]
    )
    extra = np.array([check_bias(h, limit)["detected"] for h in windows])
    return {
        "sensor_proxy": proxy_info,
        "n_baseline_allowed": len(eligible),
        "n_with_prior": len(full),
        "step_limit_c": limit * 1.5,
        "reference_noise_sd_c": 0.2,
        "seed": 403,
        "unchanged_windows": len(windows),
        "additional_blocks": int((old & extra).sum()),
        "by_offset_c": results,
    }


def cross_asset(source, series, horizon, block, mask):
    train, val, (x, y) = destination_splits(series, horizon)
    model, validation = fit_destination(train, val)
    online, route = online_transfer(source, x, y, horizon)
    predictions = {
        "unchanged": predict(source, x),
        "persistence": x[:, -1],
        "online": online,
        "onboarded": predict(model, x),
    }
    result = {
        "n": len(y),
        "validation_mae": validation,
        "selected": model["method"],
        "horizon_steps": horizon,
        "online_choices": dict(
            zip(
                EXPERTS,
                np.bincount(route, minlength=4).tolist(),
            )
        ),
        "test_mae": {k: float(abs(y - v).mean()) for k, v in predictions.items()},
    }
    if mask is not None:
        result["active_n"] = int(mask.sum())
        result["active_mae"] = {
            k: float(abs(y - v)[mask].mean()) for k, v in predictions.items()
        }
    for name in ("online", "onboarded"):
        result[name + "_gain_ci95"] = paired(
            y - predictions[name], y - x[:, -1], (block,)
        )["blocks"][str(block)]["gain_ci95"]
    return result, model


def run(export=False):
    data, meta = boiler()
    archives = {}
    for code, name, _, checksum, algo in sources():
        if code in ("LG-D06", "LG-D02", "LG-D04"):
            archives[f"{code}/{name}"] = verified(RAW / code / name, checksum, algo)
    clean = data.ffill()
    n = len(data)
    a, b = n * 70 // 100, n * 85 // 100
    train, val, (x, y) = destination_splits(data[TARGET].to_numpy(), HORIZON)
    model, _, _ = select_forecast(train, val)
    monitor = fit_monitor(clean.iloc[:a], clean.iloc[a:b])
    errors = y - predict(model, x)
    q = model["interval90"]
    widths = adaptive_widths(errors, q)
    test = clean.iloc[b:]
    series = test[TARGET].to_numpy()
    eligible = np.zeros(len(y), dtype=bool)
    for i in range(59, len(test) - HORIZON):
        history = series[max(i - 119, 0) : i + 1]
        eligible[i - WINDOW + 1] = (
            quality_check(history[-60:], monitor)["guidance_available"]
            and not check_bias(history, monitor["quality_limits"]["step_c"])["detected"]
        )
    # Validate the delayed update chronologically, including earlier time periods.
    series_all = clean[TARGET].to_numpy()
    folds = []
    for stop in np.linspace(b // 2, b, 6, dtype=int)[1:]:
        # These rolling origins have disjoint evaluation ranges.
        start = int(stop - b // 10)
        dev = windows(series_all, 0, start - 7200)
        calibration = windows(series_all, start - 7200, start)
        fixed, _, _ = select_forecast(dev, calibration)
        fx, fy = windows(series_all, start, int(stop))
        e = fy - predict(fixed, fx)
        width = adaptive_widths(e, fixed["interval90"])
        folds.append(
            {
                "end": int(stop),
                "n": len(e),
                "fixed": float((abs(e) <= fixed["interval90"]).mean()),
                "adaptive": float((abs(e) <= width).mean()),
            }
        )
    scores, profiles = {}, {}
    for key, source, series, horizon, block, mask in destinations(data, model):
        scores[key], chosen = cross_asset(source, series, horizon, block, mask)
        seconds, units = {
            "D01_to_D06_60s": (5, "degC"),
            "D01_to_D02_600s": (600, "degC"),
            "D04_boiler1_to_boiler2_60s": (60, "LBNL native"),
        }[key]
        profiles[key] = {
            "model": chosen,
            "source_model": source,
            "sample_seconds": seconds,
            "units": units,
            "horizon_s": horizon * seconds,
        }
    if export:
        OUT.mkdir(exist_ok=True)
        path = OUT / "equipment_profiles.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(profiles, allow_nan=False), encoding="utf-8")
        tmp.replace(path)
    return {
        "source": meta,
        "equipment_archives": archives,
        "sensor_bias": bias_study(test, monitor, sensor_proxy(clean, a, b)),
        "intervals": {
            "fixed": score_interval(errors, np.full(len(y), q), 120),
            "adaptive": score_interval(errors, widths, 120),
            "accepted_only": {
                "n": int(eligible.sum()),
                "coverage": float((abs(errors[eligible]) <= widths[eligible]).mean()),
            },
            "walk_forward": folds,
        },
        "equipment": scores,
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORT / "followup.json")
    parser.add_argument("--export-profiles", action="store_true")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        results = run(args.export_profiles)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print("Wrote", args.output)
