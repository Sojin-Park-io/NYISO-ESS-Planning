"""
stochastic_largeload.py -- the stochastic storage planning model with its extensions as switches.

    python -m model.modelingoption.stochastic_largeload --large-load 0.5                     # 50 % of the requested large loads, reserves on
    python -m model.modelingoption.stochastic_largeload --large-load 0.5 --flexible-price 1000   # flexible part can be reduced at 1,000 $/MWh
    python -m model.modelingoption.stochastic_largeload --large-load 1.0 --no-reserves       # all requested loads, without reserves
    python -m model.modelingoption.stochastic_largeload --large-load 0                       # no large load: = model.modelingoption.stochastic_reserve
    python -m model.modelingoption.stochastic_largeload --large-load 0.25 --no-goal --vss --horizon 2030-01-15 28

One model, three switches (settings in LARGELOAD_DEFAULTS):

    reserves           True / False     locational operating reserves (model/modelingoption/stochastic_reserve.py, data_v4/Reserve_v4.xlsx)
    large_load_share   0 ... 1          share of the requested large loads added to the demand (data_v4/LargeLoad_v4.xlsx)
    cold_outage        False            cold-weather generator outages: not built yet, the switch is reserved for it

With all switches off this is model/basic/stochastic.py; with only reserves on it is model/modelingoption/stochastic_reserve.py. Neither of
them, nor model/basic/deterministic.py, is changed: this module builds the reserve model and adds the large loads on top.
Formulation of the large-load part: docs/nyiso_storage_planning_largeload.tex.

What the large-load switch does, per scenario and hour:
  - adds  share x requested MW  to the demand of each zone, flat over the day (summer MW May-Oct, winter MW Nov-Apr)
  - a part of the added load (flexible_share) is flexible: it can be reduced at large_load_flexible_price instead of the
    value of lost load. With the price left at None the flexible load is treated like any other load.
  - the hours and caps of the winter fuel limit stay those of the baseline demand
Results go to results/STOLL_<tag>_<time>/ (git-ignored).
"""
import argparse
import contextlib
import dataclasses
import datetime
import io
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic.deterministic import solve  # noqa: E402
from model.modelingoption.largeload_inputs import build_largeload_inputs  # noqa: E402
from model.modelingoption.reserve_inputs import build_reserve_inputs  # noqa: E402
from model.basic import stochastic as base  # noqa: E402
from model.modelingoption import stochastic_reserve as sr  # noqa: E402

LARGELOAD_DEFAULTS = dict(
    sr.RESERVE_DEFAULTS,                   # includes reserves=True and mip_gap=1e-4
    large_load_share=0.0,                  # 0 = no additional large load; 0.25, 0.5, 1.0 = share of LargeLoad_v4 Zonal
    large_load_data="LargeLoad_v4.xlsx",   # workbook in data_dir
    large_load_flexible_share=None,        # None = LargeLoad_v4 Parameters flexible_share (0.35); 0 = no flexible load
    large_load_flexible_price=None,        # None = flexible load priced like other load (VOLL); a number = $/MWh, e.g. 1000
    cold_outage=False,                     # reserved for the cold-weather outage extension (not built yet)
)
FIRST = ["v", "xP", "xE"]


# ================================================================================================================
# inputs and model
# ================================================================================================================
def build_all_inputs(cfg, scen):
    """Baseline inputs, large-load inputs, inputs with the large load added to the demand, and reserve inputs."""
    Xs0 = base.build_scenario_inputs(cfg, scen)                       # baseline: demand of DemData, fuel hours and caps
    LLs = {s: build_largeload_inputs(cfg, Xs0[s]) for s in Xs0}
    # only the demand changes. fuel_hours / fuel caps were set from the baseline demand and are kept as they are.
    Xs = {s: dataclasses.replace(X, demand=X.demand + LLs[s].add) for s, X in Xs0.items()}
    Rs = {s: build_reserve_inputs(cfg, Xs[s]) for s in Xs} if cfg["reserves"] else {s: None for s in Xs}
    return Xs, LLs, Rs


