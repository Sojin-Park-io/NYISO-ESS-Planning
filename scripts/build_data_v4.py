"""
build_data_v4.py -- write data_v4: only the inputs of the storage planning model (deterministic and two-stage stochastic).

    python scripts/build_data_v4.py            # data_v3 -> data_v4

data_v3 stays the working data set (all source tables, intermediate steps, reference sheets).
data_v4 is cut from it and holds nothing but what enters the optimisation:

    DemData_v4.xlsx   Scenarios, Demand_S1..S4, Parameters
    REData_v4.xlsx    RE_2030, RE_2030_CLCPA
    GenData_v4.xlsx   Generators, FuelLimit
    NetData_v4.xlsx   Lines, InterfaceGroups
    ESSData_v4.xlsx   Existing, Goals, Parameters
    DataSources_v4.xlsx   where every sheet and column comes from (Sources, Lines_detail)

No value is changed here: every number is copied from data_v3 or is a sum / product of data_v3 numbers
(stated in DataSources_v4). To change an input, change data_v3 (scripts/build_data_v3.py,
scripts/aggregate_generators.py) and run this script again.
"""
import argparse
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--src", default=os.path.join(HERE, "..", "data_raw", "data_v3"))
ap.add_argument("--out", default=os.path.join(HERE, "..", "data_v4"))
ap.add_argument("--fuel-case", default="IRM 2027-28 PBC")
ap.add_argument("--ess-cost-case", default="Moderate")
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)

ZONES = list("ABCDEFGHIJK")
# 2027-28 PBC tiers: NYCA load as a fraction of the baseline winter peak (tier 1 = highest load)
FUEL_TIER_EDGES = {1: 1.0625, 2: 1.0375, 3: 1.0125, 4: 0.9875, 5: 0.9625}


def rd(book, sheet):
    return pd.read_excel(os.path.join(args.src, f"{book}_v3.xlsx"), sheet_name=sheet)


SRC = []   # rows of DataSources_v4 Sources


def src(book, sheet, column, meaning, unit, used_for, origin, built, status):
    SRC.append(dict(workbook=book, sheet=sheet, column=column, meaning=meaning, unit=unit, used_in_model=used_for,
                    original_source=origin, how_built=built, status=status))


# ================================================================== DemData
sc3 = rd("DemData", "WinterScenarios")
scen = pd.DataFrame(dict(scenario=sc3.scenario, label=sc3.label, probability=sc3.probability,
                         sheet=["Demand_" + s for s in sc3.scenario]))
assert abs(scen.probability.sum() - 1) < 1e-9
dem = {}
for s, sh in zip(sc3.scenario, sc3.sheet):
    d = rd("DemData", sh)
    dem["Demand_" + s] = d[["timestamp"] + ZONES]
    assert len(d) == 8760
goals3 = rd("GoalData", "Goals")
voll_row = goals3[goals3["item"] == "value_of_lost_load"].iloc[0]
dem_par = pd.DataFrame([dict(item="voll_usd_per_mwh", value=float(voll_row["value"]), unit="$/MWh")])

GB = "NYISO 2026 Gold Book"
src("DemData_v4", "Scenarios", "scenario, label", "the four winter scenarios (2 x 2: intensity x duration)", "-",
    "scenario set of the second stage", "project design (docs/nyiso_storage_planning.tex)",
    "copied from data_v3 DemData WinterScenarios", "design choice")
src("DemData_v4", "Scenarios", "probability", "scenario probability (sums to 1)", "-",
    "weights of the expected operating cost", "assumption (no source)",
    "copied from data_v3 DemData WinterScenarios", "assumption")
src("DemData_v4", "Scenarios", "sheet", "name of the hourly demand sheet of the scenario", "-", "lookup", "-", "-", "-")
src("DemData_v4", "Demand_S1", "timestamp, A..K", "hourly zonal demand 2030, typical winter (baseline), 8760 h", "MW",
    "demand in the zonal balance; NYCA sum picks the fuel-limit tier",
    f"shape: NYISO actual hourly zonal load 2021 (via NYgrid-python loadHourly_2021.csv, S09); "
    f"levels: {GB} Tables I-2, I-3a, I-3b (2030 energy 160,160 GWh, summer peak 32,250 MW, winter peak 26,310 MW)",
    "data_v3 DemData Demand_2030: 2021 load scaled per zone, d' = k d (1 + g u^3), so that annual energy and the "
    "winter and summer coincident peaks match the Gold Book 2030 values (build_data_v3.py)",
    "public data + scaling method (assumption)")
