"""
build_outage_v4.py -- write data_v4/Outage_v4.xlsx: the inputs of the cold-weather generator outage extension.

    python scripts/build_outage_v4.py

Outage_v4.xlsx holds everything the extension adds to the optimisation. The other data_v4 workbooks are not changed.
The model that reads it is model/modelingoption/stochastic_outage.py (formulation: docs/nyiso_storage_planning_outage.tex).

    FOR             forced outage rate in % by temperature and unit type (as published)
    Increment       the same table minus its value at the reference temperature: the cold-weather increment used by the model
    TypeMap         which FOR column applies to each unit type of GenData_v4 Generators
    DesignTemp      NYISO temperature of the NYCA winter peak day by zone and percentile (2026 Gold Book Table I-20)
    Stations        the point that stands for each zone
    Events          how each scenario gets its temperatures: source event, percentile, dates, shift
    Shift           the shift in deg C applied to the observed event temperatures, by scenario and zone
    Temperature_S1 ... Temperature_S4   hourly temperature by zone for December-February of the 2030 model year, deg C
    Parameters, Sources

How the temperatures are built
  - Outside a cold-event window every scenario has the 2021 temperatures of the same calendar hour. 2021 is the weather
    year of the load, wind and solar shapes of the model.
  - Inside the window of S2, S3 and S4 the scenario has the observed temperatures of its source event (Winter Storm
    Elliott, December 2022; the January-February 2026 cold), hour by hour, placed on the 2030 calendar exactly as the
    load envelope of the scenario was placed (build_data_v3.py: the day with the highest load excess sits on the baseline
    winter peak day).
  - The observed event temperatures are shifted by one constant per zone so that the coldest day of the event has the
    NYISO peak-day temperature of the scenario's percentile: 99th for S2 and S4, baseline (50th) for S3. This keeps the
    temperature consistent with the demand, whose peak was set to the Gold Book forecast of the same percentile.

Inputs: data_raw/weather/*.csv (scripts/fetch_outage_weather.py), data_raw/ext/.../thermal/gen_temp_FOR.csv,
data_v3/csv/DemData_v3__WinterScenarios.csv and __EventShapes.csv.
"""
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
OUT = os.path.join(ROOT, "data_v4", "Outage_v4.xlsx")
WX = os.path.join(ROOT, "data_raw", "weather")
ZONES = list("ABCDEFGHIJK")
YEAR = 2030
WINTER = (12, 1, 2)
T_REF = 10.0                 # deg C: the forced outage rate of gas units is lowest here; the increment is measured from it
GB = "NYISO 2026 Gold Book, Table I-20 (data_raw/nyiso/2026-Gold-Book-Public.pdf)"
OM = "Open-Meteo Historical Weather API, ERA5 reanalysis, temperature at 2 m (data_raw/weather, scripts/fetch_outage_weather.py)"
FORSRC = "NYgrid-python, data/thermal/gen_temp_FOR.csv (data_raw/ext/boyuan276_NYgrid-python)"

# ---- 2026 Gold Book Table I-20: Winter NYCA Peak Day Temperature - Daily Average Dry Bulb (deg F) ---------------------------
DESIGN_F = {"p10": [20, 19, 19, 15, 17, 20, 24, 25, 26, 28, 28], "p50": [10, 10, 10, 4, 7, 10, 13, 15, 14, 17, 19],
            "p90": [1, 1, 0, -7, -3, 1, 5, 8, 9, 11, 11], "p99": [-6, -6, -8, -16, -11, -8, -2, 0, 2, 4, 4]}
# scenario: (source event file, percentile of the peak-day temperature). Percentiles as in DemData WinterScenarios target_peak.
EVENT = {"S2": ("elliott_2022", "p99"), "S3": ("fern_2026", "p50"), "S4": ("fern_2026", "p99")}
SHAPE = {"elliott_2022": "elliott", "fern_2026": "fern"}
# unit type of GenData_v4 Generators -> column of the FOR table
TYPE_MAP = [("CC", "Combined Cycle", "combined cycle"), ("GT", "Combustion Turbine", "gas turbine"),
            ("JE", "Combustion Turbine", "jet engine: treated as a combustion turbine"), ("ST", "Steam Turbine", "steam turbine"),
            ("IC", "Diesel", "internal combustion"), ("NB", "Nuclear", "nuclear (boiling water)"), ("NP", "Nuclear", "nuclear (pressurised water)")]


def f2c(f):
    return (np.asarray(f, float) - 32.0) / 1.8


