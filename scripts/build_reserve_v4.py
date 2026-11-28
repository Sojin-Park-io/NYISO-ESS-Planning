"""
build_reserve_v4.py -- write data_v4/Reserve_v4.xlsx: the inputs of the planning model WITH operating reserves.

    python scripts/build_reserve_v4.py

Reserve_v4.xlsx holds everything the reserve extension adds to the optimisation and nothing else. The other data_v4
workbooks are not changed. The model that reads it is model/modelingoption/stochastic_reserve.py (formulation:
docs/nyiso_storage_planning_reserve.tex).

    Areas          the five NYISO reserve regions and the load zones in each
    Requirements   requirement in MW by region and product, as posted by NYISO (all three products, for reference)
    Hourly_30min   the 30-minute requirement by hour of the day (hour beginning) - this is what the model uses
    DemandCurves   NYISO Operating Reserve Demand Curves: price of being short, by region, product and step
    Eligibility    which generator fuel classes can provide reserve, and how the winter fuel limit applies to them
    Parameters     the remaining settings of the reserve extension
    Sources        where every sheet comes from, and what is an assumption

All values are typed in below from two NYISO documents kept in data_raw/nyiso/reserves/:
  [LRR] NYISO Locational Reserve Requirements (posting)
  [RS4] NYISO Market Services Tariff, Section 15.4, Rate Schedule 4, clean tariff sheets of eTariff filing 1723
"""
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data_v4", "Reserve_v4.xlsx")
ZONES = list("ABCDEFGHIJK")
LRR = "NYISO Locational Reserve Requirements (data_raw/nyiso/reserves/NYISO-Locational-Reserve-Requirements.pdf)"
RS4 = "NYISO MST 15.4 Rate Schedule 4, Section 15.4.7 (data_raw/nyiso/reserves/NYISO-MST-15.4-Rate-Schedule-4-clean.pdf)"

# ---- reserve regions [LRR table header] ---------------------------------------------------------------------------
# The regions are nested: LI and NYC are inside SENY, SENY inside EAST, EAST inside NYCA. A MW of reserve in zone J
# counts toward NYC, SENY, EAST and NYCA at the same time.
AREAS = [("NYCA", "New York Control Area", "ABCDEFGHIJK"), ("EAST", "East of Central-East", "FGHIJK"),
         ("SENY", "Southeastern New York", "GHIJK"), ("NYC", "New York City", "J"), ("LI", "Long Island", "K")]

# ---- requirements in MW [LRR table and footnotes I-XI] ----------------------------------------------------------------
# (area, product, min MW, max MW, varies by hour, basis)
REQ = [
    ("NYCA", "spin_10min", 655, 655, 0, "half of the 10-minute total (footnote I)"),
    ("NYCA", "total_10min", 1310, 1310, 0, "most severe NYCA operating capability loss, 1,310 MW (footnote II)"),
    ("NYCA", "total_30min", 2620, 2620, 0, "two times the 10-minute total (footnote III)"),
    ("EAST", "spin_10min", 330, 330, 0, "a quarter of the largest loss (footnote IV)"),
    ("EAST", "total_10min", 1200, 1200, 0, "restore an internal interface within 15 minutes (footnote V)"),
    ("EAST", "total_30min", 1200, 1200, 0, "footnote VI"),
    ("SENY", "spin_10min", 0, 0, 0, ""),
    ("SENY", "total_10min", 0, 0, 0, ""),
    ("SENY", "total_30min", 1300, 1800, 1, "1,300 MW HB00-05 and HB23; 1,550 MW HB06 and HB22; 1,800 MW HB07-21 (footnote VII)"),
    ("NYC", "spin_10min", 0, 0, 0, ""),
    ("NYC", "total_10min", 625, 625, 0, "footnote VIII"),
    ("NYC", "total_30min", 1250, 1250, 0, "footnote IX"),
    ("LI", "spin_10min", 0, 0, 0, ""),
    ("LI", "total_10min", 120, 120, 0, "footnote X"),
    ("LI", "total_30min", 270, 540, 1, "varies from 270 MW to 540 MW; the posting gives no hours (footnote XI)"),
]
MODEL_PRODUCT = "total_30min"      # the only product in the model (see Sources)


def seny_30(hb):                   # [LRR footnote VII], exact
    return 1800 if 7 <= hb <= 21 else (1550 if hb in (6, 22) else 1300)


