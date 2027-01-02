"""LG-D02 process response surrogate and CoolProp thermodynamic validation."""
import json
from zipfile import ZipFile

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score

from .data import OUT, REPORT, ROOT
from .physics import direct_efficiency, steam_properties

PROCESS_INPUTS = [
    "Main steam flow (t/h)",
    "Main steam temperature (boiler side) (℃)",
    "Main steam pressure (boiler side) (Mpa)",
    "Feedwater temperature (℃)",
    "Flue gas temperature (℃)",
    "Boiler oxygen level (%)",
    "HHV (Kcal/Kg)",
]
TARGETS = ["Boiler Eff (%)", "Coal Flow (t/h)"]


def load_d02() -> pd.DataFrame:
    """Load and chronologically sort the LG-D02 boiler/turbine dataset."""
    with ZipFile(ROOT / "data/raw/LG-D02/download.zip") as archive:
        with archive.open("industrial_dataset.csv") as stream:
            df = pd.read_csv(stream)
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], errors="raise")
    return df.sort_values("Timestamp").reset_index(drop=True)


def evaluate_coolprop_agreement(frame: pd.DataFrame) -> dict:
    """Compare CoolProp water/steam enthalpy against LG-D02 recorded inlet enthalpy."""
    sample = frame.iloc[::50].reset_index(drop=True)
    computed_h, computed_dh, computed_eff = [], [], []
    for row in sample.itertuples(index=False):
        props = steam_properties(
            steam_temp_c=float(getattr(row, "_2", row[2])),
            steam_pressure_mpa=float(row[3]),
            feedwater_temp_c=float(row[7]),
            feedwater_pressure_mpa=float(row[17]),
        ) if False else steam_properties(
            steam_temp_c=float(row[sample.columns.get_loc("Main steam temperature (boiler side) (℃)")]),
            steam_pressure_mpa=float(row[sample.columns.get_loc("Main steam pressure (boiler side) (Mpa)")]),
            feedwater_temp_c=float(row[sample.columns.get_loc("Feedwater temperature (℃)")]),
            feedwater_pressure_mpa=float(row[sample.columns.get_loc("Feedwater pressure (MPa)")]),
        )
        computed_h.append(props["steam_enthalpy_kj_kg"])
        computed_dh.append(props["enthalpy_rise_kj_kg"])
        lhv_mj_kg = float(row[sample.columns.get_loc("HHV (Kcal/Kg)")]) * 0.004184 * 0.94
        computed_eff.append(100.0 * direct_efficiency(
            steam_tph=float(row[sample.columns.get_loc("Main steam flow (t/h)")]),
            enthalpy_rise_kj_kg=props["enthalpy_rise_kj_kg"],
            fuel_kg_h=float(row[sample.columns.get_loc("Coal Flow (t/h)")]) * 1000.0,
            fuel_lhv_mj_kg=lhv_mj_kg,
        ))
    recorded_h = sample["Entalphy inlet MS (kj/kg)"].to_numpy(dtype=float)
    return {
        "samples_checked": int(len(sample)),
        "mean_coolprop_ms_enthalpy_kj_kg": float(np.mean(computed_h)),
        "mean_recorded_ms_enthalpy_kj_kg": float(np.mean(recorded_h)),
        "enthalpy_mae_kj_kg": float(mean_absolute_error(recorded_h, computed_h)),
        "mean_direct_efficiency_pct_approx_lhv": float(np.mean(computed_eff)),
        "mean_recorded_boiler_eff_pct": float(sample["Boiler Eff (%)"].mean()),
    }


def simulate_process_response(bundle: dict, params: dict[str, float]) -> dict:
    """Predict boiler efficiency, fuel flow, and CoolProp steam properties for operating inputs."""
    inputs = bundle["inputs"]
    row = [[float(params[col]) for col in inputs]]
    eff_pct = float(bundle["eff_model"].predict(row)[0])
    coal_tph = float(bundle["coal_model"].predict(row)[0])
    props = steam_properties(
        steam_temp_c=float(params["Main steam temperature (boiler side) (℃)"]),
        steam_pressure_mpa=float(params["Main steam pressure (boiler side) (Mpa)"]),
        feedwater_temp_c=float(params["Feedwater temperature (℃)"]),
    )
    return {
        "predicted_boiler_efficiency_pct": round(eff_pct, 3),
        "predicted_coal_flow_tph": round(coal_tph, 3),
        "steam_enthalpy_kj_kg": round(props["steam_enthalpy_kj_kg"], 2),
        "enthalpy_rise_kj_kg": round(props["enthalpy_rise_kj_kg"], 2),
        "superheat_c": round(props["superheat_c"], 2),
    }


def main():
    df = load_d02()
    n = len(df)
    a, b = n * 70 // 100, n * 85 // 100
    train, test = df.iloc[:a], df.iloc[b:]

    x_tr = train[PROCESS_INPUTS].to_numpy(dtype=float)
    x_te = test[PROCESS_INPUTS].to_numpy(dtype=float)
    eff_model = RandomForestRegressor(n_estimators=48, max_depth=12, random_state=42, n_jobs=2).fit(x_tr, train["Boiler Eff (%)"])
    coal_model = RandomForestRegressor(n_estimators=48, max_depth=12, random_state=42, n_jobs=2).fit(x_tr, train["Coal Flow (t/h)"])

    eff_pred = eff_model.predict(x_te)
    coal_pred = coal_model.predict(x_te)
    coolprop_check = evaluate_coolprop_agreement(test)

    bundle = {"inputs": PROCESS_INPUTS, "eff_model": eff_model, "coal_model": coal_model,
              "defaults": train[PROCESS_INPUTS].median().to_dict()}
    OUT.mkdir(exist_ok=True)
    REPORT.mkdir(exist_ok=True)
    tmp = OUT / "twin.tmp"
    joblib.dump(bundle, tmp)
    tmp.replace(OUT / "twin.joblib")

    report = {
        "source": "LG-D02 power-plant boiler & steam turbine (70/15/15 chronological split)",
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "efficiency_test_mae_pct": float(mean_absolute_error(test["Boiler Eff (%)"], eff_pred)),
        "efficiency_test_r2": float(r2_score(test["Boiler Eff (%)"], eff_pred)),
        "coal_flow_test_mae_tph": float(mean_absolute_error(test["Coal Flow (t/h)"], coal_pred)),
        "coal_flow_test_r2": float(r2_score(test["Coal Flow (t/h)"], coal_pred)),
        "coolprop_verification": coolprop_check,
        "default_inputs": bundle["defaults"],
    }
    (REPORT / "twin_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "default_inputs"}, indent=2))


if __name__ == "__main__":
    main()