def read_wx(name):
    return pd.read_csv(os.path.join(WX, f"temperature_{name}.csv"), parse_dates=["timestamp"]).set_index("timestamp")[ZONES]


def main():
    # ---- forced outage rate table -----------------------------------------------------------------------------------------
    FOR = pd.read_csv(os.path.join(ROOT, "data_raw", "ext", "boyuan276_NYgrid-python", "repo", "data", "thermal", "gen_temp_FOR.csv"))
    FOR = FOR.rename(columns={"temperature": "temperature_degC"})
    cols = [c for c in FOR.columns if c != "temperature_degC"]
    ref = {c: float(np.interp(T_REF, FOR.temperature_degC, FOR[c])) for c in cols}
    inc = FOR[["temperature_degC"]].copy()
    for c in cols:                                   # only the cold side: zero at and above the reference temperature
        inc[c] = np.where(FOR.temperature_degC < T_REF, np.maximum(FOR[c] - ref[c], 0.0), 0.0).round(3)
    tmap = pd.DataFrame(TYPE_MAP, columns=["unit_type", "for_column", "note"])

    design = pd.DataFrame({"zone": ZONES})
    for p, v in DESIGN_F.items():
        design[f"{p}_degF"] = v; design[f"{p}_degC"] = f2c(v).round(2)
    design = design.set_index("zone")
    stations = pd.read_csv(os.path.join(WX, "stations.csv"))

    # ---- baseline: 2021 temperatures on the 2030 calendar (same month, day, hour) -------------------------------------------
    ts = pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31 23:00", freq="h"); ts = ts[ts.month.isin(WINTER)]
    b21 = read_wx("baseline_2021")
    base = b21.reindex(ts.map(lambda t: t.replace(year=2021))); base.index = ts
    assert base.notna().all().all()

    sc = pd.read_csv(os.path.join(ROOT, "data_raw", "data_v3", "csv", "DemData_v3__WinterScenarios.csv")).set_index("scenario")
    shp = pd.read_csv(os.path.join(ROOT, "data_raw", "data_v3", "csv", "DemData_v3__EventShapes.csv"))
    nyca0 = pd.read_excel(os.path.join(ROOT, "data_v4", "DemData_v4.xlsx"), sheet_name="Demand_S1")
    n0 = pd.Series(nyca0[ZONES].sum(axis=1).values, index=pd.to_datetime(nyca0.timestamp))
    peak_day = n0[n0.index.month <= 2].idxmax().normalize()          # baseline winter peak day (2030-01-29)

    temps = {"S1": base.copy()}; flags = {"S1": pd.Series(0, index=ts)}
    ev_rows, shift_rows = [dict(scenario="S1", source_event="none", percentile="-", window_start_2030="", window_end_2030="",
                                source_peak_day="", source_coldest_day="", note="2021 temperatures in every hour, not shifted")], []
    for s, (ev, pct) in EVENT.items():
        obs = read_wx(ev)
        e = shp[shp["shape"] == SHAPE[ev]]
        src_peak = pd.Timestamp(e.source_date.iloc[int(np.argmax(e.m_used.values))])       # day placed on the baseline peak day
        offset = src_peak - peak_day                                                       # 2030 time + offset = source time
        w0, w1 = pd.Timestamp(sc.loc[s, "window_start"]), pd.Timestamp(sc.loc[s, "window_end"])
        win = ts[(ts >= w0) & (ts <= w1)]
        src = obs.reindex(win + offset); src.index = win
        assert src.notna().all().all(), f"{s}: the weather file does not cover the event window"
        # shift: the coldest day of the event (NYCA mean of the zones, whole days inside the window) gets the design temperature
        days = obs.loc[(w0 + offset).ceil("D"):(w1 + offset).floor("D") - pd.Timedelta(hours=1)].resample("D").mean()
        cold = days.mean(axis=1).idxmin()
        shift = design[f"{pct}_degC"] - days.loc[cold]
        t = base.copy(); t.loc[win] = src.add(shift, axis=1).values
        temps[s] = t; flags[s] = pd.Series(np.isin(ts, win).astype(int), index=ts)
        ev_rows.append(dict(scenario=s, source_event=ev, percentile=pct, window_start_2030=str(w0), window_end_2030=str(w1),
                            source_peak_day=str(src_peak.date()), source_coldest_day=str(cold.date()),
                            note=f"2030 time + ({offset.days} days) = source time; coldest day set to the {pct} peak-day temperature"))
        shift_rows.append(dict(scenario=s, **{z: round(float(shift[z]), 2) for z in ZONES}))
        shift_rows.append(dict(scenario=f"{s} observed coldest day, deg C", **{z: round(float(days.loc[cold, z]), 2) for z in ZONES}))
    events = pd.DataFrame(ev_rows); shifts = pd.DataFrame(shift_rows)

    params = pd.DataFrame([
        ("reference_temperature_degC", T_REF, "deg C", "the increment is the forced outage rate minus its value at this temperature; zero above it", "choice"),
        ("below_table_range", "hold", "-", "below -15 deg C, the coldest row of the FOR table, the value of that row is used (no extrapolation)", "choice"),
        ("months", "12, 1, 2", "month", "months in which the increment applies", "choice"),
        ("default_scope", "event", "-", "'event' = only inside the cold-event windows of S2, S3 and S4; 'winter' = every hour of the months above "
         "in every scenario, S1 included (model setting cold_outage_scope)", "choice"),
        ("method", "expected value", "-", "capability x (1 - increment): the expected capability of a representative generator, which stands for several units", "choice"),
        ("applies_to", "CC, GT, JE, ST, IC, NB, NP", "unit type", "thermal and nuclear generators; hydro, wind and solar are not derated", "choice"),
    ], columns=["item", "value", "unit", "meaning", "status"])
    src = pd.DataFrame([
        ("FOR", "forced outage rate by temperature and unit type", FORSRC,
         "copied. Temperatures are read as deg C (range -15 to 35). The file gives no reference; NYgrid states temperature-dependent "
         "outage rates from PJM experience - confirm before publication", "to confirm"),
        ("Increment", "cold-weather increment", "derived", f"FOR minus FOR at {T_REF:g} deg C, cold side only", "derived"),
        ("TypeMap", "unit type to FOR column", "modelling choice", "jet engines use the combustion turbine column", "choice"),
        ("DesignTemp", "NYCA winter peak day temperature by zone, daily average dry bulb", GB, "Table I-20, deg F converted to deg C", "verified"),
        ("Stations", "one point per zone", "modelling choice", "main load centre of the zone", "choice"),
        ("Temperature_S1", "baseline temperatures", OM, "2021, the weather year of the load, wind and solar shapes; not shifted", "verified"),
        ("Temperature_S2 ... S4", "event temperatures", OM, "observed hourly temperatures of the source event, shifted per zone (sheets Events, Shift)", "derived"),
        ("Shift", "shift of the event temperatures", GB, "design temperature of the percentile minus the observed coldest day of the event", "assumption"),
        ("Parameters", "scope, method, reference temperature", "modelling choices", "see the meaning column", "choice"),
    ], columns=["sheet", "content", "original_source", "how_built", "status"])
    readme = pd.DataFrame({"Outage_v4": [
        "Inputs of the cold-weather generator outage extension (model/modelingoption/stochastic_outage.py).",
        "Formulation: docs/nyiso_storage_planning_outage.tex. Written by scripts/build_outage_v4.py; do not edit by hand.",
        "The other data_v4 workbooks are unchanged.",
        "",
        "The model derates a generator in hour t by Increment[unit type](temperature of its zone in hour t, scenario).",
        "Temperature_S*: deg C by zone, December-February of the 2030 model year; in_event = 1 inside the cold-event window.",
        "FOR and Increment are in percent. DesignTemp is the NYISO peak-day temperature used to place the event temperatures."]})

    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        sheets = [("README", readme), ("FOR", FOR), ("Increment", inc), ("TypeMap", tmap), ("DesignTemp", design.reset_index()),
                  ("Stations", stations), ("Events", events), ("Shift", shifts)]
        for s in ["S1", "S2", "S3", "S4"]:
            d = temps[s].round(2).copy(); d.insert(0, "in_event", flags[s].values); d.insert(0, "timestamp", ts)
            sheets.append((f"Temperature_{s}", d))
        sheets += [("Parameters", params), ("Sources", src)]
        for name, df in sheets:
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in list(col)[:60])
                ws.column_dimensions[col[0].column_letter].width = min(max(9, width + 2), 80)
    print("wrote", os.path.normpath(OUT), "| baseline winter peak day", peak_day.date())
    print(inc.to_string(index=False))
    print(events.drop(columns="note").to_string(index=False))
    print(shifts.to_string(index=False))
    for s in temps:
        t = temps[s]; f = flags[s].values.astype(bool)
        print(s, "coldest hour deg C:", t.min().round(1).to_dict(), "| event hours", int(f.sum()),
              "| mean in event", (t[f].mean().round(1).to_dict() if f.any() else "-"))


if __name__ == "__main__":
    main()
