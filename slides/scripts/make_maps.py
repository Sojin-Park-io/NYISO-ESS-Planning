"""NYISO zonal maps for the dataset-building slides (steps 01-07).

Run from anywhere:  python slides/scripts/make_maps.py
Writes slides/figures/step1.png ... step7.png. See slides/README.md.
"""
import json, os
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
import matplotlib.patheffects
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle, FancyBboxPatch, Wedge
from matplotlib.offsetbox import OffsetImage, AnnotationBbox
from matplotlib.colors import LinearSegmentedColormap, Normalize

plt.rcParams["font.family"] = "Liberation Sans"
REPO = Path(__file__).resolve().parents[2]
CSV = f"{REPO}/data_v3/csv"
OUT = REPO / "slides" / "figures"
os.makedirs(OUT, exist_ok=True)

ORANGE, SLATE, TAN, LIGHT, AMBER = "#BF5700", "#333F48", "#E6E1DC", "#FBF1EA", "#F8971F"
UP_FILL, DS_FILL, MUTED = "#EDE9E4", "#DCD5CD", "#8A857F"
GREY_FILL = "#E3E1DE"
KX = np.cos(np.radians(42.7))
Z = list("ABCDEFGHIJK")

# node = where the zone's marker sits; small zones get an offset node with a leader line
ANCHOR = {"A": (-78.75, 42.62), "B": (-77.72, 42.62), "C": (-76.2, 42.55), "D": (-73.95, 44.62),
          "E": (-75.0, 43.25), "F": (-73.95, 42.95), "G": (-74.1, 41.45), "H": (-73.72, 41.24),
          "I": (-73.84, 40.99), "J": (-73.95, 40.7), "K": (-73.05, 40.82)}
NODE = {"A": (-78.75, 42.62), "B": (-77.84, 42.72), "C": (-76.45, 42.72), "D": (-74.0, 44.58),
        "E": (-75.15, 43.5), "F": (-73.85, 43.22), "G": (-74.4, 41.62), "H": (-73.25, 41.4),
        "I": (-73.42, 41.08), "J": (-74.3, 40.45), "K": (-72.95, 40.84)}
ANCHOR = dict(NODE); ANCHOR.update({"H": (-73.72, 41.26), "I": (-73.8, 40.99), "J": (-73.95, 40.68)})
P = {z: (lon * KX, lat) for z, (lon, lat) in NODE.items()}
PA = {z: (lon * KX, lat) for z, (lon, lat) in ANCHOR.items()}

geo = json.load(open(f"{REPO}/data_raw/gis/nyiso_zones_approx.geojson"))
polys = {}
for f in geo["features"]:
    z = f["properties"]["zone"]
    g = f["geometry"]
    parts = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    polys[z] = [np.array(p[0]) * [KX, 1] for p in parts]

# ------------------------------------------------------------------ data
tgt = pd.read_csv(f"{CSV}/DemData_v3__Targets2030.csv").set_index("zone")
peak = tgt["winter_cp_mw_2030_31"]
agg = pd.read_csv(f"{CSV}/GenAgg_v3__GenAgg.csv")
agg = pd.read_excel(REPO / "data_v4" / "GenData_v4.xlsx", "Generators")
th = agg.pivot_table(index="zone", columns="fuel_class", values="pmax_winter_mw", aggfunc="sum").reindex(Z).fillna(0)
cap = pd.read_csv(f"{CSV}/REData_v3__Capacity.csv")
re = cap[cap.scenario == "firm_2030"].pivot_table(index="zone", columns="tech", values="capacity_mw").reindex(Z).fillna(0)
mix = pd.DataFrame({"Nuclear": th.get("NUC", 0), "Gas": th.get("GAS", 0), "Dual fuel (gas/oil)": th.get("DUAL", 0),
                    "Oil": th.get("OIL", 0), "Hydro": re["HYD"], "Wind": re["LBW"] + re["OSW"], "Solar": re["UPV"],
                    "Other": th.get("OTHER", 0)})
MIXC = {"Nuclear": "#6E5A8C", "Gas": AMBER, "Dual fuel (gas/oil)": ORANGE, "Oil": "#6B3A1E", "Hydro": "#3D7FB0",
        "Wind": "#5FA8A0", "Solar": "#F2C94C", "Other": "#B5B0A9"}
lines = pd.read_excel(REPO / "data_v4" / "NetData_v4.xlsx", "Lines")   # 14 lines: L01-L12 existing, N01-N02 Propel NY
lines["new"] = lines.line_id.str.startswith("N")

# ------------------------------------------------------------------ helpers
W, H = 4.6, 3.45
XLIM = (-79.95 * KX, -71.65 * KX)
YLIM = (39.85, 45.1)


