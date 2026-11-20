"""
Step p07: independent check, recoded BY HAND (no lib/), of the ES New York selection:

    New York 09:30 open, opening range of 15 min (bars starting 09:30:00 -> 09:44:59)
    reference = the opening range of the previous New York open with complete data (at most 5 days before)
    break mode: today's range entirely above the reference -> short at the first trade below its low
                (1 tick under), after 09:45 and before 15:00 (13:00 on half days) ; entirely below -> long
    entry at the open of the bar after the breaking bar, 1 tick of slippage
    exit A (selection): target 0.3 D, no stop, flat 15:55 (13:10)
    exit B (best raw t of the grid): target 0.05 D, stop 0.5 D, flat
    D = mean (high - low) of the 20 previous Globex days ; commission 1.50 $ on MES = 1.2 ticks

Exit A is compared trade by trade with results/validation_trades.csv, exit B with the grid statistics.
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths

SEC = 1_000_000_000
MIN = 60 * SEC
DAY = 86400 * SEC
COMM = 1.50 / 1.25
HOLIDAYS = ["2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27", "2024-06-19", "2024-07-04",
            "2024-09-02", "2024-11-28", "2024-12-25", "2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17",
            "2025-04-18", "2025-05-26", "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
            "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
            "2026-09-07", "2026-11-26", "2026-12-25"]
EARLY = ["2024-07-03", "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27",
         "2026-12-24"]


def trade(o, h, l, side, e, flat_i, d_tp, d_sl):
    E = int(o[e]) + side
    target = E + side * d_tp
    stop = None
    if d_sl is not None:
        stop = E - side * d_sl
    for i in range(e, flat_i):
        if stop is not None:
            if side > 0 and l[i] <= stop:
                return min(stop, int(o[i])) - 1 - E - COMM
            if side < 0 and h[i] >= stop:
                return -(max(stop, int(o[i])) + 1 - E) - COMM
        if side > 0 and h[i] >= target + 1:
            return target - E - COMM
        if side < 0 and l[i] <= target - 1:
            return -(target - E) - COMM
    px = int(o[flat_i]) - side
    return side * (px - E) - COMM


def main():
    t = pq.read_table(_paths.bars_file("ES"))
    ts = t.column("ts").to_numpy().astype(np.int64)
    o = t.column("o").to_numpy().astype(np.int64)
    h = t.column("h").to_numpy().astype(np.int64)
    l = t.column("l").to_numpy().astype(np.int64)
    # D
    td = (ts + 6 * 3600 * SEC) // DAY * DAY
    starts = np.flatnonzero(np.concatenate([[True], td[1:] != td[:-1]]))
    rng = (np.maximum.reduceat(h, starts) - np.minimum.reduceat(l, starts)).astype(float)
    dmean = pd.Series(rng).shift(1).rolling(20, min_periods=20).mean().values
    D_of = dict(zip(td[starts].tolist(), dmean.tolist()))
    # New York opens with complete data
    days = pd.bdate_range(pd.Timestamp(int(ts[0])).normalize() + pd.Timedelta(days=1),
                          pd.Timestamp(int(ts[-1])).normalize() - pd.Timedelta(days=1))
    opens = []
    for d in days:
        ds = d.strftime("%Y-%m-%d")
        if ds in HOLIDAYS:
            continue
        op = pd.Timestamp(ds + " 09:30").value
        if ds in EARLY:
            last = pd.Timestamp(ds + " 13:00").value
            flat = pd.Timestamp(ds + " 13:10").value
        else:
            last = pd.Timestamp(ds + " 15:00").value
            flat = pd.Timestamp(ds + " 15:55").value
        seg = ts[np.searchsorted(ts, op - 30 * MIN):np.searchsorted(ts, flat, side="right")]
        if len(seg) < 10 or seg[0] >= op or seg[-1] < flat - 60 * MIN or np.max(np.diff(seg)) > 60 * MIN:
            continue
        a = np.searchsorted(ts, op)
        b = np.searchsorted(ts, op + 15 * MIN)
        if b <= a:
            continue
        opens.append((ds, op, last, flat, int(h[a:b].max()), int(l[a:b].min())))
    rows = []
    for i in range(1, len(opens)):
        ds, op, last, flat, cur_hi, cur_lo = opens[i]
        p_op = opens[i - 1][1]
        if (op - p_op) / DAY > 5:
            continue
        ref_hi = opens[i - 1][4]
        ref_lo = opens[i - 1][5]
        D = D_of.get(int((op + 6 * 3600 * SEC) // DAY * DAY), np.nan)
        if not np.isfinite(D) or D <= 0:
            continue
        a = np.searchsorted(ts, op + 15 * MIN)
        b = np.searchsorted(ts, last)
        if cur_lo > ref_hi:
            side = -1
            hit = np.flatnonzero(l[a:b] <= cur_lo - 1)
            dist0 = cur_lo - 1 - ref_hi
        elif cur_hi < ref_lo:
            side = 1
            hit = np.flatnonzero(h[a:b] >= cur_hi + 1)
            dist0 = ref_lo - (cur_hi + 1)
        else:
            continue
        if len(hit) == 0 or dist0 < 1:
            continue
        e = a + int(hit[0]) + 1
        flat_i = int(np.searchsorted(ts, flat + SEC))
        if e >= flat_i or ts[e] >= last:
            continue
        pa = trade(o, h, l, side, e, flat_i, max(1, int(round(0.3 * D))), None)
        pb = trade(o, h, l, side, e, flat_i, max(1, int(round(0.05 * D))), max(1, int(round(0.5 * D))))
        rows.append({"trade_date": ds, "side": side, "pnl_hand_A": pa, "pnl_hand_B": pb})
    hand = pd.DataFrame(rows)
    hand = hand[(hand["trade_date"] >= _paths.DISCOVERY[0]) & (hand["trade_date"] <= _paths.VALIDATION[1])]
    proj = pd.read_csv(os.path.join(_paths.OUT, "validation_trades.csv"))
    proj = proj[proj["cell"] == "ES|ny"][["period", "trade_date", "side", "pnl"]]
    m = hand.merge(proj, on=["trade_date", "side"], how="outer", indicator=True)
    both = m["_merge"] == "both"
    m["same_pnl"] = (m["pnl_hand_A"] - m["pnl"]).abs() < 1e-6
    m.to_csv(os.path.join(_paths.OUT, "independent_check.csv"), index=False, float_format="%.4f")
    print("exit A | hand", int(m["pnl_hand_A"].notna().sum()), "| project", int(m["pnl"].notna().sum()), "| matched",
          int(both.sum()), "| same PnL", int(m.loc[both, "same_pnl"].sum()))
    disc = hand[hand["trade_date"] <= _paths.DISCOVERY[1]]
    top = pd.read_csv(os.path.join(_paths.OUT, "discovery_top_configs.csv"))
    best = top.iloc[0]
    print("exit B, discovery | hand: n %d mean %.4f | grid (%s, %s): n %d mean %.4f" % (
        len(disc), disc["pnl_hand_B"].mean(), best["cell"], best["exit"], best["n"], best["mean_ticks"]))


if __name__ == "__main__":
    main()
