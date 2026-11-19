"""
Step s08: independent check. Two configs are recoded BY HAND, without lib/ and without pre_open/,
from the bar files (parquet), the day offsets (s01) and the kept days (s02), then compared trade by trade
with results/validation_trades.csv (project code).

    A. R1|pair|es_strong    : 1 min, beta global (W 120), k 3, 08:00-09:30, exit at z_anc <= 1.5 or 15:55, pair
    B. R5|leader|nq_strong  : 5 min, beta 1 (W 120), k 3, 09:30-10:30, exit at z_anc <= 0 or after 30 min, leader leg

Slow but simple: one day at a time, plain loops. Runs on the Mac (it needs the big bar files).
Output: results/independent_check.csv
"""
import math
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths

SEC = 1_000_000_000
TICK = 0.25

CONFIGS = [
    {"cell": "R1|pair|es_strong", "h": 1, "beta_one": False, "W": 120, "k": 3.0, "start": 0, "end": 90,
     "target": "half", "hold": None, "trade": "pair", "s": -1.0},
    {"cell": "R5|leader|nq_strong", "h": 5, "beta_one": True, "W": 120, "k": 3.0, "start": 90, "end": 150,
     "target": "zero", "hold": 30, "trade": "leader", "s": 1.0},
]


def read(path, col):
    return pq.read_table(path, columns=[col]).column(col).to_numpy()


def last_open(ts, op, t):
    """Open of the last bar that started at t or before."""
    i = int(np.searchsorted(ts, t, side="right")) - 1
    return float(op[i])


def next_open(ts, op, t):
    """Open of the first bar that starts at t or after."""
    i = int(np.searchsorted(ts, t, side="left"))
    return float(op[i])


def slot_of(j):
    s = (j - 1) // 30
    if s < 0:
        s = 0
    if s > 15:
        s = 15
    return s


