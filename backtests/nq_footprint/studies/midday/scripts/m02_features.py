"""
Step m02: measures of every 2 min candle closing from 11:00 to 14:00 (New York), and the FROZEN thresholds.

No trade result is used here: thresholds come only from the distribution of the measures on discovery days.

Measures for an UP event (the DOWN event uses the mirror: sell instead of buy, minus signs):
    footprint (rebuilt, method M2):
        imb1_3  buy diagonal imbalances in the candle, rows of 1 tick, ratio 300 %
        imb1_4  same, ratio 400 %
        imb4_3  same, rows of 1 point (4 ticks), ratio 300 %
        net1_3  buy minus sell imbalances, rows of 1 tick, ratio 300 %
    exact (from the bars, no reconstruction):
        dpct    candle delta / candle volume
    speed ("price goes up fast"):
        body    (close - open) / ATR
        move3   (close - close 3 candles before) / ATR        (6 minutes)
        act     number of range bars in the candle / mean of the 20 previous non-empty candles, with close > open
Thresholds: quantiles of the discovery days, both directions pooled.
    counts (imb, net): 50, 75, 90, 95, 98 %, rounded up, at least 1, duplicates removed
    dpct: 50, 75, 90, 95, 98 % of |dpct|
    body, move3: 50, 75, 90 % of |x| ; act: 50, 75, 90 %

Outputs: M_WORK/midday_candles.npz (one line per candle: day row, k, measures up and down)
         results/thresholds.json, results/measures_distribution.csv
"""
import json
import os

import numpy as np
import pandas as pd

import _mpaths
import _paths
import footprint as fp
from f05_outcomes import load_candles

COUNT_Q = [0.50, 0.75, 0.90, 0.95, 0.98]
SPEED_Q = [0.50, 0.75, 0.90]


def close_minute(k):
    return 18 * 60 + (k + 1) * 2 - 24 * 60


def build(cd, day_rows):
    cols = fp.feature_columns()
    nf = fp.N_ROW_FEAT
    ff = int(cd["feat_first"])
    k_list = []
    for k in range(cd["base"].shape[1]):
        cm = close_minute(k)
        if cm >= _mpaths.WIN_START_MIN and cm < _mpaths.WIN_END_MIN:
            k_list.append(k)
    rows = []
    for d in day_rows:
        base = cd["base"][d]
        nb = base[:, 7]
        early = bool(cd["early"][d])
        for k in k_list:
            if early and close_minute(k) > _mpaths.EARLY_LAST_MIN:
                continue
            O, H, L, C, V, D, NB = base[k, 1], base[k, 2], base[k, 3], base[k, 4], base[k, 5], base[k, 6], base[k, 7]
            atr = cd["atr"][d, k]
            if not (np.isfinite(O) and np.isfinite(atr) and atr > 0 and V > 0):
                continue
            f = k - ff
            feat = cd["feat"][d, f]
            b13 = feat[cols.index("c_imb_buy3")]
            s13 = feat[cols.index("c_imb_sell3")]
            b14 = feat[cols.index("c_imb_buy4")]
            s14 = feat[cols.index("c_imb_sell4")]
            b43 = feat[nf + cols.index("c_imb_buy3")]
            s43 = feat[nf + cols.index("c_imb_sell3")]
            c3 = base[k - 3, 4]
            move3 = np.nan
            if np.isfinite(c3):
                move3 = (C - c3) / atr
            prev = nb[:k][np.isfinite(nb[:k])]
            act = np.nan
            if len(prev) >= 20:
                act = NB / float(np.mean(prev[-20:]))
            rows.append((d, k, b13, s13, b14, s14, b43, s43, D / V, (C - O) / atr, move3, act))
    cols_out = ["d", "k", "buy1_3", "sell1_3", "buy1_4", "sell1_4", "buy4_3", "sell4_3", "dpct", "body", "move3",
                "act"]
    return pd.DataFrame(rows, columns=cols_out)