def build_model(Xs, LLs, Rs, scen, cfg, fixed=None):
    """Reserve model (or the base model when reserves are off) on the demand with large loads, plus the flexible load."""
    m, V = sr.build_model(Xs, Rs, scen, cfg, fixed=fixed)
    for s, _, prob in scen:
        X, LL = Xs[s], LLs[s]
        if LL.share > 0 and LL.flex_is_cheap and LL.flex.max() > 0:
            # uf = the part of the unserved demand that is flexible load. It is unserved at flex_price instead of the VOLL:
            # the objective already charges VOLL * shed, so uf gets the difference back. uf <= shed and uf <= flexible MW.
            credit = -X.hours_scale * prob * (X.voll - LL.flex_price)
            uf = m.addMVar(LL.flex.shape, lb=0.0, ub=LL.flex, obj=credit, name=f"uflex_{s}")
            m.addConstr(uf <= V[f"shed|{s}"], name=f"flex_in_shed_{s}")
            V[f"uf|{s}"] = uf
    return m, V


def flexible_curtailment(Xs, sol, s):
    """(Z, T) MW of flexible load reduced in scenario s (zeros when the flexible load is not cheaper than the VOLL)."""
    return sol[f"uf|{s}"] if f"uf|{s}" in sol else np.zeros_like(Xs[s].demand)


def value_of_stochastic_solution(Xs, LLs, Rs, scen, cfg, rp_info, out_dir):
    """EEV with the investment of the one-scenario model on cfg['vss_scenario'] (same switches); VSS = EEV - RP."""
    ref = cfg["vss_scenario"]
    assert ref in Xs, f"vss_scenario {ref} must be one of the scenarios of the run"
    sub = os.path.join(out_dir, "vss"); os.makedirs(sub, exist_ok=True)
    m, V = build_model(Xs, LLs, Rs, [(ref, "", 1.0)], cfg)
    det_sol, _ = solve(m, V, cfg, sub)
    fixed = {k: (np.round(det_sol[k]) if k == "v" else np.maximum(det_sol[k], 0.0)) for k in FIRST}
    fixed["xP"] = fixed["xP"] * fixed["v"]; fixed["xE"] = fixed["xE"] * fixed["v"]
    del m
    m, V = build_model(Xs, LLs, Rs, scen, cfg, fixed=fixed)
    eev_sol, eev_info = solve(m, V, cfg, sub)
    rp, eev = rp_info["objective"], eev_info["objective"]
    return dict(reference_scenario=ref, eev=eev, rp=rp, vss=eev - rp, det_power_mw=fixed["xP"], det_energy_mwh=fixed["xE"])


