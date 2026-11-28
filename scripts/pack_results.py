"""
pack_results.py -- copy the small result files of a case set into results_share/, so they can be committed and shared.

    python scripts/pack_results.py results/CASES_final_20261127_211711
    python scripts/pack_results.py results/CASES_final_... results/CASES_esscost_...        # several at once
    python scripts/pack_results.py results/STOREL_...                                       # one run folder

results/ is not in git (a full-year case is large). This script copies, for the case set and each of its cases, only
what is needed to read the numbers and to draw every figure again:

    case set     summary.csv, options.csv, options.txt, storage_by_zone.csv, decision_variables_cases.xlsx
    each case    summary.txt, run.json, options.json, siting.csv, scenarios.csv, decision_variables.xlsx,
                 data/investment.csv, kpi.csv, kpi.json, dv_*.csv, dispatch_<S>.csv.gz, zones_<S>.csv.gz,
                 line_flow_<S>.csv.gz, line_util.csv, reserve_by_area.csv, eue_by_zone.csv

about 7 MB per full-year case. Not copied: figures (they can be drawn again), generator-level hourly files, the arrays
of every variable (variables_<S>.npz), solver files.

The folders keep their names and sit side by side in results_share/, as in results/, so the figures can be drawn from
the copy:    python -m model.plot_results results_share/CASES_final_...
"""
import glob
import os
import shutil
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "results_share")
SET_FILES = ["summary.csv", "summary.txt", "options.csv", "options.txt", "storage_by_zone.csv", "decision_variables_cases.xlsx",
             "reliability.txt", "switches.txt", "esscost.txt"]
RUN_FILES = ["summary.txt", "run.json", "options.json", "siting.csv", "scenarios.csv", "decision_variables.xlsx",
             "line_util.csv", "reserve_by_area.csv", "eue_by_zone.csv"]
RUN_GLOBS = ["line_flow*.csv.gz", os.path.join("data", "investment.csv"), os.path.join("data", "kpi.csv"), os.path.join("data", "kpi.json"),
             os.path.join("data", "dv_*.csv"), os.path.join("data", "dispatch_*.csv.gz"), os.path.join("data", "zones_*.csv.gz")]


def _copy(src_dir, dst_dir, names, patterns=()):
    n = size = 0
    files = [os.path.join(src_dir, f) for f in names] + [p for pat in patterns for p in glob.glob(os.path.join(src_dir, pat))]
    for p in files:
        if not os.path.isfile(p):
            continue
        d = os.path.join(dst_dir, os.path.relpath(p, src_dir))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(p, d); n += 1; size += os.path.getsize(p)
    return n, size


def pack(folder):
    folder = os.path.abspath(folder); name = os.path.basename(folder.rstrip("\\/"))
    total_n = total_size = 0
    runs = []
    if os.path.exists(os.path.join(folder, "summary.csv")):                 # a case set
        n, s = _copy(folder, os.path.join(OUT, name), SET_FILES); total_n += n; total_size += s
        t = pd.read_csv(os.path.join(folder, "summary.csv"))
        runs = [os.path.join(os.path.dirname(folder), str(f)) for f in t.folder] if "folder" in t else []
    elif os.path.exists(os.path.join(folder, "siting.csv")):                # one run
        runs = [folder]
    else:
        print(f"{folder}: neither a case set (summary.csv) nor a run folder (siting.csv)"); return
    missing = 0
    for run in runs:
        if not os.path.isdir(run):
            missing += 1; continue
        n, s = _copy(run, os.path.join(OUT, os.path.basename(run)), RUN_FILES, RUN_GLOBS); total_n += n; total_size += s
    print(f"{name}: {len(runs) - missing} case(s), {total_n} files, {total_size / 1e6:,.1f} MB -> results_share/"
          + (f"   ({missing} run folder(s) not found)" if missing else ""))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(0)
    for f in sys.argv[1:]:
        pack(f)
