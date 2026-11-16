"""
Step 7: the FINAL test on data never used before. Run it ONCE.

What it tests (frozen in results/preregistration.json by step 6):
- the original idea, both sides            (fixed config)
- the original idea, shorts only           (fixed config)
- the primary walk-forward procedure       (re-optimised every 21 days)

On which data:
- range bars, hold-out days (2025-12-12 -> 2026-03-13)              = part A
- 1 min bars, full days after the hold-out until the test file starts = part B
- NQ_4R_test.txt range bars (New York time), Aug -> Nov 2026         = part C
The walk-forward comparison runs on 1 min bars (its training only uses past days).

After a real run, results/holdout_opened.json is written. A second real run
is refused: if you change the strategy after seeing these results, the
hold-out is no longer "unseen" for the new version.

Run:  python scripts/step07_holdout_test.py --dry-run   (code check on research days only)
      python scripts/step07_holdout_test.py             (the real, one-time test)
"""
import json
import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.pipeline import MarketData
from pre_open.execution.exits import ExitConfig
from pre_open.analysis.single import run_single, summarize
from pre_open.analysis.walk_forward import (build_shortlist, find_config, simulate_shortlist, WalkForwardDesign,
                                            run_walk_forward, daily_stats)

ORIGINAL_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "15:55")
GUARD_FILE = os.path.join(config.RESULTS_DIR, "holdout_opened.json")


def full_days_only(market, days):
    """Drop the last day of the file if its data stops before 16:00 New York (partial export)."""
    if len(days) == 0:
        return days
    last_day = days[-1]
    last_bar = int(market.daily.loc[last_day, "last_bar"])
    last_time = market.bars["ts_ny"].iloc[last_bar]
    if last_time.hour < 16:
        return days[:-1]
    return days


def trade_table(trades):
    rows = []
    for side in ["both", "long", "short"]:
        if side == "both":
            t = trades
        else:
            t = trades[trades["side"] == side]
        s = summarize(t, 1)
        rows.append({"side": side, "trades": len(t),
                     "win_rate": s.get("win_rate", np.nan), "mean_r": s.get("mean_r", np.nan),
                     "t_stat": s.get("t_stat", np.nan), "profit_factor": s.get("profit_factor", np.nan),
                     "total_r": s.get("total_r", np.nan), "max_drawdown_r": s.get("max_drawdown_r", np.nan)})
    return pd.DataFrame(rows)


