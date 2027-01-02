"""Build a deployable versioned model bundle, SHAP attributions, and correlated incidents."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import duckdb
import numpy as np

from .data import HORIZON, OUT, REPORT, ROOT, TARGET, WINDOW, prepare, windows
from .diagnostics import correlate_incident
from .forecast import benchmark, predict, series_diagnostics
from .monitor import assess, evaluate_monitor, fit_monitor, residuals


def main():
    data, a, b = prepare()
    segments = [(0, a), (a, b), (b, len(data))]
    splits = [windows(data[TARGET], start, stop) for start, stop in segments]
    forecast, scores = benchmark(splits)
    diag = series_diagnostics(data[TARGET].iloc[:a].to_numpy())
    monitor = fit_monitor(data.iloc[:a], data.iloc[a:b])
    assessment = evaluate_monitor(
        monitor, data.iloc[:a].to_numpy(), data.iloc[a:b].to_numpy(), data.iloc[b:].to_numpy()
    )

    # SHAP lag-window attribution on the LG-D01 champion forecast model (relative to last reading).
    lag_shap = {}
    if forecast["method"] == "ridge":
        import shap
        from sklearn.linear_model import Ridge

        x_tr, y_tr = splits[0]
        x_te, _ = splits[2]
        reg = Ridge(alpha=1).fit(x_tr - x_tr[:, -1:], y_tr - x_tr[:, -1])
        explainer = shap.LinearExplainer(reg, (x_tr - x_tr[:, -1:])[::10])
        vals = np.abs(explainer.shap_values((x_te - x_te[:, -1:])[:256])).mean(axis=0)
        lag_shap = {f"t-{ (WINDOW - 1 - i) * 5 }s": float(v) for i, v in enumerate(vals)}

    report = {
        "dataset": "LG-D01 original",
        "split_rows": [stop - start for start, stop in segments],
        "horizon_seconds": HORIZON * 5,
        "window_readings": WINDOW,
        "forecast_scores": scores,
        "forecast_selected": forecast["method"],
        "series_diagnostics": diag,
        "forecast_lag_shap_mean_abs": lag_shap,
        "anomaly_injection_benchmark": assessment,
    }
    # prepare() verified the raw archive against this manifest before training.
    files = json.loads((ROOT / "data/metadata/LG-D01.figshare.json").read_text())["files"]
    raw = next(f for f in files if f["name"] == "xinan_uncompleted_data.csv.zip")
    bundle = {"forecast": forecast, "monitor": monitor, "evaluation": report,
              "training_source": "md5:" + raw["computed_md5"]}
    version = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode()).hexdigest()[:16]
    bundle["version"] = version

    staging = TemporaryDirectory(dir=OUT)
    directory = Path(staging.name)
    (directory / "model.json").write_text(json.dumps(bundle), encoding="utf-8")

    replay = data.iloc[b:].copy()
    replay["anomaly_score"] = residuals(monitor, replay).mean(axis=1)
    replay["forecast_c"] = np.nan
    replay.iloc[WINDOW - 1 + HORIZON:, -1] = predict(forecast, splits[2][0])
    replay.to_parquet(directory / "replay.parquet")

    with duckdb.connect() as db:
        db.register("samples", replay.reset_index())
        incidents = db.execute(
            """
            WITH flags AS (SELECT date, anomaly_score, anomaly_score > ? AS alarm FROM samples),
            groups AS (SELECT *, sum(CASE WHEN alarm THEN 0 ELSE 1 END) OVER (ORDER BY date) AS grp FROM flags)
            SELECT min(date)::VARCHAR AS started, max(date)::VARCHAR AS ended, count(*) AS samples,
                   max(anomaly_score) AS peak FROM groups WHERE alarm GROUP BY grp ORDER BY started
            """,
            [monitor["threshold"]],
        ).df()

    enriched = incidents.to_dict(orient="records")
    for event in enriched:
        interval = replay.loc[event["started"]:event["ended"]]
        sample = interval.loc[interval["anomaly_score"].idxmax(), monitor["tags"]]
        evidence = assess(monitor, sample.to_dict())
        corr = correlate_incident(evidence["evidence"], float(event["peak"]), float(monitor["threshold"]))
        event["leading_tag"] = evidence["evidence"][0]["tag"]
        event["leading_residual_share"] = evidence["evidence"][0]["share"]
        event["review_priority"] = "high" if event["peak"] >= 2 * monitor["threshold"] else "standard"
        event.update(corr)

    (directory / "incidents.json").write_text(json.dumps(enriched), encoding="utf-8")
    (REPORT / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    destination = OUT / version
    if not destination.exists():
        try:
            directory.rename(destination)
        except OSError:
            if not destination.exists():
                raise
    staging.cleanup()
    with NamedTemporaryFile(mode="w", dir=OUT, delete=False) as pointer:
        pointer.write(version)
    os.replace(pointer.name, OUT / "current")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
