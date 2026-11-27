"""p08: independent recode, WITHOUT lib/, of account 1 (NQ New York), strategy A,
eval bracket 2 000 / 1 200 with 1 NQ, discovery period.

Everything is rewritten here with pandas and zoneinfo and a bar by bar loop.
Then we compare trade by trade with the output of lib/.
"""
import json
import sys
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
PARQUET = HERE / "data_cache" / "NQ_1s.parquet"
TICK = 0.25
POINT = 20.0
COMMISSION_SIDE = 1.75
STOP_DOLLARS = 2000.0
TARGET_DOLLARS = 1200.0
NY = ZoneInfo("America/New_York")
BXL = ZoneInfo("Europe/Brussels")


def file_seconds(day, hh, mm):
    """NY time -> seconds of 'Brussels time without time zone' (file format)."""
    ny_time = pd.Timestamp(year=day.year, month=day.month, day=day.day, hour=hh, minute=mm, tz=NY)
    local = ny_time.tz_convert(BXL).tz_localize(None)
    return int(local.timestamp())


def main():
    with open(HERE / "results" / "split.json") as handle:
        discovery_end = date.fromisoformat(json.load(handle)["discovery_end"])
    df = pd.read_parquet(PARQUET, columns=["ts", "open", "high", "low", "close"])
    ts = df["ts"].to_numpy()
    o = df["open"].to_numpy()
    h = df["high"].to_numpy()
    l = df["low"].to_numpy()
    c = df["close"].to_numpy()

    stop_points = np.floor(STOP_DOLLARS / (POINT * TICK)) * TICK
    target_points = np.floor(TARGET_DOLLARS / (POINT * TICK)) * TICK

    rows = []
    for day in pd.bdate_range("2024-03-04", discovery_end):
        day = day.date()
        open_s = file_seconds(day, 9, 30)
        cut_s = file_seconds(day, 15, 55)
        i0 = np.searchsorted(ts, open_s - 1800)
        i1 = np.searchsorted(ts, file_seconds(day, 16, 0))
        if i1 - i0 < 100:
            continue
        # holiday: the session stops before 13:00 NY
        if ts[i1 - 1] < file_seconds(day, 13, 0):
            continue
        # data at the open
        j = np.searchsorted(ts, open_s)
        if j >= len(ts) or ts[j] - open_s > 60:
            continue
        # half session: end of the data more than 30 min before 15:55
        last_before_cut = ts[np.searchsorted(ts, cut_s) - 1]
        if cut_s - last_before_cut > 1800:
            cut_s = (last_before_cut // 60) * 60 + 60 - 300
        box_mask = (ts[i0:i1] >= open_s - 1800) & (ts[i0:i1] < open_s)
        box_high = h[i0:i1][box_mask].max()
        box_low = l[i0:i1][box_mask].min()

        side = 0
        entry_index = None
        for k in range(24):
            start = open_s + 300 * k
            end = start + 300
            a = np.searchsorted(ts, start)
            b = np.searchsorted(ts, end)
            if b <= a:
                continue
            close = c[b - 1]
            if close > box_high:
                side = 1
            elif close < box_low:
                side = -1
            if side != 0:
                entry_index = b
                break
        if side == 0 or ts[entry_index] >= cut_s:
            rows.append({"day": day.isoformat(), "side": 0})
            continue

        entry = o[entry_index] + side * TICK
        stop = entry - side * stop_points
        target = entry + side * target_points
        end_index = np.searchsorted(ts, cut_s)
        result = "cut"
        exit_price = None
        for i in range(entry_index, end_index):
            if side == 1:
                stop_hit = l[i] <= stop
                target_hit = i > entry_index and h[i] >= target
            else:
                stop_hit = h[i] >= stop
                target_hit = i > entry_index and l[i] <= target
            if stop_hit:
                result = "stop"
                if side == 1:
                    exit_price = min(stop, o[i]) - TICK
                else:
                    exit_price = max(stop, o[i]) + TICK
                break
            if target_hit:
                result = "target"
                exit_price = target
                break
        if result == "cut":
            exit_price = c[end_index - 1] - side * TICK
        pnl = side * (exit_price - entry) * POINT - 2 * COMMISSION_SIDE
        rows.append({"day": day.isoformat(), "side": side, "entry_sec": int(ts[entry_index]),
                     "entry_price": entry, "outcome": result, "pnl": round(pnl, 2)})
    mine = pd.DataFrame(rows)
    mine.to_csv(HERE / "results" / "p08_independent_trades.csv", index=False)

    # comparison with lib/
    sys.path.insert(0, str(HERE))
    from lib import bracket, evaluate
    res = evaluate.both_sides_pnl("NQ_US", "A", "discovery", "mini", 1, STOP_DOLLARS, TARGET_DOLLARS)
    pnl, outcome = evaluate.pick(res, "signal")
    lib_table = pd.DataFrame({"day": res["days"], "side": res["side"], "entry_sec": res["entry_sec"],
                              "outcome": [bracket.OUTCOME_NAMES[int(x)] for x in outcome],
                              "pnl": np.round(pnl, 2)})
    mine_trades = mine[mine["side"] != 0]
    merged = mine_trades.merge(lib_table, on="day", how="outer", suffixes=("_indep", "_lib"), indicator=True)
    only_one = merged[merged["_merge"] != "both"]
    both = merged[merged["_merge"] == "both"]
    diff = both[(both["side_indep"] != both["side_lib"]) | (both["entry_sec_indep"] != both["entry_sec_lib"])
                | (both["outcome_indep"] != both["outcome_lib"]) | ((both["pnl_indep"] - both["pnl_lib"]).abs() > 0.01)]
    print("independent recode trades: %d ; lib trades: %d" % (len(mine_trades), len(lib_table)))
    print("days present on one side only: %d" % len(only_one))
    print("different trades (side, time, result or P&L): %d" % len(diff))
    print("independent total P&L %.2f ; lib %.2f" % (mine_trades["pnl"].sum(), lib_table["pnl"].sum()))
    if len(only_one) > 0:
        print(only_one[["day", "_merge"]].to_string(index=False))
    if len(diff) > 0:
        print(diff.head(20).to_string(index=False))


if __name__ == "__main__":
    main()
