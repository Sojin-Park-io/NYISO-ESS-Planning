"""
inputs.py -- turn the data_v4 workbooks into the arrays the planning model needs.

    from model.basic.inputs import build_inputs
    X = build_inputs(cfg)          # cfg = model.basic.config.DEFAULTS (+ changes)

Everything is a numpy array indexed by zone (Z, order A..K), representative generator (G), line (L),
interface group (I) and hour (T). The arrays are documented in ModelInputs below.
"""
import functools
import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
ZONES = list("ABCDEFGHIJK")
X_BIG = 1.0e5   # MW, larger than any useful storage size in a zone (about 3 x the NYCA peak)


@dataclass
class ModelInputs:
    zones: list                     # Z zone names
    ts: pd.DatetimeIndex            # T timestamps
    hours_scale: float              # 8760 / T (scales operating cost of a partial horizon to a year)
    demand: np.ndarray              # (Z, T) MW
    re_avail: np.ndarray            # (Z, T) MW available wind + solar + hydro (curtailment free)
    gen: pd.DataFrame               # G rows of GenData Generators
    gen_zone: np.ndarray            # (G,) zone index
    pmax: np.ndarray                # (G, T) MW, seasonal capability
    cost: np.ndarray                # (G,) $/MWh on the primary fuel
    dual: np.ndarray                # (G,) bool: gas unit that can burn oil
    cost_oil: np.ndarray            # (G,) $/MWh on oil (only used where dual)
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
    x_max: np.ndarray               # (Z,) MW; X_BIG = no limit
    allow: np.ndarray               # (Z,) bool: new storage allowed
    tau_min: float
    tau_max: float
    goal_state: float               # MW of new storage, statewide, or nan
    goal_zone: np.ndarray           # (Z,) MW of new storage, 0 = no goal
    voll: float
    # winter fuel availability
    fuel_hours: np.ndarray          # (Tf,) hour indices where the limit applies
    fuel_gas_cap: np.ndarray        # (Tf,) MW
    fuel_total_cap: np.ndarray      # (Tf,) MW
    fuel_gas_gen: np.ndarray        # (G,) bool: gas output counts (GAS, DUAL in fuel zones)
    fuel_oil_gen: np.ndarray        # (G,) bool: oil output counts (DUAL oil part, OIL in fuel zones)
    notes: list = field(default_factory=list)


BOOKS = ["DemData", "REData", "GenData", "NetData", "ESSData"]


@functools.lru_cache(maxsize=2)
def load_data(data_dir):
    """{workbook: {sheet: DataFrame}} for the data_v4 workbooks (model inputs only; see data_v4/README.md).

    Cached: the stochastic model builds the inputs once per scenario from the same workbooks. Do not change the frames."""
    return {b: pd.read_excel(os.path.join(data_dir, f"{b}_v4.xlsx"), sheet_name=None) for b in BOOKS}


def _cfg_or(cfg, key, data_value):
    """The cfg value if one is given, else the value from the data set [A]."""
    v = cfg.get(key)
    return float(data_value if v is None else v)


def _par(df):
    return df.set_index("item")["value"]


def _data_dir(cfg):
    return os.path.join(ROOT, cfg["data_dir"]) if not os.path.isabs(cfg["data_dir"]) else cfg["data_dir"]


def scenario_table(cfg):
    """DemData Scenarios as a frame indexed by scenario id (label, probability, sheet)."""
    return load_data(_data_dir(cfg))["DemData"]["Scenarios"].set_index("scenario")