def li_30(hb):                     # [A] the posting gives only the range; assumed to follow the SENY day shape
    return 540 if 7 <= hb <= 21 else (405 if hb in (6, 22) else 270)


# ---- Operating Reserve Demand Curves [RS4 15.4.7] ------------------------------------------------------------------
# Price in $/MWh of the part of a requirement that is not met. shortage_from / shortage_to = MW short of the target.
# Paragraphs: (a)-(e) spinning, (f)-(j) 10-minute, (k)-(o) 30-minute. Supplemental-reserve steps ($10-$15) and the
# SENY incremental step ($40, up to 500 MW above the requirement) are not included: the model has neither.
BIG = 1.0e6      # MW, "no upper end"
NYCA_30_STEPS = [(0, 200, 40), (200, 325, 100), (325, 380, 175), (380, 435, 225), (435, 490, 300), (490, 545, 375),
                 (545, 600, 500), (600, 655, 625), (655, BIG, 750)]                                   # (k)
CURVES = [("NYCA", "spin_10min", [(0, BIG, 775)], "(a)"), ("EAST", "spin_10min", [(0, BIG, 40)], "(b)"),
          ("NYCA", "total_10min", [(0, BIG, 750)], "(f)"), ("EAST", "total_10min", [(0, BIG, 775)], "(g)"),
          ("SENY", "total_10min", [(0, BIG, 40)], "(h)"), ("NYC", "total_10min", [(0, BIG, 25)], "(i)"),
          ("LI", "total_10min", [(0, BIG, 25)], "(j)"),
          ("NYCA", "total_30min", NYCA_30_STEPS, "(k)"), ("EAST", "total_30min", [(0, BIG, 40)], "(l)"),
          ("SENY", "total_30min", [(0, BIG, 500)], "(m)"), ("NYC", "total_30min", [(0, BIG, 25)], "(n)"),
          ("LI", "total_30min", [(0, BIG, 25)], "(o)")]

# ---- which generators can provide reserve ------------------------------------------------------------------------------
# fuel_class is the column of GenData_v4 Generators. In the fuel-limited zones (GenData FuelLimit, zones F-K) and hours,
# reserve held on a gas or oil unit must fit under the same fuel caps as its output: a unit without fuel is no reserve.
ELIG = [("GAS", 1, "gas", "headroom up to capability; in fuel hours, output + reserve of gas-only units <= gas cap"),
        ("DUAL", 1, "gas or oil", "headroom up to capability; in fuel hours counted under the gas + oil cap (reserve can be delivered on oil)"),
        ("OIL", 1, "oil", "headroom up to capability; in fuel hours counted under the gas + oil cap"),
        ("NUC", 0, "-", "runs at full output; not counted as reserve"),
        ("OTHER", 0, "-", "refuse, landfill gas, wood: not dispatchable for reserve")]

PARAMS = [
    ("reserve_product", MODEL_PRODUCT, "-", "product in the model: the 30-minute total reserve", "choice"),
    ("reserve_sustain_h", 1.0, "h", "a battery or pumped storage unit must hold enough energy to deliver its reserve for this long", "assumption"),
    ("fuel_limit_applies_to_reserve", 1, "0/1", "1 = reserve on gas / oil units in zones F-K counts under the winter fuel caps", "choice"),
    ("renewables_provide_reserve", 0, "0/1", "wind, solar and hydro are not counted as reserve (hydro could provide it: conservative)", "assumption"),
    ("storage_throughput_cost_usd_per_mwh", 0.01, "$/MWh", "small cost on battery and pumped storage discharge; only stops charging and discharging in the same hour when energy is free", "assumption"),
    ("price_dollar_year", "nominal (tariff)", "-", "demand curve prices are tariff values, not converted to 2023 dollars", "note"),
]


