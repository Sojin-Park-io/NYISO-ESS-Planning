"""
inputs.py -- turn the data set into the arrays the planning model needs.

    from model.inputs import build_inputs
    X = build_inputs(cfg)          # cfg = model.config.DEFAULTS (+ changes)

Everything is a numpy array indexed by zone (Z, order A..K), representative generator (G), line (L),
interface group (I) and hour (T). The arrays are documented in ModelInputs below.
"""
import os
import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from load_data import load_all, network_2030, ZONES  # noqa: E402

# 2027-28 PBC tiers: NYCA load as a fraction of the baseline winter peak -> tier 1..5 (6 = no limit)
FUEL_TIER_EDGES = [1.0625, 1.0375, 1.0125, 0.9875, 0.9625]


@dataclass
class ModelInputs:
    zones: list                     # Z zone names
    ts: pd.DatetimeIndex            # T timestamps
    hours_scale: float              # 8760 / T (scales operating cost of a partial horizon to a year)
    demand: np.ndarray              # (Z, T) MW
    re_avail: np.ndarray            # (Z, T) MW available wind + solar + hydro (curtailment free)
    gen: pd.DataFrame               # G rows of GenAgg
    gen_zone: np.ndarray            # (G,) zone index
    pmax: np.ndarray                # (G, T) MW, seasonal capability
    cost: np.ndarray                # (G,) $/MWh on the primary fuel
    dual: np.ndarray                # (G,) bool: gas unit that can burn oil
    cost_oil: np.ndarray            # (G,) $/MWh on oil (only used where dual)
    co2: np.ndarray                 # (G,) t/MWh
    co2_oil: np.ndarray             # (G,)
    lines: pd.DataFrame
    line_from: np.ndarray           # (L,) zone index
    line_to: np.ndarray             # (L,)
    f_fwd: np.ndarray               # (L, T) MW limit from -> to
    f_rev: np.ndarray               # (L, T) MW limit to -> from
    groups: pd.DataFrame
    group_coef: np.ndarray          # (I, L) coefficient of each line flow in the interface group
    group_lim: np.ndarray           # (I,) MW
    # storage
    bat_p0: np.ndarray              # (Z,) existing battery MW
    bat_e0: np.ndarray              # (Z,) existing battery MWh
    ps_p: np.ndarray                # (Z,) existing pumped storage MW
    ps_e: np.ndarray                # (Z,)
    eta_bat: float                  # one-way efficiency, battery (sqrt of round trip)
    eta_ps: float
    c_p: float                      # $/MW-yr
    c_e: float                      # $/MWh-yr
    c_fix: np.ndarray               # (Z,) $/yr
    x_min: float
    x_max: np.ndarray               # (Z,) MW
    allow: np.ndarray               # (Z,) bool: new storage allowed
    tau_min: float
    tau_max: float
    goal_state: float               # MW or nan
    goal_zone: np.ndarray           # (Z,) MW, 0 = no goal
    voll: float
    # winter fuel availability
    fuel_hours: np.ndarray          # (Tf,) hour indices where the limit applies
    fuel_gas_cap: np.ndarray        # (Tf,) MW
    fuel_total_cap: np.ndarray      # (Tf,) MW
    fuel_gas_gen: np.ndarray        # (G,) bool: gas output counts (GAS, DUAL in fuel zones)
    fuel_oil_gen: np.ndarray        # (G,) bool: oil output counts (DUAL oil part, OIL in fuel zones)
    notes: list = field(default_factory=list)


def _sheet(D, book, sheet):
    df = D[book][sheet]
    return df.reset_index() if df.index.name in ("item", "zone", "scenario", "agg_id") else df


