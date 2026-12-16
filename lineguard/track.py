"""Automated model evaluation gates and MLflow tracking / promotion."""
import json
import os

import mlflow

from .data import OUT, REPORT


def evaluate_promotion_gates() -> dict:
    """Verify every model against the LineGuard acceptance gates before MLflow promotion."""
    bench = json.loads((REPORT / "benchmark.json").read_text(encoding="utf-8"))
    fault = json.loads((REPORT / "fault_benchmark.json").read_text(encoding="utf-8"))
    gates = {
        "forecast_beats_persistence": (
            bench["forecast_scores"][bench["forecast_selected"]]["test_mae"]
            < bench["forecast_scores"]["persistence"]["test_mae"]
        ),
        "pca_injected_recall_above_90": (
            bench["anomaly_injection_benchmark"]["PCA"]["injected_recall"] >= 0.90
        ),
        "unmodified_alarm_below_5pct": (
            bench["anomaly_injection_benchmark"]["PCA"]["unmodified_alarm_fraction"] < 0.05
        ),
        "fault_beats_majority": (
            fault["test_macro_f1"] > fault["majority_test_macro_f1"]
        ),
    }
    if (REPORT / "severity_benchmark.json").exists():
        sev = json.loads((REPORT / "severity_benchmark.json").read_text(encoding="utf-8"))
        gates["severity_macro_f1_above_70"] = sev["test_macro_f1"] >= 0.70
    if (REPORT / "security_benchmark.json").exists():
        sec = json.loads((REPORT / "security_benchmark.json").read_text(encoding="utf-8"))
        gates["security_cyber_tdr_above_90"] = sec["injected_cyber_true_detection_rate"] >= 0.90
        gates["security_clean_far_below_5pct"] = sec["clean_false_alarm_rate"] < 0.05
    if (REPORT / "twin_benchmark.json").exists():
        twin = json.loads((REPORT / "twin_benchmark.json").read_text(encoding="utf-8"))
        gates["twin_efficiency_mae_below_0_5pct"] = twin["efficiency_test_mae_pct"] < 0.5

    return {"all_passed": all(gates.values()), "gates": gates}


def main():
    gate_report = evaluate_promotion_gates()
    (REPORT / "promotion_gates.json").write_text(json.dumps(gate_report, indent=2), encoding="utf-8")

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///" + (OUT / "tracking.db").as_posix()))
    mlflow.set_experiment("LineGuard boiler benchmarks")
    version = (OUT / "current").read_text().strip()
    with mlflow.start_run(run_name=version):
        mlflow.set_tags({"bundle": version, "source": "LG-D01..LG-D06", "split": "chronological or run grouped",
                         "gates_passed": str(gate_report["all_passed"])})
        report = json.loads((REPORT / "benchmark.json").read_text(encoding="utf-8"))
        mlflow.log_params({"forecast": report["forecast_selected"], "horizon_s": report["horizon_seconds"]})
        for name, values in report["forecast_scores"].items():
            mlflow.log_metrics({f"{name} {key}": value for key, value in values.items()})
        for name in [
            "benchmark.json", "deep_benchmark.json", "fault_benchmark.json",
            "multifault_benchmark.json", "severity_benchmark.json", "security_benchmark.json",
            "twin_benchmark.json", "promotion_gates.json",
        ]:
            path = REPORT / name
            if path.exists():
                mlflow.log_artifact(str(path))
        mlflow.log_artifact(str(OUT / version / "model.json"), artifact_path="bundle")
        client = mlflow.MlflowClient()
        name = "LineGuard-Boiler"
        from mlflow.exceptions import MlflowException

        try:
            client.create_registered_model(name)
        except MlflowException as exc:
            if exc.error_code != "RESOURCE_ALREADY_EXISTS":
                raise
        registered = client.create_model_version(
            name, mlflow.get_artifact_uri("bundle"), run_id=mlflow.active_run().info.run_id
        )
        client.set_model_version_tag(name, registered.version, "bundle", version)
        client.set_model_version_tag(name, registered.version, "gates_passed", str(gate_report["all_passed"]))
        if gate_report["all_passed"]:
            client.set_registered_model_alias(name, "demo", registered.version)
            client.set_registered_model_alias(name, "production", registered.version)
        else:
            raise RuntimeError(f"Model promotion blocked by failed gates: {gate_report['gates']}")
    print(json.dumps(gate_report, indent=2))


if __name__ == "__main__":
    main()
