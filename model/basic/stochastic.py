"""
stochastic.py -- two-stage stochastic zonal storage siting and sizing for NYISO 2030 (deterministic equivalent).

    python -m model.basic.stochastic                              # S1-S4, full year, Gurobi (large: see model/README.md)
    python -m model.basic.stochastic --horizon 2030-01-15 28      # four-week test run (operating cost scaled to a year)
    python -m model.basic.stochastic --solver highs               # without a Gurobi licence (slower)
    python -m model.basic.stochastic --vss                        # also EEV and VSS (two more solves)
    python -m model.basic.stochastic --scenarios S1 S4            # subset of scenarios, probabilities rescaled
    python -m model.basic.stochastic --no-goal                    # without the statewide storage target

Formulation: docs/nyiso_storage_planning.tex, Section 4 (STO), solved as the deterministic equivalent (eq. de):
  - first stage (once): v_z binary siting, x^P_z, x^E_z sizing, investment constraints
  - second stage (once per scenario): the operating variables and constraints of model/basic/deterministic.py
    (add_operation), with the demand and the fuel hours / caps of that scenario
  - objective: C^inv + kappa * sum_w pi_w C^op,w
The scenarios are coupled only through x^P_z and x^E_z. With one scenario this is the deterministic model.
Results go to results/STO_<tag>_<time>/ (git-ignored).
"""
import argparse
import datetime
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
from model.basic.inputs import build_inputs, scenario_table, X_BIG  # noqa: E402
from model.basic.deterministic import add_first_stage, add_operation, build_model as build_det, solve  # noqa: E402

FIRST = ["v", "xP", "xE"]
WINTER_PEAK_MONTHS = (12, 1, 2)      # the scenarios differ only in the winter: report the peak of these months


# ================================================================================================================
# scenarios
# ================================================================================================================
def scenario_set(cfg):
    """[(scenario id, label, probability)] from DemData Scenarios; cfg can pick a subset or override probabilities."""
    tab = scenario_table(cfg)
    ids = list(cfg["scenarios"]) if cfg["scenarios"] else list(tab.index)
    missing = [s for s in ids if s not in tab.index]
    if missing:
        raise ValueError(f"unknown scenario {missing}; DemData Scenarios has {list(tab.index)}")
    prob = pd.Series(cfg["probabilities"], dtype=float).reindex(ids) if cfg["probabilities"] else tab.probability.reindex(ids).astype(float)
    if prob.isna().any() or (prob < 0).any() or prob.sum() <= 0:
        raise ValueError(f"probabilities must be given, >= 0 and not all zero for {ids}")
    prob = prob / prob.sum()                      # a subset (or an override) is rescaled to sum to 1
    return [(s, str(tab.loc[s, "label"]), float(prob[s])) for s in ids]


def build_scenario_inputs(cfg, scen):
    """{scenario id: ModelInputs}. Only the demand (and with it the fuel hours and caps) differs between scenarios."""
    Xs = {s: build_inputs(dict(cfg, scenario=s)) for s, _, _ in scen}
    X0 = next(iter(Xs.values()))
    for s, X in Xs.items():
        assert X.demand.shape == X0.demand.shape and (X.ts == X0.ts).all(), f"scenario {s}: different time axis"
    return Xs


# ================================================================================================================
# model
# ================================================================================================================
def build_model(Xs, scen, cfg, fixed=None):
    """Deterministic equivalent. fixed = dict(v, xP, xE) fixes the investment (used for EEV): the model is then an LP."""
    X0 = Xs[scen[0][0]]
    m = gp.Model("nyiso_sto")
    V, inv = add_first_stage(m, X0, cfg)
    if fixed is not None:
        for k in FIRST:
            V[k].lb = fixed[k]; V[k].ub = fixed[k]
    expected_op = 0
    for s, _, prob in scen:
        V_op, op = add_operation(m, Xs[s], cfg, V["xP"], V["xE"], tag=f"_{s}")
        V.update({f"{k}|{s}": var for k, var in V_op.items()})
        expected_op = expected_op + prob * op
    m.setObjective(inv + X0.hours_scale * expected_op, GRB.MINIMIZE)
    return m, V


# ================================================================================================================
# costs
# ================================================================================================================
def investment_cost(X, sol):
    return float(X.c_fix @ np.round(sol["v"]) + X.c_p * sol["xP"].sum() + X.c_e * sol["xE"].sum())


