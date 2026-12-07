"""
final.py -- the final model: the two-stage stochastic storage planning model with every modeling option as a switch.

    python -m model.final                      # runs the case set named in RUN_SET below (default: "final", 8 cases)
    python -m model.final esscost              # another case set of CASE_SETS
    python -m model.final my                   # your own cases: edit MY_CASES below
    python -m model.final --list               # the case sets and their cases
    python -m model.final final --set large_load_share=0.25 --set cold_outage=True     # change an option for all cases
    python -m model.final final --horizon 2030-01-27 2 --solver highs                  # quick test (not a result)

    from model.final import run, run_cases, CASE_SETS, OPTIONS          # in Spyder
    run(dict(re_sheet="RE_2030_CLCPA", large_load_share=0.5))           # one case
    run_cases({"A": dict(...), "B": dict(...)}, name="mytest")           # several cases and their comparison

Every option is listed in OPTIONS below with its default; model/OPTIONS.md explains each one and how to write a case.
A case is a name and the options that differ from OPTIONS.

What every case writes (results/<run folder>/, see model/README.md):
    summary.txt, siting.csv, run.json           the result in text form
    decision_variables.xlsx                     first-stage decisions by zone, numbers per scenario, yearly totals of the
                                                operating variables by zone / generator / line, list of all variables
    data/                                       the same as csv, the hourly values, and every variable as an array (npz)
    figures/                                    all figures as png and pdf (drawn automatically after the case is solved)
and a case set also writes results/CASES_<name>_<time>/ with summary.csv, options.csv, decision_variables_cases.xlsx and
figures/: cases_investment, cases_kpi, investment_map_<case>, congestion_map_<case>, investment_map_all,
congestion_map_all, and by_case/<case>/ with all figures
of every case. Everything worth looking at is in that one folder.

The model itself is in model/basic/ (base model) and model/modelingoption/ (one file per option); this file only puts the
options together, so a result of this file equals the result of the option's own module with the same settings.
"""
import argparse
import ast
import dataclasses
import json
import os
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from model.basic import cases  # noqa: E402
from model.basic import stochastic as base  # noqa: E402
from model.modelingoption import stochastic_reliability as rel  # noqa: E402

# ================================================================================================================
# 1. OPTIONS: every modeling option and its default. A case changes some of them.
# ================================================================================================================
OPTIONS = dict(
    # ---- future the system is planned for -------------------------------------------------------------------------
    re_sheet="RE_2030",                 # renewable build: "RE_2030" (firm projects) or "RE_2030_CLCPA" (CLCPA-level build)
    large_load_share=0.0,               # share of the requested large loads that is realised: 0, 0.25, 0.5, 1.0
    large_load_flexible_price=1000.0,   # $/MWh for reducing flexible large load; None = same as other load (VOLL)
    large_load_flexible_share=None,     # flexible part of the large loads; None = data (0.35)
    scenarios=None,                     # None = S1..S4 of DemData; or a tuple, e.g. ("S1", "S4")
    probabilities=None,                 # None = data (0.55 / 0.15 / 0.20 / 0.10); or {"S1": .45, "S2": .15, "S3": .20, "S4": .20}
    # ---- storage investment ---------------------------------------------------------------------------------------
    goal_statewide_mw="data",           # storage target: "data" = 3,000 MW of new storage; a number; None = no target
    ess_cost_scale=1.0,                 # ratio on the whole storage cost (power and energy): 1.0, 0.75, 0.5, ...
    duration_max_h=None,                # longest duration of new storage in hours; None = data (ESSData_v4: 10 h)
    duration_min_h=None,                # shortest duration of new storage in hours; None = data (ESSData_v4: 2 h)
    x_min_mw=50.0,                      # smallest new installation in a zone
    x_max_by_zone=None,                 # {"J": 1000} limits new storage in the listed zones
    exclude_zones=(),                   # zones without new storage, e.g. ("J", "K")
    no_new_storage=False,               # True = no investment at all (reference run)
    # ---- operating reserves ---------------------------------------------------------------------------------------
    reserves=True,                      # NYISO 30-minute reserve requirements in the five reserve areas
    reserve_price_scale=1.0,            # multiplies the NYISO shortage prices (sensitivity)
    reserve_price_flat=None,            # a number = one price for every MW short (instead of the NYISO curves)
    # ---- cold-weather generator outages ---------------------------------------------------------------------------
    cold_outage=False,                  # True = thermal capability falls with temperature
    cold_outage_scope="event",          # "event" = in the cold-event windows only; "winter" = December to February
    cold_outage_scale=1.0,              # multiplies the outage rates (sensitivity)
    # ---- limit on unserved energy ---------------------------------------------------------------------------------
    reliability_by=None,                # None = no limit; "scenario", "expected", "zone", "zone_scenario"
    reliability_kind="fraction",        # "fraction" of the run without a limit, "percent" of demand, or "mwh"
    reliability_value=0.5,
    # ---- cost of unserved energy ----------------------------------------------------------------------------------
    voll_usd_per_mwh=None,              # None = data (10,000 $/MWh); or a number
    # ---- run ------------------------------------------------------------------------------------------------------
    horizon=None,                       # None = full year; ("2030-01-27", 2) = two days from that date (tests only)
    solver="gurobi",                    # "gurobi" (full year) or "highs" (a few days at most)
    mip_gap=1e-4,
    plots=True,                         # draw the figures of every case after it is solved
)

