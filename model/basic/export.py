"""
export.py -- write the solution of a run in one standard format, for the figures and for analysis.

Called at the end of the report of every model (deterministic, stochastic and all extensions), so each result folder
gets the same files in <run>/data/, whatever model produced it:

    investment.csv           decision variables of the first stage, by zone: built, power, energy, duration, existing storage
    dispatch_<S>.csv.gz      NYCA, every hour of scenario S: demand, unserved, generation by source, storage charge /
                             discharge / state of charge (battery and pumped storage separately), curtailment,
                             the winter fuel limit (caps and the output that counts against them)
    zones_<S>.csv.gz         every hour and zone: demand, unserved, thermal output, renewables used and curtailed,
                             battery and pumped-storage charge / discharge / state of charge, net import
    kpi.csv                  one row per scenario and one for the expectation: the numbers worth comparing
    kpi.json                 the same, plus the totals of the run
    variables_<S>.npz        EVERY decision variable of scenario S exactly as solved, as arrays (numpy.load); the first-stage
                             variables are in variables_first_stage.npz. Names and shapes: sheet "variables" of the workbook
and in the run folder itself
    decision_variables.xlsx  the decision variables in readable form: first stage by zone, numbers per scenario, yearly
                             totals of the operating variables by zone / generator / line, and the list of all variables

model/plot_results.py reads these files. Old result folders without <run>/data/ still work: the figures then fall back
to the files the models wrote before (zone_hourly, gen_hourly).
"""
import json
import os

import numpy as np
import pandas as pd

FUEL_SOURCE = {"NUC": "nuclear", "GAS": "gas", "DUAL": "gas", "OIL": "oil"}       # everything else: "other"


def _thermal_by_source(X, p, po):
    """{source: (T,) MW} and (Z, T) thermal output by zone."""
    gd = np.where(X.dual)[0]
    cls = X.gen.fuel_class.map(FUEL_SOURCE).fillna("other").values
    out = {k: p[cls == k].sum(0) for k in ("nuclear", "gas", "oil", "other")}
    out["oil"] = out["oil"] + po.sum(0)                                   # oil output of the dual-fuel units
    Z = len(X.zones)
    byz = np.zeros((Z, p.shape[1]))
    np.add.at(byz, X.gen_zone, p)
    if len(gd):
        np.add.at(byz, X.gen_zone[gd], po)
    return out, byz


