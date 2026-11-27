"""
plot_results.py -- figures of one model run: investment on the zone map, and the operation of the year.

    python -m model.plot_results results/STO_S1-S2-S3-S4_base_...          # all figures -> <run>/figures/
    python -m model.plot_results results/STORES_... --winter 2030-01-15 2030-02-20
    python -m model.plot_results results/STOLL_... --year-scenario S4

    from model.plot_results import plot_all
    plot_all(out_dir)            # out_dir as returned by run(...) of any of the models

Works on the result folder of every model of this repository (deterministic, stochastic, stochastic_reserve,
stochastic_largeload, stochastic_outage, stochastic_reliability): it reads only the files they all write
(siting.csv, run.json, zone_hourly_<S>.csv.gz, gen_hourly_<S>.csv.gz) and GenData_v4 for the fuel class of each generator.

Figures (png and pdf in <run>/figures/)
  investment_map      two maps of the NYISO zones: new storage power (MW) and energy (MWh) as one bar per zone,
                      on top of the existing batteries. One scale per map.
  operation_year      top: generation mix of one scenario over the year (daily mean, GW), with the cold-event windows
                      of all scenarios marked. Below: battery charging and discharging in every hour, one row per scenario.
  operation_winter    hourly generation mix in the winter weeks, one row per scenario, the cold-event window shaded.
  event_mix           how the mix changes in a cold event: energy by source inside the event window of each scenario
                      minus the typical winter (first scenario) in the same hours.
  mix_summary.csv     the numbers behind the figures: GWh by source, per scenario, for the year and for the event window.

How the series are built
  nuclear, gas, oil, other   from gen_hourly: primary output by fuel class; oil = oil units + the oil output of dual-fuel units
  renewables                 wind + solar + hydro used (the model has one renewable series per zone)
  battery                    discharge (+) and charge (-) of existing and new batteries (zone_hourly bat_net)
  pumped storage             not written by the models; taken as the rest of the NYCA balance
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
from matplotlib.patches import Patch, Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from model import plot_siting as ps  # noqa: E402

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
NEW_C, EXIST_C = "#257de0", "#b5b4ae"          # new storage / existing batteries on the map
BAR_AT = {"J": (-75.55, 40.05)}                # bar position where the label position of plot_siting leaves too little room above


# ================================================================================================================
# data
# ================================================================================================================
def _read(run_dir, name):
    p = os.path.join(run_dir, name)
    return pd.read_csv(p, parse_dates=[0]) if os.path.exists(p) else None


def load_run(run_dir):
    """dict(sit, meta, scenarios=[(id, probability)], mix={id: hourly frame}, bat={id: hourly battery net by zone})."""
    sit = pd.read_csv(os.path.join(run_dir, "siting.csv"))
    meta = {}
    if os.path.exists(os.path.join(run_dir, "run.json")):
        with open(os.path.join(run_dir, "run.json")) as fh:
            meta = json.load(fh)
    cfg = meta.get("config", {})
    data_dir = cfg.get("data_dir", "data_v4")
    data_dir = data_dir if os.path.isabs(data_dir) else os.path.join(ROOT, data_dir)
    gen = pd.read_excel(os.path.join(data_dir, "GenData_v4.xlsx"), sheet_name="Generators").set_index("gen_id")
    cls = gen.fuel_class

    if meta.get("scenarios"):
        scen = [(d["scenario"], float(d["probability"])) for d in meta["scenarios"]]
        suffix = {s: f"_{s}" for s, _ in scen}
    else:                                                # deterministic run: one scenario, files without a suffix
        s = str(cfg.get("scenario", "S1")); scen = [(s, 1.0)]; suffix = {s: ""}

    mix, bat, dem = {}, {}, {}
    for s, _ in scen:
        zh = _read(run_dir, f"zone_hourly{suffix[s]}.csv.gz"); gh = _read(run_dir, f"gen_hourly{suffix[s]}.csv.gz")
        if zh is None or gh is None:
            raise FileNotFoundError(f"{run_dir}: zone_hourly{suffix[s]}.csv.gz / gen_hourly{suffix[s]}.csv.gz not found")
        ts = pd.DatetimeIndex(zh.iloc[:, 0]); g = gh.iloc[:, 1:]
        oilcol = [c for c in g.columns if c.endswith("_oil")]
        prim = [c for c in g.columns if c not in oilcol]
        c_of = pd.Series({c: cls.get(c, "OTHER") for c in prim})
        m = pd.DataFrame(index=ts)
        m["nuclear"] = g[c_of.index[c_of == "NUC"]].sum(axis=1).values
        m["gas"] = g[c_of.index[c_of.isin(["GAS", "DUAL"])]].sum(axis=1).values
        m["oil"] = (g[c_of.index[c_of == "OIL"]].sum(axis=1) + g[oilcol].sum(axis=1)).values
        m["other"] = g[c_of.index[~c_of.isin(["NUC", "GAS", "DUAL", "OIL"])]].sum(axis=1).values
        m["renewables"] = zh[[f"{z}_re_used" for z in ZONES]].sum(axis=1).values
        m["curtailed"] = zh[[f"{z}_re_curtailed" for z in ZONES]].sum(axis=1).values
        b = zh[[f"{z}_bat_net" for z in ZONES]]; b.columns = ZONES; b.index = ts
        net = b.sum(axis=1).values
        m["battery"] = np.maximum(net, 0.0); m["battery_charge"] = np.minimum(net, 0.0)
        m["unserved"] = zh[[f"{z}_shed" for z in ZONES]].sum(axis=1).values
        m["demand"] = zh[[f"{z}_demand" for z in ZONES]].sum(axis=1).values
        # pumped storage is not written: it is what is left of the NYCA balance (line flows cancel in the sum over zones)
        rest = m.demand - m.unserved - (m.nuclear + m.gas + m.oil + m.other + m.renewables + net)
        rest = rest.where(rest.abs() > 1e-3, 0.0)
        m["pumped"] = np.maximum(rest, 0.0); m["pumped_charge"] = np.minimum(rest, 0.0)
        mix[s] = m; bat[s] = b
        dem[s] = zh[[f"{z}_demand" for z in ZONES]].values
    # cold-event window: first to last hour in which the demand differs from the first scenario
    events = {}
    s0 = scen[0][0]
    for s, _ in scen[1:]:
        d = np.abs(dem[s] - dem[s0]).max(axis=1) > 0.05
        if d.any():
            idx = np.flatnonzero(d); events[s] = (mix[s].index[idx[0]], mix[s].index[idx[-1]])
    return dict(sit=sit, meta=meta, cfg=cfg, scenarios=scen, mix=mix, bat=bat, events=events, run_dir=run_dir)


# ================================================================================================================
# 1. investment on the zone map
# ================================================================================================================
def _map_panel(ax, sit, col_new, col_exist, unit, title, fmt_extra=None):
    ps._geo_zones(ax)
    s = sit.set_index("zone")
    new = s[col_new].reindex(ZONES).fillna(0.0)
    ex = (s[col_exist].reindex(ZONES).fillna(0.0) if col_exist in s.columns else pd.Series(0.0, index=ZONES))
    top = max(float((new + ex).max()), 1e-9)
    H, W = 0.95, 0.2                                   # tallest bar and bar width, in map units (degrees of latitude)
    for z, ((lon, lat), side) in ps.GEO_LABEL.items():
        lon, lat = BAR_AT.get(z, (lon, lat))
        x, y = lon * ps.KX, lat
        ax0, ay0 = ps.GEO_ANCHOR[z]
        if np.hypot(lon - ax0, lat - ay0) > 0.15:          # small zone: bar in empty space, leader line to the zone
            ax.plot([ax0 * ps.KX, x], [ay0, y], color=MUTED, lw=0.7, zorder=4)
            ax.scatter([ax0 * ps.KX], [ay0], s=6, color=MUTED, zorder=4)
        he, hn = H * ex[z] / top, H * new[z] / top
        ax.plot([x - W * 0.9, x + W * 0.9], [y, y], color=INK2, lw=0.8, zorder=6)             # baseline
        if he > 0:
            ax.add_patch(Rectangle((x - W / 2, y), W, he, fc=EXIST_C, ec=SURFACE, lw=0.8, zorder=6))
        if hn > 0:
            ax.add_patch(Rectangle((x - W / 2, y + he), W, hn, fc=NEW_C, ec=SURFACE, lw=0.8, zorder=6))
        val = f"{new[z]:,.0f} {unit}" if new[z] > 0.5 else "–"
        if fmt_extra is not None and new[z] > 0.5:
            val += fmt_extra(s.loc[z])
        ax.text(x, y + he + hn + 0.05, val, fontsize=7.6, color=INK, ha="center", va="bottom", zorder=7, fontweight="bold" if new[z] > 0.5 else None,
                bbox=dict(boxstyle="round,pad=0.12", fc=SURFACE, ec="none", alpha=0.85))
        ax.text(x, y - 0.07, f"$\\bf{{{z}}}$ {ps.ZONE_NAME[z]}", fontsize=6.6, color=INK2, ha="center", va="top", zorder=7,
                bbox=dict(boxstyle="round,pad=0.1", fc=SURFACE, ec="none", alpha=0.8))
    ax.set_xlim(-80.0 * ps.KX, -71.2 * ps.KX); ax.set_ylim(39.85, 46.0)
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(title, loc="left", fontsize=10.5, color=INK, pad=6)
    # scale: a reference bar in the corner
    ref = 10 ** np.floor(np.log10(top)) * (5 if top / 10 ** np.floor(np.log10(top)) >= 5 else (2 if top / 10 ** np.floor(np.log10(top)) >= 2 else 1))
    x0, y0 = -79.6 * ps.KX, 45.05
    ax.add_patch(Rectangle((x0, y0), W, H * ref / top, fc=NEW_C, ec=SURFACE, lw=0.8, zorder=6))
    ax.plot([x0 - W * 0.4, x0 + W * 1.4], [y0, y0], color=INK2, lw=0.8, zorder=6)
    ax.text(x0 + W * 1.7, y0 + H * ref / top / 2, f"{ref:,.0f} {unit}", fontsize=7, color=INK2, va="center")


def plot_investment_map(R, out):
    sit = R["sit"].copy()
    if "existing_battery_mwh" not in sit.columns:      # existing battery energy is not in siting.csv: read it from the data
        d = R["cfg"].get("data_dir", "data_v4"); d = d if os.path.isabs(d) else os.path.join(ROOT, d)
        ex = pd.read_excel(os.path.join(d, "ESSData_v4.xlsx"), sheet_name="Existing")
        e = ex[ex.type == "battery"].set_index("zone").energy_mwh
        sit["existing_battery_mwh"] = sit.zone.map(e).fillna(0.0)
    p, e = sit.power_mw.sum(), sit.energy_mwh.sum()
    fig, axes = plt.subplots(1, 2, figsize=(15.5, 7.4), facecolor=SURFACE)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.07, wspace=0.02)
    _map_panel(axes[0], sit, "power_mw", "existing_battery_mw", "MW", f"Power capacity: {p:,.0f} MW of new storage")
    _map_panel(axes[1], sit, "energy_mwh", "existing_battery_mwh", "MWh", f"Energy capacity: {e:,.0f} MWh of new storage",
               fmt_extra=lambda r: f"\n{r.duration_h:.1f} h")
    name = R["cfg"].get("scenario", "")
    fig.suptitle(f"New storage by NYISO zone   {name}", x=0.012, y=0.965, ha="left", fontsize=13, color=INK, fontweight="bold")
    sub = f"{p:,.0f} MW / {e:,.0f} MWh" + (f", average duration {e / p:.1f} h" if p > 0 else "") + f", in {int((sit.power_mw > 0.5).sum())} zone(s)"
    fig.text(0.012, 0.915, sub, fontsize=9.5, color=INK2, ha="left")
    fig.legend(handles=[Patch(fc=NEW_C, ec=SURFACE, label="New storage"), Patch(fc=EXIST_C, ec=SURFACE, label="Existing batteries (incl. committed)")],
               loc="lower left", bbox_to_anchor=(0.012, 0.012), ncol=2, frameon=False, fontsize=8.5)
    fig.text(0.99, 0.02, "Bar height: one scale per map (reference bar top left). Zone outlines are approximate (county based).",
             fontsize=7, color=MUTED, ha="right")
    return _save(fig, out, "investment_map")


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
def _save(fig, out, name):
    os.makedirs(out, exist_ok=True)
    p = os.path.join(out, name + ".png")
    fig.savefig(p, dpi=170, facecolor=SURFACE); fig.savefig(os.path.join(out, name + ".pdf"), facecolor=SURFACE)
    plt.close(fig)
    return p


def plot_all(run_dir, out=None, year_scenario=None, winter=None):
    """All figures of one run folder. Returns the list of png files."""
    R = load_run(run_dir)
    out = out or os.path.join(run_dir, "figures")
    files = [plot_investment_map(R, out), plot_operation_year(R, out, year_scenario), plot_operation_winter(R, out, winter), plot_event_mix(R, out)]
    os.makedirs(out, exist_ok=True)
    event_table(R).round(3).to_csv(os.path.join(out, "mix_summary.csv"), index=False)
    return [f for f in files if f]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", help="result folder of a model run")
    ap.add_argument("--out", default=None, help="folder for the figures (default: <run_dir>/figures)")
    ap.add_argument("--year-scenario", default=None, help="scenario of the top panel of operation_year (default: the first)")
    ap.add_argument("--winter", nargs=2, metavar=("START", "END"), default=None, help="dates of operation_winter, e.g. 2030-01-15 2030-02-20")
    a = ap.parse_args()
    for f in plot_all(a.run_dir, a.out, a.year_scenario, a.winter):
        print(f)


if __name__ == "__main__":
    main()
