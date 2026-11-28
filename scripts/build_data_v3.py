"""
build_data.py -- builds the NYISO zonal planning data folder (GenData, NetData, DemData, REData, GoalData).

Usage:  python build_data.py --src <folder with cloned repos> --out <output folder>

Raw inputs (all public):
  NYgrid-python  https://github.com/boyuan276/NYgrid-python   (data/thermal, data/grid, data/from_nyiso)
  NYgrid         https://github.com/AndersonEnergyLab-Cornell/NYgrid (Data/thermalGenHourly_2021.csv)
Everything that is NOT read from those files is typed in the "MANUAL INPUTS" block below, with its source.
To update (e.g. 2026 Gold Book zonal forecast, newer hourly load), edit that block or swap the csv and re-run.
"""
import argparse, os
import numpy as np
import pandas as pd

ZONES = list("ABCDEFGHIJK")
ap = argparse.ArgumentParser()
ap.add_argument("--src", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data_raw", "ext"),
                help="folder holding the NYgrid repos (default: data_raw/ext)")
ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data_raw", "data_v3"))
ap.add_argument("--gb26", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data_raw", "data_gb26_parsed"),
                help="folder with gb26_*.csv produced by parse_gb26*.py from the 2026 Gold Book PDF")
args = ap.parse_args()
GB26_DIR = args.gb26
NGP = os.path.join(args.src, "boyuan276_NYgrid-python", "repo", "data")
NYG = os.path.join(args.src, "AndersonEnergyLab-Cornell_NYgrid", "repo", "Data")
OUT = args.out
os.makedirs(os.path.join(OUT, "csv"), exist_ok=True)
BASE_YEAR = 2021          # latest full year of NYISO hourly zonal load shipped in the repos

# =============================================================================
# MANUAL INPUTS  (status: V = verified from the cited document, A = assumption / estimate)
# =============================================================================
# --- 2030 zonal demand targets. NYISO 2026 Gold Book (Apr 2026), Tables I-2 / I-3a / I-3b, baseline  [V]
T2030 = pd.DataFrame({
    "zone": ZONES,
    "energy_gwh_2030":        [16330, 11710, 15010, 7340, 6880, 11080, 10850, 2710, 5950, 51180, 21120],
    "summer_cp_mw_2030":      [2908, 2111, 2523, 912, 1168, 2178, 2410, 617, 1362, 10900, 5161],
    "winter_cp_mw_2030_31":   [2376, 1916, 2673, 1085, 1345, 1938, 1906, 527, 1023, 7900, 3621],
})
assert T2030.energy_gwh_2030.sum() == 160160 and T2030.summer_cp_mw_2030.sum() == 32250 and T2030.winter_cp_mw_2030_31.sum() == 26310
# --- weather percentiles, 2026 Gold Book Tables I-6a/b (energy 2030) and I-7c/d/f (winter coincident peak 2030-31)  [V]
WEATHER = pd.DataFrame({
    "zone": ZONES,
    "energy_gwh_2030_p10":  [16196, 11591, 14893, 7303, 6824, 10968, 10714, 2671, 5874, 50591, 20814],
    "energy_gwh_2030_p90":  [16464, 11829, 15127, 7377, 6936, 11192, 10986, 2749, 6026, 51769, 21426],
    "winter_cp_mw_p10":     [2260, 1822, 2542, 1032, 1279, 1843, 1813, 501, 973, 7513, 3444],
    "winter_cp_mw_p50":     [2376, 1916, 2673, 1085, 1345, 1938, 1906, 527, 1023, 7900, 3621],
    "winter_cp_mw_p90":     [2500, 2016, 2812, 1141, 1415, 2039, 2005, 554, 1076, 8311, 3809],
    "winter_cp_mw_p99":     [2606, 2102, 2932, 1190, 1475, 2126, 2091, 578, 1122, 8666, 3972],
})
assert WEATHER.winter_cp_mw_p90.sum() == 27678 and WEATHER.winter_cp_mw_p99.sum() == 28860 and WEATHER.winter_cp_mw_p10.sum() == 25022
assert WEATHER.energy_gwh_2030_p90.sum() == 161881 and WEATHER.energy_gwh_2030_p10.sum() == 158439
# --- large-load forecast inside the baseline. 2026 Gold Book Table I-14  [V]
LARGE_LOAD = pd.DataFrame({
    "zone": ZONES,
    "energy_gwh_2030":      [2940, 2700, 1080, 3310, 500, 0, 1720, 0, 0, 0, 530],
    "summer_mw_2030":       [440, 411, 170, 435, 65, 0, 241, 0, 0, 0, 69],
    "winter_mw_2030_31":    [440, 411, 180, 435, 65, 0, 241, 0, 0, 0, 136],
    "flexible_mw_2030":     [240, 0, 0, 435, 0, 0, 0, 0, 0, 0, 0],
    "energy_gwh_2026":      [1820, 60, 0, 1250, 110, 0, 400, 0, 0, 0, 0],
    "winter_mw_2026_27":    [440, 11, 0, 169, 15, 0, 72, 0, 0, 0, 0],
})
assert LARGE_LOAD.energy_gwh_2030.sum() == 12780 and LARGE_LOAD.winter_mw_2030_31.sum() == 1908 and LARGE_LOAD.summer_mw_2030.sum() == 1831
BTM_ESS_2030 = dict(zip(ZONES, [21, 16, 90, 2, 116, 99, 136, 49, 88, 533, 78]))   # 2026 Gold Book Table I-12a [V]
assert sum(BTM_ESS_2030.values()) == 1228
# --- winter weather scenarios for the stochastic model: Gold Book percentiles, probabilities by quantile bins  [V peaks, A probabilities]
#     bin edges 0-0.25-0.75-0.95-1.0 -> representatives p10, p50, p90, p99
# --- winter scenarios: 2 x 2 of intensity (2030 winter peak) and duration (cold-spell shape)  [targets V, probabilities A]
#     id, label, intensity, duration, shape, target NYCA peak (MW), probability
SCEN_DEF = [("S1", "typical winter", "low", "short", None, None, 0.55),
            ("S2", "short severe cold snap", "high", "short", "elliott", "p99", 0.15),
            ("S3", "prolonged moderate cold", "low", "long", "fern", "p50", 0.20),
            ("S4", "prolonged severe cold", "high", "long", "fern", "p99", 0.10)]
# --- fuel CO2 factors, t CO2 / MMBtu. EPA GHG Emission Factors Hub 2025 (= 40 CFR 98 Table C-1)  [V]
CO2_EF = {"NG": 0.05306, "FO2": 0.07396, "KER": 0.07520, "FO6": 0.07510, "MTE": 0.0, "REF": 0.0, "WD": 0.0, "UR": 0.0}
# --- one dollar year for all costs: 2023 USD (the year of the NREL ATB storage costs)  [V index / A projection]
#     value in 2023$ = value x CPI(2023) / CPI(year of the value). CPI-U, all items, U.S. city average, annual average
#     (1982-84 = 100), U.S. Bureau of Labor Statistics. Years after 2025: CPI grows 2.3 % per year, the average annual
#     growth of the all-urban CPI in the EIA AEO2023 Reference case (Table 20, Macroeconomic Indicators), the outlook the
#     NYISO fuel price forecast is based on.
DOLLAR_YEAR = 2023
CPI_U = {2018: 251.107, 2019: 255.657, 2021: 270.970, 2023: 304.702, 2024: 313.689, 2025: 321.943}
CPI_LAST, CPI_GROWTH = 2025, 0.023
CPI_SRC = "BLS CPI-U, all items, U.S. city average, annual average (1982-84=100)"
CPI_PROJ = "projected: CPI 2025 x 1.023^(year-2025); 2.3 %/yr = all-urban CPI growth in the EIA AEO2023 Reference case (Table 20)"


def cpi(year):
    return CPI_U[year] if year <= CPI_LAST else CPI_U[CPI_LAST] * (1 + CPI_GROWTH) ** (year - CPI_LAST)


def to_base(year):
    """Factor that turns a value in dollars of `year` into DOLLAR_YEAR dollars."""
    return CPI_U[DOLLAR_YEAR] / cpi(year)


# --- variable O&M ($/MWh) by plant type, from published tables, converted to DOLLAR_YEAR dollars  [V]
EPA_VOM = ("EPA Power Sector Modeling Platform v6 (Post-IRA 2022 Reference Case) documentation, Chapter 4, Table 4-8 "
           "'VOM Assumptions in v6', existing units, 2019$/MWh")
EIA_VOM = ("EIA, Assumptions to the Annual Energy Outlook 2022: Electricity Market Module, Table 3 (Sargent & Lundy, Dec 2019), "
           "new units, 2021$/MWh")
VOM_TABLE = [  # key, applies to, value in its own dollar year, dollar year, published value, source, rule
    ("CC", "combined cycle (CC)", 3.08, 2019, "2.14 - 4.02", EPA_VOM, "Combined Cycle, no NOx control: midpoint of the published range"),
    ("CT", "gas turbine and jet engine (GT, JE)", 5.565, 2019, "4.61 - 6.52", EPA_VOM, "Combustion Turbine, no NOx control: midpoint of the published range"),
    ("ST", "steam turbine on gas or oil (ST)", 0.88, 2019, "0.88", EPA_VOM, "Oil/gas Steam, no NOx control (consumables only)"),
    ("WASTE", "refuse and landfill gas (fuel REF, MTE; any unit type)", 6.94, 2019, "6.94", EPA_VOM, "Landfill Gas / Municipal Solid Waste"),
    ("IC", "internal combustion on gas or oil (IC)", 5.96, 2021, "5.96", EIA_VOM, "Internal combustion engine (the EPA table has no IC row)"),
    ("NUC", "nuclear (NB, NP)", np.nan, 2018, "1.25 - 2.83 by plant", "NYgrid-python data/thermal/2018_profiles.xlsx, sheet Nuclear_GenCost",
     "plant-specific cost used as the whole generation cost; taken as 2018 dollars (the year of the profile file, assumed)"),
]
NUC_DOLLAR_YEAR = 2018
_V = {k: round(v * to_base(y), 2) for k, _, v, y, *_ in VOM_TABLE}
VOM_BY_TYPE = {"CC": _V["CC"], "GT": _V["CT"], "JE": _V["CT"], "ST": _V["ST"], "IC": _V["IC"], "CG": _V["CC"]}
WASTE_FUELS = ("REF", "MTE", "WD")
# --- default heat rate (MMBtu/MWh), min-load ratio, ramp (fraction of Pmax per hour)  [A]; VOM from VOM_TABLE
DEF = {  # unit type: (heat rate, VOM, pmin ratio, ramp frac/h)
    "CC": (7.5, VOM_BY_TYPE["CC"], 0.45, 0.6), "ST": (10.5, VOM_BY_TYPE["ST"], 0.25, 0.3), "GT": (12.5, VOM_BY_TYPE["GT"], 0.0, 1.0),
    "JE": (12.5, VOM_BY_TYPE["JE"], 0.0, 1.0), "IC": (10.0, VOM_BY_TYPE["IC"], 0.0, 1.0), "CG": (9.0, VOM_BY_TYPE["CG"], 0.30, 0.5),
    "NP": (0.0, 0.0, 0.75, 0.1), "NB": (0.0, 0.0, 0.75, 0.1)}
# --- confirmed retirements by end of 2029 (name pattern, date, basis)  [V]
RETIRE = [
    (r"^Danskammer [1-4]$", "2027-01-15",
     "NYISO IRM 2027-28 PBC deactivations list (NYSRC ICS 2026-07-08): expected deactivation, 493.5 MW Zone G"),
    (r"^Pinelawn Power 1$", "2026-05-15",
     "NYISO STRP report 2026-04-15: not retained, ISP agreement ends May 15 2026, may deactivate after"),
    (r"^South Cairo$", "2024-03-31", "2025 Gold Book Table IV-4: retired 03/31/2024 (still listed in the 2024 unit table)"),
    (r"^Arthur Kill Cogen$", "2024-03-02", "2025 Gold Book Table IV-3: status I (inactive) since 03/02/2024"),
    (r"^Astoria GT 01$", "2025-05-01", "2025 Gold Book Table IV-5: notice of proposed deactivation, 05/01/2025"),
    (r"^Coxsackie GT$", "2026-05-31", "2025 Gold Book Table IV-5: notice of proposed deactivation, 05/31/2026"),
    (r"^Gowanus [23]-[1-8]$", "2029-05-01",
     "NYISO STRP report 2026-04-15: retained to May 1 2029, the latest date the DEC Peaker Rule allows (AlphaGen withdrew its notice Apr 2026)"),
    (r"^Narrows [12]-[1-8]$", "2029-05-01",
     "NYISO STRP report 2026-04-15: retained to May 1 2029, the latest date the DEC Peaker Rule allows (AlphaGen withdrew its notice Apr 2026)"),
]
# --- at-risk flags (scenario lever, not confirmed)  [A]
AT_RISK = [
    (r"^(Gowanus [56]|Kent|Pouch|Hellgate [12]|Harlem River [12]|Vernon Blvd [23]|Brentwood)$",
     "2025 Gold Book Table IV-6: NYPA small gas plants, potential status change 12/31/2030 (state rules / climate policy)"),
    (r"^Arthur Kill GT 1$", "2025 Gold Book Table IV-6: DEC Peaker Rule status change from 05/01/2025"),
    (r"^R\. E\. Ginna$", "Licence expires 2029-09-18; subsequent licence renewal docketed by NRC July 2026 (assumed to continue)"),
    (r"^Nine Mile Point 1$", "Licence expires 2029; subsequent licence renewal application filed 2026 (assumed to continue)"),
]
RETAINED = [  # units with a deactivation notice or age flag that NYISO / PSEG-LI keep in service (overrides AGE_RISK)
    (r"^(Shoreham [12]|Glenwood GT 03|Far Rockaway GT[12])$",
     "NYISO STRP report 2026-04-15: retained (water injection at Shoreham 1-2 and Glenwood GT 3 by May 2027; Far Rockaway notice withdrawn)"),
]
AGE_RISK = ("GT/JE unit in Zone J or K in service before 1976 (>=55 years old in 2030): "
            "proxy for the NYISO RNA aging-generation assumption")
