"""
stochastic_reserve.py -- two-stage stochastic storage siting and sizing WITH locational operating reserves.

    python -m model.modelingoption.stochastic_reserve                           # S1-S4, full year, Gurobi
    python -m model.modelingoption.stochastic_reserve --horizon 2030-01-15 28   # four-week test run
    python -m model.modelingoption.stochastic_reserve --vss                     # also EEV and VSS (two more solves)
    python -m model.modelingoption.stochastic_reserve --no-goal                 # without the statewide storage target
    python -m model.modelingoption.stochastic_reserve --no-reserves             # reserve requirements off (= model/basic/stochastic.py)
    python -m model.modelingoption.stochastic_reserve --reserve-price-flat 10000    # every MW of reserve shortage at one price
    python -m model.modelingoption.stochastic_reserve --scenarios S4            # one scenario = deterministic model with reserves

This is model/basic/stochastic.py plus the reserve extension. model/basic/stochastic.py and model/basic/deterministic.py are not changed:
the operating problem of each scenario is built by deterministic.add_operation and the reserve part is added on top.
Formulation: docs/nyiso_storage_planning_reserve.tex. Data: data_v4/Reserve_v4.xlsx (scripts/build_reserve_v4.py).

What the extension adds, per scenario and hour:
  - reserve variables: thermal headroom per zone (gas-only units, oil-capable units), batteries, pumped storage
  - a 30-minute reserve requirement for each NYISO reserve region (NYCA, EAST, SENY, NYC, LI; the regions are nested)
  - a shortage variable per step of the NYISO Operating Reserve Demand Curve, priced in the objective
  - in the hours of the winter fuel limit, output + reserve of the gas / oil units in zones F-K stays under the fuel caps:
    a unit without fuel is no reserve
Results go to results/STORES_<tag>_<time>/ (git-ignored).
"""
import argparse
import contextlib
import datetime
import io
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import gurobipy as gp
from gurobipy import GRB

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic.config import DEFAULTS  # noqa: E402
from model.basic.deterministic import add_first_stage, add_operation, solve  # noqa: E402
from model.modelingoption.reserve_inputs import build_reserve_inputs  # noqa: E402
from model.basic import stochastic as base  # noqa: E402

RESERVE_DEFAULTS = dict(
    DEFAULTS,
    reserves=True,                     # False = no reserve requirements (the model of model/basic/stochastic.py)
    reserve_data="Reserve_v4.xlsx",    # workbook in data_dir
    reserve_price_scale=1.0,           # multiplies every demand curve price (sensitivity)
    reserve_price_flat=None,           # None = NYISO demand curves; a number = that price for every MW short, e.g. the VOLL
    storage_throughput_cost=None,      # None = Reserve_v4 Parameters (0.01 $/MWh); 0 switches the tie-break off
    mip_gap=1e-4,                      # tighter than DEFAULTS: reserve costs are small against the operating cost
)
FIRST = ["v", "xP", "xE"]
RES_KEYS = ["rgo", "roc", "rs", "rh", "sh"]


