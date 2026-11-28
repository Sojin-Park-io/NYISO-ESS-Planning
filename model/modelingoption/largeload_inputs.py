"""
largeload_inputs.py -- turn data_v4/LargeLoad_v4.xlsx into the arrays of the high-load cases.

    from model.modelingoption.largeload_inputs import build_largeload_inputs
    LL = build_largeload_inputs(cfg, X)       # X = model.basic.inputs.build_inputs(cfg) of the same horizon

LargeLoad_v4.xlsx is written by scripts/build_largeload_v4.py. DemData_v4 (the baseline demand) is read by model/basic/inputs.py as before.
"""
import functools
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from model.basic.inputs import _data_dir


@dataclass
class LargeLoadInputs:
    share: float                # share of the requested additional load that is added (0 = none)
    add: np.ndarray             # (Z, T) MW added to the baseline demand
    flex: np.ndarray            # (Z, T) MW of the added load that can be reduced at the flexible price
    flex_price: float           # $/MWh for reducing flexible load (= VOLL when flexible load is treated like any other load)
    flex_is_cheap: bool         # True if flex_price is below the VOLL
    full_winter: np.ndarray     # (Z,) MW at a share of 100 %, winter
    full_summer: np.ndarray     # (Z,)


@functools.lru_cache(maxsize=2)
def load_largeload_data(path):
    return pd.read_excel(path, sheet_name=None)


def build_largeload_inputs(cfg, X):
    D = load_largeload_data(os.path.join(_data_dir(cfg), cfg["large_load_data"]))
    par = D["Parameters"].set_index("item")["value"]
    zon = D["Zonal"].set_index("zone").reindex(X.zones)
    share = float(cfg["large_load_share"])
    assert 0.0 <= share <= 1.0, "large_load_share is a fraction between 0 and 1"
    lf = float(par["load_factor"])
    fshare = float(par["flexible_share"]) if cfg["large_load_flexible_share"] is None else float(cfg["large_load_flexible_share"])
    winter = np.isin(X.ts.month, cfg["winter_capability_months"])                  # the seasons of the capability data
    full = np.where(winter[None, :], zon.add_winter_mw.values[:, None], zon.add_summer_mw.values[:, None]).astype(float)
    add = share * lf * full
    price = cfg["large_load_flexible_price"]
    price = float(X.voll) if price is None else float(price)                      # None = like any other load
    assert price <= X.voll, "the flexible price cannot be above the value of lost load"
    return LargeLoadInputs(share=share, add=add, flex=fshare * add, flex_price=price, flex_is_cheap=price < X.voll - 1e-9,
                           full_winter=zon.add_winter_mw.values.astype(float), full_summer=zon.add_summer_mw.values.astype(float))