# --- new generators by 2029, GenData format  [V capacity/COD; zone from interconnection point]
NEWGEN = [
    # name, zone, unit_type, fuel, MW, COD, source
    ("Sunrise Wind", "K", "OSW", "WND", 924.0, "2027-07-31",
     "NYSERDA contract 924 MW; 2026 Gold Book Table IV-1a COD Jul-27 (1,085.7 MW plate incl. uprate); developer: full COD H2 2027"),
    ("Empire Wind 1", "J", "OSW", "WND", 816.0, "2027-07-31",
     "2026 Gold Book Table IV-1a: 816 MW, COD Jul-27; NYISO STRP report lists it as a selected solution"),
]
# --- 2030 renewable capacity (MW), statewide.  NYISO 2025-2044 Outlook, Figure 6, Base Case 2035  [V number, A as a 2030 proxy]
RE2030_FIRM = {"LBW": 3269.0, "OSW": 1872.0, "UPV": 2546.0}
# --- paper Table 5 (Ahmadi et al. 2025, Applied Energy 401:126706): CLCPA-aligned 2030 zonal capacity  [V]
PAPER_T5 = {
    "LBW": dict(A=2692, B=390, C=1923, D=1935, E=1821),
    "OSW": dict(J=6391, K=2609),
    "UPV": dict(A=5748, B=656, C=3585, E=2268, F=4661, G=2636, K=77),
    "DPV": dict(A=704, B=218, C=596, D=69, E=673, F=827, G=684, H=61, I=90, J=672, K=846),
    "HYD": dict(A=2675, B=64, C=109, D=915, E=376, F=270, G=76),
}
# --- existing wind / solar / OSW units and proposed projects now come from the parsed 2026 Gold Book (gb26/*.csv)
GB26_DEACT_PTID = [24146]   # Madison Wind Power, 2026 GB Table IV-4 (deactivated 09/05/2025)
_unused = [
    ("C","UPV",90.0),("F","UPV",90.5),("C","LBW",289.8),("D","LBW",449.0),("K","UPV",36.0),("C","UPV",20.0),("F","UPV",20.0),("F","UPV",20.0),
    ("B","LBW",200.1),("G","UPV",20.0),("G","UPV",10.0),("G","UPV",20.0),("E","UPV",20.0),("C","UPV",20.0),("E","UPV",20.0),("C","UPV",18.0),
    ("C","UPV",20.0),("B","UPV",20.0),("A","LBW",339.1),("C","UPV",54.0),("D","UPV",180.0),("G","UPV",100.0),("F","UPV",60.0),("E","UPV",20.0),
    ("A","UPV",100.0),("E","LBW",100.8),("B","UPV",180.0),("C","UPV",93.5),("C","UPV",86.8),("B","UPV",280.0),("F","UPV",20.0),("G","UPV",20.0),
    ("E","UPV",119.0),("B","UPV",135.0),("A","UPV",270.0),("E","UPV",240.0),("C","LBW",147.0),("C","UPV",140.0),("F","UPV",20.0),("B","UPV",500.0),
    ("C","UPV",20.0),("F","UPV",20.0),("F","UPV",20.0),("E","UPV",20.0),("E","UPV",20.0),("F","UPV",20.0),("B","UPV",20.0),("E","UPV",120.0),
    ("E","UPV",20.0),("D","UPV",100.0),("E","UPV",100.0),("B","UPV",200.0),("E","UPV",20.0),("B","UPV",20.0),("B","UPV",200.0),("E","UPV",127.0),
    ("B","UPV",132.4),("E","UPV",20.0),("C","UPV",20.0),("C","UPV",160.0),("F","UPV",20.0),("E","UPV",250.0),("E","UPV",20.0),("E","UPV",20.0),
    ("B","UPV",20.0),("A","UPV",200.0),("C","UPV",450.9),("F","UPV",200.0),("F","UPV",100.0),("C","LBW",72.0),("C","LBW",99.0),("A","UPV",93.0),
    ("E","UPV",12.1),("D","UPV",250.0),("D","UPV",200.0),("C","UPV",115.2),("C","UPV",20.0),
]
WIND_NAMEPLATE_BASE = 2192.0   # NY installed wind 2022 (used to turn 2021 NYCA wind MW into a capacity factor)  [V: Wikipedia; A as 2021 value]
OSW_CF_TARGET = 0.42       # annual offshore capacity factor used to stretch the onshore shape  [A]
# Utility PV: hourly shape = ISO New England solar output in 2021 (EIA-930), the same weather year as the load and wind data
# (the NYISO did not report solar separately to the EIA in 2021); level = New York annual capacity factor from the 2026 Gold Book.
EIA_PV_FILE = os.path.join(args.src, "..", "eia", "eia930_isne_solar_2021.csv")
# --- current internal interface limits (MW). IRM 2026-27 Table A.12 (NYSRC) where available, else NYgrid if_lims_prop
#     id, name, from, to, fwd (from->to), rev (to->from), fwd source, rev source
LINES = [
    ("L01", "Dysinger East", "A", "B", 1900, 1900, "IRM 2027-28 PBC topology update (NYSRC ICS 2026-06-03): 1,925 -> 1,900", "assumed = forward"),
    ("L02", "West Central", "B", "C", 1500, 2125, "IRM 2026-27 Table A.12",
     "IRM 2027-28 PBC topology update: summer 2,125 (was 2,225); winter 2,750 in limit_rev_winter_mw"),
    ("L03", "Volney East", "C", "E", 5650, 5650, "NYgrid if_lims_prop.csv", "assumed = forward"),
    ("L04", "Moses South", "D", "E", 3000, 1600, "IRM 2027-28 PBC topology update: 3,500 -> 3,000 (short-term violation persists into 2027)", "IRM 2026-27 Table A.12"),
    ("L05", "Central East", "E", "F", 3885, 3885, "IRM 2026-27 Table A.12 (top step of dynamic limit)", "assumed = forward"),
    ("L06", "Marcy South", "E", "G", 2300, 1600, "NYgrid if_lims_prop.csv", "NYgrid if_lims_prop.csv"),
    ("L07", "Capital-Hudson Valley", "F", "G", 5400, 5400, "NYgrid if_lims_prop.csv", "assumed = forward"),
    ("L08", "UPNY-ConEd", "G", "H", 7050, 7050, "NYgrid if_lims_prop.csv (IRM: no modeling change)", "assumed = forward"),
    ("L09", "Millwood South", "H", "I", 8450, 8450, "NYgrid if_lims_prop.csv", "assumed = forward"),
    ("L10", "Dunwoodie South", "I", "J", 4225, 4225, "IRM 2026-27 Table A.12", "assumed = forward"),
    ("L11", "ConEd-LIPA (Y49/Y50)", "I", "K", 1293, 385, "IRM 2026-27 Table A.12", "IRM 2026-27 Table A.12"),
    ("L12", "Jamaica ties", "J", "K", 305, 485, "IRM 2026-27 Table A.12", "IRM 2026-27 Table A.12"),
]
WINTER_LIMITS = {"L02": (None, 2750)}   # (fwd, rev) winter limits where NYISO gives one; IRM 2027-28 PBC [V]
GROUPS = [  # group id, name, limit MW, {line: coefficient on flow from->to}, source
    ("IG1", "Central East + Marcy Group", 5590, {"L05": 1, "L06": 1}, "IRM 2026-27 Table A.12 (top step)"),
    ("IG2", "UPNY-SENY", 7150, {"L06": 1, "L07": 1}, "IRM 2026-27 Table A.12"),
    ("IG3", "Zone K export to I/J", 1598, {"L11": -1, "L12": -1}, "IRM 2026-27 Table A.12"),
    ("IG4", "Zone A export", 2500, {"L01": 1}, "IRM 2026-27 Table A.12"),
]
PROPEL_EXPORT_MW = 1906     # LIPA->ConEd transfer-limit increase of Propel Alternate Solution 5 (Propel NY presentation to NYISO, 2022-10-24) [V]
NEWLINES = [
    # id, name, from, to, fwd, rev, in service, by2029, in_model_default, source, notes
    ("N01", "Propel NY Energy (2 x Shore Road-Sprain Brook 345 kV)", "I", "K", round(PROPEL_EXPORT_MW * 2 / 3), round(PROPEL_EXPORT_MW * 2 / 3),
     "2030-05-31", 0, 1, "NYISO Board decision 2023-06-13; NYPA map 2026-08 (Q2 2030); 2026 Gold Book Table VII (Q1289, S 2030)",
     "Limit = 2/3 of +1,906 MW export increase (assumed split by number of ties; import direction assumed equal)"),
    ("N02", "Propel NY Energy (East Garden City-Tremont 345 kV)", "J", "K", round(PROPEL_EXPORT_MW / 3), round(PROPEL_EXPORT_MW / 3),
     "2030-05-31", 0, 1, "NYISO Board decision 2023-06-13; NYPA map 2026-08 (Q2 2030); 2026 Gold Book Table VII (Q1289, S 2030)",
     "Limit = 1/3 of +1,906 MW export increase (assumed split; import direction assumed equal)"),
    ("N03", "Smart Path Connect (Moses-Adirondack-Porter 345 kV)", "D", "E", 0, 0,
     "2026-06-22", 1, 0, "Governor's office release 2026-06-22; IRM 2026-27 topology changes",
     "Already inside current Moses South limit (2,650 -> 3,500 MW). Listed for traceability only"),
    ("N04", "Champlain Hudson Power Express (HVDC, Hydro-Quebec to Astoria)", "HQ", "J", 1250, 0,
     "2026-06-16", 1, 0, "In service 2026-06-16 (trade press); 2026 Gold Book Table VII: Q631 1,000 MW + Q887 250 MW, VSC-HVDC",
     "External import tie: switched off under the no-import assumption. Turn on to test a firm 1,250 MW injection in J"),
    ("N05", "Clean Path NY (HVDC, Zone E to J)", "E", "J", 1300, 0,
     "TBD", 0, 0, "Listed in 2025 Gold Book Table VII (Q1288, S 2028) but no longer in the 2026 Gold Book; NYPA map 2026-08: TBD",
     "Not assumed in service by 2030"),
]
# =============================================================================
SRC_ROWS = []   # (file, sheet, data item, source, status, how it was built)
def src(file, sheet, item, source, status, method):
    SRC_ROWS.append(dict(file=file, sheet=sheet, data_item=item, source=source, status=status, method=method))

# ------------------------------------------------------------------ GenData (v3: 2026 Gold Book Table III-2a, parsed by parse_gb26.py)
GB26 = pd.read_csv(os.path.join(GB26_DIR, "gb26_units.csv"))
GB26["ptid_num"] = pd.to_numeric(GB26.ptid, errors="coerce")
THERMAL_TYPES = ["CC", "ST", "GT", "JE", "IC", "CG", "NB", "NP"]
mk = GB26[(GB26.table == "III-2a") & GB26.unit_type.isin(THERMAL_TYPES) & (GB26.fuel1 != "WAT")].copy()
dead = mk[(mk.cap_sum_mw.fillna(0) == 0) & (mk.cap_win_mw.fillna(0) == 0)]
th = mk.drop(dead.index)
# heat-rate fits (CEMS-based) by PTID: 2024 file first, then 2018 file, then NYgrid genInfo
def hr_by_ptid(path):
    g = pd.read_excel(path)
    g = g[(g.heat_1 > 0) & (g.max_gen > 0)]
    g["w"] = g.heat_1 * g.max_gen
    a = g.groupby("PTID").agg(w=("w", "sum"), mx=("max_gen", "sum"), h0=("heat_0", "sum"), eco=("eco_min", "sum"))
    return pd.DataFrame({"h1": a.w / a.mx, "h0": a.h0.clip(lower=0), "eco": a.eco, "mx": a.mx})
h24 = hr_by_ptid(os.path.join(NGP, "thermal", "gen_params_2024.xlsx"))
h18 = hr_by_ptid(os.path.join(NGP, "thermal", "gen_params_2018.xlsx"))
gi = pd.read_csv(os.path.join(NGP, "grid", "genInfo.csv")).drop_duplicates("PTID").set_index("PTID")

# Fuel prices: NYISO 2023-2042 System & Resource Outlook fuel price forecast (Forecasts.xlsx, sheets Fuel_NG_Weekly,
# Fuel_DFO+RFO_Weekly, $nominal/MMBtu), 2030 weekly values averaged over the year.  [V]
# One constant price per region for all hours and scenarios: no seasonal or storm price spikes (team decision 2026-11-24).
FP_SRC = os.path.join(args.src, "..", "nyiso", "outlook_2023_2042", "fuel_weekly_2030_extract.csv")
fp30 = pd.read_csv(FP_SRC)
fpw = pd.Series({
    "NG_A2E": fp30["NG_A-E"].mean(), "NG_F2I": fp30["NG_F-I"].mean(), "NG_J": fp30["NG_ZONEJ"].mean(), "NG_K": fp30["NG_ZONEK"].mean(),
    "FO2_UPNY": fp30["DFO_UPNY"].mean(), "FO2_DSNY": fp30["DFO_DSNY"].mean(),
    "FO6_UPNY": fp30["RFO_UPNY"].mean(), "FO6_DSNY": fp30["RFO_DSNY"].mean()}).round(3)
fpw["KER"] = fpw["FO2_DSNY"]          # [A] kerosene priced as distillate (one unit; the forecast has no kerosene series)
fpw_nominal = fpw.copy()                # 2030 nominal dollars, as published
FUEL_YEAR = 2030
fpw = (fpw_nominal * to_base(FUEL_YEAR)).round(3)     # DOLLAR_YEAR dollars
# kept for reference only: the 2021 annual means used by NYgrid (2017 CARIS Phase 1 forecast values for 2021)
_fp21 = pd.read_csv(os.path.join(NGP, "from_nyiso", f"fuelPriceWeekly_{BASE_YEAR}.csv")).drop(columns=["TimeStamp"]).mean().round(3)
def price(fuel, zone):
    if fuel == "NG":
        return fpw["NG_A2E"] if zone in "ABCDE" else fpw["NG_F2I"] if zone in "FGHI" else fpw["NG_J"] if zone == "J" else fpw["NG_K"]
    reg = "UPNY" if zone in "ABCDEF" else "DSNY"
    if fuel == "KER":
        return fpw["KER"]
    if fuel == "FO2":
        return fpw[f"FO2_{reg}"]
    if fuel == "FO6":
        return fpw[f"FO6_{reg}"]
    return 0.0

NUC_PTID = {23603: "R. E. Ginna", 23598: "James A. FitzPatrick", 23575: "Nine Mile Point 1", 23744: "Nine Mile Point 2"}
nuc_cost = pd.read_excel(os.path.join(NGP, "thermal", "2018_profiles.xlsx"), "Nuclear_GenCost").mean(numeric_only=True)
rows = []
for _, r in th.iterrows():
    ut, f1, z = r["unit_type"], r["fuel1"], r["zone"]
    ptid = int(r["ptid_num"]) if r["ptid_num"] == r["ptid_num"] else -1
    f2 = r["fuel2"] if isinstance(r["fuel2"], str) else ""
    pw, ps = float(r["cap_win_mw"]), float(r["cap_sum_mw"])
    pmax = max(pw, ps)
    dh, vom, pminr, ramp = DEF[ut]
    if f1 in WASTE_FUELS:
        vom = _V["WASTE"]
    common = dict(name=r["station_unit"], ptid=ptid, zone=z, owner=r["owner"], unit_type=ut, fuel_primary=f1, fuel_secondary=f2,
                  dual_fuel=int(r["dual_fuel"] == "YES"), nameplate_mw=r["nameplate_mw"], cris_winter_mw=r["cris_win_mw"],
                  pmax_summer_mw=ps, pmax_winter_mw=pw, in_service_date=str(r["in_service"])[:10],
                  net_energy_2025_gwh=r["net_energy_2025_gwh"], goldbook_note=r["notes"] if isinstance(r["notes"], str) else "")
    if ut in ("NB", "NP"):
        c1 = round(float(nuc_cost.get(NUC_PTID.get(ptid, ""), 2.5)) * to_base(NUC_DOLLAR_YEAR), 2)
        rows.append(dict(common, pmin_mw=round(0.75 * pw, 1), heat_rate_c1_mmbtu_per_mwh=0.0, heat_rate_c0_mmbtu_per_h=0.0,
            fuel_price_usd_per_mmbtu=0.0, fuel_price_secondary_usd_per_mmbtu=np.nan, vom_usd_per_mwh=c1, cost_c2=0.0,
            cost_c1_usd_per_mwh=c1, cost_c0_usd_per_h=0.0, cost_c1_secondary_usd_per_mwh=np.nan, co2_t_per_mwh=0.0,
            co2_secondary_t_per_mwh=np.nan, ramp_mw_per_h=round(ramp * pmax, 1),
            heat_rate_source="nuclear: cost from NYgrid-python 2018_profiles.xlsx Nuclear_GenCost"))
        continue
    h1 = h0 = np.nan; eco = np.nan; hsrc = ""
    for tab, lab in ((h24, "CEMS fit, gen_params_2024.xlsx"), (h18, "CEMS fit, gen_params_2018.xlsx")):
        if ptid in tab.index and 5.0 <= tab.loc[ptid, "h1"] <= 20.0:
            h1, h0, hsrc = tab.loc[ptid, "h1"], tab.loc[ptid, "h0"], lab
            eco = tab.loc[ptid, "eco"] / tab.loc[ptid, "mx"]
            break
    if not hsrc and ptid in gi.index and 5.0 <= gi.loc[ptid, "HeatRateLM_1"] <= 20.0:
        h1, h0, hsrc = gi.loc[ptid, "HeatRateLM_1"], max(gi.loc[ptid, "HeatRateLM_0"], 0), "NYgrid genInfo.csv linear fit"
        if gi.loc[ptid, "maxPower"] > 0:
            eco = gi.loc[ptid, "minPower"] / gi.loc[ptid, "maxPower"]
    if not hsrc:
        h1, h0, hsrc = dh, 0.0, "default by unit type (assumed)"
    nsame = int((th.ptid_num == ptid).sum()) if ptid > 0 else 1      # several Gold Book rows can share one PTID
    h0 = float(min(h0 / max(nsame, 1), 3.0 * pmax))
    pr1, pr2 = price(f1, z), (price(f2, z) if f2 else np.nan)
    pmin_ratio = float(np.clip(eco, 0, 0.6)) if eco == eco else pminr
    rows.append(dict(common, pmin_mw=round(pmin_ratio * min(pw, ps), 1),
        heat_rate_c1_mmbtu_per_mwh=round(float(h1), 3), heat_rate_c0_mmbtu_per_h=round(h0, 1),
        fuel_price_usd_per_mmbtu=pr1, fuel_price_secondary_usd_per_mmbtu=pr2, vom_usd_per_mwh=vom,
        cost_c2=0.0, cost_c1_usd_per_mwh=round(h1 * pr1 + vom, 2), cost_c0_usd_per_h=round(h0 * pr1, 1),
        cost_c1_secondary_usd_per_mwh=(round(h1 * pr2 + vom, 2) if f2 else np.nan),
        co2_t_per_mwh=round(h1 * CO2_EF.get(f1, 0.0), 4),
        co2_secondary_t_per_mwh=(round(h1 * CO2_EF.get(f2, 0.0), 4) if f2 else np.nan),
        ramp_mw_per_h=round(ramp * pmax, 1), heat_rate_source=hsrc))