# ================================================================================================================
# results
# ================================================================================================================
def report(Xs, LLs, Rs, scen, sol, info, cfg, out_dir, vss=None, timing=None):
    X0 = Xs[scen[0][0]]; LL0 = LLs[scen[0][0]]; Zn = X0.zones; hs = X0.hours_scale
    uf = {s: flexible_curtailment(Xs, sol, s) for s, _, _ in scen}
    flex_cost = {s: LLs[s].flex_price * float(uf[s].sum()) * hs for s, _, _ in scen}
    exp_flex_cost = sum(p * flex_cost[s] for s, _, p in scen)
    exp_flex_mwh = sum(p * float(uf[s].sum()) * hs for s, _, p in scen)

    # ---- the report of the reserve model, on the firm part: unserved = shed - flexible, demand = demand - flexible ------------
    sol_firm = dict(sol); Xs_firm = {}
    for s, _, _ in scen:
        sol_firm[f"shed|{s}"] = np.maximum(sol[f"shed|{s}"] - uf[s], 0.0)
        Xs_firm[s] = dataclasses.replace(Xs[s], demand=Xs[s].demand - uf[s])
    info_firm = dict(info, objective=info["objective"] - exp_flex_cost)
    with contextlib.redirect_stdout(io.StringIO()):
        sr.report(Xs_firm, Rs, scen, sol_firm, info_firm, cfg, out_dir, None, None)
    with open(os.path.join(out_dir, "summary.txt")) as fh:
        inner_text = fh.read().rstrip()

    lines = []
    out = lines.append
    sw = f"reserves {'ON' if cfg['reserves'] else 'off'}, large load {LL0.share:.0%}, cold outage {'ON' if cfg['cold_outage'] else 'off'}"
    out(f"run: stochastic with extensions [{sw}], scenarios {[s for s, _, _ in scen]}, horizon {cfg['horizon'] or 'full year'} ({len(X0.ts)} h each), solver {cfg['solver']}")
    out(f"status {info['status']}, total objective {info['objective']:,.0f} $/yr, gap {info['gap']}, runtime {info['runtime_s']:.0f} s")
    rest = info["objective"] - exp_flex_cost
    out(f"  flexible load reduced {exp_flex_cost:,.0f}   everything else {rest:,.0f} (investment, generation, firm load shedding, reserve shortage; see below)")
    # check: recompute everything else from the solution of the firm part, as the inner reports do
    energy = base.expected_cost(Xs_firm, scen, sol_firm)
    res = sum(p * sum(sr.reserve_costs(Xs[s], Rs[s], sol, s)) for s, _, p in scen) if cfg["reserves"] else 0.0
    rel = (energy + res + exp_flex_cost - info["objective"]) / max(abs(info["objective"]), 1)
    out(f"  [check] total objective recomputed from the solution: relative difference {rel:.2e} (should be < 1e-4)")

    rows = []
    if LL0.share > 0:
        price = f"{LL0.flex_price:,.0f} $/MWh" + ("" if LL0.flex_is_cheap else " (= value of lost load: flexible load is treated like any other load)")
        out(f"\nlarge load: {LL0.share:.0%} of the requested additional load, flat in every hour; flexible part reducible at {price}")
        out("  added MW in winter (Nov-Apr): " + ", ".join(f"{z} {x:,.0f}" for z, x in zip(Zn, LL0.share * LL0.full_winter) if x > 0)
            + f"   NYCA {LL0.share * LL0.full_winter.sum():,.0f}")
        out("  added MW in summer (May-Oct): " + ", ".join(f"{z} {x:,.0f}" for z, x in zip(Zn, LL0.share * LL0.full_summer) if x > 0)
            + f"   NYCA {LL0.share * LL0.full_summer.sum():,.0f}")
        out(f"  of which flexible: {LL0.flex.sum(0).max():,.0f} MW; added energy {LL0.add.sum() * hs / 1e6:,.1f} TWh/yr "
            f"(baseline demand {(X0.demand - LL0.add).sum() * hs / 1e6:,.1f} TWh/yr)")
        for s, _, prob in scen:
            firm = np.maximum(sol[f"shed|{s}"] - uf[s], 0.0)
            rows.append(dict(scenario=s, probability=round(prob, 4), large_load_mw=round(float(LLs[s].add.sum(0).mean()), 1),
                             flexible_reduced_mwh=round(float(uf[s].sum() * hs), 1), flexible_reduced_hours=int((uf[s].sum(0) > 1e-3).sum()),
                             peak_flexible_reduced_mw=round(float(uf[s].sum(0).max()), 1),
                             flexible_cost_musd=round(flex_cost[s] / 1e6, 3),
                             firm_unserved_mwh=round(float(firm.sum() * hs), 1), firm_unserved_hours=int((firm.sum(0) > 1e-3).sum())))
        ldf = pd.DataFrame(rows)
        out("\nflexible and firm load not served, by scenario (per year)")
        out(ldf.to_string(index=False))
        out(f"expected flexible load reduced {exp_flex_mwh:,.1f} MWh/yr; by zone "
            + (", ".join(f"{z} {x:,.1f}" for z, x in zip(Zn, sum(p * uf[s].sum(1) * hs for s, _, p in scen)) if x > 1e-3) or "none"))
        sc_path = os.path.join(out_dir, "scenarios.csv")
        pd.read_csv(sc_path).merge(ldf.drop(columns="probability"), on="scenario").to_csv(sc_path, index=False)
        for s, _, _ in scen:
            hz = {"timestamp": Xs[s].ts}
            for k, z in enumerate(Zn):
                hz[f"{z}_large_load"] = LLs[s].add[k]; hz[f"{z}_flexible_reduced"] = uf[s][k]
            hdf = pd.DataFrame(hz); num = hdf.columns[1:]; hdf[num] = hdf[num].round(2)
            hdf.to_csv(os.path.join(out_dir, f"largeload_hourly_{s}.csv.gz"), index=False)
    else:
        out("\nlarge load: none (large_load_share = 0)")

    vss_json = None
    if vss is not None:
        out(f"\nvalue of the stochastic solution (one-scenario model on {vss['reference_scenario']}, same switches)")
        out(f"  its investment: {vss['det_power_mw'].sum():,.0f} MW / {vss['det_energy_mwh'].sum():,.0f} MWh in "
            + (", ".join(f"{z} {x:,.0f}" for z, x in zip(Zn, vss['det_power_mw']) if x > 1e-6) or "no zone"))
        out(f"  EEV {vss['eev']:,.0f} $/yr   RP {vss['rp']:,.0f} $/yr   VSS = EEV - RP = {vss['vss']:,.0f} $/yr ({vss['vss'] / max(abs(vss['rp']), 1):.2%} of RP)")
        vss_json = {k: (dict(zip(Zn, np.round(x, 1).tolist())) if isinstance(x, np.ndarray) else x) for k, x in vss.items()}
    if timing:
        out("\ntime (s): " + ", ".join(f"{k} {x:,.0f}" for k, x in timing.items()))

    text = "\n".join(lines) + "\n\n" + "=" * 100 + "\nfirm part, in the layout of model/modelingoption/stochastic_reserve.py. Here demand and unserved demand are net of the " \
        "flexible load that was reduced,\nand the objectives leave out its cost.\n" + "=" * 100 + "\n" + inner_text
    print(text)
    with open(os.path.join(out_dir, "summary.txt"), "w") as fh:
        fh.write(text + "\n")
    rj = os.path.join(out_dir, "run.json")
    with open(rj) as fh:
        r = json.load(fh)
    r["config"] = {k: (list(x) if isinstance(x, tuple) else x) for k, x in cfg.items()}
    r["config"]["scenario"] = f"STO{'+R' if cfg['reserves'] else ''}{f'+LL{LL0.share:.0%}' if LL0.share > 0 else ''} " + "+".join(s for s, _, _ in scen)
    r["info"]["objective"] = float(info["objective"])
    r["largeload"] = dict(share=LL0.share, added_winter_mw=float(LL0.share * LL0.full_winter.sum()), added_summer_mw=float(LL0.share * LL0.full_summer.sum()),
                          added_winter_mw_by_zone=dict(zip(Zn, (LL0.share * LL0.full_winter).round(1).tolist())),
                          flexible_mw=float(LL0.flex.sum(0).max()), flexible_price=LL0.flex_price, flexible_is_cheap=bool(LL0.flex_is_cheap),
                          flexible_reduced_mwh=exp_flex_mwh, flexible_cost=exp_flex_cost)
    r["switches"] = dict(reserves=bool(cfg["reserves"]), large_load_share=LL0.share, cold_outage=bool(cfg["cold_outage"]))
    r["vss"] = vss_json; r["timing_s"] = timing
    with open(rj, "w") as fh:
        json.dump(r, fh, indent=1, default=str)


