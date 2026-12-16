from pydantic import BaseModel, ConfigDict, Field


class Scenario(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    steam_tph: float = Field(default=10, gt=0)
    enthalpy_rise_kj_kg: float = Field(default=2450, gt=0)
    fuel_lhv_mj_kg: float = Field(default=25, gt=0)
    current_efficiency: float = Field(default=.78, gt=0, le=1)
    alternative_efficiency: float = Field(default=.85, gt=0, le=1)
    fuel_inr_kg: float = Field(default=8, ge=0)
    annual_hours: float = Field(default=8000, gt=0, le=8784)
    emission_kg_co2_per_kg: float | None = Field(default=None, ge=0)


def compare(s: Scenario):
    duty = s.steam_tph * s.enthalpy_rise_kj_kg
    base = duty / (s.current_efficiency * s.fuel_lhv_mj_kg)
    alternative = duty / (s.alternative_efficiency * s.fuel_lhv_mj_kg)
    saved = (base - alternative) * s.annual_hours
    return {"basis": "Illustrative constant steam duty; assumed efficiencies",
            "thermal_output_mj_h": duty, "current_fuel_kg_h": base,
            "alternative_fuel_kg_h": alternative, "current_cost_inr_h": base * s.fuel_inr_kg,
            "fuel_saved_kg_year": saved, "gross_savings_inr_year": saved * s.fuel_inr_kg,
            "avoided_co2_kg_year": None if s.emission_kg_co2_per_kg is None else saved * s.emission_kg_co2_per_kg}