def scenario_costs(X, sol, s):
    """(generation cost, unserved-demand cost) of scenario s in $/yr."""
    gd = np.where(X.dual)[0]
    gen = float(X.cost @ sol[f"p|{s}"].sum(1) + X.cost_oil[gd] @ sol[f"po|{s}"].sum(1)) * X.hours_scale
    return gen, float(X.voll * sol[f"shed|{s}"].sum()) * X.hours_scale


def expected_cost(Xs, scen, sol):
    """Investment + expected operating cost, recomputed from a solution."""
    return investment_cost(Xs[scen[0][0]], sol) + sum(prob * sum(scenario_costs(Xs[s], sol, s)) for s, _, prob in scen)


# ================================================================================================================
# value of the stochastic solution
# ================================================================================================================
def value_of_stochastic_solution(Xs, scen, cfg, rp_info, out_dir):
    """EEV = expected cost of all scenarios with the investment of the deterministic model (cfg['vss_scenario']);
    VSS = EEV - RP. RP is known only within the MIP gap, EEV (an LP for the fixed investment) is exact."""
    ref = cfg["vss_scenario"]
    sub = os.path.join(out_dir, "vss"); os.makedirs(sub, exist_ok=True)
    X_ref = Xs[ref] if ref in Xs else build_inputs(dict(cfg, scenario=ref))
    m, V = build_det(X_ref, cfg)
    det_sol, det_info = solve(m, V, cfg, sub)
    fixed = {k: (np.round(det_sol[k]) if k == "v" else np.maximum(det_sol[k], 0.0)) for k in FIRST}
    fixed["xP"] = fixed["xP"] * fixed["v"]; fixed["xE"] = fixed["xE"] * fixed["v"]       # nothing in zones that are not opened
    m, V = build_model(Xs, scen, cfg, fixed=fixed)
    eev_sol, eev_info = solve(m, V, cfg, sub)
    det_s, eev_s = det_info["runtime_s"], eev_info["runtime_s"]
    rp, eev = rp_info["objective"], eev_info["objective"]
    gap_usd = abs(rp - rp_info["bound"]) if np.isfinite(rp_info.get("bound", np.nan)) else np.nan
    return dict(ref=ref, det_objective=det_info["objective"], det_xP=fixed["xP"], det_xE=fixed["xE"], eev=eev, rp=rp, vss=eev - rp,
                rp_gap_usd=gap_usd, eev_sol=eev_sol, det_runtime_s=det_s, eev_runtime_s=eev_s)


# ================================================================================================================
# results and checks
# ================================================================================================================
def _line_util(X, f):
    return np.maximum(f / np.maximum(X.f_fwd, 1e-6), -f / np.maximum(X.f_rev, 1e-6))


