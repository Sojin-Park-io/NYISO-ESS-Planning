"""
cases.py -- run a set of named cases of the stochastic model one after the other and save one comparison.

    python -m model.basic.cases re                 # renewable build: firm_2030 (REData RE_2030) vs clcpa_2030 (RE_2030_CLCPA)
    python -m model.basic.cases voll               # value of lost load 10k ... 150k $/MWh, without the storage target
    python -m model.basic.cases re --horizon 2030-01-15 28      # quick test on four weeks
    python -m model.basic.cases re --solver highs --horizon 2030-01-20 3

From Python / Spyder, with your own cases ({name: changes to model.basic.config.DEFAULTS}):

    from model.basic.cases import run_cases, CASE_SETS
    table, zones, out_dir = run_cases(CASE_SETS["re"], name="re")
    table, zones, out_dir = run_cases({"S4 twice as likely": dict(probabilities={"S1": .45, "S2": .15, "S3": .20, "S4": .20})}, name="prob")

Every case is a full run of model/basic/stochastic.py with its own results folder. The comparison goes to
results/CASES_<name>_<time>/ (git-ignored):
    summary.csv        one row per case: storage built, costs, EUE in total and by scenario, curtailment, VSS, time
    storage_by_zone.csv  new storage power and energy per zone for every case, next to the existing batteries and the
                       projects of the interconnection queue (data_v3 ESSData ESS_planned)
    summary.txt        both tables as text
    siting_compare.png the siting maps of all cases side by side
summary.csv is rewritten after every case, so an interrupted set keeps the cases that finished.
"""
import argparse
import datetime
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from model.basic.config import DEFAULTS  # noqa: E402
from model.basic.stochastic import run  # noqa: E402

# A tighter gap than DEFAULTS: when little storage is built, a 0.5 % gap accepts investments that cost more than
# building nothing (the investment is small against the 2 B$/yr operating cost).
CASE_GAP = 1e-4

NO_GOAL = dict(goal_statewide_mw=None)
CASE_SETS = {
    # renewable build. firm_2030 = REData RE_2030 (base case), clcpa_2030 = RE_2030_CLCPA (capacities of Ahmadi et al. 2025)
    "re": {
        "firm_2030, 3 GW target": dict(re_sheet="RE_2030"),
        "firm_2030, no target": dict(re_sheet="RE_2030", **NO_GOAL),
        "clcpa_2030, 3 GW target": dict(re_sheet="RE_2030_CLCPA"),
        "clcpa_2030, no target": dict(re_sheet="RE_2030_CLCPA", **NO_GOAL),
    },
    # value of lost load, without the target: where does the model start to build on its own
    "voll": {f"VOLL {v // 1000}k, no target": dict(voll_usd_per_mwh=float(v), **NO_GOAL) for v in (10000, 25000, 50000, 75000, 100000, 150000)},
}


def queue_by_zone(zones):
    """Storage projects of the interconnection queue by zone (MW, MWh, number). The two STRP-selected projects are left
    out because the model already has them as existing storage. Projects without a duration have no MWh."""
    path = os.path.join(ROOT, "data_raw", "data_v3", "csv", "ESSData_v3__ESS_planned.csv")
    if not os.path.exists(path):
        return None
    q = pd.read_csv(path)
    q = q[q.strp_selected != 1]
    g = q.groupby("zone").agg(queue_projects=("name", "count"), queue_mw=("power_mw", "sum"), queue_mwh=("energy_mwh", "sum"))
    return g.reindex(zones).fillna(0.0)


def _row(name, changes, cfg, sol, info, out_dir, seconds):
    with open(os.path.join(out_dir, "run.json")) as fh:
        r = json.load(fh)
    sc = pd.read_csv(os.path.join(out_dir, "scenarios.csv"))
    prob = sc.probability.values
    p, e = float(sol["xP"].sum()), float(sol["xE"].sum())
    row = dict(case=name, re_sheet=cfg["re_sheet"], target_mw=cfg["goal_statewide_mw"], voll_usd_per_mwh=cfg["voll_usd_per_mwh"] or "data",
               power_mw=round(p, 1), energy_mwh=round(e, 1), duration_h=round(e / p, 2) if p > 1e-6 else 0.0,
               zones_built=int(np.round(sol["v"]).sum()),
               total_musd=round(info["objective"] / 1e6, 2), investment_musd=round(r["investment"] / 1e6, 2),
               generation_musd=round(r["generation"] / 1e6, 2), shedding_musd=round(r["shedding"] / 1e6, 2),
               eue_mwh=round(r["eue_mwh"], 1))
    for s, u in zip(sc.scenario, sc.unserved_mwh):
        row[f"unserved_mwh_{s}"] = u
    row["re_curtailed_gwh"] = round(float(prob @ sc.re_curtailed_gwh.values), 1)        # expected values over the scenarios
    row["oil_dual_gwh"] = round(float(prob @ sc.oil_dual_gwh.values), 1)
    row["battery_discharge_gwh"] = round(float(prob @ sc.battery_discharge_gwh.values), 1)
    v = r.get("vss") or {}
    row["eev_musd"] = round(v["eev"] / 1e6, 2) if v else np.nan
    row["vss_musd"] = round(v["vss"] / 1e6, 3) if v else np.nan
    row["mip_gap"] = float(info["gap"]); row["minutes"] = round(seconds / 60, 1)
    row["changes"] = json.dumps(changes, default=str); row["folder"] = os.path.basename(out_dir)
    return row


