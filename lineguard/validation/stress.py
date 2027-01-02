"""Stress the real quality gate and PCA without altering future ground truth."""

import numpy as np

from ..data import HORIZON, TARGET, WINDOW
from ..forecast import predict
from ..monitor import assess, quality_check, residuals


def stress_windows(model, monitor, test):
    series = test[TARGET].to_numpy()
    starts = np.arange(0, len(series) - 59 - HORIZON, 60 + HORIZON)
    x = np.stack([series[i : i + 60] for i in starts])
    y = series[starts + 59 + HORIZON]
    cases = {"baseline": x}
    for name in (
        "missing",
        "frozen",
        "last_12_frozen",
        "bias_2c",
        "ramp_20c",
        "spike_5c",
        "noise",
    ):
        cases[name] = x.copy()
    cases["missing"][:, -1] = np.nan
    cases["frozen"][:] = x[:, :1]
    cases["last_12_frozen"][:, -12:] = x[:, -12:-11]
    cases["bias_2c"] += 2.0
    cases["ramp_20c"] += np.linspace(0, 20, 60)
    cases["spike_5c"][:, -1] += 5.0
    cases["noise"] += np.random.default_rng(37).normal(0, 0.2, x.shape)
    result = {}
    eligible = np.array(
        [quality_check(row, monitor)["guidance_available"] for row in x]
    )
    for name, vals in cases.items():
        allowed = np.array(
            [quality_check(row, monitor)["guidance_available"] for row in vals]
        )
        errors = abs(y - predict(model, vals[:, -WINDOW:]))
        result[name] = {
            "n": len(vals),
            "blocked": int((~allowed).sum()),
            "blocked_among_baseline_allowed": int((~allowed & eligible).sum()),
            "ungated_mae": float(errors.mean()) if np.isfinite(errors).all() else None,
            "allowed_mae": float(errors[allowed].mean()) if allowed.any() else None,
        }
    return result


def robustness(model, monitor, test):
    legacy = {k: v for k, v in monitor.items() if k != "quality_limits"}
    original = stress_windows(model, legacy, test)
    updated = stress_windows(model, monitor, test)
    all_histories = np.lib.stride_tricks.sliding_window_view(
        test[TARGET].to_numpy(), 60
    )

    def blocked_count(m):
        return sum(not quality_check(h, m)["guidance_available"] for h in all_histories)

    starts = np.arange(0, len(test) - 59 - HORIZON, 60 + HORIZON)
    rows = test.iloc[starts + 59].copy()
    probes = {}
    for tag in monitor["tags"]:
        row = rows.iloc[0].to_dict()
        row[tag] = None
        if assess(monitor, row)["status"] != "data quality":
            raise AssertionError("Missing value passed monitor")
    base = residuals(monitor, rows).mean(1) > monitor["threshold"]
    for multiple in (1, 2, 4, 8):
        alarms = []
        for j, sd in enumerate(monitor["scale"]):
            moved = rows.to_numpy(copy=True)
            moved[:, j] += sd * multiple
            alarms.append(residuals(monitor, moved).mean(1) > monitor["threshold"])
        probes[str(multiple)] = float(np.mean(np.asarray(alarms)[:, ~base]))
    return {
        "forecast": updated,
        "legacy": original,
        "limits": monitor["quality_limits"],
        "historical_windows": len(all_histories),
        "legacy_blocks": blocked_count(legacy),
        "updated_blocks": blocked_count(monitor),
        "missing_channels_checked": len(monitor["tags"]),
        "initially_clear_samples": int((~base).sum()),
        "newly_flagged_fraction_by_training_sd": probes,
    }
