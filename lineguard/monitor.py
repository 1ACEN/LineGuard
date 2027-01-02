import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest

from .data import TARGET, WINDOW


def residuals(model, samples):
    z = (np.atleast_2d(samples) - model["center"]) / model["scale"]
    components = np.asarray(model["components"])
    return (z - (z @ components.T) @ components) ** 2


def fit_monitor(train, validation):
    center, scale = train.mean(), train.std().replace(0, 1)
    scaled = (train - center) / scale
    pca = PCA(n_components=.9, svd_solver="full").fit(scaled)
    model = {"tags": train.columns.tolist(), "center": center.tolist(), "scale": scale.tolist(),
             "components": pca.components_.tolist()}
    scores = residuals(model, validation).mean(axis=1)
    model["threshold"] = float(np.quantile(scores, .99))
    if TARGET in train and len(train) >= 60:
        series = train[TARGET].to_numpy(dtype=float)
        runs = np.diff(np.r_[0, np.flatnonzero(np.diff(series)) + 1, len(series)])
        model["quality_limits"] = {
            "step_c": float(np.quantile(np.abs(np.diff(series)), .9999, method="higher")),
            "flat_samples": int(max(3, np.quantile(runs, .999, method="higher")+1)),
            "span_c": float(np.max(np.abs(series[59:]-series[:-59]))),
        }
    return model


def evaluate_monitor(model, train, val, test):
    from sklearn.metrics import average_precision_score, precision_score, recall_score

    forest = IsolationForest(n_estimators=64, max_samples=256, random_state=42).fit(train[::5])
    center, scale = np.array(model["center"]), np.array(model["scale"])
    q1, q3 = np.quantile(train, [.25, .75], axis=0)
    def scores(x):
        z = (x - center) / scale
        import pandas as pd
        ewma = pd.DataFrame(z).ewm(span=12, adjust=False).mean().abs().max(axis=1).to_numpy()
        positive = np.cumsum(z - .5, axis=0)
        negative = np.cumsum(-z - .5, axis=0)
        cusum = np.maximum(positive - np.minimum.accumulate(positive,axis=0),
                           negative - np.minimum.accumulate(negative,axis=0)).max(axis=1)
        return {"EWMA": ewma, "CUSUM": cusum, "PCA": residuals(model, x).mean(axis=1),
                "Isolation Forest": -forest.score_samples(x),
                "Z score": np.abs(z).max(axis=1),
                "IQR": (np.abs(x - (q1 + q3)/2) / np.maximum(q3-q1, 1e-6)).max(axis=1)}
    calibration = scores(val)
    changed = test.copy()
    labels = np.zeros(len(test), dtype=bool)
    for i, start in enumerate(range(60, len(test)-60, 240)):
        column = i % test.shape[1]
        changed[start:start+24, column] += 8 * scale[column]
        labels[start:start+24] = True
    result = {}
    for name, score in scores(changed).items():
        alarms = score > np.quantile(calibration[name], .99)
        starts = np.flatnonzero(labels & ~np.r_[False, labels[:-1]])
        delays = [np.flatnonzero(alarms[start:start+24]) for start in starts]
        detected = [int(d[0])*5 for d in delays if len(d)]
        result[name] = {"injected_event_recall": len(detected)/len(starts),
                        "median_detected_delay_s": float(np.median(detected)) if detected else None,
                        "alarm_starts_per_unmodified_hour": float((alarms & ~np.r_[False, alarms[:-1]] & ~labels).sum()/((~labels).sum()*5/3600)),"injected_recall": recall_score(labels, alarms),
                        "injected_precision": precision_score(labels, alarms, zero_division=0),
                        "pr_auc": average_precision_score(labels, score),
                        "unmodified_alarm_fraction": float(alarms[~labels].mean())}
    return result


def assess(model, values):
    if set(values) != set(model["tags"]):
        raise ValueError("Supply exactly the model sensor tags")
    missing = [k for k in model["tags"] if values[k] is None or not np.isfinite(values[k])]
    if missing:
        return {"status": "data quality", "missing": missing, "action": "Verify sensor availability before interpreting this sample."}
    sample = np.array([values[k] for k in model["tags"]])
    residual = residuals(model, sample)[0]
    score = float(residual.mean())
    return {"status": "investigate" if score > model["threshold"] else "within reference",
            "score": score, "threshold": model["threshold"],
            "evidence": [{"tag": model["tags"][j], "share": float(residual[j] / max(residual.sum(), 1e-12))}
                         for j in np.argsort(-residual)[:3]],
            "action": "Review contributing instruments and the operating log." if score > model["threshold"] else "Continue monitoring."}


def quality_check(values, monitor, scenario="historical"):
    """Use fitted limits when available. Preserve legacy bundle semantics."""
    values = np.asarray(values, dtype=float)
    if values.shape != (60,):
        raise ValueError("Expected a complete 60-sample history")
    col = monitor["tags"].index(TARGET)
    finite = np.isfinite(values).all()
    shift = abs(float(np.mean(values)) - monitor["center"][col]) / monitor["scale"][col] if finite else None
    limits = monitor.get("quality_limits")
    if not finite:
        status = "missing"
    elif np.ptp(values) == 0:
        status = "frozen"
    elif shift > 2:
        status = "distribution shift"
    elif limits and np.ptp(values[-limits["flat_samples"]:]) == 0:
        status = "frozen"
    elif limits and np.max(np.abs(np.diff(values[-WINDOW-1:]))) > limits["step_c"]:
        status = "abrupt step"
    elif limits and abs(values[-1]-values[0]) > limits["span_c"]:
        status = "excessive change"
    else:
        status = "within reference"
    return {"scenario": scenario, "status": status, "mean_shift_sd": shift,
            "guidance_available": status == "within reference"}
