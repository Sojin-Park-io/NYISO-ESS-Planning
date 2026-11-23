"""
aggregate_generators.py -- group the 2030 thermal fleet into representative generators by zone, unit type and fuel class.

    python scripts/aggregate_generators.py                 # defaults: data_v3, up to 3 cost blocks per group
    python scripts/aggregate_generators.py --max-blocks 1  # one block per zone x unit type x fuel class

Input : data_v3 (GenData via load_data.fleet_2030: existing units - confirmed retirements + NewGen)
Output: data_v3/GenAgg_v3.xlsx (README, GenAgg, Members) and data_v3/csv/GenAgg_v3__<sheet>.csv

Rules
- Offshore wind (unit type OSW) is dropped: its output is already in REData RE_2030.
- Group key: zone x unit_type x fuel_class, where fuel_class is
      GAS   natural gas only            DUAL  gas with an oil back-up fuel
      OIL   oil primary (FO2, FO6, KER) NUC   nuclear              OTHER refuse, landfill gas, wood, ...
- Inside a group, units are sorted by cost and split into up to --max-blocks blocks of roughly equal winter
  capability (only groups with at least --min-units-per-block units per block are split), so the merit order
  inside a group is kept.
- A block's capability is the sum of its units; its costs and CO2 rates are capability-weighted averages
  (weights = winter capability). cost_c1_oil is the cost on oil: the secondary-fuel cost for DUAL, cost_c1 for OIL.
- Minimum output, ramp rates and no-load cost are not carried over (the planning model has no unit commitment).
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from load_data import load_all, fleet_2030, ZONES  # noqa: E402

OIL_FUELS = ("FO2", "FO6", "KER")


def fuel_class(row):
    if row.fuel_primary == "UR":
        return "NUC"
    if row.fuel_primary == "NG":
        return "DUAL" if int(row.dual_fuel) == 1 and str(row.fuel_secondary) in OIL_FUELS else "GAS"
    if row.fuel_primary in OIL_FUELS:
        return "OIL"
    return "OTHER"


def wavg(x, w):
    x, w = np.asarray(x, float), np.asarray(w, float)
    ok = ~np.isnan(x)
    return float(np.average(x[ok], weights=w[ok])) if ok.any() and w[ok].sum() > 0 else np.nan


def split_blocks(g, max_blocks, min_units, min_spread, min_block_mw):
    """Sort by cost and cut into k blocks of roughly equal winter capability.
    A group is split only if its cost spread is at least min_spread $/MWh, and every block keeps
    at least min_units units and about min_block_mw MW."""
    g = g.sort_values("cost_c1_usd_per_mwh", kind="stable")
    spread = g.cost_c1_usd_per_mwh.max() - g.cost_c1_usd_per_mwh.min()
    k = int(max(1, min(max_blocks, len(g) // min_units, g.pmax_winter_mw.sum() // min_block_mw)))
    if spread < min_spread:
        k = 1
    if k == 1:
        return [g]
    cum = g.pmax_winter_mw.cumsum() / g.pmax_winter_mw.sum()
    edges = np.minimum((cum.values * k - 1e-9).astype(int), k - 1)
    return [g[edges == b] for b in range(k) if (edges == b).any()]


def aggregate(fleet, max_blocks=3, min_units=2, min_spread=5.0, min_block_mw=50.0):
    fleet = fleet[fleet.unit_type != "OSW"].copy()
    fleet["fuel_class"] = fleet.apply(fuel_class, axis=1)
    rows, members = [], []
    for (z, ut, fc), g in fleet.groupby(["zone", "unit_type", "fuel_class"], sort=True):
        blocks = split_blocks(g, max_blocks, min_units, min_spread, min_block_mw)
        for b, blk in enumerate(blocks, 1):
            agg_id = f"{z}_{ut}_{fc}_{b}"
            w = blk.pmax_winter_mw.clip(lower=1e-6)
            oil_cost = blk.cost_c1_secondary_usd_per_mwh if fc == "DUAL" else blk.cost_c1_usd_per_mwh
            oil_co2 = blk.co2_secondary_t_per_mwh if fc == "DUAL" else blk.co2_t_per_mwh
            rows.append(dict(
                agg_id=agg_id, zone=z, unit_type=ut, fuel_class=fc, block=b, n_blocks=len(blocks), n_units=len(blk),
                pmax_winter_mw=round(blk.pmax_winter_mw.sum(), 1), pmax_summer_mw=round(blk.pmax_summer_mw.sum(), 1),
                cost_c1_usd_per_mwh=round(wavg(blk.cost_c1_usd_per_mwh, w), 3),
                cost_c1_oil_usd_per_mwh=round(wavg(oil_cost, w), 3) if fc in ("DUAL", "OIL") else np.nan,
                co2_t_per_mwh=round(wavg(blk.co2_t_per_mwh, w), 4),
                co2_oil_t_per_mwh=round(wavg(oil_co2, w), 4) if fc in ("DUAL", "OIL") else np.nan,
                cost_c1_min=round(blk.cost_c1_usd_per_mwh.min(), 3), cost_c1_max=round(blk.cost_c1_usd_per_mwh.max(), 3),
                fuel_primary=",".join(sorted(blk.fuel_primary.astype(str).unique())),
                fuel_secondary=",".join(sorted(blk.fuel_secondary.dropna().astype(str).unique())),
                gen_ids=",".join(blk.index.astype(str))))
            for gid, u in blk.iterrows():
                members.append(dict(gen_id=gid, name=u["name"], agg_id=agg_id, zone=z, unit_type=ut, fuel_class=fc,
                                    pmax_winter_mw=u.pmax_winter_mw, pmax_summer_mw=u.pmax_summer_mw,
                                    cost_c1_usd_per_mwh=u.cost_c1_usd_per_mwh,
                                    cost_c1_secondary_usd_per_mwh=u.cost_c1_secondary_usd_per_mwh))
    agg, mem = pd.DataFrame(rows), pd.DataFrame(members)
    # checks: capability is conserved and every unit is in exactly one block
    assert abs(agg.pmax_winter_mw.sum() - fleet.pmax_winter_mw.sum()) < 0.5
    assert abs(agg.pmax_summer_mw.sum() - fleet.pmax_summer_mw.sum()) < 0.5
    assert mem.gen_id.is_unique and len(mem) == len(fleet)
    assert set(agg.zone) <= set(ZONES)
    return agg, mem


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=os.path.join(HERE, "..", "data_v3"))
    ap.add_argument("--max-blocks", type=int, default=3, help="maximum cost blocks per zone x type x fuel group")
    ap.add_argument("--min-units-per-block", type=int, default=2)
    ap.add_argument("--min-cost-spread", type=float, default=5.0, help="split a group only if max-min cost_c1 >= this ($/MWh)")
    ap.add_argument("--min-block-mw", type=float, default=50.0, help="keep blocks at least about this large (MW winter)")
    ap.add_argument("--include-at-risk", action="store_true", help="also retire the at-risk units (scenario lever)")
    args = ap.parse_args()

    D = load_all(args.data, fmt="csv")
    fleet = fleet_2030(D, include_at_risk_retirements=args.include_at_risk)
    agg, mem = aggregate(fleet, args.max_blocks, args.min_units_per_block, args.min_cost_spread, args.min_block_mw)

    readme = pd.DataFrame({"GenAgg_v3 - representative generators for the planning model": [
        "Built by scripts/aggregate_generators.py from load_data.fleet_2030(D) "
        f"(at-risk retirements {'applied' if args.include_at_risk else 'not applied'}).",
        "GenAgg: one row per representative generator (block). Members: which unit is in which block.",
        "Group key: zone x unit_type x fuel_class (GAS, DUAL = gas with oil back-up, OIL, NUC, OTHER).",
        f"Inside a group, units sorted by cost_c1 and split into up to {args.max_blocks} blocks of similar winter capability,",
        f"    only if the group's cost spread >= {args.min_cost_spread} $/MWh and each block keeps >= {args.min_units_per_block} units and ~{args.min_block_mw} MW.",
        "pmax_* = sum over members; cost_* and co2_* = averages weighted by winter capability.",
        "cost_c1_oil_usd_per_mwh: cost when burning oil (DUAL: secondary fuel; OIL: primary).",
        "Offshore wind is excluded here because REData RE_2030 already contains it.",
        "Not carried over: pmin, ramp, no-load cost (no unit commitment in the planning model)."]})
    path = os.path.join(args.data, "GenAgg_v3.xlsx")
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for sn, df in {"README": readme, "GenAgg": agg, "Members": mem}.items():
            df.to_excel(xw, sheet_name=sn, index=False)
            if sn != "README":
                df.to_csv(os.path.join(args.data, "csv", f"GenAgg_v3__{sn}.csv"), index=False)
    print(f"wrote {path}: {len(agg)} blocks from {len(mem)} units "
          f"({agg.pmax_winter_mw.sum():,.0f} MW winter, {agg.pmax_summer_mw.sum():,.0f} MW summer)")
    print(agg.groupby("fuel_class")[["pmax_winter_mw", "n_units"]].sum().round(0).to_string())


if __name__ == "__main__":
    main()