gen = pd.DataFrame(rows).sort_values(["zone", "name"]).reset_index(drop=True)
gen.insert(0, "gen_id", [f"G{i+1:03d}" for i in range(len(gen))])
w_chk = gen.groupby("zone").pmax_winter_mw.sum()

# retirements / status by PTID (2026 Gold Book Tables IV-4, IV-5, IV-6 + NYISO STRP report 2026-04-15)  [V]
def rng_(a, b): return list(range(a, b + 1))
RETIRE_PTID = [
    ([23586, 23589, 23590, 23591], "2027-01-15", "2026 GB Table IV-5 notice (08/01/2026); STRP: may be needed to Jan 15 2027 -> latest date used"),
    ([24127, 24236, 24242], "2025-04-15", "2026 GB Table IV-4: Gowanus 3-6, Narrows 2-1, 2-7 in IIFO since 04/15/2025"),
    (rng_(24114, 24126) + rng_(24128, 24129) + [p for p in rng_(24228, 24243) if p not in (24236, 24242)], "2029-05-01",
     "STRP report 2026-04-15: Gowanus 2-3 / Narrows retained to May 1 2029, the DEC Peaker Rule limit (notices withdrawn Apr 2026)"),
    ([323563], "2026-05-15", "2026 GB Table IV-5 notice; STRP: not retained, ISP ends May 15 2026"),
    ([23611], "2027-04-30", "2026 GB Table IV-6 note 4: Central Hudson to cease operation Apr 30 2027"),
    ([23523], "2025-05-01", "2026 GB Table IV-4: deactivated 05/01/2025"),
    ([323628, 323620], "2025-06-17", "2026 GB Table IV-4: landfill-gas units deactivated 2025"),
]
AT_RISK_PTID = [
    ([24156, 24157, 24152, 24155, 24158, 24159, 24160, 24161, 24162, 24163, 24164],
     "2026 GB Table IV-6: NYPA small gas plants, statutory phase-out 12/31/2030 unless needed for reliability"),
    ([23603], "Licence to 2029-09-18; subsequent licence renewal accepted by NRC Jul 2026 (assumed to continue)"),
    ([23575], "Licence to 2029; subsequent licence renewal filed 2026 (assumed to continue)"),
]
RETAINED_PTID = [([23715, 23716, 23689], "2026 GB Table IV-6 / STRP: retained, water injection by May 2027"),
                 ([24212, 23815], "STRP report: Far Rockaway notices withdrawn effective May 1 2026 (retained)")]
ret = gen[["gen_id", "name", "ptid", "zone", "unit_type", "pmax_winter_mw", "in_service_date"]].copy()
ret["retire_by_2029"] = 0; ret["retire_date"] = ""; ret["retire_basis"] = ""
ret["at_risk_by_2030"] = 0; ret["at_risk_basis"] = ""
for ptids, date, basis in RETIRE_PTID:
    m = ret.ptid.isin(ptids)
    if not m.any():   # already zero-capability in the 2026 GB -> sits in AlreadyRetired
        assert dead.ptid_num.isin(ptids).any() if "ptid_num" in dead else True, ptids
        continue
    ret.loc[m, ["retire_by_2029", "retire_date", "retire_basis"]] = [1, date, basis]
for ptids, basis in AT_RISK_PTID:
    m = ret.ptid.isin(ptids) & (ret.retire_by_2029 == 0)
    ret.loc[m, ["at_risk_by_2030", "at_risk_basis"]] = [1, basis]
keep = pd.Series(False, index=ret.index)
for ptids, basis in RETAINED_PTID:
    mm = ret.ptid.isin(ptids) & (ret.retire_by_2029 == 0)
    ret.loc[mm, ["at_risk_by_2030", "at_risk_basis"]] = [0, basis]; keep |= mm
yr = pd.to_numeric(ret.in_service_date.str[:4], errors="coerce")
m = ret.unit_type.isin(["GT", "JE"]) & ret.zone.isin(["J", "K"]) & (yr < 1976) & (ret.retire_by_2029 == 0) & (ret.at_risk_by_2030 == 0) & ~keep
ret.loc[m, ["at_risk_by_2030", "at_risk_basis"]] = [1, AGE_RISK]
ret = ret.drop(columns="ptid")
assert (ret.gen_id.values == gen.gen_id.values).all()

newgen = pd.DataFrame(columns=gen.columns)
for i, (nm, z, ut, fu, mw, cod, s) in enumerate(NEWGEN):
    d = {c: (np.nan if gen[c].dtype.kind in "fi" else "") for c in gen.columns}
    d.update(gen_id=f"N{i+1:03d}", name=nm, zone=z, unit_type=ut, fuel_primary=fu, dual_fuel=0, nameplate_mw=mw,
             pmax_summer_mw=mw, pmax_winter_mw=mw, pmin_mw=0.0, heat_rate_c1_mmbtu_per_mwh=0.0, heat_rate_c0_mmbtu_per_h=0.0,
             fuel_price_usd_per_mmbtu=0.0, vom_usd_per_mwh=0.0, cost_c2=0.0, cost_c1_usd_per_mwh=0.0, cost_c0_usd_per_h=0.0,
             co2_t_per_mwh=0.0, ramp_mw_per_h=mw, in_service_date=cod, goldbook_note="hourly output = pmax x REData CF_profiles OSW_<zone>",
             heat_rate_source=s)
    newgen.loc[len(newgen)] = d
already = dead[["station_unit", "ptid", "zone", "unit_type", "fuel1", "nameplate_mw", "notes"]].rename(columns={"station_unit": "name"})
nonmarket = GB26[GB26.table == "III-2b"].drop(columns=["ptid_num", "page"])
vom_sheet = pd.DataFrame([dict(applies_to=a, vom_usd_per_mwh=_V[k], value_in_source_dollars=v, source_dollar_year=y, factor_to_2023usd=round(to_base(y), 4),
                               published_value=pv, source=sr, rule=r) for k, a, v, y, pv, sr, r in VOM_TABLE])
dollar_sheet = pd.DataFrame(
    [dict(year=y, cpi_u=round(cpi(y), 3), factor_to_2023usd=round(to_base(y), 4), basis=(CPI_SRC if y <= CPI_LAST else CPI_PROJ),
          used_for=u) for y, u in [(2018, "nuclear cost (NYgrid-python)"), (2019, "variable O&M (EPA Platform v6)"),
                                   (2021, "variable O&M of IC engines (EIA AEO2022)"), (2023, "base year; storage costs (NREL 2025 ATB) need no conversion"),
                                   (2024, "-"), (2025, "last observed annual average"), (2030, "fuel prices (NYISO forecast, nominal 2030 dollars)")]])
fuelp = pd.DataFrame({"fuel_region": fpw.index, "usd_per_mmbtu": fpw.values, "usd_per_mmbtu_nominal_2030": fpw_nominal.values,
                      "usd_per_mmbtu_2021_nygrid_ref": [_fp21.get(i, np.nan) for i in fpw.index]})
_FP_BASE = f"NYISO 2023-2042 System & Resource Outlook fuel price forecast ($nominal), mean of the 52 weekly 2030 values, x {to_base(FUEL_YEAR):.4f} to 2023 dollars (sheet DollarYear)"
FP_BASIS = {"NG_A2E": _FP_BASE + " (NG_A-E)", "NG_F2I": _FP_BASE + " (NG_F-I)", "NG_J": _FP_BASE + " (NG_ZONEJ)", "NG_K": _FP_BASE + " (NG_ZONEK)",
            "FO2_UPNY": _FP_BASE + " (DFO_UPNY)", "FO2_DSNY": _FP_BASE + " (DFO_DSNY)",
            "FO6_UPNY": _FP_BASE + " (RFO_UPNY)", "FO6_DSNY": _FP_BASE + " (RFO_DSNY)",
            "KER": "assumed equal to FO2_DSNY (no kerosene series in the forecast)"}
fuelp["basis"] = [FP_BASIS[i] for i in fpw.index]
tfor = pd.read_csv(os.path.join(NGP, "thermal", "gen_temp_FOR.csv"))
# winter fuel availability constraint (applies to gas/oil ICAP suppliers in zones F-K), NYSRC/NYISO IRM modelling  [V]
fuel_tiers = pd.DataFrame([
    ("IRM 2026-27 FBC special sensitivity", 1, ">26,000 MW NYCA load", 26000, None, 300, 11700, 12000, 19720),
    ("IRM 2026-27 FBC special sensitivity", 2, "25,000-26,000", 25000, 26000, 600, 11700, 12300, 19720),
    ("IRM 2026-27 FBC special sensitivity", 3, "24,000-25,000", 24000, 25000, 2550, 11700, 14250, 19720),
    ("IRM 2026-27 FBC special sensitivity", 4, "23,000-24,000", 23000, 24000, 4200, 11700, 15900, 19720),
    ("IRM 2026-27 FBC special sensitivity", 5, "22,000-23,000", 22000, 23000, 5575, 11700, 17275, 19720),
    ("IRM 2026-27 FBC special sensitivity", 6, "<22,000 (no constraint)", None, 22000, None, None, None, None),
    ("IRM 2027-28 PBC", 1, ">106.25% of baseline winter peak", None, None, 675, 11550, 12225, 20726),
    ("IRM 2027-28 PBC", 2, "105% +/-1.25%", None, None, 1350, 11550, 12900, None),
    ("IRM 2027-28 PBC", 3, "102.5% +/-1.25%", None, None, 2775, 11550, 14325, None),
    ("IRM 2027-28 PBC", 4, "100% +/-1.25%", None, None, 4000, 11550, 15550, None),
    ("IRM 2027-28 PBC", 5, "97.5% +/-1.25%", None, None, 5050, 11550, 16600, None),
    ("IRM 2027-28 PBC", 6, "<96.25% (no constraint)", None, None, None, None, None, None),
], columns=["case", "tier", "load_condition", "nyca_load_min_mw", "nyca_load_max_mw", "available_gas_mw", "available_oil_mw",
            "total_available_fuel_mw", "modeled_capacity_mw"])
fuel_tiers["source"] = np.where(fuel_tiers.case.str.startswith("IRM 2026"), "NYSRC ICS Jan 2026 'Winter Fuel Availability Constraints' Table",
                                "NYISO final recommendations to NYSRC ICS 2026-07-08 (slide 5; all values checked against the PDF in data_raw/nysrc on 2026-11-24)")
firm_fuel = pd.DataFrame([("ROS (Zone F only)", "F", 2.8, 3.5, 0.80), ("G-J locality excl. J", "G,H,I", 3.2, 4.8, 0.67),
                          ("NYC (Zone J)", "J", 7.6, 9.3, 0.82), ("Long Island (Zone K)", "K", 4.6, 5.2, 0.89), ("Total", "F-K", 18.3, 22.8, 0.80)],
                         columns=["area", "zones", "firm_fuel_elections_gw", "gas_oil_resources_gw", "firm_share"])
firm_fuel["source"] = "NYSRC ICS Jan 2026: Firm Fuel Characteristic Elections, 2026-27 Capability Year"

# ------------------------------------------------------------------ NetData
br = pd.read_csv(os.path.join(NGP, "grid", "branch_prop.csv"))
br.insert(0, "branch_idx", range(len(br)))
def xeq(a, b):
    m = ((br.FROM_ZONE == a) & (br.TO_ZONE == b)) | ((br.FROM_ZONE == b) & (br.TO_ZONE == a))
    x = br.loc[m & (br.BR_X > 0), "BR_X"]
    return (round(1.0 / (1.0 / x).sum(), 5), len(x)) if len(x) else (np.nan, 0)
lines = []
for lid, nm, a, b, fwd, rev, sf, sr in LINES:
    x, n = xeq(a, b)
    lines.append(dict(line_id=lid, name=nm, from_zone=a, to_zone=b, x_pu=x, n_branches_57bus=n, limit_fwd_mw=fwd, limit_rev_mw=rev,
                      limit_fwd_winter_mw=(WINTER_LIMITS.get(lid, (None, None))[0] or fwd),
                      limit_rev_winter_mw=(WINTER_LIMITS.get(lid, (None, None))[1] or rev),
                      in_service_date="existing", in_service_by_2029=1, in_model_default=1,
                      limit_fwd_source=sf, limit_rev_source=sr,
                      notes="x_pu = parallel equivalent of the NYgrid 57-bus branches joining the two zones (100 MVA base)" if n else "no reactance available"))
lines = pd.DataFrame(lines)
nl = []
for lid, nm, a, b, fwd, rev, cod, by29, inm, s, note in NEWLINES:
    nl.append(dict(line_id=lid, name=nm, from_zone=a, to_zone=b, x_pu=np.nan, n_branches_57bus=0, limit_fwd_mw=fwd, limit_rev_mw=rev,
                   limit_fwd_winter_mw=fwd, limit_rev_winter_mw=rev,
                   in_service_date=cod, in_service_by_2029=by29, in_model_default=inm, limit_fwd_source=s, limit_rev_source=s, notes=note))
newlines = pd.DataFrame(nl)[lines.columns]
grp = pd.DataFrame([dict(group_id=g, name=n, limit_mw=l, **{k: c.get(k, 0) for k in lines.line_id}, source=s) for g, n, l, c, s in GROUPS])
grp_new = pd.DataFrame([dict(group_id="IG3", name="Zone K export to I/J (with Propel NY)", limit_mw=1598 + PROPEL_EXPORT_MW,
                             L11=-1, L12=-1, N01=-1, N02=-1, in_service_date="2030-05-31",
                             source="1,598 MW (IRM 2026-27) + 1,906 MW (Propel Alternate Solution 5 export increase)")])
ifl = pd.read_csv(os.path.join(NGP, "grid", "if_lims_prop.csv"))
ext = ifl[~(ifl.FROM_ZONE.isin(ZONES) & ifl.TO_ZONE.isin(ZONES))].rename(columns=str.lower)
ext["type"] = "AC interface"
dc = pd.read_csv(os.path.join(NGP, "grid", "dcline_prop.csv"))
dcx = pd.DataFrame(dict(if_i=dc.DC_NAME, if_min=dc.DC_PMIN, if_max=dc.DC_PMAX, from_zone=dc.FROM_ZONE, to_zone=dc.TO_ZONE, type="HVDC / VFT"))
ext = pd.concat([ext, dcx], ignore_index=True)
ext["in_model_default"] = 0
br57 = br.rename(columns=str.lower)[["branch_idx", "f_bus", "t_bus", "from_zone", "to_zone", "br_r", "br_x", "rate_a"]]