for r in sc3.itertuples(index=False):
    if r.scenario == "S1":
        continue
    ev = "Winter Storm Elliott (Dec 2022)" if r.shape == "elliott" else "Fern cold stretch (Jan-Feb 2026)"
    src("DemData_v4", "Demand_" + r.scenario, "timestamp, A..K", f"hourly zonal demand 2030, {r.label}, 8760 h", "MW",
        "demand in the zonal balance; NYCA sum picks the fuel-limit tier",
        f"event shape: NYISO Integrated Real-Time Actual Load, {ev} (data_raw/nyiso/load, S14); "
        f"peak target: {GB} Table {'I-7f (p99, 28,860 MW)' if r.target_peak == 'p99' else 'I-3b (p50, 26,310 MW)'}",
        f"data_v3 DemData {r.sheet}: Demand_S1 outside the event window; inside it D = max(D0, T (1 + a m(t))) with "
        f"a = {r.amplitude_a} so the NYCA peak reaches the target; window {str(r.window_start)[:10]} to {str(r.window_end)[:10]}"
        + ("; synthetic combination (no observed NY event has both)" if r.scenario == "S4" else ""),
        "public data + scenario method (assumption)")
src("DemData_v4", "Parameters", "voll_usd_per_mwh", "value of lost load", "$/MWh", "penalty on unserved demand",
    str(voll_row["source"]) + " (taken as 2023 dollars)", "copied from data_v3 GoalData Goals (value_of_lost_load)", "assumption")

# ================================================================== REData
re = {s: rd("REData", s)[["timestamp"] + ZONES] for s in ("RE_2030", "RE_2030_CLCPA")}
RE_SHAPE = ("hourly shapes (data_v3 REData CF_profiles): land wind = NYISO 2021 NYCA wind output / nameplate, one statewide "
            "shape; hydro = NYISO 2021 monthly Niagara / St. Lawrence and hourly NYCA hydro; utility PV = ISO New England 2021 "
            "hourly solar output (EIA-930), scaled to the New York annual capacity factor in the 2026 Gold Book, one statewide "
            "shape; offshore wind = SYNTHETIC shape (stretched land-wind shape, 42 % annual)")
src("REData_v4", "RE_2030", "timestamp, A..K", "hourly available wind + solar + hydro by zone, base case, 8760 h", "MW",
    "free renewable output (can be curtailed) in the zonal balance; same in every scenario",
    "capacity: NYISO 2025-2044 System & Resource Outlook Fig. 6 Base Case 2035 statewide totals used for 2030 "
    "(land wind 3,269, offshore wind 1,876, utility PV 2,546 MW), split to zones by the shares in Ahmadi et al. (2025) "
    f"Table 5; hydro = {GB} Table III-3b winter capability. " + RE_SHAPE,
    "data_v3 REData RE_2030 = sum over technology of capacity (Capacity sheet, firm_2030) x hourly capacity factor",
    "verified totals / assumed zonal split / synthetic offshore wind shape")
src("REData_v4", "RE_2030_CLCPA", "timestamp, A..K", "same, at the capacities Ahmadi et al. (2025) assume for reaching the CLCPA targets in 2030 (sensitivity case; the renewable share is a model result, not set to exactly 70 %)", "MW",
    "replaces RE_2030 when cfg re_sheet = RE_2030_CLCPA",
    "capacity: Ahmadi et al. (2025), Applied Energy 401:126706, Table 5 (land wind 8,761, offshore wind 9,000, "
    "utility PV 19,631 MW). " + RE_SHAPE,
    "data_v3 REData RE_2030_CLCPA = capacity (Capacity sheet, clcpa_2030_paper) x hourly capacity factor",
    "verified capacities / synthetic offshore wind shape")

# ================================================================== GenData
ga = rd("GenAgg", "GenAgg")
gen = pd.DataFrame(dict(gen_id=ga.agg_id, zone=ga.zone, unit_type=ga.unit_type, fuel_class=ga.fuel_class, n_units=ga.n_units,
                        pmax_winter_mw=ga.pmax_winter_mw, pmax_summer_mw=ga.pmax_summer_mw,
                        cost_usd_per_mwh=ga.cost_c1_usd_per_mwh,
                        cost_oil_usd_per_mwh=np.where(ga.fuel_class == "DUAL", ga.cost_c1_oil_usd_per_mwh, np.nan)))
