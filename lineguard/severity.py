"""Fault family and continuous severity estimation on LG-D04 (LBNL simulated boiler plant)."""
import json
from pathlib import Path
from zipfile import ZipFile

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import balanced_accuracy_score, f1_score, mean_absolute_error

from .data import OUT, REPORT, ROOT

LBNL_SIGNALS = [
    "BOI_FLOW_1", "BOI_FLOW_2", "BOI_GAS_CSUM_1", "BOI_GAS_CSUM_2",
    "BOI_RW_TEMP_1", "BOI_RW_TEMP_2", "BOI_STA_1", "BOI_STA_2",
    "BOI_SW_TEMP_1", "BOI_SW_TEMP_2", "HWL_DP", "HWL_DPSPT",
    "HWL_RW_TEMP", "HWL_SW_TEMP", "OA_TEMP", "PM_POW_1", "PM_POW_2",
    "PM_SPD_1", "PM_SPD_2", "PM_STA_1", "PM_STA_2", "SEC_POW",
]


def parse_scenario_label(stem: str) -> tuple[str, float]:
    """Map an LBNL CSV stem to fault family and normalized severity magnitude."""
    if stem == "BoilerPlant":
        return "normal", 0.0
    if stem.startswith("BoilerPlant_boiler_foul_"):
        factor = int(stem.rsplit("_", 1)[-1]) / 100.0
        return "boiler_fouling", round(1.0 - factor, 3)
    if stem.startswith("BoilerPlant_boiler_bias_"):
        return "boiler_temp_bias", float(abs(int(stem.rsplit("_", 1)[-1])))
    if stem.startswith("BoilerPlant_hot_water_temp_bias_"):
        return "hot_water_temp_bias", float(abs(int(stem.rsplit("_", 1)[-1])))
    if stem.startswith("BoilerPlant_hot_water_pressure_bias_"):
        return "hot_water_pressure_bias", float(abs(int(stem.rsplit("_", 1)[-1])))
    if stem == "BoilerPlant_boiler_PI":
        return "pi_control_fault", 1.0
    return "other", 1.0


def load_lbnl_sampled(stride: int = 30) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    """Read all 17 LBNL scenario CSVs from zip at fixed temporal stride without unpacking."""
    frames, families, severities, splits = [], [], [], []
    with ZipFile(ROOT / "data/raw/LG-D04/lbnl.zip") as archive:
        for name in sorted(archive.namelist()):
            if not name.endswith(".csv"):
                continue
            family, sev = parse_scenario_label(Path(name).stem)
            with archive.open(name) as stream:
                df = pd.read_csv(stream, usecols=LBNL_SIGNALS, na_values=["NAN", "nan", "NaN", "NULL", ""])
            sub = df.iloc[::stride].apply(pd.to_numeric, errors="coerce").reset_index(drop=True)
            n = len(sub)
            cut_train, cut_val = n * 70 // 100, n * 85 // 100
            part = np.array(["train"] * cut_train + ["val"] * (cut_val - cut_train) + ["test"] * (n - cut_val))
            frames.append(sub)
            families.extend([family] * n)
            severities.extend([sev] * n)
            splits.append(part)
    return pd.concat(frames, ignore_index=True), np.array(families), np.array(severities, dtype=float), np.concatenate(splits)


def main():
    x_df, families, severities, splits = load_lbnl_sampled(stride=30)
    tr, te = splits == "train", splits == "test"
    # Impute idle-pump NaNs strictly from training medians (DQ-12) so JSON examples stay strictly finite.
    x_clean = x_df.fillna(x_df.iloc[tr].median()).fillna(0.0)
    x = x_clean.to_numpy(dtype=np.float32)

    clf = RandomForestClassifier(n_estimators=48, max_depth=14, random_state=42, n_jobs=2)
    clf.fit(x[tr], families[tr])
    pred_fam = clf.predict(x[te])

    reg = RandomForestRegressor(n_estimators=48, max_depth=14, random_state=42, n_jobs=2)
    reg.fit(x[tr], severities[tr])
    pred_sev = reg.predict(x[te])

    # Example taken from a severe boiler fouling test row with all signals finite.
    foul_candidates = np.flatnonzero(te & (families == "boiler_fouling") & x_df.notna().all(axis=1).to_numpy())
    foul_idx = int(foul_candidates[0]) if len(foul_candidates) else int(np.flatnonzero(te & (families == "boiler_fouling"))[0])
    report = {
        "source": "LG-D04 LBNL simulated boiler plant (17 scenarios, 30-min stride)",
        "signals": LBNL_SIGNALS,
        "classes": clf.classes_.tolist(),
        "train_rows": int(tr.sum()),
        "test_rows": int(te.sum()),
        "test_macro_f1": float(f1_score(families[te], pred_fam, average="macro")),
        "test_balanced_accuracy": float(balanced_accuracy_score(families[te], pred_fam)),
        "severity_test_mae": float(mean_absolute_error(severities[te], pred_sev)),
        "example_fouling": x_clean.iloc[foul_idx].astype(float).to_dict(),
    }
    OUT.mkdir(exist_ok=True)
    REPORT.mkdir(exist_ok=True)
    tmp = OUT / "severity.tmp"
    joblib.dump((LBNL_SIGNALS, clf, reg), tmp)
    tmp.replace(OUT / "severity.joblib")
    (REPORT / "severity_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "example_fouling"}, indent=2))


if __name__ == "__main__":
    main()