def main():
    ts_nq = read(_paths.NQ_FILE, "ts").astype(np.int64)
    op_nq = read(_paths.NQ_FILE, "o").astype(np.int64)
    ts_es = read(_paths.ES_FILE, "ts").astype(np.int64)
    op_es = read(_paths.ES_FILE, "o").astype(np.int64)
    quality = pd.read_csv(os.path.join(_paths.OUT, "days_quality.csv"))
    days = pd.to_datetime(quality.loc[quality["kept"], "trade_date"]).reset_index(drop=True)
    offsets = pd.read_csv(_paths.OFFSETS_FILE, index_col="trade_date")
    early = set(["2024-07-03", "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27",
                 "2026-12-24"])
    last_day = pd.Timestamp(_paths.VALIDATION[1])
    n_days = int(np.sum(days <= last_day))

    # minute prices 07:00 -> 16:00 (adjusted ticks), j = minutes after 08:00 (j = -60 .. 480)
    J_FIRST = -60
    n_min = 541
    p_nq = np.zeros((n_days, n_min))
    p_es = np.zeros((n_days, n_min))
    off_nq = np.zeros(n_days)
    off_es = np.zeros(n_days)
    for d in range(n_days):
        day = days[d]
        label = day.strftime("%Y-%m-%d")
        off_nq[d] = offsets.loc[label, "off_nq_pts"]
        off_es[d] = offsets.loc[label, "off_es_pts"]
        t8 = day.value + 8 * 3600 * SEC
        for m in range(n_min):
            t = t8 + (J_FIRST + m) * 60 * SEC
            p_nq[d, m] = last_open(ts_nq, op_nq, t)
            p_es[d, m] = last_open(ts_es, op_es, t)
    print("minute prices done", flush=True)

    rows = []
    for cfg in CONFIGS:
        h = cfg["h"]
        # returns ending at minute j (j = 0 .. 480), log of true prices
        y = np.full((n_days, 481), np.nan)
        x = np.full((n_days, 481), np.nan)
        for d in range(n_days):
            for j in range(481):
                m = j - J_FIRST
                a_nq = p_nq[d, m - h]
                a_es = p_es[d, m - h]
                true_a_nq = a_nq * TICK - off_nq[d]
                true_a_es = a_es * TICK - off_es[d]
                y[d, j] = math.log1p((p_nq[d, m] - a_nq) * TICK / true_a_nq)
                x[d, j] = math.log1p((p_es[d, m] - a_es) * TICK / true_a_es)
        # per day and slot sums (returns ending at j = 1 .. 480)
        sums = np.zeros((n_days, 16, 6))
        for d in range(n_days):
            for j in range(1, 481):
                s = slot_of(j)
                sums[d, s, 0] += 1
                sums[d, s, 1] += x[d, j]
                sums[d, s, 2] += y[d, j]
                sums[d, s, 3] += x[d, j] * x[d, j]
                sums[d, s, 4] += y[d, j] * y[d, j]
                sums[d, s, 5] += x[d, j] * y[d, j]
        for d in range(n_days):
            day = days[d]
            in_period = (day >= pd.Timestamp(_paths.DISCOVERY[0])) and (day <= last_day)
            if not in_period:
                continue
            lo = d - cfg["W"]
            if lo < 0:
                lo = 0
            if d - lo < 20:
                continue
            past = sums[lo:d].sum(axis=0)          # (16, 6)
            if cfg["beta_one"]:
                beta = 1.0
            else:
                tot = past.sum(axis=0)
                n = tot[0]
                beta = (tot[5] - tot[1] * tot[2] / n) / (tot[3] - tot[1] ** 2 / n)
            sigma = np.zeros(16)
            sd_y = np.zeros(16)
            sd_x = np.zeros(16)
            for s in range(16):
                n = past[s, 0]
                sigma[s] = math.sqrt(max((past[s, 4] - 2 * beta * past[s, 5] + beta * beta * past[s, 3]) / n, 0.0))
                sd_y[s] = math.sqrt(past[s, 4] / n)
                sd_x[s] = math.sqrt(past[s, 3] / n)
            z = np.zeros(481)
            for j in range(481):
                z[j] = (y[d, j] - beta * x[d, j]) / sigma[slot_of(j)]
            label = day.strftime("%Y-%m-%d")
            if label in early:
                flat = 310
                last_entry = 295
            else:
                flat = 475
                last_entry = 450
            we = cfg["end"]
            if last_entry < we:
                we = last_entry
            k = cfg["k"]
            sgn = cfg["s"]
            t8 = day.value + 8 * 3600 * SEC
            j = cfg["start"]
            armed = True
            while j < we:
                if armed:
                    j0 = -1
                    for jj in range(j, we):
                        if sgn * z[jj] > k:
                            j0 = jj
                            break
                    if j0 < 0:
                        break
                    # signal
                    sl = slot_of(j0)
                    m0 = j0 - J_FIRST
                    true_nq = p_nq[d, m0] * TICK - off_nq[d]
                    true_es = p_es[d, m0] * TICK - off_es[d]
                    hedge = beta
                    b = int(np.clip(np.rint(hedge * 4 * 2.0 * true_nq / (5.0 * true_es)), 1, 10))
                    leader_nq = abs(y[d, j0]) / sd_y[sl] >= abs(x[d, j0]) / sd_x[sl]
                    anc_nq = p_nq[d, m0 - h]
                    anc_es = p_es[d, m0 - h]
                    tanc_nq = anc_nq * TICK - off_nq[d]
                    tanc_es = anc_es * TICK - off_es[d]
                    e_nq = next_open(ts_nq, op_nq, t8 + j0 * 60 * SEC + SEC)
                    e_es = next_open(ts_es, op_es, t8 + j0 * 60 * SEC + SEC)
                    if cfg["target"] == "zero":
                        level = 0.0
                    else:
                        level = k / 2.0
                    jd = flat
                    if cfg["hold"] is not None:
                        if j0 + cfg["hold"] < jd:
                            jd = j0 + cfg["hold"]
                    for jj in range(j0 + 1, jd + 1):
                        mm = jj - J_FIRST
                        za = (math.log1p((p_nq[d, mm] - anc_nq) * TICK / tanc_nq)
                              - beta * math.log1p((p_es[d, mm] - anc_es) * TICK / tanc_es)) / sigma[sl]
                        if sgn * za <= level:
                            jd = jj
                            break
                    x_nq = next_open(ts_nq, op_nq, t8 + jd * 60 * SEC + SEC)
                    x_es = next_open(ts_es, op_es, t8 + jd * 60 * SEC + SEC)
                    pnl_nq = -sgn * 2.0 * (x_nq - e_nq) - 4 * (2 * 0.5 + 1.5)
                    pnl_es = sgn * 1.25 * b * (x_es - e_es) - b * (2 * 1.25 + 1.5)
                    if cfg["trade"] == "pair":
                        pnl = pnl_nq + pnl_es
                    else:
                        if leader_nq:
                            pnl = pnl_nq
                        else:
                            pnl = pnl_es
                    rows.append({"cell": cfg["cell"], "date": label, "j0": j0, "exit_min": jd, "b": b,
                                 "leader_nq": int(leader_nq), "pnl_hand": pnl})
                    j = jd
                    armed = False
                else:
                    jr = -1
                    for jj in range(j, we):
                        if sgn * z[jj] <= k:
                            jr = jj
                            break
                    if jr < 0:
                        break
                    j = jr + 1
                    armed = True
        print(cfg["cell"], "hand trades:", sum(1 for r in rows if r["cell"] == cfg["cell"]), flush=True)

    hand = pd.DataFrame(rows)
    proj = pd.read_csv(os.path.join(_paths.OUT, "validation_trades.csv"))
    proj = proj[proj["cell"].isin([c["cell"] for c in CONFIGS])]
    proj = proj[["cell", "period", "date", "j0", "exit_min", "b", "leader_nq", "pnl"]].rename(columns={"pnl": "pnl_project"})
    proj["j0"] = proj["j0"].astype(int)
    m = hand.merge(proj, on=["cell", "date", "j0"], how="outer", suffixes=("_hand", "_project"), indicator=True)
    m["same_pnl"] = (m["pnl_hand"] - m["pnl_project"]).abs() < 1e-6
    m.to_csv(os.path.join(_paths.OUT, "independent_check.csv"), index=False, float_format="%.4f")
    for cell, g in m.groupby("cell"):
        both = g["_merge"] == "both"
        print(cell, "| trades hand", int(g["pnl_hand"].notna().sum()), "| project", int(g["pnl_project"].notna().sum()),
              "| matched", int(both.sum()), "| same PnL", int(g.loc[both, "same_pnl"].sum()),
              "| total hand %.2f project %.2f" % (g["pnl_hand"].sum(), g["pnl_project"].sum()))


if __name__ == "__main__":
    main()
