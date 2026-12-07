"""
plot_capacity_value.py -- value of storage power (MW) and of storage energy (MWh), from a grid of cases with fixed sizes.

    python scripts/plot_capacity_value.py results/CASES_my_...          -> <folder>/figures/capacity_value.png, .pdf, .csv

The case set is a grid: every case has a fixed power and a fixed energy (model/final.py: goal_statewide_mw = power,
duration_min_h = duration_max_h = energy / power), plus one case without new storage. For every case

    operating cost = total cost - storage investment      (generation + unserved energy + reserve shortage, expected, M$/yr)

Value of energy at a given power  = fall of the operating cost per MWh added, between two neighbouring energy levels.
Value of power at a given energy  = fall of the operating cost per MW added, between two neighbouring power levels.
These are averages over the step between two grid points, not exact marginal values. They are drawn next to the
annual cost of one MWh and of one MW of storage (data_v4/ESSData_v4.xlsx): above the cost line, more is worth building.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from model import plot_results as pr  # noqa: E402

COLORS = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#f2a600", "#ee7fac"]


def load(folder):
    t = pd.read_csv(os.path.join(folder, "summary.csv"))
    t["operating_musd"] = t.total_musd - t.investment_musd
    t["P"] = (t.power_mw / 10).round() * 10                  # grid labels (the solver returns e.g. 2999.99)
    t["E"] = (t.energy_mwh / 10).round() * 10
    par = pd.read_excel(os.path.join(ROOT, "data_v4", "ESSData_v4.xlsx"), sheet_name="Parameters").set_index("item")["value"]
    return t, float(par["c_power_usd_per_mw_yr"]), float(par["c_energy_usd_per_mwh_yr"])


def steps(t, fixed, moving):
    """Value per unit of `moving` at every level of `fixed`: rows (fixed, from, to, value in $ per unit and year)."""
    rows = []
    for f, g in t[t.P > 0].groupby(fixed):
        g = g.sort_values(moving)
        for a, b in zip(g.itertuples(), g.iloc[1:].itertuples()):
            d = getattr(b, moving) - getattr(a, moving)
            if d > 0:
                rows.append({fixed: f, "lo": getattr(a, moving), "hi": getattr(b, moving),
                             "value_usd_per_unit_yr": (a.operating_musd - b.operating_musd) * 1e6 / d})
    return pd.DataFrame(rows)


def plot(folder):
    t, c_p, c_e = load(folder)
    g = t[t.P > 0]
    zero = t[t.P == 0]
    op0 = float(zero.operating_musd.iloc[0]) if len(zero) else None
    ve, vp = steps(t, "P", "E"), steps(t, "E", "P")
    fig, axes = plt.subplots(2, 2, figsize=(15.5, 9.6), facecolor=pr.SURFACE)
    fig.subplots_adjust(left=0.07, right=0.985, top=0.86, bottom=0.09, hspace=0.42, wspace=0.2)

    for a, fixed, moving, unit_f, unit_m in ((axes[0, 0], "P", "E", "MW", "MWh"), (axes[0, 1], "E", "P", "MWh", "MW")):
        for k, (f, d) in enumerate(g.groupby(fixed)):
            d = d.sort_values(moving)
            a.plot(d[moving], d.operating_musd, color=COLORS[k % 6], lw=2, marker="o", ms=5, label=f"{f:,.0f} {unit_f}", zorder=3)
        if op0 is not None:
            a.axhline(op0, color=pr.INK2, lw=1.0, ls="--", zorder=2)
            a.text(0.995, op0, "no new storage ", transform=a.get_yaxis_transform(), fontsize=8, color=pr.INK2, ha="right", va="bottom")
        pr._axes_style(a, "Operating cost, M$ per year"); a.set_xlabel(f"New storage {'energy' if moving == 'E' else 'power'}, {unit_m}", fontsize=9, color=pr.INK2)
        a.legend(frameon=False, fontsize=8.5, title=f"{'Power' if fixed == 'P' else 'Energy'} fixed at", title_fontsize=8.5)
        a.set_title(f"Operating cost against {'energy' if moving == 'E' else 'power'}", loc="left", fontsize=10.5, color=pr.INK, fontweight="bold", pad=8)

    for a, v, fixed, unit_f, unit_m, cost, what in ((axes[1, 0], ve, "P", "MW", "MWh", c_e, "energy"), (axes[1, 1], vp, "E", "MWh", "MW", c_p, "power")):
        top = cost
        for k, (f, d) in enumerate(v.groupby(fixed)):
            for r in d.itertuples():
                a.plot([r.lo, r.hi], [r.value_usd_per_unit_yr] * 2, color=COLORS[k % 6], lw=3, solid_capstyle="butt", zorder=3,
                       label=f"{f:,.0f} {unit_f}" if r.Index == d.index[0] else None)
                a.text(r.lo + (r.hi - r.lo) * (0.2 + 0.3 * (k % 3)), r.value_usd_per_unit_yr * 1.04, f"{r.value_usd_per_unit_yr:,.0f}", fontsize=8, color=COLORS[k % 6],
                       ha="center", va="bottom", fontweight="bold")
                top = max(top, r.value_usd_per_unit_yr)
        a.axhline(cost, color=pr.INK, lw=1.4, zorder=2)
        a.text(0.995, cost, f"cost of storage {what}: {cost:,.0f} ", transform=a.get_yaxis_transform(), fontsize=8.5, color=pr.INK, ha="right", va="bottom", fontweight="bold")
        pr._axes_style(a, f"$ per {unit_m} and year (log scale)")
        pos = v.value_usd_per_unit_yr[v.value_usd_per_unit_yr > 0] if len(v) else pd.Series([cost])
        a.set_yscale("log"); a.set_ylim(max(pos.min() * 0.5, 1.0), top * 2.2)          # values are far below the cost: a linear axis hides them
        a.set_xlabel(f"New storage {what}, {unit_m} (each bar: the step between two cases)", fontsize=9, color=pr.INK2)
        a.legend(frameon=False, fontsize=8.5, title=f"{'Power' if fixed == 'P' else 'Energy'} fixed at", title_fontsize=8.5)
        a.set_title(f"Value of one more {unit_m} of {what}", loc="left", fontsize=10.5, color=pr.INK, fontweight="bold", pad=8)

    fig.suptitle("Value of storage power and of storage energy", x=0.012, y=0.965, ha="left", fontsize=14, color=pr.INK, fontweight="bold")
    fig.text(0.012, 0.915, "Operating cost = generation + unserved energy + reserve shortage (expected). Value = fall of the operating cost per unit added, averaged over the step "
             "between two cases. A value above the cost line means more would pay for itself.", fontsize=9, color=pr.INK2, ha="left")
    out = os.path.join(folder, "figures"); os.makedirs(out, exist_ok=True)
    ve.rename(columns={"P": "fixed_power_mw"}).assign(of="energy").to_csv(os.path.join(out, "capacity_value_energy.csv"), index=False)
    vp.rename(columns={"E": "fixed_energy_mwh"}).assign(of="power").to_csv(os.path.join(out, "capacity_value_power.csv"), index=False)
    fig.savefig(os.path.join(out, "capacity_value.png"), dpi=170, facecolor=pr.SURFACE); fig.savefig(os.path.join(out, "capacity_value.pdf"), facecolor=pr.SURFACE)
    print(f"{len(g)} cases with storage{', 1 without' if op0 is not None else ''} -> {os.path.join(out, 'capacity_value.png')}")
    print("value of energy ($/MWh-yr), cost", round(c_e)); print(ve.round(0).to_string(index=False))
    print("value of power ($/MW-yr), cost", round(c_p)); print(vp.round(0).to_string(index=False))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(0)
    plot(sys.argv[1])
