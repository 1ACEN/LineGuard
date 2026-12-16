"""Thermodynamic properties and boiler efficiency calculations via CoolProp."""
from CoolProp.CoolProp import PropsSI


def steam_properties(steam_temp_c: float, steam_pressure_mpa: float,
                     feedwater_temp_c: float, feedwater_pressure_mpa: float | None = None) -> dict:
    """Compute water/steam specific enthalpies, saturation margin, and enthalpy rise (kJ/kg)."""
    p_steam_pa = steam_pressure_mpa * 1e6
    p_feed_pa = (feedwater_pressure_mpa if feedwater_pressure_mpa is not None else steam_pressure_mpa * 1.08) * 1e6
    t_steam_k = steam_temp_c + 273.15
    t_feed_k = feedwater_temp_c + 273.15

    t_sat_k = PropsSI("T", "P", p_steam_pa, "Q", 1, "Water")
    h_steam_kj_kg = PropsSI("H", "P", p_steam_pa, "T", t_steam_k, "Water") / 1000.0
    s_steam_kj_kg_k = PropsSI("S", "P", p_steam_pa, "T", t_steam_k, "Water") / 1000.0
    h_feed_kj_kg = PropsSI("H", "P", p_feed_pa, "T", t_feed_k, "Water") / 1000.0

    return {
        "steam_enthalpy_kj_kg": float(h_steam_kj_kg),
        "steam_entropy_kj_kg_k": float(s_steam_kj_kg_k),
        "feedwater_enthalpy_kj_kg": float(h_feed_kj_kg),
        "enthalpy_rise_kj_kg": float(h_steam_kj_kg - h_feed_kj_kg),
        "saturation_temp_c": float(t_sat_k - 273.15),
        "superheat_c": float(steam_temp_c - (t_sat_k - 273.15)),
    }


def direct_efficiency(steam_tph: float, enthalpy_rise_kj_kg: float,
                      fuel_kg_h: float, fuel_lhv_mj_kg: float) -> float:
    """Compute direct boiler thermal efficiency (useful steam heat / fuel LHV input)."""
    # 1 t/h * kJ/kg = 1e3 kg/h * kJ/kg = 1 MJ/h; denominator is fuel kg/h * MJ/kg = MJ/h.
    return float(steam_tph * enthalpy_rise_kj_kg / (fuel_kg_h * fuel_lhv_mj_kg))


def excess_air_percent(flue_o2_pct: float) -> float:
    """Estimate combustion excess air percentage from dry flue-gas O2%."""
    o2 = max(0.0, min(flue_o2_pct, 20.5))
    return float(100.0 * o2 / (21.0 - o2))


def indirect_dry_flue_loss_percent(flue_gas_temp_c: float, ambient_temp_c: float, flue_o2_pct: float) -> float:
    """Siegert-style approximate dry flue-gas heat loss percentage for diagnostic guidance."""
    excess = excess_air_percent(flue_o2_pct) / 100.0
    co2_equiv = max(4.0, 18.5 / (1.0 + excess))
    return float(max(0.0, 0.52 * (flue_gas_temp_c - ambient_temp_c) / co2_equiv))
