"""Causal interval updates, sensor evidence, and destination-specific model selection."""

import numpy as np

from .data import HORIZON, WINDOW
from .forecast import fit_ridge, predict

STEP_RATE = 0.04
OFFSET_TOLERANCE_C = 0.5


def adaptive_widths(errors, initial, horizon=HORIZON):
    """Errors are indexed by forecast origin. Error j is revealed at j + horizon.

    Widths are in the same units as the target. Missing feedback leaves the width
    unchanged. Never apply a score to a width other than the one originally issued.
    """
    errors = np.asarray(errors, dtype=float)
    if errors.ndim != 1 or not np.isfinite(initial) or initial <= 0 or horizon < 1:
        raise ValueError(
            "Expected a positive initial width, positive horizon and 1D errors"
        )
    widths = np.full(len(errors), float(initial))
    step = STEP_RATE * initial
    for i in range(horizon, len(errors)):
        j = i - horizon
        widths[i] = widths[i - 1]
        if np.isfinite(errors[j]):
            missed = float(abs(errors[j]) > widths[j])
            widths[i] = max(step, widths[i] + step * (missed - 0.10))
    return widths


def replay_widths(actual, target_aligned_predictions, initial):
    """One interval per replay row, including the final origins without outcomes."""
    error = np.asarray(actual, dtype=float) - np.asarray(
        target_aligned_predictions, dtype=float
    )
    by_origin = np.full(len(error), np.nan)
    by_origin[:-HORIZON] = error[HORIZON:]
    return adaptive_widths(by_origin, initial)


def width_from_history(model, readings):
    """Rebuild the latest interval from measured five-second history only."""
    values = np.asarray(readings, dtype=float)
    if (
        values.ndim != 1
        or len(values) < WINDOW + HORIZON
        or not np.isfinite(values).all()
    ):
        raise ValueError("Need at least one mature forecast and a finite history")
    windows = np.lib.stride_tricks.sliding_window_view(values, WINDOW)
    errors = np.full(len(windows), np.nan)
    errors[:-HORIZON] = values[WINDOW + HORIZON - 1 :] - predict(
        model, windows[:-HORIZON]
    )
    return float(adaptive_widths(errors, model["interval90"])[-1])


def check_bias(history, step_limit, reference=None, tolerance=OFFSET_TOLERANCE_C):
    """Compare simultaneous trusted readings or look for a recent onset.

    Absolute bias is unidentifiable from an isolated stable sensor. Never return
    an absolute pass in the absence of an independent reference.
    """
    values = np.asarray(history, dtype=float)
    if (
        values.ndim != 1
        or not 60 <= len(values) <= 120
        or not np.isfinite(values).all()
    ):
        raise ValueError("Need 60 to 120 finite chronological readings")
    if not 0 < tolerance or not np.isfinite(tolerance):
        raise ValueError("Invalid site tolerance")
    if reference is not None:
        ref = np.asarray(reference, dtype=float)
        if ref.shape != (60,) or not np.isfinite(ref).all():
            raise ValueError("Expected 60 aligned independent reference readings")
        delta = values[-60:] - ref
        offset = float(np.median(delta))
        # Require persistence in the same direction. A single bad point cannot pass.
        fraction = float(np.mean(np.sign(offset) * delta > tolerance))
        detected = abs(offset) > tolerance and fraction >= 0.8
        return {
            "method": "paired reference",
            "detected": bool(detected),
            "status": "reference disagreement"
            if detected
            else "no persistent disagreement",
            "median_difference_c": offset,
            "fraction_beyond_tolerance": fraction,
            "tolerance_c": tolerance,
        }
    result = {
        "method": "onset only",
        "detected": False,
        "status": "absolute bias unknown",
    }
    if step_limit is None:
        return result
    if not np.isfinite(step_limit) or step_limit < 0:
        raise ValueError("Invalid step limit")
    # Reject isolated spikes. A recent persistent jump warrants review, regardless
    # of whether a sensor or an actual process change caused it.
    cut = max(tolerance, 1.5 * step_limit)
    for i in reversed(1 + np.flatnonzero(abs(np.diff(values)) > cut)):
        if i < 3 or i + 3 > len(values):
            continue
        jump = float(values[i] - values[i - 1])
        sustained = np.median(values[i : i + 3]) - np.median(values[i - 3 : i])
        if np.sign(jump) * sustained > cut:
            return {
                "method": "onset only",
                "detected": True,
                "status": "suspected offset",
                "step_c": jump,
                "samples_since_step": int(len(values) - i - 1),
            }
    return result


def fit_destination(train, validation):
    """Fit a local model, then require validation support over persistence.

    Fit only the local Ridge. Persistence wins ties and remains the fallback if the
    candidate cannot demonstrate at least a 2% validation MAE reduction.
    """
    x, y = validation
    ridge = fit_ridge(*train)
    base = {"method": "persistence"}
    losses = {
        m["method"]: float(np.abs(y - predict(m, x)).mean()) for m in (base, ridge)
    }
    if not np.isfinite(list(losses.values())).all():
        raise ValueError("Nonfinite validation loss")
    selected = (
        ridge
        if losses["persistence"] > 0 and losses["ridge"] <= 0.98 * losses["persistence"]
        else base
    )
    return selected, losses


EXPERTS = ("persistence", "source", "mean_6", "mean_24")


def route_history(source, readings, horizon):
    """Score only forecasts for which a measurement has already arrived."""
    values = np.asarray(readings, dtype=float)
    if values.ndim != 1 or len(values) < WINDOW or not np.isfinite(values).all():
        raise ValueError("Need a complete window and finite readings")
    x = np.lib.stride_tricks.sliding_window_view(values, WINDOW)
    known = values[WINDOW - 1 + horizon :]
    predictions, routes = online_transfer(source, x, known, horizon)
    return float(predictions[-1]), EXPERTS[routes[-1]]


def online_transfer(source_model, x, y, horizon, memory=720):
    """Route fixed experts by trailing observed absolute loss without target refitting.

    Each evaluation starts with persistence. Feedback becomes available after the
    local forecast horizon. Only instantaneous and past readings enter each expert.
    """
    n = len(x)
    if (
        horizon < 1
        or memory < 1
        or x.shape != (n, WINDOW)
        or not max(0, n - horizon) <= len(y) <= n
    ):
        raise ValueError("Invalid transfer windows")
    forecasts = np.column_stack(
        (x[:, -1], predict(source_model, x), x[:, -6:].mean(axis=1), x.mean(axis=1))
    )
    losses = np.abs(forecasts[: len(y)] - np.asarray(y)[:, None])
    cumulative = np.vstack((np.zeros(4), losses.cumsum(axis=0)))
    stop = np.maximum(0, np.arange(n) - horizon + 1)
    start = np.maximum(0, stop - memory)
    choice = np.argmin(cumulative[stop] - cumulative[start], axis=1)
    choice[stop < WINDOW] = 0
    return forecasts[np.arange(n), choice], choice