def scenario_frames(X, sol, s):
    """(dispatch frame, zones frame) of scenario s. sol has the keys '<var>|<s>'."""
    g = lambda k: sol[f"{k}|{s}"]                                         # noqa: E731
    Zn = X.zones; T = len(X.ts); zp = np.where(X.ps_p > 0)[0]
    p, po, w, shed, f, ch, dis, e = g("p"), g("po"), g("w"), g("shed"), g("f"), g("ch"), g("dis"), g("e")
    uf = sol[f"uf|{s}"] if f"uf|{s}" in sol else np.zeros_like(shed)      # flexible large load reduced (large-load model)
    src, th_z = _thermal_by_source(X, p, po)
    ps_dis = np.zeros((len(Zn), T)); ps_ch = np.zeros((len(Zn), T)); ps_soc = np.zeros((len(Zn), T))
    if len(zp):
        ps_dis[zp] = g("disp"); ps_ch[zp] = g("chp"); ps_soc[zp] = g("ep")
    B = np.zeros((len(Zn), len(X.lines))); B[X.line_to, np.arange(len(X.lines))] += 1; B[X.line_from, np.arange(len(X.lines))] -= 1
    imp = B @ f

    d = pd.DataFrame({"timestamp": X.ts})
    d["demand"] = X.demand.sum(0); d["unserved"] = shed.sum(0); d["flexible_reduced"] = uf.sum(0)
    for k in ("nuclear", "gas", "oil", "other"):
        d[k] = src[k]
    d["renewables"] = w.sum(0); d["curtailed"] = (X.re_avail - w).sum(0)
    d["battery_discharge"] = dis.sum(0); d["battery_charge"] = ch.sum(0); d["battery_soc"] = e.sum(0)
    d["pumped_discharge"] = ps_dis.sum(0); d["pumped_charge"] = ps_ch.sum(0); d["pumped_soc"] = ps_soc.sum(0)
    gd = np.where(X.dual)[0]
    lim = np.zeros(T, int); gcap = np.full(T, np.nan); tcap = np.full(T, np.nan)
    if len(X.fuel_hours):
        lim[X.fuel_hours] = 1; gcap[X.fuel_hours] = X.fuel_gas_cap; tcap[X.fuel_hours] = X.fuel_total_cap
    d["fuel_limit"] = lim; d["gas_cap"] = gcap; d["fuel_cap"] = tcap
    d["gas_output_fuel_zones"] = X.fuel_gas_gen @ p
    d["fuel_output_fuel_zones"] = X.fuel_gas_gen @ p + X.fuel_oil_gen @ p + (X.fuel_gas_gen[gd] @ po if len(gd) else 0.0)
    d["thermal_capability"] = X.pmax.sum(0)

    z = {"timestamp": X.ts}
    for k, zn in enumerate(Zn):
        z[f"{zn}_demand"] = X.demand[k]; z[f"{zn}_unserved"] = shed[k]; z[f"{zn}_flexible_reduced"] = uf[k]
        z[f"{zn}_thermal"] = th_z[k]; z[f"{zn}_renewables"] = w[k]; z[f"{zn}_curtailed"] = X.re_avail[k] - w[k]
        z[f"{zn}_battery_discharge"] = dis[k]; z[f"{zn}_battery_charge"] = ch[k]; z[f"{zn}_battery_soc"] = e[k]
        z[f"{zn}_pumped_discharge"] = ps_dis[k]; z[f"{zn}_pumped_charge"] = ps_ch[k]; z[f"{zn}_net_import"] = imp[k]
    return d, pd.DataFrame(z)


def scenario_kpi(X, sol, s, prob, d):
    """Numbers of one scenario, per year (energy in GWh unless the name says MWh)."""
    hs = X.hours_scale; gd = np.where(X.dual)[0]
    p, po = sol[f"p|{s}"], sol[f"po|{s}"]
    xE = float(sol["xE"].sum()) + float(X.bat_e0.sum()); xP = float(sol["xP"].sum()) + float(X.bat_p0.sum())
    sim = int((np.minimum(sol[f"ch|{s}"], sol[f"dis|{s}"]) > 1e-3).sum())
    winter = np.isin(X.ts.month, (12, 1, 2))
    fl = d.fuel_limit.values.astype(bool)
    k = dict(scenario=s, probability=prob, hours=len(d),
             generation_cost_musd=float(X.cost @ p.sum(1) + X.cost_oil[gd] @ po.sum(1)) * hs / 1e6,
             unserved_cost_musd=float(X.voll * d.unserved.sum()) * hs / 1e6,
             demand_gwh=d.demand.sum() * hs / 1e3, peak_demand_mw=float(d.demand.max()),
             winter_peak_demand_mw=float(d.demand[winter].max()) if winter.any() else np.nan,
             unserved_mwh=d.unserved.sum() * hs, unserved_hours=int((d.unserved > 1e-3).sum()), peak_unserved_mw=float(d.unserved.max()),
             flexible_reduced_mwh=d.flexible_reduced.sum() * hs, flexible_reduced_hours=int((d.flexible_reduced > 1e-3).sum()),
             nuclear_gwh=d.nuclear.sum() * hs / 1e3, gas_gwh=d.gas.sum() * hs / 1e3, oil_gwh=d.oil.sum() * hs / 1e3,
             other_gwh=d.other.sum() * hs / 1e3, renewables_gwh=d.renewables.sum() * hs / 1e3, curtailed_gwh=d.curtailed.sum() * hs / 1e3,
             battery_discharge_gwh=d.battery_discharge.sum() * hs / 1e3, battery_charge_gwh=d.battery_charge.sum() * hs / 1e3,
             battery_discharge_hours=int((d.battery_discharge > 1.0).sum()), battery_peak_discharge_mw=float(d.battery_discharge.max()),
             battery_full_cycles=float(d.battery_discharge.sum() * hs / xE) if xE > 0 else 0.0,
             battery_hours_at_full_power=int((d.battery_discharge > 0.99 * xP).sum()) if xP > 0 else 0,
             battery_max_soc_share=float(d.battery_soc.max() / xE) if xE > 0 else 0.0,
             pumped_discharge_gwh=d.pumped_discharge.sum() * hs / 1e3,
             simultaneous_charge_discharge_hours=sim,
             fuel_limit_hours=int(fl.sum()), gas_cap_binding_hours=int((d.gas_output_fuel_zones[fl] > d.gas_cap[fl] - 1.0).sum()),
             fuel_cap_binding_hours=int((d.fuel_output_fuel_zones[fl] > d.fuel_cap[fl] - 1.0).sum()),
             min_thermal_capability_mw=float(d.thermal_capability.min()))
    return k


