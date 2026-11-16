"""
Step 4: extra checks with the 1 min file (NQ_1min.txt).

Part A - PROXY CHECK. Same research days, but 1 min bars instead of 4-tick
         range bars. If config results are very similar, the 1 min file is
         a good stand-in for the range bars.
Part B - EARLIER PERIOD (out of sample). All 1 min days BEFORE the range bar
         file starts (Jan 2024 -> Mar 2025). The grid never saw these days.
         Question: do the configs that ranked well in research still do
         well here? If the research ranking is only luck, the top configs
         will look like average configs here.

The hold-out period (after the research end) is NOT used here.

Outputs in results/:
    check1min_summary.txt     main numbers
    check1min_baseline.csv    original idea, research vs earlier period
    check1min_top.csv         top 300 research configs with their earlier-period results
    check1min_filters.csv     single filter effects, research vs earlier period

Run:  python scripts/step04_check_1min.py
"""
import json
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.pipeline import MarketData
from pre_open.execution.exits import build_exit_grid
from pre_open.analysis.grid import run_full_grid
from pre_open.features.filters import FILTER_NAMES

LOW_MIN_TRADES = 15
KEY = ["tf", "exit_id", "filter_set_id"]


def spearman(a, b):
    ra = pd.Series(a).rank().values
    rb = pd.Series(b).rank().values
    return float(np.corrcoef(ra, rb)[0, 1])


def filter_effects(grid, filter_sets):
    """Median change of mean R when a single filter is added (same candle size and exit)."""
    base = grid[grid["filter_set_id"] == 0][["tf", "exit_id", "mean_r"]].rename(columns={"mean_r": "base_r"})
    singles = grid[(grid["filter_set_id"] >= 1) & (grid["filter_set_id"] <= len(FILTER_NAMES))]
    singles = singles.merge(base, on=["tf", "exit_id"]).merge(filter_sets, on="filter_set_id")
    singles["diff"] = singles["mean_r"] - singles["base_r"]
    out = singles.groupby("filters").agg(median_diff_r=("diff", "median"),
                                         share_exits_better=("diff", lambda x: float((x > 0).mean())),
                                         median_trades=("trades", "median"))
    return out