fa = rd("GenData", "FuelAvailability")
fa = fa[fa.case == args.fuel_case].sort_values("tier")
peak = float(rd("DemData", "Targets2030").winter_cp_mw_2030_31.sum())
fuel = fa[fa.tier <= 5][["tier", "load_condition", "available_gas_mw", "total_available_fuel_mw"]].copy()
fuel.insert(2, "nyca_load_above_mw", [round(FUEL_TIER_EDGES[int(t)] * peak, 3) for t in fuel.tier])
fuel = fuel.rename(columns={"load_condition": "load_condition_pct_of_winter_peak", "available_gas_mw": "gas_cap_mw",
                            "total_available_fuel_mw": "gas_plus_oil_cap_mw"}).reset_index(drop=True)

AGG = ("data_v3 GenAgg (scripts/aggregate_generators.py): the 2030 thermal fleet = GenData units minus Retiring "
       "retire_by_2029 = 1, grouped by zone x unit type x fuel class and split into up to 3 cost blocks")
src("GenData_v4", "Generators", "gen_id", "representative generator (block) id: zone_unittype_fuelclass_block", "-", "index g",
    "-", AGG + ". The units in each block are listed in data_v3 GenAgg Members", "derived")
src("GenData_v4", "Generators", "zone", "NYISO load zone", "-", "zonal balance; fuel limit applies in zones F-K",
    f"{GB} Table III-2a", AGG, "verified")
src("GenData_v4", "Generators", "unit_type", "CC combined cycle, ST steam, GT gas turbine, JE jet engine, IC internal "
    "combustion, NB/NP nuclear", "-", "label only", f"{GB} Table III-2a", AGG, "verified")
src("GenData_v4", "Generators", "fuel_class", "GAS gas only, DUAL gas with oil back-up, OIL oil, NUC nuclear, OTHER refuse / "
    "landfill gas", "-", "which outputs count against the gas cap and the gas + oil cap; DUAL blocks get an oil output variable",
    f"{GB} Table III-2a (primary fuel, secondary fuel, dual-fuel flag)", AGG, "verified")
src("GenData_v4", "Generators", "n_units", "number of Gold Book unit rows in the block", "-", "information only", "-", AGG, "derived")
src("GenData_v4", "Generators", "pmax_winter_mw", "winter capability (DMNC), sum over the units", "MW",
    "output limit in Nov-Apr", f"{GB} Table III-2a, winter capability; retirements: Gold Book Tables IV-4/IV-5/IV-6 and "
    "NYISO STRP report 2026-04-15", AGG, "verified")
src("GenData_v4", "Generators", "pmax_summer_mw", "summer capability (DMNC), sum over the units", "MW",
    "output limit in May-Oct", f"{GB} Table III-2a, summer capability", AGG, "verified")
src("GenData_v4", "Generators", "cost_usd_per_mwh", "marginal cost on the primary fuel, average over the units weighted by "
    "winter capability", "$/MWh", "generation cost in the objective",
    "ALL COSTS IN 2023 US DOLLARS. unit cost = heat rate x fuel price + variable O&M. Heat rate: EPA CEMS fits in NYgrid-python gen_params_2024 / 2018, "
    "NYgrid genInfo.csv, else a default by unit type (assumed). Fuel price: NYISO 2023-2042 System & Resource Outlook fuel "
    "forecast, mean of the 52 weekly 2030 values by region (S16), constant all year, converted from 2030 nominal to 2023 dollars. Variable O&M by plant type: EPA Platform v6 documentation Ch. 4 Table 4-8 (existing units; midpoint of the published range for CC and CT), IC engines from EIA AEO2022 EMM assumptions Table 3 (data_v3 GenData sheet VOM), converted from 2019 / 2021 to 2023 dollars. Conversion: CPI-U (BLS) and 2.3 %/yr after 2025 (EIA AEO2023), data_v3 GenData sheet DollarYear. "
    "Nuclear: NYgrid-python 2018_profiles.xlsx Nuclear_GenCost",
    "data_v3 GenData cost_c1_usd_per_mwh (build_data_v3.py), then " + AGG, "public data + assumptions")
src("GenData_v4", "Generators", "cost_oil_usd_per_mwh", "marginal cost of DUAL blocks when burning oil (empty for the others)",
    "$/MWh", "cost of the oil output of DUAL blocks", "same as cost_usd_per_mwh with the secondary-fuel price (No.2 oil)",
    "data_v3 GenData cost_c1_secondary_usd_per_mwh, then " + AGG, "public data + assumptions")
