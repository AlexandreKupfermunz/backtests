"""
Step m08: independent check of the best discovery config of the midday study, recoded BY HAND
(no lib/, no m_signals, no midday_candles.npz), then compared trade by trade with results/validation_trades.csv.

Config (cell up|reversal|exact, sig 427, frozen in selection.json):
    candle of 2 min closing from 11:00 to 14:00 (half days: until 12:54), ATR > 0, volume > 0
    candle delta >= 21.07 % of the candle volume  AND  close > open
    AND number of range bars >= 1.0414 x the mean of the 20 previous non-empty candles
    -> SHORT at the first bar starting at close + 1 s, at its open - 1 tick
    target 10 points (filled if the price goes 1 tick below), stop 30 points (fill max(stop, open) + 1 tick),
    stop first if both in the same step, flat 15:55 (13:10 half days) at the next open + 1 tick
    one position at a time
Price path: second grid, with the same rules as the pseudo bars of m01 (variant 2, delta 1), written again here.
"""
import os

import numpy as np
import pandas as pd

import _mpaths
import _paths

SEC = 1_000_000_000
DPCT_MIN = 0.2107
ACT_MIN = 1.0414
TP = 40
SL = 120


def path_steps(nxt, lst, j0, j_end):
    """Yields (j, kind, open, high, low): kind 0 = price at second j, kind 1 = move from second j to j + 1."""
    for j in range(j0, j_end):
        p = int(nxt[j])
        yield j, 0, p, p, p
        if j + 1 >= len(nxt):
            continue
        a = int(nxt[j])
        b = int(nxt[j + 1])
        hi = max(a, b)
        lo = min(a, b)
        if lst[j + 1] != lst[j]:
            hi = max(hi, int(lst[j + 1]))
            lo = min(lo, int(lst[j + 1]))
        if b > a:
            lo = min(lo, b - 5)
        elif b < a:
            hi = max(hi, b + 5)
        yield j, 1, a, hi, lo


def main():
    c = np.load(os.path.join(_paths.WORK, "nq_candles.npz"))
    z = np.load(_mpaths.SECONDS_FILE)
    mi = np.load(_mpaths.MINUTES_FILE)
    nxt_all = z["next"]
    lst_all = z["last"]
    row_of_day = {int(d): i for i, d in enumerate(mi["days"])}
    days = pd.DatetimeIndex(c["days_ns"].astype("datetime64[ns]"))
    out = []
    for d in range(len(days)):
        day = days[d].strftime("%Y-%m-%d")
        if not (_paths.DISCOVERY[0] <= day <= _paths.VALIDATION[1]):
            continue
        day0 = int(c["days_ns"][d])
        if day0 not in row_of_day:
            continue
        nxt = nxt_all[row_of_day[day0]]
        lst = lst_all[row_of_day[day0]]
        base = c["base"][d]
        early = bool(c["early"][d])
        flat_min = int(c["flat_min"][d])
        j_flat = (flat_min * 60 + 1) - 8 * 3600
        last_exit = -1
        for k in range(base.shape[0]):
            close_min = 18 * 60 + (k + 1) * 2 - 24 * 60
            if close_min < 11 * 60 or close_min >= 14 * 60:
                continue
            if early and close_min > 12 * 60 + 55:
                continue
            O, C, V, D, NB = base[k, 1], base[k, 4], base[k, 5], base[k, 6], base[k, 7]
            atr = c["atr"][d, k]
            if not (np.isfinite(O) and np.isfinite(atr) and atr > 0 and V > 0):
                continue
            if close_min * 60 < last_exit:
                continue
            if not (C > O):
                continue
            if D / V < DPCT_MIN - 1e-9:
                continue
            prev = base[:k, 7]
            prev = prev[np.isfinite(prev)]
            if len(prev) < 20:
                continue
            if NB / np.mean(prev[-20:]) < ACT_MIN - 1e-9:
                continue
            j_e = close_min * 60 + 1 - 8 * 3600
            E = int(nxt[j_e]) - 1
            stop = E + SL
            target = E - TP
            px = None
            j_x = None
            for j, kind, o, hi, lo in path_steps(nxt, lst, j_e, j_flat):
                if hi >= stop:
                    px = max(stop, o) + 1
                    j_x = j
                    break
                if lo <= target - 1:
                    px = target
                    j_x = j
                    break
            if px is None:
                px = int(nxt[j_flat]) + 1
                j_x = j_flat
            pnl = -(px - E) * 0.25 - 0.75
            last_exit = 8 * 3600 + j_x
            out.append({"date": day, "close_s": close_min * 60, "exit_s_hand": last_exit, "pnl_hand": pnl})
    hand = pd.DataFrame(out)
    proj = pd.read_csv(os.path.join(_mpaths.M_OUT, "validation_trades.csv"))
    proj = proj[proj["cell"] == "up|reversal|exact"][["period", "date", "close_s", "exit_s", "pnl"]]
    m = hand.merge(proj, on=["date", "close_s"], how="outer", indicator=True)
    both = m["_merge"] == "both"
    m["same_pnl"] = (m["pnl_hand"] - m["pnl"]).abs() < 1e-9
    m.to_csv(os.path.join(_mpaths.M_OUT, "independent_check.csv"), index=False, float_format="%.4f")
    print("hand", int(m["pnl_hand"].notna().sum()), "| project", int(m["pnl"].notna().sum()), "| matched",
          int(both.sum()), "| same PnL", int(m.loc[both, "same_pnl"].sum()), "| same exit time",
          int((m.loc[both, "exit_s_hand"] == m.loc[both, "exit_s"]).sum()),
          "| total hand %.2f project %.2f" % (m["pnl_hand"].sum(), m["pnl"].sum()))


if __name__ == "__main__":
    main()