# ================================================================================================================
# reserve part of one scenario
# ================================================================================================================
def add_reserves(m, X, R, cfg, xP, V, tag=""):
    """Reserve variables and constraints of one scenario, on top of the operating problem V (deterministic.add_operation).

    Returns the new variables and the reserve cost of the horizon: shortage at the demand curve prices plus the
    throughput tie-break (not yet scaled to a year).
    """
    Z, G, T = len(X.zones), len(X.gen), X.demand.shape[1]
    p, po, dis, e, disp, ep = V["p"], V["po"], V["dis"], V["e"], V["disp"], V["ep"]
    gd = np.where(X.dual)[0]; zp = np.where(X.ps_p > 0)[0]
    ones = np.ones((1, T))
    N = {}

    # ---- thermal reserve, one variable per zone and group -------------------------------------------------------------
    # gas-only units (GAS) and oil-capable units (DUAL, OIL) are kept apart because the fuel caps treat them differently
    def group(mask):
        zones = np.unique(X.gen_zone[mask])
        A = np.zeros((len(zones), G))
        for i, z in enumerate(zones):
            A[i, mask & (X.gen_zone == z)] = 1
        return zones, A
    z_go, A_go = group(R.gas_only)
    z_oc, A_oc = group(R.oil_capable)
    N["rgo"] = m.addMVar((len(z_go), T), lb=0.0, name="rgo" + tag)
    N["roc"] = m.addMVar((len(z_oc), T), lb=0.0, name="roc" + tag)
    rgo, roc = N["rgo"], N["roc"]
    if len(z_go):                                                   # headroom: capability - output
        m.addConstr(rgo + A_go @ p <= A_go @ X.pmax, name="res_head_go" + tag)
    if len(z_oc):
        m.addConstr(roc + A_oc @ p + A_oc[:, gd] @ po <= A_oc @ X.pmax, name="res_head_oc" + tag)

    # ---- winter fuel limit: a unit without fuel is no reserve -----------------------------------------------------------
    th = X.fuel_hours
    if len(th) and R.fuel_applies:
        f_go = R.fuel_zone[z_go].astype(float)[None, :]             # groups in the fuel zones
        f_oc = R.fuel_zone[z_oc].astype(float)[None, :]
        gas = X.fuel_gas_gen.astype(float)[None, :]
        oil_pri = X.fuel_oil_gen.astype(float)[None, :]
        oil_dual = X.fuel_gas_gen[gd].astype(float)[None, :]
        gas_out = gas @ p[:, th]
        if len(z_go):                                               # gas-only reserve must be deliverable on gas
            m.addConstr(gas_out + f_go @ rgo[:, th] <= X.fuel_gas_cap[None, :], name="res_fuel_gas" + tag)
        tot = gas_out + oil_pri @ p[:, th] + oil_dual @ po[:, th]
        if len(z_go):
            tot = tot + f_go @ rgo[:, th]
        if len(z_oc):
            tot = tot + f_oc @ roc[:, th]
        m.addConstr(tot <= X.fuel_total_cap[None, :], name="res_fuel_total" + tag)

    # ---- storage reserve: unused discharge power, backed by stored energy for sustain_h hours ----------------------------
    N["rs"] = m.addMVar((Z, T), lb=0.0, name="rs" + tag)
    rs = N["rs"]
    m.addConstr(dis + rs <= X.bat_p0[:, None] @ ones + xP[:, None] @ ones, name="res_bat_p" + tag)
    m.addConstr(R.sustain_h * rs <= X.eta_bat * e, name="res_bat_e" + tag)
    N["rh"] = m.addMVar((len(zp), T), lb=0.0, name="rh" + tag)
    rh = N["rh"]
    if len(zp):
        m.addConstr(disp + rh <= np.repeat(X.ps_p[zp, None], T, 1), name="res_ps_p" + tag)
        m.addConstr(R.sustain_h * rh <= X.eta_ps * ep, name="res_ps_e" + tag)

    # ---- requirement of every reserve region, with demand curve steps for the shortage -----------------------------------
    K = len(R.step_area)
    N["sh"] = m.addMVar((K, T), lb=0.0, ub=np.repeat(R.step_width[:, None], T, 1), name="short" + tag)
    sh = N["sh"]
    S = np.zeros((len(R.areas), K)); S[R.step_area, np.arange(K)] = 1
    supply = R.area_zone @ rs + S @ sh
    if len(z_go):
        supply = supply + R.area_zone[:, z_go] @ rgo
    if len(z_oc):
        supply = supply + R.area_zone[:, z_oc] @ roc
    if len(zp):
        supply = supply + R.area_zone[:, zp] @ rh
    m.addConstr(supply >= R.req, name="res_req" + tag)

    cost = (R.step_price[None, :] @ sh).sum() + R.throughput_cost * dis.sum()
    if len(zp):
        cost = cost + R.throughput_cost * disp.sum()
    return N, cost


