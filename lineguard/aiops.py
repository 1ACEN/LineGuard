"""AIOps data drift detection via statistical KS / Wasserstein shift tests (and optional Evidently)."""
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance


def compute_drift_summary(reference: pd.DataFrame, current: pd.DataFrame,
                        tags: list[str] | None = None) -> dict:
    """Detect sensor distribution drift comparing current telemetry against reference baseline."""
    cols = tags or [c for c in reference.columns if c in current.columns and pd.api.types.is_numeric_dtype(reference[c])]
    ref = reference[cols].dropna().reset_index(drop=True)
    cur = current[cols].dropna().reset_index(drop=True)
    engine = "scipy-ks-wasserstein"
    drifted_tags: list[str] = []
    p_values: dict[str, float] = {}
    wasserstein_sd: dict[str, float] = {}

    # Use Evidently automatically when compatible with the active pandas runtime.
    try:
        from evidently import Dataset, DataDefinition, Report
        from evidently.presets import DataDriftPreset

        report = Report([DataDriftPreset()])
        snapshot = report.run(
            Dataset.from_pandas(cur, data_definition=DataDefinition()),
            Dataset.from_pandas(ref, data_definition=DataDefinition()),
        )
        for metric in snapshot.dict().get("metrics", []):
            val = metric.get("value")
            config = metric.get("config", {})
            col = config.get("column")
            if col and isinstance(val, (float, int)):
                p_values[col] = float(val)
                if float(val) <= float(config.get("threshold", 0.05)):
                    drifted_tags.append(col)
        if p_values:
            engine = "evidently"
    except Exception:
        pass

    if not p_values:
        for col in cols:
            r_vals = ref[col].to_numpy(dtype=float)
            c_vals = cur[col].to_numpy(dtype=float)
            stat = ks_2samp(r_vals, c_vals)
            sd = max(float(np.std(r_vals)), 1e-6)
            w_dist = float(wasserstein_distance(r_vals, c_vals) / sd)
            p_values[col] = float(stat.pvalue)
            wasserstein_sd[col] = round(w_dist, 4)
            if stat.pvalue < 0.05 and w_dist > 0.2:
                drifted_tags.append(col)

    drift_share = len(drifted_tags) / max(len(cols), 1)
    return {
        "engine": engine,
        "columns_checked": len(cols),
        "drifted_columns_count": len(drifted_tags),
        "drift_share": round(float(drift_share), 4),
        "dataset_drift_detected": bool(drift_share >= 0.25),
        "drifted_tags": sorted(drifted_tags),
        "max_wasserstein_sd": max(wasserstein_sd.values(), default=0.0),
    }
