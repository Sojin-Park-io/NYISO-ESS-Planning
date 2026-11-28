"""
build_largeload_v4.py -- write data_v4/LargeLoad_v4.xlsx: the additional large loads of the high-load cases.

    python scripts/build_largeload_v4.py

LargeLoad_v4.xlsx is separate from DemData_v4.xlsx, which is not changed. DemData holds the baseline demand, and the
baseline already contains the large loads NYISO expects (2026 Gold Book Table I-14: 1,908 MW in winter 2030-31).
This workbook holds the loads that are NOT in the baseline: every load interconnection request with a proposed
in-service date up to the end of 2030 that NYISO did not put into Table I-14 (2026 Gold Book Table IV-7, the rows
without note 2). The model adds a share of them (25 %, 50 %, 100 %) on top of DemData.

    Projects       the 34 requests that are added, one row each (queue position, zone, date, summer and winter MW)
    Excluded       the 14 requests that are already in the baseline forecast, and why they are left out
    Zonal          additional MW by zone at a share of 100 % - this is what the model reads
    Baseline       the large loads inside DemData (Table I-14), for reference
    CrossCheck     the zonal totals against NYISO's own "Large Loads by Forecast" table
    Parameters     shape, flexible share, flexible price
    Sources

Input: data_v3/csv/DemData_v3__LargeLoadQueue.csv (Table IV-7, all 48 requests; checked row by row against the Gold Book
PDF in data_raw/nyiso on 2026-11-27: zone, summer MW, winter MW, date and note 2 agree for all 48).
"""
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "data_raw", "data_v3", "csv")
OUT = os.path.join(HERE, "..", "data_v4", "LargeLoad_v4.xlsx")
ZONES = list("ABCDEFGHIJK")
GB = "NYISO 2026 Gold Book (data_raw/nyiso/2026-Gold-Book-Public.pdf)"
PT = "NYISO Power Trends 2026 (data_raw/nyiso/largeload/NYISO-2026-Power-Trends.pdf)"
LAST_YEAR = 2030            # requests with a proposed in-service date after this year are not added

# ---- 2026 Gold Book, page with Table I-14: "Large Loads by Forecast - MW" and "Flexible Load by Zone - MW" ------------
# Maximum large load demand in each NYISO forecast; "All Loads" = every project of Table IV-7 or of a forecast.
GB_BY_FORECAST = {
    "Lower":    [440, 11, 475, 170, 15, 0, 110, 0, 0, 0, 0],
    "Baseline": [440, 411, 1050, 435, 65, 0, 292, 0, 0, 0, 244],
    "Higher":   [760, 411, 1700, 711, 65, 210, 292, 0, 0, 0, 244],
    "All Loads": [2090, 600, 2216, 2647, 2924, 450, 292, 1200, 0, 0, 244],
}
GB_FLEXIBLE_2030 = [240, 0, 0, 435, 0, 0, 0, 0, 0, 0, 0]          # potential peak reduction of the baseline large loads

# ---- assumptions ------------------------------------------------------------------------------------------------------------
PARAMS = [
    ("load_factor", 1.0, "fraction", "the added load runs at this fraction of its requested MW in every hour (flat, 24 x 7)", "assumption"),
    ("flexible_share", 0.35, "fraction", "part of the added load that can be reduced in hours of system stress. "
     "Gold Book: 675 MW of the 1,908 MW baseline large loads in 2030 = 0.35; applied to every zone", "assumption"),
    ("flexible_price_usd_per_mwh", 1000.0, "$/MWh", "cost of reducing flexible load in the 'cheap' case. In the other case the "
     "flexible load is priced like any other load, at the value of lost load (DemData Parameters)", "assumption"),
    ("shares", "0.25, 0.50, 1.00", "fraction", "shares of the added load offered as cases (model/modelingoption/cases_largeload.py); any share can be set", "choice"),
    ("fuel_tiers_follow_added_load", 0, "0/1", "0 = the hours and caps of the winter fuel limit stay those of the baseline demand: "
     "the tiers stand for cold weather, and a data centre does not make the weather colder", "choice"),
]