VAR_DOC = {   # name: (indexed by, unit, meaning). Variables not listed here are still saved and listed as "see the model file".
    "v": ("zone", "0/1", "new storage is built in the zone"), "xP": ("zone", "MW", "new storage power"), "xE": ("zone", "MWh", "new storage energy"),
    "p": ("generator x hour", "MW", "output on the primary fuel"), "po": ("dual-fuel generator x hour", "MW", "output on oil"),
    "w": ("zone x hour", "MW", "renewables used (available minus curtailed)"), "shed": ("zone x hour", "MW", "unserved demand (incl. flexible load reduced)"),
    "uf": ("zone x hour", "MW", "flexible large load reduced (part of shed)"), "f": ("line x hour", "MW", "flow from -> to"),
    "ch": ("zone x hour", "MW", "battery charging (existing + new)"), "dis": ("zone x hour", "MW", "battery discharging"), "e": ("zone x hour", "MWh", "battery state of charge"),
    "chp": ("pumped-storage zone x hour", "MW", "pumping"), "disp": ("pumped-storage zone x hour", "MW", "pumped-storage generation"),
    "ep": ("pumped-storage zone x hour", "MWh", "pumped-storage state of charge"),
    "rgo": ("generator x hour", "MW", "reserve from online generators"), "roc": ("generator x hour", "MW", "reserve from offline quick-start generators"),
    "rs": ("zone x hour", "MW", "reserve from batteries"), "rh": ("pumped-storage zone x hour", "MW", "reserve from pumped storage"),
    "sh": ("reserve area x price step x hour", "MW", "reserve shortage"),
}


def write_variables(Xs, scen, sol, out):
    """All decision variables as arrays: variables_first_stage.npz and variables_<S>.npz. Returns the table that lists them."""
    first = {k: np.asarray(v) for k, v in sol.items() if "|" not in k and isinstance(v, np.ndarray)}
    np.savez_compressed(os.path.join(out, "variables_first_stage.npz"), **first)
    rows = [dict(variable=k, stage="first", file="data/variables_first_stage.npz", shape=str(v.shape), indexed_by=VAR_DOC.get(k, ("see the model file",) * 3)[0],
                 unit=VAR_DOC.get(k, ("",) * 3)[1], meaning=VAR_DOC.get(k, ("", "", "see the model file"))[2]) for k, v in first.items()]
    seen = set()
    for s, _, _ in scen:
        arr = {k.split("|")[0]: np.asarray(v, dtype=np.float32) for k, v in sol.items() if k.endswith(f"|{s}") and isinstance(v, np.ndarray)}
        np.savez_compressed(os.path.join(out, f"variables_{s}.npz"), **arr)
        for k, v in arr.items():
            if k not in seen:
                seen.add(k); d = VAR_DOC.get(k, ("see the model file", "", "see the model file"))
                rows.append(dict(variable=k, stage="second (one array per scenario)", file="data/variables_<S>.npz", shape=str(v.shape), indexed_by=d[0], unit=d[1], meaning=d[2]))
    return pd.DataFrame(rows)


