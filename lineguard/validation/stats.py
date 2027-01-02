"""Paired uncertainty for overlapping forecasts and run-level uncertainty for classifiers."""

import numpy as np
from scipy.stats import chi2, norm

from ..data import HORIZON
from ..forecast import predict

SEED = 271828
REPS = 5000


def interval(values):
    return np.quantile(values, [0.025, 0.975]).tolist()


def circular_means(values, block, reps=REPS, seed=SEED):
    """Sample contiguous blocks, using the same indices across columns."""
    v = np.asarray(values, dtype=float)
    if v.ndim == 1:
        v = v[:, None]
    n = len(v)
    if not 0 < block <= n or not np.isfinite(v).all():
        raise ValueError("Need finite data and 1 <= block <= sample count")
    parts, tail = divmod(n, block)
    cum = np.vstack(
        (np.zeros(v.shape[1]), np.cumsum(np.vstack((v, v[:block])), axis=0))
    )
    rng = np.random.default_rng(seed)
    result = []
    for i in range(0, reps, 128):
        start = rng.integers(0, n, (min(128, reps - i), parts))
        total = (cum[start + block] - cum[start]).sum(axis=1)
        if tail:
            extra = rng.integers(0, n, len(total))
            total += cum[extra + tail] - cum[extra]
        result.append(total / n)
    return np.vstack(result)


def hac_cov(scores, lags):
    """Newey-West covariance of the sample mean, with Bartlett weights."""
    z = np.asarray(scores, dtype=float).reshape(len(scores), -1)
    z = z - z.mean(axis=0)
    cov = z.T @ z
    for k in range(1, min(lags + 1, len(z))):
        prod = z[k:].T @ z[:-k]
        cov += (1 - k / (lags + 1)) * (prod + prod.T)
    return cov / len(z) ** 2


def paired(error, baseline, blocks=(60, 120, 360)):
    """Positive gain favours the challenger. Two-sided loss differential test."""
    e, b = np.abs(error), np.abs(baseline)
    if e.shape != b.shape or e.ndim != 1 or not np.isfinite([e, b]).all():
        raise ValueError("Losses must be finite and paired")
    diff = b - e
    output = {
        "n": len(e),
        "mae": float(e.mean()),
        "baseline_mae": float(b.mean()),
        "mae_gain": float(diff.mean()),
        "blocks": {},
    }
    for size in blocks:
        draws = circular_means(np.column_stack([e, b]), size)
        se = np.sqrt(max(hac_cov(diff, size - 1)[0, 0], 0))
        z = float(diff.mean() / se) if se > 0 else None
        output["blocks"][str(size)] = {
            "mae_ci95": interval(draws[:, 0]),
            "baseline_ci95": interval(draws[:, 1]),
            "gain_ci95": interval(draws[:, 1] - draws[:, 0]),
            "relative_gain_pct_ci95": interval(100 * (1 - draws[:, 0] / draws[:, 1]))
            if (draws[:, 1] > 0).all()
            else None,
            "hac_se": float(se),
            "z": z,
            "p_two_sided": float(2 * norm.sf(abs(z))) if z is not None else None,
        }
    return output


def residuals(errors):
    """Observed minus predicted. Positive bias indicates underprediction."""
    r = np.asarray(errors)
    c = r - r.mean()
    denom = c @ c
    return {
        "n": len(r),
        "bias": float(r.mean()),
        "mae": float(abs(r).mean()),
        "rmse": float(np.sqrt((r * r).mean())),
        "median": float(np.median(r)),
        "abs_p95": float(np.quantile(abs(r), 0.95)),
        "abs_p99": float(np.quantile(abs(r), 0.99)),
        "abs_max": float(np.max(abs(r))),
        "acf": {
            str(k): float(c[:-k] @ c[k:] / denom) if denom else None
            for k in (1, 12, 24, 60, 120)
            if k < len(r)
        },
    }


def conditional_moments(x, error):
    slope = x[:, -1] - x[:, -HORIZON - 1]
    design = np.column_stack((np.ones(len(x)), slope))
    if np.linalg.matrix_rank(design) != 2:
        raise ValueError("Insufficient trend variation")
    beta = np.linalg.lstsq(design, error, rcond=None)[0]
    scores = design * (error - design @ beta)[:, None]
    inv = np.linalg.inv(design.T @ design / len(design))
    return beta, inv @ hac_cov(scores, 119) @ inv


def drift(model, val, test, intervention=0.0):
    """Compare realised errors conditional on the prior minute's trend."""
    stats = []
    for (x, y), change in zip((val, test), (0.0, intervention)):
        err = y + change - predict(model, x)
        stats.append(conditional_moments(x, err))
    diff = stats[1][0] - stats[0][0]
    cov = stats[0][1] + stats[1][1]
    rank = int(np.linalg.matrix_rank(cov))
    wald = float(diff @ np.linalg.pinv(cov) @ diff)
    return {
        "injected_label_shift_c": intervention,
        "delta_bias_at_zero_trend": float(diff[0]),
        "delta_slope": float(diff[1]),
        "wald": wald,
        "df": rank,
        "p": float(chi2.sf(wald, rank)) if rank else None,
    }
