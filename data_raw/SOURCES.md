# Source register

Every number in `data_raw/data_v3/` comes from one of the sources below. For each one this file says
whether the original file is in this repository or only linked, where it came from, and which
sheets and columns use it.

**Status**
- `in repo`: the original file is in `data_raw/` at the path shown.
- `to download`: a public document that is not in the repo yet. Save it under the suggested path and change the status to `in repo`.
- `link only`: not stored on purpose (no licence to redistribute, or too large). Only the link, version and any derived numbers are kept.

Accessed dates are when the file was retrieved for this project.

---

## 1. Files in this repository

NYISO and NYSRC documents (S01, S17, and the reserve and large-load documents listed in `nyiso/reserves/README.md` and
`nyiso/largeload/README.md`) are copyright of their publishers and are **not redistributed here**. The table gives the path the
build scripts expect and the link to download each file. Everything derived from them (`data_gb26_parsed/`, `data_v3/`,
`data_v4/`) is in the repository, so the model runs without them.

| ID | File in repo | Original location | Version / accessed | Licence | Used by |
|---|---|---|---|---|---|
| S01 | `nyiso/2026-Gold-Book-Public.pdf` | NYISO, *2026 Load & Capacity Data Report (Gold Book)*, Apr 2026. Landing page: https://www.nyiso.com/load-capacity-data-report-gold-book- | Apr 2026 edition; accessed 2026-11-18 | NYISO public document (© NYISO, all rights reserved). **Not stored in this repository: download it from the landing page and save it at the path in the second column** | Parsed by `scripts/parse_gb26*.py` into `data_raw/data_gb26_parsed/`. GenData (units, capability, retirements, NewGen, NonMarket), DemData (Targets2030, weather, LargeLoad, LargeLoadQueue, SCR), REData (capacity, queue), GoalData (ESS_existing, ESS_planned), NetData (NewLines notes) |
| S02 | `ext/boyuan276_NYgrid-python/repo/data/thermal/gen_params_2024.xlsx` | https://github.com/boyuan276/NYgrid-python | commit `64b008b` (2024-12-12); accessed 2026-11-17 | MIT (`ext/boyuan276_NYgrid-python/repo/LICENSE`) | GenData `heat_rate_c1/c0` (CEMS regression fits, first choice) |
| S03 | `.../thermal/gen_params_2018.xlsx` | same repo | same | MIT | GenData heat rate (second choice when S02 has no fit) |
| S04 | `.../grid/genInfo.csv` | same repo | same | MIT | GenData heat rate (third choice, linear fit) |
| S05 | `.../thermal/2018_profiles.xlsx` (sheet `Nuclear_GenCost`) | same repo | same | MIT | GenData nuclear cost |
| S06 | `.../from_nyiso/fuelPriceWeekly_2021.csv` | same repo. Not observed 2021 prices: NYgrid built it from NYISO's 2017 CARIS Phase 1 Base Case fuel price forecast (`17CARIS1_Base_Fuel_Price_Final.xls`), 2021 rows (see `Utility/writeFuelPrice.m` in AndersonEnergyLab-Cornell/NYgrid) | same | MIT | reference column `usd_per_mmbtu_2021_nygrid_ref` in GenData FuelPrice only (no longer used for prices since 2026-11-24) |
| S07 | `.../thermal/gen_temp_FOR.csv` | same repo | same | MIT | not used since 2026-11-23 (temperature not modelled); kept for reference |
| S08 | `.../grid/branch_prop.csv`, `if_lims_prop.csv`, `dcline_prop.csv` | same repo | same | MIT | NetData Lines (gaps), Branch57, ExternalTies |
| S09 | `.../from_nyiso/loadHourly_2021.csv` | same repo (NYISO integrated hourly zonal load, 2021) | same | MIT | DemData Demand_current, Demand_2030 shape |
| S10 | `.../from_nyiso/fuelmixHourly_2021.csv`, `hydroGenMonthly_2021.csv`, `thermal/2024_nyca_nonthermal.xlsx` | same repo | same | MIT | REData CF_profiles (wind, hydro shapes) |
| S12 | `nrel/2025_v2_Workbook_11-11-2026.xlsx` | NREL, *2025 Annual Technology Baseline (ATB)*, v2 workbook, https://data.openei.org/submissions/8759 | v2, 2026-11-11; accessed 2026-11-23 | public NREL dataset on OEDI | ESSData ESS_cost_LiB_ATB (sheet `Utility-Scale Battery - R&D`, rows CAPEX, Overnight Capital Cost, Fixed O&M, Variable O&M, Grid Connection Costs, Round-Trip Efficiency; year 2030; 2-10 h; three scenarios) and ESS_cost_model |
| S13 | `nrel/Cole-2025-Cost-Projections-Utility-Scale-Battery-Storage-2025-Update.pdf` | Cole, Ramasamy, Turan (2025), *Cost Projections for Utility-Scale Battery Storage: 2025 Update*, NREL/TP-6A40-93281, https://docs.nrel.gov/docs/fy25osti/93281.pdf | June 2025; accessed 2026-11-23 | NREL public report | ESSData ESS_cost_model: lifetime 15 yr, FOM = 4% of capacity cost incl. augmentation (no replacement), round-trip efficiency 85% (p.12) |
| S14 | `nyiso/load/INT_RT_ACT_LOAD__CSV_2022_12.zip`, `..._2026_01.zip`, `..._2026_02.zip` | NYISO, *Integrated Real-Time Actual Load* (P-58B), monthly archives of daily csv files; nyiso.com > Load Data, raw archive http://mis.nyiso.com/public/ | accessed 2026-11-23 | NYISO public data | DemData EventsObserved, EventShapes, WinterScenarios and Demand_2030_S2..S4 (Winter Storm Elliott, Dec 2022; Fern cold stretch, Jan-Feb 2026) |
| S11 | `derived/nygrid_thermalGenHourly_2021_totals.csv` | Column totals of `Data/thermalGenHourly_2021.csv` in https://github.com/AndersonEnergyLab-Cornell/NYgrid | commit `47698b6` (2022-05-31) | upstream has no licence file, so only the two totals are stored (see L01) | GoalData carbon rows (2021 fossil heat input and generation) |
| S15 | `gis/ny_counties_census2010_20m.geojson` | US Census Bureau 2010 cartographic boundary file, counties, 1:20,000,000, as GeoJSON in https://github.com/plotly/datasets (`geojson-counties-fips.json`, New York features only, STATE = 36) | accessed 2026-11-23 | US government work (public domain) | `scripts/build_zone_map.py` -> `gis/nyiso_zones_approx.geojson` (approximate NYISO zones A-K from county outlines; Westchester split at 41.10 N into H/I; county table in `gis/nyiso_zones_approx_counties.csv`). Used only for the result maps (`model/plot_siting.py`) |
| S16 | `nyiso/outlook_2023_2042/fuel_weekly_2030_extract.csv` | NYISO, *2023-2042 System & Resource Outlook* data file `2023-2042-System-Resource-Outlook-Forecasts.xlsx` (sheets `Fuel_NG_Weekly`, `Fuel_DFO+RFO_Weekly`, $nominal/MMBtu), https://www.nyiso.com/documents/20142/45816558/2023-2042-System-Resource-Outlook-Forecasts.xlsx (listed in the Outlook Data Catalog). The full workbook (31 MB, mostly hourly load) is not stored; the extract holds the 52 weekly 2030 values of NG_A-E, NG_F-I, NG_ZONEJ, NG_ZONEK, DFO_UPNY/DSNY, RFO_UPNY/DSNY | accessed 2026-11-24 | NYISO public document | GenData FuelPrice (annual mean of the 2030 weeks, constant for every hour and scenario); KER set equal to DFO_DSNY. NYISO notes the forecast follows EIA AEO 2023 trends with weekly spikes from history |
| S17 | `nysrc/Winter-Fuel-Constraints-Final-Recommendations-2026-07-08.pdf` | NYISO for NYSRC ICS #318, *Winter Fuel Availability Constraints Modeling: Final Recommendations*, 2026-07-08, https://www.nysrc.org/wp-content/uploads/2026/07/Winter-Fuel-Availability-Constraints-Modeling-Final-Recommendations-07082026-ICS.pdf | accessed 2026-11-24 | NYISO public document (© NYISO). **Not stored in this repository: download it from the link and save it at the path in the second column** | GenData FuelAvailability: slide 5 = IRM 2027-28 PBC tiers (model input, GenData_v4 FuelLimit), slide 3 = IRM 2026-27 FBC tiers (reference). All values checked against the PDF. Values are UCAP; the source applies them as unit derates in zones F, G, J, K |
| S18 | `eia/eia930_isne_solar_2021.csv` | EIA, *Hourly Electric Grid Monitor* (Form EIA-930), six-month balance files `EIA930_BALANCE_2021_Jan_Jun.csv` and `EIA930_BALANCE_2021_Jul_Dec.csv`, https://www.eia.gov/electricity/gridmonitor/ (Download Data > Six-Month Files). The extract keeps the 8,760 rows of balancing authority ISNE (ISO New England) with the date, hour, local and UTC time and the column `Net Generation (MW) from Solar` | downloaded 2026-11-25 | US government work, public domain | REData `CF_profiles` utility PV shape. The NYISO rows of the same files hold 0 MW of solar in every hour of 2021 (solar was not reported separately), so the neighbouring region is used for the shape; the level comes from the 2026 Gold Book (S01), Table III-2, 2025 net energy / nameplate of the New York solar units |