FL = ("NYISO for NYSRC ICS #318, Winter Fuel Availability Constraints Modeling: Final Recommendations, 2026-07-08, slide 5 "
      "(IRM 2027-28 PBC); PDF in data_raw/nysrc (S17)")
src("GenData_v4", "FuelLimit", "tier", "fuel availability tier (1 = tightest)", "-", "chosen each hour from the NYCA load", FL,
    f"data_v3 GenData FuelAvailability, case {args.fuel_case}", "verified")
src("GenData_v4", "FuelLimit", "load_condition_pct_of_winter_peak", "tier definition in the source", "-", "information only", FL,
    "copied", "verified")
src("GenData_v4", "FuelLimit", "nyca_load_above_mw", "the tier applies in Dec-Feb hours with NYCA demand above this value "
    "(highest tier whose threshold is exceeded); below the tier-5 value there is no limit", "MW", "tier lookup",
    FL + f"; baseline winter peak {peak:,.0f} MW = {GB} Table I-3b",
    f"tier boundary (106.25, 103.75, 101.25, 98.75, 96.25 %) x {peak:,.0f} MW. The percentages are defined for the 2027-28 study "
    "year; using them with the 2030-31 peak assumes the same fuel availability in 2030", "derived / assumption")
src("GenData_v4", "FuelLimit", "gas_cap_mw", "limit on total gas-fired output in zones F-K", "MW",
    "sum of GAS and DUAL (gas part) output in F-K <= cap", FL, "copied (available_gas_mw). In the source the values are UCAP and "
    "are applied as unit derates in the reliability model; here they cap the total output (modelling choice). Applied in Dec-Feb "
    "(model/basic/config.py)", "verified value / use as an output cap is an assumption")
src("GenData_v4", "FuelLimit", "gas_plus_oil_cap_mw", "limit on total gas + oil output in zones F-K", "MW",
    "sum of GAS, DUAL (gas and oil) and OIL output in F-K <= cap", FL, "copied (total_available_fuel_mw)", "verified")

# ================================================================== NetData
lines3 = pd.concat([rd("NetData", "Lines"), rd("NetData", "NewLines")])
lines3 = lines3[lines3.in_model_default == 1]
lines = lines3[["line_id", "name", "from_zone", "to_zone", "limit_fwd_mw", "limit_rev_mw", "limit_fwd_winter_mw",
                "limit_rev_winter_mw"]].reset_index(drop=True)
g0 = rd("NetData", "InterfaceGroups").set_index("group_id")
g1 = rd("NetData", "InterfaceGroups_New").set_index("group_id")
grp_src = {**g0.source.to_dict(), **g1.source.to_dict()}
g = pd.concat([g0.drop(index=[i for i in g1.index if i in g0.index]), g1]).sort_index()
lid = list(lines.line_id)
groups = g[["name", "limit_mw"] + lid].fillna(0).reset_index()
groups[lid] = groups[lid].astype(int)
lines_detail = lines3[["line_id", "name", "from_zone", "to_zone", "in_service_date", "limit_fwd_source", "limit_rev_source",
                       "notes"]].reset_index(drop=True)
grp_detail = pd.DataFrame(dict(line_id=groups.group_id, name=groups.name, from_zone="", to_zone="", in_service_date="",
                               limit_fwd_source=[grp_src[i] for i in groups.group_id], limit_rev_source="", notes="interface group"))
lines_detail = pd.concat([lines_detail, grp_detail], ignore_index=True)

NL = ("NYSRC IRM 2026-27 Table A.12 and IRM 2027-28 PBC topology update (2026-06-03); gaps from NYgrid if_lims_prop.csv; "
      "N01/N02 = Propel NY Energy (NYISO Board decision 2023-06-13; 2026 Gold Book Table VII). Source of each value: sheet Lines_detail")
src("NetData_v4", "Lines", "line_id, name, from_zone, to_zone", "zone-to-zone link; flow is positive from from_zone to to_zone",
    "-", "transport network between zones", NL,
    "data_v3 NetData Lines + NewLines, rows with in_model_default = 1 (no external ties: imports are off)", "verified")
src("NetData_v4", "Lines", "limit_fwd_mw, limit_rev_mw", "transfer limit from->to and to->from, summer", "MW",
    "-limit_rev <= flow <= limit_fwd in May-Oct", NL, "copied. Propel NY (N01, N02) is in service from 2030-05-31 but is "
    "switched on for the whole year; its limit is an assumed 2/3 : 1/3 split of the +1,906 MW export increase",
    "verified / reverse limits and Propel split partly assumed")