def write_workbook(Xs, scen, sol, inv, kpi, var_table, out_dir):
    """<run>/decision_variables.xlsx (and the same sheets as csv in data/)."""
    X0 = Xs[scen[0][0]]; Zn = X0.zones
    zrows, grows, lrows = [], [], []
    for s, _, prob in scen:
        X = Xs[s]; hs = X.hours_scale; g = lambda k: sol[f"{k}|{s}"]                # noqa: E731
        zp = np.where(X.ps_p > 0)[0]; gd = np.where(X.dual)[0]
        uf = sol[f"uf|{s}"] if f"uf|{s}" in sol else np.zeros_like(g("shed"))
        rs = sol[f"rs|{s}"] if f"rs|{s}" in sol else None
        psd = np.zeros_like(g("ch")); psc = np.zeros_like(g("ch"))
        if len(zp):
            psd[zp] = g("disp"); psc[zp] = g("chp")
        for k, z in enumerate(Zn):
            r = dict(scenario=s, probability=prob, zone=z, new_power_mw=float(sol["xP"][k]), new_energy_mwh=float(sol["xE"][k]),
                     demand_gwh=X.demand[k].sum() * hs / 1e3, unserved_mwh=g("shed")[k].sum() * hs, unserved_hours=int((g("shed")[k] > 1e-3).sum()),
                     unserved_max_mw=float(g("shed")[k].max()), flexible_reduced_mwh=uf[k].sum() * hs,
                     thermal_gwh=(g("p")[X.gen_zone == k].sum() + (g("po")[X.gen_zone[gd] == k].sum() if len(gd) else 0.0)) * hs / 1e3,
                     renewables_used_gwh=g("w")[k].sum() * hs / 1e3, renewables_curtailed_gwh=(X.re_avail[k] - g("w")[k]).sum() * hs / 1e3,
                     battery_charge_gwh=g("ch")[k].sum() * hs / 1e3, battery_discharge_gwh=g("dis")[k].sum() * hs / 1e3,
                     battery_max_discharge_mw=float(g("dis")[k].max()), battery_max_soc_mwh=float(g("e")[k].max()),
                     pumped_charge_gwh=psc[k].sum() * hs / 1e3, pumped_discharge_gwh=psd[k].sum() * hs / 1e3)
            if rs is not None:
                r["battery_reserve_mean_mw"] = float(rs[k].mean())
            zrows.append(r)
        po_full = np.zeros_like(g("p"))
        if len(gd):
            po_full[gd] = g("po")
        cap = X.pmax.sum(1)
        for i, gid in enumerate(X.gen.gen_id.values):
            grows.append(dict(scenario=s, gen_id=gid, zone=Zn[X.gen_zone[i]], fuel_class=X.gen.fuel_class.values[i], max_capability_mw=float(X.pmax[i].max()),
                              primary_gwh=g("p")[i].sum() * hs / 1e3, oil_gwh=po_full[i].sum() * hs / 1e3,
                              capacity_factor=float((g("p")[i].sum() + po_full[i].sum()) / cap[i]) if cap[i] > 0 else 0.0,
                              max_output_mw=float((g("p")[i] + po_full[i]).max())))
        f = g("f")
        ids = X.lines.iloc[:, 0].values
        for i in range(len(X.lines)):
            lrows.append(dict(scenario=s, line=ids[i], from_zone=Zn[X.line_from[i]], to_zone=Zn[X.line_to[i]],
                              forward_gwh=np.maximum(f[i], 0).sum() * hs / 1e3, reverse_gwh=np.maximum(-f[i], 0).sum() * hs / 1e3,
                              max_forward_mw=float(f[i].max()), max_reverse_mw=float(-f[i].min()),
                              hours_at_limit=int(((f[i] > X.f_fwd[i] - 1.0) | (f[i] < -X.f_rev[i] + 1.0)).sum())))
    sheets = {"first_stage": inv, "scenarios_kpi": kpi.round(4), "zones_by_scenario": pd.DataFrame(zrows).round(3),
              "generators_by_scenario": pd.DataFrame(grows).round(3), "lines_by_scenario": pd.DataFrame(lrows).round(3), "variables": var_table}
    readme = pd.DataFrame({"sheet": ["first_stage", "scenarios_kpi", "zones_by_scenario", "generators_by_scenario", "lines_by_scenario", "variables", "", "hourly values"],
                           "content": ["investment decision by zone: built, power, energy, duration, cost",
                                       "numbers per scenario and in expectation (per year)",
                                       "operating variables by zone and scenario, summed over the year (energy) or their maximum",
                                       "output of every generator by scenario", "flow on every line by scenario",
                                       "every decision variable of the model: name, shape, unit, and the file that holds its hourly values", "",
                                       "data/dispatch_<S>.csv.gz (NYCA), data/zones_<S>.csv.gz (by zone), data/variables_<S>.npz (every variable, numpy.load)"]})
    for name, df in sheets.items():
        df.to_csv(os.path.join(out_dir, "data", f"dv_{name}.csv"), index=False)
    with pd.ExcelWriter(os.path.join(out_dir, "decision_variables.xlsx")) as xw:
        readme.to_excel(xw, sheet_name="README", index=False)
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
    return os.path.join(out_dir, "decision_variables.xlsx")


