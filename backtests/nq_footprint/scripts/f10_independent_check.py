"""
Step f10: independent check of the config kept "a surveiller" (selection F_imbalances|long, sig 2876).
Recoded BY HAND from the NQ bars, without lib/ and without pre_open/, then compared trade by trade with
results/validation_trades.csv (project code), on discovery and validation days.

Rule (from signal_configs.csv and exit_ids.csv, written here in plain words):
    candle 2 min, close between 11:00 and 14:00 New York (half days: until 12:55)
    footprint rows of 1 tick, volume of each range bar spread along its path O -> far extreme -> C (method M2)
    POC (max volume, tie -> closest to the middle, then lower) strictly under min(O, C)
    value area 80 % (from the POC, add the bigger neighbour row, tie -> above) with its top under min(O, C)
    at least 3 SELL imbalances in the candle: bid(i) >= 3 x ask(i + 1) and bid(i) >= 10
    LONG at the first bar starting at close + 1 s, open + 1 tick
    target = entry + 0.5 ATR, stop = entry - 3 ATR (ATR = mean of the last 14 true ranges of 2 min candles)
    target filled if a bar's high passes it by 1 tick ; stop filled at min(stop, bar open) - 1 tick ; flat 15:55
    one position at a time
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths

SEC = 1_000_000_000
MIN = 60 * SEC


def read(col):
    return pq.read_table(_paths.NQ_BARS, columns=[col]).column(col).to_numpy()


def bar_weights(o, h, l, c):
    """Weights of the 5 levels l .. l + 4 for each bar (path method)."""
    n = len(o)
    lev = l[:, None] + np.arange(5)[None, :]
    w = np.zeros((n, 5))
    up = (c == h) & (o >= l) & (o <= h)
    dn = (c == l) & (c != h) & (o >= l) & (o <= h)
    other = ~(up | dn)
    w_up = ((lev >= l[:, None]) & (lev <= o[:, None])).astype(float) + ((lev > l[:, None]) & (lev <= h[:, None])).astype(float)
    w_dn = ((lev >= o[:, None]) & (lev <= h[:, None])).astype(float) + ((lev >= l[:, None]) & (lev < h[:, None])).astype(float)
    w[up] = w_up[up]
    w[dn] = w_dn[dn]
    w[other] = 1.0
    w = w * (lev <= h[:, None])
    return w / w.sum(axis=1, keepdims=True)


def main():
    ts = read("ts")
    o = read("o").astype(np.int64)
    h = read("h").astype(np.int64)
    l = read("l").astype(np.int64)
    c = read("c").astype(np.int64)
    bv = read("bv").astype(np.float64)
    av = read("av").astype(np.float64)
    days = pd.read_csv(os.path.join(_paths.WORK, "nq_days.csv"))
    days = days[days["kept"] & (days["trade_date"] >= _paths.DISCOVERY[0]) & (days["trade_date"] <= _paths.VALIDATION[1])]
    rows = []
    for _, day in days.iterrows():
        d0 = int(day["day_ns"])
        early = bool(day["early_close"])
        flat_t = d0 + int(day["flat_min"]) * MIN
        # candles from 18:00 for the ATR
        trs = []
        prev_c = None
        atr_at = {}
        start0 = d0 - 6 * 3600 * SEC
        for k in range(660):
            a = int(np.searchsorted(ts, start0 + k * 2 * MIN))
            b = int(np.searchsorted(ts, start0 + (k + 1) * 2 * MIN))
            if b <= a:
                continue
            H = int(h[a:b].max())
            L = int(l[a:b].min())
            C = int(c[b - 1])
            if prev_c is None:
                tr = H - L
            else:
                tr = max(H, prev_c) - min(L, prev_c)
            trs.append(tr)
            prev_c = C
            if len(trs) >= 14:
                atr_at[k] = float(np.mean(trs[-14:]))
        last_exit = -1
        for k in range(660):
            close_t = start0 + (k + 1) * 2 * MIN
            close_min = (close_t - d0) // MIN
            if close_min < 11 * 60 or close_min >= 14 * 60:
                continue
            if early and close_min > 12 * 60 + 55:
                continue
            if (close_t - d0) // SEC < last_exit:
                continue
            a = int(np.searchsorted(ts, close_t - 2 * MIN))
            b = int(np.searchsorted(ts, close_t))
            if b <= a or k not in atr_at:
                continue
            O = int(o[a])
            C = int(c[b - 1])
            H = int(h[a:b].max())
            L = int(l[a:b].min())
            nlev = H - L + 1
            bid = np.zeros(nlev + 5)
            ask = np.zeros(nlev + 5)
            w = bar_weights(o[a:b], h[a:b], l[a:b], c[a:b])
            idx = (l[a:b] - L)[:, None] + np.arange(5)[None, :]
            np.add.at(bid, idx, w * bv[a:b, None])
            np.add.at(ask, idx, w * av[a:b, None])
            bid = bid[:nlev]
            ask = ask[:nlev]
            vol = bid + ask
            # POC
            best = vol.max()
            cands = np.flatnonzero(np.abs(vol - best) <= 1e-9)
            dist = np.abs(2 * (L + cands) - (H + L))
            poc = int(cands[np.lexsort((cands, dist))[0]])
            body_lo = min(O, C)
            if not (L + poc < body_lo):
                continue
            # value area 80 %
            lo = poc
            hi = poc
            acc = vol[poc]
            total = vol.sum()
            while acc < 0.8 * total - 1e-9:
                up = -1.0
                dn = -1.0
                if hi + 1 < nlev:
                    up = vol[hi + 1]
                if lo - 1 >= 0:
                    dn = vol[lo - 1]
                if up < 0 and dn < 0:
                    break
                if up >= dn:
                    hi += 1
                    acc += up
                else:
                    lo -= 1
                    acc += dn
            if not (L + hi < body_lo):
                continue
            n_sell = 0
            for i in range(nlev - 1):
                if bid[i] >= 10 and bid[i] >= 3 * ask[i + 1]:
                    n_sell += 1
            if n_sell < 3:
                continue
            # trade
            e = int(np.searchsorted(ts, close_t + SEC))
            E = int(o[e]) + 1
            atr = atr_at[k]
            tp = E + max(1, int(round(0.5 * atr)))
            sl = E - max(1, int(round(3.0 * atr)))
            f = int(np.searchsorted(ts, flat_t + SEC))
            x = None
            for i in range(e, f):
                if l[i] <= sl:
                    x = (i, min(int(o[i]), sl) - 1)
                    break
                if h[i] >= tp + 1:
                    x = (i, tp)
                    break
            if x is None:
                x = (f, int(o[f]) - 1)
            pnl = (x[1] - E) * 0.25 - 0.75
            last_exit = (int(ts[x[0]]) - d0) // SEC
            rows.append({"date": day["trade_date"], "close_s": int((close_t - d0) // SEC), "pnl_hand": pnl,
                         "exit_s_hand": last_exit})
    hand = pd.DataFrame(rows)
    proj = pd.read_csv(os.path.join(_paths.OUT, "validation_trades.csv"))
    proj = proj[proj["cell"] == "F_imbalances|long"][["period", "date", "close_s", "exit_s", "pnl"]]
    m = hand.merge(proj, on=["date", "close_s"], how="outer", indicator=True)
    m["same_pnl"] = (m["pnl_hand"] - m["pnl"]).abs() < 1e-9
    m.to_csv(os.path.join(_paths.OUT, "independent_check.csv"), index=False, float_format="%.4f")
    both = m["_merge"] == "both"
    print("hand", int(m["pnl_hand"].notna().sum()), "| project", int(m["pnl"].notna().sum()), "| matched", int(both.sum()),
          "| same PnL", int(m.loc[both, "same_pnl"].sum()), "| same exit time", int((m.loc[both, "exit_s_hand"] == m.loc[both, "exit_s"]).sum()),
          "| total hand %.2f project %.2f" % (m["pnl_hand"].sum(), m["pnl"].sum()))


if __name__ == "__main__":
    main()
