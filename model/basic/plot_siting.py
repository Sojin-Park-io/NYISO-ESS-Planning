"""
plot_siting.py -- NYISO zonal map of the storage siting and sizing result.

Called automatically at the end of every model run (model/basic/deterministic.py). Also usable on its own:

    python -m model.basic.plot_siting results/DET_S1_base_...              # one run  -> <run>/siting_map.png/.pdf
    python -m model.basic.plot_siting results/DET_S1_... results/DET_S4_... --out results/compare.png   # side by side
    python -m model.basic.plot_siting results/DET_S1_... --style schematic                             # box diagram

Two styles
  geo        (default) NYISO zone map A-K, from data_raw/gis/nyiso_zones_approx.geojson
             (zones built from county outlines by scripts/build_zone_map.py; borders are approximate)
  schematic  zones as boxes in a network diagram (used if the geojson is missing)

What the map shows
  - new storage as a bubble: area = power (MW, same scale in every panel), colour = duration (h),
    label "MW | h | MWh"
  - policy goal and existing storage (ex. bat, ex. PS) as a grey note per zone
  - transmission links: width = limit (MW); orange = at >= 95 % of its limit in >= 10 % of hours
    (geo: the list of those links is printed in the legend; schematic: labelled on the link)
Inputs read from the run folder: siting.csv, line_util.csv, run.json.
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, Normalize  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Polygon as MplPolygon  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ZONES_GEOJSON = os.path.join(HERE, "..", "..", "data_raw", "gis", "nyiso_zones_approx.geojson")

ZONE_NAME = {"A": "West", "B": "Genesee", "C": "Central", "D": "North", "E": "Mohawk Valley", "F": "Capital",
             "G": "Hudson Valley", "H": "Millwood", "I": "Dunwoodie", "J": "New York City", "K": "Long Island"}

# colours: blue sequential ramp (steps 250 -> 700) for duration; neutrals for structure; orange for congested links
RAMP = ["#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
CMAP = LinearSegmentedColormap.from_list("duration", RAMP)
INK, INK2, MUTED = "#0b0b0b", "#52514e", "#898781"
BOX_FILL, BOX_EDGE, LINE_C, CONG_C, SURFACE = "#f0efec", "#c9c8c3", "#b5b4ae", "#eb6834", "#fcfcfb"
ZONE_FILL, ZONE_FILL_DS = "#e6e5e1", "#d6d5d0"   # upstate / downstate (F-K) fill, as on the NYISO map
DUR_NORM = Normalize(2.0, 10.0)                   # duration range of the cost data (2-10 h)
MW_REF, AREA_REF = 2000.0, 2600.0                 # a 2,000 MW bubble has marker area AREA_REF (pt^2), in every panel
CONG_SHARE = 0.10

# ---------------------------------------------------------------- geo layout (lon, lat)
KX = np.cos(np.radians(42.7))                     # equirectangular projection: x = lon * cos(42.7 deg), y = lat
# point inside each zone (link ends, leader start)
GEO_ANCHOR = {"A": (-78.75, 42.62), "B": (-77.72, 42.62), "C": (-76.2, 42.55), "D": (-73.95, 44.62),
              "E": (-75.0, 43.25), "F": (-73.95, 42.95), "G": (-74.1, 41.45), "H": (-73.72, 41.24),
              "I": (-73.84, 40.99), "J": (-73.95, 40.7), "K": (-73.05, 40.82)}
# where the zone's label block (and bubble) goes, and which side the text sits on: "b"elow, "r"ight, "l"eft
# zones too small for a label (B, H, I, J, K) get a callout in empty space with a leader line
GEO_LABEL = {"A": ((-78.75, 42.62), "b"), "B": ((-77.6, 43.55), "r"), "C": ((-76.2, 42.62), "b"),
             "D": ((-73.95, 44.68), "b"), "E": ((-75.45, 44.05), "b"), "F": ((-73.95, 43.15), "b"),
             "G": ((-74.8, 41.95), "b"), "H": ((-72.75, 41.95), "r"), "I": ((-72.75, 41.42), "r"),
             "J": ((-74.85, 40.4), "l"), "K": ((-72.4, 40.38), "r")}


def _load(run_dir):
    sit = pd.read_csv(os.path.join(run_dir, "siting.csv"))
    lu = pd.read_csv(os.path.join(run_dir, "line_util.csv")) if os.path.exists(os.path.join(run_dir, "line_util.csv")) else None
    meta = {}
    if os.path.exists(os.path.join(run_dir, "run.json")):
        with open(os.path.join(run_dir, "run.json")) as fh:
            meta = json.load(fh)
    return sit, lu, meta


def _note(s, z):
    """'goal 500, ex. bat 10, ex. PS 1,160 MW' for a zone (empty if nothing)."""
    if z not in s.index:
        return ""
    ex = []
    if s.loc[z].get("goal_mw", 0) > 0:
        ex.append(f"goal {s.loc[z, 'goal_mw']:.0f}")
    if s.loc[z].get("existing_battery_mw", 0) > 0:
        ex.append(f"ex. bat {s.loc[z, 'existing_battery_mw']:.0f}")
    if s.loc[z].get("existing_ps_mw", 0) > 0:
        ex.append(f"ex. PS {s.loc[z, 'existing_ps_mw']:,.0f}")
    return ", ".join(ex) + " MW" if ex else ""


def _bubble(ax, x, y, row):
    area = AREA_REF * row.power_mw / MW_REF
    ax.scatter([x], [y], s=area, color=CMAP(DUR_NORM(row.duration_h)), edgecolor=SURFACE, linewidth=1.5, zorder=6)
    return np.sqrt(area / np.pi)                   # radius in points


def _congested(lu):
    if lu is None:
        return []
    c = lu[lu.share_hours_ge95 >= CONG_SHARE].sort_values("share_hours_ge95", ascending=False)
    return [f"{r.line_id} {r.from_zone}-{r.to_zone}  {r.share_hours_ge95:.0%}" for r in c.itertuples()]


def _links(ax, lu, pos, label):
    if lu is None:
        return
    pairs = {}
    for _, r in lu.iterrows():
        pairs.setdefault(tuple(sorted((r.from_zone, r.to_zone))), []).append(r)
    for (a, b), rs in pairs.items():
        (x0, y0), (x1, y1) = pos[a], pos[b]
        d = np.array([x1 - x0, y1 - y0]); n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9)
        offs = np.linspace(-0.04, 0.04, len(rs)) * (2 if label else 1) if len(rs) > 1 else [0.0]
        labels = []
        for r, o in zip(rs, offs):
            cong = r.share_hours_ge95 >= CONG_SHARE
            lw = (1.0 + 3.0 * min(max(r.limit_fwd_mw, r.limit_rev_mw), 8000) / 8000) * (1 if label else 0.7)
            ax.plot([x0 + o * n[0], x1 + o * n[0]], [y0 + o * n[1], y1 + o * n[1]], color=CONG_C if cong else LINE_C,
                    lw=lw, solid_capstyle="round", zorder=3 if cong else 2.5, alpha=1 if (cong or label) else 0.8)
            if cong:
                labels.append(f"{r.line_id} {r.share_hours_ge95:.0%}")
        if labels and label:
            mx, my = (x0 + x1) / 2 + 0.3 * n[0], (y0 + y1) / 2 + 0.3 * n[1]
            ax.text(mx, my, "\n".join(labels), fontsize=6.5, color=INK2, ha="center", va="center", zorder=5,
                    bbox=dict(boxstyle="round,pad=0.15", fc=SURFACE, ec="none", alpha=0.9))


# ---------------------------------------------------------------- geo style
def _geo_zones(ax):
    with open(ZONES_GEOJSON) as fh:
        gj = json.load(fh)
    for f in gj["features"]:
        z = f["properties"]["zone"]
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for p in polys:
            xy = np.array(p[0]); xy[:, 0] *= KX
            ax.add_patch(MplPolygon(xy, closed=True, fc=ZONE_FILL_DS if z >= "F" else ZONE_FILL, ec="white", lw=1.4, zorder=1))


def _geo_labels(ax, sit):
    s = sit.set_index("zone")
    for z, ((lon, lat), side) in GEO_LABEL.items():
        x, y = lon * KX, lat
        ax0, ay0 = GEO_ANCHOR[z]
        if (lon, lat) != (ax0, ay0) and np.hypot(lon - ax0, lat - ay0) > 0.15:   # callout: leader from the zone
            ax.plot([ax0 * KX, x], [ay0, y], color=MUTED, lw=0.7, zorder=4)
            ax.scatter([ax0 * KX], [ay0], s=6, color=MUTED, zorder=4)
        new = s.loc[z] if (z in s.index and s.loc[z, "power_mw"] > 1e-3) else None
        r = _bubble(ax, x, y, new) if new is not None else 3.0
        lines = [f"$\\bf{{{z}}}$  {ZONE_NAME[z]}"]
        if new is not None:
            lines.append(f"{new.power_mw:,.0f} MW | {new.duration_h:.1f} h | {new.energy_mwh:,.0f} MWh")
        note = _note(s, z)
        txt = "\n".join(lines)
        if side == "b":
            off, ha, va = (0, -(r + 3)), "center", "top"
        elif side == "r":
            off, ha, va = (r + 4, 0), "left", "center"
        else:
            off, ha, va = (-(r + 4), 0), "right", "center"
        ax.annotate(txt, (x, y), xytext=off, textcoords="offset points", fontsize=7, color=INK, ha=ha, va=va,
                        zorder=7, linespacing=1.35, bbox=dict(boxstyle="round,pad=0.2", fc=SURFACE, ec="none", alpha=0.85))
        if note:   # muted line under the block
            h = 11.5 * len(lines) + 3
            dy = off[1] - h if side == "b" else -(h / 2 + 4)
            ax.annotate(note, (x, y), xytext=(off[0], dy), textcoords="offset points", fontsize=5.8, color=MUTED,
                        ha=ha, va="top", zorder=7)


def _draw_geo(ax, sit, lu):
    _geo_zones(ax)
    pos = {z: (lon * KX, lat) for z, (lon, lat) in GEO_ANCHOR.items()}
    _links(ax, lu, pos, label=False)
    _geo_labels(ax, sit)
    ax.set_xlim(-80.0 * KX, -71.2 * KX); ax.set_ylim(39.95, 45.25)


# ---------------------------------------------------------------- schematic style
ZONE_POS = {"A": (1.0, 5.4), "B": (2.9, 5.9), "C": (4.8, 5.6), "D": (6.4, 8.6), "E": (6.2, 6.6),
            "F": (8.3, 6.3), "G": (7.9, 4.5), "H": (8.1, 3.3), "I": (8.35, 2.1), "J": (7.0, 0.8), "K": (9.9, 1.1)}
BUBBLE_AT = {"A": (0.0, -1.05, "r"), "B": (0.0, -1.05, "r"), "C": (0.0, -1.05, "r"), "D": (1.05, 0.0, "r"),
             "E": (-1.15, 0.55, "l"), "F": (1.1, 0.0, "r"), "G": (-1.2, 0.0, "l"), "H": (-1.2, 0.0, "l"),
             "I": (-1.25, 0.15, "l"), "J": (-1.2, 0.0, "l"), "K": (0.0, -1.05, "r")}


def _draw_schematic(ax, sit, lu):
    _links(ax, lu, ZONE_POS, label=True)
    s = sit.set_index("zone")
    for z, (x, y) in ZONE_POS.items():
        ax.add_patch(FancyBboxPatch((x - 0.72, y - 0.4), 1.44, 0.8, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc=BOX_FILL, ec=BOX_EDGE, lw=1.0, zorder=2))
        ax.text(x, y + 0.2, z, fontsize=11, fontweight="bold", color=INK, ha="center", va="center", zorder=3)
        ax.text(x, y - 0.04, ZONE_NAME[z], fontsize=6.5, color=INK2, ha="center", va="center", zorder=3)
        note = _note(s, z)
        if note:
            ax.text(x, y - 0.26, note, fontsize=5.2, color=MUTED, ha="center", va="center", zorder=3)
    for _, r in sit[sit.power_mw > 1e-3].iterrows():
        x, y = ZONE_POS[r.zone]
        dx, dy, side = BUBBLE_AT[r.zone]
        bx, by = x + dx, y + dy
        ax.plot([x, bx], [y, by], color=MUTED, lw=0.6, zorder=1.5)
        rad = _bubble(ax, bx, by, r)
        ax.annotate(f"{r.power_mw:,.0f} MW | {r.duration_h:.1f} h\n{r.energy_mwh:,.0f} MWh", (bx, by),
                    xytext=((rad + 4) if side == "r" else -(rad + 4), 0), textcoords="offset points",
                    fontsize=7, color=INK, ha="left" if side == "r" else "right", va="center", zorder=7,
                    bbox=dict(boxstyle="round,pad=0.2", fc=SURFACE, ec="none", alpha=0.85))
    ax.set_xlim(0.0, 11.6); ax.set_ylim(-0.6, 9.4)


# ---------------------------------------------------------------- common
def _style(style):
    if style == "auto":
        return "geo" if os.path.exists(ZONES_GEOJSON) else "schematic"
    return style


def draw(ax, run_dir, title=None, style="auto"):
    sit, lu, meta = _load(run_dir)
    style = _style(style)
    ax.set_facecolor(SURFACE)
    (_draw_geo if style == "geo" else _draw_schematic)(ax, sit, lu)
    ax.set_aspect("equal"); ax.axis("off")
    cfg = meta.get("config", {})
    p, e = sit.power_mw.sum(), sit.energy_mwh.sum()
    head = title or f"{cfg.get('scenario', '')}  new storage {p:,.0f} MW / {e:,.0f} MWh" + (f" ({e / p:.1f} h)" if p > 0 else "")
    ax.set_title(head, loc="left", fontsize=10, color=INK, pad=4)
    sub = []
    if meta:
        sub.append(f"investment {meta.get('investment', 0) / 1e6:,.0f} M$/yr, generation {meta.get('generation', 0) / 1e9:,.2f} B$/yr, "
                   f"unserved {meta.get('shedding', 0) / 1e6:,.0f} M$/yr")
        if cfg.get("horizon"):
            sub.append(f"horizon {cfg['horizon'][0]} + {cfg['horizon'][1]} d (cost scaled to a year)")
    ax.text(0.0, 1.0, "\n".join(sub), transform=ax.transAxes, fontsize=6.5, color=INK2, ha="left", va="top")
    if style == "geo":
        cong = _congested(lu)
        if cong:
            ax.text(0.0, 0.02, "links at >= 95% of limit (share of hours)\n" + "\n".join(cong), transform=ax.transAxes,
                    fontsize=6.3, color=INK2, ha="left", va="bottom", linespacing=1.4)
    return style


def _legend(fig, rect=(0.84, 0.08, 0.15, 0.84)):
    """Legend column at the right: duration colour bar, bubble sizes, link key."""
    lax = fig.add_axes(rect); lax.axis("off"); lax.set_xlim(0, 1); lax.set_ylim(0, 1)
    l, b, w, h = rect
    cax = fig.add_axes([l + 0.01, b + h * 0.62, 0.012, h * 0.3])
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=DUR_NORM, cmap=CMAP), cax=cax)
    cb.set_label("new storage duration (h)", fontsize=7.5, color=INK2); cb.ax.tick_params(labelsize=7, colors=INK2)
    cb.outline.set_visible(False)
    lax.text(0.0, 0.55, "new storage power", fontsize=7.5, color=INK2, va="bottom")
    for k, mw in enumerate((250, 1000, 2000)):
        yy = 0.49 - 0.1 * k
        lax.scatter([0.24], [yy], s=AREA_REF * mw / MW_REF, color=RAMP[4], edgecolor=SURFACE, lw=1.5, clip_on=False)
        lax.text(0.52, yy, f"{mw:,} MW", fontsize=7, color=INK, va="center")
    for k, (c, t) in enumerate([(LINE_C, "link (width = limit)"), (CONG_C, f"link at >= 95% of limit\nin >= {CONG_SHARE:.0%} of hours")]):
        yy = 0.13 - 0.09 * k
        lax.plot([0.0, 0.22], [yy, yy], color=c, lw=2.5)
        lax.text(0.3, yy, t, fontsize=7, color=INK, va="center")


def _footer(style):
    return ("zone borders approximate (built from county outlines, data_raw/gis); links drawn between zone points"
            if style == "geo" else "schematic zone layout (not to scale)")


def plot_siting(run_dir, out=None, style="auto"):
    """Draw one run's siting map; saves <run_dir>/siting_map.png and .pdf. Returns the png path."""
    fig = plt.figure(figsize=(11.5, 8.2), facecolor=SURFACE)
    ax = fig.add_axes([0.01, 0.03, 0.82, 0.92])
    st = draw(ax, run_dir, style=style)
    _legend(fig)
    fig.text(0.01, 0.005, _footer(st), fontsize=6.5, color=MUTED)
    out = out or os.path.join(run_dir, "siting_map.png")
    fig.savefig(out, dpi=200, facecolor=SURFACE); fig.savefig(os.path.splitext(out)[0] + ".pdf", facecolor=SURFACE)
    plt.close(fig)
    return out


