"""LG-D03 fault diagnosis: RF/XGBoost/1D-CNN single-fault, all-30-mode multi-fault, and degradation/RUL proxy."""
import gzip
import json

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import balanced_accuracy_score, f1_score, mean_absolute_error, r2_score
from sklearn.multioutput import MultiOutputClassifier

from .data import OUT, REPORT, ROOT


def run_slices(groups):
    """Prevent histories crossing run boundaries, including repeated run IDs."""
    cuts = np.r_[0, 1 + np.flatnonzero(groups[1:] != groups[:-1]), len(groups)]
    return [slice(a, b) for a, b in zip(cuts, cuts[1:]) if a != b]


def _eval_1d_cnn(x_train: np.ndarray, y_train: np.ndarray, groups_train: np.ndarray,
                 x_val: np.ndarray, y_val: np.ndarray, groups_val: np.ndarray,
                 x_test_runs: np.ndarray, y_test_runs: np.ndarray) -> dict:
    """Train a 1D CNN sequence classifier on fixed-length LG-D03 windows."""
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset

    torch.set_num_threads(2)
    torch.manual_seed(42)
    win = 16
    center = x_train.mean(axis=0)
    scale = np.where(x_train.std(axis=0) == 0, 1.0, x_train.std(axis=0))

    def make_seq(arr_x: np.ndarray, arr_y: np.ndarray, groups: np.ndarray | None = None):
        seqs, ys = [], []
        if groups is None:
            for run_x, run_y in zip(arr_x, arr_y):
                norm = (run_x - center) / scale
                s = np.lib.stride_tricks.sliding_window_view(norm, win, axis=0)
                seqs.append(s)
                ys.append(run_y[win - 1:])
        else:
            for m in run_slices(groups):
                norm = (arr_x[m] - center) / scale
                if len(norm) < win:
                    continue
                seqs.append(np.lib.stride_tricks.sliding_window_view(norm, win, axis=0))
                ys.append(arr_y[m][win - 1:])
        return torch.tensor(np.concatenate(seqs), dtype=torch.float32), torch.tensor(np.concatenate(ys), dtype=torch.float32)

    tx, ty = make_seq(x_train, y_train, groups_train)
    vx, vy = make_seq(x_val, y_val, groups_val)
    tex, tey = make_seq(x_test_runs, y_test_runs)

    net = nn.Sequential(
        nn.Conv1d(13, 24, kernel_size=3, padding=1), nn.ReLU(),
        nn.Conv1d(24, 16, kernel_size=3, padding=1), nn.ReLU(),
        nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Linear(16, 1),
    )
    optim = torch.optim.Adam(net.parameters(), lr=0.003)
    for _ in range(5):
        for bx, by in DataLoader(TensorDataset(tx, ty), batch_size=256, shuffle=True):
            optim.zero_grad()
            nn.functional.binary_cross_entropy_with_logits(net(bx).flatten(), by).backward()
            optim.step()
    net.eval()
    with torch.no_grad():
        val_pred = (torch.cat([net(c).flatten() for c in vx.split(512)]) > 0).numpy().astype(int)
        test_pred = (torch.cat([net(c).flatten() for c in tex.split(512)]) > 0).numpy().astype(int)
    return {
        "validation_macro_f1": float(f1_score(vy.numpy().astype(int), val_pred, average="macro")),
        "test_macro_f1": float(f1_score(tey.numpy().astype(int), test_pred, average="macro")),
    }


