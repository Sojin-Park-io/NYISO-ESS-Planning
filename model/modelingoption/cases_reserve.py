"""
cases_reserve.py -- run named cases of the model WITH reserves (model/modelingoption/stochastic_reserve.py) and save one comparison.

    python -m model.modelingoption.cases_reserve reserve        # no reserves vs NYISO demand curves vs reserve shortage at the VOLL
    python -m model.modelingoption.cases_reserve re             # firm_2030 vs clcpa_2030, with reserves
    python -m model.modelingoption.cases_reserve reserve --horizon 2030-01-15 28    # quick test

    from model.modelingoption.cases_reserve import run_cases_reserve, CASE_SETS_RESERVE
    table, zones, out_dir = run_cases_reserve(CASE_SETS_RESERVE["reserve"], name="reserve")

Same outputs as model/basic/cases.py (results/CASES_<name>_<time>/: summary.csv, storage_by_zone.csv, summary.txt,
siting_compare.png) plus the reserve columns in summary.csv and reserve.txt. model/basic/cases.py is not changed: this module
calls its run_cases with the reserve model as the runner.
"""
import argparse
import json
import os
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic import cases  # noqa: E402
from model.modelingoption.stochastic_reserve import RESERVE_DEFAULTS, run as run_reserve  # noqa: E402

NO_GOAL = dict(goal_statewide_mw=None)
VOLL = 10000.0      # DemData Parameters voll_usd_per_mwh; used as the reserve shortage price in the "at VOLL" cases
CASE_SETS_RESERVE = {
    # what the reserve requirement changes, and how much the answer depends on the price of a shortage
    "reserve": {
        "no reserves, 3 GW target": dict(reserves=False),
        "reserves (NYISO curves), 3 GW target": dict(),
        "reserves (NYISO curves), no target": dict(**NO_GOAL),
        "reserves (short at VOLL), 3 GW target": dict(reserve_price_flat=VOLL),
        "reserves (short at VOLL), no target": dict(reserve_price_flat=VOLL, **NO_GOAL),
    },
    # renewable build, with reserves
    "re": {
        "firm_2030, reserves, 3 GW target": dict(re_sheet="RE_2030"),
        "firm_2030, reserves, no target": dict(re_sheet="RE_2030", **NO_GOAL),
        "clcpa_2030, reserves, 3 GW target": dict(re_sheet="RE_2030_CLCPA"),
        "clcpa_2030, reserves, no target": dict(re_sheet="RE_2030_CLCPA", **NO_GOAL),
    },
}


def run_cases_reserve(case_set, name="reserve", common=None):
    """cases.run_cases with model/modelingoption/stochastic_reserve.py as the model. Returns (summary table, zone table, folder)."""
    keep = cases.run
    cases.run = run_reserve                      # run_cases calls the module-level run for every case
    try:
        table, zones, out = cases.run_cases(case_set, name=name, common=common)
    finally:
        cases.run = keep
    rows = []
    for folder in table.folder:                  # reserve results of every case from its run.json
        with open(os.path.join(ROOT, RESERVE_DEFAULTS["results_dir"], folder, "run.json")) as fh:
            r = json.load(fh).get("reserve") or {}
        row = dict(reserves=bool(r.get("on", False)), reserve_shortage_musd=round(r.get("shortage_cost", 0.0) / 1e6, 3),
                   reserve_short_mwh=round(r.get("shortage_mwh", 0.0), 1))
        for a, x in (r.get("shortage_mwh_by_area") or {}).items():
            row[f"short_mwh_{a}"] = round(x, 1)
        for a, x in (r.get("storage_mw_by_area") or {}).items():
            row[f"new_storage_mw_in_{a}"] = round(x, 1)
        rows.append(row)
    extra = pd.DataFrame(rows).fillna(0.0)
    table = pd.concat([table.reset_index(drop=True), extra], axis=1)
    table.to_csv(os.path.join(out, "summary.csv"), index=False)
    text = ("reserve results (expected values per year; total_musd in the table above includes the reserve shortage cost)\n"
            + pd.concat([table[["case"]], extra], axis=1).to_string(index=False))
    with open(os.path.join(out, "reserve.txt"), "w") as fh:
        fh.write(text + "\n")
    print("\n" + text + f"\n\ncomparison in {out}")
    return table, zones, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=sorted(CASE_SETS_RESERVE), help="case set to run")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28 (test runs)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=RESERVE_DEFAULTS["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS in every case (two more solves each)")
    a = ap.parse_args()
    common = dict(solver=a.solver, vss=a.vss, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run_cases_reserve(CASE_SETS_RESERVE[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