def plot_compare(run_dirs, out, titles=None, style="auto"):
    """Several runs side by side (e.g. S1-S4) on the same bubble and colour scales."""
    n = len(run_dirs); cols = 2 if n > 1 else 1; rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(9.5 * cols + 2.2, 7.6 * rows), facecolor=SURFACE, squeeze=False)
    fig.subplots_adjust(left=0.01, right=0.88, top=0.97, bottom=0.03, wspace=0.03, hspace=0.06)
    st = style
    for k, (ax, d) in enumerate(zip(axes.flat, run_dirs)):
        st = draw(ax, d, title=None if not titles else titles[k], style=style)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    _legend(fig, rect=(0.885, 0.3, 0.11, 0.4))
    fig.text(0.01, 0.005, _footer(st) + "; bubble area uses the same MW scale in every panel", fontsize=7, color=MUTED)
    fig.savefig(out, dpi=170, facecolor=SURFACE); fig.savefig(os.path.splitext(out)[0] + ".pdf", facecolor=SURFACE)
    plt.close(fig)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--out", help="output file for a comparison of several runs")
    ap.add_argument("--style", choices=["auto", "geo", "schematic"], default="auto")
    a = ap.parse_args()
    if len(a.run_dirs) == 1 and not a.out:
        print(plot_siting(a.run_dirs[0], style=a.style))
    else:
        print(plot_compare(a.run_dirs, a.out or "siting_compare.png", style=a.style))


if __name__ == "__main__":
    main()
