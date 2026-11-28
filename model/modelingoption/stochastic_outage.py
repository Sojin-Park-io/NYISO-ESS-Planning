"""
stochastic_outage.py -- the stochastic storage planning model with all three extensions as switches.

    python -m model.modelingoption.stochastic_outage                                # cold outage on (event windows), reserves on
    python -m model.modelingoption.stochastic_outage --outage-scope winter          # increment in every winter hour, S1 included
    python -m model.modelingoption.stochastic_outage --no-outage                    # = model.modelingoption.stochastic_largeload
    python -m model.modelingoption.stochastic_outage --large-load 0.25 --flexible-price 1000
    python -m model.modelingoption.stochastic_outage --no-reserves --no-goal --voll 50000 --re-sheet RE_2030_CLCPA
    python -m model.modelingoption.stochastic_outage --vss --horizon 2030-01-15 28

Switches (settings in OUTAGE_DEFAULTS; everything of model.basic.config.DEFAULTS can be set too):

    cold_outage        True / False     cold-weather generator outages (data_v4/Outage_v4.xlsx)
    cold_outage_scope  "event"          only inside the cold-event windows of S2, S3, S4;  "winter" = all of Dec-Feb, every scenario
    cold_outage_scale  1.0              multiplies the outage increment (sensitivity)
    reserves           True / False     locational operating reserves (data_v4/Reserve_v4.xlsx)
    large_load_share   0 ... 1          share of the requested large loads (data_v4/LargeLoad_v4.xlsx)
    re_sheet           RE_2030 / RE_2030_CLCPA,   voll_usd_per_mwh,   goal_statewide_mw   as in the base model

With every switch off this is model/basic/stochastic.py. The existing modules are not changed: this one builds the model of
model/modelingoption/stochastic_largeload.py on generator capabilities that are derated for the cold.
Formulation of the outage part: docs/nyiso_storage_planning_outage.tex.

What the outage switch does: in the hours it applies, the capability of every thermal and nuclear generator is
multiplied by (1 - increment), where the increment is the forced outage rate at the temperature of the generator's zone
minus the rate at 10 deg C. No variable or constraint is added.
Results go to results/STOEXT_<tag>_<time>/ (git-ignored).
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
from model.modelingoption.outage_inputs import build_outage_inputs  # noqa: E402
from model.basic import stochastic as base  # noqa: E402
from model.modelingoption import stochastic_largeload as ll  # noqa: E402

OUTAGE_DEFAULTS = dict(
    ll.LARGELOAD_DEFAULTS,                 # reserves=True, large_load_share=0, mip_gap=1e-4, ...
    cold_outage=True,
    cold_outage_scope="event",             # "event" or "winter"
    cold_outage_scale=1.0,
    outage_data="Outage_v4.xlsx",          # workbook in data_dir
)
UPSTATE = list("ABCDE")


def build_all_inputs(cfg, scen):
    """Inputs of model.modelingoption.stochastic_largeload, with the generator capabilities derated when the outage switch is on."""
    Xs, LLs, Rs = ll.build_all_inputs(cfg, scen)
    Os = {s: None for s in Xs}
    if cfg["cold_outage"]:
        Os = {s: build_outage_inputs(cfg, Xs[s], s) for s in Xs}
        Xs = {s: dataclasses.replace(X, pmax=X.pmax * (1.0 - Os[s].derate)) for s, X in Xs.items()}
    return Xs, LLs, Rs, Os


def report(Xs, LLs, Rs, Os, scen, sol, info, cfg, out_dir, vss=None, timing=None):
    X0 = Xs[scen[0][0]]; Zn = X0.zones
    with contextlib.redirect_stdout(io.StringIO()):
        ll.report(Xs, LLs, Rs, scen, sol, info, cfg, out_dir, vss, timing)
    with open(os.path.join(out_dir, "summary.txt")) as fh:
        inner = fh.read().rstrip()

    lines = []
    out = lines.append
    rows = []
    if cfg["cold_outage"]:
        up = np.isin(Zn, UPSTATE)
        scope = {"event": "inside the cold-event windows of S2, S3 and S4", "winter": "every hour of December-February, all scenarios"}[cfg["cold_outage_scope"]]
        out(f"cold-weather outages: ON, {scope}" + ("" if cfg["cold_outage_scale"] == 1 else f", increment x {cfg['cold_outage_scale']}"))
        out("  capability x (1 - increment); increment = forced outage rate at the zone temperature minus the rate at 10 deg C")
        for s, _, prob in scen:
            X, O = Xs[s], Os[s]
            lost = O.lost_mw; tot = lost.sum(0); a = O.active
            shed = sol[f"shed|{s}"].sum(0)
            k = int(np.argmax(tot)) if a.any() else 0
            tmin = float(np.nanmin(np.where(a[None, :], O.temp, np.nan))) if a.any() else np.nan
            rows.append(dict(scenario=s, probability=round(prob, 4), hours_derated=int((tot > 1e-6).sum()),
                             mean_lost_mw=round(float(tot[a].mean()), 0) if a.any() else 0.0, max_lost_mw=round(float(tot.max()), 0),
                             max_lost_upstate_mw=round(float(lost[up].sum(0).max()), 0), max_lost_fk_mw=round(float(lost[~up].sum(0).max()), 0),
                             hour_of_max=str(X.ts[k]) if a.any() else "", coldest_degC=round(tmin, 1),
                             mean_lost_in_unserved_hours_mw=round(float(tot[shed > 1e-3].mean()), 0) if (shed > 1e-3).any() else 0.0))
            hz = {"timestamp": X.ts, "active": a.astype(int)}
            for kz, z in enumerate(Zn):
                hz[f"{z}_temp_degC"] = O.temp[kz]; hz[f"{z}_lost_mw"] = lost[kz]
            hdf = pd.DataFrame(hz); num = hdf.columns[2:]; hdf[num] = hdf[num].round(2)
            hdf[hdf.active == 1].to_csv(os.path.join(out_dir, f"outage_hourly_{s}.csv.gz"), index=False)
        odf = pd.DataFrame(rows)
        out("\ncapability lost to the cold, by scenario (MW; upstate = zones A-E, fk = zones F-K)")
        out(odf.to_string(index=False))
        cap = float(X0.pmax.max(1).sum())
        out(f"  for scale: thermal and nuclear capability after derating peaks at {cap:,.0f} MW in {scen[0][0]}")
        sc_path = os.path.join(out_dir, "scenarios.csv")
        pd.read_csv(sc_path).merge(odf.drop(columns="probability"), on="scenario").to_csv(sc_path, index=False)
    else:
        out("cold-weather outages: off")

    text = "\n".join(lines) + "\n\n" + "#" * 100 + "\nreport of model/modelingoption/stochastic_largeload.py for the same run (its totals already include the effect of the outages)\n" \
        + "#" * 100 + "\n" + inner
    print(text)
    with open(os.path.join(out_dir, "summary.txt"), "w") as fh:
        fh.write(text + "\n")
    rj = os.path.join(out_dir, "run.json")
    with open(rj) as fh:
        r = json.load(fh)
    r["config"]["scenario"] = r["config"]["scenario"].replace("STO", "STO+O", 1) if cfg["cold_outage"] else r["config"]["scenario"]
    r["outage"] = dict(on=bool(cfg["cold_outage"]), scope=cfg["cold_outage_scope"], scale=float(cfg["cold_outage_scale"]),
                       expected_max_lost_mw=float(sum(p * x["max_lost_mw"] for (_, _, p), x in zip(scen, rows))) if rows else 0.0,
                       max_lost_mw={x["scenario"]: x["max_lost_mw"] for x in rows}, hours_derated={x["scenario"]: x["hours_derated"] for x in rows})
    with open(rj, "w") as fh:
        json.dump(r, fh, indent=1, default=str)


def run(cfg):
    cfg = dict(OUTAGE_DEFAULTS, **cfg)                     # a cfg built from other defaults gets the settings of this module
    scen = base.scenario_set(cfg)
    share = float(cfg["large_load_share"])
    tag = ("res" if cfg["reserves"] else "nores") + f"-LL{round(share * 100):d}" + (f"-OUT{cfg['cold_outage_scope']}" if cfg["cold_outage"] else "-OUToff") \
        + ("-noESS" if cfg["no_new_storage"] else "")
    hz = "" if not cfg["horizon"] else f"_{cfg['horizon'][0]}_{cfg['horizon'][1]}d"
    out_dir = os.path.join(ROOT, cfg["results_dir"], f"STOEXT_{'-'.join(s for s, _, _ in scen)}_{tag}{hz}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    Xs, LLs, Rs, Os = build_all_inputs(cfg, scen)
    m, V = ll.build_model(Xs, LLs, Rs, scen, cfg)
    m.update()
    timing = {"read data and build model": time.time() - t0}
    print("scenarios: " + ", ".join(f"{s} ({p:.2f})" for s, _, p in scen)
          + f"   switches: reserves {'on' if cfg['reserves'] else 'off'}, large load {share:.0%}, cold outage {cfg['cold_outage_scope'] if cfg['cold_outage'] else 'off'}")
    print(f"model: {m.NumVars:,} variables ({m.NumBinVars} binary), {m.NumConstrs:,} constraints, built in {time.time() - t0:.0f} s")
    t1 = time.time()
    sol, info = solve(m, V, cfg, out_dir)
    timing["solve"] = time.time() - t1
    del m
    t1 = time.time()
    vss = ll.value_of_stochastic_solution(Xs, LLs, Rs, scen, cfg, info, out_dir) if cfg["vss"] else None
    if vss is not None:
        timing["VSS (two more models)"] = time.time() - t1
    timing["total before writing results"] = time.time() - t0
    report(Xs, LLs, Rs, Os, scen, sol, info, cfg, out_dir, vss, timing)
    try:
        from model.basic.plot_siting import plot_siting
        print("map:", plot_siting(out_dir))
    except Exception as exc:
        print(f"[plot_siting] skipped: {exc!r}")
    print(f"\nresults in {out_dir}")
    print(f"total time {time.time() - t0:,.0f} s (started {datetime.datetime.fromtimestamp(t0):%H:%M:%S}, finished {datetime.datetime.now():%H:%M:%S})")
    return Xs, sol, info, out_dir


def main():
    D = OUTAGE_DEFAULTS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-outage", action="store_true", help="cold-weather outages off")
    ap.add_argument("--outage-scope", choices=["event", "winter"], default=D["cold_outage_scope"])
    ap.add_argument("--outage-scale", type=float, default=D["cold_outage_scale"], help="multiplies the outage increment")
    ap.add_argument("--no-reserves", action="store_true", help="reserve requirements off")
    ap.add_argument("--reserve-price-scale", type=float, default=1.0)
    ap.add_argument("--large-load", type=float, default=D["large_load_share"], help="share of the requested large loads: 0, 0.25, 0.5, 1")
    ap.add_argument("--flexible-price", type=float, default=None, help="$/MWh for reducing flexible load; omit = value of lost load")
    ap.add_argument("--re-sheet", default=D["re_sheet"], help="RE_2030 or RE_2030_CLCPA")
    ap.add_argument("--voll", type=float, default=None, help="value of lost load in $/MWh; omit = DemData Parameters (10,000)")
    ap.add_argument("--no-goal", action="store_true", help="switch the statewide storage target off")
    ap.add_argument("--no-new-storage", action="store_true")
    ap.add_argument("--scenarios", nargs="*", default=None, help="subset of DemData Scenarios, e.g. S1 S4 (probabilities rescaled)")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=D["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS")
    ap.add_argument("--mip-gap", type=float, default=D["mip_gap"])
    ap.add_argument("--time-limit", type=float, default=D["time_limit_s"])
    a = ap.parse_args()
    cfg = dict(D, cold_outage=not a.no_outage, cold_outage_scope=a.outage_scope, cold_outage_scale=a.outage_scale,
               reserves=not a.no_reserves, reserve_price_scale=a.reserve_price_scale,
               large_load_share=a.large_load, large_load_flexible_price=a.flexible_price, re_sheet=a.re_sheet, voll_usd_per_mwh=a.voll,
               no_new_storage=a.no_new_storage, scenarios=tuple(a.scenarios) if a.scenarios else None, solver=a.solver, vss=a.vss,
               mip_gap=a.mip_gap, time_limit_s=a.time_limit, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    if a.no_goal:
        cfg["goal_statewide_mw"] = None
    if a.vss and cfg["scenarios"] and cfg["vss_scenario"] not in cfg["scenarios"]:
        cfg["vss_scenario"] = cfg["scenarios"][0]
    run(cfg)


if __name__ == "__main__":
    main()
