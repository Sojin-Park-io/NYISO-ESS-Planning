"""
plot_results.py -- figures of a model run, or of a set of cases. One command for every model of this repository.

    python -m model.plot_results results/STO_S1-S2-S3-S4_base_...          # one run      -> <run>/figures/
    python -m model.plot_results results/CASES_outage_...                  # a case set   -> <cases>/figures/ (and every case)
    python -m model.plot_results results/STORES_... --winter 2030-01-15 2030-02-20 --year-scenario S4

    from model.plot_results import plot_all
    plot_all(out_dir)            # out_dir as returned by run(...) or run_cases(...) of any of the models

Input: the standard files every model writes to <run>/data/ (model/basic/export.py): investment.csv, dispatch_<S>.csv.gz,
zones_<S>.csv.gz, kpi.csv. Result folders made before export.py existed still work: the series are then rebuilt from
zone_hourly / gen_hourly (pumped storage as the rest of the NYCA balance), and only the main numbers are available.

Figures of one run (png and pdf)
  investment_map      one map of the NYISO zones, two bars per zone: new power (MW, left) and new energy (MWh, right).
                      Only new storage is drawn; a zone without new storage shows its marker only. Energy is drawn as
                      MWh / 4, so two bars of the same height mean a 4-hour battery, a lower right bar a shorter one.
  investment_vs_planned   bars by zone: new storage of the model next to the storage projects of the interconnection
                      queue (proposed in-service 2025 to 2029), in MW and MWh.
  investment_map_vs_planned   the same comparison as two maps side by side with one scale: model | proposed projects.
  reserve_sources     runs with reserves: reserve held in NYCA in every hour of the winter weeks by source (gas-only units,
                      oil-capable units, batteries, pumped storage) with requirement and shortage; below, the average
                      reserve held in every zone by source, whole year and cold-event period. Table: reserve_by_zone.csv.
  reserve_map, reserve_map_event   zone map with the average reserve held in every zone by source; next to it the five
                      reserve regions: held inside the region (and shortage) against the requirement. Whole year / cold event.
                      Case sets: reserve_map_<nn>_<case>, reserve_map_all, reserve_map_event_all.
  reserve_requirement_map   input data: the zone map with the five reserve regions outlined and their requirement.
  operation_year      top: generation mix of one scenario over the year (daily mean, GW), cold-event windows marked.
                      Below: battery charging and discharging in every hour, one row per scenario.
  operation_winter    hourly generation mix in the winter weeks, one row per scenario, the cold-event window shaded.
  event_mix           energy by source inside the event window of each scenario minus the first scenario, same hours.
  congestion_map      the zone map with the links as pipes: width = limit, filled part = average loading (from the
                      exporting zone), colour = share of hours at >= 95 % of the limit; next to it every link as a bar.
                      Two periods: congestion_map = the whole year, congestion_map_event = only the cold-event period
                      (first to last hour of the cold events, the same hours in every scenario). Each for the mean of the
                      scenarios and for the scenario with the most unserved energy (_<S>). Numbers: line_congestion(_event).csv.
  demand_unserved     demand of all scenarios (GW), unserved demand in every hour (MW; flexible large load that was
                      reduced as a second layer), and unserved energy by zone and scenario.
  kpi                 small multiples, one bar per scenario and one for the expectation: unserved energy and hours, oil,
                      curtailment, battery cycles and discharge, hours with a binding fuel cap, generation cost.
  mix_summary.csv     GWh by source, per scenario, for the horizon and for the event window.

Figures of a case set
  cases_investment    one panel per case: new power and energy by zone (same two bars as on the map).
  cases_kpi           one panel per number, one bar per case: cost, storage built, unserved energy, oil, curtailment, ...
  cases_kpi.csv       the table behind it.
  investment_map_<nn>_<case>, congestion_map_<nn>_<case>   one map per case, the case name in the title
                      (congestion_map_<nn>_<case>_<S>: the scenario with the most unserved energy)
  congestion_map_event_<nn>_<case>                         the same for the cold-event period
  investment_map_all, congestion_map_all, congestion_map_event_all     the maps of all cases on one sheet
  by_case/<nn>_<case>/                                     all figures and decision_variables.xlsx of every case

How the series are built
  nuclear, gas, oil, other   primary output by fuel class; oil = oil units + the oil output of dual-fuel units
  renewables                 wind + solar + hydro used (the model has one renewable series per zone)
  battery, pumped storage    discharge (+) and charge (-); batteries = existing and new together
  unserved                   load shedding
  cold-event window          the hours in which the demand of a scenario differs from the first scenario
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Patch, Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from model.basic import plot_siting as ps  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
ZONES = list("ABCDEFGHIJK")
INK, INK2, MUTED, SURFACE = ps.INK, ps.INK2, ps.MUTED, ps.SURFACE
GRID, EVENT_FILL = "#e3e2de", "#ebeae6"

# categorical colours in a fixed order (stack order bottom -> top). The order was checked for colour-blind separation
# of neighbouring layers; do not reorder or recolour single entries.
SOURCES = [("nuclear", "Nuclear", "#257de0"), ("renewables", "Wind, solar, hydro", "#f47230"), ("gas", "Gas", "#00b894"),
           ("oil", "Oil", "#f2a600"), ("other", "Other thermal", "#ee7fac"), ("pumped", "Pumped storage", "#008a17"),
           ("battery", "Battery", "#6a4ce2"), ("unserved", "Unserved demand", "#ec4647")]
KEY = [k for k, _, _ in SOURCES]
LABEL = {k: lab for k, lab, _ in SOURCES}
COLOR = {k: c for k, _, c in SOURCES}
POWER_C, ENERGY_C, EXIST_C = "#257de0", "#f47230", "#b5b4ae"      # power bar, energy bar, existing batteries on the map
DUR_REF = 4.0                                  # the energy bar is drawn as MWh / DUR_REF: equal bar heights = a 4-hour battery
SCEN_C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]     # scenarios as lines (fixed order)
UNSERVED_C, FLEX_C = "#ec4647", "#f4a3a3"
MARKER_C = "#333F48"                           # zone markers, same as on the slides (slides/scripts/make_maps.py)
BAR_AT = {"J": (-75.55, 40.22), "B": (-77.3, 44.2), "K": (-71.95, 40.38)}                # bar position where the label position of plot_siting leaves too little room above


# ================================================================================================================
# data
# ================================================================================================================
def _read(run_dir, name):
    p = os.path.join(run_dir, name)
    return pd.read_csv(p, parse_dates=[0]) if os.path.exists(p) else None


def _scenarios(run_dir, meta):
    cfg = meta.get("config", {})
    if meta.get("scenarios"):
        scen = [(d["scenario"], float(d["probability"])) for d in meta["scenarios"]]
        return scen, {s: f"_{s}" for s, _ in scen}
    s = str(cfg.get("scenario", "S1"))                    # deterministic run: one scenario, old files without a suffix
    return [(s, 1.0)], {s: ""}


def _legacy_frames(run_dir, suffix, cls):
    """Dispatch and zonal unserved demand from the files written before model/basic/export.py existed."""
    zh = _read(run_dir, f"zone_hourly{suffix}.csv.gz"); gh = _read(run_dir, f"gen_hourly{suffix}.csv.gz")
    if zh is None or gh is None:
        raise FileNotFoundError(f"{run_dir}: neither data/dispatch_*.csv.gz nor zone_hourly{suffix}.csv.gz / gen_hourly{suffix}.csv.gz found")
    ts = pd.DatetimeIndex(zh.iloc[:, 0]); g = gh.iloc[:, 1:]
    oilcol = [c for c in g.columns if c.endswith("_oil")]
    prim = [c for c in g.columns if c not in oilcol]
    c_of = pd.Series({c: cls.get(c, "OTHER") for c in prim})
    d = pd.DataFrame(index=ts)
    d["nuclear"] = g[c_of.index[c_of == "NUC"]].sum(axis=1).values
    d["gas"] = g[c_of.index[c_of.isin(["GAS", "DUAL"])]].sum(axis=1).values
    d["oil"] = (g[c_of.index[c_of == "OIL"]].sum(axis=1) + g[oilcol].sum(axis=1)).values
    d["other"] = g[c_of.index[~c_of.isin(["NUC", "GAS", "DUAL", "OIL"])]].sum(axis=1).values
    d["renewables"] = zh[[f"{z}_re_used" for z in ZONES]].sum(axis=1).values
    d["curtailed"] = zh[[f"{z}_re_curtailed" for z in ZONES]].sum(axis=1).values
    net = zh[[f"{z}_bat_net" for z in ZONES]].sum(axis=1).values
    d["battery_discharge"] = np.maximum(net, 0.0); d["battery_charge"] = np.maximum(-net, 0.0)
    d["battery_soc"] = zh[[f"{z}_bat_soc" for z in ZONES]].sum(axis=1).values
    d["unserved"] = zh[[f"{z}_shed" for z in ZONES]].sum(axis=1).values
    d["demand"] = zh[[f"{z}_demand" for z in ZONES]].sum(axis=1).values
    d["flexible_reduced"] = 0.0
    # pumped storage was not written: it is what is left of the NYCA balance (line flows cancel in the sum over zones)
    rest = d.demand - d.unserved - (d.nuclear + d.gas + d.oil + d.other + d.renewables + net)
    rest = rest.where(rest.abs() > 1e-3, 0.0)
    d["pumped_discharge"] = np.maximum(rest, 0.0); d["pumped_charge"] = np.maximum(-rest, 0.0)
    u = zh[[f"{z}_shed" for z in ZONES]].copy(); u.columns = ZONES; u.index = ts
    dz = zh[[f"{z}_demand" for z in ZONES]].copy(); dz.columns = ZONES; dz.index = ts
    return d, u, dz


def load_run(run_dir):
    """Everything the figures need, from <run>/data/ (model/basic/export.py) or, for older folders, from the earlier files."""
    sit = pd.read_csv(os.path.join(run_dir, "siting.csv"))
    meta = {}
    if os.path.exists(os.path.join(run_dir, "run.json")):
        with open(os.path.join(run_dir, "run.json")) as fh:
            meta = json.load(fh)
    cfg = meta.get("config", {})
    data_dir = cfg.get("data_dir", "data_v4")
    data_dir = data_dir if os.path.isabs(data_dir) else os.path.join(ROOT, data_dir)
    scen, suffix = _scenarios(run_dir, meta)
    dd = os.path.join(run_dir, "data")
    standard = os.path.exists(os.path.join(dd, f"dispatch_{scen[0][0]}.csv.gz"))
    cls = None
    mix, unserved_z, demand_z = {}, {}, {}
    for s, _ in scen:
        if standard:
            d = pd.read_csv(os.path.join(dd, f"dispatch_{s}.csv.gz"), parse_dates=[0]).set_index("timestamp")
            z = pd.read_csv(os.path.join(dd, f"zones_{s}.csv.gz"), parse_dates=[0]).set_index("timestamp")
            u = z[[f"{k}_unserved" for k in ZONES]].copy(); u.columns = ZONES
            dz = z[[f"{k}_demand" for k in ZONES]].copy(); dz.columns = ZONES
        else:
            if cls is None:
                cls = pd.read_excel(os.path.join(data_dir, "GenData_v4.xlsx"), sheet_name="Generators").set_index("gen_id").fuel_class
            d, u, dz = _legacy_frames(run_dir, suffix[s], cls)
        m = d.copy()
        m["battery"] = d.battery_discharge; m["pumped"] = d.pumped_discharge
        m["battery_charge"] = -d.battery_charge; m["pumped_charge"] = -d.pumped_charge          # drawn below zero
        mix[s] = m; unserved_z[s] = u; demand_z[s] = dz
    # cold-event window: first to last hour in which the demand differs from the first scenario
    events = {}
    s0 = scen[0][0]
    for s, _ in scen[1:]:
        dif = (demand_z[s].values - demand_z[s0].values)
        dif = np.abs(dif).max(axis=1) > 0.05
        if dif.any():
            idx = np.flatnonzero(dif); events[s] = (mix[s].index[idx[0]], mix[s].index[idx[-1]])
    # investment table
    if standard:
        inv = pd.read_csv(os.path.join(dd, "investment.csv"))
    else:
        inv = sit[["zone", "built", "power_mw", "energy_mwh", "duration_h", "existing_battery_mw"]].copy()
        ex = pd.read_excel(os.path.join(data_dir, "ESSData_v4.xlsx"), sheet_name="Existing")
        inv["existing_battery_mwh"] = inv.zone.map(ex[ex.type == "battery"].set_index("zone").energy_mwh).fillna(0.0)
    kpi = pd.read_csv(os.path.join(dd, "kpi.csv")) if standard else _legacy_kpi(scen, mix, inv)
    hs = 8760.0 / len(mix[s0])
    return dict(sit=sit, inv=inv, meta=meta, cfg=cfg, scenarios=scen, mix=mix, unserved_z=unserved_z, demand_z=demand_z, events=events,
                kpi=kpi, hours_scale=hs, run_dir=run_dir, standard=standard)


def _legacy_kpi(scen, mix, inv):
    """The main numbers for folders without data/kpi.csv."""
    rows = []
    cap = float(inv.energy_mwh.sum() + inv.existing_battery_mwh.sum())
    for s, prob in scen:
        d = mix[s]; hs = 8760.0 / len(d)
        rows.append(dict(scenario=s, probability=prob, unserved_mwh=d.unserved.sum() * hs, unserved_hours=int((d.unserved > 1e-3).sum()),
                         peak_unserved_mw=float(d.unserved.max()), flexible_reduced_mwh=d.flexible_reduced.sum() * hs,
                         oil_gwh=d.oil.sum() * hs / 1e3, curtailed_gwh=d.curtailed.sum() * hs / 1e3,
                         battery_discharge_gwh=d.battery.sum() * hs / 1e3, battery_discharge_hours=int((d.battery > 1.0).sum()),
                         battery_full_cycles=d.battery.sum() * hs / cap if cap > 0 else 0.0,
                         winter_peak_demand_mw=float(d.demand[np.isin(d.index.month, (12, 1, 2))].max()) if np.isin(d.index.month, (12, 1, 2)).any() else np.nan))
    k = pd.DataFrame(rows)
    e = {c: float((k.probability * k[c]).sum()) for c in k.columns if c not in ("scenario", "probability")}
    e.update(scenario="expected", probability=1.0, peak_unserved_mw=float(k.peak_unserved_mw.max()), winter_peak_demand_mw=float(k.winter_peak_demand_mw.max()))
    return pd.concat([k, pd.DataFrame([e])], ignore_index=True)


# ================================================================================================================
# 1. investment on the zone map: power and energy as two bars per zone
# ================================================================================================================
def _storage_map(ax, pw, en, top, pcol=None, ecol=None, scale=True):
    """One zone map with two bars per zone (power, energy as MWh / DUR_REF) on the axes ax. pw, en = Series by zone;
    top = MW at full bar height. A zone without storage shows its marker only."""
    pcol, ecol = pcol or POWER_C, ecol or ENERGY_C
    dur = (en / pw.where(pw > 0.5)).fillna(0.0)
    built = float(pw.sum()) > 0.5
    H, W, GAP = 0.95, 0.15, 0.035
    ps._geo_zones(ax)
    for z, ((lon, lat), side) in ps.GEO_LABEL.items():
        lon, lat = BAR_AT.get(z, (lon, lat))
        x, y = lon * ps.KX, lat
        ax0, ay0 = ps.GEO_ANCHOR[z]
        if np.hypot(lon - ax0, lat - ay0) > 0.15:          # small zone: bars in empty space, leader line to the zone
            ax.plot([ax0 * ps.KX, x], [ay0, y], color=MUTED, lw=0.7, zorder=4)
            ax.scatter([ax0 * ps.KX], [ay0], s=6, color=MUTED, zorder=4)
        if pw[z] > 0.5:                                    # a zone without new storage: marker only
            ax.plot([x - W - GAP * 1.6, x + W + GAP * 1.6], [y, y], color=INK2, lw=0.8, zorder=6)
            tops = []
            for x0, new, col in ((x - W - GAP / 2, pw[z], pcol), (x + GAP / 2, en[z] / DUR_REF, ecol)):
                hn = H * new / top
                ax.add_patch(Rectangle((x0, y), W, hn, fc=col, ec=SURFACE, lw=0.8, zorder=6))
                tops.append(hn)
            txt = f"{pw[z]:,.0f} MW | {en[z]:,.0f} MWh\n{dur[z]:.1f} h"
            ax.text(x, y + max(tops) + 0.05, txt, fontsize=7.6, color=INK, ha="center", va="bottom", zorder=10, fontweight="bold", linespacing=1.25,
                    bbox=dict(boxstyle="round,pad=0.12", fc=SURFACE, ec="none", alpha=0.85))
        # zone marker as on the project slides: dark circle with the zone letter
        ax.add_patch(Circle((x, y - 0.19), 0.135, fc=MARKER_C, ec="white", lw=1.0, zorder=8))
        ax.text(x, y - 0.195, z, fontsize=10, color="white", fontweight="bold", ha="center", va="center", zorder=9)
    ax.set_xlim(-80.0 * ps.KX, -71.2 * ps.KX); ax.set_ylim(39.75, 46.05)
    ax.set_aspect("equal"); ax.axis("off")
    # scale: two reference bars of equal height
    mag = 10 ** np.floor(np.log10(top)); ref = mag * (5 if top / mag >= 5 else (2 if top / mag >= 2 else 1))
    x0, y0 = -79.7 * ps.KX, 44.95
    if built and scale:
        ax.plot([x0 - GAP * 1.6, x0 + 2 * W + GAP * 2.6], [y0, y0], color=INK2, lw=0.8)
        ax.add_patch(Rectangle((x0, y0), W, H * ref / top, fc=pcol, ec=SURFACE, lw=0.8))
        ax.add_patch(Rectangle((x0 + W + GAP, y0), W, H * ref / top, fc=ecol, ec=SURFACE, lw=0.8))
        ax.text(x0 + 2 * W + GAP * 3.5, y0 + H * ref / top / 2, f"{ref:,.0f} MW\n{ref * DUR_REF:,.0f} MWh", fontsize=7.5, color=INK2, va="center", linespacing=1.3)
        ax.text(x0 - GAP * 1.6, y0 - 0.08, f"scale: bars of equal height\n= a {DUR_REF:g}-hour battery", fontsize=7, color=MUTED, va="top", linespacing=1.3)


def plot_investment_map(R, out, label=None, name="investment_map", top=None):
    """Only the NEW storage decided by the model is drawn (existing batteries are small against it and are inputs, not results).
    A zone without new storage shows its marker only. label = case name for the title (case sets); name = file name;
    top = MW at full bar height, to give several maps the same scale (default: the largest bar of this run)."""
    inv = R["inv"].set_index("zone").reindex(ZONES).fillna(0.0)
    pw, en = inv.power_mw, inv.energy_mwh
    # one height scale for both bars: energy is drawn as MWh / DUR_REF, so two bars of equal height mean a DUR_REF-hour battery
    built = float(pw.sum()) > 0.5
    top = top or max(float(pw.max()), float((en / DUR_REF).max()), 1e-9)
    fig, ax = plt.subplots(figsize=(11.8, 8.6), facecolor=SURFACE)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.88, bottom=0.07)
    _storage_map(ax, pw, en, top)
    p, e = float(pw.sum()), float(en.sum())
    fig.suptitle((f"{label}   |   new storage by NYISO zone" if label else f"New storage by NYISO zone: power and energy   {R['cfg'].get('scenario', '')}"), x=0.015, y=0.965, ha="left", fontsize=13, color=INK, fontweight="bold")
    fig.text(0.015, 0.918, (f"{p:,.0f} MW / {e:,.0f} MWh, average duration {e / p:.1f} h, in {int((pw > 0.5).sum())} zone(s)" if built else "No new storage is built."),
             fontsize=9.5, color=INK2, ha="left")
    if built:
        fig.legend(handles=[Patch(fc=POWER_C, ec=SURFACE, label="New storage power, MW (left bar)"), Patch(fc=ENERGY_C, ec=SURFACE, label="New storage energy, MWh (right bar)")],
                   loc="lower left", bbox_to_anchor=(0.015, 0.0), ncol=2, frameon=False, fontsize=8.5)
    fig.text(0.99, 0.02, "Zone outlines are approximate (county based).", fontsize=7, color=MUTED, ha="right")
    names = "   ".join(f"{z} {ps.ZONE_NAME[z]}" for z in ZONES)
    fig.text(0.015, 0.045, names, fontsize=7.4, color=INK2, ha="left")
    return _save(fig, out, name)


# ================================================================================================================
# 1a. new storage of the model next to the storage projects developers have proposed
# ================================================================================================================
PLANNED_C = "#9a9993"                                      # reference series (not a model result): neutral grey
PLANNED_P, PLANNED_E = "#6b6a65", "#b5b4ae"              # proposed projects on the map: power dark grey, energy light grey


def planned_projects():
    """Storage projects of the NYISO interconnection queue by zone: MW, MWh, number (2026 Gold Book Table IV-1a; proposed
    in-service dates 2025 to 2029). The two STRP-selected projects are left out: the model has them as existing storage."""
    path = os.path.join(ROOT, "data_raw", "data_v3", "csv", "ESSData_v3__ESS_planned.csv")
    if not os.path.exists(path):
        return None
    q = pd.read_csv(path)
    q = q[q.strp_selected != 1]
    g = q.groupby("zone").agg(projects=("name", "count"), power_mw=("power_mw", "sum"), energy_mwh=("energy_mwh", "sum"))
    return g.reindex(ZONES).fillna(0.0)


def plot_investment_vs_planned(R, out, label=None, name="investment_vs_planned", tops=None):
    """Bars by zone: new storage decided by the model next to the proposed projects, in MW and in MWh."""
    q = planned_projects()
    if q is None:
        return None
    inv = R["inv"].set_index("zone").reindex(ZONES).fillna(0.0)
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 4.9), facecolor=SURFACE)
    fig.subplots_adjust(left=0.055, right=0.985, top=0.78, bottom=0.17, wspace=0.16)
    x = np.arange(len(ZONES))
    for k, (a, col, unit, color) in enumerate(zip(axes, ("power_mw", "energy_mwh"), ("MW", "MWh"), (POWER_C, ENERGY_C))):
        m, p = inv[col].values.astype(float), q[col].values.astype(float)
        top = (tops[k] if tops else None) or max(m.max(), p.max(), 1e-9)
        a.bar(x - 0.2, m, width=0.38, color=color, edgecolor=SURFACE, linewidth=0.6, zorder=2)
        a.bar(x + 0.2, p, width=0.38, color=PLANNED_C, edgecolor=SURFACE, linewidth=0.6, zorder=2)
        for xx, v in list(zip(x - 0.2, m)) + list(zip(x + 0.2, p)):
            if v >= 0.5:
                a.text(xx, v + 0.015 * top, f"{v:,.0f}", fontsize=7.4, color=INK, ha="center", va="bottom")
        _axes_style(a, unit); a.set_ylim(0, top * 1.14)
        a.set_xticks(x); a.set_xticklabels(ZONES, fontsize=9.5, color=INK, fontweight="bold")
        a.set_title(("Power" if k == 0 else "Energy") + f":  model {m.sum():,.0f} {unit}   |   proposed projects {p.sum():,.0f} {unit}", loc="left", fontsize=10, color=INK, pad=8)
        a.legend(handles=[Patch(fc=color, ec=SURFACE, label="New storage in the model"), Patch(fc=PLANNED_C, ec=SURFACE, label="Proposed projects (interconnection queue)")],
                 loc="upper left", frameon=False, fontsize=8.2)
    fig.suptitle((f"{label}   |   new" if label else "New") + " storage of the model next to the projects developers have proposed", x=0.012, y=0.96, ha="left",
                 fontsize=13, color=INK, fontweight="bold")
    fig.text(0.012, 0.035, f"Proposed projects: {int(q.projects.sum())} storage projects of the NYISO interconnection queue with proposed in-service dates 2025 to 2029 "
             "(2026 Gold Book Table IV-1a); not all will be built. The two STRP-selected projects (115 MW, zone J) are not included: the model has them as existing storage.",
             fontsize=7.6, color=MUTED, ha="left", wrap=True)
    return _save(fig, out, name)


def plot_investment_map_vs_planned(R, out, label=None, name="investment_map_vs_planned", top=None):
    """Two maps side by side with one scale: new storage decided by the model, and the proposed projects of the queue."""
    q = planned_projects()
    if q is None:
        return None
    inv = R["inv"].set_index("zone").reindex(ZONES).fillna(0.0)
    top = top or max(float(inv.power_mw.max()), float((inv.energy_mwh / DUR_REF).max()), float(q.power_mw.max()), float((q.energy_mwh / DUR_REF).max()), 1e-9)
    fig, axes = plt.subplots(1, 2, figsize=(21.5, 8.6), facecolor=SURFACE)
    fig.subplots_adjust(left=0.005, right=0.995, top=0.86, bottom=0.07, wspace=0.0)
    for a, (pw, en, head) in zip(axes, ((inv.power_mw, inv.energy_mwh, "New storage in the model"), (q.power_mw, q.energy_mwh, f"Proposed projects (interconnection queue, {int(q.projects.sum())} projects)"))):
        _storage_map(a, pw, en, top, scale=a is axes[0], **({} if a is axes[0] else dict(pcol=PLANNED_P, ecol=PLANNED_E)))
        p, e = float(pw.sum()), float(en.sum())
        a.set_title(head + (f":  {p:,.0f} MW / {e:,.0f} MWh, average {e / p:.1f} h, in {int((pw > 0.5).sum())} zone(s)" if p > 0.5 else ":  none"),
                    loc="left", fontsize=11, color=INK, fontweight="bold", pad=4, x=0.03)
    fig.suptitle((f"{label}   |   new" if label else "New") + " storage of the model next to the projects developers have proposed", x=0.012, y=0.965, ha="left",
                 fontsize=13.5, color=INK, fontweight="bold")
    fig.legend(handles=[Patch(fc=POWER_C, ec=SURFACE, label="Model: power, MW (left bar)"), Patch(fc=ENERGY_C, ec=SURFACE, label="Model: energy, MWh (right bar)"),
                        Patch(fc=PLANNED_P, ec=SURFACE, label="Proposed: power, MW (left bar)"), Patch(fc=PLANNED_E, ec=SURFACE, label="Proposed: energy, MWh (right bar)")],
               loc="lower left", bbox_to_anchor=(0.012, 0.022), ncol=4, frameon=False, fontsize=8.5)
    fig.text(0.012, 0.01, "Both maps have the same scale. Proposed projects: NYISO interconnection queue, proposed in-service dates 2025 to 2029 (2026 Gold Book Table IV-1a); "
             "not all will be built. The two STRP-selected projects (115 MW, zone J) are not included.", fontsize=7.6, color=MUTED, ha="left")
    return _save(fig, out, name)


# ================================================================================================================
# 1b. transmission: how full every link is, and how often it is at its limit
# ================================================================================================================
# marker positions as on the project slides (slides/scripts/make_maps.py); H, I, J sit beside their zone with a leader line
TX_NODE = {"A": (-78.75, 42.62), "B": (-77.84, 42.72), "C": (-76.45, 42.72), "D": (-74.0, 44.58), "E": (-75.15, 43.5), "F": (-73.85, 43.22),
           "G": (-74.4, 41.62), "H": (-73.25, 41.4), "I": (-73.42, 41.08), "J": (-74.3, 40.45), "K": (-72.95, 40.84)}
TX_ANCHOR = {"H": (-73.72, 41.26), "I": (-73.8, 40.99), "J": (-73.95, 40.68)}
TRACK_C, FREE_C = "#d3d2cc", "#7f8b99"                  # empty part of a link; fill of a link that is never at its limit
CONG_RAMP = ["#f6c49a", "#f08a3c", "#d9481f", "#9c1c14"]   # share of hours at the limit: light -> dark


def event_window(R):
    """(start, end) covering the cold-event windows of all scenarios, or None. The same hours are used for every scenario."""
    if not R["events"]:
        return None
    return min(w[0] for w in R["events"].values()), max(w[1] for w in R["events"].values())


def line_stats(R, window=None):
    """Per line: limits, average loading and share of hours at >= 95 % of the limit, per scenario and in expectation.
    window = (start, end) restricts the hours (e.g. event_window(R)); None = the whole horizon."""
    cfg = R["cfg"]; run_dir = R["run_dir"]
    data_dir = cfg.get("data_dir", "data_v4"); data_dir = data_dir if os.path.isabs(data_dir) else os.path.join(ROOT, data_dir)
    net = pd.read_excel(os.path.join(data_dir, "NetData_v4.xlsx"), sheet_name="Lines").set_index("line_id")
    winter = tuple(cfg.get("winter_capability_months") or (11, 12, 1, 2, 3, 4))
    _, suffix = _scenarios(run_dir, R["meta"])
    rows = []
    for s, prob in R["scenarios"]:
        fl = _read(run_dir, f"line_flow{suffix[s]}.csv.gz")
        if fl is None:
            raise FileNotFoundError(f"{run_dir}: line_flow{suffix[s]}.csv.gz not found")
        if window is not None:
            fl = fl[(fl.iloc[:, 0] >= window[0]) & (fl.iloc[:, 0] <= window[1])]
        ts = pd.DatetimeIndex(fl.iloc[:, 0]); w = np.isin(ts.month, winter)
        for lid in fl.columns[1:]:
            f = fl[lid].values; n = net.loc[lid]
            fwd = np.where(w, n.limit_fwd_winter_mw, n.limit_fwd_mw); rev = np.where(w, n.limit_rev_winter_mw, n.limit_rev_mw)
            u = np.where(f >= 0, f / fwd, -f / rev)
            rows.append(dict(scenario=s, probability=prob, line_id=lid, name=n["name"], from_zone=n.from_zone, to_zone=n.to_zone,
                             limit_fwd_mw=float(fwd.max()), limit_rev_mw=float(rev.max()),
                             mean_flow_mw=float(f.mean()), mean_loading=float(u.mean()), max_loading=float(u.max()),
                             share_at_limit=float((u >= 0.95).mean()), share_at_limit_fwd=float(((u >= 0.95) & (f >= 0)).mean()),
                             share_at_limit_rev=float(((u >= 0.95) & (f < 0)).mean())))
    d = pd.DataFrame(rows)
    num = ["mean_flow_mw", "mean_loading", "share_at_limit", "share_at_limit_fwd", "share_at_limit_rev"]
    e = d.groupby("line_id", sort=False).apply(lambda g: pd.Series({c: float((g.probability * g[c]).sum() / g.probability.sum()) for c in num}
                                                                    | {"max_loading": float(g.max_loading.max())})).reset_index()
    first = d.drop_duplicates("line_id").set_index("line_id")
    for c in ("name", "from_zone", "to_zone", "limit_fwd_mw", "limit_rev_mw"):
        e[c] = e.line_id.map(first[c])
    e.insert(0, "scenario", "expected"); e["probability"] = 1.0
    return pd.concat([d, e], ignore_index=True)


def _cong_color(share):
    if share < 0.005:
        return FREE_C
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("cong", CONG_RAMP)(min(share, 1.0))


def plot_congestion_map(R, out, scenario="expected", label=None, name=None, period="year"):
    """Links as pipes: width ~ limit, filled share = average loading (from the exporting end), colour = hours at the limit."""
    win = event_window(R) if period == "event" else None
    if period == "event" and win is None:
        return None                                        # no cold event in this run
    st = line_stats(R, win)
    os.makedirs(out, exist_ok=True)
    st.round(4).to_csv(os.path.join(out, "line_congestion.csv" if period == "year" else "line_congestion_event.csv"), index=False)
    t = st[st.scenario == scenario].reset_index(drop=True)
    if not len(t):
        raise ValueError(f"scenario {scenario} not in the run; choose 'expected' or one of {[s for s, _ in R['scenarios']]}")
    P = {z: (lon * ps.KX, lat) for z, (lon, lat) in TX_NODE.items()}
    fig = plt.figure(figsize=(15.5, 7.6), facecolor=SURFACE)
    ax = fig.add_axes([0.005, 0.07, 0.6, 0.8]); ab = fig.add_axes([0.71, 0.12, 0.2, 0.7])
    lim_max = float(max(t.limit_fwd_mw.max(), t.limit_rev_mw.max()))
    pair_count = {}
    for _, l in t.iterrows():
        key = tuple(sorted((l.from_zone, l.to_zone))); pair_count[key] = pair_count.get(key, 0) + 1

    def draw(a_, r, k_lw, min_len, fs, side=0.085, skip=()):
        """The links and the zone markers on axes a_. r = marker radius, min_len = shortest link that gets its number."""
        ps._geo_zones(a_)
        for z, (lon, lat) in TX_ANCHOR.items():                  # leader from the offset marker to the small zone
            a_.plot([lon * ps.KX, P[z][0]], [lat, P[z][1]], color=MUTED, lw=0.7, zorder=4)
            a_.scatter([lon * ps.KX], [lat], s=7, color=MUTED, zorder=4)
        seen = {}
        for _, l in t.iterrows():
            e0, e1 = (l.from_zone, l.to_zone) if l.mean_flow_mw >= 0 else (l.to_zone, l.from_zone)     # e0 exports to e1 on average
            (x0, y0), (x1, y1) = P[e0], P[e1]
            d = np.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / d, (y1 - y0) / d
            x0, y0, x1, y1 = x0 + ux * r, y0 + uy * r, x1 - ux * r, y1 - uy * r                    # start and end at the marker's edge
            key = tuple(sorted((l.from_zone, l.to_zone))); off = 0
            if pair_count[key] > 1:                              # two links between the same zones: side by side
                k = seen.get(key, 0); seen[key] = k + 1
                (xa, ya), (xb, yb) = P[key[0]], P[key[1]]
                n = np.hypot(xb - xa, yb - ya); off = 1 if k == 0 else -1
                ox, oy = -(yb - ya) / n * side * off, (xb - xa) / n * side * off
                x0, y0, x1, y1 = x0 + ox, y0 + oy, x1 + ox, y1 + oy
            lw = k_lw * (3.0 + 10.0 * max(l.limit_fwd_mw, l.limit_rev_mw) / lim_max)
            fill = float(np.clip(l.mean_loading, 0.0, 1.0))
            a_.plot([x0, x1], [y0, y1], color=TRACK_C, lw=lw, solid_capstyle="butt", zorder=5)
            a_.plot([x0, x0 + fill * (x1 - x0)], [y0, y0 + fill * (y1 - y0)], color=_cong_color(l.share_at_limit), lw=lw, solid_capstyle="butt", zorder=6)
            if d >= min_len and not (l.from_zone in skip and l.to_zone in skip):
                nx, ny = -uy, ux
                if off:                                          # number on the outer side of its own link
                    (xa, ya), (xb, yb) = P[key[0]], P[key[1]]; n = np.hypot(xb - xa, yb - ya)
                    nx, ny = -(yb - ya) / n * off, (xb - xa) / n * off
                elif ny < 0 or (abs(ny) < 0.3 and nx < 0):
                    nx, ny = -nx, -ny
                gap = (lw / 2) / 72 * 0.125 + 0.07 * (r / 0.135)
                a_.text((x0 + x1) / 2 + nx * gap * 1.6, (y0 + y1) / 2 + ny * gap * 1.6, f"{100 * l.mean_loading:.0f}%", fontsize=fs, color=INK,
                        fontweight="bold", ha="center", va="center", zorder=9, clip_on=True, bbox=dict(boxstyle="round,pad=0.12", fc=SURFACE, ec="none", alpha=0.88))
        for z, (x, y) in P.items():
            a_.add_patch(Circle((x, y), r, fc=MARKER_C, ec="white", lw=1.0, zorder=8))
            a_.text(x, y - 0.04 * r, z, fontsize=10, color="white", fontweight="bold", ha="center", va="center", zorder=9, clip_on=True)
        a_.set_aspect("equal")

    draw(ax, 0.135, 1.0, 0.6, 8.5, skip=tuple("GHIJK"))       # the downstate numbers are in the enlarged view
    ax.set_xlim(-80.0 * ps.KX, -71.6 * ps.KX); ax.set_ylim(40.05, 45.2); ax.axis("off")
    # enlarged view of the downstate zones, in the empty corner of the map
    zx = (-74.75 * ps.KX, -72.55 * ps.KX); zy = (40.2, 41.95)
    az = fig.add_axes([0.012, 0.085, 0.205, 0.305])
    draw(az, 0.075, 1.25, 0.0, 8.0, side=0.05)
    az.set_xlim(*zx); az.set_ylim(*zy); az.set_xticks([]); az.set_yticks([]); az.set_facecolor(SURFACE)
    for sp in az.spines.values():
        sp.set_color(MUTED); sp.set_linewidth(0.9)
    az.set_title("Downstate, enlarged", loc="left", fontsize=8.5, color=INK2, pad=4)
    ax.add_patch(Rectangle((zx[0], zy[0]), zx[1] - zx[0], zy[1] - zy[0], fc="none", ec=MUTED, lw=0.9, ls=(0, (3, 2)), zorder=7))
    # chart: every link, share of hours at the limit
    y = np.arange(len(t))[::-1]
    ab.barh(y, 100 * t.share_at_limit, height=0.62, color=[_cong_color(v) for v in t.share_at_limit], edgecolor=SURFACE, linewidth=0.6, zorder=2)
    for yy, (_, l) in zip(y, t.iterrows()):
        ab.text(100 * l.share_at_limit + 2, yy, f"{100 * l.share_at_limit:.0f}%" if l.share_at_limit >= 0.005 else "never", fontsize=8, color=INK, va="center")
        ab.text(132, yy, f"{100 * l.mean_loading:.0f}%", fontsize=8, color=INK2, va="center", ha="right", clip_on=False)
    _axes_style(ab); ab.grid(axis="y", lw=0); ab.grid(axis="x", color=GRID, lw=0.6)
    ab.set_xlim(0, 100); ab.set_ylim(-0.6, len(t) - 0.4); ab.set_xticks([0, 25, 50, 75, 100])
    lab = []
    for _, l in t.iterrows():
        a, b = (l.from_zone, l.to_zone) if l.mean_flow_mw >= 0 else (l.to_zone, l.from_zone)
        lab.append(f"{l['name'] if len(str(l['name'])) <= 24 else str(l['name'])[:22] + '…'}   {a} → {b}   {max(l.limit_fwd_mw, l.limit_rev_mw):,.0f} MW")
    ab.set_yticks(y); ab.set_yticklabels(lab, fontsize=8, color=INK)
    ab.set_xlabel("% of hours at ≥ 95% of the limit", fontsize=8.5, color=INK2)
    ab.set_title("Hours at the limit", loc="left", fontsize=10, color=INK, pad=8)
    ab.text(132, len(t) - 0.35, "average\nloading", fontsize=7.6, color=MUTED, ha="right", va="bottom", linespacing=1.1, clip_on=False)
    idx = R["mix"][R["scenarios"][0][0]].index
    if win is None:
        span = f"whole year, {len(idx):,} hours" if len(idx) >= 8700 else f"all {len(idx):,} hours"
    else:
        span = f"cold-event period {win[0]:%b %d} to {win[1]:%b %d}, {int(((idx >= win[0]) & (idx <= win[1])).sum()):,} hours"
    which = (f"mean of the scenarios (probability-weighted), {span}" if scenario == "expected" else f"scenario {scenario}, {span}")
    fig.suptitle((f"{label}   |   transmission: {which}" if label else f"Transmission between the zones   {which}"), x=0.012, y=0.965, ha="left", fontsize=13, color=INK, fontweight="bold")
    inv = R["inv"]; p = float(inv.power_mw.sum())
    fig.text(0.012, 0.915, "Width of a link = its limit. Filled part and number = average loading, filled from the exporting zone. Colour = share of hours at the limit."
             + (f"   New storage {p:,.0f} MW." if p > 0 else "   No new storage."), fontsize=9, color=INK2, ha="left")
    h = [Patch(fc=TRACK_C, ec="none", label="Unused part of the limit"), Patch(fc=FREE_C, ec="none", label="Used, never at the limit")] \
        + [Patch(fc=_cong_color(v), ec="none", label=f"At the limit {int(v * 100)}% of hours") for v in (0.1, 0.4, 0.7, 1.0)]
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.012, 0.01), ncol=6, frameon=False, fontsize=8.2, columnspacing=1.3, handlelength=1.6)
    base_name = "congestion_map" if period == "year" else "congestion_map_event"
    return _save(fig, out, name or (base_name if scenario == "expected" else f"{base_name}_{scenario}"))


# ================================================================================================================
# 2. operation
# ================================================================================================================
def _stack(ax, m, scale=1e3, step=False):
    """Stacked supply (positive) and storage charging (negative), in GW. m: frame with the SOURCES columns."""
    if step and len(m) > 1:                              # step="post" does not draw the last interval: repeat the last row
        m = pd.concat([m, m.iloc[[-1]].set_axis([m.index[-1] + (m.index[-1] - m.index[-2])])])
    x = m.index
    pos = [m[k].values / scale for k in KEY]
    ax.stackplot(x, *pos, colors=[COLOR[k] for k in KEY], edgecolor=SURFACE, linewidth=0.25, step="post" if step else None, zorder=2)
    neg = [m["pumped_charge"].values / scale, m["battery_charge"].values / scale]
    ax.stackplot(x, *neg, colors=[COLOR["pumped"], COLOR["battery"]], alpha=0.55, edgecolor=SURFACE, linewidth=0.25,
                 step="post" if step else None, zorder=2)
    ax.plot(x, m["demand"].values / scale, color=INK, lw=1.1, zorder=4, drawstyle="steps-post" if step else "default")
    ax.axhline(0, color=INK2, lw=0.6, zorder=3)


def _axes_style(ax, ylabel=None):
    ax.set_facecolor(SURFACE)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8, length=3, color=GRID)
    ax.grid(axis="y", color=GRID, lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=8.5, color=INK2)


def _mark_event(ax, win, label=None, y=0.985):
    ax.axvspan(win[0], win[1], color=EVENT_FILL, zorder=0.5, lw=0)
    if label:
        ax.text(win[0] + (win[1] - win[0]) / 2, y, label, transform=ax.get_xaxis_transform(), fontsize=7.5, color=INK2,
                ha="center", va="top", zorder=5)


def _legend(fig, loc, anchor, ncol=5, extra=()):
    h = [Patch(fc=COLOR[k], ec=SURFACE, label=LABEL[k]) for k in KEY]
    h += [Patch(fc=COLOR["battery"], alpha=0.55, ec=SURFACE, label="Battery charging"), Patch(fc=COLOR["pumped"], alpha=0.55, ec=SURFACE, label="Pumping"),
          Line2D([0], [0], color=INK, lw=1.2, label="Demand"), Patch(fc=EVENT_FILL, ec="none", label="Cold-event window")]
    fig.legend(handles=h + list(extra), loc=loc, bbox_to_anchor=anchor, ncol=ncol, frameon=False, fontsize=8, columnspacing=1.4, handlelength=1.4)


def plot_operation_year(R, out, scenario=None):
    scen = [s for s, _ in R["scenarios"]]
    s_top = scenario or scen[0]
    m = R["mix"][s_top]
    daily = m.resample("D").mean()
    n = len(scen)
    fig = plt.figure(figsize=(15.5, 4.3 + 1.25 * n), facecolor=SURFACE)
    gs = fig.add_gridspec(n + 1, 1, height_ratios=[3.3] + [1.0] * n, hspace=0.3, left=0.055, right=0.985, top=0.9, bottom=0.115)
    ax = fig.add_subplot(gs[0])
    _stack(ax, daily, step=True)
    for s, win in R["events"].items():
        _mark_event(ax, win)
    if R["events"]:
        w0 = min(w[0] for w in R["events"].values()); w1 = max(w[1] for w in R["events"].values())
        ax.text(w0 + (w1 - w0) / 2, 0.985, "cold-event\nwindows", transform=ax.get_xaxis_transform(), fontsize=7.5, color=INK2, ha="center", va="top")
    _axes_style(ax, "GW, daily mean")
    ax.set_xlim(m.index[0], m.index[-1]); ax.tick_params(labelbottom=False)
    ax.set_title(f"Generation mix over the year, scenario {s_top}", loc="left", fontsize=10.5, color=INK, pad=5)
    bmax = max(max(R["mix"][s].battery.max(), -R["mix"][s].battery_charge.min()) for s in scen) / 1e3
    for k, s in enumerate(scen):
        a = fig.add_subplot(gs[k + 1], sharex=ax)
        mm = R["mix"][s]
        a.fill_between(mm.index, 0, mm.battery.values / 1e3, step="post", color=COLOR["battery"], lw=0, zorder=2)
        a.fill_between(mm.index, 0, mm.battery_charge.values / 1e3, step="post", color=COLOR["battery"], alpha=0.5, lw=0, zorder=2)
        a.axhline(0, color=INK2, lw=0.5, zorder=3)
        if s in R["events"]:
            _mark_event(a, R["events"][s])
        _axes_style(a)
        a.set_ylim(-bmax * 1.08, bmax * 1.08)
        gwh = mm.battery.sum() / 1e3; hrs = int((mm.battery > 1.0).sum())
        prob = dict(R["scenarios"])[s]
        a.text(0.004, 1.03, f"{s}", transform=a.transAxes, fontsize=9, color=INK, fontweight="bold", va="bottom")
        a.text(0.03, 1.03, f"p = {prob:.2f}   discharge {gwh:,.0f} GWh in {hrs:,} h   peak {mm.battery.max():,.0f} MW"
               + (f"   unserved {mm.unserved.sum():,.0f} MWh" if mm.unserved.sum() > 0.5 else ""),
               transform=a.transAxes, fontsize=8, color=INK2, va="bottom")
        if k < n - 1:
            a.tick_params(labelbottom=False)
        if k == n // 2:
            a.set_ylabel("Battery, GW\n(+ discharge, − charge)", fontsize=8.5, color=INK2)
    if (m.index[-1] - m.index[0]).days > 90:
        a.xaxis.set_major_locator(mdates.MonthLocator()); a.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    else:
        a.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, (m.index[-1] - m.index[0]).days // 12))); a.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    fig.suptitle("Operation of the year: generation mix and battery use in every hour", x=0.055, y=0.975, ha="left", fontsize=13, color=INK, fontweight="bold")
    _legend(fig, "lower left", (0.05, 0.005), ncol=6)
    return _save(fig, out, "operation_year")


def _winter_window(R, winter=None):
    if winter:
        return pd.Timestamp(winter[0]), pd.Timestamp(winter[1])
    idx = R["mix"][R["scenarios"][0][0]].index
    if R["events"]:
        w0 = min(w[0] for w in R["events"].values()) - pd.Timedelta(days=6); w1 = max(w[1] for w in R["events"].values()) + pd.Timedelta(days=5)
    else:
        w0, w1 = pd.Timestamp(idx[0].year, 1, 15), pd.Timestamp(idx[0].year, 2, 15)
    return max(w0.normalize(), idx[0]), min(w1.normalize(), idx[-1])


def plot_operation_winter(R, out, winter=None):
    scen = [s for s, _ in R["scenarios"]]
    w0, w1 = _winter_window(R, winter)
    n = len(scen)
    fig, axes = plt.subplots(n, 1, figsize=(15.5, 2.55 * n + 1.5), facecolor=SURFACE, sharex=True, sharey=True, squeeze=False)
    fig.subplots_adjust(left=0.055, right=0.985, top=1 - 0.95 / (2.55 * n + 1.5), bottom=1.05 / (2.55 * n + 1.5), hspace=0.13)
    for a, s in zip(axes[:, 0], scen):
        m = R["mix"][s].loc[w0:w1]
        _stack(a, m, step=True)
        if s in R["events"]:
            _mark_event(a, R["events"][s], "cold event")
        _axes_style(a, "GW")
        prob = dict(R["scenarios"])[s]
        peak = m.demand.max()
        txt = f"p = {prob:.2f}   peak demand {peak / 1e3:,.1f} GW   oil {m.oil.sum() / 1e3:,.0f} GWh   battery discharge {m.battery.sum() / 1e3:,.1f} GWh"
        txt += f"   unserved {m.unserved.sum():,.0f} MWh" if m.unserved.sum() > 0.5 else "   no unserved demand"
        a.text(0.004, 1.02, s, transform=a.transAxes, fontsize=9.5, color=INK, fontweight="bold", va="bottom")
        a.text(0.03, 1.02, txt, transform=a.transAxes, fontsize=8, color=INK2, va="bottom")
    a.set_xlim(w0, w1)
    a.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, int((w1 - w0).days / 14)))); a.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    fig.suptitle("Winter weeks, hour by hour: how the mix changes in a cold event", x=0.055, y=1 - 0.2 / (2.55 * n + 1.5), ha="left",
                 fontsize=13, color=INK, fontweight="bold")
    _legend(fig, "lower left", (0.05, 0.004), ncol=6)
    return _save(fig, out, "operation_winter")


def event_table(R):
    """GWh by source: year and event window, per scenario; and the change against the first scenario in the same hours."""
    s0 = R["scenarios"][0][0]
    rows = []
    cols = KEY + ["battery_charge", "pumped_charge", "curtailed", "demand"]
    for s, prob in R["scenarios"]:
        m = R["mix"][s]
        rows.append(dict(scenario=s, probability=prob, period="horizon", hours=len(m), **{c: m[c].sum() / 1e3 for c in cols}))
        if s in R["events"]:
            w = R["events"][s]; a = m.loc[w[0]:w[1]]; b = R["mix"][s0].loc[w[0]:w[1]]
            rows.append(dict(scenario=s, probability=prob, period="event window", hours=len(a), **{c: a[c].sum() / 1e3 for c in cols}))
            rows.append(dict(scenario=s, probability=prob, period=f"event window, change vs {s0}", hours=len(a),
                             **{c: (a[c].sum() - b[c].sum()) / 1e3 for c in cols}))
    return pd.DataFrame(rows)


def plot_event_mix(R, out):
    s0 = R["scenarios"][0][0]
    ev = [s for s, _ in R["scenarios"] if s in R["events"]]
    if not ev:
        return None
    tab = event_table(R); tab = tab[tab.period.str.startswith("event window, change")].set_index("scenario")
    keys = ["gas", "oil", "other", "nuclear", "renewables", "pumped", "battery", "unserved"]
    hi = max(float(tab[keys].max().max()), 0.0); lo = min(float(tab[keys].min().min()), 0.0)
    lim = max(hi - lo, 1e-6)
    fig, axes = plt.subplots(1, len(ev), figsize=(4.6 * len(ev) + 1.4, 4.6), facecolor=SURFACE, sharey=True, squeeze=False)
    fig.subplots_adjust(left=0.13 if len(ev) > 1 else 0.24, right=0.985, top=0.8, bottom=0.12, wspace=0.07)
    y = np.arange(len(keys))[::-1]
    for a, s in zip(axes[0], ev):
        v = tab.loc[s, keys].values.astype(float)
        a.barh(y, v, height=0.62, color=[COLOR[k] for k in keys], edgecolor=SURFACE, linewidth=0.8, zorder=2)
        for yy, x in zip(y, v):
            if abs(x) >= 0.05:
                a.text(x + (0.015 * lim if x >= 0 else -0.015 * lim), yy, f"{x:+,.1f}" if abs(x) < 100 else f"{x:+,.0f}", fontsize=8, color=INK,
                       ha="left" if x >= 0 else "right", va="center")
        a.axvline(0, color=INK2, lw=0.8, zorder=3)
        _axes_style(a); a.grid(axis="y", lw=0); a.grid(axis="x", color=GRID, lw=0.6)
        a.set_xlim(lo - (0.16 * lim if lo < 0 else 0.03 * lim), hi + 0.16 * lim); a.set_yticks(y); a.set_yticklabels([LABEL[k] for k in keys], fontsize=8.5, color=INK)
        w = R["events"][s]; d = float(tab.loc[s, "demand"])
        a.set_title(f"{s}", loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=18)
        a.text(0, 1.012, f"{w[0]:%b %d} – {w[1]:%b %d} ({int(tab.loc[s, 'hours']):,} h)   demand {d:+,.0f} GWh", transform=a.transAxes, fontsize=8, color=INK2, va="bottom")
        a.set_xlabel(f"GWh, change against {s0} in the same hours", fontsize=8.5, color=INK2)
    fig.suptitle("What supplies the extra demand of a cold event", x=0.012, y=0.965, ha="left", fontsize=13, color=INK, fontweight="bold")
    return _save(fig, out, "event_mix")


# ================================================================================================================
# 3. demand and unserved demand
# ================================================================================================================
def _unserved_window(R, pad_days=4):
    """Hours worth showing: around the unserved hours and the cold events; the whole horizon if they are far apart."""
    idx = R["mix"][R["scenarios"][0][0]].index
    marks = [t for w in R["events"].values() for t in w]
    for s, _ in R["scenarios"]:
        m = R["mix"][s]; hit = m.index[(m.unserved + m.flexible_reduced) > 1e-3]
        if len(hit):
            marks += [hit[0], hit[-1]]
    if not marks:
        return _winter_window(R)
    w0, w1 = min(marks) - pd.Timedelta(days=pad_days), max(marks) + pd.Timedelta(days=pad_days)
    if (w1 - w0).days > 75:
        return idx[0], idx[-1]
    return max(w0.normalize(), idx[0]), min(w1.normalize(), idx[-1])


def plot_demand_unserved(R, out, window=None):
    scen = [s for s, _ in R["scenarios"]]; prob = dict(R["scenarios"])
    col = {s: SCEN_C[k % len(SCEN_C)] for k, s in enumerate(scen)}
    w0, w1 = (pd.Timestamp(window[0]), pd.Timestamp(window[1])) if window else _unserved_window(R)
    hs = R["hours_scale"]
    short = [s for s in scen if (R["mix"][s].unserved + R["mix"][s].flexible_reduced).sum() > 0.5]
    n = max(len(short), 1)
    fig = plt.figure(figsize=(15.5, 3.6 + 1.55 * n), facecolor=SURFACE)
    gs = fig.add_gridspec(n + 1, 2, width_ratios=[3.1, 1.0], height_ratios=[2.2] + [1.0] * n, hspace=0.42, wspace=0.16,
                          left=0.055, right=0.985, top=1 - 0.95 / (3.6 + 1.55 * n), bottom=0.75 / (3.6 + 1.55 * n))
    ax = fig.add_subplot(gs[0, 0])
    for s in scen[::-1]:                                   # first scenario drawn last (on top where the lines coincide)
        m = R["mix"][s].loc[w0:w1]
        ax.plot(m.index, m.demand.values / 1e3, color=col[s], lw=1.3, drawstyle="steps-post", zorder=3, label=s)
    for s, win in R["events"].items():
        _mark_event(ax, win)
    _axes_style(ax, "Demand, GW")
    ax.set_xlim(w0, w1); ax.tick_params(labelbottom=False)
    ax.set_title("Demand of every scenario (NYCA)", loc="left", fontsize=10.5, color=INK, pad=5)
    ax.legend(handles=[Line2D([0], [0], color=col[s], lw=1.6, label=f"{s}  (p = {prob[s]:.2f})") for s in scen] + [Patch(fc=EVENT_FILL, ec="none", label="Cold-event window")],
              loc="upper right", ncol=len(scen) + 1, frameon=False, fontsize=8, handlelength=1.4, columnspacing=1.3, bbox_to_anchor=(1.0, 1.13))
    umax = max([float((R["mix"][s].unserved + R["mix"][s].flexible_reduced).loc[w0:w1].max()) for s in scen] + [1e-9])
    last = ax
    for k, s in enumerate(short):
        a = fig.add_subplot(gs[k + 1, 0], sharex=ax); last = a
        m = R["mix"][s].loc[w0:w1]
        if len(m) > 1:
            m = pd.concat([m, m.iloc[[-1]].set_axis([m.index[-1] + (m.index[-1] - m.index[-2])])])
        a.fill_between(m.index, 0, m.unserved.values, step="post", color=UNSERVED_C, lw=0, zorder=2)
        if m.flexible_reduced.sum() > 0.5:
            a.fill_between(m.index, m.unserved.values, (m.unserved + m.flexible_reduced).values, step="post", color=FLEX_C, lw=0, zorder=2)
        if s in R["events"]:
            _mark_event(a, R["events"][s])
        _axes_style(a, "MW"); a.set_ylim(0, umax * 1.12)
        full = R["mix"][s]
        txt = f"p = {prob[s]:.2f}   unserved {full.unserved.sum() * hs:,.0f} MWh in {int((full.unserved > 1e-3).sum()):,} h   largest hour {full.unserved.max():,.0f} MW" \
              f" = {100 * (full.unserved / full.demand).max():.1f}% of demand"
        if full.flexible_reduced.sum() > 0.5:
            txt += f"   flexible load reduced {full.flexible_reduced.sum() * hs:,.0f} MWh"
        a.text(0.004, 1.04, s, transform=a.transAxes, fontsize=9.5, color=INK, fontweight="bold", va="bottom")
        a.text(0.03, 1.04, txt, transform=a.transAxes, fontsize=8, color=INK2, va="bottom")
        if k < len(short) - 1:
            a.tick_params(labelbottom=False)
    if not short:
        a = fig.add_subplot(gs[1, 0]); a.axis("off")
        a.text(0.0, 0.6, "No unserved demand in any scenario.", fontsize=10, color=INK2, transform=a.transAxes)
        ax.tick_params(labelbottom=True)
    days = (w1 - w0).days
    if days > 90:
        last.xaxis.set_major_locator(mdates.MonthLocator()); last.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    else:
        last.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, days // 14))); last.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    # right: unserved energy by zone and scenario
    az = fig.add_subplot(gs[:, 1])
    tab = pd.DataFrame({s: R["unserved_z"][s].sum() * hs for s in scen})
    tab = tab[tab.sum(axis=1) > 0.5]
    _axes_style(az); az.grid(axis="y", lw=0); az.grid(axis="x", color=GRID, lw=0.6)
    az.set_title("Unserved energy by zone", loc="left", fontsize=10.5, color=INK, pad=5)
    if len(tab):
        use = [s for s in scen if tab[s].sum() > 0.5]
        hgt = 0.72 / len(use); y0 = np.arange(len(tab))[::-1]
        for k, s in enumerate(use):
            y = y0 + 0.36 - hgt * (k + 0.5)
            az.barh(y, tab[s].values, height=hgt * 0.92, color=col[s], edgecolor=SURFACE, linewidth=0.8, zorder=2)
            for yy, v in zip(y, tab[s].values):
                if v > 0.5:
                    az.text(v + 0.012 * tab.values.max(), yy, f"{v:,.0f}", fontsize=7.8, color=INK, va="center")
        az.set_yticks(y0); az.set_yticklabels([f"{z}  {ps.ZONE_NAME[z]}" for z in tab.index], fontsize=8.5, color=INK)
        az.set_xlim(0, tab.values.max() * 1.2); az.set_ylim(-0.6, len(tab) - 0.4)
        az.set_xlabel("MWh in the scenario (not weighted by probability)", fontsize=8.5, color=INK2)
        az.legend(handles=[Patch(fc=col[s], ec=SURFACE, label=s) for s in use], loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=len(use), frameon=False, fontsize=8)
    else:
        az.axis("off")
    h = [Patch(fc=UNSERVED_C, ec=SURFACE, label="Unserved demand (load shedding)")]
    if any(R["mix"][s].flexible_reduced.sum() > 0.5 for s in scen):
        h.append(Patch(fc=FLEX_C, ec=SURFACE, label="Flexible large load reduced"))
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.05, 0.004), ncol=2, frameon=False, fontsize=8)
    eue = sum(prob[s] * R["mix"][s].unserved.sum() * hs for s in scen)
    fig.suptitle(f"Demand and unserved demand   expected unserved energy {eue:,.0f} MWh per year", x=0.055, y=1 - 0.22 / (3.6 + 1.55 * n), ha="left",
                 fontsize=13, color=INK, fontweight="bold")
    return _save(fig, out, "demand_unserved")


# ================================================================================================================
# 4. numbers per scenario
# ================================================================================================================
KPI_PANELS = [("unserved_mwh", "Unserved energy", "MWh"), ("unserved_hours", "Hours with unserved demand", "h"),
              ("peak_unserved_mw", "Largest unserved hour", "MW"), ("flexible_reduced_mwh", "Flexible load reduced", "MWh"),
              ("oil_gwh", "Oil generation", "GWh"), ("curtailed_gwh", "Renewables curtailed", "GWh"),
              ("battery_discharge_gwh", "Battery discharge", "GWh"), ("battery_full_cycles", "Battery full cycles", "per year"),
              ("battery_hours_at_full_power", "Battery at full power", "h"), ("pumped_discharge_gwh", "Pumped-storage discharge", "GWh"),
              ("gas_cap_binding_hours", "Gas cap binding", "h"), ("fuel_cap_binding_hours", "Gas + oil cap binding", "h"),
              ("generation_cost_musd", "Generation cost", "M$")]


def _fmt(v):
    a = abs(v)
    return f"{v:,.0f}" if a >= 100 else (f"{v:,.1f}" if a >= 1 else (f"{v:.2f}" if a > 0 else "0"))


def plot_kpi(R, out):
    k = R["kpi"].set_index("scenario")
    panels = [(c, t, u) for c, t, u in KPI_PANELS if c in k.columns and (k[c].abs().max() > 1e-9 or c in ("unserved_mwh", "curtailed_gwh"))]
    scen = [s for s in k.index if s != "expected"]
    names = scen + (["expected"] if "expected" in k.index and len(scen) > 1 else [])
    colors = [SCEN_C[i % len(SCEN_C)] for i in range(len(scen))] + [INK2] * (len(names) - len(scen))
    ncol = 4; nrow = int(np.ceil(len(panels) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(15.5, 2.5 * nrow + 1.1), facecolor=SURFACE, squeeze=False)
    fig.subplots_adjust(left=0.04, right=0.99, top=1 - 0.95 / (2.5 * nrow + 1.1), bottom=0.5 / (2.5 * nrow + 1.1), hspace=0.62, wspace=0.22)
    x = np.arange(len(names))
    for a, (c, title, unit) in zip(axes.flat, panels):
        v = k.loc[names, c].astype(float).values
        a.bar(x, v, width=0.66, color=colors, edgecolor=SURFACE, linewidth=0.8, zorder=2)
        top = float(np.nanmax(v)) if np.nanmax(v) > 1e-9 else 1.0
        for xx, vv in zip(x, v):
            a.text(xx, vv + 0.03 * top, _fmt(vv), fontsize=7.8, color=INK, ha="center", va="bottom")
        _axes_style(a)
        a.set_ylim(0, top * 1.2); a.set_xticks(x); a.set_xticklabels(names, fontsize=8, color=INK2)
        a.set_title(title, loc="left", fontsize=9.5, color=INK, pad=14)
        a.text(0, 1.03, unit, transform=a.transAxes, fontsize=7.8, color=MUTED, va="bottom")
    for a in axes.flat[len(panels):]:
        a.axis("off")
    inv = R["inv"]; p, e = float(inv.power_mw.sum()), float(inv.energy_mwh.sum())
    fig.suptitle("Numbers per scenario" + (f"   new storage {p:,.0f} MW / {e:,.0f} MWh" if p > 0 else "   no new storage"), x=0.04, y=1 - 0.25 / (2.5 * nrow + 1.1), ha="left",
                 fontsize=13, color=INK, fontweight="bold")
    if "expected" in names:
        fig.text(0.99, 1 - 0.32 / (2.5 * nrow + 1.1), "expected = probability-weighted mean (peaks: largest of the scenarios)", fontsize=8, color=MUTED, ha="right")
    return _save(fig, out, "kpi")


# ================================================================================================================
# 5. a set of cases (folder written by run_cases of model/cases*.py)
# ================================================================================================================
CASE_PANELS = [("total_musd", "Total cost", "M$ per year"), ("investment_musd", "Investment", "M$ per year"), ("generation_musd", "Generation cost", "M$ per year"),
               ("power_mw", "New storage power", "MW"), ("energy_mwh", "New storage energy", "MWh"), ("duration_h", "Duration", "h"),
               ("eue_mwh", "Expected unserved energy", "MWh per year"), ("peak_unserved_mw", "Largest unserved hour", "MW"),
               ("flexible_reduced_mwh", "Flexible load reduced", "MWh per year"), ("reserve_shortage_musd", "Reserve shortage cost", "M$ per year"),
               ("oil_gwh", "Oil generation", "GWh"), ("curtailed_gwh", "Renewables curtailed", "GWh"),
               ("battery_full_cycles", "Battery full cycles", "per year"), ("vss_musd", "Value of the stochastic solution", "M$ per year")]


def is_case_set(folder):
    p = os.path.join(folder, "summary.csv")
    return os.path.exists(p) and "folder" in pd.read_csv(p, nrows=0).columns


def load_cases(cases_dir):
    """summary.csv of the case set, completed with data/kpi.csv and data/investment.csv of every case where they exist."""
    t = pd.read_csv(os.path.join(cases_dir, "summary.csv"))
    t = t.rename(columns={"re_curtailed_gwh": "curtailed_gwh", "oil_dual_gwh": "oil_gwh"})
    parent = os.path.dirname(os.path.abspath(cases_dir))
    inv = {}
    for i, r in t.iterrows():
        run = os.path.join(parent, str(r["folder"]))
        t.loc[i, "run_dir"] = run
        kp = os.path.join(run, "data", "kpi.csv")
        if os.path.exists(kp):
            k = pd.read_csv(kp).set_index("scenario").loc["expected"]
            for c in ("oil_gwh", "curtailed_gwh", "peak_unserved_mw", "battery_full_cycles", "flexible_reduced_mwh"):
                t.loc[i, c] = float(k[c])
            inv[r["case"]] = pd.read_csv(os.path.join(run, "data", "investment.csv")).set_index("zone")[["power_mw", "energy_mwh"]]
    zp = os.path.join(cases_dir, "storage_by_zone.csv")
    if os.path.exists(zp):                                 # cases whose run folder is gone or has no data/: the zone table
        z = pd.read_csv(zp).set_index("zone")
        for c in t.case:
            if c not in inv and f"{c} | MW" in z.columns:
                inv[c] = pd.DataFrame({"power_mw": z[f"{c} | MW"], "energy_mwh": z[f"{c} | MWh"]}).reindex(ZONES).fillna(0.0)
    return t, inv


def plot_cases_investment(t, inv, out):
    cases = [c for c in t.case if c in inv]
    if not cases:
        return None
    ncol = min(3, len(cases)); nrow = int(np.ceil(len(cases) / ncol))
    top = max(max(float(inv[c].power_mw.max()), float(inv[c].energy_mwh.max()) / DUR_REF) for c in cases)
    top = max(top, 1e-9)
    fig, axes = plt.subplots(nrow, ncol, figsize=(5.1 * ncol + 0.6, 2.75 * nrow + 1.35), facecolor=SURFACE, sharey=True, squeeze=False)
    H = 2.75 * nrow + 1.35
    fig.subplots_adjust(left=0.065 if ncol > 1 else 0.13, right=0.99, top=1 - 0.95 / H, bottom=0.8 / H, hspace=0.6, wspace=0.06)
    x = np.arange(len(ZONES)); tot = t.set_index("case")
    for a, c in zip(axes.flat, cases):
        v = inv[c].reindex(ZONES).fillna(0.0)
        a.bar(x - 0.2, v.power_mw.values, width=0.38, color=POWER_C, edgecolor=SURFACE, linewidth=0.6, zorder=2)
        a.bar(x + 0.2, v.energy_mwh.values / DUR_REF, width=0.38, color=ENERGY_C, edgecolor=SURFACE, linewidth=0.6, zorder=2)
        for xx, pw in zip(x, v.power_mw.values):
            if pw > 0.04 * top:
                a.text(xx, max(pw, v.energy_mwh.values[xx] / DUR_REF) + 0.02 * top, f"{pw:,.0f}", fontsize=7, color=INK, ha="center", va="bottom")
        _axes_style(a)
        a.set_xticks(x); a.set_xticklabels(ZONES, fontsize=8.5, color=INK2); a.set_ylim(0, top * 1.16)
        p, e = float(v.power_mw.sum()), float(v.energy_mwh.sum())
        a.set_title(str(c), loc="left", fontsize=9.5, color=INK, fontweight="bold", pad=15)
        a.text(0, 1.03, f"{p:,.0f} MW / {e:,.0f} MWh" + (f" ({e / p:.1f} h)" if p > 0 else "") + (f"   total {tot.loc[c, 'total_musd']:,.1f} M$" if "total_musd" in tot else ""),
               transform=a.transAxes, fontsize=8, color=INK2, va="bottom")
    for a in axes.flat[len(cases):]:
        a.axis("off")
    for a in axes[:, 0]:
        a.set_ylabel("MW  (energy: MWh / %g)" % DUR_REF, fontsize=8.5, color=INK2)
    fig.suptitle("New storage by zone in every case", x=0.012, y=1 - 0.25 / H, ha="left", fontsize=13, color=INK, fontweight="bold")
    fig.legend(handles=[Patch(fc=POWER_C, ec=SURFACE, label="Power, MW (number above the bars)"),
                        Patch(fc=ENERGY_C, ec=SURFACE, label=f"Energy, MWh / {DUR_REF:g}  (same height as power = {DUR_REF:g}-hour battery)")],
               loc="lower left", bbox_to_anchor=(0.012, 0.004), ncol=2, frameon=False, fontsize=8.5)
    return _save(fig, out, "cases_investment")


def plot_cases_kpi(t, out):
    panels = [(c, ti, u) for c, ti, u in CASE_PANELS if c in t.columns and pd.to_numeric(t[c], errors="coerce").notna().any()
              and (pd.to_numeric(t[c], errors="coerce").abs().max() > 1e-9 or c in ("eue_mwh", "power_mw"))]
    n = len(t); ncol = 3; nrow = int(np.ceil(len(panels) / ncol))
    hax, gap = 0.27 * n + 0.1, 0.85                        # inches: height of one panel, space between two rows
    H = nrow * hax + (nrow - 1) * gap + 0.9 + 0.45
    labw = min(0.2, 0.0062 * max(len(str(c)) for c in t.case))
    fig, axes = plt.subplots(nrow, ncol, figsize=(15.5, H), facecolor=SURFACE, squeeze=False, sharey=True)
    fig.subplots_adjust(left=0.01 + labw, right=0.985, top=1 - 0.9 / H, bottom=0.45 / H, hspace=gap / hax, wspace=0.1)
    y = np.arange(n)[::-1]
    for a, (c, title, unit) in zip(axes.flat, panels):
        v = pd.to_numeric(t[c], errors="coerce").values.astype(float)
        vv = np.nan_to_num(v)
        lo, hi = min(vv.min(), 0.0), (vv.max() if vv.max() > 1e-9 else 1.0)
        a.barh(y, vv, height=0.64, color=POWER_C, edgecolor=SURFACE, linewidth=0.6, zorder=2)
        for yy, x0, raw in zip(y, vv, v):
            a.text(max(x0, 0) + 0.015 * (hi - lo), yy, "–" if np.isnan(raw) else _fmt(raw), fontsize=7.8, color=INK, va="center")
        _axes_style(a); a.grid(axis="y", lw=0); a.grid(axis="x", color=GRID, lw=0.6)
        a.set_xlim(lo - (0.05 * (hi - lo) if lo < 0 else 0), hi + 0.2 * (hi - lo)); a.set_ylim(-0.6, n - 0.4)
        a.set_yticks(y); a.set_yticklabels([str(c_) for c_ in t.case], fontsize=8.2, color=INK)
        a.set_title(title, loc="left", fontsize=9.5, color=INK, pad=14)
        a.text(0, 1.03, unit, transform=a.transAxes, fontsize=7.8, color=MUTED, va="bottom")
    for a in axes.flat[len(panels):]:
        a.axis("off")
    fig.suptitle("The cases side by side", x=0.012, y=1 - 0.22 / H, ha="left", fontsize=13, color=INK, fontweight="bold")
    return _save(fig, out, "cases_kpi")


def plot_cases(cases_dir, out=None, each=True):
    """Figures of a case set; with each=True also the figures of every case that still has its run folder."""
    t, inv = load_cases(cases_dir)
    out = out or os.path.join(cases_dir, "figures")
    files = [plot_cases_investment(t, inv, out), plot_cases_kpi(t, out)]
    os.makedirs(out, exist_ok=True)
    t.drop(columns=["changes"], errors="ignore").to_csv(os.path.join(out, "cases_kpi.csv"), index=False)
    if each:
        for run in t.run_dir:
            if os.path.exists(os.path.join(run, "siting.csv")):
                try:
                    files += plot_all(run)
                except Exception as err:                    # one unreadable case must not stop the others
                    print(f"  figures of {os.path.basename(run)} skipped: {err}")
    files += collect_case_figures(t, out)
    return [f for f in files if f]


def collect_case_figures(t, out):
    """Everything of a case set in its own folder, without solving again:
      investment_map_<nn>_<case>, congestion_map_<nn>_<case> (+ _<S> for the hardest scenario): one file per case, case name in the title
      investment_map_all, congestion_map_all: the maps of all cases on one sheet
      by_case/<nn>_<case>/: all figures and decision_variables.xlsx of the case, copied from its run folder"""
    import re
    import shutil
    import matplotlib.image as mpimg
    made, sheets = [], {"investment_map": [], "investment_vs_planned": [], "investment_map_vs_planned": [], "congestion_map": [], "congestion_map_event": [],
                        "reserve_map": [], "reserve_map_event": []}
    # one scale for all cases of the set, so bar heights compare between the maps
    top_map = None; tops = None; top_both = None
    invs = {}
    for case, run in zip(t.case, t.run_dir):
        ip = os.path.join(str(run), "data", "investment.csv")
        if os.path.exists(ip):
            invs[case] = pd.read_csv(ip)
    if invs:
        top_map = max(max(float(d.power_mw.max()), float(d.energy_mwh.max()) / DUR_REF) for d in invs.values()) or None
        q = planned_projects()
        if q is not None:
            top_both = max(top_map or 0.0, float(q.power_mw.max()), float(q.energy_mwh.max()) / DUR_REF)
            tops = (max(max(float(d.power_mw.max()) for d in invs.values()), float(q.power_mw.max())),
                    max(max(float(d.energy_mwh.max()) for d in invs.values()), float(q.energy_mwh.max())))
    for k, (case, run) in enumerate(zip(t.case, t.run_dir), 1):
        run = str(run); slug = f"{k:02d}_" + re.sub(r"[^A-Za-z0-9]+", "_", str(case)).strip("_")
        if not os.path.exists(os.path.join(run, "siting.csv")):
            continue
        src = os.path.join(run, "figures")
        if os.path.isdir(src):
            dst = os.path.join(out, "by_case", slug); os.makedirs(dst, exist_ok=True)
            for f in sorted(os.listdir(src)):
                shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
            if os.path.exists(os.path.join(run, "decision_variables.xlsx")):
                shutil.copy2(os.path.join(run, "decision_variables.xlsx"), os.path.join(dst, "decision_variables.xlsx"))
        try:
            R = load_run(run)
            p = plot_investment_map(R, out, label=str(case), name=f"investment_map_{slug}", top=top_map)
            made.append(p); sheets["investment_map"].append(p)
            p = plot_investment_vs_planned(R, out, label=str(case), name=f"investment_vs_planned_{slug}", tops=tops)
            if p:
                made.append(p); sheets["investment_vs_planned"].append(p)
            p = plot_investment_map_vs_planned(R, out, label=str(case), name=f"investment_map_vs_planned_{slug}", top=top_both)
            if p:
                made.append(p); sheets["investment_map_vs_planned"].append(p)
            p = plot_congestion_map(R, out, label=str(case), name=f"congestion_map_{slug}")
            made.append(p); sheets["congestion_map"].append(p)
            p = plot_congestion_map(R, out, label=str(case), name=f"congestion_map_event_{slug}", period="event")
            if p:
                made.append(p); sheets["congestion_map_event"].append(p)
            for per in ("year", "event"):
                key = "reserve_map" + ("_event" if per == "event" else "")
                p = plot_reserve_map(R, out, label=str(case), name=f"{key}_{slug}", period=per)
                if p:
                    made.append(p); sheets[key].append(p)
            if sheets["reserve_map"] and not os.path.exists(os.path.join(out, "reserve_requirement_map.png")):
                made.append(plot_reserve_requirement_map(out, R["cfg"]))
            if len(R["scenarios"]) > 1:
                worst = max(R["scenarios"], key=lambda sp: (float(R["mix"][sp[0]].unserved.sum()), float(R["mix"][sp[0]].demand.sum())))[0]
                made.append(plot_congestion_map(R, out, worst, label=str(case), name=f"congestion_map_{slug}_{worst}"))
                made.append(plot_congestion_map(R, out, worst, label=str(case), name=f"congestion_map_event_{slug}_{worst}", period="event"))
        except Exception as err:
            print(f"  maps of {case} skipped: {err!r}")
    for lc in ("line_congestion.csv", "line_congestion_event.csv", "reserve_map.csv", "reserve_map_event.csv", "reserve_regions.csv", "reserve_regions_event.csv"):     # written by the last case only: not a table of the set
        if os.path.exists(os.path.join(out, lc)):
            os.remove(os.path.join(out, lc))
    for name, items in sheets.items():
        if not items:
            continue
        ncol = min(3 if name == "investment_map" else 2, len(items)); nrow = int(np.ceil(len(items) / ncol))
        h, w = mpimg.imread(items[0]).shape[:2]
        cw = 7.2 if name == "investment_map" else 10.5
        if name in ("investment_vs_planned", "investment_map_vs_planned", "reserve_map", "reserve_map_event"):
            ncol = 1; nrow = len(items); cw = 13.0
        fig, axes = plt.subplots(nrow, ncol, figsize=(cw * ncol, cw * h / w * nrow), facecolor=SURFACE, squeeze=False)
        fig.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0, wspace=0.0, hspace=0.0)
        for a, p in zip(axes.flat, items):
            a.imshow(mpimg.imread(p))
        for a in axes.flat:
            a.axis("off")
        made.append(_save_dpi(fig, out, name + "_all", 130))
    return made


# ================================================================================================================
# reserves: which sources hold the 30-minute reserve, hour by hour and by zone
# ================================================================================================================
RES_SRC = [("gas_only", "Gas-only units", COLOR["gas"]), ("oil_capable", "Oil-capable units (dual fuel, oil)", COLOR["oil"]),
           ("battery", "Batteries (existing and new)", COLOR["battery"]), ("pumped", "Pumped storage", COLOR["pumped"])]


def reserve_by_source(R):
    """Reserve held per scenario: {S: {source: DataFrame hour x zone (MW)}}, and {S: reserve_hourly table}. None if the run
    has no reserves. The model has one reserve variable per zone and group (gas-only units, oil-capable units, batteries,
    pumped storage), not per generator."""
    run = R["run_dir"]; dd = os.path.join(run, "data")
    s0 = R["scenarios"][0][0]
    if not os.path.exists(os.path.join(dd, f"variables_{s0}.npz")) or not os.path.exists(os.path.join(run, f"reserve_hourly_{s0}.csv.gz")):
        return None
    cfg = R["cfg"]; data_dir = cfg.get("data_dir", "data_v4")
    data_dir = data_dir if os.path.isabs(data_dir) else os.path.join(ROOT, data_dir)
    gen = pd.read_excel(os.path.join(data_dir, "GenData_v4.xlsx"), sheet_name="Generators")
    zones_of = lambda classes: [z for z in ZONES if ((gen.zone == z) & gen.fuel_class.isin(classes)).any()]      # noqa: E731
    z_go, z_oc = zones_of(["GAS"]), zones_of(["DUAL", "OIL"])
    inv = R["inv"].set_index("zone")
    z_ps = [z for z in ZONES if float(inv.existing_pumped_mw.get(z, 0.0)) > 0] if "existing_pumped_mw" in inv else []
    held, hourly = {}, {}
    for s, _ in R["scenarios"]:
        v = np.load(os.path.join(dd, f"variables_{s}.npz"))
        if "rs" not in v.files:
            return None
        idx = R["mix"][s].index
        parts = {}
        for key, name, zs in (("rgo", "gas_only", z_go), ("roc", "oil_capable", z_oc), ("rs", "battery", ZONES), ("rh", "pumped", z_ps)):
            a = v[key] if key in v.files else np.zeros((0, len(idx)))
            if a.shape[0] != len(zs):
                raise ValueError(f"reserve variable {key} has {a.shape[0]} rows, expected {len(zs)} zones")
            parts[name] = pd.DataFrame(a.T, index=idx, columns=zs).reindex(columns=ZONES).fillna(0.0)
        held[s] = parts
        hourly[s] = pd.read_csv(os.path.join(run, f"reserve_hourly_{s}.csv.gz"), parse_dates=[0]).set_index("timestamp")
    return held, hourly


def plot_reserve(R, out, scenario=None, label=None, name="reserve_sources", winter=None):
    """Top: reserve held in NYCA in every hour of the winter weeks, by source, with the requirement and the shortage (one
    scenario: the one with the largest reserve shortage). Below: average reserve held in every zone, by source, over the
    year and over the cold-event period (probability-weighted mean of the scenarios). Table: reserve_by_zone.csv."""
    got = reserve_by_source(R)
    if got is None:
        return None
    held, hourly = got
    scen = R["scenarios"]; prob = dict(scen)
    short_of = lambda s: float(hourly[s]["NYCA_short"].sum()) if "NYCA_short" in hourly[s] else 0.0          # noqa: E731
    s_top = scenario or max(prob, key=lambda s: (sum(float(hourly[s][c].sum()) for c in hourly[s].columns if c.endswith("_short")), short_of(s)))
    w0, w1 = _winter_window(R, winter); ew = event_window(R)
    fig = plt.figure(figsize=(15.5, 9.2), facecolor=SURFACE)
    gs = fig.add_gridspec(2, 2, left=0.055, right=0.985, top=0.875, bottom=0.115, hspace=0.36, wspace=0.13, height_ratios=[1.05, 1.0])
    a = fig.add_subplot(gs[0, :])
    tot = pd.DataFrame({k: held[s_top][k].sum(axis=1) for k, _, _ in RES_SRC}).loc[w0:w1]
    hz = hourly[s_top].loc[w0:w1]
    layers = [tot[k].values / 1e3 for k, _, _ in RES_SRC] + [hz["NYCA_short"].values / 1e3]
    a.stackplot(tot.index, *layers, colors=[c for _, _, c in RES_SRC] + [UNSERVED_C], step="post", linewidth=0, zorder=2)
    a.step(hz.index, hz["NYCA_requirement"].values / 1e3, where="post", color=INK, lw=1.2, zorder=3)
    if s_top in R["events"]:
        _mark_event(a, R["events"][s_top], "cold event")
    _axes_style(a, "GW"); a.set_xlim(w0, w1); a.set_ylim(0, float(hz["NYCA_requirement"].max()) / 1e3 * 1.12)
    a.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, int((w1 - w0).days / 14)))); a.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    regional = {c[:-6]: float(hourly[s_top][c].sum()) for c in hourly[s_top].columns if c.endswith("_short")}
    a.set_title(f"Reserve held in NYCA, hour by hour, scenario {s_top} (p = {prob[s_top]:.2f}).   Shortage in this scenario, MWh in the horizon: "
                + ", ".join(f"{k} {v:,.0f}" for k, v in regional.items()), loc="left", fontsize=9.5, color=INK, pad=8)
    rows = []
    for col, (ttl, win) in enumerate((("whole year", None), ("cold-event period", ew))):
        b = fig.add_subplot(gs[1, col])
        if win is None and col == 1:
            b.axis("off"); continue
        mean = pd.DataFrame(0.0, index=ZONES, columns=[k for k, _, _ in RES_SRC])
        for s, pr in scen:
            for k, _, _ in RES_SRC:
                d = held[s][k] if win is None else held[s][k].loc[win[0]:win[1]]
                mean[k] += pr * d.mean(axis=0)
        bottom = np.zeros(len(ZONES))
        for k, _, c in RES_SRC:
            b.bar(np.arange(len(ZONES)), mean[k].values, bottom=bottom, width=0.7, color=c, edgecolor=SURFACE, linewidth=0.6, zorder=2)
            bottom += mean[k].values
        for x, v in enumerate(bottom):
            if v >= 0.5:
                b.text(x, v + 0.012 * max(bottom.max(), 1e-9), f"{v:,.0f}", fontsize=7.6, color=INK, ha="center", va="bottom")
        _axes_style(b, "MW, average of the hours"); b.set_ylim(0, max(bottom.max(), 1e-9) * 1.12)
        b.set_xticks(np.arange(len(ZONES))); b.set_xticklabels(ZONES, fontsize=9.5, color=INK, fontweight="bold")
        share = mean.sum() / max(mean.values.sum(), 1e-9) * 100
        b.set_title(f"By zone, {ttl}" + (f" ({win[0]:%b %d} to {win[1]:%b %d})" if win else "") + f": {mean.values.sum():,.0f} MW held on average\n"
                    + ", ".join(f"{lab.split(' (')[0].lower()} {share[k]:.0f} %" for k, lab, _ in RES_SRC), loc="left", fontsize=9, color=INK, pad=8, linespacing=1.4)
        for z in ZONES:
            rows.append(dict(period="year" if win is None else "event", zone=z, **{f"{k}_mw": round(float(mean.loc[z, k]), 1) for k, _, _ in RES_SRC}))
    fig.suptitle((f"{label}   |   who" if label else "Who") + " holds the 30-minute reserve: by source, hour and zone", x=0.012, y=0.965, ha="left", fontsize=13, color=INK, fontweight="bold")
    h = [Patch(fc=c, ec=SURFACE, label=lab) for _, lab, c in RES_SRC] + [Patch(fc=UNSERVED_C, ec=SURFACE, label="Reserve shortage (NYCA)"),
                                                                         Line2D([0], [0], color=INK, lw=1.2, label="NYCA requirement"), Patch(fc=EVENT_FILL, ec="none", label="Cold-event window")]
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.05, 0.035), ncol=7, frameon=False, fontsize=8, columnspacing=1.4, handlelength=1.4)
    fig.text(0.012, 0.012, "The model has one reserve variable per zone and group, not per generator. Holding reserve costs nothing in the model, so when more capacity is free than required "
             "the split between the sources is one of several equally good answers; it is determined only in hours in which reserve is scarce.", fontsize=7.6, color=MUTED, ha="left")
    os.makedirs(out, exist_ok=True)
    pd.DataFrame(rows).to_csv(os.path.join(out, "reserve_by_zone.csv"), index=False)
    return _save(fig, out, name)


def plot_reserve_map(R, out, label=None, name=None, period="year"):
    """Zone map with one stacked bar per zone: average reserve held, by source. Next to it the five reserve regions
    (nested: NYCA > EAST > SENY > NYC, LI): reserve held inside the region by source plus shortage, against the
    requirement. Probability-weighted mean of the scenarios; period = "year" or "event" (cold-event period)."""
    got = reserve_by_source(R)
    win = event_window(R) if period == "event" else None
    if got is None or (period == "event" and win is None):
        return None
    held, hourly = got
    cfg = R["cfg"]; data_dir = cfg.get("data_dir", "data_v4")
    data_dir = data_dir if os.path.isabs(data_dir) else os.path.join(ROOT, data_dir)
    ar = pd.read_excel(os.path.join(data_dir, cfg.get("reserve_data", "Reserve_v4.xlsx")), sheet_name="Areas").set_index("area")
    keys = [k for k, _, _ in RES_SRC]
    cut = (lambda d: d) if win is None else (lambda d: d.loc[win[0]:win[1]])                 # noqa: E731
    mean = pd.DataFrame(0.0, index=ZONES, columns=keys)
    req = pd.Series(0.0, index=ar.index); short = pd.Series(0.0, index=ar.index)
    for s, pr in R["scenarios"]:
        for k in keys:
            mean[k] += pr * cut(held[s][k]).mean(axis=0)
        h = cut(hourly[s])
        for a_ in ar.index:
            req[a_] += pr * float(h[f"{a_}_requirement"].mean()); short[a_] += pr * float(h[f"{a_}_short"].mean())
    area = pd.DataFrame({k: ar[ZONES].values @ mean[k].values for k in keys}, index=ar.index)
    tot = mean.sum(axis=1); top = max(float(tot.max()), 1e-9)

    fig = plt.figure(figsize=(17.5, 8.6), facecolor=SURFACE)
    ax = fig.add_axes([0.0, 0.07, 0.64, 0.80])
    ps._geo_zones(ax)
    H, W = 0.95, 0.2
    for z, ((lon, lat), side) in ps.GEO_LABEL.items():
        lon, lat = BAR_AT.get(z, (lon, lat))
        x, y = lon * ps.KX, lat
        ax0, ay0 = ps.GEO_ANCHOR[z]
        if np.hypot(lon - ax0, lat - ay0) > 0.15:
            ax.plot([ax0 * ps.KX, x], [ay0, y], color=MUTED, lw=0.7, zorder=4)
            ax.scatter([ax0 * ps.KX], [ay0], s=6, color=MUTED, zorder=4)
        if tot[z] > 0.5:
            ax.plot([x - W / 2 - 0.05, x + W / 2 + 0.05], [y, y], color=INK2, lw=0.8, zorder=6)
            y0 = y
            for k, _, c in RES_SRC:
                hgt = H * mean.loc[z, k] / top
                ax.add_patch(Rectangle((x - W / 2, y0), W, hgt, fc=c, ec=SURFACE, lw=0.6, zorder=6)); y0 += hgt
            ax.text(x, y0 + 0.05, f"{tot[z]:,.0f} MW", fontsize=7.8, color=INK, ha="center", va="bottom", zorder=10, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.12", fc=SURFACE, ec="none", alpha=0.85))
        ax.add_patch(Circle((x, y - 0.19), 0.135, fc=MARKER_C, ec="white", lw=1.0, zorder=8))
        ax.text(x, y - 0.195, z, fontsize=10, color="white", fontweight="bold", ha="center", va="center", zorder=9)
    ax.set_xlim(-80.0 * ps.KX, -71.2 * ps.KX); ax.set_ylim(39.75, 46.05); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Reserve held in every zone (MW, average of the hours)", loc="left", fontsize=10.5, color=INK, fontweight="bold", x=0.03, pad=2)

    b = fig.add_axes([0.675, 0.2, 0.31, 0.6])
    x = np.arange(len(ar.index)); bottom = np.zeros(len(x))
    for k, _, c in RES_SRC:
        b.bar(x, area[k].values, bottom=bottom, width=0.62, color=c, edgecolor=SURFACE, linewidth=0.6, zorder=2); bottom += area[k].values
    b.bar(x, short.values, bottom=np.maximum(req.values - short.values, 0.0), width=0.62, color=UNSERVED_C, edgecolor=SURFACE, linewidth=0.6, zorder=2.5, alpha=0.9)
    ymax = max(float(bottom.max()), float(req.max()), 1e-9)
    for i, a_ in enumerate(ar.index):
        b.plot([i - 0.4, i + 0.4], [req[a_], req[a_]], color=INK, lw=2.0, zorder=4)
        b.text(i, max(bottom[i], req[a_]) + 0.02 * ymax, f"held {bottom[i]:,.0f}\nrequired {req[a_]:,.0f}" + (f"\nshort {short[a_]:,.1f}" if short[a_] >= 0.05 else ""),
               fontsize=7.6, color=INK, ha="center", va="bottom", linespacing=1.3)
    _axes_style(b, "MW, average of the hours"); b.set_ylim(0, ymax * 1.22)
    b.set_xticks(x); b.set_xticklabels([f"{a_}\n({ar.zones[a_]})" for a_ in ar.index], fontsize=9, color=INK, fontweight="bold")
    b.set_title("Reserve regions: held inside the region against the requirement", loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=10)

    when = "whole year" if win is None else f"cold-event period ({win[0]:%b %d} to {win[1]:%b %d})"
    fig.suptitle((f"{label}   |   " if label else "") + f"30-minute reserve by zone and by reserve region, {when}", x=0.012, y=0.965, ha="left", fontsize=13.5, color=INK, fontweight="bold")
    fig.text(0.012, 0.918, f"Probability-weighted mean of the scenarios. {tot.sum():,.0f} MW held on average; NYCA requirement {req['NYCA']:,.0f} MW.", fontsize=9.5, color=INK2, ha="left")
    h = [Patch(fc=c, ec=SURFACE, label=lab) for _, lab, c in RES_SRC] + [Patch(fc=UNSERVED_C, ec=SURFACE, label="Shortage (average MW)"), Line2D([0], [0], color=INK, lw=2.0, label="Requirement")]
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.012, 0.03), ncol=6, frameon=False, fontsize=8.5, columnspacing=1.4, handlelength=1.4)
    fig.text(0.012, 0.012, "The regions are nested (a zone counts in every region it belongs to). One reserve variable per zone and group, not per generator. Holding reserve costs nothing in the model: "
             "when more capacity is free than required, the split between sources and zones is one of several equally good answers.", fontsize=7.6, color=MUTED, ha="left")
    os.makedirs(out, exist_ok=True)
    tab = mean.round(1).add_suffix("_mw"); tab.insert(0, "zone", ZONES)
    tab.to_csv(os.path.join(out, "reserve_map" + ("_event" if period == "event" else "") + ".csv"), index=False)
    at = area.round(1).add_suffix("_mw"); at["requirement_mw"] = req.round(1); at["short_mw"] = short.round(2)
    at.to_csv(os.path.join(out, "reserve_regions" + ("_event" if period == "event" else "") + ".csv"))
    return _save(fig, out, name or ("reserve_map" + ("_event" if period == "event" else "")))


AREA_C = {"NYCA": "#6b6a65", "EAST": "#257de0", "SENY": "#00b894", "NYC": "#f47230", "LI": "#6a4ce2"}       # reserve regions (fixed)
AREA_LW = {"NYCA": 10.0, "EAST": 7.0, "SENY": 4.2, "NYC": 2.0, "LI": 2.0}                                 # nested outlines: wider = larger region
AREA_AT = {"NYCA": ((-79.6, 44.55), (-78.6, 43.33)), "EAST": ((-72.0, 43.75), (-73.27, 43.4)), "SENY": ((-72.0, 42.45), (-73.5, 41.75)),
           "NYC": ((-75.35, 40.25), (-74.05, 40.6)), "LI": ((-72.0, 40.2), (-72.6, 40.75))}                # label position, point on the outline


def _region_outline(zones):
    """Segments of the outer boundary of a group of zones (lon * KX, lat). The zone outlines do not share vertices, so a
    segment counts as inner when its midpoint lies on or next to another zone of the group."""
    from matplotlib.path import Path
    with open(ps.ZONES_GEOJSON) as fh:
        gj = json.load(fh)
    rings = {}
    for f in gj["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        rings[f["properties"]["zone"]] = [np.array(p[0], float) for p in polys]
    eps, segs = 0.03, []
    for z in zones:
        others = [Path(r) for o in zones if o != z for r in rings[o]]
        for r in rings[z]:
            a, b = r[:-1], r[1:]
            mid = (a + b) / 2
            inner = np.zeros(len(mid), bool)
            for q in others:
                inner |= q.contains_points(mid, radius=eps) | q.contains_points(mid, radius=-eps)
            for k in np.flatnonzero(~inner):
                segs.append([(a[k, 0] * ps.KX, a[k, 1]), (b[k, 0] * ps.KX, b[k, 1])])
    return segs


def plot_reserve_requirement_map(out, cfg=None, name="reserve_requirement_map"):
    """Input data, not a result: the zone map with the five reserve regions outlined (a region of several zones has one
    outline around all of them) and the 30-minute reserve requirement of each region."""
    from matplotlib.collections import LineCollection
    cfg = cfg or {}
    data_dir = cfg.get("data_dir", "data_v4")
    data_dir = data_dir if os.path.isabs(data_dir) else os.path.join(ROOT, data_dir)
    path = os.path.join(data_dir, cfg.get("reserve_data", "Reserve_v4.xlsx"))
    if not os.path.exists(path) or not os.path.exists(ps.ZONES_GEOJSON):
        return None
    D = pd.read_excel(path, sheet_name=["Areas", "Hourly_30min"])
    ar = D["Areas"].set_index("area"); hr = D["Hourly_30min"].set_index("hour_beginning")
    fig = plt.figure(figsize=(15.5, 8.6), facecolor=SURFACE)
    ax = fig.add_axes([0.0, 0.06, 0.70, 0.82])
    for a_ in ar.index:                                    # largest region first: the narrower outlines lie on top
        zs = [z for z in ZONES if ar.loc[a_, z] == 1]
        ax.add_collection(LineCollection(_region_outline(zs), colors=AREA_C.get(a_, INK2), linewidths=AREA_LW.get(a_, 2.0), capstyle="round", zorder=0.5 + 0.01 * list(ar.index).index(a_)))
    ps._geo_zones(ax)
    for a_ in ar.index:                                    # the outline again as a thin line above the zone fill, so that inner borders show
        zs = [z for z in ZONES if ar.loc[a_, z] == 1]
        ax.add_collection(LineCollection(_region_outline(zs), colors=AREA_C.get(a_, INK2), linewidths=min(AREA_LW.get(a_, 2.0), 2.4), capstyle="round", zorder=2 + 0.01 * list(ar.index).index(a_)))
    for z in ZONES:
        lon, lat = ps.GEO_ANCHOR[z]
        ax.add_patch(Circle((lon * ps.KX, lat), 0.11, fc=MARKER_C, ec="white", lw=0.9, zorder=8))
        ax.text(lon * ps.KX, lat - 0.005, z, fontsize=8.5, color="white", fontweight="bold", ha="center", va="center", zorder=9)
    rng = lambda a_: (f"{hr[a_].min():,.0f}" if hr[a_].min() == hr[a_].max() else f"{hr[a_].min():,.0f} to {hr[a_].max():,.0f}") + " MW"      # noqa: E731
    for a_ in ar.index:
        (lx, ly), (px, py) = AREA_AT.get(a_, ((-79.5, 45.5), (-78.0, 43.0)))
        c = AREA_C.get(a_, INK2)
        ax.annotate(f"{a_}   zone{'s' if len(str(ar.zones[a_])) > 1 else ''} {ar.zones[a_]}\n{rng(a_)}", xy=(px * ps.KX, py), xytext=(lx * ps.KX, ly), fontsize=10.5, color=INK, fontweight="bold",
                    ha="center", va="center", linespacing=1.35, zorder=10, bbox=dict(boxstyle="round,pad=0.35", fc=SURFACE, ec=c, lw=2.0),
                    arrowprops=dict(arrowstyle="-", color=c, lw=1.4, shrinkA=0, shrinkB=0))
    ax.set_xlim(-80.6 * ps.KX, -70.9 * ps.KX); ax.set_ylim(39.75, 45.35); ax.set_aspect("equal"); ax.axis("off")

    b = fig.add_axes([0.725, 0.2, 0.255, 0.52])
    for a_ in ar.index:
        b.step(list(hr.index) + [24], list(hr[a_].values) + [hr[a_].values[-1]], where="post", color=AREA_C.get(a_, INK2), lw=2.0, zorder=3)
        below = a_ == "EAST"
        b.text(12, float(hr[a_].loc[12]) + (-35 if below else 35), a_, fontsize=8.5, color=AREA_C.get(a_, INK2), ha="center", va="top" if below else "bottom", fontweight="bold")
    _axes_style(b, "MW"); b.set_xlim(0, 24); b.set_ylim(0, float(hr[list(ar.index)].values.max()) * 1.1)
    b.set_xticks(range(0, 25, 6)); b.set_xlabel("hour of the day", fontsize=8.5, color=INK2)
    b.set_title("Requirement by hour of the day", loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=10)
    fig.suptitle("30-minute reserve requirement by reserve region (input of the model)", x=0.012, y=0.965, ha="left", fontsize=13.5, color=INK, fontweight="bold")
    fig.text(0.012, 0.918, "A region of several zones has one outline around all of them. The regions are nested: reserve held in a zone counts for every region the zone belongs to.",
             fontsize=9.5, color=INK2, ha="left")
    fig.text(0.012, 0.02, "Requirements: NYISO total 30-minute reserve (data_v4/Reserve_v4.xlsx, sheets Areas and Hourly_30min). Zone outlines are approximate (county based).", fontsize=7.6, color=MUTED, ha="left")
    return _save(fig, out, name)


def _save_dpi(fig, out, name, dpi):
    os.makedirs(out, exist_ok=True)
    p = os.path.join(out, name + ".png")
    fig.savefig(p, dpi=dpi, facecolor=SURFACE); fig.savefig(os.path.join(out, name + ".pdf"), dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return p


# ================================================================================================================
def _save(fig, out, name):
    os.makedirs(out, exist_ok=True)
    p = os.path.join(out, name + ".png")
    fig.savefig(p, dpi=170, facecolor=SURFACE); fig.savefig(os.path.join(out, name + ".pdf"), facecolor=SURFACE)
    plt.close(fig)
    return p


def plot_all(run_dir, out=None, year_scenario=None, winter=None):
    """All figures of one run folder, or of a case-set folder (CASES_...). Returns the list of png files."""
    if is_case_set(run_dir):
        return plot_cases(run_dir, out)
    R = load_run(run_dir)
    out = out or os.path.join(run_dir, "figures")
    files = [plot_investment_map(R, out), plot_investment_vs_planned(R, out), plot_investment_map_vs_planned(R, out), plot_operation_year(R, out, year_scenario), plot_operation_winter(R, out, winter), plot_event_mix(R, out),
             plot_demand_unserved(R, out), plot_kpi(R, out)]
    try:                                                   # needs line_flow_<S>.csv.gz of the run folder
        files.append(plot_congestion_map(R, out))
        files.append(plot_congestion_map(R, out, period="event"))
        worst = max(R["scenarios"], key=lambda sp: (float(R["mix"][sp[0]].unserved.sum()), float(R["mix"][sp[0]].demand.sum())))[0]
        if len(R["scenarios"]) > 1:
            files.append(plot_congestion_map(R, out, worst))
            files.append(plot_congestion_map(R, out, worst, period="event"))
    except Exception as exc:
        print(f"[congestion_map] skipped: {exc!r}")
    try:                                                   # needs data/variables_<S>.npz and reserve_hourly_<S>.csv.gz (runs with reserves)
        files.append(plot_reserve(R, out, winter=winter))
        files.append(plot_reserve_map(R, out))
        files.append(plot_reserve_map(R, out, period="event"))
        if os.path.exists(os.path.join(R["run_dir"], "reserve_by_area.csv")):
            files.append(plot_reserve_requirement_map(out, R["cfg"]))
    except Exception as exc:
        print(f"[reserve_sources] skipped: {exc!r}")
    os.makedirs(out, exist_ok=True)
    event_table(R).round(3).to_csv(os.path.join(out, "mix_summary.csv"), index=False)
    return [f for f in files if f]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", help="result folder of a model run, or of a case set (CASES_...)")
    ap.add_argument("--out", default=None, help="folder for the figures (default: <run_dir>/figures)")
    ap.add_argument("--year-scenario", default=None, help="scenario of the top panel of operation_year (default: the first)")
    ap.add_argument("--winter", nargs=2, metavar=("START", "END"), default=None, help="dates of operation_winter, e.g. 2030-01-15 2030-02-20")
    a = ap.parse_args()
    for f in plot_all(a.run_dir, a.out, a.year_scenario, a.winter):
        print(f)


if __name__ == "__main__":
    main()