def build_inputs(cfg):
    D = load_data(_data_dir(cfg))
    Z = list(ZONES); zi = {z: k for k, z in enumerate(Z)}
    notes = []

    # ---- time axis and demand (DemData: Scenarios, Demand_S1..S4, Parameters) -----------------------------------
    sc = D["DemData"]["Scenarios"].set_index("scenario")
    dem = D["DemData"][sc.loc[cfg["scenario"], "sheet"]]
    ts = pd.to_datetime(dem["timestamp"])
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
    voll = cfg["voll_usd_per_mwh"] or float(_par(D["DemData"]["Parameters"])["voll_usd_per_mwh"])

    # ---- representative generators (GenData: Generators) --------------------------------------------------------
    gen = D["GenData"]["Generators"].reset_index(drop=True)
    gz = gen.zone.map(zi).values
    pmax = np.where(winter[None, :], gen.pmax_winter_mw.values[:, None], gen.pmax_summer_mw.values[:, None])
    dual = (gen.fuel_class == "DUAL").values
    cost = gen.cost_usd_per_mwh.values.astype(float)
    cost_oil = np.where(dual, gen.cost_oil_usd_per_mwh.fillna(0).values, 0.0)
    notes.append("all costs in 2023 US dollars; generator costs use constant 2030 fuel prices (NYISO 2023-2042 Outlook forecast, annual mean) for every hour")

    # ---- network (NetData: Lines, InterfaceGroups) --------------------------------------------------------------
    lines = D["NetData"]["Lines"].set_index("line_id")
    groups = D["NetData"]["InterfaceGroups"].set_index("group_id")
    lf = lines.from_zone.map(zi).values; lt = lines.to_zone.map(zi).values
    f_fwd = np.where(winter[None, :], lines.limit_fwd_winter_mw.values[:, None], lines.limit_fwd_mw.values[:, None]).astype(float)
    f_rev = np.where(winter[None, :], lines.limit_rev_winter_mw.values[:, None], lines.limit_rev_mw.values[:, None]).astype(float)
    lid = list(lines.index)
    group_coef = groups[lid].values.astype(float)
    group_lim = groups.limit_mw.values.astype(float)
    notes.append("Propel NY lines (N01, N02) are switched on for the whole year (in service from 2030-05-31)")

    # ---- storage (ESSData: Existing, Goals, Parameters) ----------------------------------------------
    ex = D["ESSData"]["Existing"]
    bat = ex[ex.type == "battery"].set_index("zone"); ps = ex[ex.type == "pumped storage"].set_index("zone")
    bat_p0 = bat.power_mw.reindex(Z).fillna(0).values.astype(float); bat_e0 = bat.energy_mwh.reindex(Z).fillna(0).values.astype(float)
    ps_p = ps.power_mw.reindex(Z).fillna(0).values.astype(float); ps_e = ps.energy_mwh.reindex(Z).fillna(0).values.astype(float)
    ep = _par(D["ESSData"]["Parameters"])
    c_p = _cfg_or(cfg, "ess_c_power_usd_per_mw_yr", ep["c_power_usd_per_mw_yr"])
    c_e = _cfg_or(cfg, "ess_c_energy_usd_per_mwh_yr", ep["c_energy_usd_per_mwh_yr"])
    eta_bat = float(np.sqrt(ep["battery_round_trip_eff"])); eta_ps = float(np.sqrt(ep["pumped_storage_round_trip_eff"]))
    tau_min = _cfg_or(cfg, "duration_min_h", ep["duration_min_h"])
    tau_max = _cfg_or(cfg, "duration_max_h", ep["duration_max_h"])
    # no siting limit by default: X_BIG only links x^P to the siting binary and never binds
    x_max = np.full(len(Z), X_BIG)
    if cfg["x_max_by_zone"]:
        x_max = np.array([float(cfg["x_max_by_zone"].get(z, X_BIG)) for z in Z])
    c_fix = np.full(len(Z), float(cfg["site_fixed_cost_usd_per_yr"]))
    if cfg["site_fixed_cost_by_zone"]:
        c_fix = np.array([cfg["site_fixed_cost_by_zone"].get(z, c) for z, c in zip(Z, c_fix)])
    allow = np.array([(z not in cfg["exclude_zones"]) and not cfg["no_new_storage"] for z in Z])
    gd = D["ESSData"]["Goals"].set_index("area").min_new_storage_mw      # goals on NEW storage power
    g_state = float(gd["NYCA"]) if cfg["goal_statewide_mw"] == "data" else cfg["goal_statewide_mw"]
    g_zonal = cfg["goal_zonal_mw"] or {}
    goal_state = np.nan if (g_state is None or cfg["no_new_storage"]) else float(g_state)
    goal_zone = np.zeros(len(Z))
    if not cfg["no_new_storage"]:
        for z, v in g_zonal.items():
            goal_zone[zi[z]] = v
    if c_fix.max() == 0:
        notes.append("site fixed cost C^fix = 0: siting binaries act only through x_min (set site_fixed_cost_usd_per_yr)")

    # ---- winter fuel availability (GenData: FuelLimit) ----------------------------------------------------------
    fz = np.isin(gen.zone.values, cfg["fuel_constraint_zones"])
    fuel_gas_gen = fz & gen.fuel_class.isin(["GAS", "DUAL"]).values
    fuel_oil_gen = fz & gen.fuel_class.isin(["OIL"]).values      # DUAL oil output is added in the model
    if cfg["fuel_constraint"]:
        fl = D["GenData"]["FuelLimit"].sort_values("tier")
        load = demand.sum(axis=0)
        tier = np.full(T, len(fl) + 1)                            # len + 1 = no limit
        for k, thr in reversed(list(zip(fl.tier.astype(int), fl.nyca_load_above_mw))):
            tier[load > thr] = k
        on = np.isin(ts.month, cfg["fuel_constraint_months"]) & (tier <= len(fl))
        fuel_hours = np.where(on)[0]
        fuel_gas_cap = fl.gas_cap_mw.values[tier[on] - 1].astype(float)
        fuel_total_cap = fl.gas_plus_oil_cap_mw.values[tier[on] - 1].astype(float)
        notes.append(f"fuel limit: {len(fuel_hours)} hours (GenData FuelLimit, tiers by NYCA load)")
    else:
        fuel_hours = np.array([], int); fuel_gas_cap = fuel_total_cap = np.array([])

    return ModelInputs(
        zones=Z, ts=ts, hours_scale=8760.0 / T, demand=demand, re_avail=re_avail,
        gen=gen, gen_zone=gz, pmax=pmax, cost=cost, dual=dual, cost_oil=cost_oil,
        lines=lines, line_from=lf, line_to=lt, f_fwd=f_fwd, f_rev=f_rev, groups=groups, group_coef=group_coef,
        group_lim=group_lim, bat_p0=bat_p0, bat_e0=bat_e0, ps_p=ps_p, ps_e=ps_e, eta_bat=eta_bat, eta_ps=eta_ps,
        c_p=c_p, c_e=c_e, c_fix=c_fix, x_min=float(cfg["x_min_mw"]), x_max=x_max, allow=allow,
        tau_min=tau_min, tau_max=tau_max, goal_state=goal_state, goal_zone=goal_zone,
        voll=voll, fuel_hours=fuel_hours, fuel_gas_cap=fuel_gas_cap, fuel_total_cap=fuel_total_cap,
        fuel_gas_gen=fuel_gas_gen, fuel_oil_gen=fuel_oil_gen, notes=notes)
