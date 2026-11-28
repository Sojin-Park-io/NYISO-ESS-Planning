"""
cases_largeload.py -- run named cases of model/modelingoption/stochastic_largeload.py (the model with switches) and save one comparison.

    python -m model.modelingoption.cases_largeload largeload            # 0 / 25 / 50 / 100 % large load x flexible load firm or at 1,000 $/MWh
    python -m model.modelingoption.cases_largeload largeload_reserve    # reserves off / on  x  large load 0 / 50 %
    python -m model.modelingoption.cases_largeload largeload_notarget   # same shares without the 3 GW storage target
    python -m model.modelingoption.cases_largeload largeload --horizon 2030-01-15 28    # quick test

    from model.modelingoption.cases_largeload import run_cases_largeload, CASE_SETS_LARGELOAD
    table, zones, out_dir = run_cases_largeload(CASE_SETS_LARGELOAD["largeload"], name="largeload")

A case is a name and the settings that differ from stochastic_largeload.LARGELOAD_DEFAULTS, so any combination of the
switches can be compared:  reserves=True/False,  large_load_share=0/0.25/0.5/1,  large_load_flexible_price=None/1000.
Outputs as in model/basic/cases.py (results/CASES_<name>_<time>/: summary.csv, storage_by_zone.csv, summary.txt,
siting_compare.png) plus the switch, large-load and reserve columns in summary.csv and largeload.txt.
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
from model.modelingoption.stochastic_largeload import LARGELOAD_DEFAULTS, run as run_largeload  # noqa: E402

NO_GOAL = dict(goal_statewide_mw=None)
CHEAP = 1000.0          # LargeLoad_v4 Parameters flexible_price_usd_per_mwh


def _ll(share, cheap):
    return dict(large_load_share=share, large_load_flexible_price=CHEAP if cheap else None)


CASE_SETS_LARGELOAD = {
    # how much large load, and whether its flexible part is cheap to reduce. Reserves on, 3 GW target on.
    "largeload": {
        "no large load": dict(large_load_share=0.0),
        "LL 25%, flexible like other load": _ll(0.25, False),
        "LL 25%, flexible at 1,000 $/MWh": _ll(0.25, True),
        "LL 50%, flexible like other load": _ll(0.50, False),
        "LL 50%, flexible at 1,000 $/MWh": _ll(0.50, True),
        "LL 100%, flexible like other load": _ll(1.00, False),
        "LL 100%, flexible at 1,000 $/MWh": _ll(1.00, True),
    },
    # reserves off / on  x  large load off / on
    "largeload_reserve": {
        "reserves off, no large load": dict(reserves=False, large_load_share=0.0),
        "reserves on, no large load": dict(reserves=True, large_load_share=0.0),
        "reserves off, LL 50% (flex 1,000)": dict(reserves=False, **_ll(0.50, True)),
        "reserves on, LL 50% (flex 1,000)": dict(reserves=True, **_ll(0.50, True)),
    },
    # does the model build storage on its own once the large loads arrive
    "largeload_notarget": {
        "no large load, no target": dict(large_load_share=0.0, **NO_GOAL),
        "LL 25% (flex 1,000), no target": dict(**_ll(0.25, True), **NO_GOAL),
        "LL 50% (flex 1,000), no target": dict(**_ll(0.50, True), **NO_GOAL),
        "LL 100% (flex 1,000), no target": dict(**_ll(1.00, True), **NO_GOAL),
    },
}


def run_cases_largeload(case_set, name="largeload", common=None):
    """cases.run_cases with model/modelingoption/stochastic_largeload.py as the model. Returns (summary table, zone table, folder)."""
    keep = cases.run
    cases.run = run_largeload                    # run_cases calls the module-level run for every case
    try:
        table, zones, out = cases.run_cases(case_set, name=name, common=common)
    finally:
        cases.run = keep
    rows = []
    for folder in table.folder:                  # switch, large-load and reserve results of every case from its run.json
        with open(os.path.join(ROOT, LARGELOAD_DEFAULTS["results_dir"], folder, "run.json")) as fh:
            r = json.load(fh)
        sw, ll, rs = r.get("switches") or {}, r.get("largeload") or {}, r.get("reserve") or {}
        row = dict(reserves=bool(sw.get("reserves", False)), large_load_share=ll.get("share", 0.0),
                   large_load_winter_mw=round(ll.get("added_winter_mw", 0.0)), flexible_mw=round(ll.get("flexible_mw", 0.0)),
                   flexible_price=ll.get("flexible_price"), flexible_reduced_mwh=round(ll.get("flexible_reduced_mwh", 0.0), 1),
                   flexible_cost_musd=round(ll.get("flexible_cost", 0.0) / 1e6, 2),
                   reserve_shortage_musd=round(rs.get("shortage_cost", 0.0) / 1e6, 2), reserve_short_mwh=round(rs.get("shortage_mwh", 0.0), 1))
        for a, x in (rs.get("storage_mw_by_area") or {}).items():
            row[f"new_storage_mw_in_{a}"] = round(x, 1)
        rows.append(row)
    extra = pd.DataFrame(rows).fillna(0.0)
    table = pd.concat([table.reset_index(drop=True), extra], axis=1)
    table.to_csv(os.path.join(out, "summary.csv"), index=False)
    text = ("switches, large load and reserves (expected values per year)\n"
            "  total_musd in the table above = investment + generation + firm load shedding + flexible load reduced + reserve shortage;\n"
            "  shedding_musd and eue_mwh there are FIRM load only (flexible load that was reduced is listed here)\n"
            + pd.concat([table[["case"]], extra], axis=1).to_string(index=False))
    with open(os.path.join(out, "largeload.txt"), "w") as fh:
        fh.write(text + "\n")
    print("\n" + text + f"\n\ncomparison in {out}")
    return table, zones, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=sorted(CASE_SETS_LARGELOAD), help="case set to run")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28 (test runs)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=LARGELOAD_DEFAULTS["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS in every case (two more solves each)")
    a = ap.parse_args()
    common = dict(solver=a.solver, vss=a.vss, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run_cases_largeload(CASE_SETS_LARGELOAD[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