# ================================================================================================================
# 2. CASES: a name and the options that differ from OPTIONS
# ================================================================================================================
NO_TARGET = dict(goal_statewide_mw=None)
CLCPA = dict(re_sheet="RE_2030_CLCPA")
LL50 = dict(large_load_share=0.5)

CASE_SETS = {
    # the comparison for the presentation: two futures (renewable build, large loads), each with and without the target
    "final": {f"{nm}, {'3 GW target' if goal else 'no target'}": dict(ch, **({} if goal else NO_TARGET))
              for goal in (True, False)
              for nm, ch in (("base", {}), ("CLCPA", CLCPA), ("large load 50%", LL50), ("CLCPA + large load 50%", dict(CLCPA, **LL50)))},
    # sensitivity to the cost of storage, reserves on, 3 GW target
    "esscost": {f"cost x {k:g}": dict(ess_cost_scale=k) for k in (1.0, 0.75, 0.5, 0.35, 0.25, 0.15)},
    # cold-weather outages, with and without the target
    "outage": {f"{nm}, {'3 GW target' if goal else 'no target'}": dict(ch, **({} if goal else NO_TARGET))
               for goal in (True, False)
               for nm, ch in (("no outage", {}), ("outage in events", dict(cold_outage=True)), ("outage all winter", dict(cold_outage=True, cold_outage_scope="winter")))},
    # limit on unserved energy, no target: the limit decides the investment
    "reliability": {"no limit": dict(NO_TARGET),
                    "each scenario <= 50%": dict(NO_TARGET, reliability_by="scenario", reliability_value=0.5),
                    "each scenario <= 25%": dict(NO_TARGET, reliability_by="scenario", reliability_value=0.25)},
    # cost of unserved energy, no target
    "voll": {f"VOLL {v // 1000}k": dict(NO_TARGET, voll_usd_per_mwh=float(v)) for v in (10000, 25000, 50000, 75000, 100000)},
}

# Your own cases: write them here and run   python -m model.final my   (or set RUN_SET = "my" and press F5 in Spyder).
MY_CASES = {
    "base": {},
    "large load 25% with cold outage": dict(large_load_share=0.25, cold_outage=True),
}
CASE_SETS["my"] = MY_CASES

RUN_SET = "final"          # the case set that runs when this file is started without a name (F5 in Spyder)


# ================================================================================================================
# 3. running
# ================================================================================================================
def _check(changes, where):
    unknown = [k for k in changes if k not in OPTIONS and k not in rel.RELIABILITY_DEFAULTS]
    if unknown:
        raise KeyError(f"{where}: unknown option(s) {unknown}. The options are listed in OPTIONS (model/final.py) and model/OPTIONS.md")