# ------------------------------------------------------------------ DemData
ld = pd.read_csv(os.path.join(NGP, "from_nyiso", f"loadHourly_{BASE_YEAR}.csv"))
ld["ts"] = pd.to_datetime(ld.TimeStamp, format="%m/%d/%Y %H:%M:%S")
dem = ld.pivot_table(index="ts", columns="ZoneID", values="Load")[ZONES].sort_index()
assert dem.shape == (8760, 11) and dem.isna().sum().sum() == 0
mon = dem.index.month.values
win, summ = np.isin(mon, [11, 12, 1, 2, 3]), np.isin(mon, [5, 6, 7, 8, 9])
sho = ~(win | summ)
tot = dem.sum(axis=1)
h_s = tot[summ].idxmax(); h_w = tot[win].idxmax()
dem30 = pd.DataFrame(index=dem.index, columns=ZONES, dtype=float)
scal = []
P_STRETCH = 3          # exponent of the peak-stretch term: only hours well above the seasonal median are reshaped
for z in ZONES:
    d = dem[z].values; t = T2030.set_index("zone").loc[z]
    med_w, med_s = np.median(d[win]), np.median(d[summ])
    cp_w, cp_s = dem.loc[h_w, z], dem.loc[h_s, z]
    u = np.where(win, (d - med_w) / (cp_w - med_w), np.where(summ, (d - med_s) / (cp_s - med_s), 0.0))
    u = np.clip(u, 0, 1.15) ** P_STRETCH
    k = t.energy_gwh_2030 * 1e3 / d.sum()
    for _ in range(50):      # fixed point: k matches annual energy, g_w / g_s match the two coincident peaks
        gw, gs = t.winter_cp_mw_2030_31 / (k * cp_w) - 1, t.summer_cp_mw_2030 / (k * cp_s) - 1
        y = k * d * (1 + np.where(win, gw, np.where(summ, gs, 0.0)) * u)
        k *= t.energy_gwh_2030 * 1e3 / y.sum()
    dem30[z] = y
    scal.append(dict(zone=z, base_energy_gwh=round(d.sum() / 1e3), base_summer_cp_mw=round(cp_s), base_winter_cp_mw=round(cp_w),
                     k_energy=round(k, 4), g_winter_peak=round(gw, 4), g_summer_peak=round(gs, 4),
                     out_energy_gwh=round(y.sum() / 1e3), out_summer_cp_mw=round(dem30.loc[h_s, z]), out_winter_cp_mw=round(dem30.loc[h_w, z]),
                     out_zone_max_mw=round(y.max()), out_zone_min_mw=round(y.min())))
scal = pd.DataFrame(scal)
ts30 = pd.date_range("2030-01-01 00:00", periods=8760, freq="h")
def hourly(df, ts):
    o = df.round(1).reset_index(drop=True)
    o.insert(0, "timestamp", ts); o.insert(0, "hour", range(1, 8761))
    o["NYCA"] = o[ZONES].sum(axis=1).round(1)
    return o
dem_cur, dem_30 = hourly(dem, dem.index), hourly(dem30, ts30)
llsheet = LARGE_LOAD.copy(); llsheet["source"] = "2026 Gold Book Table I-14 (already included in the baseline forecast)"
llq = pd.read_csv(os.path.join(GB26_DIR, "gb26_iv7.csv")); llq["source"] = "2026 Gold Book Table IV-7 (queue, 2026-03-15)"
assert abs(llq.summer_mw.sum() - 12330.1) < 0.05
# ---- observed cold events: NYISO Integrated Real-Time Actual Load (data_raw/nyiso/load/*.zip)  [V]
import zipfile, io
LOAD_DIR = os.path.join(args.src, "..", "nyiso", "load")
PAL = {"WEST": "A", "GENESE": "B", "CENTRL": "C", "NORTH": "D", "MHK VL": "E", "CAPITL": "F", "HUD VL": "G",
       "MILLWD": "H", "DUNWOD": "I", "N.Y.C.": "J", "LONGIL": "K"}
_pal = []
for fn in sorted(os.listdir(LOAD_DIR)):
    if fn.endswith(".zip"):
        with zipfile.ZipFile(os.path.join(LOAD_DIR, fn)) as zf:
            for m in zf.namelist():
                _pal.append(pd.read_csv(io.BytesIO(zf.read(m))))
_pal = pd.concat(_pal)
_pal["ts"] = pd.to_datetime(_pal["Time Stamp"], format="%m/%d/%Y %H:%M:%S"); _pal["zone"] = _pal.Name.map(PAL)
assert _pal.zone.notna().all()
obs = _pal.pivot_table(index="ts", columns="zone", values="Integrated Load", aggfunc="mean")[ZONES]
obs_day = obs.sum(axis=1).resample("D").agg(["max", "mean"]).dropna()
EVENTS = {"elliott": dict(base=("2022-12-01", "2022-12-20"), show=("2022-12-21", "2022-12-31"), core=("2022-12-24", "2022-12-27")),
          "fern": dict(base=("2026-01-01", "2026-01-20"), show=("2026-01-21", "2026-02-28"), core=("2026-01-23", "2026-02-11"))}
ev_rows = []
for k, e in EVENTS.items():
    b = obs_day.loc[e["base"][0]:e["base"][1]]
    for d, r in obs_day.loc[e["show"][0]:e["show"][1]].iterrows():
        ev_rows.append(dict(event=k, date=d.date(), nyca_daily_peak_mw=round(r["max"]), nyca_daily_avg_mw=round(r["mean"]),
                            peak_ratio_vs_base=round(r["max"] / b["max"].mean(), 3), avg_ratio_vs_base=round(r["mean"] / b["mean"].mean(), 3),
                            in_core_event=int(e["core"][0] <= str(d.date()) <= e["core"][1])))
events_obs = pd.DataFrame(ev_rows)
events_obs["source"] = "NYISO Integrated Real-Time Actual Load (P-58B), Dec 2022 and Jan-Feb 2026; baseline = first 20 days of the month"
# daily envelopes m(d) in [0,1]: excess of the daily average over the pre-event baseline, normalised to the peak day
def _env(k, start, end, smooth=False, fill=()):
    b = obs_day.loc[EVENTS[k]["base"][0]:EVENTS[k]["base"][1], "mean"].mean()
    x = (obs_day.loc[start:end, "mean"] / b - 1).clip(lower=0)
    for d in fill:
        x.loc[d] = np.nan
    x = x.interpolate()
    if smooth:
        x = x.rolling(3, center=True, min_periods=1).mean()
    return (x / x.max()).round(3)
_el_obs = _env("elliott", "2022-12-23", "2022-12-28", fill=["2022-12-25"])
EL = [0.30, 1.00, 0.75, 0.60, 0.55, 0.12]   # [A] Elliott 12/23-12/28 with Christmas filled and the 12/26-27 dip smoothed
assert max(abs(a - b) for a, b in zip(EL, _el_obs.values)) < 0.1
_fe_obs = _env("fern", "2026-01-20", "2026-02-14", smooth=True).loc["2026-01-23":"2026-02-13"]
FE = _fe_obs.tolist()                        # Fern 1/23-2/13, 3-day centred average
shapes = pd.concat([pd.DataFrame(dict(shape="elliott", day=range(len(EL)), source_date=_el_obs.index.date, m_observed=_el_obs.values, m_used=EL)),
                    pd.DataFrame(dict(shape="fern", day=range(len(FE)), source_date=_fe_obs.index.date, m_observed=_fe_obs.values, m_used=FE))])
shapes["note"] = np.where(shapes["shape"] == "elliott", "observed excess with 12/25 interpolated; m_used smooths the 12/26-27 dip",
                          "observed excess, 3-day centred average")
# ---- build the scenario years: inside the event window, D = max(D0, T * (1 + a * m(t)))
#      D0 = Demand_2030; T = typical Jan-Feb profile (median by zone, hour, weekday/weekend); m(t) hourly envelope;
#      a chosen so the NYCA peak in the window equals the Gold Book target. Event peak day aligned to the 2030 baseline peak day.
D0 = dem30.copy(); D0.index = ts30
_nw = D0.sum(axis=1); _nw = _nw[_nw.index.month <= 2]
PEAK_DAY = pd.Timestamp(_nw.idxmax().date())                     # winter (Jan-Feb) peak day of the baseline
assert PEAK_DAY.month <= 2
_jf = D0[D0.index.month <= 2]
_T = _jf.groupby([_jf.index.hour, _jf.index.dayofweek >= 5]).median()
Ttyp = pd.DataFrame([_T.loc[(h, w)].values for h, w in zip(D0.index.hour, D0.index.dayofweek >= 5)], index=D0.index, columns=ZONES)
def _hourly_env(daily):
    days = pd.date_range(PEAK_DAY - pd.Timedelta(days=int(np.argmax(daily))), periods=len(daily))
    s_ = pd.Series(daily, index=days + pd.Timedelta(hours=12))
    s_ = pd.concat([pd.Series([0.0], index=[days[0] - pd.Timedelta(hours=12)]), s_, pd.Series([0.0], index=[days[-1] + pd.Timedelta(hours=36)])])
    return s_.reindex(s_.index.union(D0.index)).interpolate("time").reindex(D0.index).fillna(0.0)
def _scen(m, target):
    act = (m > 0).values; lo, hi = 0.0, 1.0
    for _ in range(60):
        a = (lo + hi) / 2; D = D0.copy()
        F = Ttyp.loc[act].mul(1 + a * m[act], axis=0)                 # event floor; calibrate its NYCA peak to the target
        D.loc[act] = np.maximum(D0.loc[act], F)
        lo, hi = (a, hi) if F.sum(axis=1).max() < target else (lo, a)
    return D, a, m[act].index[0], m[act].index[-1]
_typ_day = Ttyp.sum(axis=1).resample("D").mean()
scen_dem, wsc = {}, []
for sid, label, inten, dur, shp, pct, prob in SCEN_DEF:
    if shp is None:
        D, a, w0, w1, tgt = D0.copy(), 0.0, None, None, None
    else:
        tgt = float(WEATHER[f"winter_cp_mw_{pct}"].sum())
        D, a, w0, w1 = _scen(_hourly_env(EL if shp == "elliott" else FE), tgt)
    n = D.sum(axis=1); dd = n.resample("D").mean()
    hot = (dd / _typ_day >= 1.05) & (dd.index.month <= 2); run = (hot != hot.shift()).cumsum()
    scen_dem[sid] = D
    wsc.append(dict(scenario=sid, label=label, intensity=inten, duration=dur, probability=prob, shape=shp or "none (baseline)",
                    target_peak=pct or "p50 (baseline)", target_nyca_peak_mw=tgt or float(WEATHER.winter_cp_mw_p50.sum()),
                    amplitude_a=round(a, 3), window_start=w0, window_end=w1,
                    nyca_winter_peak_mw=round(n[n.index.month <= 2].max()), winter_peak_hour=n[n.index.month <= 2].idxmax(),
                    excess_energy_vs_S1_gwh=round((n - D0.sum(axis=1)).sum() / 1e3),
                    longest_run_days_daily_avg_ge_105pct_typical=int(hot.groupby(run).sum().max()),
                    sheet="Demand_2030" if sid == "S1" else f"Demand_2030_{sid}"))
wscen = pd.DataFrame(wsc)
assert abs(wscen.probability.sum() - 1) < 1e-9
# the zone-by-zone max(D0, F) can lift the NYCA peak slightly above the target (non-coincident zone peaks); allow 1%
assert ((wscen.nyca_winter_peak_mw / wscen.target_nyca_peak_mw - 1).abs() <= 0.01).all(), wscen[["scenario", "nyca_winter_peak_mw", "target_nyca_peak_mw"]]
scr = pd.DataFrame({"zone": ZONES, "scr_summer_mw": [149.8, 28.3, 70.4, 15.7, 25.4, 87.8, 34.7, 10.8, 28.4, 453.0, 22.9],
                    "scr_winter_mw": [62.7, 23.3, 55.1, 20.4, 17.2, 56.6, 12.8, 6.0, 11.6, 228.0, 6.8]})
assert abs(scr.scr_winter_mw.sum() - 500.7) < 0.3 and abs(scr.scr_summer_mw.sum() - 927.3) < 0.3   # GB total 500.7 / 927.3 (rounding)
scr["source"] = "2026 Gold Book Table I-17 (projected enrollment, held constant through 2035-36)"
wscen["source"] = ("targets: 2026 Gold Book Tables I-3b (p50), I-7f (p99); shapes: NYISO actual load, Winter Storm Elliott (Dec 2022) and "
                   "Fern cold stretch (Jan-Feb 2026); probabilities: assumption")

# ------------------------------------------------------------------ REData
fm = pd.read_csv(os.path.join(NGP, "from_nyiso", f"fuelmixHourly_{BASE_YEAR}.csv"))
fm["ts"] = pd.to_datetime(fm.TimeStamp, format="%m/%d/%Y %H:%M:%S")
fmx = fm.pivot_table(index="ts", columns="FuelCategory", values="GenMW").reindex(dem.index).interpolate()
cf_lbw = (fmx["Wind"] / WIND_NAMEPLATE_BASE).clip(0, 1).values
lo, hi = 1.0, 6.0
for _ in range(60):
    k = (lo + hi) / 2
    lo, hi = (k, hi) if (1 - (1 - cf_lbw) ** k).mean() < OSW_CF_TARGET else (lo, k)
cf_osw = 1 - (1 - cf_lbw) ** k
hm = pd.read_csv(os.path.join(NGP, "from_nyiso", f"hydroGenMonthly_{BASE_YEAR}.csv"))
nt = pd.ExcelFile(os.path.join(NGP, "thermal", "2024_nyca_nonthermal.xlsx"))
hy = nt.parse("Hydro")
cap_nia = hy.loc[hy.Name.str.contains("Niagara"), "Capacity (MW)"].sum(); cap_stl = hy.loc[hy.Name.str.contains("Lawrence"), "Capacity (MW)"].sum()
small = hy[~hy.Name.str.contains("Niagara|Lawrence")]
cf_nia = hm.rmnCF.clip(0, 1).values[mon - 1]; cf_stl = hm.stlCF.clip(0, 1).values[mon - 1]
resid = (fmx["Hydro"].values - cf_nia * cap_nia - cf_stl * cap_stl)
cf_small = pd.Series(resid).groupby(mon).transform("mean").values / small["Capacity (MW)"].sum()
cf_small = np.clip(cf_small, 0.15, 0.75)
# utility PV shape: ISO-NE hourly solar 2021 (EIA-930 balance file). Local time at end of hour -> hour beginning, as the NYISO files.
ei = pd.read_csv(EIA_PV_FILE)
ei["ts"] = pd.to_datetime(ei.local_time_end_of_hour, format="%m/%d/%Y %I:%M:%S %p") - pd.Timedelta(hours=1)
pv = ei.drop_duplicates("ts").set_index("ts").solar_mw.reindex(dem.index).interpolate().fillna(0.0).clip(lower=0.0)
assert pv.isna().sum() == 0 and pv.max() > 0
# the solar capacity reporting to ISO-NE grew during 2021 (no capacity series in EIA-930): remove the growth with a straight line
# through the monthly 95th percentile of the daily peak, March-October (months when clear days reach the inverter rating)  [A]
_dpk = pv.resample("D").max()
_mp = _dpk.groupby(_dpk.index.month).quantile(0.95)
_mid = _dpk.groupby(_dpk.index.month).apply(lambda x: x.index.dayofyear.values.mean())
_fit = np.polyfit(_mid.loc[3:10].values, _mp.loc[3:10].values, 1)
pv_cap = np.polyval(_fit, dem.index.dayofyear.values)
pv_shape = pv.values / pv_cap
# level: New York utility PV, 2025 net energy / nameplate of the units in service for the whole of 2025 (2026 Gold Book Table III-2)  [V]
_pv = GB26[(GB26.unit_type == "PV") & GB26.net_energy_2025_gwh.notna() & (pd.to_datetime(GB26.in_service) < "2025-01-01")]
UPV_CF_NY = float(_pv.net_energy_2025_gwh.sum() * 1e3 / (_pv.nameplate_mw.sum() * 8760))
assert len(_pv) >= 10 and 0.10 < UPV_CF_NY < 0.30
cf_pv = pv_shape * UPV_CF_NY / pv_shape.mean()
for _ in range(20):                                      # clip at 1 and keep the annual mean
    cf_pv = np.clip(cf_pv, 0.0, 1.0); cf_pv *= UPV_CF_NY / cf_pv.mean()
cf_pv = np.clip(cf_pv, 0.0, 1.0)
cf_upv = {z: cf_pv for z in ZONES}                       # one statewide shape, as for land wind
CF = pd.DataFrame(index=dem.index)
for z in ZONES:
    CF[f"LBW_{z}"] = cf_lbw; CF[f"UPV_{z}"] = cf_upv[z]