# ================================================================================================================
# model
# ================================================================================================================
def build_model(Xs, Rs, scen, cfg, fixed=None):
    """Deterministic equivalent with reserves. fixed = dict(v, xP, xE) fixes the investment (EEV): the model is then an LP."""
    X0 = Xs[scen[0][0]]
    m = gp.Model("nyiso_sto_reserve")
    V, inv = add_first_stage(m, X0, cfg)
    if fixed is not None:
        for k in FIRST:
            V[k].lb = fixed[k]; V[k].ub = fixed[k]
    expected = 0
    for s, _, prob in scen:
        V_op, op = add_operation(m, Xs[s], cfg, V["xP"], V["xE"], tag=f"_{s}")
        if cfg["reserves"]:
            V_res, res_cost = add_reserves(m, Xs[s], Rs[s], cfg, V["xP"], V_op, tag=f"_{s}")
            V_op.update(V_res); op = op + res_cost
        V.update({f"{k}|{s}": var for k, var in V_op.items()})
        expected = expected + prob * op
    m.setObjective(inv + X0.hours_scale * expected, GRB.MINIMIZE)
    return m, V


def reserve_costs(X, R, sol, s):
    """(reserve shortage cost, storage throughput cost) of scenario s in $/yr."""
    zp = np.where(X.ps_p > 0)[0]
    short = float(R.step_price @ sol[f"sh|{s}"].sum(1)) * X.hours_scale
    thr = R.throughput_cost * float(sol[f"dis|{s}"].sum() + (sol[f"disp|{s}"].sum() if len(zp) else 0.0)) * X.hours_scale
    return short, thr


def value_of_stochastic_solution(Xs, Rs, scen, cfg, rp_info, out_dir):
    """EEV with the investment of the one-scenario model on cfg['vss_scenario'] (reserves included); VSS = EEV - RP."""
    ref = cfg["vss_scenario"]
    sub = os.path.join(out_dir, "vss"); os.makedirs(sub, exist_ok=True)
    assert ref in Xs, f"vss_scenario {ref} must be one of the scenarios of the run"
    m, V = build_model(Xs, Rs, [(ref, "", 1.0)], cfg)
    det_sol, det_info = solve(m, V, cfg, sub)
    fixed = {k: (np.round(det_sol[k]) if k == "v" else np.maximum(det_sol[k], 0.0)) for k in FIRST}
    fixed["xP"] = fixed["xP"] * fixed["v"]; fixed["xE"] = fixed["xE"] * fixed["v"]
    del m
    m, V = build_model(Xs, Rs, scen, cfg, fixed=fixed)
    eev_sol, eev_info = solve(m, V, cfg, sub)
    rp, eev = rp_info["objective"], eev_info["objective"]
    return dict(reference_scenario=ref, eev=eev, rp=rp, vss=eev - rp, det_power_mw=fixed["xP"], det_energy_mwh=fixed["xE"],
                eue_det_investment_mwh={s: float(eev_sol[f"shed|{s}"].sum() * Xs[s].hours_scale) for s, _, _ in scen},
                reserve_short_det_investment_mwh={s: float(eev_sol[f"sh|{s}"].sum() * Xs[s].hours_scale) for s, _, _ in scen} if cfg["reserves"] else {})


