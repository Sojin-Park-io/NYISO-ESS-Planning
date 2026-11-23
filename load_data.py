"""
load_data.py -- read the NYISO zonal planning data into pandas.

    from load_data import load_all, ZONES
    D = load_all("data_v3")                   # dict of dicts of DataFrames (v2: load_all("data_v2"))
    gen      = D["GenData"]["GenData"]        # indexed by gen_id
    retiring = D["GenData"]["Retiring"]       # same index
    lines    = D["NetData"]["Lines"]          # indexed by line_id
    dem30    = D["DemData"]["Demand_2030"]    # index = timestamp, columns A..K (+ NYCA)
    re30     = D["REData"]["RE_2030"]
    goals    = D["GoalData"]["Goals"]
    genagg   = D["GenAgg"]["GenAgg"]          # representative generators (scripts/aggregate_generators.py)
    esscost  = D["ESSData"]["ESS_cost_model"]  # annualised Li-ion c^P, c^E (Moderate / Advanced / Conservative)

    fleet = fleet_2030(D)                     # existing units minus confirmed retirements, plus NewGen
    week  = dem30.loc["2030-01-20":"2030-01-26", ZONES]   # a winter week as an (hours x zones) array

Set fmt="csv" to read the csv copies instead of the workbooks (faster).
"""
import os
import numpy as np
import pandas as pd

ZONES = list("ABCDEFGHIJK")
BOOKS = ["GenData", "NetData", "DemData", "REData", "GoalData", "ESSData", "GenAgg"]
INDEX = {"GenData": "gen_id", "Retiring": "gen_id", "NewGen": "gen_id", "Lines": "line_id", "NewLines": "line_id",
         "InterfaceGroups": "group_id", "InterfaceGroups_New": "group_id", "Targets2030": "zone", "Scaling": "zone"}


def _tidy(name, df):
    if "timestamp" in df.columns:                      # hourly sheets
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        return df.set_index("timestamp")
    if name in INDEX:
        return df.set_index(INDEX[name])
    return df


def load_book(book, data_dir="data", fmt="xlsx", suffix=""):
    """Return {sheet name: DataFrame} for one workbook (README sheet skipped). suffix="_v2" for the v2 files."""
    out = {}
    book = book + suffix
    if fmt == "xlsx":
        sheets = pd.read_excel(os.path.join(data_dir, f"{book}.xlsx"), sheet_name=None)
        for name, df in sheets.items():
            if name != "README":
                out[name] = _tidy(name, df)
    else:
        folder = os.path.join(data_dir, "csv")
        for f in sorted(os.listdir(folder)):
            if f.startswith(book + "__") and f.endswith(".csv"):
                name = f[len(book) + 2:-4]
                out[name] = _tidy(name, pd.read_csv(os.path.join(folder, f)))
    return out


def load_all(data_dir="data", fmt="xlsx", suffix=None):
    """suffix=None picks the newest suffix ("_v3", "_v2" or "") whose GenData file is in data_dir."""
    if suffix is None:
        suffix = next((x for x in ("_v3", "_v2") if os.path.exists(os.path.join(data_dir, f"GenData{x}.xlsx"))
                       or os.path.exists(os.path.join(data_dir, f"GenData{x}__GenData.csv"))), "")
    return {b: load_book(b, data_dir, fmt, suffix) for b in BOOKS}


def fleet_2030(D, include_at_risk_retirements=False):
    """Existing generators that survive to 2030, plus new generators, in GenData format."""
    gen, ret, new = D["GenData"]["GenData"], D["GenData"]["Retiring"], D["GenData"]["NewGen"]
    out = ret["retire_by_2029"] == 1
    if include_at_risk_retirements:
        out |= ret["at_risk_by_2030"] == 1
    return pd.concat([gen.loc[~out], new])


def network_2030(D):
    """Lines switched on by default for a 2030 no-import case, and the matching interface groups."""
    lines = pd.concat([D["NetData"]["Lines"], D["NetData"]["NewLines"]])
    lines = lines[lines["in_model_default"] == 1]
    groups = D["NetData"]["InterfaceGroups"].copy()
    new = D["NetData"]["InterfaceGroups_New"]
    for gid, row in new.iterrows():                    # a new row replaces the group with the same id
        groups = groups.drop(index=gid, errors="ignore")
    groups = pd.concat([groups, new]).fillna(0)
    return lines, groups


def winter_scenario(D, percentile="p90", months=(12, 1, 2)):
    """(Superseded by scenario_set for the S1-S4 design; kept for percentile sensitivity runs.)
    Demand_2030 with winter hours stretched so each zone's winter peak equals the Gold Book percentile peak
    (DemData Targets2030_weather). Hours at or below the zone's winter median are unchanged; above it the
    excess over the median is scaled linearly. percentile in {"p10", "p50", "p90", "p99"}."""
    dem = D["DemData"]["Demand_2030"].copy()
    W = D["DemData"]["Targets2030_weather"]
    W = W.set_index("zone") if "zone" in W.columns else W
    ts = dem.index if isinstance(dem.index, pd.DatetimeIndex) else pd.to_datetime(dem["timestamp"])
    win = np.asarray(pd.Index(ts).month.isin(months))
    for z in ZONES:
        x = dem.loc[win, z].astype(float); med = x.median(); pk = x.max()
        tgt = pk * W.loc[z, f"winter_cp_mw_{percentile}"] / W.loc[z, "winter_cp_mw_p50"]
        a = (tgt - med) / (pk - med)
        dem.loc[win, z] = np.where(x > med, med + a * (x - med), x)
    if "NYCA" in dem.columns:
        dem["NYCA"] = dem[ZONES].sum(axis=1)
    return dem


def scenario_set(D):
    """[(scenario id, probability, hourly demand DataFrame)] for the winter scenarios S1-S4 (DemData WinterScenarios).
    S1 is Demand_2030; S2-S4 are the sheets Demand_2030_S2..S4 (same 8760-hour layout)."""
    sc = D["DemData"]["WinterScenarios"]
    return [(r.scenario, float(r.probability), D["DemData"][r.sheet]) for r in sc.itertuples()]


def re_output(D, capacity_mw):
    """Hourly zonal RE (MW) for any build. capacity_mw: {(tech, zone): MW}, tech in LBW, OSW, UPV, HYD."""
    cf = D["REData"]["CF_profiles"]
    out = pd.DataFrame(0.0, index=cf.index, columns=ZONES)
    for (tech, zone), mw in capacity_mw.items():
        out[zone] += mw * cf[f"{tech}_{zone}"]
    return out


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    dd = next((d for d in ("data_v3", "data_v2", "data") if os.path.isdir(os.path.join(here, d))), "data")
    D = load_all(os.path.join(here, dd))
    for b, sheets in D.items():
        print(b, {k: v.shape for k, v in sheets.items()})
    f = fleet_2030(D)
    print("2030 fleet:", len(f), "units,", round(f["pmax_winter_mw"].sum()), "MW winter")
    lines, groups = network_2030(D)
    print("2030 lines:", list(lines.index), "| groups:", list(groups.index))
