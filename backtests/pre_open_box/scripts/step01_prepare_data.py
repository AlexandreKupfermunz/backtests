"""
Step 1: read NQ_4R.txt, convert Brussels -> New York time, save a cache,
and print sanity checks.

Run:  python scripts/step01_prepare_data.py
"""
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.loader import load_bars
from pre_open.strategy.box import build_daily_context


def main():
    bars = load_bars(config.DATA_FILE, config.CACHE_FILE, config.DATA_TIMEZONE,
                     config.EXCHANGE_TIMEZONE, config.SESSION_START_HOUR, rebuild=True)
    print("Range bars:", len(bars))
    print("First bar (Brussels):", bars["ts_local"].iloc[0], " (New York):", bars["ts_ny"].iloc[0])
    print("Last bar  (Brussels):", bars["ts_local"].iloc[-1], " (New York):", bars["ts_ny"].iloc[-1])

    daily = build_daily_context(bars, config.BOX_START, config.NY_OPEN, config.RTH_CLOSE, config.NYSE_HOLIDAYS)
    print("Trading days with a valid box:", len(daily))
    print("Median box size (points):", round(float(daily["box_size"].median()), 2))

    # Time zone check: the bar count should jump at 09:30 NEW YORK time every day,
    # including the weeks where US and EU daylight saving dates differ.
    rth = bars[(bars["minute"] >= 9 * 60) & (bars["minute"] < 10 * 60)]
    per_minute = rth.groupby("minute").size()
    before = per_minute.loc[9 * 60 + 20: 9 * 60 + 29].mean()
    after = per_minute.loc[9 * 60 + 30: 9 * 60 + 39].mean()
    print("Bars per minute 09:20-09:29 NY:", round(float(before), 1), " 09:30-09:39 NY:", round(float(after), 1))

    # Same check, day by day, with 10-minute blocks between 08:00 and 11:00 NY.
    # The biggest jump in activity should be at the 09:30 block on every day.
    morning = bars[(bars["minute"] >= 8 * 60) & (bars["minute"] < 11 * 60)]
    block = (morning["minute"] // 10) * 10
    counts = morning.groupby([morning["trade_date"], block]).size().unstack(fill_value=0)
    jump = counts.diff(axis=1).idxmax(axis=1)
    share_ok = float((jump == 9 * 60 + 30).mean())
    print("Share of days where the biggest activity jump is at 09:30 NY:", round(share_ok * 100, 1), "%")
    bad = jump[jump != 9 * 60 + 30]
    if len(bad) > 0:
        print("Days where the jump is elsewhere (first 10, check the time zone if many):")
        for day, minute in bad.head(10).items():
            print("  ", day.date(), " jump at ", str(minute // 60).zfill(2) + ":" + str(minute % 60).zfill(2))

    has_delta = bars["delta"].notna().mean()
    print("Bars with bid/ask volume:", round(float(has_delta) * 100, 1), "%")


if __name__ == "__main__":
    main()