# ================================================================================================================
# results
# ================================================================================================================
def report(Xs, Rs, scen, sol, info, cfg, out_dir, vss=None, timing=None):
    X0 = Xs[scen[0][0]]; Zn = X0.zones; hs = X0.hours_scale
    on = cfg["reserves"]
    costs = {s: (reserve_costs(Xs[s], Rs[s], sol, s) if on else (0.0, 0.0)) for s, _, _ in scen}
    exp_short = sum(p * costs[s][0] for s, _, p in scen); exp_thr = sum(p * costs[s][1] for s, _, p in scen)

    # ---- energy part: the report of model/basic/stochastic.py, with the objective net of the reserve terms ---------------------
    info_energy = dict(info, objective=info["objective"] - exp_short - exp_thr)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        base.report(Xs, scen, sol, info_energy, cfg, out_dir, None, None)
    with open(os.path.join(out_dir, "summary.txt")) as fh:
        energy_text = fh.read().rstrip()

    lines = []
    out = lines.append
    out(f"run: stochastic WITH RESERVES, scenarios {[s for s, _, _ in scen]}, horizon {cfg['horizon'] or 'full year'} ({len(X0.ts)} h each), solver {cfg['solver']}")
    out(f"status {info['status']}, total objective {info['objective']:,.0f} $/yr, gap {info['gap']}, runtime {info['runtime_s']:.0f} s")
    energy = base.expected_cost(Xs, scen, sol)
    out(f"  energy part {energy:,.0f}   expected reserve shortage {exp_short:,.0f}   storage throughput tie-break {exp_thr:,.0f}")
    rel = (energy + exp_short + exp_thr - info["objective"]) / max(abs(info["objective"]), 1)
    out(f"  [check] total objective recomputed from the solution: relative difference {rel:.2e} (should be < 1e-4)")

    rows, area_rows = [], []
    if on:
        R0 = Rs[scen[0][0]]
        price = "one price " + f"{cfg['reserve_price_flat']:,.0f} $/MWh" if cfg["reserve_price_flat"] is not None else \
            "NYISO demand curves" + ("" if cfg["reserve_price_scale"] == 1 else f" x {cfg['reserve_price_scale']}")
        out(f"\nreserves: 30-minute requirement in {', '.join(R0.areas)}; shortage priced by {price}; "
            f"fuel caps apply to reserve: {'yes' if R0.fuel_applies else 'no'}")
        out("  requirement (MW, min-max over the day): " + ", ".join(f"{a} {R0.req[k].min():,.0f}" + ("" if R0.req[k].min() == R0.req[k].max() else f"-{R0.req[k].max():,.0f}")
                                                                    for k, a in enumerate(R0.areas)))
        zp = np.where(X0.ps_p > 0)[0]
        for s, label, prob in scen:
            X, R = Xs[s], Rs[s]
            sh = sol[f"sh|{s}"]
            S = np.zeros((len(R.areas), len(R.step_area))); S[R.step_area, np.arange(len(R.step_area))] = 1
            short = S @ sh                                                    # (A, T) MW short
            cost_a = S @ (R.step_price[:, None] * sh)                         # (A, T) $
            any_short = short.sum(0) > 1e-3
            src = dict(gas_only=sol[f"rgo|{s}"].sum(0), oil_capable=sol[f"roc|{s}"].sum(0), battery=sol[f"rs|{s}"].sum(0),
                       pumped=sol[f"rh|{s}"].sum(0) if len(zp) else np.zeros(len(X.ts)))
            fh_mask = np.zeros(len(X.ts), bool); fh_mask[X.fuel_hours] = True
            row = dict(scenario=s, probability=round(prob, 4), reserve_shortage_musd=round(costs[s][0] / 1e6, 3),
                       reserve_short_mwh=round(float(short.sum() * hs), 1), reserve_short_hours=int(any_short.sum()),
                       short_hours_in_fuel_hours=int((any_short & fh_mask).sum()))
            for k, a in enumerate(R.areas):
                row[f"short_mwh_{a}"] = round(float(short[k].sum() * hs), 1)
                area_rows.append(dict(scenario=s, area=a, requirement_min_mw=R.req[k].min(), requirement_max_mw=R.req[k].max(),
                                      short_mwh=round(float(short[k].sum() * hs), 1), short_hours=int((short[k] > 1e-3).sum()),
                                      peak_short_mw=round(float(short[k].max()), 1), cost_musd=round(float(cost_a[k].sum() * hs) / 1e6, 3)))
            for name, x in src.items():                                       # who holds the reserve when fuel is limited
                row[f"fuel_hours_mean_{name}_mw"] = round(float(x[fh_mask].mean()), 0) if fh_mask.any() else np.nan
            rows.append(row)
            hz = {"timestamp": X.ts}
            for k, a in enumerate(R.areas):
                hz[f"{a}_requirement"] = R.req[k]; hz[f"{a}_short"] = short[k]
            for kz, z in enumerate(Zn):
                hz[f"{z}_battery_reserve"] = sol[f"rs|{s}"][kz]
            hdf = pd.DataFrame(hz); num = hdf.columns[1:]; hdf[num] = hdf[num].round(2)
            hdf.to_csv(os.path.join(out_dir, f"reserve_hourly_{s}.csv.gz"), index=False)
        rdf = pd.DataFrame(rows); adf = pd.DataFrame(area_rows)
        out("\nreserve shortage by scenario (per year)")
        out(rdf.to_string(index=False))
        out(f"expected reserve shortage {sum(p * r['reserve_short_mwh'] for (_, _, p), r in zip(scen, rows)):,.1f} MWh/yr; by region "
            + ", ".join(f"{a} {sum(p * r[f'short_mwh_{a}'] for (_, _, p), r in zip(scen, rows)):,.1f}" for a in R0.areas))
        # new storage per reserve region: what the regions are made of
        xP = sol["xP"]
        out("new storage inside each reserve region (MW): " + ", ".join(f"{a} {float(R0.area_zone[k] @ xP):,.0f}" for k, a in enumerate(R0.areas)))
        adf.to_csv(os.path.join(out_dir, "reserve_by_area.csv"), index=False)
        sc_path = os.path.join(out_dir, "scenarios.csv")
        pd.read_csv(sc_path).merge(rdf.drop(columns="probability"), on="scenario").to_csv(sc_path, index=False)

    vss_json = None
    if vss is not None:
        out(f"\nvalue of the stochastic solution (one-scenario model on {vss['reference_scenario']}, with reserves)")
        out(f"  its investment: {vss['det_power_mw'].sum():,.0f} MW / {vss['det_energy_mwh'].sum():,.0f} MWh in "
            + (", ".join(f"{z} {x:,.0f}" for z, x in zip(Zn, vss['det_power_mw']) if x > 1e-6) or "no zone"))
        out(f"  EEV {vss['eev']:,.0f} $/yr   RP {vss['rp']:,.0f} $/yr   VSS = EEV - RP = {vss['vss']:,.0f} $/yr ({vss['vss'] / max(abs(vss['rp']), 1):.2%} of RP)")
        vss_json = {k: (dict(zip(Zn, np.round(x, 1).tolist())) if isinstance(x, np.ndarray) else x) for k, x in vss.items()}
    if timing:
        out("\ntime (s): " + ", ".join(f"{k} {x:,.0f}" for k, x in timing.items()))

    text = "\n".join(lines) + "\n\n" + "-" * 100 + "\nenergy part, in the layout of model/basic/stochastic.py " \
        "('objective' below = investment + generation + load shedding, without the reserve terms)\n" + "-" * 100 + "\n" + energy_text
    print(text)
    with open(os.path.join(out_dir, "summary.txt"), "w") as fh:
        fh.write(text + "\n")
    rj = os.path.join(out_dir, "run.json")
    with open(rj) as fh:
        r = json.load(fh)
    r["config"] = {k: (list(x) if isinstance(x, tuple) else x) for k, x in cfg.items()}
    r["config"]["scenario"] = ("STO+R " if on else "STO ") + "+".join(s for s, _, _ in scen)            # title of the siting map
    r["info"]["objective"] = float(info["objective"])
    r["reserve"] = dict(on=bool(on), shortage_cost=exp_short, throughput_cost=exp_thr,
                        shortage_mwh=float(sum(p * x["reserve_short_mwh"] for (_, _, p), x in zip(scen, rows))) if on else 0.0,
                        shortage_mwh_by_area={a: float(sum(p * x[f"short_mwh_{a}"] for (_, _, p), x in zip(scen, rows))) for a in Rs[scen[0][0]].areas} if on else {},
                        storage_mw_by_area={a: float(Rs[scen[0][0]].area_zone[k] @ sol["xP"]) for k, a in enumerate(Rs[scen[0][0]].areas)} if on else {})
    r["vss"] = vss_json; r["timing_s"] = timing
    with open(rj, "w") as fh:
        json.dump(r, fh, indent=1, default=str)


