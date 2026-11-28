"""
outage_inputs.py -- turn data_v4/Outage_v4.xlsx into the cold-weather derating of the generators.

    from model.modelingoption.outage_inputs import build_outage_inputs
    O = build_outage_inputs(cfg, X, "S4")      # X = inputs of scenario S4 on the horizon of the run

Outage_v4.xlsx is written by scripts/build_outage_v4.py.
"""
import functools
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from model.basic.inputs import _data_dir


@dataclass
class OutageInputs:
    scope: str                  # "event" or "winter"
    temp: np.ndarray            # (Z, T) deg C; nan where the workbook has no temperature (outside December-February)
    active: np.ndarray          # (T,) bool: hours in which the increment applies
    derate: np.ndarray          # (G, T) fraction of the capability that is lost
    lost_mw: np.ndarray         # (Z, T) MW of capability lost in each zone


@functools.lru_cache(maxsize=2)
def load_outage_data(path):
    return pd.read_excel(path, sheet_name=None)


def build_outage_inputs(cfg, X, scenario):
    D = load_outage_data(os.path.join(_data_dir(cfg), cfg["outage_data"]))
    scope = cfg["cold_outage_scope"]
    assert scope in ("event", "winter"), "cold_outage_scope is 'event' or 'winter'"
    tdf = D[f"Temperature_{scenario}"].set_index("timestamp")
    tdf.index = pd.to_datetime(tdf.index)
    tdf = tdf.reindex(X.ts)                                               # nan outside the months of the workbook
    temp = tdf[X.zones].values.T.astype(float)
    in_event = tdf["in_event"].fillna(0).values.astype(bool)
    active = in_event if scope == "event" else ~np.isnan(temp[0])

    inc = D["Increment"].sort_values("temperature_degC")                  # percent, by temperature
    tmap = D["TypeMap"].set_index("unit_type").for_column
    G, T = len(X.gen), len(X.ts)
    derate = np.zeros((G, T))
    tg = temp[X.gen_zone]                                                 # (G, T) temperature at the zone of each generator
    for col in tmap.unique():
        g = np.where(X.gen.unit_type.map(tmap).values == col)[0]
        if len(g):
            # np.interp holds the end values outside the table: below -15 deg C the -15 deg C value is used
            derate[g] = np.interp(np.nan_to_num(tg[g], nan=99.0), inc.temperature_degC.values, inc[col].values) / 100.0
    derate = np.clip(derate * float(cfg["cold_outage_scale"]), 0.0, 1.0) * active[None, :]
    lost = np.zeros((len(X.zones), T))
    np.add.at(lost, X.gen_zone, derate * X.pmax)
    return OutageInputs(scope=scope, temp=temp, active=active, derate=derate, lost_mw=lost)