def base(fill=None, alpha=1.0, edge="white"):
    fig = plt.figure(figsize=(W, H), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(*XLIM); ax.set_ylim(*YLIM); ax.set_aspect("equal"); ax.axis("off")
    for z in Z:
        c = fill[z] if fill is not None else GREY_FILL
        for xy in polys[z]:
            ax.add_patch(Polygon(xy, closed=True, fc=c, ec=edge, lw=1.0, alpha=alpha, zorder=1))
    return fig, ax


def leaders(ax, zones=Z, color="#9C968F", alpha=1.0):
    for z in zones:
        (x0, y0), (x1, y1) = PA[z], P[z]
        if np.hypot(x1 - x0, y1 - y0) > 0.1:
            ax.plot([x0, x1], [y0, y1], color=color, lw=0.6, alpha=alpha, zorder=4)
            ax.add_patch(Circle((x0, y0), 0.035, fc=color, ec="none", alpha=alpha, zorder=4))


def nodes(ax, r=0.14, fc=SLATE, alpha=1.0, fs=7.5, zones=Z):
    for z in zones:
        x, y = P[z]
        ax.add_patch(Circle((x, y), r, fc=fc, ec="white", lw=0.8, alpha=alpha, zorder=8))
        ax.text(x, y - 0.005, z, ha="center", va="center", fontsize=fs, color="white", fontweight="bold",
                alpha=alpha, zorder=9)


def save(fig, name):
    fig.savefig(f"{OUT}/{name}.png", transparent=True)
    plt.close(fig)


def load_fill():
    cmap = LinearSegmentedColormap.from_list("ld", [LIGHT, "#F6C79A", AMBER, ORANGE, "#7A3800"])
    norm = Normalize(0, 8000)
    return {z: cmap(norm(peak[z])) for z in Z}, cmap, norm


def pies(ax, alpha=1.0, scale=1.0):
    tot = mix.sum(axis=1)
    for z in Z:
        if tot[z] <= 0:
            continue
        x, y = P[z]
        r = scale * 0.045 * np.sqrt(tot[z] / 100.0) / 2.2
        r = max(r, 0.09)
        a0 = 90
        for k, v in mix.loc[z].items():
            if v <= 0:
                continue
            a1 = a0 - 360 * v / tot[z]
            ax.add_patch(Wedge((x, y), r, a1, a0, fc=MIXC[k], ec="white", lw=0.35, alpha=alpha, zorder=7))
            a0 = a1


def tx(ax, alpha=1.0, color=SLATE, labels=True):
    for _, l in lines.iterrows():
        (x0, y0), (x1, y1) = P[l.from_zone], P[l.to_zone]
        lw = 0.6 + 3.2 * l.limit_fwd_winter_mw / 8450
        if l.new:   # Propel NY: dashed orange, shifted beside the existing line of the same zone pair
            dx, dy = x1 - x0, y1 - y0
            n = np.hypot(dx, dy); ox, oy = -dy / n * 0.075, dx / n * 0.075
            k = 1 if l.line_id == "N01" else -1
            ax.plot([x0 + k * ox, x1 + k * ox], [y0 + k * oy, y1 + k * oy], color=ORANGE, lw=lw, alpha=alpha,
                    ls=(0, (2.2, 1.4)), zorder=6)
        else:
            ax.plot([x0, x1], [y0, y1], color=color, lw=lw, alpha=alpha, solid_capstyle="round", zorder=6)
    if labels:
        lab = {"L05": ("Central East\n3,885 MW", (0.18, 0.12), "left"),
               "L10": ("Dunwoodie S.\n4,225 MW", (-0.12, 0.0), "right"),
               "L11": ("ConEd–LIPA\n1,293 MW", (0.1, 0.17), "left"),
               "L01": ("Dysinger E.\n1,900 MW", (0.0, 0.28), "center")}
        for lid, (t, (dx, dy), ha) in lab.items():
            l = lines.set_index("line_id").loc[lid]
            (x0, y0), (x1, y1) = P[l.from_zone], P[l.to_zone]
            ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, t, fontsize=6.44, color=SLATE, ha=ha, va="center",
                    zorder=10, linespacing=1.05,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85))
        newmw = lines.loc[lines.new, "limit_fwd_winter_mw"].sum()
        ax.text(P["K"][0] - 0.75, 40.08, f"Propel NY (new, 2030)\n+{newmw:,.0f} MW", fontsize=6.44,
                color=ORANGE, ha="left", va="center", zorder=10, linespacing=1.05, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85))


