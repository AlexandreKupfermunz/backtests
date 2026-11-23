"""
Step m02: choose the trading days and build the session arrays (02:30-15:55 New York) per market.
Rule (lib/common.py, fixed before any label): weekday, bars until 15:50 or later, first bar of
03:00 before 03:05, no hole longer than 20 minutes after 03:00.
Run:  python3 m02_days.py NQ     python3 m02_days.py ES
"""
import sys
import time

import _paths
import data


def main():
    market = sys.argv[1]
    t0 = time.time()
    days = data.build_session(market)
    print(market, "days in file:", len(days))
    print(days.groupby(["period", "reason"]).size().unstack(fill_value=0).to_string())
    print(days[days.reason != "kept"].to_string(index=False))
    print("seconds", round(time.time() - t0))


if __name__ == "__main__":
    main()
