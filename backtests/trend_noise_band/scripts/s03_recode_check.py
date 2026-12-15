"""
Step 3: independent recode of the base case, as a plain bar-by-bar loop.
No shared code with lib/ except reading the bars. Compares the trades with A_base_trades.csv.

Usage: python scripts/s03_recode_check.py NQ
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config


def main():
    mkt = sys.argv[1]
    m = config.MARKETS[mkt]
    p = config.BASE_PARAMS
    bars = pd.read_pickle(config.CACHE_DIR / f"{mkt}_5m.pkl")
    t = bars.index
    o = bars["open"].tolist()
    h = bars["high"].tolist()
    l = bars["low"].tolist()
    c = bars["close"].tolist()
    n = len(c)
    minute = [ts.hour * 60 + ts.minute for ts in t]
    date = [ts.date() for ts in t]

    # --- indicators, written as loops ---
    ma = [None] * n
    for i in range(p["ma_len"] - 1, n):
        ma[i] = sum(c[i - p["ma_len"] + 1:i + 1]) / p["ma_len"]
    er = [None] * n
    for i in range(p["er_len"], n):
        path = 0.0
        for k in range(i - p["er_len"] + 1, i + 1):
            path += abs(c[k] - c[k - 1])
        if path > 0:
            er[i] = abs(c[i] - c[i - p["er_len"]]) / path
        else:
            er[i] = 0.0
    atr = [None] * n
    tr_sum = 0.0
    for i in range(1, n):
        tr = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        if i < p["atr_len"]:
            tr_sum += tr
            continue
        if atr[i - 1] is None:
            # pandas ewm(adjust=False) starts from the first TR value; mimic it exactly
            val = None
            first_tr = h[0] - l[0]
            val = first_tr
            for k in range(1, i + 1):
                trk = max(h[k] - l[k], abs(h[k] - c[k - 1]), abs(l[k] - c[k - 1]))
                val = val + (trk - val) / p["atr_len"]
            atr[i] = val
        else:
            atr[i] = atr[i - 1] + (tr - atr[i - 1]) / p["atr_len"]

    # --- noise band: by day, by time of day ---
    day_open = {}
    day_close = {}
    move = defaultdict(dict)  # day -> {minute: move}
    for i in range(n):
        mi = minute[i]
        if mi < 570 or mi >= 960:
            continue
        d = date[i]
        if mi == 570:
            day_open[d] = o[i]
        if mi == 955:
            day_close[d] = c[i]
    rth_last_close = {}
    for i in range(n):
        if 570 <= minute[i] < 960:
            rth_last_close[date[i]] = c[i]
    days = sorted(day_open.keys())
    for i in range(n):
        mi = minute[i]
        d = date[i]
        if 570 <= mi < 960 and d in day_open:
            move[d][mi] = abs(c[i] / day_open[d] - 1)
    upper = {}
    lower = {}
    min_days = max(10, p["noise_days"] - 4)
    for di, d in enumerate(days):
        prev_days = days[max(0, di - p["noise_days"]):di]
        if di == 0:
            prev_close = day_open[d]
        else:
            prev_close = day_close.get(days[di - 1], rth_last_close[days[di - 1]])
        for mi in move[d]:
            vals = [move[x][mi] for x in prev_days if mi in move[x]]
            if len(vals) < min_days:
                continue
            sig = sum(vals) / len(vals)
            upper[(d, mi)] = max(day_open[d], prev_close) * (1 + sig)
            lower[(d, mi)] = min(day_open[d], prev_close) * (1 - sig)

    tick = m["tick"]
    slip = p["slippage_ticks"] * tick
    comm = m["commission_rt"] / m["point_value"]
    trades = []
    pos = 0
    i = 1
    stop = entry = extreme = risk = None
    entry_i = None
    while i < n:
        # manage open position on bar i
        if pos != 0:
            exit_px = None
            if date[i] != date[entry_i] or minute[i] >= 955:
                if minute[i] == 955 and date[i] == date[entry_i]:
                    exit_px = o[i] - pos * slip
                else:
                    exit_px = c[i - 1] - pos * slip
                    i_exit = i - 1
            if exit_px is None:
                if pos == 1:
                    if i > entry_i and o[i] <= stop:
                        exit_px = o[i] - slip
                    elif l[i] <= stop:
                        exit_px = stop - slip
                else:
                    if i > entry_i and o[i] >= stop:
                        exit_px = o[i] + slip
                    elif h[i] >= stop:
                        exit_px = stop + slip
                i_exit = i
            else:
                if minute[i] == 955 and date[i] == date[entry_i]:
                    i_exit = i
            if exit_px is not None:
                pnl = pos * (exit_px - entry) - comm
                trades.append((t[entry_i], pos, entry, exit_px, pnl / risk))
                pos = 0
                last_exit = i_exit
                i = i_exit + 1
                continue
            # trailing at close
            if pos == 1:
                extreme = max(extreme, h[i])
                stop = max(stop, extreme - p["trail_atr"] * atr[i])
            else:
                extreme = min(extreme, l[i])
                stop = min(stop, extreme + p["trail_atr"] * atr[i])
            i += 1
            continue
        # flat: look for a signal on bar i-1, entry at open of bar i
        s = i - 1
        ok_time = 580 <= minute[i] <= 900 and (t[i] - t[s]).total_seconds() == 300
        if ok_time and atr[s] is not None and ma[s] is not None and ma[s - 1] is not None and er[s] is not None:
            key = (date[s], minute[s])
            hh = max(h[s - p["breakout_len"]:s])
            ll = min(l[s - p["breakout_len"]:s])
            d = 0
            if key in upper:
                if c[s] > ma[s] and ma[s] > ma[s - 1] and c[s] > hh and er[s] > p["er_min"] and c[s] > upper[key]:
                    d = 1
                elif c[s] < ma[s] and ma[s] < ma[s - 1] and c[s] < ll and er[s] > p["er_min"] and c[s] < lower[key]:
                    d = -1
            if d != 0:
                pos = d
                entry_i = i
                entry = o[i] + d * slip
                risk = p["stop_atr"] * atr[s]
                stop = entry - d * risk
                extreme = entry
                continue  # manage bar i (entry bar) in the next loop pass
        i += 1

    rec = pd.DataFrame(trades, columns=["entry_time", "direction", "entry", "exit", "R"])
    out_dir = config.RESULTS_DIR / mkt
    rec.to_csv(out_dir / "recode_trades.csv", index=False)
    base = pd.read_csv(out_dir / "A_base_trades.csv", parse_dates=["entry_time"])
    merged = base.merge(rec, on=["entry_time", "direction"], how="outer", suffixes=("_main", "_recode"), indicator=True)
    both = merged[merged["_merge"] == "both"]
    res = {
        "main_trades": int(len(base)),
        "recode_trades": int(len(rec)),
        "same_trades": int(len(both)),
        "max_abs_R_diff": float((both["R_main"] - both["R_recode"]).abs().max()) if len(both) else None,
        "main_total_R": float(base["R"].sum()),
        "recode_total_R": float(rec["R"].sum()),
    }
    print(json.dumps(res, indent=2))
    with open(out_dir / "recode_check.json", "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
