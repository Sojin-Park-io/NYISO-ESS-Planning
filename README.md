<div align="center">

# 🔋 NYISO Energy Storage Planning for Extreme Cold

### Where, and how much, storage should New York build by 2030 to get through a severe winter?

**Siting and sizing of energy storage in the 11 NYISO load zones with a two-stage stochastic model**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Model](https://img.shields.io/badge/Model-two--stage%20stochastic%20MILP-333F48)
![Solver](https://img.shields.io/badge/Solver-Gurobi%20%7C%20HiGHS-BF5700)
![System](https://img.shields.io/badge/System-NYISO%2C%2011%20zones%2C%202030-257DE0)
![Horizon](https://img.shields.io/badge/Horizon-8%2C760%20hours-00B894)

**Sojin Park · Cihang Huang**

Course project, **CE 397 (18095): Energy System Operation and Optimization**, Fall 2026<br>
The University of Texas at Austin · Instructor: Dr. Javad Mohammadi

[📑 Slides](slides/NYISO_ESS_Planning_Slides.pdf) ·
[📐 Formulation](docs/nyiso_storage_planning.pdf) ·
[⚙️ Model options](model/OPTIONS.md) ·
[🗂️ Data sources](data_raw/SOURCES.md)

</div>

---

## 🎯 Goal

New York has a statewide goal of **3,000 MW of new energy storage by 2030**. This project asks a planning question
behind that number:

> **In which NYISO zones, and with how much power and energy, should storage be installed so that the 2030 system
> gets through an extreme cold event at the lowest cost?**

We build a 2030 data set of the New York grid from public sources and solve a storage siting and sizing model over a
full year, under four winter-weather scenarios.

<div align="center">
<img src="docs/figures/siting_by_future.png" width="880" alt="New storage by zone in four futures">
</div>

---

## ❄️ The problem in one picture

| | |
|---|---|
| 🏙️ **A load pocket** | New York City (zone J) imports about 45 % of its energy over cables that are often at their limit. |
| 🔥 **A winter fuel limit** | In a cold snap, gas goes to heating first. Gas and oil generation downstate (zones F to K) is capped, although the plants themselves are available. |
| 🛟 **Local reserve rules** | NYISO requires operating reserves inside nested regions: NYCA, EAST, SENY, New York City and Long Island. |
| 🌨️ **Uncertain weather** | Four scenarios, from a typical winter to events shaped like Winter Storm Elliott (2022) and the cold stretch of early 2026, scaled to extreme design temperatures. |

<div align="center">
<img src="docs/figures/reserve_requirement_map.png" width="780" alt="Reserve regions and their 30-minute requirement">
</div>

---

## 🧮 Model

**Two-stage stochastic mixed-integer program**, 11 zones, 14 transmission links, 8,760 hours.

| Stage | Decision |
|---|---|
| **1. Invest** (before the weather is known) | build storage in a zone or not, its power (MW) and energy (MWh), 2 to 10 hours |
| **2. Operate** (in each of the four scenarios) | generation, renewable curtailment, flows between zones, charging and discharging, reserves, unserved load |

**Objective**: annual storage cost + expected operating cost (fuel, unserved energy at 10,000 $/MWh, reserve shortage
at the NYISO demand curves).

Every extension is a switch in [`model/final.py`](model/final.py):

| Switch | What it adds |
|---|---|
| 🎯 `goal_statewide_mw` | the 3,000 MW storage target, or no target |
| 🛟 `reserves` | NYISO 30-minute reserve requirements in five regions |
| 🧊 `cold_outage` | generator outages that rise as the temperature falls |
| 🏭 `large_load_share` | data centres and other large loads from the interconnection queue (up to 9,708 MW) |
| 🌬️ `re_sheet` | firm renewable projects, or the build needed for the CLCPA 70 % target |
| 📉 `reliability_by` | a limit on expected unserved energy instead of a MW target |
| 💲 `ess_cost_scale` | storage cost sensitivity |

Formulation: [`docs/`](docs) (base model and one document per extension).

---

## 📊 What we found

### 1. The winter shortage is a fuel shortage, not a capacity shortage

Without new storage the model sheds **3,263 MWh a year in expectation**, all of it in a handful of hours of the two
coldest scenarios. In those hours about 9 GW of thermal capacity stands idle because the winter fuel limit binds.

### 2. Storage does not build itself at today's cost

| Case | New storage | Expected unserved energy | System cost |
|---|---:|---:|---:|
| No target | 0 MW | 3,263 MWh/yr | 1,913 M$/yr |
| 3 GW target | 3,000 MW / 6,000 MWh | 317 MWh/yr (−90 %) | 2,151 M$/yr |

The target costs 280 M$ a year and returns about 42 M$ in avoided shortage, reserve and fuel cost. Without a target the
model starts to build only when storage costs a quarter of today's value (286 MW, all in New York City).

### 3. Reserve requirements decide the location

About half of the 3 GW goes to **New York City (1,536 MW)**, which must hold 1,250 MW of reserve inside the city.
In a typical year the city is the only region short of reserve, and storage removes almost all of it.
Without reserve requirements the same 3 GW could sit anywhere at the same cost.

<div align="center">
<img src="docs/figures/reserve_shortage_0_vs_3gw.png" width="900" alt="Reserve shortage by region with and without 3 GW of storage">
</div>

### 4. A reliability standard sizes storage better than a MW number

A limit on expected unserved energy builds storage step by step, New York City first, then Long Island, and picks
longer durations (2.7 h) than the MW target (2.0 h). The 3 GW target is about as strict as a limit of 300 MWh a year.

<div align="center">
<img src="docs/figures/reliability_standard.png" width="720" alt="Storage needed for a limit on expected unserved energy">
</div>

### 5. The right place depends on the future

| Future | Where the 3 GW goes | Why |
|---|---|---|
| Firm renewables | New York City and Long Island | local reserves and the winter fuel limit |
| CLCPA renewables | Western New York (zone A, 2,265 MW) | absorbs solar and wind that would be curtailed |
| Large loads, 50 % of the queue | NYC and Long Island, plus about 800 MW upstate at 3 hours | a new summer evening shortage, every year |
| Large loads, 100 % | storage at the 10-hour limit in every zone | an energy shortage that storage cannot solve |

With large loads and cold-weather outages together, cheaper storage is **built longer, not just larger**:
at a quarter of the cost, 4,571 MW at 3.9 hours instead of 3,000 MW at 2.6 hours.

### 6. Storage does not relieve congestion here

Links are at their limit as often with 3 GW of storage as without it. Storage shifts energy in time; in this system it
does not replace transmission.

> **Limits.** Zonal model (no congestion inside a zone, no unit commitment). Where energy is shed, and which unit holds
> reserve, is not unique when prices are equal across zones, so we report totals. Congestion cost and prices were not
> computed. Full list in the slides.

---

## 🚀 Quick start

```bash
pip install -r requirements.txt
```

```bash
python -m model.final --list
```

```bash
python -m model.final final --horizon 2030-01-27 2 --solver highs
```

The last command solves the eight main cases for two days with the open-source solver HiGHS (`pip install highspy`).
A full-year run needs Gurobi and takes 10 to 20 minutes per case:

```bash
python -m model.final
```

Every run writes a summary, all decision variables (`decision_variables.xlsx`) and the figures. To write your own case,
see [`model/OPTIONS.md`](model/OPTIONS.md):

```python
MY_CASES = {
    "CLCPA, no target": dict(re_sheet="RE_2030_CLCPA", goal_statewide_mw=None),
    "large load 25% with cold outage": dict(large_load_share=0.25, cold_outage=True),
}
```

---

## 📁 Repository

| Path | Content |
|---|---|
| 📌 [`model/final.py`](model/final.py) | **the final model**: all options, case sets, results and figures |
| 📖 [`model/OPTIONS.md`](model/OPTIONS.md) | every option and how to write a case |
| 🧱 [`model/basic/`](model/basic) | base model: deterministic and two-stage stochastic |
| 🧩 [`model/modelingoption/`](model/modelingoption) | one extension per file: reserves, large loads, cold outages, reliability limit, storage cost |
| 🖼️ [`model/plot_results.py`](model/plot_results.py) | maps and charts of a run ([guide](model/README_plots.md)) |
| 🗃️ [`data_v4/`](data_v4) | **the model inputs** (generators, demand, renewables, network, storage, reserves, large loads, outages) |
| 🗂️ [`data_raw/`](data_raw) | original sources and intermediate data ([source register](data_raw/SOURCES.md)) |
| 🛠️ [`scripts/`](scripts) | builds the data set from the sources |
| 📐 [`docs/`](docs) | mathematical formulation (PDF and LaTeX) and the figures of this page |
| 📑 [`slides/`](slides) | presentation and its figures |

<details>
<summary><b>Rebuilding the data set from the sources</b></summary>

The NYISO documents are not redistributed here. Download the 2026 Gold Book from
[nyiso.com](https://www.nyiso.com/load-capacity-data-report-gold-book-) and save it as
`data_raw/nyiso/2026-Gold-Book-Public.pdf` first (other sources: [`data_raw/SOURCES.md`](data_raw/SOURCES.md)).
The model itself runs from `data_v4/` without this step.

```bash
pdftotext -layout data_raw/nyiso/2026-Gold-Book-Public.pdf data_raw/local/gb26.txt
python scripts/parse_gb26.py      data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_units.csv
python scripts/parse_gb26_iv1a.py data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_iv1a.csv
python scripts/parse_gb26_iv7.py  data_raw/local/gb26.txt data_raw/data_gb26_parsed/gb26_iv7.csv
python scripts/parse_gb26_iii3.py data_raw/local/gb26.txt data_raw/data_gb26_parsed
python scripts/build_data_v3.py          # sources -> data_raw/data_v3
python scripts/aggregate_generators.py   # representative generators
python scripts/build_data_v4.py          # data_raw/data_v3 -> data_v4 (model inputs)
python scripts/build_reserve_v4.py       # data_v4/Reserve_v4.xlsx
python scripts/build_largeload_v4.py     # data_v4/LargeLoad_v4.xlsx
python scripts/build_outage_v4.py        # data_v4/Outage_v4.xlsx
```

</details>

---

## 🗂️ Data

The 2030 data set is built from public sources. The main ones:

| Source | Used for |
|---|---|
| NYISO 2026 Load & Capacity Data Report (Gold Book) | generators, demand forecast, storage and large-load queue |
| NYISO Locational Reserve Requirements, Market Services Tariff 15.4 | reserve requirements and shortage prices |
| NYISO / NYSRC winter fuel availability constraints (2026) | winter fuel limit |
| NYISO real-time load of Winter Storm Elliott (2022) and the 2026 cold stretch | winter scenarios |
| NREL Annual Technology Baseline 2025 | storage cost |
| Ahmadi et al. (2025), *Applied Energy* 401:126706 | renewable capacities for the CLCPA case |
| NYgrid-python (Cornell, MIT licence) | heat rates, network parameters, hourly shapes |

Copyrighted source documents are linked, not stored. Every column of every input file is traced in [`data_v4/DataSources_v4.xlsx`](data_v4/DataSources_v4.xlsx) and
[`data_raw/SOURCES.md`](data_raw/SOURCES.md).

---

## 👥 Authors

**Sojin Park** and **Cihang Huang**

CE 397 (18095): Energy System Operation and Optimization, Fall 2026, The University of Texas at Austin<br>
Instructor: **Dr. Javad Mohammadi**

This is a course project. The results depend on the assumptions listed in the slides and the formulation and are not
a planning recommendation.