CF["OSW_J"] = cf_osw; CF["OSW_K"] = cf_osw
CF["HYD_A"] = (cf_nia * cap_nia + cf_small * small.loc[small.Zone == "A", "Capacity (MW)"].sum()) / hy.loc[hy.Zone == "A", "Capacity (MW)"].sum()
CF["HYD_D"] = (cf_stl * cap_stl + cf_small * small.loc[small.Zone == "D", "Capacity (MW)"].sum()) / hy.loc[hy.Zone == "D", "Capacity (MW)"].sum()
for z in "BCEFG":
    CF[f"HYD_{z}"] = cf_small
CF = CF.round(4)

def zcap(sheet):
    return nt.parse(sheet).groupby("Zone")["Capacity (MW)"].sum().reindex(ZONES).fillna(0.0)
tech_of = {"LBW": "LBW", "OSW": "OSW", "SUN": "UPV"}
gbre = GB26[GB26.unit_type.isin(["WT", "PV"])].assign(tech=lambda d: d.fuel1.map(tech_of))
def gbcap(tech, exclude=()):
    d = gbre[(gbre.tech == tech) & ~gbre.ptid_num.isin(exclude)]
    return d.groupby("zone").nameplate_mw.sum().reindex(ZONES).fillna(0.0)
hyd26 = pd.read_csv(os.path.join(GB26_DIR, "gb26_III3b.csv"), index_col=0).loc["Conventional Hydro", ZONES]
cur = {"LBW": gbcap("LBW"), "UPV": gbcap("UPV"), "HYD": hyd26.astype(float), "OSW": gbcap("OSW")}   # 2026 GB: plate (wind/solar), winter capability (hydro)
cur30 = {"LBW": gbcap("LBW", GB26_DEACT_PTID), "UPV": cur["UPV"], "HYD": cur["HYD"], "OSW": cur["OSW"]}
assert abs(cur["UPV"].sum() - 598.4) < 0.05 and abs(cur["OSW"].sum() - 136.0) < 0.05
def spread(total, base, shares):
    s = pd.Series(shares).reindex(ZONES).fillna(0.0)
    return base + max(total - base.sum(), 0.0) * s / s.sum()
firm = {"LBW": spread(RE2030_FIRM["LBW"], cur30["LBW"], PAPER_T5["LBW"]),
        "UPV": spread(RE2030_FIRM["UPV"], cur30["UPV"], PAPER_T5["UPV"]),
        "OSW": pd.Series({"J": 816.0, "K": 924.0 + 136.0}).reindex(ZONES).fillna(0.0), "HYD": cur["HYD"]}
iv1a = pd.read_csv(os.path.join(GB26_DIR, "gb26_iv1a.csv"))
iv1a["cod_year"] = pd.to_numeric("20" + iv1a.cod.str[-2:].where(iv1a.cod.str.contains("-")), errors="coerce")
iv_by29 = iv1a[(iv1a.cod_year <= 2029) & iv1a.section.str.startswith("Completed Class")]
q = (iv_by29[iv_by29.type.isin(["Solar", "Land-Based Wind", "Solar+Energy Storage"])]
     .assign(tech=lambda d: d.type.map({"Solar": "UPV", "Solar+Energy Storage": "UPV", "Land-Based Wind": "LBW"}))
     .groupby(["tech", "zone"]).nameplate_mw.sum())
queue = {t: cur30[t] + q.get(t, pd.Series(dtype=float)).reindex(ZONES).fillna(0.0) for t in ("LBW", "UPV")}
queue["OSW"] = firm["OSW"]; queue["HYD"] = cur["HYD"]
clc = {t: pd.Series(PAPER_T5[t]).reindex(ZONES).fillna(0.0).astype(float) for t in ("LBW", "OSW", "UPV")}
clc["HYD"] = cur["HYD"]
SCEN = {"current_2026GB": cur, "firm_2030": firm, "goldbook_queue_2029": queue, "clcpa_2030_paper": clc}
capt = pd.DataFrame([dict(scenario=s, tech=t, zone=z, capacity_mw=round(float(v[t][z]), 1)) for s, v in SCEN.items() for t in ("LBW", "OSW", "UPV", "HYD") for z in ZONES])
def re_hourly(caps, ts):
    o = pd.DataFrame(0.0, index=dem.index, columns=ZONES)
    for t in ("LBW", "OSW", "UPV", "HYD"):
        for z in ZONES:
            if caps[t][z] > 0 and f"{t}_{z}" in CF:
                o[z] += caps[t][z] * CF[f"{t}_{z}"].values
    return hourly(o, ts)
re_cur, re_30, re_30c = re_hourly(cur, dem.index), re_hourly(firm, ts30), re_hourly(clc, ts30)
re_30q = re_hourly(queue, ts30)
cf_out = CF.reset_index(drop=True); cf_out.insert(0, "timestamp", dem.index); cf_out.insert(0, "hour", range(1, 8761))

# ------------------------------------------------------------------ GoalData
_tg_file = os.path.join(NYG, f"thermalGenHourly_{BASE_YEAR}.csv")
if os.path.exists(_tg_file):    # full 55 MB file (not in the repo: no licence, too large)
    tg = pd.read_csv(_tg_file, usecols=["hourlyGen", "hourlyHeatInput"])
    _heat, _gen = tg.hourlyHeatInput.sum(), tg.hourlyGen.sum()
else:                           # column totals saved in data_raw/derived
    _t = pd.read_csv(os.path.join(args.src, "..", "derived", f"nygrid_thermalGenHourly_{BASE_YEAR}_totals.csv")).iloc[0]
    _heat, _gen = _t.hourlyHeatInput_sum_mmbtu, _t.hourlyGen_sum_mwh
co2_base = _heat * CO2_EF["NG"] / 1e6       # Mt, all heat input treated as gas
foss_twh = _gen / 1e6
E30 = T2030.energy_gwh_2030.sum() / 1e3                          # TWh
nuc_twh = float((gen.loc[gen.fuel_primary == "UR", "pmax_winter_mw"].sum()) * 8760 * 0.92 / 1e6)
rate = co2_base / foss_twh                                       # t/MWh fleet average
G = []
def goal(cat, item, zone, year, value, unit, status, source, note=""):
    G.append(dict(category=cat, item=item, zone=zone, year=year, value=value, unit=unit, status=status, source=source, note=note))
# ESS installation goals only (statute / state, city, LIPA policy). Procurement awards and contracted MW are deliberately left out.
goal("storage_goal", "nys_statutory_2030", "NYCA", 2030, 3000, "MW", "V", "3 GW by 2030: CLCPA goal, set by the PSC under Public Service Law s.74 (Case 18-E-0130, Order 2018-12-13); s.74 itself gives no number", "earlier statewide goal, expanded to 6 GW in 2024; reference only (not a model input since 2026-11-24)")
goal("storage_goal", "nys_psc_total_2030", "NYCA", 2030, 6000, "MW", "V", "PSC Order Establishing Updated Energy Storage Goal and Deployment Policy, 2024-06-20 (Case 18-E-0130); NYSERDA announcement 2024-06-20", "6 GW = 1.3 GW being procured or under contract + 4.7 GW new (3,000 bulk + 1,500 retail + 200 residential)")
goal("storage_goal", "nys_psc_bulk_new_2030", "NYCA", 2030, 3000, "MW", "V", "PSC Order Establishing Updated Energy Storage Goal and Deployment Policy, 2024-06-20 (Case 18-E-0130): 3,000 MW of new bulk storage; NYSERDA announcement 2024-06-20", "MODEL INPUT: minimum NEW storage built by the model (bulk = transmission-connected, the part a zonal model represents)")
goal("storage_goal", "nys_psc_retail_new_2030", "NYCA", 2030, 1500, "MW", "V", "PSC Order 2024-06-20; PSC Order 2025-02-13", "distribution-connected (community/C&I)")
goal("storage_goal", "nys_psc_residential_new_2030", "NYCA", 2030, 200, "MW", "V", "PSC Order 2024-06-20; PSC Order 2025-02-13", "behind the meter")
goal("storage_goal", "nys_interim_2025", "NYCA", 2025, 1500, "MW", "V", "PSC Order 2018-12-13", "historical interim goal")
goal("storage_goal", "nys_state_energy_plan_2040", "NYCA", 2040, 9400, "MW", "V", "2025 State Energy Plan (as reported for the draft plan)", "long-term reference")
goal("storage_goal", "nyc_city_goal_2025", "J", 2025, 500, "MW", "V", "NYCEDC press release 2024-05-16 (city near-term goal of 500 MW, by 2025)", "a 2025 goal; reference only (not a model input since 2026-11-24)")
goal("storage_goal", "nyc_proposed_2030", "J", 2030, 2000, "MW", "A", "NYLCV / NYSEIA recommendations to Mayor Mamdani (Dec 2025); press reports it as a city target",
     "no official city document found; Roadmap analysis also implies ~2 GW in the five boroughs")
goal("storage_goal", "lipa_long_island_2030", "K", 2030, 750, "MW", "V", "LIPA Integrated Resource Plan (approved 2024): storage up to 750 MW on Long Island", "LI load share (12.5%) of 6 GW, not a binding target; reference only (not a model input since 2026-11-24)")
goal("storage_goal", "federal_minimum", "US", 2030, np.nan, "MW", "none", "No federal storage deployment mandate; FERC Order 841 only opens wholesale markets", "use federal policy through the ITC instead")
goal("storage_policy", "dac_benefit_share", "NYCA", 2030, 0.35, "fraction of benefits", "V", "PSC Order 2024-06-20 (NYSERDA program page)", "at least 35% of benefits to disadvantaged communities")
goal("capacity_outlook", "battery_storage_outlook_base", "NYCA", 2035, 400, "MW", "V", "NYISO 2025-2044 Outlook Fig. 6, Base Case")
goal("capacity_outlook", "pumped_storage", "NYCA", 2035, 1410, "MW", "V", "NYISO 2025-2044 Outlook Fig. 6")
goal("renewable", "renewable_share_target", "NYCA", 2030, 0.70, "fraction of load", "V", "CLCPA")
goal("renewable", "renewable_share_on_track", "NYCA", 2030, 0.45, "fraction of load", "V", "City & State NY, April 2026 (state projection incl. pipeline)")
goal("renewable", "renewable_share_expected_year_70pct", "NYCA", 2033, 0.70, "fraction of load", "V", "Draft Clean Energy Standard Biennial Review (2033)")
goal("renewable", "zero_emission_share_target", "NYCA", 2040, 1.00, "fraction of load", "V", "CLCPA")
goal("renewable", "offshore_wind_target", "NYCA", 2035, 9000, "MW", "V", "CLCPA")
goal("renewable", "distributed_solar_target", "NYCA", 2025, 6000, "MW", "V", "CLCPA")
goal("renewable", "upstate_zero_emission_share (zones A-E)", "A-E", 2030, 1.00, "fraction of load", "V", "Ahmadi et al. 2025 Sec. 4, from NYSERDA Power Grid Study")
goal("renewable", "downstate_zero_emission_share (zones F-K)", "F-K", 2030, 0.80, "fraction of load", "V", "Ahmadi et al. 2025 Sec. 4, from NYSERDA Power Grid Study")
for t in ("LBW", "OSW", "UPV"):
    goal("capacity", f"{t}_firm_2030", "NYCA", 2030, RE2030_FIRM[t], "MW", "V/A", "NYISO 2025-2044 Outlook Fig. 6 Base Case 2035, used as 2030 proxy")
    goal("capacity", f"{t}_clcpa_paper", "NYCA", 2030, float(sum(PAPER_T5[t].values())), "MW", "V", "Ahmadi et al. 2025 Table 5")
goal("capacity", "DPV_clcpa_paper (BTM, already netted from load)", "NYCA", 2030, float(sum(PAPER_T5["DPV"].values())), "MW", "V", "Ahmadi et al. 2025 Table 5")
goal("capacity", "BTM_PV_outlook", "NYCA", 2035, 12643, "MW", "V", "NYISO 2025-2044 Outlook Fig. 6")
goal("capacity", "nuclear", "NYCA", 2035, 3366, "MW", "V", "NYISO 2025-2044 Outlook Fig. 6")
goal("capacity", "fossil_outlook_base", "NYCA", 2035, 26436, "MW", "V", "NYISO 2025-2044 Outlook Fig. 6")
goal("capacity", "fossil_outlook_contract", "NYCA", 2035, 23415, "MW", "V", "NYISO 2025-2044 Outlook Fig. 6")
goal("carbon", "co2_baseline_cems_units", "NYCA", BASE_YEAR, round(co2_base, 2), "Mt CO2/yr", "A",
     "computed: NYgrid thermalGenHourly heat input x 0.05306 t/MMBtu", f"fossil generation {foss_twh:.1f} TWh, fleet rate {rate:.3f} t/MWh")
goal("carbon", "co2_cap_clcpa_70pct", "NYCA", 2030, round(max(E30 * 0.30 - nuc_twh, 0) * rate, 2), "Mt CO2/yr", "A",
     "derived: (30% of 2030 load - nuclear) x fleet rate", "upper bound on fossil energy if 70% of load is renewable")
goal("carbon", "co2_cap_on_track_45pct", "NYCA", 2030, round(max(E30 * 0.55 - nuc_twh, 0) * rate, 2), "Mt CO2/yr", "A",
     "derived: (55% of 2030 load - nuclear) x fleet rate", "consistent with 45% renewable on-track projection")
goal("carbon", "economy_wide_ghg_reduction_vs_1990", "NYS", 2030, 0.40, "fraction", "V", "CLCPA", "economy-wide, not a power-sector cap")
goal("carbon", "co2_price_rggi", "NYCA", 2030, np.nan, "$/short ton", "missing", "RGGI auction results / NYISO Outlook assumptions", "not retrieved; fill in if a carbon price is used instead of a cap")
goal("demand", "large_load_queue_iv7", "NYCA", 2026, 12330.1, "MW", "V", "2026 Gold Book Table IV-7 (48 load interconnection requests, 2026-03-15)", "zonal list in DemData LargeLoadQueue")
goal("demand", "large_load_winter_2030_31", "NYCA", 2030, float(LARGE_LOAD.winter_mw_2030_31.sum()), "MW", "V", "2026 Gold Book Table I-14", "zonal split in DemData LargeLoad")
goal("demand", "large_load_energy_2030", "NYCA", 2030, float(LARGE_LOAD.energy_gwh_2030.sum()), "GWh", "V", "2026 Gold Book Table I-14")
goal("demand", "large_load_flexible_2030", "NYCA", 2030, float(LARGE_LOAD.flexible_mw_2030.sum()), "MW", "V", "2026 Gold Book Table I-14", "peak reduction large loads can offer")
goal("demand", "btm_storage_2030_forecast", "NYCA", 2030, float(sum(BTM_ESS_2030.values())), "MW", "V", "2026 Gold Book Table I-12a", "behind the meter; already inside the load forecast")
goal("demand", "energy_baseline", "NYCA", 2030, float(T2030.energy_gwh_2030.sum()), "GWh", "V", "2026 Gold Book Table I-2")
goal("demand", "summer_peak_baseline", "NYCA", 2030, float(T2030.summer_cp_mw_2030.sum()), "MW", "V", "2026 Gold Book Table I-3a")
goal("demand", "winter_peak_baseline", "NYCA", 2030, float(T2030.winter_cp_mw_2030_31.sum()), "MW", "V", "2026 Gold Book Table I-3b")
goal("demand", "winter_peak_p90_2030_31", "NYCA", 2030, float(WEATHER.winter_cp_mw_p90.sum()), "MW", "V", "2026 Gold Book Table I-7c")
goal("demand", "winter_peak_p99_2030_31", "NYCA", 2030, float(WEATHER.winter_cp_mw_p99.sum()), "MW", "V", "2026 Gold Book Table I-7f")
goal("demand", "winter_peak_forecast_2026_27_baseline", "NYCA", 2026, 24620, "MW", "V", "2026 Gold Book Table I-3b; Winter Capacity Assessment (OC 2026-11-12)")
goal("demand", "winter_peak_forecast_2026_27_p90", "NYCA", 2026, 25777, "MW", "V", "2026 Gold Book Table I-7c; Winter Capacity Assessment")
goal("demand", "winter_peak_forecast_2026_27_p99", "NYCA", 2026, 26787, "MW", "V", "2026 Gold Book Table I-7f; Winter Capacity Assessment")
goal("fuel", "winter_capacity_margin_loss_of_nonfirm_gas_baseline", "NYCA", 2026, 2224, "MW", "V", "NYISO 2026-27 Winter Capacity Assessment", "p90: 1,067 MW; p99: 57 MW")
goal("fuel", "winter_generation_capacity_2026_27", "NYCA", 2026, 40209, "MW", "V", "NYISO 2026-27 Winter Capacity Assessment")
goal("demand", "winter_peak_actual_2025_26", "NYCA", 2026, 24317, "MW", "V", "2026 Gold Book Table I-3b (2025-26 actual)")
LRR = "NYISO Locational Reserve Requirements (current posting, NYC values updated for CHPE)"
for area, z, spin, t10, t30, note in [("NYCA", "A-K", 655, 1310, 2620, ""), ("EAST", "F-K", 330, 1200, 1200, ""),
                                      ("SENY", "G-K", 0, 0, 1800, "1,300 (HB00-05,23) / 1,550 (HB06,22) / 1,800 (HB07-21)"),
                                      ("NYC", "J", 0, 625, 1250, "was 500 / 1,000 before CHPE"), ("LI", "K", 0, 120, 540, "30-min range 270-540")]:
    goal("reserve", f"spin_10min_{area}", z, 2026, spin, "MW", "V", LRR)
    goal("reserve", f"total_10min_{area}", z, 2026, t10, "MW", "V", LRR)
    goal("reserve", f"total_30min_{area}", z, 2026, t30, "MW", "V", LRR, note)