The NYgrid-python files keep their upstream folder layout so `scripts/build_data_v3.py` can read
`data_raw/ext` directly.

## 2. GenData: documents to download (links verified 2026-11-23)

| ID | Document | Link | Suggested path | Used for (sheet / column) | Status |
|---|---|---|---|---|---|
| D01 | NYISO, *Short-Term Reliability Process Report: 2026-2030 Generator Deactivation Reliability Needs (2025 Q3 STAR) Solution Selection*, 2026-04-15 | https://www.nyiso.com/documents/20142/15930753/2025-Q3-Short-Term-Reliability-Process-Report-Final.pdf/ | `nyiso/2025-Q3-STRP-Report-2026-04-15.pdf` | Retiring `retire_date`, `retire_basis` (Danskammer, Gowanus/Narrows, Pinelawn), retained units (Shoreham 1-2, Glenwood GT 3, Far Rockaway); NewGen Empire Wind note; ESS_planned `strp_selected` | to download |
| D02 | NYISO, *2026 Q1 Short-Term Assessment of Reliability*, 2026-04-15 | https://www.nyiso.com/documents/20142/39103148/2026-Q1-STAR-Report-Final.pdf/0f53b499-360c-29a8-09f7-6fd34a05bcf9 | `nyiso/2026-Q1-STAR-Report.pdf` | background for retirements (cross-check) | to download |
| D03 | NYISO, *Market Operations Report*, Business Issues Committee, 2026-02-11 | https://www.nyiso.com/documents/20142/56928619/Market%20Operations%20Report.BIC_02.11.26.pdf/3a003d5f-69e7-a213-b35d-7dbfe71a0d12 | `nyiso/Market-Operations-Report-BIC-2026-02-11.pdf` | FuelPrice `NG_J` (Transco Z6 NY), `FO2_UPNY/DSNY` (ULSD NY Harbor), `KER` (jet kerosene), means of Dec 2025 and Jan 2026; gas scale factor `k_ng` | not needed since 2026-11-24 (fuel prices now from S16) |
| D04 | NYISO for NYSRC ICS, *Winter Fuel Availability Constraints: Comparison with 2026-2027 Firm Fuel Elections*, Jan 2026 | https://www.nysrc.org/wp-content/uploads/2026/01/Winter-Fuel-Availability-Constraints.pdf | `nysrc/Winter-Fuel-Availability-Constraints-2026-01.pdf` | FuelAvailability (IRM 2026-27 tiers), FirmFuel | to download |
| D05 | NYISO for NYSRC ICS #318, *Winter Fuel Availability Constraints Modeling: Final Recommendations*, 2026-07-08 | https://www.nysrc.org/wp-content/uploads/2026/07/Winter-Fuel-Availability-Constraints-Modeling-Final-Recommendations-07082026-ICS.pdf | `nysrc/Winter-Fuel-Constraints-Final-Recommendations-2026-07-08.pdf` | FuelAvailability (IRM 2027-28 tiers) | in repo since 2026-11-24, see S17 |
| D06 | EPA, *GHG Emission Factors Hub 2025* (Jan 2025) | https://www.epa.gov/climateleadership/ghg-emission-factors-hub | `epa/ghg-emission-factors-hub-2025.pdf` | GenData `co2_t_per_mwh` (CO2 per MMBtu by fuel) | to download |
| D07 | NRC, R.E. Ginna subsequent licence renewal application page | https://www.nrc.gov/reactors/operating/licensing/renewal/applications/ginna-subsequent | link only (web page) | Retiring `at_risk_basis` for Ginna (licence to 2029-09-18) | link only |
| D08 | NRC, Nine Mile Point Unit 1 subsequent licence renewal application page | https://www.nrc.gov/reactors/operating/licensing/renewal/applications/nine-mile-pt-subsequent | link only (web page) | Retiring `at_risk_basis` for NMP1 (licence to 2029-08-22) | link only |

