"""
config.py -- run settings for the planning models. Copy DEFAULTS and change what you need:

    from model.config import DEFAULTS
    cfg = dict(DEFAULTS, scenario="S3", n_max_sites=4)

Values marked [A] are assumptions to be agreed by the team; [D] values are read from the data set.
"""

DEFAULTS = dict(
    # ---- data ---------------------------------------------------------------------------------------------
    data_dir="data_v4",                # model inputs only (built from data_v3 by scripts/build_data_v4.py)
    scenario="S1",                     # S1..S4 (DemData Scenarios); S1 = baseline
    re_sheet="RE_2030",                # REData sheet: RE_2030 (base case) or RE_2030_CLCPA (70 % renewable build)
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
    x_max_rule=("queue_multiple", 2.0, 500.0),   # Xbar_z = max(mult x ESSData Candidate queue_mw, floor) [A]
    x_max_by_zone=None,                # optional dict {zone: MW} overriding the rule [A]
    n_max_sites=None,                  # maximum number of zones with new storage; None = no limit
    # policy goals (installed battery power incl. existing batteries; pumped storage not counted) [D]
    goal_statewide_mw="data",          # "data" = ESSData Goals NYCA row (3,000 MW); a number overrides; None = off
    goal_zonal_mw="data",              # "data" = ESSData Goals zone rows (J 500, K 750 MW); a dict overrides; {} = off
    exclude_zones=(),                  # zones where new storage is not allowed (counterfactual runs)
    no_new_storage=False,              # True = baseline without new storage (goals switched off)

    # ---- storage operation ----------------------------------------------------------------------------------
    soc_init_frac=0.5,                 # SOC at the start (and, cyclic, at the end) of the horizon

    # ---- system ---------------------------------------------------------------------------------------------
    voll_usd_per_mwh=None,             # None = DemData Parameters voll_usd_per_mwh (10,000 $/MWh)
    fuel_constraint=True,              # winter fuel availability limit on gas / oil output in zones F-K
    fuel_constraint_zones=("F", "G", "H", "I", "J", "K"),

    # ---- solver ---------------------------------------------------------------------------------------------
    solver="gurobi",                   # "gurobi" or "highs" (HiGHS reads the model written by gurobipy)
    mip_gap=0.005,
    time_limit_s=7200,
    threads=0,
    results_dir="results",             # git-ignored; one sub-folder per run
)