goal("economics", "itc_48e_storage_rate", "US", 2030, 0.30, "fraction of capex", "A",
     "IRC s.48E as amended by OBBBA (Jul 2025): storage keeps full credit if construction begins by end-2033",
     "30% base rate with prevailing wage assumed; domestic-content / energy-community adders and FEOC rules not applied")
goal("economics", "discount_rate_real", "NYCA", 2030, 0.07, "1/yr", "A", "modelling assumption", "for the capital recovery factor")
goal("economics", "reserve_shortage_penalty", "NYCA", 2030, 1000, "$/MW-h", "A", "modelling assumption", "c^RS in the formulation")
goal("economics", "value_of_lost_load", "NYCA", 2030, 10000, "$/MWh", "A", "modelling assumption", "taken as 2023 dollars")
goals = pd.DataFrame(G)
st = GB26[GB26.unit_type.isin(["ES", "PS"])]
ess = pd.DataFrame(dict(name=st.station_unit, zone=st.zone, ptid=st.ptid, type=st.unit_type.map({"PS": "pumped storage", "ES": "battery/flywheel"}),
                        power_mw=st.nameplate_mw, winter_capability_mw=st.cap_win_mw,
                        duration_h_assumed=st.unit_type.map({"PS": 10.0, "ES": 4.0}),
                        source="2026 Gold Book Table III-2a/III-2b"))
ess["energy_mwh_assumed"] = ess.power_mw * ess.duration_h_assumed
ess.insert(4, "status", "in service")
STRP_SELECTED = {"Astoria Energy Storage": "STRP-selected 100 MW, winter 2026", "Arthur Kill Energy Storage 1": "STRP-selected 15 MW, winter 2026"}
STRP_SELECTED_MW = {"Astoria Energy Storage": 100.0, "Arthur Kill Energy Storage 1": 15.0}   # MW selected by the NYISO (STRP report 2026-04-15)  [V]
ev = iv1a[iv1a.type.isin(["Energy Storage"]) & ((iv1a.cod_year <= 2029) | iv1a.cod_year.isna())]
essp = pd.DataFrame(dict(queue=ev.queue, name=ev.project, zone=ev.zone, power_mw=ev.nameplate_mw, cris_winter_mw=ev.cris_win_mw,
                         duration_h=pd.to_numeric(ev.duration_h, errors="coerce"), proposed_cod=ev.cod, section=ev.section))
essp["energy_mwh"] = essp.power_mw * essp.duration_h
essp["strp_selected"] = essp.name.map(lambda n: 1 if n in STRP_SELECTED else 0)
essp["note"] = essp.name.map(lambda n: STRP_SELECTED.get(n, ""))
essp["source"] = "2026 Gold Book Table IV-1a (proposed, as of 2026-03-15; not all will be built)"
# committed storage: queue projects selected by the NYISO as reliability solutions are treated as existing in 2030 (same rule as
# NewGen: firm projects only). All other queue projects stay in ESS_planned and are not model inputs.
_c = essp[essp.strp_selected == 1]
assert len(_c) == len(STRP_SELECTED_MW), "STRP-selected storage project not found in the Gold Book queue"
_com = pd.DataFrame(dict(name=_c.name.values, zone=_c.zone.values, ptid="queue " + _c.queue.astype(int).astype(str).values, type="battery/flywheel",
                         status="committed (NYISO STRP-selected)", power_mw=_c.name.map(STRP_SELECTED_MW).values, winter_capability_mw=np.nan,
                         duration_h_assumed=_c.duration_h.values,
                         source="NYISO STRP report 2026-04-15 (selected MW); 2026 Gold Book Table IV-1a (zone, duration, COD " + _c.proposed_cod.values + ")"))
_com["energy_mwh_assumed"] = _com.power_mw * _com.duration_h_assumed
ess = pd.concat([ess, _com], ignore_index=True)
essz = ess.groupby(["zone", "type"])[["power_mw", "energy_mwh_assumed"]].sum().reset_index()
tech = ["NaSB", "LiB", "LAB", "ZEBRA", "ZnBrB", "VRFB"]
esscost = pd.DataFrame({
    "technology": tech,
    "energy_capacity_usd_per_kwh": [465, 189, 220, 482, 192, 393], "pcs_usd_per_kw": [211] * 6, "bop_usd_per_kw": [95] * 6,
    "construction_usd_per_kwh": [127, 96, 167, 110, 164, 180], "replacement_usd_per_kwh": [199.8, 409.59, 190.92, 202.02, 216.45, 144.3],
    "fixed_om_usd_per_kw_yr": [3.96, 7.59, 3.74, 6.05, 4.73, 9.35], "variable_om_usd_per_mwh": [1.98, 2.31, 0.407, 0.66, 0.66, 0.99],
    "duration_min_h": [2] * 6, "duration_max_h": [8, 8, 8, 8, 10, 12], "round_trip_eff": [0.75, 0.85, 0.72, 0.83, 0.72, 0.70],
    "discharge_eff": [0.85, 0.85, 0.85, 0.85, 0.78, 0.70], "max_dod": [0.9, 0.8, 0.65, 0.9, 1.0, 1.0],
    "self_discharge_pct_per_day": [0.05, 0.2, 0.08, 0.3, 0.0, 0.15], "lifetime_years": [13, 10, 3, 12, 10, 15]})
esscost["source"] = "Ahmadi et al. 2025 Table 4 (PNNL 2030 projections); reference only, the model uses ESS_cost_LiB_ATB"

# --- Li-ion cost by duration: NREL 2025 ATB v2 workbook, sheet 'Utility-Scale Battery - R&D'  [V]
#     rows: metric (col D label, carried down) x 'Utility-Scale Battery Storage - <d>Hr' (col E) x scenario (col G); years from col H (2023)
import openpyxl
ATB_FILE = os.path.join(args.src, "..", "nrel", "2025_v2_Workbook_11-11-2026.xlsx")
ATB_YEAR, ATB_YEAR0 = 2030, 2023
_ws = openpyxl.load_workbook(ATB_FILE, read_only=True, data_only=True)["Utility-Scale Battery - R&D"]
_rows = list(_ws.iter_rows(values_only=True))
ATB_METRIC = {"CAPEX ($/kW)": "capex_usd_per_kw", "Overnight Capital Cost ($/kW)": "occ_usd_per_kw",
              "Fixed Operation and Maintenance Expenses": "fom_usd_per_kw_yr", "Grid Connection Costs (GCC) ($/kW)": "gcc_usd_per_kw",
              "Round-Trip Efficiency": "round_trip_eff", "Variable Operation and Maintenance Expenses ($/MWh)": "vom_usd_per_mwh"}
_lab, _rec = None, []
for r in _rows:
    if r[3] is not None and str(r[3]).strip():
        _lab = str(r[3]).strip()
    m = next((v for k, v in ATB_METRIC.items() if _lab and _lab.startswith(k)), None)
    if m and r[4] and str(r[4]).startswith("Utility-Scale Battery Storage - ") and r[6] in ("Advanced", "Moderate", "Conservative"):
        dur = int(str(r[4]).split("-")[-1].strip().replace("Hr", ""))
        _rec.append(dict(metric=m, duration_h=dur, scenario=r[6], value=float(r[7 + ATB_YEAR - ATB_YEAR0])))
atb = (pd.DataFrame(_rec).pivot_table(index=["scenario", "duration_h"], columns="metric", values="value").reset_index())
atb["scenario"] = pd.Categorical(atb.scenario, ["Moderate", "Advanced", "Conservative"]); atb = atb.sort_values(["scenario", "duration_h"])
atb.insert(0, "year", ATB_YEAR)
atb["capex_usd_per_kwh"] = (atb.capex_usd_per_kw / atb.duration_h).round(2)
atb["dollar_year"] = 2023
atb["source"] = "NREL 2025 ATB v2 workbook (2025_v2_Workbook_11-11-2026.xlsx), sheet 'Utility-Scale Battery - R&D', R&D financial case"
atb = atb[["year", "scenario", "duration_h", "capex_usd_per_kw", "capex_usd_per_kwh", "occ_usd_per_kw", "gcc_usd_per_kw",
           "fom_usd_per_kw_yr", "vom_usd_per_mwh", "round_trip_eff", "dollar_year", "source"]].reset_index(drop=True)
assert len(atb) == 15 and atb.isna().sum().sum() == 0
# the ATB cost is linear in duration: cost($/kW) = capex_E($/kWh) * duration + capex_P($/kW). Fit and check per scenario.
ESS_LIFE, ESS_R, ESS_ITC = 15, 0.07, 0.30          # NREL 2025 Update p.12 (15 yr); r and ITC = GoalData economics rows [A]
CRF = ESS_R * (1 + ESS_R) ** ESS_LIFE / ((1 + ESS_R) ** ESS_LIFE - 1)
fit = []
for sc, d in atb.groupby("scenario", observed=True):
    kE, kP = np.polyfit(d.duration_h, d.capex_usd_per_kw, 1); fE, fP = np.polyfit(d.duration_h, d.fom_usd_per_kw_yr, 1)
    err = float((np.abs(kP + kE * d.duration_h - d.capex_usd_per_kw) / d.capex_usd_per_kw).max())
    assert err < 1e-3, (sc, err)
    fit.append(dict(scenario=sc, capex_E=kE, capex_P=kP, fom_E=fE, fom_P=fP, max_fit_err=err,
                    cP=CRF * (1 - ESS_ITC) * kP + fP, cE=CRF * (1 - ESS_ITC) * kE + fE))
fit = pd.DataFrame(fit).set_index("scenario")

