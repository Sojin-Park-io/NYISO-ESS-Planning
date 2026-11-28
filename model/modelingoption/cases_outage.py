"""
cases_outage.py -- run named cases of model/modelingoption/stochastic_outage.py (all extensions as switches) and save one comparison.

    python -m model.modelingoption.cases_outage outage            # outage off / event windows / whole winter, with and without the 3 GW target
    python -m model.modelingoption.cases_outage switches          # reserves off/on  x  large load 0/25 %  x  outage off/on  (8 cases)
    python -m model.modelingoption.cases_outage outage_re         # firm_2030 / clcpa_2030  x  outage off/on
    python -m model.modelingoption.cases_outage outage_voll       # outage on, no target, value of lost load 10k / 25k / 50k / 75k
    python -m model.modelingoption.cases_outage outage --horizon 2030-01-15 28      # quick test

    from model.modelingoption.cases_outage import run_cases_outage, CASE_SETS_OUTAGE
    table, zones, out_dir = run_cases_outage(CASE_SETS_OUTAGE["outage"], name="outage")

A case is a name and the settings that differ from stochastic_outage.OUTAGE_DEFAULTS, so any combination can be compared:
    cold_outage=True/False, cold_outage_scope="event"/"winter", cold_outage_scale,
    reserves=True/False, reserve_price_scale, large_load_share=0/0.25/0.5/1, large_load_flexible_price=None/1000,
    re_sheet="RE_2030"/"RE_2030_CLCPA", voll_usd_per_mwh, goal_statewide_mw="data"/None, probabilities={...}
Outputs as in model/basic/cases.py (results/CASES_<name>_<time>/) plus the switch columns in summary.csv and switches.txt.
model/basic/cases.py is not changed: this module calls its run_cases with the model with switches as the runner.
"""
import argparse
import json
import os
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic import cases  # noqa: E402
from model.modelingoption.stochastic_outage import OUTAGE_DEFAULTS, run as run_outage  # noqa: E402

NO_GOAL = dict(goal_statewide_mw=None)
OFF, EVENT, WINTER = dict(cold_outage=False), dict(cold_outage=True, cold_outage_scope="event"), dict(cold_outage=True, cold_outage_scope="winter")
LL25 = dict(large_load_share=0.25, large_load_flexible_price=1000.0)

CASE_SETS_OUTAGE = {
    # what the cold-weather outages change. Reserves on, no large load.
    "outage": {
        "no outage, 3 GW target": dict(**OFF),
        "outage in events, 3 GW target": dict(**EVENT),
        "outage all winter, 3 GW target": dict(**WINTER),
        "no outage, no target": dict(**OFF, **NO_GOAL),
        "outage in events, no target": dict(**EVENT, **NO_GOAL),
        "outage all winter, no target": dict(**WINTER, **NO_GOAL),
    },
    # every combination of the three switches, with the 3 GW target
    "switches": {
        f"reserves {'on' if r else 'off'}, LL {'25%' if l else '0'}, outage {'on' if o else 'off'}":
            dict(reserves=r, **(LL25 if l else dict(large_load_share=0.0)), **(EVENT if o else OFF))
        for r in (False, True) for l in (False, True) for o in (False, True)
    },
    # renewable build x outage
    "outage_re": {
        "firm_2030, no outage": dict(re_sheet="RE_2030", **OFF),
        "firm_2030, outage in events": dict(re_sheet="RE_2030", **EVENT),
        "clcpa_2030, no outage": dict(re_sheet="RE_2030_CLCPA", **OFF),
        "clcpa_2030, outage in events": dict(re_sheet="RE_2030_CLCPA", **EVENT),
    },
    # where does the model start to build on its own once the outages are in
    "outage_voll": {f"outage in events, VOLL {v // 1000}k, no target": dict(voll_usd_per_mwh=float(v), **EVENT, **NO_GOAL)
                    for v in (10000, 25000, 50000, 75000)},
}


def run_cases_outage(case_set, name="outage", common=None):
    """cases.run_cases with model/modelingoption/stochastic_outage.py as the model. Returns (summary table, zone table, folder)."""
    keep = cases.run
    cases.run = run_outage                       # run_cases calls the module-level run for every case
    try:
        table, zones, out = cases.run_cases(case_set, name=name, common=common)
    finally:
        cases.run = keep
    rows = []
    for folder in table.folder:                  # switch results of every case from its run.json
        with open(os.path.join(ROOT, OUTAGE_DEFAULTS["results_dir"], folder, "run.json")) as fh:
            r = json.load(fh)
        ou, ll, rs = r.get("outage") or {}, r.get("largeload") or {}, r.get("reserve") or {}
        ml = ou.get("max_lost_mw") or {}
        row = dict(outage=("off" if not ou.get("on") else ou.get("scope", "")), reserves=bool(rs.get("on", False)),
                   large_load_share=ll.get("share", 0.0),
                   max_lost_mw_S1=ml.get("S1", 0.0), max_lost_mw_S2=ml.get("S2", 0.0), max_lost_mw_S3=ml.get("S3", 0.0), max_lost_mw_S4=ml.get("S4", 0.0),
                   flexible_reduced_mwh=round(ll.get("flexible_reduced_mwh", 0.0), 1), flexible_cost_musd=round(ll.get("flexible_cost", 0.0) / 1e6, 2),
                   reserve_shortage_musd=round(rs.get("shortage_cost", 0.0) / 1e6, 2), reserve_short_mwh=round(rs.get("shortage_mwh", 0.0), 1))
        for a, x in (rs.get("storage_mw_by_area") or {}).items():
            row[f"new_storage_mw_in_{a}"] = round(x, 1)
        rows.append(row)
    extra = pd.DataFrame(rows).fillna(0.0)
    table = pd.concat([table.reset_index(drop=True), extra], axis=1)
    table.to_csv(os.path.join(out, "summary.csv"), index=False)
    text = ("switches (max_lost_mw = largest capability lost to the cold in one hour of the scenario; other values are expected values per year)\n"
            "  total_musd in the table above = investment + generation + firm load shedding + flexible load reduced + reserve shortage\n"
            + pd.concat([table[["case"]], extra], axis=1).to_string(index=False))
    with open(os.path.join(out, "switches.txt"), "w") as fh:
        fh.write(text + "\n")
    print("\n" + text + f"\n\ncomparison in {out}")
    return table, zones, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=sorted(CASE_SETS_OUTAGE), help="case set to run")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28 (test runs)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=OUTAGE_DEFAULTS["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS in every case (two more solves each)")
    a = ap.parse_args()
    common = dict(solver=a.solver, vss=a.vss, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run_cases_outage(CASE_SETS_OUTAGE[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