def main():
    lines = []

    def say(text):
        print(text)
        lines.append(text)

    with open(os.path.join(config.RESULTS_DIR, "split.json")) as f:
        split = json.load(f)
    research_start = pd.Timestamp(split["research_start"])
    research_end = pd.Timestamp(split["research_end"])
    min_trades = split["min_trades"]

    exits = build_exit_grid()
    exit_table = pd.read_csv(os.path.join(config.RESULTS_DIR, "exits.csv"))
    filter_sets = pd.read_csv(os.path.join(config.RESULTS_DIR, "filter_sets.csv"))
    research = pd.read_parquet(os.path.join(config.RESULTS_DIR, "grid_all.parquet"))

    market = MarketData(data_file=config.DATA_FILE_1MIN, cache_file=config.CACHE_FILE_1MIN)
    days = market.trading_days()
    proxy_days = days[(days >= research_start) & (days <= research_end)]
    early_days = days[days < research_start]
    say("1 min file: " + str(days[0].date()) + " -> " + str(days[-1].date()))
    say("Proxy period (= research):  " + str(proxy_days[0].date()) + " -> " + str(proxy_days[-1].date())
        + " (" + str(len(proxy_days)) + " days)")
    say("Earlier period (unseen):    " + str(early_days[0].date()) + " -> " + str(early_days[-1].date())
        + " (" + str(len(early_days)) + " days)")

    # ------------------------------------------------------------ Part A: proxy check
    say("")
    say("PART A - proxy check (1 min bars vs range bars, same days)")
    proxy, _ = run_full_grid(market, proxy_days, exits, config.TIMEFRAMES_MIN, LOW_MIN_TRADES, progress=False)
    both = research.merge(proxy, on=KEY, suffixes=("_range", "_1min"))
    both = both[(both["trades_range"] >= min_trades) & (both["trades_1min"] >= min_trades)]
    say("  configs compared: " + str(len(both)))
    say("  correlation of mean R  : " + str(round(float(np.corrcoef(both["mean_r_range"], both["mean_r_1min"])[0, 1]), 3)))
    say("  correlation of t-stat  : " + str(round(float(np.corrcoef(both["t_stat_range"], both["t_stat_1min"])[0, 1]), 3)))
    by_stop = both.merge(exit_table[["exit_id", "stop"]], on="exit_id").groupby("stop").apply(
        lambda g: np.corrcoef(g["mean_r_range"], g["mean_r_1min"])[0, 1], include_groups=False)
    say("  correlation of mean R by stop type: " + ", ".join(k + "=" + str(round(v, 2)) for k, v in by_stop.items()))

    # ------------------------------------------------------------ Part B: earlier period
    say("")
    say("PART B - earlier period, never seen by the grid")
    early, _ = run_full_grid(market, early_days, exits, config.TIMEFRAMES_MIN, LOW_MIN_TRADES, progress=False)
    merged = research.merge(early, on=KEY, suffixes=("_research", "_early"))
    merged = merged[merged["trades_research"] >= min_trades]
    say("  configs with results in both periods: " + str(len(merged)))
    say("  rank correlation research t vs earlier t (all configs): "
        + str(round(spearman(merged["t_stat_research"], merged["t_stat_early"]), 3)))

    ranked = merged.sort_values("t_stat_research", ascending=False)
    say("  all configs      : median earlier t = " + str(round(float(ranked["t_stat_early"].median()), 2))
        + ", share with earlier mean R > 0 = " + str(round(float((ranked["mean_r_early"] > 0).mean()), 2)))
    for n in [10, 100, 1000, 10000]:
        top = ranked.head(n)
        say("  research top " + str(n).rjust(5) + ": median earlier t = " + str(round(float(top["t_stat_early"].median()), 2))
            + ", share with earlier mean R > 0 = " + str(round(float((top["mean_r_early"] > 0).mean()), 2))
            + ", median research t = " + str(round(float(top["t_stat_research"].median()), 2)))

    # Original idea for every candle size
    original_id = int(exit_table.loc[exit_table["exit_name"] == "sl_box|tp3.0R|fixed|flat15:55", "exit_id"].iloc[0])
    base = merged[(merged["exit_id"] == original_id) & (merged["filter_set_id"] == 0)]
    base = base[["tf", "trades_research", "mean_r_research", "t_stat_research",
                 "trades_early", "mean_r_early", "t_stat_early"]].sort_values("tf")
    base.to_csv(os.path.join(config.RESULTS_DIR, "check1min_baseline.csv"), index=False, float_format="%.4f")
    say("")
    say("  Original idea (box stop, 3R, no filter):")
    for line in base.to_string(index=False).split("\n"):
        say("    " + line)

    # No filter, every exit: does the exit ranking hold?
    nf = merged[merged["filter_set_id"] == 0]
    say("")
    say("  No filter, all exits x candle sizes: rank correlation research vs earlier = "
        + str(round(spearman(nf["mean_r_research"], nf["mean_r_early"]), 3))
        + ", share positive earlier = " + str(round(float((nf["mean_r_early"] > 0).mean()), 2)))

    # Filters
    eff_research = filter_effects(research, filter_sets)
    eff_early = filter_effects(early, filter_sets)
    eff = eff_research.join(eff_early, lsuffix="_research", rsuffix="_early").sort_values(
        "median_diff_r_research", ascending=False)
    eff.to_csv(os.path.join(config.RESULTS_DIR, "check1min_filters.csv"), float_format="%.4f")
    say("")
    say("  Single filter effect (median change of mean R vs no filter), rank correlation research vs earlier = "
        + str(round(spearman(eff["median_diff_r_research"], eff["median_diff_r_early"]), 3)))

    top_out = ranked.head(300).merge(exit_table[["exit_id", "exit_name"]], on="exit_id").merge(
        filter_sets[["filter_set_id", "filters"]], on="filter_set_id")
    cols = ["tf", "filters", "exit_name", "trades_research", "mean_r_research", "t_stat_research",
            "trades_early", "mean_r_early", "t_stat_early", "profit_factor_early"]
    top_out[cols].to_csv(os.path.join(config.RESULTS_DIR, "check1min_top.csv"), index=False, float_format="%.4f")

    early.to_parquet(os.path.join(config.RESULTS_DIR, "grid_early_1min.parquet"), index=False)
    with open(os.path.join(config.RESULTS_DIR, "check1min_summary.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
