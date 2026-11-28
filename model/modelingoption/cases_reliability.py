"""
cases_reliability.py -- run named cases of model/modelingoption/stochastic_reliability.py (limit on unserved energy) and save one comparison.

    python -m model.modelingoption.cases_reliability reliability        # no limit / per scenario 50 % / expected 50 % / per zone, base model
    python -m model.modelingoption.cases_reliability levels             # expected unserved energy <= 75 / 50 / 25 / 10 % of the run without a limit
    python -m model.modelingoption.cases_reliability zone               # each zone: EUE <= 0.002 / 0.001 / 0.0005 / 0.0001 % of its demand
    python -m model.modelingoption.cases_reliability switches           # per scenario 50 % with reserves, cold outage and 25 % large load
    python -m model.modelingoption.cases_reliability reliability --horizon 2030-01-26 7     # quick test

    from model.modelingoption.cases_reliability import run_cases_reliability, CASE_SETS_RELIABILITY
    table, zones, out_dir = run_cases_reliability(CASE_SETS_RELIABILITY["levels"], name="levels")

A case is a name and the settings that differ from stochastic_reliability.RELIABILITY_DEFAULTS. In those defaults
reserves, cold outage, large load and the storage target are OFF; switch them on in the case.
Outputs as in model/basic/cases.py (results/CASES_<name>_<time>/) plus the reliability columns in summary.csv and reliability.txt.
"""
import argparse
import json
import os
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic import cases  # noqa: E402
from model.modelingoption.stochastic_reliability import RELIABILITY_DEFAULTS, run as run_reliability  # noqa: E402

NONE = dict(reliability_by=None)


def _cap(by, kind, value):
    return dict(reliability_by=by, reliability_kind=kind, reliability_value=value)


CASE_SETS_RELIABILITY = {
    # the same experiment with the limit written in different ways. Base model, no storage target.
    "reliability": {
        "no limit": dict(**NONE),
        "each scenario <= 50% of no-limit": _cap("scenario", "fraction", 0.5),
        "expected <= 50% of no-limit": _cap("expected", "fraction", 0.5),
        "each zone <= 0.001% of its demand": _cap("zone", "percent", 0.001),
        "each scenario <= 50%, 3 GW target": dict(goal_statewide_mw="data", **_cap("scenario", "fraction", 0.5)),
    },
    # cost of reliability: tighter and tighter limit on the expected unserved energy
    "levels": {f"expected <= {round(f * 100)}% of no-limit": _cap("expected", "fraction", f) for f in (0.75, 0.50, 0.25, 0.10)},
    # zonal limit as a share of zonal demand (normalised EUE); 0.002 % is a level often used as a criterion
    "zone": {f"each zone <= {p:g}% of its demand": _cap("zone", "percent", p) for p in (0.002, 0.001, 0.0005, 0.0001)},
    # the limit together with the other extensions
    "switches": {
        "base model, each scenario <= 50%": _cap("scenario", "fraction", 0.5),
        "reserves, each scenario <= 50%": dict(reserves=True, **_cap("scenario", "fraction", 0.5)),
        "reserves + outage, each scenario <= 50%": dict(reserves=True, cold_outage=True, **_cap("scenario", "fraction", 0.5)),
        "reserves + outage + LL 25%, each scenario <= 50%": dict(reserves=True, cold_outage=True, large_load_share=0.25,
                                                                 large_load_flexible_price=1000.0, **_cap("scenario", "fraction", 0.5)),
    },
}


def run_cases_reliability(case_set, name="reliability", common=None):
    """cases.run_cases with model/modelingoption/stochastic_reliability.py as the model. Returns (summary table, zone table, folder)."""
    # cases.run_cases starts every case from model.basic.config.DEFAULTS, where the 3 GW target is on. The cases of this module
    # are meant without it unless a case sets goal_statewide_mw itself, so the target is switched off for all of them here.
    common = dict({"goal_statewide_mw": None}, **(common or {}))
    keep = cases.run
    cases.run = run_reliability
    try:
        table, zones, out = cases.run_cases(case_set, name=name, common=common)
    finally:
        cases.run = keep
    rows = []
    for folder in table.folder:
        with open(os.path.join(ROOT, RELIABILITY_DEFAULTS["results_dir"], folder, "run.json")) as fh:
            r = json.load(fh)
        rel, sw = r.get("reliability") or {}, r.get("switches") or {}
        ref = rel.get("reference") or {}
        cp = rel.get("caps") or []
        rows.append(dict(limit_by=rel.get("by") or "none", limit_kind=rel.get("kind") or "", limit_value=rel.get("value"),
                         limits_binding=sum(1 for c in cp if c.get("binding") == "yes"), limits=len(cp),
                         no_limit_power_mw=round(ref.get("power_mw", float("nan")), 1), no_limit_eue_mwh=round(ref.get("eue_mwh", float("nan")), 1),
                         extra_cost_musd=round((rel.get("extra_cost") or 0.0) / 1e6, 2), avoided_mwh=round(rel.get("avoided_mwh") or 0.0, 1),
                         usd_per_mwh_avoided=round(rel["cost_per_mwh_avoided"]) if rel.get("cost_per_mwh_avoided") else None,
                         reserves=bool(sw.get("reserves", False)), large_load_share=sw.get("large_load_share", 0.0), cold_outage=bool(sw.get("cold_outage", False))))
    extra = pd.DataFrame(rows)
    table = pd.concat([table.reset_index(drop=True), extra], axis=1)
    table.to_csv(os.path.join(out, "summary.csv"), index=False)
    text = ("reliability limit (extra_cost = investment and operation added by the limit, load-shedding cost aside; "
            "usd_per_mwh_avoided = extra_cost / avoided; filled only for limits of kind 'fraction')\n"
            + pd.concat([table[["case"]], extra], axis=1).to_string(index=False))
    with open(os.path.join(out, "reliability.txt"), "w") as fh:
        fh.write(text + "\n")
    print("\n" + text + f"\n\ncomparison in {out}")
    return table, zones, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=sorted(CASE_SETS_RELIABILITY), help="case set to run")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-26 7 (test runs)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=RELIABILITY_DEFAULTS["solver"])
    a = ap.parse_args()
    common = dict(solver=a.solver, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run_cases_reliability(CASE_SETS_RELIABILITY[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