### Winter scenario documents (DemData WinterScenarios)

| ID | Document | Link | Suggested path | Used for | Status |
|---|---|---|---|---|---|
| D09 | NYISO, *Winter 2022-2023 Cold Weather Operations*, Management Committee, 2023-03-29 | https://www.nyiso.com/documents/20142/36781062/2022%20-%202023%20MC%20Cold%20Weather%20Operating%20Conditions.pdf/553413c0-7e4d-227c-39dc-6298e3a6fddc | `nyiso/Winter-2022-23-Cold-Weather-Operations-MC-2023-03-29.pdf` | Elliott event window (12/23-12/27) | to download |
| D10 | NYISO for NYSRC EC, *Winter 2025-2026 Cold Weather Operations*, 2026-04-10 | https://www.nysrc.org/wp-content/uploads/2026/04/8.3.3-2025-2026-Cold-Weather-Ops-EC-Attachment-8.3.3.pdf | `nysrc/Winter-2025-26-Cold-Weather-Operations-2026-04-10.pdf` | 2025-26 forecast (24,200 / 25,239 MW) vs actual peak 24,317 MW; demand response ~400 MW | to download |
| D11 | NYISO for NYSRC ICS, *Winter Fuel Constraints*, Apr 2026 | https://www.nysrc.org/wp-content/uploads/2026/04/Winter-Fuel-Contraints.pdf | `nysrc/Winter-Fuel-Constraints-2026-04.pdf` | long-duration cold stretch 1/23-2/9/2026 | to download |