def run(changes=None):
    """Solve one case (OPTIONS + changes), write its results, decision variables and figures. Returns (Xs, sol, info, folder)."""
    changes = dict(changes or {}); _check(changes, "run")
    cfg = dict(rel.RELIABILITY_DEFAULTS, **OPTIONS); cfg.update(changes)
    k = float(cfg.get("ess_cost_scale") or 1.0)
    keep = base.build_inputs

    dmax = cfg.get("duration_max_h")
    dmin = cfg.get("duration_min_h")

    def build_inputs(c):                          # every model builds its inputs through stochastic.build_inputs
        X = keep(c)
        if k != 1.0:
            X = dataclasses.replace(X, c_p=X.c_p * k, c_e=X.c_e * k)
        if dmax is not None:
            X = dataclasses.replace(X, tau_max=float(dmax))
        if dmin is not None:
            X = dataclasses.replace(X, tau_min=float(dmin))
        return X

    base.build_inputs = build_inputs
    try:
        Xs, sol, info, out_dir = rel.run(cfg)
    finally:
        base.build_inputs = keep
    with open(os.path.join(out_dir, "options.json"), "w") as fh:          # the options this case was solved with
        json.dump({key: cfg[key] for key in OPTIONS}, fh, indent=1, default=str)
    _drop_old_maps(out_dir, ("siting_map.png", "siting_map.pdf"))
    if cfg.get("plots", True):
        try:
            from model.plot_results import plot_all
            files = plot_all(out_dir)
            print(f"figures: {len(files)} in {os.path.join(out_dir, 'figures')}")
        except Exception as exc:                  # a figure problem must not lose the solved case
            print(f"[figures] skipped: {exc!r}")
    return Xs, sol, info, out_dir


def run_cases(case_set, name="cases", common=None):
    """Solve every case of {name: changes}; common changes apply to all cases (a case wins). Returns (table, zones, folder)."""
    common = dict(common or {}); _check(common, "common")
    for cname, ch in case_set.items():
        _check(ch, f"case '{cname}'")
    keep = cases.run
    allc = dict(OPTIONS, **common)
    gap = allc.pop("mip_gap")                      # cases.run_cases sets its own gap; the one of OPTIONS / common is put back here
    cases.run = lambda cfg: run(dict({k: v for k, v in cfg.items() if k in OPTIONS or k in rel.RELIABILITY_DEFAULTS},
                                     mip_gap=gap if cfg["mip_gap"] == cases.CASE_GAP else cfg["mip_gap"]))
    try:
        table, zones, out = cases.run_cases(case_set, name=name, common=allc)
    finally:
        cases.run = keep
    res = os.path.dirname(os.path.abspath(out))
    opt_rows, extra_rows, inv_rows = [], [], []
    for cname, folder in zip(table.case, table.folder):
        run_dir = os.path.join(res, folder)
        with open(os.path.join(run_dir, "options.json")) as fh:
            opt_rows.append(dict(case=cname, **json.load(fh)))
        with open(os.path.join(run_dir, "run.json")) as fh:
            r = json.load(fh)
        ou, ll, rs, rl = r.get("outage") or {}, r.get("largeload") or {}, r.get("reserve") or {}, r.get("reliability") or {}
        row = dict(reserve_shortage_musd=round(rs.get("shortage_cost", 0.0) / 1e6, 2), reserve_short_mwh=round(rs.get("shortage_mwh", 0.0), 1),
                   flexible_reduced_mwh=round(ll.get("flexible_reduced_mwh", 0.0), 1), flexible_cost_musd=round(ll.get("flexible_cost", 0.0) / 1e6, 2),
                   max_capability_lost_mw=max((ou.get("max_lost_mw") or {"-": 0.0}).values()),
                   limits_binding=sum(1 for c in (rl.get("caps") or []) if c.get("binding") == "yes"))
        for a, x in (rs.get("storage_mw_by_area") or {}).items():
            row[f"new_storage_mw_in_{a}"] = round(x, 1)
        extra_rows.append(row)
        ip = os.path.join(run_dir, "data", "investment.csv")
        if os.path.exists(ip):
            d = pd.read_csv(ip); d.insert(0, "case", cname); inv_rows.append(d)
    opts = pd.DataFrame(opt_rows)
    extra = pd.DataFrame(extra_rows).fillna(0.0)
    table = pd.concat([table.reset_index(drop=True), extra], axis=1)
    table.to_csv(os.path.join(out, "summary.csv"), index=False)
    opts.to_csv(os.path.join(out, "options.csv"), index=False)
    differ = ["case"] + [c for c in opts.columns[1:] if opts[c].astype(str).nunique() > 1]
    text = ("options that differ between the cases\n" + opts[differ].to_string(index=False)
            + "\n\nresults of the options (expected values per year)\n" + pd.concat([table[["case"]], extra], axis=1).to_string(index=False))
    with open(os.path.join(out, "options.txt"), "w") as fh:
        fh.write(text + "\n")
    with pd.ExcelWriter(os.path.join(out, "decision_variables_cases.xlsx")) as xw:
        table.drop(columns=["changes"], errors="ignore").to_excel(xw, sheet_name="summary", index=False)
        opts.to_excel(xw, sheet_name="options", index=False)
        if inv_rows:
            inv = pd.concat(inv_rows, ignore_index=True)
            inv.to_excel(xw, sheet_name="first_stage_by_zone", index=False)
            inv.pivot(index="zone", columns="case", values="power_mw")[list(table.case)].to_excel(xw, sheet_name="power_mw")
            inv.pivot(index="zone", columns="case", values="energy_mwh")[list(table.case)].to_excel(xw, sheet_name="energy_mwh")
    print("\n" + text)
    if dict(OPTIONS, **common).get("plots", True):
        try:
            from model.plot_results import plot_cases
            files = plot_cases(out, each=False)
            print(f"\ncomparison figures: {len(files)} in {os.path.join(out, 'figures')}")
        except Exception as exc:
            print(f"[figures] skipped: {exc!r}")
    _drop_old_maps(out, ("siting_compare.png", "siting_compare.pdf"))
    print(f"\ncomparison in {out}")
    return table, zones, out