def run(cfg):
    cfg = dict(RESERVE_DEFAULTS, **cfg)                    # a cfg built from model.basic.config.DEFAULTS gets the reserve settings
    scen = base.scenario_set(cfg)
    tag = ("res" if cfg["reserves"] else "nores") + ("-noESS" if cfg["no_new_storage"] else "")
    hz = "" if not cfg["horizon"] else f"_{cfg['horizon'][0]}_{cfg['horizon'][1]}d"
    out_dir = os.path.join(ROOT, cfg["results_dir"], f"STORES_{'-'.join(s for s, _, _ in scen)}_{tag}{hz}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    Xs = base.build_scenario_inputs(cfg, scen)
    Rs = {s: build_reserve_inputs(cfg, Xs[s]) for s, _, _ in scen} if cfg["reserves"] else {s: None for s, _, _ in scen}
    m, V = build_model(Xs, Rs, scen, cfg)
    m.update()
    timing = {"read data and build model": time.time() - t0}
    print("scenarios: " + ", ".join(f"{s} ({p:.2f})" for s, _, p in scen) + f"   reserves: {'on' if cfg['reserves'] else 'off'}")
    print(f"model: {m.NumVars:,} variables ({m.NumBinVars} binary), {m.NumConstrs:,} constraints, built in {time.time() - t0:.0f} s")
    t1 = time.time()
    sol, info = solve(m, V, cfg, out_dir)
    timing["solve"] = time.time() - t1
    del m
    t1 = time.time()
    vss = value_of_stochastic_solution(Xs, Rs, scen, cfg, info, out_dir) if cfg["vss"] else None
    if vss is not None:
        timing["VSS (two more models)"] = time.time() - t1
    timing["total before writing results"] = time.time() - t0
    report(Xs, Rs, scen, sol, info, cfg, out_dir, vss, timing)
    try:
        from model.basic.plot_siting import plot_siting
        print("map:", plot_siting(out_dir))
    except Exception as exc:
        print(f"[plot_siting] skipped: {exc!r}")
    print(f"\nresults in {out_dir}")
    print(f"total time {time.time() - t0:,.0f} s (started {datetime.datetime.fromtimestamp(t0):%H:%M:%S}, finished {datetime.datetime.now():%H:%M:%S})")
    return Xs, sol, info, out_dir


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenarios", nargs="*", default=None, help="subset of DemData Scenarios, e.g. S1 S4 (probabilities rescaled)")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=DEFAULTS["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS")
    ap.add_argument("--re-sheet", default=DEFAULTS["re_sheet"])
    ap.add_argument("--no-goal", action="store_true", help="switch the statewide storage target off")
    ap.add_argument("--no-new-storage", action="store_true")
    ap.add_argument("--no-reserves", action="store_true", help="reserve requirements off")
    ap.add_argument("--reserve-price-scale", type=float, default=1.0)
    ap.add_argument("--reserve-price-flat", type=float, default=None, help="one $/MWh price for every MW of reserve shortage")
    ap.add_argument("--mip-gap", type=float, default=RESERVE_DEFAULTS["mip_gap"])
    ap.add_argument("--time-limit", type=float, default=DEFAULTS["time_limit_s"])
    a = ap.parse_args()
    cfg = dict(RESERVE_DEFAULTS, scenarios=tuple(a.scenarios) if a.scenarios else None, solver=a.solver, vss=a.vss, re_sheet=a.re_sheet,
               no_new_storage=a.no_new_storage, reserves=not a.no_reserves, reserve_price_scale=a.reserve_price_scale,
               reserve_price_flat=a.reserve_price_flat, mip_gap=a.mip_gap, time_limit_s=a.time_limit,
               horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    if a.no_goal:
        cfg["goal_statewide_mw"] = None
    if a.vss and cfg["scenarios"] and cfg["vss_scenario"] not in cfg["scenarios"]:
        cfg["vss_scenario"] = cfg["scenarios"][0]
    run(cfg)


if __name__ == "__main__":
    main()
