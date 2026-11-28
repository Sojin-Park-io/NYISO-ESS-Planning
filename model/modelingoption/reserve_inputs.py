"""
reserve_inputs.py -- turn data_v4/Reserve_v4.xlsx into the arrays of the planning model with operating reserves.

    from model.modelingoption.reserve_inputs import build_reserve_inputs
    R = build_reserve_inputs(cfg, X)      # X = model.basic.inputs.build_inputs(cfg) of the same scenario and horizon

Reserve_v4.xlsx is written by scripts/build_reserve_v4.py. The other data_v4 workbooks are read by model/basic/inputs.py as before.
"""
import functools
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from model.basic.inputs import _data_dir

BIG_SHORT = 1.0e5      # MW, upper end of an open-ended demand curve step (larger than any requirement)


@dataclass
class ReserveInputs:
    areas: list                 # A reserve regions (NYCA, EAST, SENY, NYC, LI)
    area_zone: np.ndarray       # (A, Z) 1 if the zone is in the region
    req: np.ndarray             # (A, T) MW, 30-minute requirement of the hour
    step_area: np.ndarray       # (K,) region index of each demand curve step
    step_width: np.ndarray      # (K,) MW of shortage priced at this step
    step_price: np.ndarray      # (K,) $/MWh
    sustain_h: float            # hours a storage unit must be able to deliver its reserve
    throughput_cost: float      # $/MWh on storage discharge (tie-break)
    fuel_applies: bool          # reserve on gas / oil units in the fuel zones counts under the fuel caps
    gas_only: np.ndarray        # (G,) bool: reserve-capable unit that can only burn gas (GAS)
    oil_capable: np.ndarray     # (G,) bool: reserve-capable unit that can burn oil (DUAL, OIL)
    fuel_zone: np.ndarray       # (Z,) bool: zone with the winter fuel limit


@functools.lru_cache(maxsize=2)
def load_reserve_data(path):
    return pd.read_excel(path, sheet_name=None)


def build_reserve_inputs(cfg, X):
    D = load_reserve_data(os.path.join(_data_dir(cfg), cfg["reserve_data"]))
    par = D["Parameters"].set_index("item")["value"]
    product = str(par["reserve_product"])
    ar = D["Areas"]; areas = list(ar.area)
    area_zone = ar[X.zones].values.astype(float)

    # requirement by hour of the day (hour beginning) -> hours of the horizon
    hourly = D["Hourly_30min"].set_index("hour_beginning")
    assert product == "total_30min", "Hourly_30min holds the 30-minute requirement; other products are not modelled"
    req = hourly.loc[X.ts.hour, areas].values.T.astype(float)

    # demand curve steps of the modelled product: (area, width in MW, price)
    dc = D["DemandCurves"]; dc = dc[(dc["product"] == product) & (dc.in_model == 1)].sort_values(["area", "step"])
    width = np.minimum(dc.shortage_to_mw.values, BIG_SHORT) - dc.shortage_from_mw.values
    price = dc.price_usd_per_mwh.values.astype(float) * float(cfg["reserve_price_scale"])
    if cfg["reserve_price_flat"] is not None:      # sensitivity: one price for every MW of shortage in every region
        price = np.full(len(price), float(cfg["reserve_price_flat"]))
    step_area = dc.area.map({a: k for k, a in enumerate(areas)}).values.astype(int)
    missing = [a for k, a in enumerate(areas) if not ((step_area == k) & (width >= BIG_SHORT / 2)).any()]
    assert not missing, f"DemandCurves needs an open-ended last step for {missing}"

    el = D["Eligibility"].set_index("fuel_class")
    cls = X.gen.fuel_class
    ok = cls.map(el.provides_reserve).fillna(0).astype(bool).values
    gas_only = ok & (cls == "GAS").values
    oil_capable = ok & cls.isin(["DUAL", "OIL"]).values
    tc = cfg["storage_throughput_cost"]
    return ReserveInputs(
        areas=areas, area_zone=area_zone, req=req, step_area=step_area, step_width=width.astype(float), step_price=price,
        sustain_h=float(par["reserve_sustain_h"]),
        throughput_cost=float(par["storage_throughput_cost_usd_per_mwh"]) if tc is None else float(tc),
        fuel_applies=bool(int(par["fuel_limit_applies_to_reserve"])), gas_only=gas_only, oil_capable=oil_capable,
        fuel_zone=np.isin(X.zones, cfg["fuel_constraint_zones"]))