src("NetData_v4", "Lines", "limit_fwd_winter_mw, limit_rev_winter_mw", "same, winter", "MW",
    "-limit_rev <= flow <= limit_fwd in Nov-Apr", NL, "copied (differs from summer only for West Central reverse)", "verified")
src("NetData_v4", "InterfaceGroups", "group_id, name, limit_mw", "limit on a weighted sum of line flows", "MW",
    "sum(coefficient x flow) <= limit_mw, all hours",
    "NYSRC IRM 2026-27 Table A.12; IG3 = 1,598 MW + 1,906 MW (Propel NY Alternate Solution 5 export increase)",
    "data_v3 NetData InterfaceGroups, with IG3 replaced by the row in InterfaceGroups_New", "verified")
src("NetData_v4", "InterfaceGroups", "L01..N02", "coefficient of each line flow in the group (+1 / -1 / 0)", "-",
    "interface group constraint", "same", "copied", "verified")

# ================================================================== ESSData
ez = rd("ESSData", "ESS_existing_zone")
ez["type"] = np.where(ez.type.str.startswith("battery"), "battery", ez.type)
existing = ez.rename(columns={"energy_mwh_assumed": "energy_mwh"})[["zone", "type", "power_mw", "energy_mwh"]]


def goal(item):
    r = goals3[goals3["item"] == item].iloc[0]
    return float(r["value"]), str(r["source"])


gs, gs_src = goal("nys_psc_bulk_new_2030")
goals = pd.DataFrame(dict(area=["NYCA"], min_new_storage_mw=[gs]))
# ESS_cost_model holds Excel formulas in the workbook (no stored values until Excel recalculates), so read its csv copy
cm = pd.read_csv(os.path.join(args.src, "csv", "ESSData_v3__ESS_cost_model.csv")).set_index("item")[args.ess_cost_case]
assert cm.notna().all(), "ESS_cost_model has empty values"
ess_par = pd.DataFrame([
    dict(item="c_power_usd_per_mw_yr", value=float(cm["c^P (model units)"]), unit="$/MW-yr"),
    dict(item="c_energy_usd_per_mwh_yr", value=float(cm["c^E (model units)"]), unit="$/MWh-yr"),
    dict(item="battery_round_trip_eff", value=float(cm["round-trip efficiency"]), unit="fraction"),
    dict(item="duration_min_h", value=float(cm["duration range tau_min"]), unit="h"),
    dict(item="duration_max_h", value=float(cm["duration range tau_max"]), unit="h"),
    dict(item="pumped_storage_round_trip_eff", value=0.75, unit="fraction"),
])

src("ESSData_v4", "Existing", "zone, type, power_mw", "storage taken as given in 2030, by zone: units in service (nameplate) plus the two "
    "committed batteries in zone J (Astoria Energy Storage 100 MW, Arthur Kill Energy Storage 1 15 MW). Type battery (includes one "
    "20 MW flywheel in zone F) or pumped storage", "MW", "existing battery and pumped-storage power; batteries count toward the goals",
    f"in service: {GB} Tables III-2a / III-2b (unit types ES, PS). Committed: NYISO Short-Term Reliability Process report 2026-04-15 "
    f"(selected solutions); {GB} Table IV-1a (zone, duration). All other queue projects are left out: the model decides new storage",
    "data_v3 ESSData ESS_existing summed by zone and type (column status says in service or committed)", "verified")
src("ESSData_v4", "Existing", "energy_mwh", "energy capacity", "MWh", "state-of-charge limit of existing storage",
    "assumed duration: 4 h batteries, 10 h pumped storage (the Gold Book gives MW only); committed batteries: 4 h as listed in Table IV-1a", "power_mw x duration", "assumption")
src("ESSData_v4", "Goals", "area = NYCA, min_new_storage_mw", "statewide goal for NEW bulk storage by 2030", "MW",
    "sum of new storage power over all zones >= goal (existing and committed storage do not count)",
    gs_src + ". New York's 6 GW by 2030 goal = 1.3 GW being procured or under contract + 4.7 GW new, of which 3,000 MW bulk, "
    "1,500 MW retail and 200 MW residential. Links: https://www.nyserda.ny.gov/About/Newsroom/2024-Announcements/2024_06_20-Governor-Hochul-Announces-Approval-Of-New-Yorks-Nation-Leading ; https://www.nyserda.ny.gov/All-Programs/Energy-Storage-Program",
    "copied from data_v3 GoalData Goals (nys_psc_bulk_new_2030). Only the bulk part is used: retail and residential storage "
    "connect to the distribution system or sit behind the meter, outside a zonal transmission model. No zonal goals "
    "(NYC 500 MW is a 2025 goal, Long Island 750 MW a non-binding load share; both kept in data_v3 for reference)",
    "verified value / choice of the bulk part is a modelling decision")
