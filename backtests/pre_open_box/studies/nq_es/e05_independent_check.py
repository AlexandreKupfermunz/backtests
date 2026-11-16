"""
Step e05: one cross-market setting re-written from scratch (plain Python, no project code),
to check the new code paths (signal on one market, entry on the other, box_mid stop, target).

Setting: ES V7 k=1.0 follow long, 5 min, box_mid stop, target 2R, flat 15:55 (13:10 on half days).
  z(NQ) = NQ return 09:30 -> 09:35 / mean |same return| of the previous 20 common days.
  If z > 1: buy ES at the first ES bar at or after 09:35, +1 tick. Stop at the middle of the ES box (09:00-09:30).
  Commission: 1.50 $ per MES = 1.2 ticks. No trade if risk < 12.8 ticks.
Compared with grid.npz day by day on the validation days.
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths

MIN = 60 * 1_000_000_000
EARLY = {"2025-11-28", "2025-12-24"}
SLIP = 1.0
COMM = 1.2
FLOOR = 4 * (1.2 + 2 * 1.0)
TARGET = 2.0


def load(path):
    t = pq.read_table(path, columns=["ts", "o", "h", "l", "c"])
    out = {}
    for name in ["ts", "o", "h", "l", "c"]:
        out[name] = t.column(name).to_numpy()
    return out


def close_before(b, t):
    i = np.searchsorted(b["ts"], t, side="left") - 1
    return float(b["c"][i])


def main():
    z = np.load(os.path.join(_paths.WORK, "grid.npz"))
    days = pd.DatetimeIndex(z["days"].astype("datetime64[ns]"))
    groups = pd.read_csv(os.path.join(_paths.WORK, "groups.csv"))
    g = groups[(groups["market"] == "ES") & (groups["variant"] == "V7_depart_fort_Y") & (groups["k"] == 1.0)
               & (groups["tf"] == 5) & (groups["mode"] == "suivre")].index[0]
    e = (1 * 2 + 0) * 6 + 2          # stop box_mid (index 1), flat session (0), target 2R (index 2)
    nq = load(_paths.NY_FILE)
    first_ret = np.zeros(len(days))
    for j, d in enumerate(days.values.astype("datetime64[ns]").astype(np.int64)):
        first_ret[j] = np.log(close_before(nq, d + 575 * MIN) / close_before(nq, d + 570 * MIN))
    del nq
    zs = np.full(len(days), np.nan)
    for j in range(20, len(days)):
        scale = np.mean(np.abs(first_ret[j - 20:j]))
        zs[j] = first_ret[j] / scale
    es = load(os.path.join(_paths.PROJECT_DIR, "data_cache", "multi", "ES_ny.parquet"))
    rows = []
    for j, day in enumerate(days):
        if day < pd.Timestamp(_paths.VALIDATION[0]):
            continue
        r_ind = np.nan
        if np.isfinite(zs[j]) and zs[j] > 1.0:
            d0 = day.value
            i_box, i_open, i_entry = np.searchsorted(es["ts"], [d0 + 540 * MIN, d0 + 570 * MIN, d0 + 575 * MIN])
            flat_min = 955
            if str(day.date()) in EARLY:
                flat_min = 790
            i_flat = np.searchsorted(es["ts"], d0 + flat_min * MIN)
            mid = (float(es["h"][i_box:i_open].max()) + float(es["l"][i_box:i_open].min())) / 2.0
            fill = float(es["o"][i_entry]) + SLIP
            risk = fill - mid
            if risk >= FLOOR and i_entry < i_flat:
                profit = np.nan
                i = i_entry
                while True:
                    if i >= i_flat:
                        profit = float(es["o"][i]) - fill - SLIP
                        break
                    if float(es["l"][i]) - fill <= -risk:
                        loss = risk
                        if fill - float(es["o"][i]) > risk:
                            loss = fill - float(es["o"][i])
                        profit = -loss - SLIP
                        break
                    if float(es["h"][i]) - fill >= TARGET * risk:
                        profit = TARGET * risk
                        break
                    i += 1
                r_ind = (profit - COMM) / risk
        grid_r = np.nan
        if z["direction"][g, j] > 0:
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