def _drop_old_maps(folder, names):
    """The base modules still draw their earlier bubble maps; with the figures of plot_results they are not needed here."""
    if not OPTIONS.get("plots", True):
        return
    for n in names:
        p = os.path.join(folder, n)
        if os.path.exists(p):
            os.remove(p)


def _value(text):
    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return text                                # a plain word, e.g. RE_2030_CLCPA


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", nargs="?", default=RUN_SET, help=f"case set: {', '.join(CASE_SETS)} (default: RUN_SET = {RUN_SET})")
    ap.add_argument("--list", action="store_true", help="show the case sets and stop")
    ap.add_argument("--set", dest="changes", action="append", default=[], metavar="OPTION=VALUE", help="change an option for all cases; can be repeated")
    ap.add_argument("--horizon", nargs=2, metavar=("START", "DAYS"), help="e.g. 2030-01-27 2 (tests only)")
    ap.add_argument("--solver", choices=["gurobi", "highs"], default=None)
    ap.add_argument("--no-plots", action="store_true")
    a = ap.parse_args()
    if a.list:
        for nm, cs in CASE_SETS.items():
            print(f"\n{nm}")
            for c, ch in cs.items():
                print(f"    {c:40s} {ch}")
        return
    if a.set not in CASE_SETS:
        ap.error(f"unknown case set '{a.set}'. Choose one of: {', '.join(CASE_SETS)}")
    common = {}
    for item in a.changes:
        key, _, val = item.partition("=")
        common[key.strip()] = _value(val.strip())
    if a.horizon:
        common["horizon"] = (a.horizon[0], int(a.horizon[1]))
    if a.solver:
        common["solver"] = a.solver
    if a.no_plots:
        common["plots"] = False
    run_cases(CASE_SETS[a.set], name=a.set, common=common)


if __name__ == "__main__":
    main()