def run(cfg):
    cfg = dict(LARGELOAD_DEFAULTS, **cfg)                  # a cfg built from other defaults gets the settings of this module
    if cfg["cold_outage"]:
        raise NotImplementedError("cold_outage is reserved for the cold-weather outage extension, which is not built yet")
    scen = base.scenario_set(cfg)
    share = float(cfg["large_load_share"])
    flex = "" if share == 0 or cfg["large_load_flexible_price"] is None else f"-flex{float(cfg['large_load_flexible_price']):.0f}"
    tag = ("res" if cfg["reserves"] else "nores") + f"-LL{round(share * 100):d}{flex}" + ("-noESS" if cfg["no_new_storage"] else "")
    hz = "" if not cfg["horizon"] else f"_{cfg['horizon'][0]}_{cfg['horizon'][1]}d"
    out_dir = os.path.join(ROOT, cfg["results_dir"], f"STOLL_{'-'.join(s for s, _, _ in scen)}_{tag}{hz}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    Xs, LLs, Rs = build_all_inputs(cfg, scen)
    m, V = build_model(Xs, LLs, Rs, scen, cfg)
    m.update()
    timing = {"read data and build model": time.time() - t0}
    print("scenarios: " + ", ".join(f"{s} ({p:.2f})" for s, _, p in scen)
          + f"   switches: reserves {'on' if cfg['reserves'] else 'off'}, large load {share:.0%}, cold outage off")
    print(f"model: {m.NumVars:,} variables ({m.NumBinVars} binary), {m.NumConstrs:,} constraints, built in {time.time() - t0:.0f} s")
    t1 = time.time()
    sol, info = solve(m, V, cfg, out_dir)
    timing["solve"] = time.time() - t1
    del m
    t1 = time.time()
    vss = value_of_stochastic_solution(Xs, LLs, Rs, scen, cfg, info, out_dir) if cfg["vss"] else None
    if vss is not None:
        timing["VSS (two more models)"] = time.time() - t1
    timing["total before writing results"] = time.time() - t0
    report(Xs, LLs, Rs, scen, sol, info, cfg, out_dir, vss, timing)
    try:
        from model.basic.plot_siting import plot_siting
        print("map:", plot_siting(out_dir))
    except Exception as exc:
        print(f"[plot_siting] skipped: {exc!r}")
    print(f"\nresults in {out_dir}")
    print(f"total time {time.time() - t0:,.0f} s (started {datetime.datetime.fromtimestamp(t0):%H:%M:%S}, finished {datetime.datetime.now():%H:%M:%S})")
    return Xs, sol, info, out_dir


def main():
    D = LARGELOAD_DEFAULTS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--large-load", type=float, default=D["large_load_share"], help="share of the requested large loads: 0, 0.25, 0.5, 1")
    ap.add_argument("--flexible-price", type=float, default=None, help="$/MWh for reducing flexible load; omit = value of lost load")
    ap.add_argument("--flexible-share", type=float, default=None, help="flexible part of the added load; omit = LargeLoad_v4 Parameters")
    ap.add_argument("--no-reserves", action="store_true", help="reserve requirements off")
    ap.add_argument("--reserve-price-scale", type=float, default=1.0)
    ap.add_argument("--scenarios", nargs="*", default=None, help="subset of DemData Scenarios, e.g. S1 S4 (probabilities rescaled)")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=D["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS")
    ap.add_argument("--re-sheet", default=D["re_sheet"])
    ap.add_argument("--no-goal", action="store_true", help="switch the statewide storage target off")
    ap.add_argument("--no-new-storage", action="store_true")
    ap.add_argument("--mip-gap", type=float, default=D["mip_gap"])
    ap.add_argument("--time-limit", type=float, default=D["time_limit_s"])
    a = ap.parse_args()
    cfg = dict(D, large_load_share=a.large_load, large_load_flexible_price=a.flexible_price, large_load_flexible_share=a.flexible_share,
               reserves=not a.no_reserves, reserve_price_scale=a.reserve_price_scale,
               scenarios=tuple(a.scenarios) if a.scenarios else None, solver=a.solver, vss=a.vss, re_sheet=a.re_sheet,
               no_new_storage=a.no_new_storage, mip_gap=a.mip_gap, time_limit_s=a.time_limit,
               horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    if a.no_goal:
        cfg["goal_statewide_mw"] = None
    if a.vss and cfg["scenarios"] and cfg["vss_scenario"] not in cfg["scenarios"]:
        cfg["vss_scenario"] = cfg["scenarios"][0]
    run(cfg)


if __name__ == "__main__":
    main()