GenData columns that are **assumptions**, not taken from a document: `vom_usd_per_mwh`, `pmin_mw` ratio,
`ramp_mw_per_h` (unit-type defaults in `scripts/build_data_v3.py`, table `DEF`), the age rule for
`at_risk_by_2030`, and heat-rate defaults by unit type when S02-S04 have no fit (`heat_rate_source` says which).

## 3. Other workbooks (links to be filled in during each review)

| Workbook | Source | In repo / link | Note |
|---|---|---|---|
| NetData | NYSRC, IRM 2026-27 study appendices, Table A.12 (interface limits) | to find | Lines, InterfaceGroups |
| NetData | NYSRC ICS, IRM 2027-28 PBC topology update (2026-06-03) | to find | Lines (Dysinger East, Moses South, West Central) |
| NetData | NYISO Board decision on NYC PPTN (Propel NY), 2023; Propel NY presentation 2022; NYPA transmission map 2026-08 | to find | NewLines, InterfaceGroups_New |
| NetData / DemData / REData / GoalData | 2026 Gold Book | S01 | tables listed in each sheet's `source` column |
| DemData | NYISO hourly zonal load 2021 | S09 | |
| REData | NYISO 2025-2044 System & Resource Outlook (2026-07-22), Figure 6 (Base Case, 2035 capacity), https://www.nyiso.com/documents/d/guest/2025-2044-system-resource-outlook | link only | Capacity `firm_2030` |
| REData / ESSData | Ahmadi et al. (2025), *Applied Energy* 401:126706, Tables 4-5, https://doi.org/10.1016/j.apenergy.2025.126706 | link only (publisher copyright) | Capacity `clcpa_2030_paper`, ESS_cost_ref |
| GoalData / ESSData_v4 Goals | **Storage goal used in the model: 3,000 MW of new bulk storage by 2030.** New York PSC, *Order Establishing Updated Energy Storage Goal and Deployment Policy*, Case 18-E-0130, 2024-06-20: goal of 6,000 MW by 2030 = 1.3 GW being procured or under contract + 4.7 GW new (3,000 MW bulk, 1,500 MW retail, 200 MW residential). NYSERDA announcement 2024-06-20: https://www.nyserda.ny.gov/About/Newsroom/2024-Announcements/2024_06_20-Governor-Hochul-Announces-Approval-Of-New-Yorks-Nation-Leading ; NYSERDA Energy Storage Program page (links to the order): https://www.nyserda.ny.gov/All-Programs/Energy-Storage-Program ; PSC Order Approving Bulk Implementation Plan (Case 18-E-0130): https://www.nyserda.ny.gov/-/media/Project/Nyserda/Files/Programs/Energy-Storage/Order-Approving-Bulk-Implementation-Plan-With-Modifications.pdf | link only (pages read 2026-11-24) | `nys_psc_total_2030`, `nys_psc_bulk_new_2030` (model input), `nys_psc_retail_new_2030`, `nys_psc_residential_new_2030` |
| GoalData | Earlier 3 GW by 2030 goal: Public Service Law s.74 (https://www.nysenate.gov/legislation/laws/PBS/74) directs the PSC to set a 2030 storage goal by order and gives no number; the PSC set 3 GW (Case 18-E-0130, Order 2018-12-13), also the CLCPA goal | link only (s.74 read 2026-11-24; the 2018 order and the CLCPA text not opened) | `nys_statutory_2030`, `nys_interim_2025` (reference only) |
| GoalData | NYCEDC press release 2024-05-16 (https://edc.nyc/press-release/nycedc-supports-major-battery-energy-storage): city near-term goal of 500 MW of battery storage (by 2025). LIPA 2023 Integrated Resource Plan (approved 2024-03-27, https://www.lipower.org/irp/): up to 750 MW on Long Island = 12.5 % load share of 6 GW, not a binding target. NYLCV/NYSEIA recommendations Dec 2025 | link only (NYCEDC page read 2026-11-24; LIPA IRP text not opened, 750 MW confirmed from public comments on the IRP; NYLCV/NYSEIA to find) | storage_goal rows for NYC and LIPA (reference only, not model inputs since 2026-11-24) |
| GoalData | NYISO Locational Reserve Requirements | to find | reserve rows |
| GoalData | IRC s.48E as amended (Jul 2025) | to find | economics `itc_48e_storage_rate` |

## 4. Not stored

| ID | What | Link | Why |
|---|---|---|---|
| L01 | `Data/thermalGenHourly_2021.csv` (55.7 MB, hourly unit generation and heat input, 2021) | https://github.com/AndersonEnergyLab-Cornell/NYgrid (commit `47698b6`) | no licence file upstream and over GitHub's 50 MB warning size. Totals in S11. To use the full file, clone the repo into `data_raw/ext/AndersonEnergyLab-Cornell_NYgrid/repo` (git-ignored) |
| L03 | EPA, *Documentation for EPA's Power Sector Modeling Platform v6 Using IPM, Post-IRA 2022 Reference Case*, Chapter 4 Generating Resources, Table 4-8 "VOM Assumptions in v6" (2019$/MWh) | https://www.epa.gov/power-sector-modeling/documentation-post-ira-2022-reference-case (Chapter 4 pdf; copy read 2026-11-24: https://19january2025snapshot.epa.gov/system/files/documents/2023-03/Chapter%204%20-%20Generating%20Resources.pdf) | only five numbers are used; they are listed with their rows in GenData sheet `VOM` (CC 2.14-4.02, CT 4.61-6.52, oil/gas steam 0.88, landfill gas / MSW 6.94) |
| L04 | EIA, *Assumptions to the Annual Energy Outlook 2022: Electricity Market Module* (March 2022), Table 3, row Internal combustion engine: variable O&M 5.96 2021$/MWh (source of the table: Sargent & Lundy, Dec 2019) | https://www.eia.gov/outlooks/aeo/assumptions/pdf/electricity.pdf | one number, listed in GenData sheet `VOM` |
| L05 | *Quantifying the multi-scale and multi-resource impacts of large-scale adoption of renewable energy sources*, arXiv:2307.11076, Sec. 4.4 | https://arxiv.org/abs/2307.11076 | reference for the efficiency assumptions only: Gilboa pumped hydro 75 % round trip (and 12 h; this data set assumes 10 h), batteries 85 % |
| L06 | U.S. Bureau of Labor Statistics, CPI-U, all items, U.S. city average, annual averages (1982-84=100): 2018 251.107, 2019 255.657, 2021 270.970, 2023 304.702, 2024 313.689, 2025 321.943 | https://data.bls.gov/timeseries/CUUR0000SA0 (annual averages also listed at https://cpichart.com/historical-cpi/) | six numbers, listed in GenData sheet `DollarYear`; used to convert every cost to 2023 dollars |
| L07 | EIA, *Annual Energy Outlook 2023*, Table 20 Macroeconomic Indicators, Reference case: Consumer Price Index, all-urban, average annual growth 2.3 % | copy of the AEO2023 table filed at https://downloads.regulations.gov/EPA-HQ-OAR-2022-0829-0760/attachment_15.pdf (growth rate read 2026-11-24 from a search-result extract; the file itself and the year-by-year values could not be opened; the EIA site now shows a newer edition) | one number: CPI growth assumed for 2026-2030 when converting the 2030 nominal fuel prices |
| L02 | Ahmadi et al. (2025) paper PDF | https://doi.org/10.1016/j.apenergy.2025.126706 | publisher copyright |