def export_run(Xs, scen, sol, cfg, out_dir, objective=None):
    """Write <out_dir>/data/. Xs = {scenario: ModelInputs}, scen = [(id, label, probability)], sol with keys '<var>|<id>'."""
    out = os.path.join(out_dir, "data"); os.makedirs(out, exist_ok=True)
    X0 = Xs[scen[0][0]]; Zn = X0.zones
    xP, xE, v = sol["xP"], sol["xE"], np.round(sol["v"])
    inv = pd.DataFrame(dict(zone=Zn, built=v.astype(int), power_mw=np.round(xP, 2), energy_mwh=np.round(xE, 2),
                            duration_h=np.round(np.divide(xE, xP, out=np.zeros_like(xE), where=xP > 1e-6), 3),
                            existing_battery_mw=X0.bat_p0, existing_battery_mwh=X0.bat_e0,
                            existing_pumped_mw=X0.ps_p, existing_pumped_mwh=X0.ps_e,
                            investment_cost_musd=np.round((X0.c_fix * v + X0.c_p * xP + X0.c_e * xE) / 1e6, 4)))
    inv.to_csv(os.path.join(out, "investment.csv"), index=False)
    rows = []
    for s, _, prob in scen:
        d, z = scenario_frames(Xs[s], sol, s)
        rows.append(scenario_kpi(Xs[s], sol, s, prob, d))
        for df, name in ((d, "dispatch"), (z, "zones")):
            num = df.columns[1:]; df[num] = df[num].round(2)
            df.to_csv(os.path.join(out, f"{name}_{s}.csv.gz"), index=False)
    kpi = pd.DataFrame(rows)
    num = [c for c in kpi.columns if c not in ("scenario",)]
    exp = {c: float((kpi.probability * kpi[c]).sum()) for c in num if c not in ("probability", "hours")}
    exp.update(scenario="expected", probability=float(kpi.probability.sum()), hours=int(kpi.hours.iloc[0]))
    for c in ("peak_demand_mw", "winter_peak_demand_mw", "peak_unserved_mw", "battery_peak_discharge_mw"):   # a maximum, not a mean
        exp[c] = float(kpi[c].max())
    exp["min_thermal_capability_mw"] = float(kpi.min_thermal_capability_mw.min())
    kpi = pd.concat([kpi, pd.DataFrame([exp])], ignore_index=True)
    kpi.round(4).to_csv(os.path.join(out, "kpi.csv"), index=False)
    total = dict(new_power_mw=float(xP.sum()), new_energy_mwh=float(xE.sum()), zones_built=int(v.sum()),
                 investment_cost_musd=float(inv.investment_cost_musd.sum()), objective_usd=objective,
                 horizon_hours=int(len(X0.ts)), hours_scale=float(X0.hours_scale), voll_usd_per_mwh=float(X0.voll),
                 scenarios=[dict(scenario=s, label=lab, probability=p) for s, lab, p in scen])
    with open(os.path.join(out, "kpi.json"), "w") as fh:
        json.dump(dict(run=total, scenarios=kpi.round(4).to_dict("records")), fh, indent=1, default=str)
    write_workbook(Xs, scen, sol, inv, kpi, write_variables(Xs, scen, sol, out), out_dir)
    return out
