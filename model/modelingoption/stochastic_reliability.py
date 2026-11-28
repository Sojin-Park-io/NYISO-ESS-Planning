"""
stochastic_reliability.py -- the stochastic storage planning model with a limit on unserved energy.

    python -m model.modelingoption.stochastic_reliability                         # base model, each scenario's unserved energy <= 50 % of the
                                                                   # run without a limit, no storage target (Cihang's experiment)
    python -m model.modelingoption.stochastic_reliability --by expected           # one limit on the expected unserved energy
    python -m model.modelingoption.stochastic_reliability --by zone --kind percent --value 0.002    # each zone: EUE <= 0.002 % of its demand
    python -m model.modelingoption.stochastic_reliability --by scenario --kind mwh --value 1000     # each scenario <= 1,000 MWh/yr
    python -m model.modelingoption.stochastic_reliability --goal data --reserves --outage --large-load 0.25
    python -m model.modelingoption.stochastic_reliability --horizon 2030-01-26 7 --solver highs     # one-week test

The limit is one more constraint on the model of model/modelingoption/stochastic_outage.py, so it can be combined with every switch
of that model (reserves, large load, cold outage, renewable build, value of lost load, storage target). No existing
module is changed. Formulation: docs/nyiso_storage_planning_reliability.tex.

Settings (RELIABILITY_DEFAULTS):
    reliability_by     None        no limit
                       "scenario"  one limit per scenario:            U_w <= cap_w
                       "expected"  one limit on the expectation:      sum_w pi_w U_w <= cap
                       "zone"      one limit per zone (expectation):  sum_w pi_w U_z,w <= cap_z
                       "zone_scenario"  one limit per zone and scenario
    reliability_kind   "fraction"  cap = value x unserved energy of the same case solved WITHOUT a limit (solved first)
                       "percent"   cap = value % of the annual demand (of the scenario, the expectation, or the zone)
                       "mwh"       cap = value in MWh per year (a number, or a dict by scenario / zone)
    reliability_value  0.5
U is unserved FIRM demand in MWh per year. With flexible large load, flexible load that was reduced does not count.
NOTE the defaults of this module: reserves, cold outage and large load are OFF and the storage target is OFF, so that the
default run is the plain base model with the limit. Switch them on as needed.
Results go to results/STOREL_<tag>_<time>/ (git-ignored).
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

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic.deterministic import solve  # noqa: E402
from model.basic import stochastic as base  # noqa: E402
from model.modelingoption import stochastic_largeload as ll  # noqa: E402
from model.modelingoption import stochastic_outage as so  # noqa: E402

RELIABILITY_DEFAULTS = dict(
    so.OUTAGE_DEFAULTS,
    reserves=False, cold_outage=False, large_load_share=0.0,      # plain base model unless switched on
    goal_statewide_mw=None,                                       # no storage target: the limit decides the investment
    reliability_by="scenario",
    reliability_kind="fraction",
    reliability_value=0.5,
)
BY = ("scenario", "expected", "zone", "zone_scenario")
KIND = ("fraction", "percent", "mwh")


# ================================================================================================================
# unserved energy and caps
# ================================================================================================================
def unserved(Xs, scen, sol):
    """{scenario: (Z,) unserved firm demand in MWh per year}."""
    return {s: (sol[f"shed|{s}"] - ll.flexible_curtailment(Xs, sol, s)).sum(1).clip(min=0.0) * Xs[s].hours_scale for s, _, _ in scen}


def build_caps(Xs, scen, cfg, ref=None):
    """List of caps: dict(label, scenario or None, zone index or None, cap in MWh per year)."""
    by, kind, val = cfg["reliability_by"], cfg["reliability_kind"], cfg["reliability_value"]
    assert by in BY and kind in KIND, f"reliability_by is one of {BY}, reliability_kind one of {KIND}"
    X0 = Xs[scen[0][0]]; Zn = X0.zones
    prob = {s: p for s, _, p in scen}
    if kind == "fraction":
        assert ref is not None and 0 <= float(val) <= 1
        basis = ref                                                      # unserved energy of the run without a limit
    elif kind == "percent":
        basis = {s: Xs[s].demand.sum(1) * Xs[s].hours_scale for s in prob}     # annual demand by zone
    else:
        basis = None

    def amount(s, z):
        """cap of scenario s (None = expectation) and zone index z (None = all zones)"""
        if kind == "mwh":
            if isinstance(val, dict):
                key = (Zn[z] if z is not None else s) if by != "zone_scenario" else f"{Zn[z]}|{s}"
                return float(val[key])
            return float(val)
        b = sum(prob[k] * basis[k] for k in prob) if s is None else basis[s]
        b = float(b.sum()) if z is None else float(b[z])
        return (float(val) if kind == "fraction" else float(val) / 100.0) * b

    caps = []
    if by == "scenario":
        caps = [dict(label=s, scenario=s, zone=None, cap=amount(s, None)) for s in prob]
    elif by == "expected":
        caps = [dict(label="expected", scenario=None, zone=None, cap=amount(None, None))]
    elif by == "zone":
        caps = [dict(label=f"zone {Zn[z]}", scenario=None, zone=z, cap=amount(None, z)) for z in range(len(Zn))]
    else:
        caps = [dict(label=f"zone {Zn[z]}, {s}", scenario=s, zone=z, cap=amount(s, z)) for s in prob for z in range(len(Zn))]
    return caps


def add_caps(m, V, Xs, scen, caps):
    """One constraint per cap on the unserved firm demand (shed minus flexible load reduced), in MWh per year."""
    for k, c in enumerate(caps):
        expr = 0
        for s, _, prob in scen:
            if c["scenario"] not in (None, s):
                continue
            w = Xs[s].hours_scale * (1.0 if c["scenario"] is not None else prob)
            sh = V[f"shed|{s}"] if c["zone"] is None else V[f"shed|{s}"][c["zone"], :]
            expr = expr + w * sh.sum()
            if f"uf|{s}" in V:
                uf = V[f"uf|{s}"] if c["zone"] is None else V[f"uf|{s}"][c["zone"], :]
                expr = expr - w * uf.sum()
        m.addConstr(expr <= c["cap"], name=f"reliability_{k}")


def achieved(caps, U, scen):
    prob = {s: p for s, _, p in scen}
    out = []
    for c in caps:
        u = sum((prob[s] if c["scenario"] is None else 1.0) * (U[s].sum() if c["zone"] is None else U[s][c["zone"]])
                for s in prob if c["scenario"] in (None, s))
        out.append(float(u))
    return out


# ================================================================================================================
# one case
# ================================================================================================================
def solve_case(Xs, LLs, Rs, scen, cfg, out_dir):
    """Solve the case; with reliability_kind 'fraction' the same case is first solved without a limit.
    Returns sol, info, caps (list or None), reference (dict or None)."""
    ref = None
    if cfg["reliability_by"] is None:
        m, V = ll.build_model(Xs, LLs, Rs, scen, cfg)
        sol, info = solve(m, V, cfg, out_dir)
        return sol, info, None, None
    if cfg["reliability_kind"] == "fraction":
        sub = os.path.join(out_dir, "reference"); os.makedirs(sub, exist_ok=True)
        m, V = ll.build_model(Xs, LLs, Rs, scen, cfg)
        rsol, rinfo = solve(m, V, cfg, sub)
        del m
        U = unserved(Xs, scen, rsol)
        ref = dict(unserved=U, objective=float(rinfo["objective"]), power_mw=float(rsol["xP"].sum()), energy_mwh=float(rsol["xE"].sum()),
                   eue=float(sum(p * U[s].sum() for s, _, p in scen)),
                   shed_cost=float(sum(p * Xs[s].voll * U[s].sum() for s, _, p in scen)))
        caps = build_caps(Xs, scen, cfg, ref=U)
    else:
        caps = build_caps(Xs, scen, cfg)
    m, V = ll.build_model(Xs, LLs, Rs, scen, cfg)
    add_caps(m, V, Xs, scen, caps)
    sol, info = solve(m, V, cfg, out_dir)
    return sol, info, caps, ref


def report(Xs, LLs, Rs, Os, scen, sol, info, caps, ref, cfg, out_dir, timing=None):
    with contextlib.redirect_stdout(io.StringIO()):
        so.report(Xs, LLs, Rs, Os, scen, sol, info, cfg, out_dir, None, timing)
    with open(os.path.join(out_dir, "summary.txt")) as fh:
        inner = fh.read().rstrip()
    lines = []
    out = lines.append
    U = unserved(Xs, scen, sol)
    eue = float(sum(p * U[s].sum() for s, _, p in scen))
    rel_json = dict(on=caps is not None)
    if caps is None:
        out("reliability limit: none")
    else:
        kind, val = cfg["reliability_kind"], cfg["reliability_value"]
        how = {"fraction": f"{val:g} x the unserved energy of the same case without a limit", "percent": f"{val:g} % of annual demand",
               "mwh": "given in MWh per year"}[kind]
        out(f"reliability limit: by {cfg['reliability_by']}, cap = {how}")
        ach = achieved(caps, U, scen)
        tab = pd.DataFrame(dict(limit=[c["label"] for c in caps], cap_mwh=[round(c["cap"], 1) for c in caps], unserved_mwh=np.round(ach, 1),
                                binding=[("yes" if a >= c["cap"] - max(1e-3, 1e-6 * c["cap"]) else "no") for a, c in zip(ach, caps)]))
        if ref is not None:
            tab.insert(1, "without_limit_mwh", np.round(achieved(caps, ref["unserved"], scen), 1))
        out(tab.to_string(index=False))
        tab.to_csv(os.path.join(out_dir, "reliability_caps.csv"), index=False)
        out(f"expected unserved energy with the limit: {eue:,.1f} MWh/yr")
        rel_json.update(by=cfg["reliability_by"], kind=kind, value=val, caps=tab.to_dict("records"), eue_mwh=eue)
        if ref is not None:
            X0 = Xs[scen[0][0]]
            shed_cost = float(sum(p * Xs[s].voll * U[s].sum() for s, _, p in scen))
            extra = (info["objective"] - shed_cost) - (ref["objective"] - ref["shed_cost"])       # what was spent, load-shedding cost aside
            avoided = ref["eue"] - eue
            out(f"\nwithout the limit: {ref['power_mw']:,.0f} MW / {ref['energy_mwh']:,.0f} MWh, objective {ref['objective']:,.0f} $/yr, EUE {ref['eue']:,.1f} MWh/yr")
            out(f"with the limit:    {sol['xP'].sum():,.0f} MW / {sol['xE'].sum():,.0f} MWh, objective {info['objective']:,.0f} $/yr, EUE {eue:,.1f} MWh/yr")
            out(f"  cost of the limit: objective +{info['objective'] - ref['objective']:,.0f} $/yr; investment and operation +{extra:,.0f} $/yr "
                f"to avoid {avoided:,.1f} MWh/yr = " + (f"{extra / avoided:,.0f} $ per MWh avoided" if avoided > 1e-6 else "nothing avoided")
                + f"   (value of lost load {X0.voll:,.0f} $/MWh)")
            rel_json.update(reference=dict(power_mw=ref["power_mw"], energy_mwh=ref["energy_mwh"], objective=ref["objective"], eue_mwh=ref["eue"]),
                            extra_cost=extra, avoided_mwh=avoided, cost_per_mwh_avoided=(extra / avoided if avoided > 1e-6 else None))
    text = "\n".join(lines) + "\n\n" + "*" * 100 + "\nreport of model/modelingoption/stochastic_outage.py for the same run\n" + "*" * 100 + "\n" + inner
    print(text)
    with open(os.path.join(out_dir, "summary.txt"), "w") as fh:
        fh.write(text + "\n")
    rj = os.path.join(out_dir, "run.json")
    with open(rj) as fh:
        r = json.load(fh)
    r["reliability"] = rel_json
    with open(rj, "w") as fh:
        json.dump(r, fh, indent=1, default=str)


def run(cfg):
    cfg = dict(RELIABILITY_DEFAULTS, **cfg)                # a cfg built from other defaults gets the settings of this module
    if cfg["vss"]:
        print("note: VSS is not computed with a reliability limit (a fixed investment can make the limit infeasible)")
        cfg["vss"] = False
    scen = base.scenario_set(cfg)
    share = float(cfg["large_load_share"])
    rel = "nolimit" if cfg["reliability_by"] is None else f"{cfg['reliability_by']}-{cfg['reliability_kind']}"
    tag = ("res" if cfg["reserves"] else "nores") + f"-LL{round(share * 100):d}" + (f"-OUT{cfg['cold_outage_scope']}" if cfg["cold_outage"] else "-OUToff") + f"-{rel}"
    hz = "" if not cfg["horizon"] else f"_{cfg['horizon'][0]}_{cfg['horizon'][1]}d"
    out_dir = os.path.join(ROOT, cfg["results_dir"], f"STOREL_{'-'.join(s for s, _, _ in scen)}_{tag}{hz}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    Xs, LLs, Rs, Os = so.build_all_inputs(cfg, scen)
    timing = {"read data": time.time() - t0}
    print("scenarios: " + ", ".join(f"{s} ({p:.2f})" for s, _, p in scen)
          + f"   switches: reserves {'on' if cfg['reserves'] else 'off'}, large load {share:.0%}, "
            f"cold outage {cfg['cold_outage_scope'] if cfg['cold_outage'] else 'off'}, reliability limit {rel}")
    t1 = time.time()
    sol, info, caps, ref = solve_case(Xs, LLs, Rs, scen, cfg, out_dir)
    timing["build and solve" + (" (two models)" if ref is not None else "")] = time.time() - t1
    timing["total before writing results"] = time.time() - t0
    report(Xs, LLs, Rs, Os, scen, sol, info, caps, ref, cfg, out_dir, timing)
    try:
        from model.basic.plot_siting import plot_siting
        print("map:", plot_siting(out_dir))
    except Exception as exc:
        print(f"[plot_siting] skipped: {exc!r}")
    print(f"\nresults in {out_dir}")
    print(f"total time {time.time() - t0:,.0f} s (started {datetime.datetime.fromtimestamp(t0):%H:%M:%S}, finished {datetime.datetime.now():%H:%M:%S})")
    return Xs, sol, info, out_dir


def main():
    D = RELIABILITY_DEFAULTS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--by", choices=list(BY) + ["none"], default=D["reliability_by"])
    ap.add_argument("--kind", choices=KIND, default=D["reliability_kind"])
    ap.add_argument("--value", type=float, default=D["reliability_value"], help="fraction, percent of demand, or MWh per year")
    ap.add_argument("--goal", default="none", help="none (default), data (3,000 MW) or a number of MW")
    ap.add_argument("--reserves", action="store_true", help="reserve requirements on")
    ap.add_argument("--outage", action="store_true", help="cold-weather outages on")
    ap.add_argument("--outage-scope", choices=["event", "winter"], default=D["cold_outage_scope"])
    ap.add_argument("--large-load", type=float, default=0.0, help="share of the requested large loads: 0, 0.25, 0.5, 1")
    ap.add_argument("--flexible-price", type=float, default=None)
    ap.add_argument("--re-sheet", default=D["re_sheet"])
    ap.add_argument("--voll", type=float, default=None)
    ap.add_argument("--scenarios", nargs="*", default=None)
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"))
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=D["solver"])
    ap.add_argument("--mip-gap", type=float, default=D["mip_gap"])
    ap.add_argument("--time-limit", type=float, default=D["time_limit_s"])
    a = ap.parse_args()
    goal = None if a.goal == "none" else ("data" if a.goal == "data" else float(a.goal))
    cfg = dict(D, reliability_by=None if a.by == "none" else a.by, reliability_kind=a.kind, reliability_value=a.value, goal_statewide_mw=goal,
               reserves=a.reserves, cold_outage=a.outage, cold_outage_scope=a.outage_scope, large_load_share=a.large_load,
               large_load_flexible_price=a.flexible_price, re_sheet=a.re_sheet, voll_usd_per_mwh=a.voll,
               scenarios=tuple(a.scenarios) if a.scenarios else None, solver=a.solver, mip_gap=a.mip_gap, time_limit_s=a.time_limit,
               horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run(cfg)


if __name__ == "__main__":
    main()