def frame_note(ax, x, y, text, color=MUTED, fs=6, ha="left"):
    ax.text(x, y, text, fontsize=fs, color=color, ha=ha, va="top", zorder=10, linespacing=1.2)



# label text placed next to each node (offset in map units, alignment)
LAB = {"A": ((0, -0.2), "center"), "B": ((0, -0.2), "center"), "C": ((0, -0.2), "center"),
       "D": ((0, -0.2), "center"), "E": ((0, -0.2), "center"), "F": ((0, -0.2), "center"),
       "G": ((0, -0.2), "center"), "H": ((0.15, 0), "left"), "I": ((0.15, 0), "left"),
       "J": ((-0.15, 0), "right"), "K": ((0.15, 0), "left")}
NAMES = {"A": "West", "B": "Genesee", "C": "Central", "D": "North", "E": "Mohawk V.", "F": "Capital",
         "G": "Hudson V.", "H": "Millwood", "I": "Dunwood", "J": "NYC", "K": "Long Island"}


def side_text(ax, z, t, fs=7, color=SLATE, bold=False, k=1.0):
    (dx, dy), ha = LAB[z]
    ax.text(P[z][0] + dx * k, P[z][1] + dy * k, t, fontsize=fs, color=color, ha=ha, va="center", zorder=9,
            fontweight="bold" if bold else "normal")


def letters(ax, color=SLATE, fs=7.5, zones=Z):
    """zone letter only, no circle (used when the step draws its own markers)"""
    for z in zones:
        side_text(ax, z, z, fs=fs, color=color, bold=True)


def legend_title(ax, y, t):
    ax.text(-79.75 * KX, y, t, fontsize=7, color=SLATE, zorder=9)


# ------------------------------------------------------------------ step 1: zones
fig, ax = base()
leaders(ax); nodes(ax)
for z in Z:
    side_text(ax, z, NAMES[z], fs=6.6)
save(fig, "step1")

# ------------------------------------------------------------------ step 2: load (only coloured map)
fill, cmap, norm = load_fill()
fig, ax = base(fill)
leaders(ax); nodes(ax)
for z in Z:
    v = peak[z]
    side_text(ax, z, f"{v/1000:.1f} GW" if v >= 1000 else f"{v:,.0f} MW", fs=6.9, bold=(z == "J"))
x0, y0, w = -79.7 * KX, 41.35, 1.6
for i in range(60):
    ax.add_patch(plt.Rectangle((x0 + w * i / 60, y0), w / 60 + 0.002, 0.13, fc=cmap(i / 59), ec="none", zorder=9))
ax.text(x0, y0 + 0.22, "2030 winter peak load by zone", fontsize=7, color=SLATE, zorder=9)
ax.text(x0, y0 - 0.1, "0", fontsize=6.4, color=MUTED, va="top", zorder=9)
ax.text(x0 + w, y0 - 0.1, "8 GW", fontsize=6.4, color=MUTED, va="top", ha="right", zorder=9)
save(fig, "step2")

# ------------------------------------------------------------------ step 3: generators (pies beside the standard zone markers)
fig, ax = base()
leaders(ax)
tot = mix.sum(axis=1)
for z in Z:
    if tot[z] <= 0:
        continue
    r = max(0.045 * np.sqrt(tot[z] / 100.0) / 2.2, 0.08)
    (dx, dy), ha = LAB[z]
    ux, uy = (np.sign(dx), 0) if dx else (0, -1)
    cx, cy = P[z][0] + ux * (0.14 + r + 0.03), P[z][1] + uy * (0.14 + r + 0.03)
    a0 = 90
    for kk, v in mix.loc[z].items():
        if v <= 0:
            continue
        a1 = a0 - 360 * v / tot[z]
        ax.add_patch(Wedge((cx, cy), r, a1, a0, fc=MIXC[kk], ec="white", lw=0.35, zorder=7))
        a0 = a1
nodes(ax)
for i, (kk, c) in enumerate(MIXC.items()):
    col, row = i % 2, i // 2
    x = -79.75 * KX + col * 1.3
    y = 41.62 - row * 0.2
    ax.add_patch(Circle((x + 0.05, y), 0.05, fc=c, ec="none", zorder=9))
    ax.text(x + 0.14, y, kk, fontsize=6.6, color=SLATE, va="center", zorder=9)
legend_title(ax, 41.88, "2030 capacity mix (pie size ~ MW)")
save(fig, "step3")

# ------------------------------------------------------------------ step 4: transmission
fig, ax = base()
leaders(ax); tx(ax); nodes(ax)
ax.text(-79.75 * KX, 41.75, "14 inter-zonal links (line width ~ MW limit)\n+ 4 interface-group limits",
        fontsize=7, color=SLATE, va="top", zorder=9, linespacing=1.25)
