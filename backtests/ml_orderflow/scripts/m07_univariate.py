"""
Step m07: first look at labels and features, DISCOVERY days only (validation and hold-out untouched).

1. Label baseline: fixed TP = SL = k ticks, long and short on every event, with the fill rules
   (entry = P0 + 1 tick, TP must trade 1 tick through, stop first when both in the same bar,
   stop filled at min(stop, bar open) - 1 tick, time exit at 180 s with 1 tick of slippage).
   Without a signal, long and short together should lose about the costs. This tells us the bar
   every model must clear.
2. For every feature: Spearman correlation with the move of the next 60 s and 180 s
   (px_at, ticks from P0), computed day by day. We report the mean over days and its t
   (mean / std * sqrt(days)), so one crazy day (April 2025) cannot dominate.
Output: results/label_baseline_<market>.csv, results/univariate_<market>.csv
Run:  python3 m07_univariate.py
"""
import os

import numpy as np
import pandas as pd

import _paths
import common as C
import data

KS = [4, 8, 12, 16, 24, 32, 48, 60]


def fixed_exit(z, o_entry_rel, k, s, side):
    """Gross result in ticks per event for TP k / SL s. o_entry_rel(e, off) = open of bar j0+off - P0."""
    n = len(z["entry_idx"])
    if side == 1:
        tp_bar = z["up_off"][:, k + 1].astype(np.int64)        # level P0 + k + 2
        sl_bar = z["dn_off"][:, s - 2].astype(np.int64)        # level P0 - (s - 1)
    else:
        tp_bar = z["dn_off"][:, k + 1].astype(np.int64)
        sl_bar = z["up_off"][:, s - 2].astype(np.int64)
    out = np.empty(n)
    tp_first = (tp_bar >= 0) & ((sl_bar < 0) | (tp_bar < sl_bar))
    stopped = (sl_bar >= 0) & ~tp_first
    timed = ~tp_first & ~stopped
    out[tp_first] = k
    # stop: long entry E = P0 + 1, stop level E - s = P0 + 1 - s, fill = min(level, open) - 1
    idx = np.flatnonzero(stopped)
    op = o_entry_rel(idx, sl_bar[idx])
    if side == 1:
        fill = np.minimum(1 - s, op) - 1
        out[idx] = fill - 1
    else:
        fill = np.maximum(-1 + s, op) + 1
        out[idx] = -1 - fill
    px = z["px_at"][:, 3].astype(np.float64)
    if side == 1:
        out[timed] = (px[timed] - 1) - 1
    else:
        out[timed] = -1 - (px[timed] + 1)
    return out, tp_first.mean(), stopped.mean()


def main():
    for market in ["NQ", "ES"]:
        sess = data.load_session(market)
        z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
        disc = z["period"] == 0
        for key in ["entry_idx", "day", "up_off", "dn_off", "px_at", "cusum_side", "p0"]:
            z[key] = z[key][disc]
        o = sess["o"].astype(np.int64)
        j0 = z["entry_idx"].astype(np.int64)
        p0 = z["p0"].astype(np.int64)

        def o_entry_rel(idx, off):
            return o[j0[idx] + off] - p0[idx]

        rows = []
        n_days = len(np.unique(z["day"]))
        for k in KS:
            for side in [1, -1]:
                g, p_tp, p_sl = fixed_exit(z, o_entry_rel, k, k, side)
                per_day = pd.Series(g).groupby(z["day"]).sum()
                for contract in C.CONTRACTS[market]:
                    net = g - C.commission_ticks(contract)
                    rows.append({"market": market, "contract": contract, "tp_sl": k, "side": side,
                                 "trades": len(g), "tp_rate": round(p_tp, 4), "stop_rate": round(p_sl, 4),
                                 "gross_ticks": round(g.mean(), 3),
                                 "net_ticks": round(net.mean(), 3),
                                 "gross_t_by_day": round(per_day.mean() / per_day.std() * np.sqrt(n_days), 2)})
        lab = pd.DataFrame(rows)
        lab.to_csv(os.path.join(C.RESULTS, "label_baseline_" + market + ".csv"), index=False)
        print(lab.to_string(index=False))

        F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"))
        F = F[F.period == 0].reset_index(drop=True)
        feat = [c for c in F.columns if c not in ["t0", "day", "period"]]
        day = z["day"]
        res = []
        for target_i, H in [(1, 60), (3, 180)]:
            y = pd.Series(z["px_at"][:, target_i].astype(np.float64))
            # global ranks (no centring inside the day, so no look into the future of the day)
            ry = y.rank(pct=True)
            ry = (ry - ry.mean()) / ry.std()
            rank_day = pd.DataFrame({"y": y, "day": day}).groupby("day")["y"].rank(pct=True)
            for f in feat:
                x = F[f]
                ok = x.notna().values
                rx = x.rank(pct=True)
                rx = (rx - rx[ok].mean()) / rx[ok].std()
                prod = (rx * ry)[ok]
                per_day = prod.groupby(day[ok]).mean()
                t_global = per_day.mean() / per_day.std() * np.sqrt(len(per_day))
                # old measure (ranks inside each day): biased for features that move with the day's level
                sub = pd.DataFrame({"x": x.groupby(day).rank(pct=True), "y": rank_day, "day": day}).dropna()
                corr = sub.groupby("day").apply(lambda g: g["x"].corr(g["y"]) if len(g) > 20 else np.nan).dropna()
                res.append({"feature": f, "horizon_s": H, "pooled_spearman": round(float(prod.mean()), 4),
                            "t_global_by_day": round(float(t_global), 2),
                            "within_day_spearman": round(float(corr.mean()), 4),
                            "t_within_day": round(float(corr.mean() / corr.std() * np.sqrt(len(corr))), 2)})
        uni = pd.DataFrame(res)
        uni["abs_t"] = uni.t_global_by_day.abs()
        uni = uni.sort_values(["horizon_s", "abs_t"], ascending=[True, False])
        uni.to_csv(os.path.join(C.RESULTS, "univariate_" + market + ".csv"), index=False)
        for H in [60, 180]:
            print(market, H, "s: top 20 by |t| (global ranks)")
            print(uni[uni.horizon_s == H].head(20).to_string(index=False))
        print(market, "distance features, both measures (180 s)")
        print(uni[(uni.horizon_s == 180) & uni.feature.str.startswith("dist_")].head(8).to_string(index=False))

if __name__ == "__main__":
    main()