def main():
    q = pd.read_csv(os.path.join(SRC, "DemData_v3__LargeLoadQueue.csv"))
    q["isd"] = pd.to_datetime(q.proposed_isd, format="%b-%y")
    q["in_service_year"] = q.isd.dt.year
    cols = ["queue", "owner", "project", "zone", "proposed_isd", "in_service_year", "summer_mw", "winter_mw"]
    late = q.in_service_year > LAST_YEAR
    add = q[(q.in_goldbook_forecast == 0) & ~late][cols].reset_index(drop=True)
    exc = q[(q.in_goldbook_forecast == 1) | late][cols + ["notes"]].reset_index(drop=True)
    exc["reason"] = [f"proposed in-service date after {LAST_YEAR}" if y > LAST_YEAR else
                     "note 2: included in Table I-14, so already inside the baseline demand of DemData" for y in exc.in_service_year]

    base = pd.read_csv(os.path.join(SRC, "DemData_v3__LargeLoad.csv")).set_index("zone").reindex(ZONES)
    zonal = add.groupby("zone").agg(projects=("project", "count"), add_summer_mw=("summer_mw", "sum"), add_winter_mw=("winter_mw", "sum"))
    zonal = zonal.reindex(ZONES).fillna(0.0).reset_index()
    zonal["projects"] = zonal.projects.astype(int)
    zonal["baseline_winter_mw_2030_31"] = base.winter_mw_2030_31.values          # already in DemData, shown for comparison
    zonal["baseline_summer_mw_2030"] = base.summer_mw_2030.values
    baseline = base.reset_index()[["zone", "energy_gwh_2030", "summer_mw_2030", "winter_mw_2030_31", "flexible_mw_2030"]]
    assert list(baseline.flexible_mw_2030) == GB_FLEXIBLE_2030

    # cross-check: NYISO's "All Loads" minus its "Baseline" (both maximum large load demand) vs the sum of the added projects
    cc = pd.DataFrame({"zone": ZONES, "gb_all_loads_mw": GB_BY_FORECAST["All Loads"], "gb_baseline_max_mw": GB_BY_FORECAST["Baseline"],
                       "gb_higher_max_mw": GB_BY_FORECAST["Higher"]})
    cc["gb_all_minus_baseline_mw"] = cc.gb_all_loads_mw - cc.gb_baseline_max_mw
    cc["added_projects_summer_mw"] = zonal.add_summer_mw.values
    cc["difference_mw"] = cc.added_projects_summer_mw - cc.gb_all_minus_baseline_mw
    cc.loc[len(cc)] = ["NYCA"] + cc.drop(columns="zone").sum().tolist()

    params = pd.DataFrame(PARAMS, columns=["item", "value", "unit", "meaning", "status"])
    src = pd.DataFrame([
        ("Projects", "34 load interconnection requests not in the baseline forecast", GB,
         "Table IV-7 (queue of 2026-03-15), rows without note 2, proposed in-service date up to 2030. MW are the requested values", "verified"),
        ("Excluded", "14 requests already in the baseline", GB,
         "Table IV-7 rows with note 2 ('Projects included in Table I-14'). Their requested MW (2,488 winter) is more than the "
         "1,908 MW NYISO put into the 2030-31 forecast; the difference is NOT added, to be sure nothing is counted twice", "verified"),
        ("Zonal", "additional MW by zone at 100 %", GB, "sum of Projects by zone; summer MW applies May-October, winter MW November-April", "derived"),
        ("Baseline", "large loads inside DemData", GB, "Table I-14 and 'Flexible Load by Zone' (copied from data_v3 DemData LargeLoad)", "verified"),
        ("CrossCheck", "zonal totals against NYISO", GB,
         "'Large Loads by Forecast - MW' on the Table I-14 page: All Loads minus Baseline = 9,726 MW; the added projects sum to "
         "9,773 MW (summer). Zones differ because NYISO's rows are maximum demands that include loads outside the queue", "verified"),
        ("all", "queue size after the Gold Book", PT,
         "51 proposals, 12,670 MW 'seeking interconnection by 2030' as of 2026-05-01 (Gold Book, 2026-03-15: 48 requests, 12,330 MW). "
         "Power Trends has no project list, so the three later requests are not included", "note"),
        ("Parameters", "load_factor, flexible_share, flexible_price", "modelling assumptions", "see the meaning column", "assumption"),
    ], columns=["sheet", "content", "original_source", "how_built", "status"])
    readme = pd.DataFrame({"LargeLoad_v4": [
        "Additional large loads for the high-load cases (model/modelingoption/stochastic_largeload.py).",
        "Formulation: docs/nyiso_storage_planning_largeload.tex. Written by scripts/build_largeload_v4.py; do not edit by hand.",
        "DemData_v4 is unchanged. Its baseline demand already holds the large loads of Gold Book Table I-14 (sheet Baseline).",
        "",
        "Projects: requests added on top of the baseline. Excluded: requests left out, with the reason.",
        "Zonal: additional MW by zone at a share of 100 %. The model multiplies it by the share of the case (0.25, 0.5, 1).",
        "CrossCheck: the zonal totals against NYISO's own table. Parameters: shape, flexible share, flexible price.",
        "These are requests, not commitments: NYISO did not include them in its baseline forecast."]})
    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        for name, df in [("README", readme), ("Projects", add), ("Excluded", exc), ("Zonal", zonal), ("Baseline", baseline),
                         ("CrossCheck", cc), ("Parameters", params), ("Sources", src)]:
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 80)
    print("wrote", os.path.normpath(OUT))
    print(f"added: {len(add)} projects, {add.summer_mw.sum():,.1f} MW summer, {add.winter_mw.sum():,.1f} MW winter; "
          f"excluded: {len(exc)} projects, {exc.winter_mw.sum():,.1f} MW winter")
    print(zonal.to_string(index=False))
    print(cc.to_string(index=False))


if __name__ == "__main__":
    main()