def _zone_table(zones, X0, sols):
    """zone x (existing, queue, every case): power in MW, then energy in MWh."""
    z = pd.DataFrame(index=pd.Index(zones, name="zone"))
    z["existing_battery_mw"] = X0.bat_p0
    q = queue_by_zone(zones)
    if q is not None:
        z["queue_mw"] = q.queue_mw.values; z["queue_projects"] = q.queue_projects.astype(int).values
    for name, sol in sols.items():
        z[f"{name} | MW"] = np.round(np.maximum(sol["xP"], 0.0), 1)
    z["existing_battery_mwh"] = X0.bat_e0
    if q is not None:
        z["queue_mwh"] = q.queue_mwh.values
    for name, sol in sols.items():
        z[f"{name} | MWh"] = np.round(np.maximum(sol["xE"], 0.0), 1)
    z.loc["NYCA"] = z.sum()
    return z


SHOW = ["case", "power_mw", "energy_mwh", "duration_h", "zones_built", "total_musd", "investment_musd", "generation_musd",
        "shedding_musd", "eue_mwh", "re_curtailed_gwh", "vss_musd", "minutes"]


def _text(table, zones):
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60)
    lines = ["cases (costs in M$/yr; EUE, curtailment and battery use are expected values per year)",
             table[[c for c in SHOW if c in table.columns]].to_string(index=False)]
    un = [c for c in table.columns if c.startswith("unserved_mwh_")]
    if un and table[un].to_numpy().sum() > 0:
        lines += ["", "unserved energy by scenario (MWh/yr)", table[["case"] + un].to_string(index=False)]
    if zones is not None:
        mw = zones[[c for c in zones.columns if c.endswith("mw") or c.endswith("| MW")]]
        lines += ["", "new storage power by zone (MW), next to existing batteries and the interconnection queue", mw.round(0).to_string()]
        if "queue_mw" in zones.columns:
            lines += ["  queue = projects proposed by developers (2026 Gold Book Table IV-1a, without the two STRP-selected projects "
                      "that the model has as existing); not all will be built."]
    return "\n".join(lines)


def run_cases(cases, name="cases", common=None):
    """Run every case ({name: changes to DEFAULTS}) with the stochastic model; common applies to all cases (a case wins).
    Returns (summary table, zone table, folder)."""
    t0 = time.time()
    out = os.path.join(ROOT, DEFAULTS["results_dir"] if not common or "results_dir" not in common else common["results_dir"],
                       f"CASES_{name}_{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(out, exist_ok=True)
    rows, sols, dirs, X0, zones = [], {}, [], None, None
    for k, (cname, changes) in enumerate(cases.items(), 1):
        print(f"\n{'=' * 100}\ncase {k} of {len(cases)}: {cname}   {changes}\n{'=' * 100}")
        cfg = dict(DEFAULTS, mip_gap=CASE_GAP, **(common or {})); cfg.update(changes)
        t1 = time.time()
        Xs, sol, info, run_dir = run(cfg)
        X0 = next(iter(Xs.values()))
        rows.append(_row(cname, changes, cfg, sol, info, run_dir, time.time() - t1))
        sols[cname] = {k2: sol[k2] for k2 in ("xP", "xE")}; dirs.append(run_dir)
        del Xs, sol
        table = pd.DataFrame(rows)
        zones = _zone_table(X0.zones, X0, sols)
        table.to_csv(os.path.join(out, "summary.csv"), index=False)            # rewritten after every case
        zones.to_csv(os.path.join(out, "storage_by_zone.csv"))
        with open(os.path.join(out, "summary.txt"), "w") as fh:
            fh.write(_text(table, zones) + "\n")
    try:
        from model.basic.plot_siting import plot_compare
        plot_compare(dirs, os.path.join(out, "siting_compare.png"), titles=list(cases))
    except Exception as exc:
        print(f"[plot_compare] skipped: {exc!r}")
    print(f"\n{'=' * 100}\n{_text(table, zones)}\n\ncomparison in {out}\ntotal time {(time.time() - t0) / 60:,.1f} min")
    return table, zones, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", choices=sorted(CASE_SETS), help="case set to run")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-15 28 (test runs)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=DEFAULTS["solver"])
    ap.add_argument("--vss", action="store_true", help="also compute EEV and VSS in every case (two more solves each)")
    a = ap.parse_args()
    common = dict(solver=a.solver, vss=a.vss, horizon=(a.horizon[0], int(a.horizon[1])) if a.horizon else None)
    run_cases(CASE_SETS[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
