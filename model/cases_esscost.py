"""
cases_esscost.py -- sensitivity of the investment to the cost of storage.

    python -m model.cases_esscost esscost             # reserves on, 3 GW target: cost x 1.0 / 0.75 / 0.5 / 0.35 / 0.25 / 0.15
    python -m model.cases_esscost esscost_notarget    # the same without the target: at which cost does the model build on its own
    python -m model.cases_esscost esscost_energy      # only the energy cost ($/MWh-yr) scaled: what happens to the duration
    python -m model.cases_esscost esscost_power       # only the power cost ($/MW-yr) scaled
    python -m model.cases_esscost final               # the comparison for the presentation: base / CLCPA / large load 50% / both,
                                                      #   each with and without the 3 GW target (8 cases, normal storage cost)
    python -m model.cases_esscost esscost --horizon 2030-01-27 2 --solver highs      # quick test

    from model.cases_esscost import run_cases_esscost, CASE_SETS_ESSCOST
    table, zones, out_dir = run_cases_esscost(CASE_SETS_ESSCOST["esscost"], name="esscost")
    # own values:
    run_cases_esscost({"cost x 0.6": dict(ess_cost_scale=0.6), "cost x 0.4, CLCPA": dict(ess_cost_scale=0.4, re_sheet="RE_2030_CLCPA")})

Settings of a case (on top of every setting of model/cases_outage.py: reserves, large_load_share, cold_outage, re_sheet, ...)
    ess_cost_scale           multiplies both annualised costs of ESSData_v4 (c_power 48,893 $/MW-yr, c_energy 22,226 $/MWh-yr)
    ess_power_cost_scale     multiplies the power cost only  (on top of ess_cost_scale)
    ess_energy_cost_scale    multiplies the energy cost only (on top of ess_cost_scale)
The site fixed cost is not scaled. Defaults of this module: reserves on, 3 GW target, no large load, no cold outage.

Nothing else changes: the model is model/stochastic_outage.py (all extensions as switches); the two cost numbers are
scaled when the inputs are built. Outputs as in model/cases_outage.py plus esscost.txt and the cost columns in summary.csv;
every case folder has the standard data/ files, so   python -m model.plot_results results/CASES_esscost_...   draws it.
"""
import argparse
import dataclasses
import os
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from model import stochastic as base  # noqa: E402
from model.cases_outage import run_cases_outage  # noqa: E402
from model.stochastic_outage import OUTAGE_DEFAULTS  # noqa: E402

NO_GOAL = dict(goal_statewide_mw=None)
LL50 = dict(large_load_share=0.5, large_load_flexible_price=1000.0)
SCALES = (1.0, 0.75, 0.5, 0.35, 0.25, 0.15)

CASE_SETS_ESSCOST = {
    # with the target: the build stays at 3,000 MW until storage is cheap enough to pay for more, or for a longer duration
    "esscost": {f"cost x {k:g}, 3 GW target": dict(ess_cost_scale=k) for k in SCALES},
    # without the target: the cost at which the model starts to build on its own
    "esscost_notarget": {f"cost x {k:g}, no target": dict(ess_cost_scale=k, **NO_GOAL) for k in (1.0, 0.5, 0.35, 0.25, 0.15, 0.1)},
    # only one of the two cost components: energy (duration) or power
    "esscost_energy": {f"energy cost x {k:g}, 3 GW target": dict(ess_energy_cost_scale=k) for k in (1.0, 0.5, 0.25, 0.1)},
    # the final comparison at the normal cost: the two futures (renewable build, large loads), each with and without the target
    "final": {f"{nm}, {'3 GW target' if g else 'no target'}": dict(ch, **({} if g else NO_GOAL))
              for g in (True, False)
              for nm, ch in (("base", {}), ("CLCPA", dict(re_sheet="RE_2030_CLCPA")), ("large load 50%", dict(LL50)),
                             ("CLCPA + large load 50%", dict(LL50, re_sheet="RE_2030_CLCPA")))},
    "esscost_power": {f"power cost x {k:g}, 3 GW target": dict(ess_power_cost_scale=k) for k in (1.0, 0.5, 0.25, 0.1)},
}


def _scales(cfg):
    k = float(cfg.get("ess_cost_scale") or 1.0)
    return k * float(cfg.get("ess_power_cost_scale") or 1.0), k * float(cfg.get("ess_energy_cost_scale") or 1.0)


def run_cases_esscost(case_set, name="esscost", common=None):
    """cases_outage.run_cases_outage with the storage cost of every case scaled. Returns (summary table, zone table, folder)."""
    common = dict({"cold_outage": False}, **(common or {}))          # default of this module; a case can switch it on
    keep = base.build_inputs

    def build_inputs(cfg):                       # every model of the chain builds its inputs through stochastic.build_inputs
        X = keep(cfg); kp, ke = _scales(cfg)
        return dataclasses.replace(X, c_p=X.c_p * kp, c_e=X.c_e * ke)

    base.build_inputs = build_inputs
    try:
        table, zones, out = run_cases_outage(case_set, name=name, common=common)
    finally:
        base.build_inputs = keep
    X0 = keep(dict(OUTAGE_DEFAULTS, **(common or {}), scenario="S1"))
    rows = []
    for nm, ch in case_set.items():
        kp, ke = _scales(ch)
        rows.append(dict(power_cost_scale=kp, energy_cost_scale=ke, c_power_usd_per_mw_yr=round(X0.c_p * kp, 1), c_energy_usd_per_mwh_yr=round(X0.c_e * ke, 1),
                         cost_of_2h_usd_per_kw_yr=round((X0.c_p * kp + 2 * X0.c_e * ke) / 1e3, 2), cost_of_4h_usd_per_kw_yr=round((X0.c_p * kp + 4 * X0.c_e * ke) / 1e3, 2)))
    extra = pd.DataFrame(rows)
    table = pd.concat([table.reset_index(drop=True), extra], axis=1)
    table.to_csv(os.path.join(out, "summary.csv"), index=False)
    show = pd.concat([table[["case", "power_mw", "energy_mwh", "duration_h", "total_musd", "investment_musd", "eue_mwh"]], extra], axis=1)
    text = ("storage cost sensitivity (cost_of_2h / 4h = annual cost of 1 kW with 2 / 4 hours of energy)\n" + show.to_string(index=False))
    with open(os.path.join(out, "esscost.txt"), "w") as fh:
        fh.write(text + "\n")
    print("\n" + text + f"\n\ncomparison in {out}")
    return table, zones, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=sorted(CASE_SETS_ESSCOST), help="case set to run")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-27 2 (test runs)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=OUTAGE_DEFAULTS["solver"])
    a = ap.parse_args()
    common = dict(solver=a.solver, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run_cases_esscost(CASE_SETS_ESSCOST[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