def report(Xs, scen, sol, info, cfg, out_dir, vss=None, timing=None):
    X0 = Xs[scen[0][0]]; Zn = X0.zones; hs = X0.hours_scale
    gd = np.where(X0.dual)[0]; zp = np.where(X0.ps_p > 0)[0]
    v, xP, xE = np.round(sol["v"]), sol["xP"], sol["xE"]
    lines = []
    out = lines.append

    inv = investment_cost(X0, sol)
    costs = {s: scenario_costs(Xs[s], sol, s) for s, _, _ in scen}
    exp_gen = sum(prob * costs[s][0] for s, _, prob in scen); exp_shed = sum(prob * costs[s][1] for s, _, prob in scen)
    total = inv + exp_gen + exp_shed
    rel = (total - info["objective"]) / max(abs(info["objective"]), 1)

    out(f"run: stochastic, scenarios {[s for s, _, _ in scen]}, horizon {cfg['horizon'] or 'full year'} ({len(X0.ts)} h each), solver {cfg['solver']}")
    out(f"status {info['status']}, objective {info['objective']:,.0f} $/yr, gap {info['gap']}, runtime {info['runtime_s']:.0f} s")
    out(f"  investment  {inv:,.0f}   expected generation {exp_gen:,.0f}   expected load shedding {exp_shed:,.0f}")
    out(f"  [check] objective recomputed from the solution: relative difference {rel:.2e} (should be < 1e-4)")
    out(f"  [check] probabilities sum to {sum(p for _, _, p in scen):.6f}")

    out("\nnew storage (Li-ion), one investment for all scenarios")
    rows = []
    for k, z in enumerate(Zn):
        rows.append(dict(zone=z, built=int(v[k]), power_mw=round(xP[k], 1), energy_mwh=round(xE[k], 1),
                         duration_h=round(xE[k] / xP[k], 2) if xP[k] > 1e-6 else 0.0, existing_battery_mw=X0.bat_p0[k], existing_ps_mw=X0.ps_p[k],
                         x_max_mw=(X0.x_max[k] if X0.x_max[k] < X_BIG else np.nan), goal_mw=X0.goal_zone[k]))
    sit = pd.DataFrame(rows)
    out(sit[sit.built == 1].to_string(index=False) if sit.built.sum() else "  none")
    out(f"  total {xP.sum():,.0f} MW / {xE.sum():,.0f} MWh in {int(v.sum())} zones"
        + ("" if np.isnan(X0.goal_state) else f"   (statewide target {X0.goal_state:,.0f} MW: {'binding' if xP.sum() < X0.goal_state + 1 else 'not binding'})"))

    # ---- per scenario ---------------------------------------------------------------------------------------------------
    srows, eue = [], {}
    lu_w = 0.0; lu_max = 0.0; n_sim = 0; resid = 0.0
    for s, label, prob in scen:
        X = Xs[s]
        p, po, w, shed, f = (sol[f"{k}|{s}"] for k in ["p", "po", "w", "shed", "f"])
        ch, dis = sol[f"ch|{s}"], sol[f"dis|{s}"]
        bal = (np.eye(len(Zn))[X.gen_zone].T @ p) + (np.eye(len(Zn))[X.gen_zone[gd]].T @ po) + w + dis - ch + shed
        B = np.zeros((len(Zn), len(X.lines))); B[X.line_to, np.arange(len(X.lines))] += 1; B[X.line_from, np.arange(len(X.lines))] -= 1
        bal += B @ f
        if len(zp):
            bal[zp] += sol[f"disp|{s}"] - sol[f"chp|{s}"]
        resid = max(resid, float(np.abs(bal - X.demand).max()))
        n_sim += int((np.minimum(ch, dis) > 1e-3).sum())
        lu = _line_util(X, f); lu_w = lu_w + prob * (lu >= 0.95).mean(1); lu_max = np.maximum(lu_max, lu.max(1))
        fuel_bind = int(((X.fuel_gas_gen @ p[:, X.fuel_hours]) > X.fuel_gas_cap - 1).sum()) if len(X.fuel_hours) else 0
        eue[s] = shed.sum(1) * hs
        gen_c, shed_c = costs[s]
        load = X.demand.sum(0); in_winter = np.isin(X.ts.month, WINTER_PEAK_MONTHS)
        srows.append(dict(scenario=s, label=label, probability=round(prob, 4),
                          winter_peak_demand_mw=round(float(load[in_winter].max())) if in_winter.any() else np.nan,
                          annual_peak_demand_mw=round(float(load.max())),
                          generation_musd=round(gen_c / 1e6, 1), shedding_musd=round(shed_c / 1e6, 1), operating_musd=round((gen_c + shed_c) / 1e6, 1),
                          unserved_mwh=round(float(shed.sum() * hs), 1), unserved_hours=int((shed.sum(0) > 1e-3).sum()),
                          peak_unserved_mw=round(float(shed.sum(0).max()), 1),
                          re_curtailed_gwh=round(float((X.re_avail - w).sum() * hs / 1e3), 1), oil_dual_gwh=round(float(po.sum() * hs / 1e3), 1),
                          battery_discharge_gwh=round(float(dis.sum() * hs / 1e3), 1), fuel_limit_hours=len(X.fuel_hours), gas_limit_binding_hours=fuel_bind))
        zh = {"timestamp": X.ts}
        for k, z in enumerate(Zn):
            zh[f"{z}_demand"] = X.demand[k]; zh[f"{z}_shed"] = shed[k]; zh[f"{z}_re_used"] = w[k]
            zh[f"{z}_re_curtailed"] = X.re_avail[k] - w[k]; zh[f"{z}_bat_net"] = dis[k] - ch[k]; zh[f"{z}_bat_soc"] = sol[f"e|{s}"][k]
        zdf = pd.DataFrame(zh); num = zdf.columns[1:]; zdf[num] = zdf[num].round(2)
        zdf.to_csv(os.path.join(out_dir, f"zone_hourly_{s}.csv.gz"), index=False)
        gh = pd.DataFrame(p.T, index=X.ts, columns=X.gen.gen_id)
        for j, g in enumerate(gd):
            gh[X.gen.gen_id[g] + "_oil"] = po[j]
        gh.round(2).to_csv(os.path.join(out_dir, f"gen_hourly_{s}.csv.gz"))
        pd.DataFrame(f.T, index=X.ts, columns=X.lines.index).round(2).to_csv(os.path.join(out_dir, f"line_flow_{s}.csv.gz"))
    sdf = pd.DataFrame(srows)
    out("\nscenarios (costs in M$/yr, energy per year)")
    out(sdf.drop(columns="label").to_string(index=False))
    out(f"  [check] hours with simultaneous charge and discharge (battery, all scenarios): {n_sim}")
    out(f"  [check] max zonal balance residual {resid:.2e} MW")

    # ---- expected unserved energy (EUE) ------------------------------------------------------------------------------
    edf = pd.DataFrame(eue, index=Zn); edf.index.name = "zone"
    edf["expected"] = sum(prob * edf[s] for s, _, prob in scen)
    out(f"\nexpected unserved energy (EUE) {edf.expected.sum():,.1f} MWh/yr; by scenario "
        + ", ".join(f"{s} {edf[s].sum():,.1f}" for s, _, _ in scen))
    if edf.expected.sum() > 1e-3:
        out("  by zone (MWh/yr): " + ", ".join(f"{z} {x:,.1f}" for z, x in edf.expected.items() if x > 1e-3))

    lut = pd.DataFrame(dict(line_id=X0.lines.index, from_zone=X0.lines.from_zone.values, to_zone=X0.lines.to_zone.values,
                            limit_fwd_mw=X0.f_fwd.max(1), limit_rev_mw=X0.f_rev.max(1),
                            share_hours_ge95=np.round(lu_w, 4), max_util=np.round(lu_max, 4)))
    out("lines at >= 95% of limit (expected share of hours): " + ", ".join(f"{lid} {x:.0%}" for lid, x in zip(X0.lines.index, lu_w) if x > 0.01))

    # ---- value of the stochastic solution -------------------------------------------------------------------------------
    vss_json = None
    if vss is not None:
        out(f"\nvalue of the stochastic solution (deterministic model on {vss['ref']})")
        out(f"  deterministic investment: {vss['det_xP'].sum():,.0f} MW / {vss['det_xE'].sum():,.0f} MWh in "
            + (", ".join(f"{z} {x:,.0f}" for z, x in zip(Zn, vss['det_xP']) if x > 1e-6) or "no zone"))
        out(f"  EEV {vss['eev']:,.0f} $/yr   RP {vss['rp']:,.0f} $/yr   VSS = EEV - RP = {vss['vss']:,.0f} $/yr ({vss['vss'] / max(abs(vss['rp']), 1):.2%} of RP)")
        eev_eue = {s: float(vss["eev_sol"][f"shed|{s}"].sum() * hs) for s, _, _ in scen}
        out(f"  EUE with the deterministic investment {sum(prob * eev_eue[s] for s, _, prob in scen):,.1f} MWh/yr; by scenario "
            + ", ".join(f"{s} {x:,.1f}" for s, x in eev_eue.items()))
        if abs(vss["vss"]) < 1.0:
            out("  the deterministic investment is as good as the stochastic one: VSS = 0")
        elif np.isfinite(vss["rp_gap_usd"]) and vss["vss"] < vss["rp_gap_usd"]:
            out(f"  [check] VSS is below the MIP gap of RP ({vss['rp_gap_usd']:,.0f} $/yr): not significant at mip_gap = {cfg['mip_gap']}; "
                "lower mip_gap to resolve it")
        vss_json = dict(reference_scenario=vss["ref"], eev=vss["eev"], rp=vss["rp"], vss=vss["vss"], rp_gap_usd=vss["rp_gap_usd"],
                        det_power_mw=dict(zip(Zn, np.round(vss["det_xP"], 1).tolist())), det_energy_mwh=dict(zip(Zn, np.round(vss["det_xE"], 1).tolist())),
                        eue_det_investment_mwh=eev_eue)

    if timing:
        out("\ntime (s): " + ", ".join(f"{k} {x:,.0f}" for k, x in timing.items())
            + (f"   (solver only: DET {vss['det_runtime_s']:,.0f}, EEV {vss['eev_runtime_s']:,.0f})" if vss is not None else ""))
    out("\nnotes: " + "; ".join(X0.notes[:-1] if cfg["fuel_constraint"] else X0.notes)
        + "; only the demand (and the fuel hours / caps that follow it) differs between scenarios")
    text = "\n".join(lines)
    print(text)

    with open(os.path.join(out_dir, "summary.txt"), "w") as fh:
        fh.write(text + "\n")
    sit.to_csv(os.path.join(out_dir, "siting.csv"), index=False)
    sdf.to_csv(os.path.join(out_dir, "scenarios.csv"), index=False)
    edf.round(2).to_csv(os.path.join(out_dir, "eue_by_zone.csv"))
    lut.to_csv(os.path.join(out_dir, "line_util.csv"), index=False)
    cfg_json = {k: (list(x) if isinstance(x, tuple) else x) for k, x in cfg.items()}
    cfg_json["scenario"] = "STO " + "+".join(s for s, _, _ in scen)         # title of the siting map
    with open(os.path.join(out_dir, "run.json"), "w") as fh:
        json.dump(dict(config=cfg_json, scenarios=[dict(scenario=s, label=lab, probability=p) for s, lab, p in scen],
                       info={k: (float(x) if isinstance(x, (int, float, np.floating)) else str(x)) for k, x in info.items()},
                       investment=inv, generation=exp_gen, shedding=exp_shed, eue_mwh=float(edf.expected.sum()), vss=vss_json, timing_s=timing),
                  fh, indent=1, default=str)
    try:                                          # the same solution in the standard format of model/basic/export.py (<run>/data/)
        from model.basic.export import export_run
        export_run(Xs, scen, sol, cfg, out_dir, info.get("objective"))
    except Exception as exc:                      # an export problem must not lose the solved run
        print(f"[export] skipped: {exc!r}")
    return sit, sdf