# ------------------------------------------------------------------ source register
R1, R2 = "NYgrid-python (github.com/boyuan276/NYgrid-python)", "NYgrid (github.com/AndersonEnergyLab-Cornell/NYgrid)"
src("GenData", "GenData", "unit list, zone, fuel, summer/winter capability", "2026 Gold Book Table III-2a (parsed from the PDF by parse_gb26.py; zone totals = Table III-3b)", "verified", "one row per Gold Book unit row; zero-capability units moved to AlreadyRetired; de-duplicated to one row per NYISO PTID; zero-capability units moved to AlreadyRetired")
src("GenData", "GenData", "heat rate c1, c0", f"EPA CEMS regression fits in {R1} gen_params_2024/2018.xlsx; NYgrid genInfo.csv; else default by unit type", "public data + assumption", "capacity-weighted to PTID; 5-20 MMBtu/MWh sanity window; column heat_rate_source says which")
src("GenData", "GenData", "cost_c1, cost_c0", "computed", "derived", "c1 = heat rate x fuel price + VOM; c0 = no-load heat x fuel price; cost(p) = c0 + c1 p")
src("GenData", "FuelPrice", "fuel price by region", "NYISO 2023-2042 System & Resource Outlook Forecasts.xlsx (Fuel_NG_Weekly, Fuel_DFO+RFO_Weekly), 2030", "verified value / assumed inflation after 2025", "annual mean of the 52 weekly 2030 values (nominal), converted to 2023 dollars (sheet DollarYear); constant for all hours and scenarios; KER = FO2")
src("GenData", "DollarYear", "CPI-U factors to 2023 dollars", "BLS CPI-U annual averages 2018-2025; 2026-2030 at 2.3 %/yr (EIA AEO2023 Reference case, Table 20, all-urban CPI)", "verified index / assumed projection", "value in 2023$ = value x CPI(2023) / CPI(year)")
src("GenData", "GenData / VOM", "variable O&M", "EPA Platform v6 documentation Ch. 4 Table 4-8 (existing units, 2019$); IC engines: EIA AEO2022 EMM assumptions Table 3 (2021$)", "verified values / midpoint of ranges assumed", "see sheet VOM; converted to 2023 dollars (sheet DollarYear)")
src("GenData", "GenData", "pmin ratio default, ramp, default heat rate", "assumption by unit type", "assumption", "see DEF table in build_data_v3.py; not used by the planning model except the default heat rate")
src("GenData", "GenData", "CO2 rate", "EPA GHG Emission Factors Hub 2025 x heat rate", "derived", "t/MWh = c1 x t CO2/MMBtu")
src("GenData", "GenData", "nuclear units", "2026 Gold Book Table III-2a (capability); cost from NYgrid-python 2018_profiles.xlsx", "verified", "")
src("GenData", "Retiring", "retire_by_2029", "2026 Gold Book Tables IV-4/IV-5/IV-6; NYISO STRP report 2026-04-15", "verified", "name match on GenData index")
src("GenData", "Retiring", "at_risk_by_2030", "2026 Gold Book Table IV-6; NRC licence dates; age rule; STRP retained list", "assumption", "scenario lever, not a confirmed retirement")
src("GenData", "NewGen", "new generators by 2029", "2026 Gold Book Table IV-1a; NYISO STRP report 2026-04-15; developer updates Nov 2026", "verified", "only firm projects; land-based wind/solar additions are zonal aggregates in REData")
src("NetData", "Lines", "zonal interface limits", "NYSRC IRM 2026-27 Table A.12 + IRM 2027-28 PBC topology update (2026-06-03); gaps from NYgrid if_lims_prop.csv", "verified / public data", "column limit_*_source gives the source per value")
src("NetData", "Lines", "x_pu", f"{R1} data/grid/branch_prop.csv (57-bus reduced NPCC network)", "derived", "parallel equivalent of inter-zone branches; not an official NYISO value")
src("NetData", "InterfaceGroups", "multi-line interface limits", "NYSRC IRM 2026-27 Appendices Table A.12", "verified", "coefficients on line flows (from->to positive)")
src("NetData", "NewLines", "new transmission", "2026 Gold Book Table VII; NYISO Board decision 2023; Propel NY 2022 presentation; NYPA map 2026-08", "verified dates / assumed split", "Propel NY +1,906 MW export split 2/3 to I and 1/3 to J")
src("NetData", "ExternalTies", "ties to PJM, ISO-NE, IESO, HQ", f"{R1} if_lims_prop.csv, dcline_prop.csv", "public data", "reference only; off under the no-import assumption")
src("NetData", "Branch57", "bus-branch data with reactance", f"{R1} data/grid/branch_prop.csv", "public data", "for anyone who wants a DC-OPF check")
src("DemData", "Demand_current", "hourly zonal load", f"NYISO Load Data (actual, integrated hourly) via {R1} data/from_nyiso/loadHourly_{BASE_YEAR}.csv", "public data", f"{BASE_YEAR} is the newest full year in the repos")
src("DemData", "Targets2030", "2030 zonal energy and peaks", "NYISO 2026 Gold Book Tables I-2, I-3a, I-3b (baseline)", "verified", "2026 Gold Book; replace with 2026 Gold Book values when available")
src("DemData", "Demand_2030", "hourly zonal load 2030", "computed", "derived", "d' = k d (1 + g_season u^3), u = (d - seasonal median)/(coincident-peak load - median); k matches annual energy, g matches winter and summer coincident peaks")
src("REData", "CF_profiles", "land-based wind CF", f"NYISO fuel mix (NYCA wind MW, {BASE_YEAR}) via {R1} / 2,192 MW nameplate", "public data + assumption", "one statewide shape applied to every zone")
src("REData", "CF_profiles", "offshore wind CF", "computed from onshore shape", "synthetic", f"1-(1-cf)^k with k set for {OSW_CF_TARGET:.0%} annual CF")
src("REData", "CF_profiles", "utility PV CF", f"shape: EIA-930 hourly solar output of ISO New England, 2021 (data_raw/eia); level: 2026 Gold Book Table III-2, 2025 net energy / nameplate of {len(_pv)} NY solar units = {UPV_CF_NY:.3f}", "public data + assumption", "neighbouring region, same weather year as load and wind; capacity growth during 2021 removed with a linear trend; one statewide shape for every zone")
src("REData", "CF_profiles", "hydro CF", f"NYISO monthly Niagara / St. Lawrence output and NYCA hourly hydro via {R1}", "public data + assumption", "large plants flat within month; small hydro from the residual, clipped 0.15-0.75")
src("REData", "Capacity", "current zonal capacity", "2026 Gold Book Tables III-2a/III-2b unit rows (wind, solar, OSW plate); hydro = Table III-3b winter capability", "verified", "front-of-meter only; BTM solar is inside the load")
src("REData", "Capacity", "2030 capacity (firm_2030)", "NYISO 2025-2044 Outlook Fig. 6 Base Case 2035 statewide; zonal split by paper Table 5 shares", "verified total / assumed split", "")
src("REData", "Capacity", "2030 capacity (clcpa_2030_paper)", "Ahmadi et al. 2025, Applied Energy 401:126706, Table 5", "verified", "CLCPA-aligned build; much larger than firm projects")
src("REData", "RE_current / RE_2030 / RE_2030_CLCPA", "hourly zonal RE MW", "computed", "derived", "sum over tech of capacity x CF")
src("GoalData", "Goals", "targets and limits", "see source column per row", "per row", "status column: V verified, A assumption, missing")
src("ESSData", "ESS_existing", "existing storage by unit", "2026 Gold Book Tables III-2a/III-2b; committed projects: NYISO STRP report 2026-04-15", "verified", "status = in service or committed (two STRP-selected batteries in J, 115 MW); energy uses assumed durations (10 h pumped, 4 h battery; queue duration for committed)")
src("ESSData", "ESS_cost_ref", "battery cost and technical data, 6 technologies", "Ahmadi et al. 2025 Table 4 (PNNL 2030 projections)", "verified", "reference only")
src("ESSData", "ESS_cost_LiB_ATB", "Li-ion CAPEX, FOM, efficiency by duration (2-10 h), 2030", "NREL 2025 ATB v2 workbook, sheet Utility-Scale Battery - R&D", "verified", "2023 USD; Moderate is the base case")
src("ESSData", "ESS_cost_model", "annualised c^P, c^E", "computed from ESS_cost_LiB_ATB; lifetime NREL 2025 Update; r, ITC assumptions", "derived", "Excel formulas")
src("DemData", "LargeLoad", "zonal large-load forecast 2030 (+ flexible MW)", "2026 Gold Book Table I-14", "verified", "part of the baseline, not additional")
src("DemData", "LargeLoadQueue", "load interconnection requests", "2026 Gold Book Table IV-7", "verified", "for a high-load scenario; flag shows which are in the forecast")
src("DemData", "WinterScenarios", "2 x 2 winter scenarios (intensity x duration)", "2026 Gold Book Tables I-3b, I-7f (targets); NYISO actual load (shapes)", "verified targets and shapes / assumed probabilities and method", "S1-S4; hourly years in Demand_2030 and Demand_2030_S2..S4")
src("DemData", "EventShapes / EventsObserved", "cold-event envelopes and observed daily load", "NYISO Integrated Real-Time Actual Load, Dec 2022 and Jan-Feb 2026", "verified", "Elliott envelope lightly smoothed (Christmas)")
src("DemData", "Targets2030_weather", "energy p10/p90, winter peak p10/p50/p90/p99", "2026 Gold Book Tables I-6a/b, I-7c/d/f", "verified", "")
src("DemData", "SCR", "special case resources by zone", "2026 Gold Book Table I-17", "verified", "emergency demand response, winter 500.7 MW")
src("GenData", "FuelAvailability", "winter fuel availability tiers (zones F-K)", "NYISO for NYSRC ICS #318, Winter Fuel Availability Constraints Modeling: Final Recommendations, 2026-07-08, slides 3 (IRM 2026-27 FBC) and 5 (IRM 2027-28 PBC); PDF in data_raw/nysrc", "verified", "MW cap on gas/oil output vs NYCA load level. Source values are UCAP and are applied in the source as unit derates; percentages refer to the 2027-28 baseline winter peak and are applied here to the 2030-31 peak (assumption)")
src("GenData", "FirmFuel", "firm fuel elections by locality", "NYSRC ICS Jan 2026", "verified", "")
src("GenData", "NonMarket", "non-market generators (load modifiers)", "2026 Gold Book Table III-2b", "verified", "not dispatched: their output is already netted from load")
src("REData", "Capacity / RE_2030_queue", "goldbook_queue_2029 scenario", "2026 Gold Book Table IV-1a wind/solar with COD <= 2029", "verified list / upper bound", "assumes every listed project is built")
src("ESSData", "ESS_planned", "proposed storage with COD <= 2029", "2026 Gold Book Table IV-1a; STRP report 2026-04-15", "verified", "not a model input: kept to compare the model siting with the queue (the two strp_selected rows are also in ESS_existing)")
src("GoalData", "Goals (storage_goal)", "ESS installation goals", "PSL s.74; PSC Orders 2018/2024/2025; NYCEDC; LIPA IRP", "per row", "contracted / awarded MW removed on purpose")
src("GoalData", "Goals (reserve)", "locational operating reserves", "NYISO Locational Reserve Requirements", "verified", "")
sources = pd.DataFrame(SRC_ROWS)
REVIEW = pd.DataFrame([
 ("GenData","GenData","unit list & capability","2024 GB (v1-v2)","2026 Gold Book Table III-2a","o","re-built from the 2026 Gold Book unit table; zone totals match Table III-3b"),
 ("GenData","Retiring","retirements / status","2025 GB, STRP (v2)","2026 Gold Book Tables IV-4/5/6 + STRP","o","by PTID; Coxsackie 2027-04-30; Gowanus 3-6 & Narrows 2-1/2-7 IIFO since 2025"),
 ("GenData","NewGen","offshore wind","2025 GB (v2)","2026 Gold Book Table IV-1a","o","Empire Wind 1 and Sunrise COD Jul-27"),
 ("GenData","FuelAvailability / FirmFuel","winter fuel limits","-","NYSRC/NYISO winter fuel constraint modelling 2026","o","new sheets"),
 ("GenData","NonMarket","non-market units","-","2026 Gold Book Table III-2b","o","new sheet (reference only)"),
 ("NetData","NewLines","new transmission","2025 GB (v2)","2026 Gold Book Table VII","o","Clean Path no longer listed; Propel Q1289 S 2030; CHPE 1,250 MW"),
 ("DemData","Targets2030","2030 zonal energy/peaks","2025 GB (v2)","2026 Gold Book Tables I-2/I-3a/I-3b","o","160,160 GWh; 32,250 MW summer; 26,310 MW winter"),
 ("DemData","Targets2030_weather / WinterScenarios","weather percentiles","-","2026 Gold Book Tables I-6, I-7","o","new sheets"),
 ("DemData","LargeLoad / LargeLoadQueue","large loads","2025 GB (v2)","2026 Gold Book Tables I-14, IV-7","o","flexible MW added; 48-project queue"),
 ("DemData","SCR","demand response","-","2026 Gold Book Table I-17","o","new sheet"),
 ("REData","Capacity","current wind/solar/hydro","2025 GB (v2)","2026 Gold Book III-2a/b, III-3b","o",""),
 ("REData","Capacity","queue scenario","2025 GB (v2)","2026 Gold Book Table IV-1a","o",""),
 ("GoalData","Goals","ESS goals","PSC orders + NYSERDA awards (v2)","PSL s.74, PSC orders, NYC, LIPA","o","contracted / awarded MW removed; NYC and LIPA goals added; federal: none"),
 ("GoalData","ESS_existing / ESS_planned","storage units","2024 / 2025 GB (v2)","2026 Gold Book","o",""),
 ("DemData","Demand_current","hourly zonal load","2021","EIA / NYISO 2025-2026","x","still not downloadable here"),
 ("REData","CF_profiles","hourly RE shapes","2021 / synthetic","NYISO fuel mix 2025-26, NREL","x","still not downloadable here"),
], columns=["book","sheet","data_item","v2_source","v3_source","applied_in_v3","note"])
CHECK = pd.DataFrame([
 # symbol, meaning, stage, where in v3, status, note / how to fill
 ("c^P_z, c^E_z", "annualised ESS power / energy cost by zone", "1st", "ESSData ESS_cost_model (NREL 2025 ATB Li-ion)", "ok / no zonal difference",
  "technology costs only, same in every zone; add a zonal cost multiplier for J/K (land, FDNY rules, underground interconnection)"),
 ("CRF", "capital recovery factor", "1st", "ESSData ESS_cost_model (r, ITC, lifetime 15 yr)", "assumed", "7% real and 30% ITC are assumptions"),
 ("Xbar^P_z", "max ESS power buildable in zone z (siting limit)", "1st", "-", "not limited",
  "no siting limit by default (decision 2026-11-24); x_max_by_zone in model/basic/config.py for sensitivity runs"),
 ("tau_min, tau_max", "duration bounds", "1st", "ESSData ESS_cost_model (2-10 h)", "ok", ""),
 ("P^0_z, E^0_z", "existing storage", "1st/2nd", "ESSData ESS_existing / ESS_existing_zone", "ok", "energy uses assumed 4 h / 10 h"),
 ("P^tgt, zonal targets", "installation goals", "1st", "Goals category storage_goal", "ok", "statewide 3/6 GW, NYC 500 MW (2025) / 2 GW (proposed), LI 750 MW"),
 ("D_{z,t}", "hourly zonal demand 2030", "2nd", "DemData Demand_2030", "ok / shape gap", "2021 hourly shape; no extreme cold-snap shape (Jan 2026) because hourly data could not be downloaded"),
 ("D^omega", "demand by winter scenario (8760 h)", "2nd", "DemData WinterScenarios, Demand_2030, Demand_2030_S2..S4", "ok", "shapes from Elliott and Fern; probabilities assumed"),
 ("L_{z,t}", "large loads", "2nd", "DemData LargeLoad, LargeLoadQueue", "ok", "already inside D; use the queue only for a high-load case; flexible MW = curtailable"),
 ("Pbar_g, RU/RD, c_g", "thermal capability, ramps, cost", "2nd", "GenData GenData / Retiring / NewGen", "ok / ramps assumed", "ramps are unit-type defaults"),
 ("alpha^omega_{g,t}", "cold-weather availability of thermal units", "2nd", "-", "not modelled",
  "temperature is not used (decision 2026-11-23); supply-side stress enters through FuelAvailability, which depends on NYCA load"),
 ("Gamma^omega_d", "gas available for generation", "2nd", "GenData FuelAvailability, FirmFuel", "ok (MW form)",
  "use as a MW cap on gas output of F-K units by NYCA load tier, instead of a daily MMBtu budget"),
 ("O^omega_g", "oil inventory of dual-fuel units", "2nd", "GenData FuelAvailability (available oil MW)", "proxy", "no unit-level inventories in public data"),
 ("h_g, c^oil_g", "heat rates and oil cost", "2nd", "GenData heat_rate_*, cost_c1_secondary", "ok", ""),
 ("Wbar^omega_{r,t}", "renewable availability", "2nd", "REData CF_profiles, Capacity", "partial", "offshore wind shape is synthetic; solar shape is ISO-NE 2021; renewable output is the same in every scenario (no cold-snap wind lull)"),
 ("Fbar_l, Fbar_k", "transfer and interface limits", "2nd", "NetData Lines (winter columns), InterfaceGroups(_New), NewLines", "ok", ""),
 ("Mbar_x", "imports", "2nd", "NetData ExternalTies", "off by choice", "no-import assumption"),
 ("eta, DoD, self-discharge", "ESS technical data", "2nd", "ESSData ESS_cost_model (round-trip 0.85)", "ok", ""),
 ("sigma^0, tau^R", "initial SOC, reserve duration", "2nd", "-", "assumed", "set in the model (e.g. 0.5 and 1 h)"),
 ("R^req_{a,t}", "operating reserves", "2nd", "Goals category reserve", "ok", "NYCA, EAST, SENY, NYC, LI"),
 ("c^LS, c^RS", "VOLL, reserve shortage penalty", "2nd", "Goals economics", "assumed", ""),
 ("pi_omega", "scenario probabilities", "scenario", "DemData WinterScenarios", "assumed", "0.55 / 0.15 / 0.20 / 0.10 for S1-S4"),
 ("kappa", "weight from simulated period to a year", "obj", "-", "assumed", "number of representative weeks per year"),
 ("SCR", "emergency demand response", "2nd (optional)", "DemData SCR", "ok", "winter 500.7 MW, 228 MW in J"),
 ("CO2 cap", "carbon limit (optional)", "2nd", "Goals category carbon", "assumed", "derived, not a legal cap"),
], columns=["symbol", "meaning", "stage", "v3_location", "status", "note"])

# ------------------------------------------------------------------ write
def readme(title, lines_):
    return pd.DataFrame({"README": [title, ""] + lines_})
