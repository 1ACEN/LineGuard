"""Constrained boiler fuel & multi-cost optimization using Pyomo (with SciPy LP fallback)."""
from pydantic import BaseModel, ConfigDict, Field


class Fuel(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    name: str = Field(min_length=1)
    lhv_mj_kg: float = Field(gt=0)
    efficiency: float = Field(gt=0, le=1)
    price_inr_kg: float = Field(ge=0)
    emission_kg_co2_kg: float = Field(ge=0)
    available_kg_h: float = Field(gt=0)


class Allocation(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    steam_tph: float = Field(gt=0)
    enthalpy_rise_kj_kg: float = Field(gt=0)
    carbon_cap_kg_h: float = Field(ge=0)
    fuels: list[Fuel] = Field(min_length=1, max_length=16)


class PlantOptimization(BaseModel):
    """Full 5-cost objective: C_fuel + C_electricity + C_water + C_carbon + C_maintenance."""
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    steam_demand_tph: float = Field(gt=0)
    min_capacity_tph: float = Field(default=2.0, ge=0)
    max_capacity_tph: float = Field(default=25.0, gt=0)
    operating_temp_c: float = Field(default=540.0, ge=100, le=600)
    max_temp_c: float = Field(default=560.0, ge=100, le=620)
    operating_pressure_mpa: float = Field(default=9.5, gt=0, le=25)
    max_pressure_mpa: float = Field(default=12.0, gt=0, le=30)
    enthalpy_rise_kj_kg: float = Field(default=2450.0, gt=0)
    electricity_inr_kwh: float = Field(default=8.0, ge=0)
    aux_kwh_per_tonne_steam: float = Field(default=18.0, ge=0)
    water_inr_m3: float = Field(default=45.0, ge=0)
    makeup_water_fraction: float = Field(default=0.05, ge=0, le=1)
    carbon_price_inr_per_tonne: float = Field(default=1500.0, ge=0)
    maintenance_inr_per_h: float = Field(default=350.0, ge=0)
    carbon_cap_kg_h: float = Field(default=4000.0, ge=0)
    fuels: list[Fuel] = Field(min_length=1, max_length=16)


def _solve_pyomo(fuels: list[Fuel], required_mj_h: float, carbon_cap_kg_h: float,
                 carbon_price_inr_per_kg: float = 0.0) -> dict:
    """Solve fuel allocation via Pyomo + HiGHS."""
    import pyomo.environ as pyo

    model = pyo.ConcreteModel()
    idx = list(range(len(fuels)))
    model.I = pyo.Set(initialize=idx)
    model.x = pyo.Var(model.I, bounds=lambda _, i: (0.0, float(fuels[i].available_kg_h)))
    model.obj = pyo.Objective(
        expr=sum(
            model.x[i] * (fuels[i].price_inr_kg + carbon_price_inr_per_kg * fuels[i].emission_kg_co2_kg)
            for i in model.I
        ),
        sense=pyo.minimize,
    )
    model.duty = pyo.Constraint(
        expr=sum(model.x[i] * fuels[i].lhv_mj_kg * fuels[i].efficiency for i in model.I) == required_mj_h
    )
    model.carbon = pyo.Constraint(
        expr=sum(model.x[i] * fuels[i].emission_kg_co2_kg for i in model.I) <= carbon_cap_kg_h
    )
    solver = pyo.SolverFactory("appsi_highs")
    res = solver.solve(model)
    if str(res.solver.termination_condition).lower() != "optimal":
        return {"feasible": False, "reason": str(res.solver.termination_condition), "solver": "pyomo-highs"}
    xs = [float(pyo.value(model.x[i])) for i in idx]
    return {
        "feasible": True,
        "solver": "pyomo-highs",
        "x": xs,
    }


def _solve_scipy(fuels: list[Fuel], required_mj_h: float, carbon_cap_kg_h: float,
                 carbon_price_inr_per_kg: float = 0.0) -> dict:
    from scipy.optimize import linprog

    heat = [f.lhv_mj_kg * f.efficiency for f in fuels]
    emissions = [f.emission_kg_co2_kg for f in fuels]
    costs = [f.price_inr_kg + carbon_price_inr_per_kg * f.emission_kg_co2_kg for f in fuels]
    result = linprog(
        costs,
        A_eq=[heat],
        b_eq=[required_mj_h],
        A_ub=[emissions],
        b_ub=[carbon_cap_kg_h],
        bounds=[(0, f.available_kg_h) for f in fuels],
    )
    if not result.success:
        return {"feasible": False, "reason": result.message, "solver": "scipy-linprog"}
    return {"feasible": True, "solver": "scipy-linprog", "x": [float(v) for v in result.x]}


def _solve_dispatch(fuels: list[Fuel], required_mj_h: float, carbon_cap_kg_h: float,
                    carbon_price_inr_per_kg: float = 0.0) -> dict:
    try:
        return _solve_pyomo(fuels, required_mj_h, carbon_cap_kg_h, carbon_price_inr_per_kg)
    except Exception:
        return _solve_scipy(fuels, required_mj_h, carbon_cap_kg_h, carbon_price_inr_per_kg)


def allocate(s: Allocation) -> dict:
    """Solve the least-cost hourly fuel mix for fixed steam duty and carbon cap."""
    required_mj_h = s.steam_tph * s.enthalpy_rise_kj_kg
    solved = _solve_dispatch(s.fuels, required_mj_h, s.carbon_cap_kg_h)
    if not solved["feasible"]:
        return {"feasible": False, "reason": solved["reason"], "solver": solved["solver"]}
    xs = solved["x"]
    cost = sum(x * f.price_inr_kg for f, x in zip(s.fuels, xs))
    emissions = sum(x * f.emission_kg_co2_kg for f, x in zip(s.fuels, xs))
    return {
        "feasible": True,
        "solver": solved["solver"],
        "basis": "Scenario assumes compatible fuels and fixed individual efficiencies",
        "cost_inr_h": float(cost),
        "emissions_kg_h": float(emissions),
        "fuel_allocation": [{"fuel": f.name, "kg_h": float(x)} for f, x in zip(s.fuels, xs)],
    }


def optimize_plant(req: PlantOptimization) -> dict:
    """Minimize C_fuel + C_electricity + C_water + C_carbon + C_maintenance under plant bounds."""
    if not (req.min_capacity_tph <= req.steam_demand_tph <= req.max_capacity_tph):
        return {"feasible": False, "reason": "Steam demand violates boiler capacity bounds."}
    if req.operating_temp_c > req.max_temp_c or req.operating_pressure_mpa > req.max_pressure_mpa:
        return {"feasible": False, "reason": "Operating temperature or pressure exceeds approved limit."}

    required_mj_h = req.steam_demand_tph * req.enthalpy_rise_kj_kg
    carbon_inr_kg = req.carbon_price_inr_per_tonne / 1000.0
    solved = _solve_dispatch(req.fuels, required_mj_h, req.carbon_cap_kg_h, carbon_inr_kg)
    if not solved["feasible"]:
        return {"feasible": False, "reason": solved["reason"], "solver": solved["solver"]}

    xs = solved["x"]
    c_fuel = sum(x * f.price_inr_kg for f, x in zip(req.fuels, xs))
    emissions_kg_h = sum(x * f.emission_kg_co2_kg for f, x in zip(req.fuels, xs))
    c_carbon = emissions_kg_h * carbon_inr_kg
    c_electricity = req.steam_demand_tph * req.aux_kwh_per_tonne_steam * req.electricity_inr_kwh
    c_water = req.steam_demand_tph * req.makeup_water_fraction * req.water_inr_m3
    c_maintenance = req.maintenance_inr_per_h
    total = c_fuel + c_electricity + c_water + c_carbon + c_maintenance

    return {
        "feasible": True,
        "solver": solved["solver"],
        "total_operating_cost_inr_h": float(total),
        "cost_breakdown_inr_h": {
            "fuel": float(c_fuel),
            "electricity": float(c_electricity),
            "water": float(c_water),
            "carbon": float(c_carbon),
            "maintenance": float(c_maintenance),
        },
        "emissions_kg_h": float(emissions_kg_h),
        "fuel_allocation": [{"fuel": f.name, "kg_h": float(x)} for f, x in zip(req.fuels, xs)],
    }
