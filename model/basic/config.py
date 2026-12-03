"""
config.py -- run settings for the planning models. Copy DEFAULTS and change what you need:

    from model.basic.config import DEFAULTS
    cfg = dict(DEFAULTS, scenario="S3", n_max_sites=4)

Values marked [A] are assumptions to be agreed by the team; [D] values are read from the data set.
"""

DEFAULTS = dict(
    # ---- data ---------------------------------------------------------------------------------------------
    data_dir="data_v4",                # model inputs only (built from data_v3 by scripts/build_data_v4.py)
    scenario="S1",                     # S1..S4 (DemData Scenarios); S1 = baseline. Deterministic model only
    re_sheet="RE_2030",                # REData sheet: RE_2030 (base case) or RE_2030_CLCPA (CLCPA capacities of Ahmadi et al. 2025)
    # optional horizon for quick tests: None = full year; else (start, n_days), e.g. ("2030-01-20", 14).
    # Operating cost of a partial horizon is scaled to a year (x 8760 / hours) so it stays comparable with
    # the annualised investment cost; storage SOC is cyclic over the horizon.
    horizon=None,

    # ---- seasons ------------------------------------------------------------------------------------------
    winter_capability_months=(11, 12, 1, 2, 3, 4),   # NYISO winter capability period: pmax_winter, winter line limits
    fuel_constraint_months=(12, 1, 2),               # months where the winter fuel availability limit applies

    # ---- storage investment (first stage) -----------------------------------------------------------------
    site_fixed_cost_usd_per_yr=0.0,    # C^fix_z, annualised cost of opening a site, same for all zones [A] TODO
    site_fixed_cost_by_zone=None,      # optional dict {zone: $/yr} overriding the value above [A]
    x_min_mw=50.0,                     # minimum size of a new installation [A]
    x_max_by_zone=None,                # None = no limit on new storage per zone; dict {zone: MW} limits the listed zones [A]
    n_max_sites=None,                  # maximum number of zones with new storage; None = no limit
    # policy goal on NEW storage power (existing and committed storage do not count) [D]
    goal_statewide_mw="data",          # "data" = ESSData Goals NYCA row (3,000 MW new bulk storage); a number overrides; None = off
    goal_zonal_mw=None,                # no zonal goals by default; dict {zone: MW of new storage} for sensitivity runs
    exclude_zones=(),                  # zones where new storage is not allowed (counterfactual runs)
    no_new_storage=False,              # True = baseline without new storage (goals switched off)

    # ESS cost and duration: None = ESSData Parameters; a number overrides it (sensitivity runs) [A]
    ess_c_power_usd_per_mw_yr=None,    # c^P, $/MW-yr
    ess_c_energy_usd_per_mwh_yr=None,  # c^E, $/MWh-yr
    duration_min_h=None,               # tau_min, h (data: 2 h). Lower it to let the model choose the duration
    duration_max_h=None,               # tau_max, h (data: 10 h)

    # ---- storage operation ----------------------------------------------------------------------------------
    soc_init_frac=0.5,                 # SOC at the start (and, cyclic, at the end) of the horizon

    # ---- system ---------------------------------------------------------------------------------------------
    voll_usd_per_mwh=None,             # None = DemData Parameters voll_usd_per_mwh (10,000 $/MWh)
    fuel_constraint=True,              # winter fuel availability limit on gas / oil output in zones F-K
    fuel_constraint_zones=("F", "G", "H", "I", "J", "K"),

    # ---- stochastic model (model/basic/stochastic.py only) ----------------------------------------------------------
    scenarios=None,                    # None = all scenarios of DemData Scenarios; or a list, e.g. ("S1", "S4")
    probabilities=None,                # None = DemData Scenarios; or dict {scenario: probability}. Rescaled to sum to 1 [A]
    vss=False,                         # True = also compute EEV and VSS (two more solves)
    vss_scenario="S1",                 # scenario of the deterministic model whose investment is evaluated (typical winter)

    # ---- solver ---------------------------------------------------------------------------------------------
    solver="gurobi",                   # "gurobi" or "highs" (HiGHS reads the model written by gurobipy)
    mip_gap=0.005,
    time_limit_s=7200,
    threads=0,
    results_dir="results",             # git-ignored; one sub-folder per run
)