def up_down(df):
    """Measures in the direction of the event: column_up (UP event) and column_dn (DOWN event)."""
    out = {"d": df["d"].values.astype(np.int64), "k": df["k"].values.astype(np.int64)}
    out["imb1_3_up"] = df["buy1_3"].values
    out["imb1_3_dn"] = df["sell1_3"].values
    out["imb1_4_up"] = df["buy1_4"].values
    out["imb1_4_dn"] = df["sell1_4"].values
    out["imb4_3_up"] = df["buy4_3"].values
    out["imb4_3_dn"] = df["sell4_3"].values
    out["net1_3_up"] = df["buy1_3"].values - df["sell1_3"].values
    out["net1_3_dn"] = df["sell1_3"].values - df["buy1_3"].values
    out["dpct_up"] = df["dpct"].values
    out["dpct_dn"] = -df["dpct"].values
    out["body_up"] = df["body"].values
    out["body_dn"] = -df["body"].values
    out["move3_up"] = df["move3"].values
    out["move3_dn"] = -df["move3"].values
    out["act_up"] = np.where(df["body"].values > 0, df["act"].values, -np.inf)
    out["act_dn"] = np.where(df["body"].values < 0, df["act"].values, -np.inf)
    return out


def count_thresholds(x):
    out = []
    for q in COUNT_Q:
        v = int(np.ceil(np.nanquantile(x, q)))
        if v < 1:
            v = 1
        if v not in out:
            out.append(v)
    return out


def main():
    cd = load_candles()
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    all_rows = np.arange(len(days))
    df = build(cd, all_rows)
    df["trade_date"] = days[df["d"].values].strftime("%Y-%m-%d")
    m = up_down(df)
    np.savez(os.path.join(_mpaths.M_WORK, "midday_candles.npz"), **m)
    disc = np.asarray((days[df["d"].values] >= _paths.DISCOVERY[0]) & (days[df["d"].values] <= _paths.DISCOVERY[1]))
    thr = {}
    dist = []
    for name in ["imb1_3", "imb1_4", "imb4_3", "net1_3"]:
        x = np.concatenate([m[name + "_up"][disc], m[name + "_dn"][disc]])
        thr[name] = count_thresholds(x)
        dist.append({"measure": name, "q50": np.nanquantile(x, 0.5), "q75": np.nanquantile(x, 0.75),
                     "q90": np.nanquantile(x, 0.9), "q95": np.nanquantile(x, 0.95), "mean": np.nanmean(x),
                     "share_zero": float(np.mean(x == 0))})
    x = np.abs(m["dpct_up"][disc])
    thr["dpct"] = [round(float(np.nanquantile(x, q)), 4) for q in COUNT_Q]
    dist.append({"measure": "|dpct|", "q50": np.nanquantile(x, 0.5), "q75": np.nanquantile(x, 0.75),
                 "q90": np.nanquantile(x, 0.9), "q95": np.nanquantile(x, 0.95), "mean": np.nanmean(x)})
    for name in ["body", "move3"]:
        x = np.abs(m[name + "_up"][disc])
        thr[name] = [round(float(np.nanquantile(x, q)), 4) for q in SPEED_Q]
        dist.append({"measure": "|" + name + "|", "q50": np.nanquantile(x, 0.5), "q75": np.nanquantile(x, 0.75),
                     "q90": np.nanquantile(x, 0.9), "q95": np.nanquantile(x, 0.95), "mean": np.nanmean(x)})
    x = df["act"].values[disc]
    thr["act"] = [round(float(np.nanquantile(x, q)), 4) for q in SPEED_Q]
    dist.append({"measure": "act", "q50": np.nanquantile(x, 0.5), "q75": np.nanquantile(x, 0.75),
                 "q90": np.nanquantile(x, 0.9), "q95": np.nanquantile(x, 0.95), "mean": np.nanmean(x)})
    thr["computed_on"] = "discovery days, candles closing 11:00-14:00, both directions pooled"
    thr["candles_discovery"] = int(disc.sum())
    with open(os.path.join(_mpaths.M_OUT, "thresholds.json"), "w") as fh:
        json.dump(thr, fh, indent=1)
    pd.DataFrame(dist).to_csv(os.path.join(_mpaths.M_OUT, "measures_distribution.csv"), index=False,
                              float_format="%.4f")
    print("candles", len(df), "| discovery", int(disc.sum()))
    print(pd.DataFrame(dist).round(3).to_string(index=False))
    print(json.dumps(thr, indent=1))


if __name__ == "__main__":
    main()