ATB = "NREL 2025 Annual Technology Baseline v2, Utility-Scale Battery, Moderate scenario, year 2030, 2-10 h (2023 USD)"
src("ESSData_v4", "Parameters", "c_power_usd_per_mw_yr", "annualised cost of Li-ion power capacity", "$/MW-yr",
    "first-stage investment cost of x^P",
    ATB + "; lifetime 15 yr and FOM: Cole et al. (2025) NREL/TP-6A40-93281; discount rate 7 % real and ITC 30 % (IRC s.48E): assumptions",
    "data_v3 ESSData ESS_cost_model: CRF x (1 - ITC) x capex_P + FOM_P, capex_P = intercept of CAPEX ($/kW) vs duration, CRF = 0.1098",
    "public data + assumptions (r, ITC)")
src("ESSData_v4", "Parameters", "c_energy_usd_per_mwh_yr", "annualised cost of Li-ion energy capacity", "$/MWh-yr",
    "first-stage investment cost of x^E", "same",
    "data_v3 ESSData ESS_cost_model: CRF x (1 - ITC) x capex_E + FOM_E, capex_E = slope of CAPEX ($/kW) vs duration",
    "public data + assumptions (r, ITC)")
src("ESSData_v4", "Parameters", "battery_round_trip_eff", "round-trip efficiency of batteries (new and existing)", "fraction",
    "charge and discharge efficiency = square root", ATB, "copied from data_v3 ESSData ESS_cost_model", "verified")
src("ESSData_v4", "Parameters", "duration_min_h, duration_max_h", "allowed duration (energy / power) of new storage", "h",
    "duration_min x^P <= x^E <= duration_max x^P", "duration range covered by the NREL ATB cost data",
    "copied from data_v3 ESSData ESS_cost_model", "verified")
src("ESSData_v4", "Parameters", "pumped_storage_round_trip_eff", "round-trip efficiency of existing pumped storage", "fraction",
    "charge and discharge efficiency = square root",
    "assumption, in line with NYS grid studies: 'Quantifying the multi-scale and multi-resource impacts of large-scale adoption of "
    "renewable energy sources', arXiv:2307.11076, Sec. 4.4, models the Gilboa pumped hydro "
    "plant with 75 % round-trip efficiency (and batteries with 85 %)", "set in this script", "assumption (literature value)")

# ================================================================== write
BOOKS = {
    "DemData_v4": {"Scenarios": scen, **dem, "Parameters": dem_par},
    "REData_v4": re,
    "GenData_v4": {"Generators": gen, "FuelLimit": fuel},
    "NetData_v4": {"Lines": lines, "InterfaceGroups": groups},
    "ESSData_v4": {"Existing": existing, "Goals": goals, "Parameters": ess_par},
    "DataSources_v4": {"Sources": pd.DataFrame(SRC), "Lines_detail": lines_detail},
}
for book, sheets in BOOKS.items():
    with pd.ExcelWriter(os.path.join(args.out, book + ".xlsx"), engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            ws.freeze_panes = "A2"
            for k, col in enumerate(df.columns, 1):
                w = max(len(str(col)), int(df[col].astype(str).str.len().clip(upper=70).max() if len(df) else 0)) + 2
                ws.column_dimensions[ws.cell(row=1, column=k).column_letter].width = min(max(w, 9), 72)
    print(f"{book}.xlsx:", {k: v.shape for k, v in sheets.items()})

# every data column must have a row in Sources
S = pd.DataFrame(SRC)
for book, sheets in BOOKS.items():
    if book == "DataSources_v4":
        continue
    for name in sheets:
        assert ((S.workbook == book) & (S.sheet == name)).any(), (book, name)
for book, sheets in BOOKS.items():          # no empty value may reach the model inputs
    if book == "DataSources_v4":
        continue
    for name, df in sheets.items():
        bad = df.drop(columns=[c for c in ("cost_oil_usd_per_mwh",) if c in df.columns]).isna().sum().sum()
        assert bad == 0, f"{book} {name}: {bad} empty values"
print("generators:", len(gen), "blocks,", round(gen.pmax_winter_mw.sum()), "MW winter | lines:", len(lines), "| groups:", len(groups))