def main():
    areas = pd.DataFrame([dict(area=a, name=n, zones=f"{z[0]}-{z[-1]}" if len(z) > 1 else z,
                               **{zz: int(zz in z) for zz in ZONES}) for a, n, z in AREAS])
    req = pd.DataFrame([dict(area=a, product=p, requirement_min_mw=lo, requirement_max_mw=hi, varies_by_hour=v,
                             in_model=int(p == MODEL_PRODUCT), basis=b, source=LRR) for a, p, lo, hi, v, b in REQ])
    fixed = {a: lo for a, p, lo, hi, v, b in REQ if p == MODEL_PRODUCT and not v}
    hourly = pd.DataFrame([dict(hour_beginning=h, NYCA=fixed["NYCA"], EAST=fixed["EAST"], SENY=seny_30(h), NYC=fixed["NYC"], LI=li_30(h))
                           for h in range(24)])
    curves = pd.DataFrame([dict(area=a, product=p, step=k + 1, shortage_from_mw=lo, shortage_to_mw=hi, price_usd_per_mwh=c,
                                in_model=int(p == MODEL_PRODUCT), tariff_paragraph=f"15.4.7 {par}")
                           for a, p, steps, par in CURVES for k, (lo, hi, c) in enumerate(steps)])
    elig = pd.DataFrame(ELIG, columns=["fuel_class", "provides_reserve", "fuel", "rule"])
    params = pd.DataFrame(PARAMS, columns=["item", "value", "unit", "meaning", "status"])
    src = pd.DataFrame([
        ("Areas", "reserve regions and their load zones", LRR, "table header: NYCA Zone A-K, EAST Zone F-K, SENY Zone G-K, NYC Zone J, LI Zone K", "verified"),
        ("Requirements", "requirement by region and product", LRR, "table and footnotes I-XI. NYISO sets no requirement per load zone: only J (NYC) and K (LI) are single-zone regions", "verified"),
        ("Hourly_30min", "NYCA, EAST, NYC", LRR, "the same in every hour", "verified"),
        ("Hourly_30min", "SENY", LRR, "footnote VII: 1,300 / 1,550 / 1,800 MW by hour beginning", "verified"),
        ("Hourly_30min", "LI", LRR, "footnote XI gives only the range 270-540 MW. Hours assumed to follow the SENY day shape (540 MW HB07-21, 405 MW HB06 and HB22, 270 MW otherwise)", "assumption"),
        ("DemandCurves", "price of a reserve shortage", RS4, "Section 15.4.7 (a)-(o). The NYCA 30-minute curve has nine steps over the last 655 MW; the other 30-minute curves have one price", "verified"),
        ("DemandCurves", "not included", RS4, "Supplemental Reserves steps ($10-$15 per MW), the SENY incremental step ($40) and the Scarcity Reserve curves (SCR / EDRP activations)", "left out"),
        ("Eligibility", "who provides reserve", "modelling choice", "gas, dual-fuel and oil units provide reserve from unused capability; a unit without fuel in a fuel-limited hour provides none", "choice"),
        ("Parameters", "reserve_product", "modelling choice", "only the 30-minute total reserve: the model is hourly and has no unit commitment, so spinning and 10-minute reserve cannot be told apart from 30-minute reserve", "choice"),
        ("Parameters", "reserve_sustain_h", "modelling assumption", "1 hour, the length of a model time step", "assumption"),
        ("Parameters", "storage_throughput_cost_usd_per_mwh", "modelling assumption", "numerical tie-break, not a cost estimate (NREL ATB variable O&M of batteries is 0)", "assumption"),
        ("all", "Thunderstorm Alerts", LRR, "SENY and NYC requirements drop to zero during Thunderstorm Alerts; not modelled", "left out"),
    ], columns=["sheet", "content", "original_source", "how_built", "status"])
    readme = pd.DataFrame({"Reserve_v4": [
        "Inputs of the planning model WITH operating reserves (model/modelingoption/stochastic_reserve.py).",
        "Formulation: docs/nyiso_storage_planning_reserve.tex. Written by scripts/build_reserve_v4.py; do not edit by hand.",
        "The other data_v4 workbooks are unchanged and are still read by the reserve model.",
        "",
        "Areas: the five NYISO reserve regions (nested) and their zones.",
        "Requirements: MW by region and product as posted by NYISO. Only rows with in_model = 1 enter the model.",
        "Hourly_30min: the 30-minute requirement by hour beginning (0-23), MW. Used by the model.",
        "DemandCurves: NYISO Operating Reserve Demand Curves, $/MWh by MW short. Rows with in_model = 1 enter the objective.",
        "Eligibility: generator fuel classes that provide reserve, and the fuel rule.",
        "Parameters: remaining settings. Sources: origin and status of every sheet."]})
    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        for name, df in [("README", readme), ("Areas", areas), ("Requirements", req), ("Hourly_30min", hourly),
                         ("DemandCurves", curves), ("Eligibility", elig), ("Parameters", params), ("Sources", src)]:
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 90)
    print("wrote", os.path.normpath(OUT))
    print(hourly.to_string(index=False))
    print(curves[curves.in_model == 1].to_string(index=False))


if __name__ == "__main__":
    main()