BOOKS = {
 "GenData": {
  "README": readme("GenData - thermal and nuclear generators, NYISO zonal model", [
      "v3 (2026-11-17): unit list rebuilt from the 2026 Gold Book Table III-2a (market generators; zone totals = Table III-3b).",
      "    Retiring set by PTID from 2026 GB Tables IV-4/IV-5/IV-6 + NYISO STRP report. New sheets FuelAvailability, FirmFuel, NonMarket.",
      "    Fuel prices: winter 2025-26 (unchanged from v2; superseded on 2026-11-24, see next line).",
      "v3 (2026-11-24): fuel prices -> NYISO 2023-2042 Outlook forecast, 2030 annual mean, constant all year (no price spikes).",
      "GenData: one row per 2026 Gold Book unit row (several rows can share a PTID). Cost function: cost($/h) = cost_c0 + cost_c1 * p (cost_c2 = 0).",
      "Retiring: same gen_id index as GenData. retire_by_2029 = 1 means confirmed out of service before 2030.",
      "          at_risk_by_2030 is a scenario lever (not confirmed).",
      "NewGen: generators added by 2029, same columns as GenData.",
      "AlreadyRetired: Table III-2a units with zero summer and winter capability (left out of GenData).",
      "FuelAvailability: in zones F-K, gas output <= available_gas_mw and gas+oil output <= total_available_fuel_mw, tier chosen by NYCA load.",
      "NonMarket: Table III-2b load-modifier generators; their output is already netted from load, so they are not dispatched.",
      "FuelPrice: constant 2030 fuel prices used in cost_c1 (NYISO Outlook forecast, annual mean).",
      "VOM: variable O&M by plant type used in cost_c1, with the published source of each value (2026-11-24: replaces assumed values).",
      "v3 (2026-11-24): all costs in 2023 US dollars. DollarYear: CPI-U factors used to convert fuel prices (2030 nominal), VOM (2019, 2021) and nuclear cost (2018).",
      "    FuelPrice usd_per_mmbtu and VOM vom_usd_per_mwh are in 2023 dollars; the published values are in the columns next to them.",
      "v3 (2026-11-23): TempFOR removed (temperature is not modelled; cold-weather stress is represented through demand and FuelAvailability).",
      "Hydro, wind and solar are in REData. Pumped storage and batteries are in ESSData (ESS_existing).",
      "Units: MW, $/MWh, MMBtu/MWh, t CO2/MWh. See DataSources.xlsx for sources."]),
  "GenData": gen, "Retiring": ret, "NewGen": newgen, "AlreadyRetired": already, "FuelPrice": fuelp, "VOM": vom_sheet, "DollarYear": dollar_sheet, "FuelAvailability": fuel_tiers,
  "FirmFuel": firm_fuel, "NonMarket": nonmarket},
 "NetData": {
  "README": readme("NetData - zonal transmission network (zones A-K)", [
      "v2 (2026-11-17): Dysinger East 1,900; Moses South 3,000; West Central reverse 2,125 (summer) / 2,750 (winter) - IRM 2027-28 PBC.",
      "    New columns limit_fwd_winter_mw / limit_rev_winter_mw: use these for winter runs.",
      "v3: NewLines sources -> 2026 Gold Book Table VII (Clean Path no longer listed; Propel NY S 2030).",
      "Lines: one row per zone-to-zone link. Flow is positive from from_zone to to_zone.",
      "       -limit_rev_mw <= flow <= limit_fwd_mw. x_pu is a derived equivalent reactance (100 MVA base).",
      "NewLines: additions, same columns. in_model_default = 1 marks what a 2030 no-import case should switch on.",
      "InterfaceGroups: sum(coef * flow) <= limit_mw. InterfaceGroups_New replaces IG3 once Propel NY is in service.",
      "ExternalTies: ties to neighbours, kept for reference (imports are off). Branch57: NYgrid 57-bus branches."]),
  "Lines": lines, "NewLines": newlines, "InterfaceGroups": grp, "InterfaceGroups_New": grp_new, "ExternalTies": ext, "Branch57": br57},
 "DemData": {
  "README": readme("DemData - hourly zonal demand (MW)", [
      f"Demand_current: actual {BASE_YEAR} NYISO hourly load by zone, 8760 rows. Net of behind-the-meter solar.",
      "v3 (2026-11-17): Targets2030 -> 2026 Gold Book (NYCA 160,160 GWh; 32,250 MW summer; 26,310 MW winter).",
      "    New sheets: Targets2030_weather (p10/p90/p99), LargeLoadQueue, SCR.",
      "v3 (2026-11-23): WinterScenarios redefined as a 2 x 2 of intensity x duration (S1-S4, see that sheet).",
      "    S1 = Demand_2030 (baseline). S2: Elliott-type 6-day snap at the p99 peak. S3: Fern-type 22-day cold stretch at the p50 peak.",
      "    S4: Fern-type duration at the p99 peak (synthetic: no observed NY event combines both).",
      "    Event window: D = max(D0, T x (1 + a x m(t))). T = typical Jan-Feb profile, m(t) = hourly envelope (EventShapes),",
      "    a solved so the NYCA peak equals the target. Event peak day aligned with the baseline peak day.",
      "    EventsObserved: daily NYCA load during the two events, from NYISO actual load (data_raw/nyiso/load).",
      "    load_data.scenario_set(D) returns [(id, probability, hourly demand)].",
      "    Demand_current is still 2021 (newest hourly zonal load reachable here). 2025 hourly load exists on EIA; see DataSources UpdateReview.",
      "Demand_2030: Demand_current rescaled per zone to the 2030 winter peak, summer peak and annual energy in Targets2030.",
      "             timestamp is relabelled to 2030; hour order (and so weather) is the base year's.",
      "Scaling: factors used and a check of what the scaled series achieves.",
      "Method: d' = k * d * (1 + g * u^3), u = (d - seasonal median) / (load at NYCA coincident peak hour - seasonal median).",
      "        k matches annual energy; g_winter (Nov-Mar) and g_summer (May-Sep) match the coincident peaks; other months use k only."]),
  "Demand_current": dem_cur, "Demand_2030": dem_30, **{f"Demand_2030_{k}": hourly(v.reset_index(drop=True), ts30) for k, v in scen_dem.items() if k != "S1"},
  "Targets2030": T2030, "Targets2030_weather": WEATHER, "WinterScenarios": wscen, "EventShapes": shapes, "EventsObserved": events_obs,
  "Scaling": scal, "LargeLoad": llsheet, "LargeLoadQueue": llq, "SCR": scr},
 "REData": {
  "README": readme("REData - hourly zonal renewable output (MW), front-of-meter", [
      "RE_current: zonal aggregate (land wind + offshore wind + utility PV + hydro) at current capacity.",
      "v3 (2026-11-17): current capacity -> 2026 Gold Book (wind/solar/OSW nameplate; hydro = Table III-3b winter capability).",
      "    goldbook_queue_2029 = 2026 Gold Book Table IV-1a wind/solar with COD <= 2029 -> sheet RE_2030_queue (upper bound).",
      "RE_2030: same at the firm_2030 capacity. RE_2030_CLCPA: at the paper's CLCPA-aligned capacity.",
      "CF_profiles: hourly capacity factor per technology and zone (columns TECH_ZONE). Capacity: MW by scenario, tech, zone.",
      "Any other build: output = sum over tech of capacity x CF.",
      "Utility PV: ISO New England 2021 hourly shape (EIA-930), scaled to the New York annual capacity factor (2026 Gold Book). One statewide shape.",
      "Offshore wind shape is SYNTHETIC (stretched land-wind shape). Land wind uses one statewide shape for all zones.",
      "Behind-the-meter solar is not here: it is already netted out of the demand."]),
  "RE_current": re_cur, "RE_2030": re_30, "RE_2030_queue": re_30q, "RE_2030_CLCPA": re_30c, "CF_profiles": cf_out, "Capacity": capt},
 "GoalData": {
  "README": readme("GoalData - policy targets, limits and planning parameters", [
      "v3 (2026-11-17): storage rows are installation GOALS only (category storage_goal): NYS statute 3 GW, PSC 6 GW (bulk 3 GW),",
      "    NYC 500 MW (2025) and proposed 2 GW (2030), LIPA 750 MW (2030); no federal mandate. Contracted / awarded MW removed.",
      "    ESS_existing and ESS_planned from the 2026 Gold Book. Demand rows -> 2026 Gold Book.",
      "Goals: long table. Filter on category (storage, renewable, capacity, carbon, demand, reserve, fuel, economics).",
      "       status: V = verified from the cited source, A = assumption or derived estimate, missing = not found.",
      "Storage data (existing, planned, costs) moved to ESSData_v3.xlsx."]),
  "Goals": goals},
 "ESSData": {
  "README": readme("ESSData - energy storage: existing, planned, and investment cost for the planning model", [
      "v3 (2026-11-23): new workbook. ESS_existing, ESS_existing_zone, ESS_planned moved here from GoalData.",
      "ESS_cost_model: annualised Li-ion costs used by the model, c^P [$/MW-yr] and c^E [$/MWh-yr] (Excel formulas; inputs in blue).",
      "    capex_P and capex_E are the intercept and slope of CAPEX($/kW) vs duration in ESS_cost_LiB_ATB (exact straight line).",
      "    c^P = CRF x (1 - ITC) x capex_P + FOM_P ;  c^E = CRF x (1 - ITC) x capex_E + FOM_E ;  CRF = r(1+r)^n / ((1+r)^n - 1).",
      "    FOM is 4% of capacity cost and covers augmentation, so no replacement cost is added (NREL 2025 Update, p.12).",
      "ESS_cost_LiB_ATB: NREL 2025 ATB, utility-scale Li-ion, 2030, durations 2-10 h, Moderate / Advanced / Conservative, 2023 USD.",
      "    CAPEX = overnight cost x construction finance factor + grid connection cost (GCC). GCC is inside capex_P:",
      "    do not add it again in a site fixed cost.",
      "ESS_cost_ref: six technologies from Ahmadi et al. 2025 (reference only).",
      "ESS_existing / ESS_existing_zone: storage in service plus the two committed (STRP-selected) batteries. ESS_planned: interconnection queue (reference only, not a model input).",
      "Dollar year: ESS costs are 2023 USD; fuel prices in GenData are 2025-26 USD."]),
  "ESS_cost_model": None, "ESS_cost_LiB_ATB": atb, "ESS_existing": ess, "ESS_existing_zone": essz, "ESS_planned": essp,
  "ESS_cost_ref": esscost},
 "DataSources": {"Sources": sources, "UpdateReview_v3": REVIEW, "ModelDataCheck": CHECK},
}
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
for book, sheets in BOOKS.items():
    path = os.path.join(OUT, f"{book}_v3.xlsx")
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for sn, df in sheets.items():
            if df is None:
                pd.DataFrame().to_excel(xw, sheet_name=sn, index=False); continue
            df.to_excel(xw, sheet_name=sn, index=False)
            ws = xw.sheets[sn]
            for c in ws[1]:
                c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
                c.alignment = Alignment(vertical="center", wrap_text=False)
            ws.freeze_panes = "A2" if sn == "README" else ("C2" if "hour" in df.columns else "B2")
            small_ = len(df) <= 600
            for j, col in enumerate(df.columns, 1):
                w = max([len(str(col))] + [len(str(v)) for v in df[col].head(300)]) + 2
                ws.column_dimensions[get_column_letter(j)].width = min(max(w, 9), 70 if sn != "README" else 120)
                if small_:
                    for cell in ws[get_column_letter(j)][1:]:
                        cell.font = Font(name="Arial")
            if sn != "README":
                df.to_csv(os.path.join(OUT, "csv", f"{book}_v3__{sn}.csv"), index=False)
    print("wrote", path, {k: (v.shape if v is not None else "formulas") for k, v in sheets.items()})

# ------------------------------------------------------------------ ESSData!ESS_cost_model (formulas)
wb = openpyxl.load_workbook(os.path.join(OUT, "ESSData_v3.xlsx"))
ws = wb["ESS_cost_model"]
A = "ESS_cost_LiB_ATB"
blue, black, green = Font(name="Arial", color="0000FF"), Font(name="Arial"), Font(name="Arial", color="008000")
hdr = ["item", "Moderate", "Advanced", "Conservative", "unit", "source / formula"]
for j, h in enumerate(hdr, 1):
    c = ws.cell(1, j, h); c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
def rng(col, k):                     # rows of scenario k (0,1,2) in ESS_cost_LiB_ATB: 5 durations each, header in row 1
    a = 2 + 5 * k; return f"'{A}'!${col}${a}:${col}${a + 4}"
lines = [  # (label, formula-or-value per scenario k, unit, note, font)
 ("capex_E (energy component)", lambda k: f"=SLOPE({rng('D', k)},{rng('C', k)})", "$/kWh", "slope of CAPEX($/kW) vs duration", green),
 ("capex_P (power component)", lambda k: f"=INTERCEPT({rng('D', k)},{rng('C', k)})", "$/kW", "intercept of CAPEX($/kW) vs duration", green),
 ("FOM_E", lambda k: f"=SLOPE({rng('H', k)},{rng('C', k)})", "$/kWh-yr", "slope of FOM($/kW-yr) vs duration", green),
 ("FOM_P", lambda k: f"=INTERCEPT({rng('H', k)},{rng('C', k)})", "$/kW-yr", "intercept of FOM($/kW-yr) vs duration", green),
 ("discount rate r (real)", lambda k: ESS_R, "1/yr", "assumption; same as GoalData Goals economics discount_rate_real", blue),
 ("investment tax credit", lambda k: ESS_ITC, "fraction", "assumption; IRC s.48E base rate, GoalData Goals itc_48e_storage_rate", blue),
 ("lifetime n", lambda k: ESS_LIFE, "yr", "NREL 2025 Update p.12: 15 years", blue),
 ("CRF", lambda k: "=B6*(1+B6)^B8/((1+B6)^B8-1)".replace("B", "BCD"[k]), "1/yr", "r(1+r)^n / ((1+r)^n - 1)", black),
 ("c^P annualised power cost", lambda k: "=B9*(1-B7)*B3+B5".replace("B", "BCD"[k]), "$/kW-yr", "CRF x (1-ITC) x capex_P + FOM_P", black),
 ("c^E annualised energy cost", lambda k: "=B9*(1-B7)*B2+B4".replace("B", "BCD"[k]), "$/kWh-yr", "CRF x (1-ITC) x capex_E + FOM_E", black),
 ("c^P (model units)", lambda k: "=B10*1000".replace("B", "BCD"[k]), "$/MW-yr", "used in the objective", black),
 ("c^E (model units)", lambda k: "=B11*1000".replace("B", "BCD"[k]), "$/MWh-yr", "used in the objective", black),
 ("round-trip efficiency", lambda k: f"='{A}'!J{2 + 5 * k}", "fraction", "ATB (all durations)", green),
 ("variable O&M", lambda k: f"='{A}'!I{2 + 5 * k}", "$/MWh", "ATB: zero, all O&M is in FOM", green),
 ("duration range tau_min", lambda k: 2, "h", "range covered by the ATB data", blue),
 ("duration range tau_max", lambda k: 10, "h", "range covered by the ATB data", blue),
 ("cost year", lambda k: 2023, "USD", "ATB dollar year", blue),
]
for i, (lab, fn, unit, note, ft) in enumerate(lines, 2):
    ws.cell(i, 1, lab).font = black
    for k in range(3):
        c = ws.cell(i, 2 + k, fn(k)); c.font = ft
        c.number_format = "0.0000" if unit in ("1/yr", "fraction") else "#,##0.00"
    ws.cell(i, 5, unit).font = black; ws.cell(i, 6, note).font = black
for col, w in zip("ABCDEF", (30, 14, 14, 14, 11, 70)):
    ws.column_dimensions[col].width = w
ws.freeze_panes = "B2"
wb.save(os.path.join(OUT, "ESSData_v3.xlsx"))
# csv copy with values computed in python (same formulas)
_vals = {"capex_E (energy component)": "capex_E", "capex_P (power component)": "capex_P", "FOM_E": "fom_E", "FOM_P": "fom_P"}
mrows = []
for lab, fn, unit, note, ft in lines:
    row = {"item": lab}
    for sc in ["Moderate", "Advanced", "Conservative"]:
        f = fit.loc[sc]; k = ["Moderate", "Advanced", "Conservative"].index(sc)
        v = {"discount rate r (real)": ESS_R, "investment tax credit": ESS_ITC, "lifetime n": ESS_LIFE, "CRF": CRF,
             "c^P annualised power cost": f.cP, "c^E annualised energy cost": f.cE, "c^P (model units)": f.cP * 1000,
             "c^E (model units)": f.cE * 1000, "round-trip efficiency": atb.round_trip_eff.iloc[5 * k],
             "variable O&M": atb.vom_usd_per_mwh.iloc[5 * k], "duration range tau_min": 2, "duration range tau_max": 10,
             "cost year": 2023}.get(lab, f[_vals[lab]] if lab in _vals else None)
        row[sc] = round(float(v), 6)
    row.update(unit=unit, note=note); mrows.append(row)
pd.DataFrame(mrows).to_csv(os.path.join(OUT, "csv", "ESSData_v3__ESS_cost_model.csv"), index=False)
print("ESS cost (Moderate 2030): capex_P %.2f $/kW, capex_E %.2f $/kWh, c^P %.0f $/MW-yr, c^E %.0f $/MWh-yr, fit err %.1e"
      % (fit.loc["Moderate", "capex_P"], fit.loc["Moderate", "capex_E"], fit.loc["Moderate", "cP"] * 1000, fit.loc["Moderate", "cE"] * 1000,
         fit.loc["Moderate", "max_fit_err"]))

# ------------------------------------------------------------------ summary for the log
print("\nGenData winter MW by zone:", gen.groupby("zone").pmax_winter_mw.sum().round(1).to_dict())
print("heat-rate source:", gen.heat_rate_source.str.split(",").str[0].value_counts().to_dict())
print("retire_by_2029:", int(ret.retire_by_2029.sum()), "units,", round(ret.loc[ret.retire_by_2029 == 1, "pmax_winter_mw"].sum(), 1), "MW winter")
print("at_risk:", int(ret.at_risk_by_2030.sum()), "units,", round(ret.loc[ret.at_risk_by_2030 == 1, "pmax_winter_mw"].sum(), 1), "MW")
print("demand 2030 NYCA: energy", round(dem30.values.sum() / 1e3), "GWh; max", round(dem30.sum(axis=1).max()), "; winter max", round(dem30.sum(axis=1)[win].max()))
print(scal.to_string())
print("CF means:", CF.mean().round(3).to_dict())
print("RE current/2030/CLCPA annual TWh:", [round(x[ZONES].values.sum() / 1e6, 1) for x in (re_cur, re_30, re_30c)])
print("co2 base Mt", round(co2_base, 2), "fossil TWh", round(foss_twh, 1), "rate", round(rate, 3), "nuc TWh", round(nuc_twh, 1))
