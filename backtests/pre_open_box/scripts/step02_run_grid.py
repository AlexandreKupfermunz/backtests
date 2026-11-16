"""
Step 2: run the full grid on the RESEARCH part of the data only.
The hold-out part (last HOLDOUT_FRACTION of days) is never loaded here.

Grid = candle sizes x exit models x filter combinations (none, singles, pairs).

Outputs in results/:
    split.json            research / hold-out dates
    exits.csv             list of exit models (exit_id -> description)
    filter_sets.csv       list of filter combinations
    grid_all.parquet      every config with enough trades
    grid_top.csv          best 2000 configs by t-stat
    baseline.csv          the original idea for every candle size
    exits_no_filter.csv   every exit model without filter
    single_filters.csv    effect of each single filter (5 min, original exit)
    sim_tf<N>.npz         per-day trade results (used by steps 3 and 4)

Run:  python scripts/step02_run_grid.py
"""
import json
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.pipeline import MarketData
from pre_open.execution.exits import build_exit_grid, ExitConfig
from pre_open.features.filters import FILTERS, FILTER_NAMES
from pre_open.analysis.grid import build_filter_sets, run_full_grid

ORIGINAL_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "15:55")


def describe_exits(exits):
    rows = []
    for i, cfg in enumerate(exits):
        rows.append({"exit_id": i, "exit_name": cfg.name, "stop": cfg.stop_label, "take_profit": cfg.tp_label,
                     "trail": cfg.trail_label, "flat_time": cfg.flat_time})
    return pd.DataFrame(rows)


def main():
    start_clock = time.time()
    os.makedirs(config.RESULTS_DIR, exist_ok=True)

    market = MarketData()
    research_days, holdout_days = market.split_days(config.HOLDOUT_FRACTION)
    min_trades = max(config.MIN_TRADES, int(0.1 * len(research_days)))
    split = {
        "research_start": str(research_days[0].date()),
        "research_end": str(research_days[-1].date()),
        "research_days": int(len(research_days)),
        "holdout_start": str(holdout_days[0].date()) if len(holdout_days) > 0 else None,
        "holdout_end": str(holdout_days[-1].date()) if len(holdout_days) > 0 else None,
        "holdout_days": int(len(holdout_days)),
        "min_trades": int(min_trades),
    }
    with open(os.path.join(config.RESULTS_DIR, "split.json"), "w") as f:
        json.dump(split, f, indent=2)
    print("Research:", split["research_start"], "->", split["research_end"], "(" + str(len(research_days)) + " days)")
    print("Hold-out (not used):", split["holdout_start"], "->", split["holdout_end"])

    exits = build_exit_grid()
    exit_table = describe_exits(exits)
    exit_table.to_csv(os.path.join(config.RESULTS_DIR, "exits.csv"), index=False)
    original_exit_id = int(exit_table.index[exit_table["exit_name"] == ORIGINAL_EXIT.name][0])

    first, second, set_names = build_filter_sets()
    set_table = pd.DataFrame({"filter_set_id": np.arange(len(set_names)), "filters": set_names,
                              "n_filters": (first >= 0).astype(int) + (second >= 0).astype(int)})
    set_table.to_csv(os.path.join(config.RESULTS_DIR, "filter_sets.csv"), index=False)
    print(str(len(exits)) + " exit models x " + str(len(set_names)) + " filter sets x "
          + str(len(config.TIMEFRAMES_MIN)) + " candle sizes = "
          + str(len(exits) * len(set_names) * len(config.TIMEFRAMES_MIN)) + " configs")

    results, per_tf = run_full_grid(market, research_days, exits, config.TIMEFRAMES_MIN, min_trades)
    for tf, item in per_tf.items():
        cands = item["cands"]
        sim = item["sim"]
        np.savez_compressed(os.path.join(config.RESULTS_DIR, "sim_tf" + str(tf) + ".npz"),
                            days=research_days.values.astype("datetime64[ns]"),
                            r_actual=sim.r_actual, r_mirror=sim.r_mirror, pts_actual=sim.pts_actual,
                            reason=sim.reason, exit_bar=sim.exit_bar, risk=sim.risk,
                            states=cands.states.values, direction=cands.direction,
                            has_trade=cands.has_trade, entry_bar=cands.entry_bar)

    results.to_parquet(os.path.join(config.RESULTS_DIR, "grid_all.parquet"), index=False)

    named = results.merge(exit_table[["exit_id", "exit_name"]], on="exit_id").merge(
        set_table[["filter_set_id", "filters"]], on="filter_set_id")
    columns = ["tf", "filters", "exit_name", "trades", "win_rate", "mean_r", "t_stat", "profit_factor",
               "total_r", "mean_pts", "total_pts", "sharpe", "exit_id", "filter_set_id"]
    named = named[columns]

    top = named.sort_values("t_stat", ascending=False).head(2000)
    top.to_csv(os.path.join(config.RESULTS_DIR, "grid_top.csv"), index=False, float_format="%.4f")

    no_filter = named[named["filter_set_id"] == 0]
    baseline = no_filter[no_filter["exit_id"] == original_exit_id].sort_values("tf")
    baseline.to_csv(os.path.join(config.RESULTS_DIR, "baseline.csv"), index=False, float_format="%.4f")
    no_filter.sort_values("t_stat", ascending=False).to_csv(
        os.path.join(config.RESULTS_DIR, "exits_no_filter.csv"), index=False, float_format="%.4f")

    singles = named[(named["tf"] == 5) & (named["exit_id"] == original_exit_id)]
    singles = singles[singles["filter_set_id"] <= len(FILTER_NAMES)]
    descriptions = {f.name: f.description for f in FILTERS}
    singles = singles.assign(description=singles["filters"].map(descriptions))
    singles.sort_values("t_stat", ascending=False).to_csv(
        os.path.join(config.RESULTS_DIR, "single_filters.csv"), index=False, float_format="%.4f")

    print("")
    print("Original idea (box stop, 3R target, no filter):")
    print(baseline[["tf", "trades", "win_rate", "mean_r", "t_stat", "profit_factor", "total_r"]].to_string(index=False))
    print("")
    print("Top 15 configs by t-stat (research data only):")
    print(top.head(15)[["tf", "filters", "exit_name", "trades", "mean_r", "t_stat", "profit_factor"]].to_string(index=False))
    print("")
    print("Configs ranked:", len(results), " total time:", round(time.time() - start_clock, 1), "s")


if __name__ == "__main__":
    main()
