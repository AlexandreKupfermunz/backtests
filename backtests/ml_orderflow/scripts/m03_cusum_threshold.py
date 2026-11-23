"""
Step m03: choose the CUSUM threshold h for each market, from the NUMBER of events only
(discovery days, no trade result is looked at).
Rule written before running: smallest h (in ticks) whose median number of events per discovery
day is 300 or less. 300 events over 03:10-15:52 is about one event per 2.5 minutes on average,
more in fast markets, fewer in slow ones.
Output: results/cusum_threshold.csv and results/cusum_choice.json
"""
import json
import os
import sys

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import events

TARGET = C.CUSUM_TARGET_PER_DAY


def main():
    rows = []
    choice = {}
    for market in ["NQ", "ES"]:
        sess = data.load_session(market)
        days = pd.read_csv(data.days_file(market))
        kept = days[days.reason == "kept"].reset_index(drop=True)
        is_disc = (kept.period == "discovery").values
        chosen = None
        for h in range(2, 601):
            idx, side, day = events.cusum_events(sess, h)
            per_day = np.bincount(day, minlength=len(kept))
            disc = per_day[is_disc]
            rows.append({"market": market, "h": h, "median_per_day": float(np.median(disc)),
                         "p10": float(np.percentile(disc, 10)), "p90": float(np.percentile(disc, 90)),
                         "total_all_days": int(len(idx))})
            if chosen is None and np.median(disc) <= TARGET:
                chosen = h
            if chosen is not None and h >= chosen + 5:
                break
        choice[market] = chosen
        print(market, "chosen h =", chosen)
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(C.RESULTS, "cusum_threshold.csv"), index=False)
    print(table[(table.h % 5 == 0) | (table.h <= 4)].to_string(index=False))
    with open(os.path.join(C.RESULTS, "cusum_choice.json"), "w") as fh:
        json.dump({"rule": "smallest h with median events per discovery day <= " + str(TARGET), "h": choice}, fh, indent=1)


if __name__ == "__main__":
    main()