def main():
    from xgboost import XGBClassifier

    raw = ROOT / "data/raw/LG-D03"
    with gzip.open(raw / "marine_steam_plant_dataset.csv.gz", "rt") as f:
        columns = f.readline().strip().split(",")
    features = columns[2:15]
    fault_names = columns[16:]
    label = "fault_boiler_scaling"
    index = fault_names.index(label)

    with np.load(raw / "marine_steam_plant_dataset.npz") as d:
        x, y_all, groups = d["X"][::10, :13], d["Y"][::10], d["run_id"].ravel()[::10]
        # Exclude latent_degradation_index (col 13 in X) and predict col 13 from cols 0..12
        deg_dev = d["X"][::10, 13]
    with np.load(raw / "test_campaign_24_runs.npz") as d:
        test_runs_x = d["X"][:, ::10, :13]
        test_runs_y_all = d["Y"][:, ::10, :]
        test = test_runs_x.reshape(-1, 13)
        truth_all = test_runs_y_all.reshape(-1, len(fault_names))
        deg_test = d["X"][:, ::10, 13].ravel()

    y = y_all[:, index]
    truth = truth_all[:, index]
    train = groups < 48

    candidates = {
        "Random Forest": RandomForestClassifier(n_estimators=64, max_depth=10, random_state=42, n_jobs=2),
        "XGBoost": XGBClassifier(n_estimators=70, max_depth=4, random_state=42, n_jobs=2),
    }
    summary = {}
    for name, clf in candidates.items():
        clf.fit(x[train], y[train])
        summary[name] = {"validation_macro_f1": f1_score(y[~train], clf.predict(x[~train]), average="macro")}
    best = max(summary, key=lambda k: summary[k]["validation_macro_f1"])
    model = candidates[best]
    pred = model.predict(test)

    cnn_scores = _eval_1d_cnn(
        x[train], y[train], groups[train],
        x[~train], y[~train], groups[~train],
        test_runs_x, test_runs_y_all[:, :, index],
    )
    summary["1D CNN"] = {"validation_macro_f1": cnn_scores["validation_macro_f1"],
                         "test_macro_f1": cnn_scores["test_macro_f1"]}

    # Multi-fault model across all 30 LG-D03 fault modes
    multi_clf = MultiOutputClassifier(
        RandomForestClassifier(n_estimators=32, max_depth=10, random_state=42, n_jobs=2)
    )
    multi_clf.fit(x[train], y_all[train])
    multi_pred = multi_clf.predict(test)
    per_fault_f1 = {
        name: float(f1_score(truth_all[:, i], multi_pred[:, i], zero_division=0))
        for i, name in enumerate(fault_names)
    }

    # Degradation / Remaining Useful Life proxy using observable sensors (excluding latent_degradation_index)
    deg_reg = RandomForestRegressor(n_estimators=48, max_depth=12, random_state=42, n_jobs=2)
    deg_reg.fit(x[train], deg_dev[train])
    deg_pred = deg_reg.predict(test)

    report = {
        "source": "LG-D03 simulated shipboard plant",
        "label": label,
        "features": features,
        "selected": best,
        "models": summary,
        "test_runs": 24,
        "test_rows": len(test),
        "test_macro_f1": f1_score(truth, pred, average="macro"),
        "test_balanced_accuracy": balanced_accuracy_score(truth, pred),
        "majority_test_macro_f1": f1_score(truth, np.zeros_like(truth), average="macro"),
        "example": dict(zip(features, test[0].astype(float))),
    }
    import shap
    explainer = shap.TreeExplainer(model)
    shap_values = np.asarray(explainer(test[:128]).values)
    if shap_values.ndim == 3:
        shap_values = shap_values[:, :, 1]
    report["mean_absolute_shap_first_128"] = dict(zip(features, np.abs(shap_values).mean(axis=0).astype(float)))

    multifault_report = {
        "source": "LG-D03 simulated shipboard plant (all 30 fault modes, 24 independent test runs)",
        "fault_modes_count": len(fault_names),
        "mean_fault_f1": float(np.mean(list(per_fault_f1.values()))),
        "micro_f1": float(f1_score(truth_all, multi_pred, average="micro", zero_division=0)),
        "per_fault_f1": per_fault_f1,
        "degradation_rul_proxy": {
            "target": "latent_degradation_index (proxy for remaining service margin)",
            "test_mae": float(mean_absolute_error(deg_test, deg_pred)),
            "test_r2": float(r2_score(deg_test, deg_pred)),
        },
    }

    OUT.mkdir(exist_ok=True)
    REPORT.mkdir(exist_ok=True)
    temp = OUT / "fault.tmp"
    joblib.dump((features, label, model), temp)
    temp.replace(OUT / "fault.joblib")

    multi_tmp = OUT / "multifault.tmp"
    joblib.dump((features, fault_names, multi_clf, deg_reg), multi_tmp)
    multi_tmp.replace(OUT / "multifault.joblib")

    (REPORT / "fault_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (REPORT / "multifault_benchmark.json").write_text(json.dumps(multifault_report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
