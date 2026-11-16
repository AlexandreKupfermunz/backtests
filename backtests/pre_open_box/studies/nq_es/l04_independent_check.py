"""
Step l04: the top leader setting re-written from scratch (plain Python, no project code), validation days.

Setting: ES leads, trade NQ, FADE, 1 min candles, stop box_mid (risk measured as for the follow trade,
mirrored), exit when ES closes a 1 min candle back inside its box, flat 15:55 (13:10 on half days), target 3R.
Compared day by day with leader_grid.npz.
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths

MIN = 60 * 1_000_000_000
EARLY = {"2025-11-28", "2025-12-24"}
SLIP = 1.0
COMM_NQ = 3.0
FLOOR_NQ = 4 * (3.0 + 2 * 1.0)
TARGET = 3.0


def load(path):
    t = pq.read_table(path, columns=["ts", "o", "h", "l", "c"])
    out = {}
    for name in ["ts", "o", "h", "l", "c"]:
        out[name] = t.column(name).to_numpy()
    return out


def box(b, d0):
    a, z = np.searchsorted(b["ts"], [d0 + 540 * MIN, d0 + 570 * MIN])
    return float(b["h"][a:z].max()), float(b["l"][a:z].min())


def candles(b, start_ns, end_ns, open_ns):
    """1 min candles anchored at 09:30 for the bars in [start, end): (end times, closes)."""
    a, z = np.searchsorted(b["ts"], [start_ns, end_ns])
    seg = b["ts"][a:z]
    if len(seg) == 0:
        return np.zeros(0, dtype=np.int64), np.zeros(0)
    k = (seg - open_ns) // MIN
    last = np.concatenate([np.flatnonzero(np.diff(k)), [len(k) - 1]])
    ends = open_ns + (k[last] + 1) * MIN
    closes = b["c"][a + last].astype(np.float64)
    return ends, closes


def first_breakout(b, d0, last_sig_ns):
    hi, lo = box(b, d0)
    ends, closes = candles(b, d0 + 570 * MIN, last_sig_ns, d0 + 570 * MIN)
    for i in range(len(ends)):
        if ends[i] > last_sig_ns:
            break
        if closes[i] > hi:
            return 1, int(ends[i])
        if closes[i] < lo:
            return -1, int(ends[i])
    return 0, 0


def main():
    z = np.load(os.path.join(_paths.WORK, "leader_grid.npz"))
    days = pd.DatetimeIndex(z["days"].astype("datetime64[ns]"))
    groups = pd.read_csv(os.path.join(_paths.WORK, "leader_groups.csv"))
    g = groups[(groups["leader"] == "ES") & (groups["tf"] == 1) & (groups["filter"] == "all")
               & (groups["mode"] == "fader")].index[0]
    e = ((1 * 2 + 1) * 3 + 0) * 7 + 4      # box_mid, leader_fail, session, 3R
    nq = load(_paths.NY_FILE)
    es = load(os.path.join(_paths.PROJECT_DIR, "data_cache", "multi", "ES_ny.parquet"))
    rows = []
    for j, day in enumerate(days):
        if day < pd.Timestamp(_paths.VALIDATION[0]):
            continue
        d0 = day.value
        last_sig = d0 + 900 * MIN
        flat = d0 + 955 * MIN
        if str(day.date()) in EARLY:
            last_sig = d0 + 780 * MIN
            flat = d0 + 790 * MIN
        d_es, t_es = first_breakout(es, d0, last_sig)
        d_nq, t_nq = first_breakout(nq, d0, last_sig)
        r_ind = np.nan
        es_first = d_es != 0 and (d_nq == 0 or t_nq > t_es)
        if es_first:
            hi_nq, lo_nq = box(nq, d0)
            mid = (hi_nq + lo_nq) / 2.0
            i_entry = np.searchsorted(nq["ts"], t_es)
            raw = float(nq["o"][i_entry])
            risk = d_es * (raw + d_es * SLIP - mid)
            hi_es, lo_es = box(es, d0)
            ends, closes = candles(es, t_es, flat, d0 + 570 * MIN)
            fail_ns = None
            for i in range(len(ends)):
                if ends[i] > flat:
                    break
                back = False
                if d_es > 0 and closes[i] <= hi_es:
                    back = True
                if d_es < 0 and closes[i] >= lo_es:
                    back = True
                if back:
                    fail_ns = int(ends[i])
                    break
            i_flat = np.searchsorted(nq["ts"], flat)
            if fail_ns is not None:
                i_flat = min(i_flat, np.searchsorted(nq["ts"], fail_ns))
            if risk > 0 and risk >= FLOOR_NQ and i_entry < i_flat:
                side = -d_es
                fill = raw + side * SLIP
                profit = np.nan
                i = i_entry
                while True:
                    if i >= i_flat:
                        profit = side * (float(nq["o"][i]) - fill) - SLIP
                        break
                    if side > 0:
                        worst = float(nq["l"][i]) - fill
                        best = float(nq["h"][i]) - fill
                    else:
                        worst = fill - float(nq["h"][i])
                        best = fill - float(nq["l"][i])
                    open_p = side * (float(nq["o"][i]) - fill)
                    if worst <= -risk:
                        loss_fill = -risk
                        if open_p < -risk:
                            loss_fill = open_p
                        profit = loss_fill - SLIP
                        break
                    if best >= TARGET * risk:
                        profit = TARGET * risk
                        break
                    i += 1
                r_ind = (profit - COMM_NQ) / risk
        grid_r = np.nan
        if z["direction"][g, j] != 0:
            grid_r = float(z["r"][g, e, j])
        rows.append({"day": day, "r_independent": r_ind, "r_grid": grid_r})
    res = pd.DataFrame(rows)
    both_nan = res["r_independent"].isna() & res["r_grid"].isna()
    close = np.abs(res["r_independent"] - res["r_grid"]) < 1e-4
    same = both_nan | close
    print("validation days", len(res), "| same", int(same.sum()), "| different", int((~same).sum()))
    if (~same).any():
        print(res[~same].to_string())
    x = res["r_independent"].dropna()
    print("independent: trades", len(x), "| mean R %.4f" % x.mean(), "| total %.3f" % x.sum())


if __name__ == "__main__":
    main()