def build_inputs(cfg):
    D = load_all(os.path.join(ROOT, cfg["data_dir"]) if not os.path.isabs(cfg["data_dir"]) else cfg["data_dir"], fmt="csv")
    Z = list(ZONES); zi = {z: k for k, z in enumerate(Z)}
    notes = []

    # ---- time axis and demand ----------------------------------------------------------------------------------
    sc = _sheet(D, "DemData", "WinterScenarios").set_index("scenario")
    dem = D["DemData"][sc.loc[cfg["scenario"], "sheet"]]
    ts = dem.index if isinstance(dem.index, pd.DatetimeIndex) else pd.to_datetime(dem["timestamp"])
    sel = np.ones(len(ts), bool)
    if cfg["horizon"]:
        start, ndays = cfg["horizon"]
        t0 = pd.Timestamp(start); sel = np.asarray((ts >= t0) & (ts < t0 + pd.Timedelta(days=ndays)))
    ts = pd.DatetimeIndex(ts[sel]); T = len(ts)
    demand = dem[Z].values[sel].T.astype(float)
    re = D["REData"][cfg["re_sheet"]]
    re_avail = re[Z].values[sel].T.astype(float)
    assert re[Z].shape[0] == len(sel), "REData and DemData must both have 8760 rows"
    winter = np.isin(ts.month, cfg["winter_capability_months"])

    # ---- representative generators ------------------------------------------------------------------------------
    gen = _sheet(D, "GenAgg", "GenAgg").reset_index(drop=True)
    gz = gen.zone.map(zi).values
    pmax = np.where(winter[None, :], gen.pmax_winter_mw.values[:, None], gen.pmax_summer_mw.values[:, None])
    dual = (gen.fuel_class == "DUAL").values
    cost = gen.cost_c1_usd_per_mwh.values.astype(float)
    cost_oil = np.where(dual, gen.cost_c1_oil_usd_per_mwh.fillna(0).values, 0.0)
    co2 = gen.co2_t_per_mwh.fillna(0).values; co2_oil = np.where(dual, gen.co2_oil_t_per_mwh.fillna(0).values, 0.0)
    notes.append("generator costs use constant 2030 fuel prices (NYISO 2023-2042 Outlook forecast, annual mean) for every hour")

    # ---- network ------------------------------------------------------------------------------------------------
    lines, groups = network_2030(D)
    lines = lines.copy()
    lf = lines.from_zone.map(zi).values; lt = lines.to_zone.map(zi).values
    fw_s = lines.limit_fwd_mw.values.astype(float); rv_s = lines.limit_rev_mw.values.astype(float)
    fw_w = lines.get("limit_fwd_winter_mw", lines.limit_fwd_mw).fillna(lines.limit_fwd_mw).values.astype(float)
    rv_w = lines.get("limit_rev_winter_mw", lines.limit_rev_mw).fillna(lines.limit_rev_mw).values.astype(float)
    f_fwd = np.where(winter[None, :], fw_w[:, None], fw_s[:, None])
    f_rev = np.where(winter[None, :], rv_w[:, None], rv_s[:, None])
    lid = list(lines.index)
    gcols = [c for c in groups.columns if c in lid]
    group_coef = np.zeros((len(groups), len(lid)))
    for i, (_, g) in enumerate(groups.iterrows()):
        for c in gcols:
            group_coef[i, lid.index(c)] = float(g[c])
    group_lim = groups.limit_mw.values.astype(float)
    notes.append("lines switched on by load_data.network_2030 (incl. Propel NY) for the whole year")

    # ---- storage ------------------------------------------------------------------------------------------------
    ez = _sheet(D, "ESSData", "ESS_existing_zone")
    bat = ez[ez.type.str.startswith("battery")].groupby("zone")[["power_mw", "energy_mwh_assumed"]].sum()
    ps = ez[ez.type == "pumped storage"].groupby("zone").power_mw.sum()
    bat_p0 = bat.power_mw.reindex(Z).fillna(0).values; bat_e0 = bat.energy_mwh_assumed.reindex(Z).fillna(0).values
    ps_p = ps.reindex(Z).fillna(0).values; ps_e = ps_p * cfg["ps_duration_h"]
    cm = _sheet(D, "ESSData", "ESS_cost_model").set_index("item")[cfg["ess_cost_case"]]
    c_p = float(cm["c^P (model units)"]); c_e = float(cm["c^E (model units)"])
    eta_bat = float(np.sqrt(cm["round-trip efficiency"])); eta_ps = float(np.sqrt(cfg["ps_round_trip_eff"]))
    queue = _sheet(D, "ESSData", "ESS_planned").groupby("zone").power_mw.sum().reindex(Z).fillna(0).values
    rule, mult, floor = cfg["x_max_rule"]
    assert rule == "queue_multiple"
    x_max = np.maximum(mult * queue, floor)
    if cfg["x_max_by_zone"]:
        x_max = np.array([cfg["x_max_by_zone"].get(z, x) for z, x in zip(Z, x_max)])
    c_fix = np.full(len(Z), float(cfg["site_fixed_cost_usd_per_yr"]))
    if cfg["site_fixed_cost_by_zone"]:
        c_fix = np.array([cfg["site_fixed_cost_by_zone"].get(z, c) for z, c in zip(Z, c_fix)])
    allow = np.array([(z not in cfg["exclude_zones"]) and not cfg["no_new_storage"] for z in Z])
    goal_state = np.nan if (cfg["goal_statewide_mw"] is None or cfg["no_new_storage"]) else float(cfg["goal_statewide_mw"])
    goal_zone = np.zeros(len(Z))
    if not cfg["no_new_storage"]:
        for z, v in (cfg["goal_zonal_mw"] or {}).items():
            goal_zone[zi[z]] = v
    if c_fix.max() == 0:
        notes.append("site fixed cost C^fix = 0: siting binaries act only through x_min (set site_fixed_cost_usd_per_yr)")

    goals = _sheet(D, "GoalData", "Goals")
    voll = cfg["voll_usd_per_mwh"] or float(goals.loc[goals["item"] == "value_of_lost_load", "value"].iloc[0])

    # ---- winter fuel availability -------------------------------------------------------------------------------
    fz = np.isin(gen.zone.values, cfg["fuel_constraint_zones"])
    fuel_gas_gen = fz & gen.fuel_class.isin(["GAS", "DUAL"]).values
    fuel_oil_gen = fz & gen.fuel_class.isin(["OIL"]).values      # DUAL oil output is added in the model
    if cfg["fuel_constraint"]:
        fa = _sheet(D, "GenData", "FuelAvailability")
        fa = fa[fa.case == cfg["fuel_constraint_case"]].sort_values("tier")
        assert len(fa) == 6 and fa.available_gas_mw.iloc[5] != fa.available_gas_mw.iloc[5], "expected 5 tiers + 'no limit'"
        peak = float(_sheet(D, "DemData", "Targets2030").winter_cp_mw_2030_31.sum())
        r = demand.sum(axis=0) / peak
        tier = np.full(T, 6)
        for k, edge in reversed(list(enumerate(FUEL_TIER_EDGES, 1))):
            tier[r > edge] = k
        on = np.isin(ts.month, cfg["fuel_constraint_months"]) & (tier <= 5)
        fuel_hours = np.where(on)[0]
        fuel_gas_cap = fa.available_gas_mw.values[tier[on] - 1].astype(float)
        fuel_total_cap = fa.total_available_fuel_mw.values[tier[on] - 1].astype(float)
        notes.append(f"fuel limit: {len(fuel_hours)} hours, tiers vs baseline winter peak {peak:,.0f} MW ({cfg['fuel_constraint_case']})")
    else:
        fuel_hours = np.array([], int); fuel_gas_cap = fuel_total_cap = np.array([])

    return ModelInputs(
        zones=Z, ts=ts, hours_scale=8760.0 / T, demand=demand, re_avail=re_avail,
        gen=gen, gen_zone=gz, pmax=pmax, cost=cost, dual=dual, cost_oil=cost_oil, co2=co2, co2_oil=co2_oil,
        lines=lines, line_from=lf, line_to=lt, f_fwd=f_fwd, f_rev=f_rev, groups=groups, group_coef=group_coef,
        group_lim=group_lim, bat_p0=bat_p0, bat_e0=bat_e0, ps_p=ps_p, ps_e=ps_e, eta_bat=eta_bat, eta_ps=eta_ps,
        c_p=c_p, c_e=c_e, c_fix=c_fix, x_min=float(cfg["x_min_mw"]), x_max=x_max, allow=allow,
        tau_min=float(cfg["tau_min_h"]), tau_max=float(cfg["tau_max_h"]), goal_state=goal_state, goal_zone=goal_zone,
        voll=voll, fuel_hours=fuel_hours, fuel_gas_cap=fuel_gas_cap, fuel_total_cap=fuel_total_cap,
        fuel_gas_gen=fuel_gas_gen, fuel_oil_gen=fuel_oil_gen, notes=notes)
