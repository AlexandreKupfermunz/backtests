"""
Step m12c (for information): where do the P&L of the best NQ settings come from?
Rebuilds the trades of a few settings (discovery blocks 2..6) and splits the $ by month,
and shows the result without the 10 best days and without April 2025.
Output: results/concentration_NQ.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import common as C
import evaluate as EV
import exits

SETTINGS = [("T3", "NQ", 2, "F2 TP48 TR24"), ("T3", "NQ", 2, "F1 TP48 SL24"), ("T3", "MNQ", 0, "F2 TP48 TR48"),
            ("T3", "NQ", 0, "F2 TP48 TR48"), ("T4", "NQ", 8, "F6 T180")]


def trades_of(market, sig, ct, th, exit_name):
    oof = dict(np.load(os.path.join(C.WORK, "oof_" + market + ".npz")))
    F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"), columns=["t0", "period", "base_pl_per_min"])
    disc = (F.period == 0).values
    lab = np.load(os.path.join(C.WORK, "labels_" + market + ".npz"))
    cfg = {c["name"]: c["id"] for c in exits.make_configs(market)}[exit_name]
    te = oof["block"] >= 1
    ti = int(sig[1]) - 1
    pl = oof["pred"][2 * ti][te]
    ps = oof["pred"][2 * ti + 1][te]
    side = np.where(pl >= ps, 0, 1)
    cm = C.commission_ticks(ct)
    take = (np.maximum(pl, ps) - cm) > th
    g = lab["gross"][:, disc, cfg][:, te].astype(float)
    ex = lab["exit_ds"][:, disc, cfg][:, te].astype(np.int64)
    t0 = F.t0.values[disc][te]
    vol = F.base_pl_per_min.values[disc][te]
    day = oof["day"][te]
    rows = []
    busy = -1
    cur = -1
    for e in range(len(t0)):
        if day[e] != cur:
            cur = day[e]
            busy = -1
        if not take[e] or t0[e] < busy:
            continue
        s = side[e]
        rows.append({"t0": pd.Timestamp(t0[e]), "day": day[e], "side": s, "gross": g[s, e], "vol": vol[e],
                     "usd": (g[s, e] - cm) * C.TICK_USD[ct]})
        busy = t0[e] + ex[s, e] * 100_000_000
    return pd.DataFrame(rows)


def main():
    out = []
    for sig, ct, th, ex in SETTINGS:
        tr = trades_of("NQ", sig, ct, th, ex)
        tr["month"] = tr.t0.dt.to_period("M").astype(str)
        per_day = tr.groupby("day").usd.sum()
        best10 = per_day.sort_values(ascending=False).head(10).sum()
        apr = tr[tr.month == "2025-04"].usd.sum()
        name = f"{sig} {ct} th{th} | {ex}"
        print(name, "trades", len(tr), "total $", round(tr.usd.sum()), "| 10 best days $", round(best10),
              "| April 2025 $", round(apr), "| long share", round((tr.side == 0).mean(), 2),
              "| median vol (ticks/min) of trades", round(tr.vol.median()))
        m = tr.groupby("month").agg(trades=("usd", "size"), usd=("usd", "sum"))
        print("   by month:", {k: (int(v.trades), int(v.usd)) for k, v in m.iterrows()})
        out.append({"setting": name, "trades": len(tr), "total_usd": tr.usd.sum(), "best10_days_usd": best10,
                    "april_2025_usd": apr, "long_share": (tr.side == 0).mean(), "median_vol": tr.vol.median()})
    F = pd.read_parquet(os.path.join(C.WORK, "features_NQ.parquet"), columns=["period", "base_pl_per_min"])
    print("median vol of all discovery events:", round(F[F.period == 0].base_pl_per_min.median()))
    pd.DataFrame(out).to_csv(os.path.join(C.RESULTS, "concentration_NQ.csv"), index=False)


if __name__ == "__main__":
    main()
