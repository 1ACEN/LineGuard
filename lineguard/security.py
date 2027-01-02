"""OT cyber-intrusion and control-loop consistency monitoring using LG-D06 (SLIDe)."""
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import precision_score, recall_score

from .data import OUT, REPORT, ROOT

SLIDE_SIGNALS = [
    "B", "FS2", "TS21", "GV3", "FS3", "TS31", "SP31", "CV31", "TS32", "SP32", "CV32",
    "GV4", "FS4", "TS41", "SP41", "CV41", "TS42", "SP42", "CV42",
]

# Physical dependencies for the four SLIDe cascade superheater control loops.
LOOP_MODELS = {
    "loop_3_1": {"target": "TS31", "inputs": ["TS21", "FS2", "GV3", "FS3", "SP31", "CV31"], "vars": ["TS31", "SP31", "CV31", "GV3"]},
    "loop_3_2": {"target": "TS32", "inputs": ["TS31", "FS3", "B", "SP32", "CV32"], "vars": ["TS32", "SP32", "CV32"]},
    "loop_4_1": {"target": "TS41", "inputs": ["TS32", "FS3", "GV4", "FS4", "SP41", "CV41"], "vars": ["TS41", "SP41", "CV41", "GV4"]},
    "loop_4_2": {"target": "TS42", "inputs": ["TS41", "FS4", "B", "SP42", "CV42"], "vars": ["TS42", "SP42", "CV42"]},
}


def fit_security_monitor(train: pd.DataFrame, val: pd.DataFrame) -> dict:
    """Fit per-loop physical consistency models and calibrate residual thresholds."""
    loops = {}
    for name, spec in LOOP_MODELS.items():
        cols = spec["inputs"]
        reg = Ridge(alpha=1.0).fit(train[cols].to_numpy(), train[spec["target"]].to_numpy())
        val_err = np.abs(val[spec["target"]].to_numpy() - reg.predict(val[cols].to_numpy()))
        scale = float(max(np.std(train[spec["target"]].to_numpy() - reg.predict(train[cols].to_numpy())), 1e-4))
        norm_err = val_err / scale
        loops[name] = {
            "target": spec["target"],
            "training_sd": float(train[spec["target"]].std()),
            "inputs": cols,
            "coef": reg.coef_.tolist(),
            "intercept": float(reg.intercept_),
            "scale": scale,
            "threshold": float(np.quantile(norm_err, 0.995)),
        }
    return {"signals": SLIDE_SIGNALS, "loops": loops}


def score_loops(model: dict, frame: pd.DataFrame) -> pd.DataFrame:
    """Compute normalized per-loop residual scores for a telemetry dataframe."""
    scores = {}
    for name, spec in model["loops"].items():
        x = frame[spec["inputs"]].to_numpy(dtype=float)
        pred = x @ np.asarray(spec["coef"]) + spec["intercept"]
        err = np.abs(frame[spec["target"]].to_numpy(dtype=float) - pred) / spec["scale"]
        scores[name] = err / max(spec["threshold"], 1e-6)
    return pd.DataFrame(scores, index=frame.index)


def assess_security(model: dict, sample: dict[str, float]) -> dict:
    """Evaluate a single SLIDe reading for cyber/control-loop anomalies and loop isolation."""
    if set(sample) != set(model["signals"]):
        raise ValueError("Expected complete 19 SLIDe steam-line signals")
    row = pd.DataFrame([{k: float(sample[k]) for k in model["signals"]}])
    ratios = score_loops(model, row).iloc[0].to_dict()
    max_ratio = float(max(ratios.values()))
    total = sum(ratios.values()) or 1.0
    isolation = {k: round(float(v / total), 4) for k, v in ratios.items()}
    top_loop = max(ratios, key=ratios.get)
    detected = int(max_ratio > 1.0)
    return {
        "benchmark": "LG-D06 SLIDe OT security",
        "cyber_or_loop_alert": detected,
        "status": "intrusion_or_loop_fault" if detected else "nominal",
        "max_threshold_ratio": round(max_ratio, 4),
        "suspected_loop": top_loop if detected else None,
        "loop_isolation_shares": isolation,
        "action": f"Verify controller integrity, setpoint authority, and actuator tracking on {top_loop}."
        if detected else "Control-loop physics match baseline.",
    }


def evaluate_security(model: dict, test: pd.DataFrame) -> dict:
    """Evaluate false alarms on clean SLIDe test telemetry and detection/isolation on injected cyber spoofs."""
    clean_scores = score_loops(model, test)
    clean_alarms = (clean_scores.max(axis=1) > 1.0).to_numpy()
    far = float(clean_alarms.mean())

    attacked = test.copy().reset_index(drop=True)
    y_true = np.zeros(len(attacked), dtype=int)
    true_loops: list[str | None] = [None] * len(attacked)
    loop_keys = list(LOOP_MODELS)
    for i, start in enumerate(range(120, len(attacked) - 120, 600)):
        loop = loop_keys[i % len(loop_keys)]
        target_col = LOOP_MODELS[loop]["target"]
        # Simulate SP/PV cyber spoofing or controller manipulation (~6 SD shift on target loop variable).
        shift = 6.0 * max(model["loops"][loop]["training_sd"], 0.5)
        attacked.loc[start:start + 59, target_col] += shift
        y_true[start:start + 60] = 1
        for idx in range(start, start + 60):
            true_loops[idx] = loop

    atk_scores = score_loops(model, attacked)
    preds = (atk_scores.max(axis=1) > 1.0).to_numpy().astype(int)
    pred_loops = atk_scores.idxmax(axis=1).tolist()
    detected_atk = [i for i, (yt, yp) in enumerate(zip(y_true, preds)) if yt == 1 and yp == 1]
    loop_acc = float(np.mean([pred_loops[i] == true_loops[i] for i in detected_atk])) if detected_atk else 0.0

    return {
        "source": "LG-D06 SLIDe steam-line baseline",
        "test_rows": int(len(test)),
        "clean_false_alarm_rate": far,
        "injected_cyber_true_detection_rate": float(recall_score(y_true, preds)),
        "injected_cyber_precision": float(precision_score(y_true, preds, zero_division=0)),
        "loop_isolation_accuracy_given_detection": loop_acc,
        "example_nominal": test.iloc[0][SLIDE_SIGNALS].to_dict(),
    }


def main():
    raw_path = ROOT / "data/raw/LG-D06/example_data.csv"
    df = pd.read_csv(raw_path, sep=";")
    n = len(df)
    a, b = n * 70 // 100, n * 85 // 100
    model = fit_security_monitor(df.iloc[:a], df.iloc[a:b])
    report = evaluate_security(model, df.iloc[b:])
    OUT.mkdir(exist_ok=True)
    REPORT.mkdir(exist_ok=True)
    (OUT / "security.json").write_text(json.dumps(model), encoding="utf-8")
    (REPORT / "security_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "example_nominal"}, indent=2))


if __name__ == "__main__":
    main()
