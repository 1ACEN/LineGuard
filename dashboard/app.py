"""LineGuard Industrial Command Centre — Streamlit dashboard."""
import os

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API = os.getenv("LINEGUARD_API", "http://127.0.0.1:8765")
st.set_page_config(page_title="LineGuard | Boiler operations", layout="wide")


def call(path, payload=None, **params):
    try:
        response = (
            requests.get(API + path, params=params, timeout=12)
            if payload is None
            else requests.post(API + path, json=payload, timeout=12)
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        st.error(f"Service unavailable for {path}. {exc}")
        st.stop()


def call_optional(path, payload=None, **params):
    try:
        response = (
            requests.get(API + path, params=params, timeout=8)
            if payload is None
            else requests.post(API + path, json=payload, timeout=8)
        )
        if response.status_code == 200:
            return response.json()
    except requests.RequestException:
        return None
    return None


st.sidebar.title("LineGuard")
page = st.sidebar.radio(
    "Workspace",
    ["Boiler operations", "Incident review", "Fuel economics", "Fault simulation", "Model performance"],
)
st.sidebar.caption("Historical replay · Zhejiang boiler · LG-D01..LG-D06")

if page in ("Boiler operations", "Incident review"):
    total = call("/replay", count=1)["total"]
    offset = st.sidebar.slider("Replay start sample", 0, total - 240, 0)
    data = call("/replay", offset=offset)
    trace = pd.DataFrame(data["trace"])
    scenario = st.sidebar.selectbox("Telemetry scenario", ["historical", "missing", "frozen", "bias", "offset"])
    reliability = call("/reliability", offset=offset + 180, scenario=scenario)
    st.title(page)
    st.caption(f"{trace.date.iloc[0]}  —  {trace.date.iloc[-1]} · Source clock")
    assessment = call("/predict/anomaly", {"sensors": data["last_reading"]})
    if scenario != "historical":
        reliability["guidance_available"] = False
    future = (call("/predict/forecast", {"temperature_c": trace.temperature_c.tail(24).tolist(),
                                         "replay_offset": offset+239})
              if reliability["guidance_available"] else None)
    incident_list = call("/incidents")
    subs = call_optional("/subsystems", offset=offset + 239)

    if not reliability["guidance_available"]:
        st.warning(
            f"Replay check: {reliability['status']}. Guidance suspended for this window. The chart shows source readings."
        )

    if page == "Boiler operations":
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Outlet temperature", f"{trace.temperature_c.iloc[-1]:.2f} °C")
        c2.metric(
            "One-minute forecast",
            f"{future['temperature_c']:.2f} °C" if reliability["guidance_available"] else "Suspended",
        )
        if future and "prediction_interval90_c" in future:
            low, high = future["prediction_interval90_c"]
            st.caption(f"Adaptive 90% prediction interval · {low:.2f}–{high:.2f} °C")
        c3.metric("Telemetry", reliability["status"].title())
        c4.metric("Correlated incidents", len(incident_list))

        fig = go.Figure()
        for key, label, color in [
            ("temperature_c", "Recorded", "#27a594"),
            ("forecast_c", "Forecast at target time", "#eea13c"),
        ]:
            fig.add_scatter(x=trace.date, y=trace[key], name=label, line={"color": color, "width": 2})
        fig.update_layout(yaxis_title="Outlet temperature (°C)", height=400, legend={"orientation": "h"})
        st.plotly_chart(fig, width="stretch")
        st.caption("Forecasts use the preceding 24 samples. Each prediction is aligned to its target timestamp.")

        if subs:
            st.subheader("Equipment subsystem status")
            st.dataframe(pd.DataFrame(subs["subsystems"])[["subsystem", "status", "residual_share"]], hide_index=True)

        with st.expander("Thermodynamic efficiency calculator (CoolProp)"):
            t1, t2, t3 = st.columns(3)
            s_tph = t1.number_input("Steam flow (t/h)", min_value=0.1, value=10.0)
            s_temp = t1.number_input("Steam temp (°C)", min_value=120.0, max_value=680.0, value=540.0)
            s_pres = t2.number_input("Steam pressure (MPa)", min_value=0.2, max_value=28.0, value=9.4)
            f_temp = t2.number_input("Feedwater temp (°C)", min_value=10.0, max_value=320.0, value=180.0)
            fuel_kg = t3.number_input("Fuel flow (kg/h)", min_value=1.0, value=1380.0)
            lhv_mj = t3.number_input("Fuel LHV (MJ/kg)", min_value=1.0, value=25.0)
            flue_t = t1.number_input("Flue gas temp (°C)", min_value=30.0, max_value=500.0, value=145.0)
            flue_o2 = t2.number_input("Flue O2 (%)", min_value=0.0, max_value=20.0, value=3.5)
            eff = call_optional(
                "/calculate/efficiency",
                {
                    "steam_tph": s_tph,
                    "steam_temp_c": s_temp,
                    "steam_pressure_mpa": s_pres,
                    "feedwater_temp_c": f_temp,
                    "fuel_kg_h": fuel_kg,
                    "fuel_lhv_mj_kg": lhv_mj,
                    "flue_gas_temp_c": flue_t,
                    "flue_o2_pct": flue_o2,
                },
            )
            if eff:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Direct efficiency", f"{eff['efficiency_fraction']:.1%}")
                m2.metric("Enthalpy rise", f"{eff['enthalpy_rise_kj_kg']:.1f} kJ/kg")
                m3.metric("Superheat margin", f"{eff['thermodynamics']['superheat_c']:.1f} °C")
                m4.metric("Dry flue loss / Excess air", f"{eff['dry_flue_loss_pct']:.1f}% / {eff['excess_air_pct']:.0f}%")
    else:
        st.subheader("Latest source reading")
        k1, k2, k3 = st.columns(3)
        k1.metric("Status", assessment["status"].title())
        k2.metric("Affected subsystem", assessment.get("subsystem_label", "Unmapped"))
        k3.metric("Diagnostic uncertainty", f"{assessment.get('uncertainty', 0.0):.0%}")
        if "probable_cause" in assessment:
            st.write(f"**Probable cause:** {assessment['probable_cause']}")
        st.dataframe(pd.DataFrame(assessment["evidence"]), hide_index=True)
        if reliability["guidance_available"]:
            st.info(assessment.get("recommendation", assessment["action"]))
        st.subheader("Correlated excursions across the held-out period")
        st.dataframe(pd.DataFrame(incident_list), hide_index=True)

elif page == "Fuel economics":
    st.title("Fuel economics & process digital twin")
    st.caption("Illustrative annual gross savings at constant steam demand. Enter the assumptions for your scenario.")
    left, right = st.columns(2)
    steam = left.number_input("Steam production (t/h)", min_value=0.1, value=10.0)
    current = left.number_input("Current efficiency (%)", min_value=1.0, max_value=100.0, value=78.0)
    alternative = left.number_input("Alternative efficiency (%)", min_value=1.0, max_value=100.0, value=85.0)
    lhv = right.number_input("Fuel heating value (MJ/kg)", min_value=0.1, value=25.0)
    rise = right.number_input("Steam enthalpy rise (kJ/kg)", min_value=1.0, value=2450.0)
    price = right.number_input("Fuel price (₹/kg)", min_value=0.0, value=8.0)
    hours = right.number_input("Annual operating hours", min_value=1, max_value=8784, value=8000)
    outcome = call(
        "/simulate",
        {
            "steam_tph": steam,
            "enthalpy_rise_kj_kg": rise,
            "fuel_lhv_mj_kg": lhv,
            "current_efficiency": current / 100,
            "alternative_efficiency": alternative / 100,
            "annual_hours": hours,
            "fuel_inr_kg": price,
        },
    )
    a, b = st.columns(2)
    a.metric("Annual gross fuel savings", f"₹{outcome['gross_savings_inr_year']/100000:,.2f} lakh")
    b.metric("Annual fuel reduction", f"{outcome['fuel_saved_kg_year']/1000:,.1f} t")
    st.caption("Excludes capital and implementation costs. Alternative efficiency requires engineering validation.")

    with st.expander("Compare a constrained two-fuel scenario (Pyomo / LP)"):
        st.caption("Illustrative compatible fuels. Supply limits, emission factors and performance require site verification.")
        options = st.data_editor(
            pd.DataFrame([
                {"name": "Fuel A", "lhv_mj_kg": lhv, "efficiency": current / 100, "price_inr_kg": price, "emission_kg_co2_kg": 2.4, "available_kg_h": 2000.0},
                {"name": "Fuel B", "lhv_mj_kg": 30.0, "efficiency": alternative / 100, "price_inr_kg": 12.0, "emission_kg_co2_kg": 1.8, "available_kg_h": 2000.0},
            ]),
            hide_index=True,
        )
        cap = st.number_input("Scenario carbon cap (kg CO2/h)", min_value=0.0, value=2500.0)
        if st.button("Evaluate fuel allocation"):
            optimum = call(
                "/optimize",
                {
                    "steam_tph": steam,
                    "enthalpy_rise_kj_kg": rise,
                    "carbon_cap_kg_h": cap,
                    "fuels": options.to_dict("records"),
                },
            )
            if optimum["feasible"]:
                st.dataframe(pd.DataFrame(optimum["fuel_allocation"]), hide_index=True)
                st.write(f"Modelled hourly fuel cost INR {optimum['cost_inr_h']:,.0f} ({optimum.get('solver', 'lp')})")
            else:
                st.warning("The stated limits cannot supply the requested steam duty.")

    twin_bench = call_optional("/benchmarks/twin")
    if twin_bench:
        with st.expander("LG-D02 process response what-if simulator"):
            st.caption(
                f"Trained on LG-D02 chronological split (eff test MAE {twin_bench['efficiency_test_mae_pct']:.3f}%, "
                f"CoolProp enthalpy MAE {twin_bench['coolprop_verification']['enthalpy_mae_kj_kg']:.2f} kJ/kg)."
            )
            defaults = twin_bench["default_inputs"]
            twin_df = st.data_editor(pd.DataFrame([defaults]), hide_index=True)
            twin_out = call_optional("/simulate/twin", {"inputs": twin_df.iloc[0].to_dict()})
            if twin_out:
                x1, x2, x3 = st.columns(3)
                x1.metric("Predicted boiler efficiency", f"{twin_out['predicted_boiler_efficiency_pct']:.2f}%")
                x2.metric("Predicted coal flow", f"{twin_out['predicted_coal_flow_tph']:.2f} t/h")
                x3.metric("CoolProp enthalpy rise", f"{twin_out['enthalpy_rise_kj_kg']:.1f} kJ/kg")

elif page == "Fault simulation":
    st.title("Fault diagnosis, severity & OT security")
    bench = call("/benchmarks/fault")
    st.caption("LG-D03 · Simulated shipboard steam plant · Independent 24-run test campaign")
    c1, c2 = st.columns(2)
    c1.metric("Scaling held-out macro-F1 (RF)", f"{bench['test_macro_f1']:.3f}")
    if "1D CNN" in bench["models"]:
        c2.metric("1D CNN test macro-F1", f"{bench['models']['1D CNN']['test_macro_f1']:.3f}")
    st.write("Edit one simulated observation to inspect the classifier response.")
    signals = st.data_editor(pd.DataFrame([bench["example"]]), hide_index=True)
    result = call("/predict/fault", {"sensors": signals.iloc[0].to_dict()})
    st.metric("Model probability of scaling", f"{result['model_probability']:.1%}")

    multi = call_optional("/predict/multifault", {"sensors": signals.iloc[0].to_dict()})
    if multi:
        st.subheader("All-30 fault modes & degradation proxy")
        m1, m2 = st.columns(2)
        m1.metric("Predicted degradation index", f"{multi['predicted_degradation_index']:.3f}")
        m2.metric("Mean fault entropy (uncertainty)", f"{multi['mean_binary_entropy']:.3f} bits")
        st.dataframe(pd.DataFrame(multi["top_faults"]), hide_index=True)

    st.subheader("Average feature contributions")
    st.caption("Mean absolute SHAP values over the first 128 sampled test observations.")
    st.bar_chart(pd.Series(bench["mean_absolute_shap_first_128"]).sort_values(ascending=False).head(6))

    sev_bench = call_optional("/benchmarks/severity")
    if sev_bench:
        st.subheader("LG-D04 LBNL fault family & severity")
        st.caption(f"17 simulated boiler plant scenarios · Test macro-F1 {sev_bench['test_macro_f1']:.3f} · Severity MAE {sev_bench['severity_test_mae']:.3f}")
        sev_df = st.data_editor(pd.DataFrame([sev_bench["example_fouling"]]), hide_index=True)
        sev_out = call_optional("/predict/severity", {"sensors": sev_df.iloc[0].to_dict()})
        if sev_out:
            s1, s2, s3 = st.columns(3)
            s1.metric("Fault family", sev_out["predicted_fault_family"])
            s2.metric("Confidence", f"{sev_out['confidence']:.1%}")
            s3.metric("Estimated severity", f"{sev_out['estimated_severity']:.2f}")

    sec_bench = call_optional("/benchmarks/security")
    if sec_bench:
        st.subheader("LG-D06 SLIDe OT security & cyber-loop isolation")
        st.caption(
            f"Clean FAR {sec_bench['clean_false_alarm_rate']:.2%} · Injected cyber TDR "
            f"{sec_bench['injected_cyber_true_detection_rate']:.1%} · Loop isolation accuracy "
            f"{sec_bench['loop_isolation_accuracy_given_detection']:.1%}"
        )
        spoof = st.checkbox("Inject simulated +25 °C setpoint/sensor spoof on superheater loop 4.2 (TS42)")
        sample_sec = dict(sec_bench["example_nominal"])
        if spoof:
            sample_sec["TS42"] += 25.0
        sec_out = call_optional("/predict/security", {"sensors": sample_sec})
        if sec_out:
            o1, o2, o3 = st.columns(3)
            o1.metric("OT status", sec_out["status"])
            o2.metric("Suspected control loop", sec_out["suspected_loop"] or "None")
            o3.metric("Peak threshold ratio", f"{sec_out['max_threshold_ratio']:.2f}x")
            st.caption(sec_out["action"])

else:
    m = call("/models")
    st.title("Model performance & AIOps")
    st.caption(f"Bundle {m['version']} · Chronological 70 / 15 / 15 split · LG-D01")
    gates = call_optional("/benchmarks/gates")
    if gates:
        st.subheader("Automated MLflow promotion gates")
        st.write("All gates passed:" if gates["all_passed"] else "Gate check failed:", gates["all_passed"])
        st.dataframe(pd.DataFrame([{"gate": k, "passed": v} for k, v in gates["gates"].items()]), hide_index=True)

    st.subheader("One-minute temperature forecasting")
    st.dataframe(pd.DataFrame(m["forecast_scores"]).T)
    if "series_diagnostics" in m:
        st.caption(
            f"Statsmodels ADF p-value: {m['series_diagnostics']['adf_pvalue']:.4f} · "
            f"1-min autocorrelation: {m['series_diagnostics']['lag1_autocorr_1min']:.4f}"
        )

    st.subheader("Injected sensor-offset benchmark")
    st.dataframe(pd.DataFrame(m["anomaly_injection_benchmark"]).T)
    st.caption("Unmodified samples have unknown fault status. Alarm fraction measures alert volume.")

    st.subheader("Neural forecasting benchmarks (incl. Transformer & Sensor GNN)")
    deep = call("/benchmarks/deep")
    st.dataframe(pd.DataFrame({k: v for k, v in deep.items() if k != "autoencoder"}).T)

    drift_mode = st.selectbox("AIOps sensor drift scenario (KS / Wasserstein)", ["historical", "bias", "regime_shift"])
    drift = call_optional("/aiops/drift", scenario=drift_mode)
    if drift:
        d1, d2, d3 = st.columns(3)
        d1.metric("Drift engine", drift["engine"])
        d2.metric("Drifted sensors", f"{drift['drifted_columns_count']} / {drift['columns_checked']}")
        d3.metric("Dataset drift", "Detected" if drift["dataset_drift_detected"] else "Nominal")
