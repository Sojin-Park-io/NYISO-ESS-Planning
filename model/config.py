"""
config.py -- run settings for the planning models. Copy DEFAULTS and change what you need:

    from model.config import DEFAULTS
    cfg = dict(DEFAULTS, scenario="S3", n_max_sites=4)

Values marked [A] are assumptions to be agreed by the team; [D] values are read from the data set.
"""

DEFAULTS = dict(
    # ---- data ---------------------------------------------------------------------------------------------
    data_dir="data_v3",
    scenario="S1",                     # S1..S4 (DemData WinterScenarios); S1 = Demand_2030 baseline
    re_sheet="RE_2030",                # REData sheet with hourly renewable availability by zone (firm_2030 build)
    # optional horizon for quick tests: None = full year; else (start, n_days), e.g. ("2030-01-20", 14).
    # Operating cost of a partial horizon is scaled to a year (x 8760 / hours) so it stays comparable with
    # the annualised investment cost; storage SOC is cyclic over the horizon.
    horizon=None,

    # ---- seasons ------------------------------------------------------------------------------------------
    winter_capability_months=(11, 12, 1, 2, 3, 4),   # NYISO winter capability period: pmax_winter, winter line limits
    fuel_constraint_months=(12, 1, 2),               # months where the winter fuel availability limit applies

    # ---- storage investment (first stage) -----------------------------------------------------------------
    ess_cost_case="Moderate",          # ESSData ESS_cost_model column: Moderate / Advanced / Conservative [D]
    site_fixed_cost_usd_per_yr=0.0,    # C^fix_z, annualised cost of opening a site, same for all zones [A] TODO
    site_fixed_cost_by_zone=None,      # optional dict {zone: $/yr} overriding the value above [A]
    x_min_mw=50.0,                     # minimum size of a new installation [A]
    x_max_rule=("queue_multiple", 2.0, 500.0),   # Xbar_z = max(mult x ESS_planned queue MW, floor) [A]
    x_max_by_zone=None,                # optional dict {zone: MW} overriding the rule [A]
    n_max_sites=None,                  # maximum number of zones with new storage; None = no limit
    tau_min_h=2.0, tau_max_h=10.0,     # duration range of the NREL ATB data [D]
    # policy goals (installed battery power incl. existing batteries; pumped storage not counted) [D]
    goal_statewide_mw=3000.0,          # NY PSL s.74 statutory 3 GW by 2030; None = off
    goal_zonal_mw={"J": 500.0, "K": 750.0},      # NYC 500 MW, LIPA 750 MW; {} = off
    exclude_zones=(),                  # zones where new storage is not allowed (counterfactual runs)
    no_new_storage=False,              # True = baseline without new storage (goals switched off)

    # ---- storage operation ----------------------------------------------------------------------------------
    soc_init_frac=0.5,                 # SOC at the start (and, cyclic, at the end) of the horizon
    ps_round_trip_eff=0.75,            # existing pumped storage [A]
    ps_duration_h=10.0,                # existing pumped storage energy = 10 h (ESSData ESS_existing assumption)

    # ---- system ---------------------------------------------------------------------------------------------
    voll_usd_per_mwh=None,             # None = GoalData value_of_lost_load (10,000 $/MWh)
    fuel_constraint=True,              # winter fuel availability limit on gas / oil output in zones F-K
    fuel_constraint_case="IRM 2027-28 PBC",      # GenData FuelAvailability case (tiers relative to the winter peak)
    fuel_constraint_zones=("F", "G", "H", "I", "J", "K"),

    # ---- solver ---------------------------------------------------------------------------------------------
    solver="gurobi",                   # "gurobi" or "highs" (HiGHS reads the model written by gurobipy)
    mip_gap=0.005,
    time_limit_s=7200,
    threads=0,
    results_dir="results",             # git-ignored; one sub-folder per run
)
