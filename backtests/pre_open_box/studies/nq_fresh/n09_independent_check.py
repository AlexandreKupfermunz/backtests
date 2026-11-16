"""
Step n09: NY shorts 5 min 3R re-written from scratch in plain Python (no project code, no numba),
on the fresh days only (B, C, D). Must give the same R as n06, day by day.

Same execution rules as pre_open/multi/engine.py:
  candle k = (time - 09:30) // 5 min, close = close of the last bar of the candle; the candle must end by 15:00;
  entry at the open of the first bar after the candle, minus 1 tick (short);
  bar by bar from the entry bar: time exit at 15:55 (bar open, minus 1 tick), then the stop
  (box high; if the bar opens above it, fill at the open; minus 1 tick), then the target (3R, limit, no slippage).
  Commission: 3 ticks (1.50 $ per MNQ).
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths
import config

MIN = 60 * 1_000_000_000
SLIP = 1.0
COMM = 3.0
TARGET = 3.0


def one_day(day, ts, o, h, l, c):
    d0 = day.value
    t_box = d0 + 540 * MIN
    t_open = d0 + 570 * MIN
    t_signal = d0 + 900 * MIN
    t_flat = d0 + 955 * MIN
    i_box, i_open, i_signal, i_flat = np.searchsorted(ts, [t_box, t_open, t_signal, t_flat])
    if i_open - i_box < 5:
        return np.nan
    box_high = h[i_box:i_open].max()
    box_low = l[i_box:i_open].min()
    side = 0
    entry_i = -1
    k_prev = -1
    last_close = 0.0
    i = i_open
    while i <= i_signal:
        if i < i_signal:
            k = (ts[i] - t_open) // (5 * MIN)
        else:
            k = -2
        if k != k_prev and k_prev >= 0:
            candle_end = t_open + (k_prev + 1) * 5 * MIN
            if candle_end <= t_signal:
                if last_close > box_high:
                    side = 1
                elif last_close < box_low:
                    side = -1
                if side != 0:
                    entry_i = i
                    break
        if i == i_signal:
            break
        if k != k_prev:
            k_prev = k
        last_close = c[i]
        i += 1
    if side != -1:
        return np.nan
    if entry_i >= i_flat:
        return np.nan
    fill = o[entry_i] - SLIP
    risk = box_high - fill
    if risk <= 0:
        return np.nan
    profit = np.nan
    for j in range(entry_i, len(ts)):
        if j >= i_flat:
            profit = fill - o[j] - SLIP
            break
        if h[j] - fill >= risk:
            loss = risk
            if o[j] - fill > risk:
                loss = o[j] - fill
            profit = -loss - SLIP
            break
        if fill - l[j] >= TARGET * risk:
            profit = TARGET * risk
            break
    return (profit - COMM) / risk


def main():
    start = pd.Timestamp(_paths.BLOCK_B[0]) - pd.Timedelta(days=1)
    table = pq.read_table(_paths.NY_FILE, columns=["ts", "o", "h", "l", "c"], filters=[("ts", ">=", start.value)])
    ts = table.column("ts").to_numpy()
    o = table.column("o").to_numpy().astype(float)
    h = table.column("h").to_numpy().astype(float)
    l = table.column("l").to_numpy().astype(float)
    c = table.column("c").to_numpy().astype(float)
    days = pd.bdate_range(_paths.BLOCK_B[0], pd.Timestamp(ts[-1]).normalize())
    days = days[_paths.in_ranges(days, [_paths.BLOCK_B, _paths.BLOCK_C, _paths.BLOCK_D])]
    rows = []
    for day in days:
        if str(day.date()) in config.NYSE_HOLIDAYS:
            continue
        if ts[-1] < day.value + 960 * MIN:
            continue
        rows.append({"local_date": day, "r_independent": one_day(day, ts, o, h, l, c)})
    ind = pd.DataFrame(rows)
    f = pd.read_csv(os.path.join(_paths.WORK, "rules_fresh.csv.gz"), parse_dates=["local_date"])
    f = f[(f["rule"] == "NY") & (f["costs"] == "MNQ")].copy()
    f["r_engine"] = np.where(f["direction"].values < 0, f["r"].values, np.nan)
    m = ind.merge(f[["local_date", "r_engine"]], on="local_date", how="left")
    both_empty = m["r_independent"].isna() & m["r_engine"].isna()
    same_value = np.abs(m["r_independent"] - m["r_engine"]) < 1e-6
    same = both_empty | same_value
    print("fresh NY days", len(m), "| same result", int(same.sum()), "| different", int((~same).sum()))
    if (~same).any():
        print(m[~same].to_string())
    x = m["r_independent"].dropna()
    print("independent code: trades", len(x), "| mean R %.4f" % x.mean(), "| total R %.3f" % x.sum())


if __name__ == "__main__":
    main()