def main():
    dry_run = "--dry-run" in sys.argv
    if (not dry_run) and os.path.exists(GUARD_FILE):
        print("The hold-out was already opened (" + GUARD_FILE + "). Refusing to run again.")
        print("If you changed the strategy, its hold-out is no longer unseen. Delete the file only if you accept that.")
        return

    res = config.RESULTS_DIR
    with open(os.path.join(res, "preregistration.json")) as f:
        prereg = json.load(f)
    with open(os.path.join(res, "split.json")) as f:
        split = json.load(f)

    m4 = MarketData()
    m1 = MarketData(data_file=config.DATA_FILE_1MIN, cache_file=config.CACHE_FILE_1MIN)
    research_days, holdout_days = m4.split_days(config.HOLDOUT_FRACTION)
    days_1min = full_days_only(m1, m1.trading_days())

    if dry_run:
        # Code check only: research days play the role of the three parts. Means nothing for the hold-out.
        parts = [("A range bars", m4, research_days[-60:]),
                 ("B 1 min bars", m1, days_1min[(days_1min >= research_days[-100]) & (days_1min < research_days[-60])]),
                 ("C test range bars", m4, research_days[-130:-100])]
        wf_test_days = days_1min[(days_1min >= research_days[-100]) & (days_1min <= research_days[-1])]
        print("DRY RUN on research days only. These numbers mean nothing for the hold-out.")
    else:
        mt = MarketData(data_file=config.DATA_FILE_TEST, cache_file=config.CACHE_FILE_TEST,
                        data_tz=config.DATA_TIMEZONE_TEST)
        days_test = full_days_only(mt, mt.trading_days())
        part_b = days_1min[(days_1min > pd.Timestamp(prereg["fresh_1min_after"])) & (days_1min < days_test[0])]
        parts = [("A range bars", m4, holdout_days),
                 ("B 1 min bars", m1, part_b),
                 ("C test range bars", mt, days_test)]
        wf_test_days = days_1min[days_1min >= holdout_days[0]]
    for label, _, d in parts:
        print("Part " + label + ": " + str(d[0].date()) + " -> " + str(d[-1].date()) + " (" + str(len(d)) + " days)")

    # ------------------------------------------------------------ fixed configs, trade by trade
    results = {}
    for name, filters in [("original_both_sides", []), ("original_shorts_only", ["short_only"])]:
        pieces = []
        for label, market, d in parts:
            pieces.append(run_single(market, 5, ORIGINAL_EXIT, filters, d).assign(data=label))
        results[name] = pd.concat(pieces, ignore_index=True)
    both = results["original_both_sides"]

    # ------------------------------------------------------------ walk-forward primary, on 1 min bars
    wfp = prereg["walk_forward_primary"]
    design = WalkForwardDesign("primary", wfp["train_days"], wfp["test_days"], wfp["top_k"], wfp["objective"])
    first_test = pd.Timestamp(wf_test_days[0])
    wf_days = days_1min[days_1min <= wf_test_days[-1]]
    first_test_index = int(np.searchsorted(wf_days.values, np.datetime64(first_test)))
    wf_days = wf_days[max(0, first_test_index - design.train_days):]
    first_test_index = int(np.searchsorted(wf_days.values, np.datetime64(first_test)))
    configs = build_shortlist()
    r, _ = simulate_shortlist(m1, wf_days, configs)
    daily, choices = run_walk_forward(r, configs, design, first_test_index)
    test = slice(first_test_index, len(wf_days))
    test_dates = wf_days[test]
    i_orig = find_config(configs, 5, ORIGINAL_EXIT, [])
    i_short = find_config(configs, 5, ORIGINAL_EXIT, ["short_only"])
    wf_rows = []
    for label, values in [("walk-forward primary", daily[test]),
                          ("fixed original (1 min data)", np.nan_to_num(r[i_orig, test])),
                          ("fixed original shorts only (1 min data)", np.nan_to_num(r[i_short, test])),
                          ("fixed average of the 288", np.nan_to_num(r[:, test]).mean(axis=0))]:
        s = daily_stats(values, test_dates)
        s["name"] = label
        wf_rows.append(s)
    wf_table = pd.DataFrame(wf_rows)[["name", "total_r", "mean_r_per_day", "t_stat_daily", "max_drawdown_r",
                                      "months_positive", "days"]]

    # ------------------------------------------------------------ output
    pd.set_option("display.width", 200)
    print("")
    print("Fixed original idea, all parts together (the short row = the shorts-only version):")
    print(trade_table(both).round(3).to_string(index=False))
    print("")
    print("Original idea per part:")
    for part in sorted(both["data"].unique()):
        print("  " + part)
        print(trade_table(both[both["data"] == part]).round(3).to_string(index=False))
    print("")
    print("Walk-forward vs fixed (1 min data, " + str(test_dates[0].date()) + " -> " + str(test_dates[-1].date()) + "):")
    print(wf_table.round(3).to_string(index=False))

    prefix = "dryrun_" if dry_run else "holdout_"
    both.to_csv(os.path.join(res, prefix + "trades_original.csv"), index=False)
    wf_table.to_csv(os.path.join(res, prefix + "walk_forward.csv"), index=False, float_format="%.4f")
    trade_table(both).to_csv(os.path.join(res, prefix + "summary_original.csv"), index=False, float_format="%.4f")

    if not dry_run:
        with open(GUARD_FILE, "w") as f:
            json.dump({"opened_at": datetime.now().isoformat(timespec="seconds"),
                       "parts": {label: [str(d[0].date()), str(d[-1].date())] for label, _, d in parts}}, f, indent=2)
        print("")
        print("Hold-out opened and recorded in " + GUARD_FILE)


if __name__ == "__main__":
    main()