def run(cfg):
    scen = scenario_set(cfg)
    tag = "noESS" if cfg["no_new_storage"] else ("excl" + "-".join(cfg["exclude_zones"]) if cfg["exclude_zones"] else "base")
    hz = "" if not cfg["horizon"] else f"_{cfg['horizon'][0]}_{cfg['horizon'][1]}d"
    out_dir = os.path.join(ROOT, cfg["results_dir"], f"STO_{'-'.join(s for s, _, _ in scen)}_{tag}{hz}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    Xs = build_scenario_inputs(cfg, scen)
    m, V = build_model(Xs, scen, cfg)
    m.update()
    timing = {"read data and build model": time.time() - t0}
    print(f"scenarios: " + ", ".join(f"{s} ({p:.2f})" for s, _, p in scen))
    print(f"model: {m.NumVars:,} variables ({m.NumBinVars} binary), {m.NumConstrs:,} constraints, built in {time.time() - t0:.0f} s")
    t1 = time.time()
    sol, info = solve(m, V, cfg, out_dir)
    timing["solve"] = time.time() - t1
    del m                                         # free the solver model before the VSS solves
    t1 = time.time()
    vss = value_of_stochastic_solution(Xs, scen, cfg, info, out_dir) if cfg["vss"] else None
    if vss is not None:
        timing["VSS (two more models)"] = time.time() - t1
    timing["total before writing results"] = time.time() - t0
    report(Xs, scen, sol, info, cfg, out_dir, vss, timing)
    try:                                          # siting map (model/basic/plot_siting.py); links show the expected share of hours
        from model.basic.plot_siting import plot_siting
        print("map:", plot_siting(out_dir))
    except Exception as exc:                      # a plotting problem must not lose the solved run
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
    ap.add_argument("--exclude-zones", nargs="*", default=[])
    ap.add_argument("--no-fuel-constraint", action="store_true")
    ap.add_argument("--mip-gap", type=float, default=DEFAULTS["mip_gap"])
    ap.add_argument("--time-limit", type=float, default=DEFAULTS["time_limit_s"])
    a = ap.parse_args()
    cfg = dict(DEFAULTS, scenarios=tuple(a.scenarios) if a.scenarios else None, solver=a.solver, vss=a.vss, re_sheet=a.re_sheet,
               no_new_storage=a.no_new_storage, exclude_zones=tuple(a.exclude_zones), fuel_constraint=not a.no_fuel_constraint,
               mip_gap=a.mip_gap, time_limit_s=a.time_limit, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    if a.no_goal:
        cfg["goal_statewide_mw"] = None
    run(cfg)


if __name__ == "__main__":
    main()