y = 41.25
ax.plot([-79.7 * KX, -79.7 * KX + 0.3], [y, y], color=SLATE, lw=1.6, zorder=9)
ax.text(-79.7 * KX + 0.4, y, "existing (12)", fontsize=6.6, color=SLATE, va="center", zorder=9)
ax.plot([-79.7 * KX, -79.7 * KX + 0.3], [y - 0.2, y - 0.2], color=ORANGE, lw=1.6, ls=(0, (2.2, 1.4)), zorder=9)
ax.text(-79.7 * KX + 0.4, y - 0.2, "Propel NY, new in 2030 (2)", fontsize=6.6, color=SLATE, va="center", zorder=9)
save(fig, "step4")

# ------------------------------------------------------------------ step 5: policies (plain grey map + text boxes)
fig, ax = base()
leaders(ax); nodes(ax)


def box(x, y, title, val, w=2.2, ha="left"):
    h = 0.44
    xx = x if ha == "left" else x - w
    ax.add_patch(FancyBboxPatch((xx, y - h / 2), w, h, boxstyle="round,pad=0.03,rounding_size=0.06", fc="white",
                                ec=ORANGE, lw=0.9, zorder=11))
    ax.text(xx + 0.08, y + 0.08, title, fontsize=6.4, color=MUTED, va="center", zorder=12)
    ax.text(xx + 0.08, y - 0.1, val, fontsize=8.6, color=ORANGE, va="center", fontweight="bold", zorder=12)


x0 = -79.75 * KX
box(x0, 44.62, "NY storage goal (new bulk)", "≥ 3,000 MW by 2030")
box(x0, 44.02, "CLCPA (sensitivity case)", "70% renewable by 2030")
box(P["J"][0] - 0.22, P["J"][1], "DEC Peaker Rule (Zone J)", "29 units, −652 MW", w=1.75, ha="right")
save(fig, "step5")

# ------------------------------------------------------------------ step 6: ESS (one large icon top-left)
batt = plt.imread(OUT / "icons" / "ess_orange.png")
fig, ax = base()
leaders(ax); nodes(ax)
cx, cy = -78.75 * KX, 44.3
ax.add_patch(Circle((cx, cy), 0.36, fc="#FBE3CF", ec=ORANGE, lw=1.2, zorder=8))
ax.add_artist(AnnotationBbox(OffsetImage(batt, zoom=0.058), (cx, cy), frameon=False, zorder=9))
ax.text(cx + 0.46, cy + 0.11, "Candidate:", fontsize=7.6, color=SLATE, fontweight="bold", va="center", zorder=9)
ax.text(cx + 0.46, cy - 0.12, "Li-ion battery", fontsize=7.6, color=SLATE, fontweight="bold", va="center", zorder=9)
save(fig, "step6")

# ------------------------------------------------------------------ step 7: winter storms (added S4 demand by zone)
b = pd.read_csv(f"{CSV}/DemData_v3__Demand_2030.csv", parse_dates=["timestamp"]).set_index("timestamp")
d = pd.read_csv(f"{CSV}/DemData_v3__Demand_2030_S4.csv", parse_dates=["timestamp"]).set_index("timestamp")
ex = ((d[Z] - b[Z]).clip(lower=0).sum() / 1000).round(0)
cmap = LinearSegmentedColormap.from_list("w", ["#E9EFF5", "#A9C1D9", "#5F86AE", "#2F5B85", "#1B3A5C"])
norm = Normalize(0, 480)
fill = {z: cmap(norm(ex[z])) for z in Z}
fig, ax = base(fill)
leaders(ax); nodes(ax)
for z in Z:
    side_text(ax, z, f"+{ex[z]:.0f}", fs=6.9, bold=(z == "J"))
x0, y0, w = -79.7 * KX, 41.35, 1.6
for i in range(60):
    ax.add_patch(plt.Rectangle((x0 + w * i / 60, y0), w / 60 + 0.002, 0.13, fc=cmap(i / 59), ec="none", zorder=9))
ax.text(x0, y0 + 0.42, "Added demand in S4 vs. S1 (GWh)", fontsize=7, color=SLATE, zorder=9)
ax.text(x0, y0 + 0.22, "All 11 zones get the storm demand", fontsize=6.4, color=MUTED, zorder=9)
ax.text(x0, y0 - 0.1, "0", fontsize=6.4, color=MUTED, va="top", zorder=9)
ax.text(x0 + w, y0 - 0.1, "480", fontsize=6.4, color=MUTED, va="top", ha="right", zorder=9)
save(fig, "step7")
print("wrote", OUT)
