"""
deterministic.py -- deterministic zonal storage siting and sizing for NYISO 2030 (one scenario, 8760 h).

    python -m model.basic.deterministic                         # S1, full year, Gurobi
    python -m model.basic.deterministic --scenario S4
    python -m model.basic.deterministic --horizon 2030-01-20 14 # two-week test run (operating cost scaled to a year)
    python -m model.basic.deterministic --solver highs          # without a Gurobi licence (slower)
    python -m model.basic.deterministic --no-new-storage        # baseline without new storage

Formulation: docs/nyiso_storage_planning.tex, Section 3 (DET), with these choices:
  - first stage MILP: v_z binary siting, x^P_z, x^E_z sizing (Li-ion, NREL ATB costs in ESSData)
  - operation LP over 8760 h: representative generators (GenData Generators), dual-fuel units split into gas / oil output,
    zonal transport model with line and interface-group limits, renewables curtailable at no cost,
    existing batteries and pumped storage, load shedding at VOLL, winter fuel availability limit in F-K
  - no operating reserves, no unit commitment, no imports
Results go to results/<scenario>_<tag>_<time>/ (git-ignored): summary.txt, siting.csv, zone_hourly.csv.gz, gen_hourly.csv.gz.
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
from model.basic.inputs import build_inputs, X_BIG  # noqa: E402


# ================================================================================================================
# model
# ================================================================================================================
def add_first_stage(m, X, cfg):
    """Investment variables and constraints (eq. inv-max, inv-dur, inv-tgt). Returns the variables and C^inv."""
    Z = len(X.zones)
    V = {}
    V["v"] = m.addMVar(Z, vtype=GRB.BINARY, name="v")
    V["xP"] = m.addMVar(Z, lb=0.0, name="xP")
    V["xE"] = m.addMVar(Z, lb=0.0, name="xE")
    v, xP, xE = V["v"], V["xP"], V["xE"]
    m.addConstr(xP >= X.x_min * v, name="size_min")
    m.addConstr(xP <= X.x_max * v, name="size_max")
    m.addConstr(xE >= X.tau_min * xP, name="dur_min")
    m.addConstr(xE <= X.tau_max * xP, name="dur_max")
    na = np.where(~X.allow)[0]
    if len(na):
        m.addConstr(v[na] == 0, name="not_allowed")
    if cfg["n_max_sites"] is not None:
        m.addConstr(v.sum() <= cfg["n_max_sites"], name="n_sites")
    if not np.isnan(X.goal_state):
        m.addConstr(xP.sum() >= X.goal_state, name="goal_state")
    gz = np.where(X.goal_zone > 0)[0]
    if len(gz):
        m.addConstr(xP[gz] >= X.goal_zone[gz], name="goal_zone")
    inv = X.c_fix @ v + X.c_p * xP.sum() + X.c_e * xE.sum()
    return V, inv


def add_operation(m, X, cfg, xP, xE, tag=""):
    """Operating variables and constraints of one scenario (eq. bal ... ls) for the investment xP, xE.

    Returns the variables and the operating cost C^op of the horizon (not yet scaled to a year).
    tag is added to all names; the stochastic model calls this once per scenario (tag = "_S1", ...).
    """
    Z, G, L, I, T = len(X.zones), len(X.gen), len(X.lines), len(X.group_lim), X.demand.shape[1]
    V = {}
    V["p"] = m.addMVar((G, T), lb=0.0, ub=X.pmax, name="p" + tag)                     # primary fuel output
    gd = np.where(X.dual)[0]
    V["po"] = m.addMVar((len(gd), T), lb=0.0, ub=X.pmax[gd], name="po" + tag)         # oil output of dual-fuel units
    V["w"] = m.addMVar((Z, T), lb=0.0, ub=X.re_avail, name="w" + tag)                  # renewables used
    V["shed"] = m.addMVar((Z, T), lb=0.0, ub=X.demand, name="shed" + tag)
    V["f"] = m.addMVar((L, T), lb=-X.f_rev, ub=X.f_fwd, name="f" + tag)
    V["ch"] = m.addMVar((Z, T), lb=0.0, name="ch" + tag)                               # battery (existing + new)
    V["dis"] = m.addMVar((Z, T), lb=0.0, name="dis" + tag)
    V["e"] = m.addMVar((Z, T), lb=0.0, name="e" + tag)
    zp = np.where(X.ps_p > 0)[0]
    V["chp"] = m.addMVar((len(zp), T), lb=0.0, ub=np.repeat(X.ps_p[zp, None], T, 1), name="chp" + tag)   # pumped storage
    V["disp"] = m.addMVar((len(zp), T), lb=0.0, ub=np.repeat(X.ps_p[zp, None], T, 1), name="disp" + tag)
    V["ep"] = m.addMVar((len(zp), T), lb=0.0, ub=np.repeat(X.ps_e[zp, None], T, 1), name="ep" + tag)
    p, po, w, shed, f, ch, dis, e = (V[k] for k in ["p", "po", "w", "shed", "f", "ch", "dis", "e"])
    chp, disp, ep = V["chp"], V["disp"], V["ep"]
    ones = np.ones((1, T))

    # ---- zonal power balance ----------------------------------------------------------------------------------------
    A_gen = np.zeros((Z, G)); A_gen[X.gen_zone, np.arange(G)] = 1
    A_dual = A_gen[:, gd]
    B = np.zeros((Z, L)); B[X.line_to, np.arange(L)] += 1; B[X.line_from, np.arange(L)] -= 1   # inflow - outflow
    A_ps = np.zeros((Z, len(zp))); A_ps[zp, np.arange(len(zp))] = 1
    m.addConstr(A_gen @ p + A_dual @ po + w + B @ f + dis - ch + A_ps @ (disp - chp) + shed == X.demand, name="balance" + tag)

    # ---- generation and transmission ------------------------------------------------------------------------------
    if len(gd):
        m.addConstr(p[gd] + po <= X.pmax[gd], name="dual_cap" + tag)
    if I:
        m.addConstr(X.group_coef @ f <= X.group_lim[:, None] @ ones, name="interface" + tag)

    # ---- winter fuel availability (zones F-K, hours with a load tier) ------------------------------------------------
    th = X.fuel_hours
    if len(th):
        gas = X.fuel_gas_gen.astype(float)[None, :]
        oil_pri = X.fuel_oil_gen.astype(float)[None, :]
        oil_dual = X.fuel_gas_gen[gd].astype(float)[None, :]           # dual units in the fuel zones
        gas_out = gas @ p[:, th]
        m.addConstr(gas_out <= X.fuel_gas_cap[None, :], name="fuel_gas" + tag)
        m.addConstr(gas_out + oil_pri @ p[:, th] + oil_dual @ po[:, th] <= X.fuel_total_cap[None, :], name="fuel_total" + tag)

    # ---- storage ------------------------------------------------------------------------------------------------------
    P0, E0 = X.bat_p0[:, None] @ ones, X.bat_e0[:, None] @ ones
    m.addConstr(ch <= P0 + xP[:, None] @ ones, name="bat_ch" + tag)
    m.addConstr(dis <= P0 + xP[:, None] @ ones, name="bat_dis" + tag)
    m.addConstr(e <= E0 + xE[:, None] @ ones, name="bat_e" + tag)
    eta, etp = X.eta_bat, X.eta_ps
    # SOC: e_t = e_{t-1} + eta*ch_t - dis_t/eta ; e_{-1} = soc_init * E (cyclic: e_{T-1} = same value)
    s0 = cfg["soc_init_frac"]
    m.addConstr(e[:, 1:] == e[:, :-1] + eta * ch[:, 1:] - (1 / eta) * dis[:, 1:], name="bat_soc" + tag)
    m.addConstr(e[:, 0] == s0 * (X.bat_e0 + xE) + eta * ch[:, 0] - (1 / eta) * dis[:, 0], name="bat_soc0" + tag)
    m.addConstr(e[:, T - 1] == s0 * (X.bat_e0 + xE), name="bat_cyclic" + tag)
    if len(zp):
        m.addConstr(ep[:, 1:] == ep[:, :-1] + etp * chp[:, 1:] - (1 / etp) * disp[:, 1:], name="ps_soc" + tag)
        m.addConstr(ep[:, 0] == s0 * X.ps_e[zp] + etp * chp[:, 0] - (1 / etp) * disp[:, 0], name="ps_soc0" + tag)
        m.addConstr(ep[:, T - 1] == s0 * X.ps_e[zp], name="ps_cyclic" + tag)

    op = (X.cost[None, :] @ p).sum() + (X.cost_oil[gd][None, :] @ po).sum() + X.voll * shed.sum()
    return V, op


def build_model(X, cfg):
    m = gp.Model("nyiso_det")
    V, inv = add_first_stage(m, X, cfg)
    V_op, op = add_operation(m, X, cfg, V["xP"], V["xE"])
    V.update(V_op)
    m.setObjective(inv + X.hours_scale * op, GRB.MINIMIZE)
    return m, V


# ================================================================================================================
# solve
# ================================================================================================================
def solve(m, V, cfg, out_dir):
    if cfg["solver"] == "gurobi":
        m.Params.MIPGap = cfg["mip_gap"]; m.Params.TimeLimit = cfg["time_limit_s"]; m.Params.Threads = cfg["threads"]
        m.Params.Method = 2                      # barrier for the large root LP
        m.Params.LogFile = os.path.join(out_dir, "gurobi.log")
        m.optimize()
        if m.SolCount == 0:
            if m.Status == GRB.INFEASIBLE:
                m.computeIIS(); m.write(os.path.join(out_dir, "infeasible.ilp"))
            raise RuntimeError(f"no solution, Gurobi status {m.Status}")
        sol = {k: var.X for k, var in V.items()}
        info = dict(status=int(m.Status), objective=m.ObjVal, bound=m.ObjBound, gap=m.MIPGap, runtime_s=m.Runtime)
        return sol, info
    if cfg["solver"] == "highs":
        import highspy
        m.update()
        mps = os.path.join(out_dir, "model.mps")
        m.write(mps)
        h = highspy.Highs(); h.setOptionValue("mip_rel_gap", cfg["mip_gap"]); h.setOptionValue("time_limit", float(cfg["time_limit_s"]))
        h.setOptionValue("log_file", os.path.join(out_dir, "highs.log"))
        h.readModel(mps); t0 = time.time(); h.run()
        x = np.array(h.getSolution().col_value)
        if x.size == 0:
            raise RuntimeError(f"no solution, HiGHS status {h.modelStatusToString(h.getModelStatus())}")
        sol = {}
        for k, var in V.items():                 # MVar columns are contiguous; map by the first variable's index
            flat = var.reshape(-1).tolist() if var.ndim > 1 else var.tolist()
            if not flat:
                sol[k] = np.zeros(var.shape); continue
            i0 = flat[0].index
            sol[k] = x[i0:i0 + len(flat)].reshape(var.shape)
        info_ = h.getInfo()
        info = dict(status=h.modelStatusToString(h.getModelStatus()), objective=info_.objective_function_value,
                    bound=getattr(info_, "mip_dual_bound", np.nan), gap=getattr(info_, "mip_gap", np.nan), runtime_s=time.time() - t0)
        return sol, info
    raise ValueError(cfg["solver"])


# ================================================================================================================
# results and checks
# ================================================================================================================
def report(X, sol, info, cfg, out_dir):
    Zn = X.zones; gd = np.where(X.dual)[0]; zp = np.where(X.ps_p > 0)[0]
    v, xP, xE = np.round(sol["v"]), sol["xP"], sol["xE"]
    p, po, w, shed, f = sol["p"], sol["po"], sol["w"], sol["shed"], sol["f"]
    ch, dis, e = sol["ch"], sol["dis"], sol["e"]
    lines = []
    out = lines.append

    inv = float(X.c_fix @ v + X.c_p * xP.sum() + X.c_e * xE.sum())
    gen_cost = float(X.cost @ p.sum(1) + X.cost_oil[gd] @ po.sum(1)) * X.hours_scale
    shed_cost = float(X.voll * shed.sum()) * X.hours_scale
    total = inv + gen_cost + shed_cost
    rel = (total - info["objective"]) / max(abs(info["objective"]), 1)

    out(f"run: scenario {cfg['scenario']}, horizon {cfg['horizon'] or 'full year'} ({len(X.ts)} h), solver {cfg['solver']}")
    out(f"status {info['status']}, objective {info['objective']:,.0f} $/yr, gap {info['gap']}, runtime {info['runtime_s']:.0f} s")
    out(f"  investment  {inv:,.0f}   generation {gen_cost:,.0f}   load shedding {shed_cost:,.0f}")
    out(f"  [check] objective recomputed from the solution: relative difference {rel:.2e} (should be < 1e-4)")
    out("\nnew storage (Li-ion)")
    rows = []
    for k, z in enumerate(Zn):
        rows.append(dict(zone=z, built=int(v[k]), power_mw=round(xP[k], 1), energy_mwh=round(xE[k], 1),
                         duration_h=round(xE[k] / xP[k], 2) if xP[k] > 1e-6 else 0.0, existing_battery_mw=X.bat_p0[k], existing_ps_mw=X.ps_p[k],
                         x_max_mw=(X.x_max[k] if X.x_max[k] < X_BIG else np.nan), goal_mw=X.goal_zone[k]))
    sit = pd.DataFrame(rows)
    out(sit[sit.built == 1].to_string(index=False) if sit.built.sum() else "  none")
    out(f"  total {xP.sum():,.0f} MW / {xE.sum():,.0f} MWh in {int(v.sum())} zones")
    head = [(z, xP[k] / X.x_max[k]) for k, z in enumerate(Zn) if 0 < X.x_max[k] < X_BIG and xP[k] > 0.8 * X.x_max[k]]
    if (X.x_max < X_BIG).any():
        out(f"  [check] zones at > 80% of x_max (siting limit may bind): {[f'{z} {r:.0%}' for z, r in head] or 'none'}")
    else:
        out("  no siting limit per zone (x_max_by_zone = None)")

    T = len(X.ts); hs = X.hours_scale
    simul = np.minimum(ch, dis); n_sim = int((simul > 1e-3).sum())
    out(f"  [check] hours with simultaneous charge and discharge (battery): {n_sim}, max overlap {simul.max():.3f} MW")
    if len(zp):
        sp = np.minimum(sol["chp"], sol["disp"]); out(f"  [check] same for pumped storage: {int((sp > 1e-3).sum())}")

    bal = (np.eye(len(Zn))[X.gen_zone].T @ p) + (np.eye(len(Zn))[X.gen_zone[gd]].T @ po) + w + dis - ch + shed
    B = np.zeros((len(Zn), len(X.lines))); B[X.line_to, np.arange(len(X.lines))] += 1; B[X.line_from, np.arange(len(X.lines))] -= 1
    bal += B @ f
    if len(zp):
        bal[zp] += sol["disp"] - sol["chp"]
    out(f"  [check] max zonal balance residual {np.abs(bal - X.demand).max():.2e} MW")

    out("\nenergy (per year)")
    out(f"  demand {X.demand.sum() * hs / 1e6:,.1f} TWh, unserved {shed.sum() * hs / 1e3:,.1f} GWh "
        f"in {int((shed.sum(0) > 1e-3).sum())} h, by zone {dict(zip(Zn, (shed.sum(1) * hs / 1e3).round(1).tolist()))} GWh")
    out(f"  renewables used {w.sum() * hs / 1e6:,.1f} of {X.re_avail.sum() * hs / 1e6:,.1f} TWh available")
    out(f"  thermal {p.sum() * hs / 1e6:,.1f} TWh, of which oil in dual-fuel units {po.sum() * hs / 1e6:,.2f} TWh")
    out(f"  battery discharge {dis.sum() * hs / 1e6:,.2f} TWh, cycles/yr {dis.sum() * hs / max(X.bat_e0.sum() + xE.sum(), 1):.0f}")
    if len(X.fuel_hours):
        gas_out = X.fuel_gas_gen @ p[:, X.fuel_hours]
        out(f"  winter fuel limit: {len(X.fuel_hours)} h, gas limit binding in {int((gas_out > X.fuel_gas_cap - 1).sum())} h")
    lu = np.maximum(f / np.maximum(X.f_fwd, 1e-6), -f / np.maximum(X.f_rev, 1e-6))
    lut = pd.DataFrame(dict(line_id=X.lines.index, from_zone=X.lines.from_zone.values, to_zone=X.lines.to_zone.values,
                            limit_fwd_mw=X.f_fwd.max(1), limit_rev_mw=X.f_rev.max(1),
                            share_hours_ge95=(lu >= 0.95).mean(1).round(4), max_util=lu.max(1).round(4)))
    out("  lines at >= 95% of limit (share of hours): " +
        ", ".join(f"{lid} {s:.0%}" for lid, s in zip(X.lines.index, (lu >= 0.95).mean(1)) if s > 0.01))
    out("\nnotes: " + "; ".join(X.notes))
    text = "\n".join(lines)
    print(text)

    with open(os.path.join(out_dir, "summary.txt"), "w") as fh:
        fh.write(text + "\n")
    sit.to_csv(os.path.join(out_dir, "siting.csv"), index=False)
    lut.to_csv(os.path.join(out_dir, "line_util.csv"), index=False)
    zh = {"timestamp": X.ts}
    for k, z in enumerate(Zn):
        zh[f"{z}_demand"] = X.demand[k]; zh[f"{z}_shed"] = shed[k]; zh[f"{z}_re_used"] = w[k]
        zh[f"{z}_re_curtailed"] = X.re_avail[k] - w[k]; zh[f"{z}_bat_net"] = dis[k] - ch[k]; zh[f"{z}_bat_soc"] = e[k]
    zdf = pd.DataFrame(zh); num = zdf.columns[1:]; zdf[num] = zdf[num].round(2)
    zdf.to_csv(os.path.join(out_dir, "zone_hourly.csv.gz"), index=False)
    gh = pd.DataFrame(p.T, index=X.ts, columns=X.gen.gen_id)
    for j, g in enumerate(gd):
        gh[X.gen.gen_id[g] + "_oil"] = po[j]
    gh.round(2).to_csv(os.path.join(out_dir, "gen_hourly.csv.gz"))
    pd.DataFrame(f.T, index=X.ts, columns=X.lines.index).round(2).to_csv(os.path.join(out_dir, "line_flow.csv.gz"))
    with open(os.path.join(out_dir, "run.json"), "w") as fh:
        json.dump(dict(config={k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.items()},
                       info={k: (float(v) if isinstance(v, (int, float, np.floating)) else str(v)) for k, v in info.items()},
                       investment=inv, generation=gen_cost, shedding=shed_cost), fh, indent=1, default=str)
    try:                                          # the same solution in the standard format of model/basic/export.py (<run>/data/)
        from model.basic.export import export_run
        sid = cfg["scenario"]
        export_run({sid: X}, [(sid, "", 1.0)], {(k if k in ("v", "xP", "xE") else f"{k}|{sid}"): a for k, a in sol.items()},
                   cfg, out_dir, info.get("objective"))
    except Exception as exc:                      # an export problem must not lose the solved run
        print(f"[export] skipped: {exc!r}")
    return sit


def run(cfg):
    tag = "noESS" if cfg["no_new_storage"] else ("excl" + "-".join(cfg["exclude_zones"]) if cfg["exclude_zones"] else "base")
    hz = "" if not cfg["horizon"] else f"_{cfg['horizon'][0]}_{cfg['horizon'][1]}d"
    out_dir = os.path.join(ROOT, cfg["results_dir"], f"DET_{cfg['scenario']}_{tag}{hz}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    X = build_inputs(cfg)
    m, V = build_model(X, cfg)
    m.update()
    print(f"model: {m.NumVars:,} variables ({m.NumBinVars} binary), {m.NumConstrs:,} constraints, built in {time.time() - t0:.0f} s")
    sol, info = solve(m, V, cfg, out_dir)
    report(X, sol, info, cfg, out_dir)
    try:                                          # siting map is drawn for every run (model/basic/plot_siting.py)
        from model.basic.plot_siting import plot_siting
        print("map:", plot_siting(out_dir))
    except Exception as exc:                      # a plotting problem must not lose the solved run
        print(f"[plot_siting] skipped: {exc!r}")
    print(f"\nresults in {out_dir}")
    return X, sol, info, out_dir


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", default=DEFAULTS["scenario"])
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-20 14")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=DEFAULTS["solver"])
    ap.add_argument("--no-new-storage", action="store_true")
    ap.add_argument("--exclude-zones", nargs="*", default=[])
    ap.add_argument("--no-fuel-constraint", action="store_true")
    ap.add_argument("--time-limit", type=float, default=DEFAULTS["time_limit_s"])
    a = ap.parse_args()
    cfg = dict(DEFAULTS, scenario=a.scenario, solver=a.solver, no_new_storage=a.no_new_storage,
               exclude_zones=tuple(a.exclude_zones), fuel_constraint=not a.no_fuel_constraint, time_limit_s=a.time_limit,
               horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run(cfg)


if __name__ == "__main__":
    main()
