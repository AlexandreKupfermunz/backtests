"""
Step m08: size of the effects in TICKS (discovery only).
For a few features: mean move of the next 180 s (from P0, no costs) by decile of the feature,
and the same in the direction of the last 10 bars (to test "effort / result" of Alexandre's feature 1:
lots of volume per tick of move = absorption -> reversal?).
Daily averages first (each day weighs the same), then the mean over days.
Output: results/deciles_<market>.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import common as C

FEATS = ["move_rel_10", "delta_rel_5", "net_imb_5", "cusum_side", "gap_p0"]
DIR_FEATS = ["vol_per_tick_10", "askvol_per_tick_10", "bidvol_per_tick_10", "vol_per_tick_50", "n_buy_imb_10", "speed_10"]


def by_decile(x, y, day):
    df = pd.DataFrame({"x": x, "y": y, "day": day}).dropna()
    df["q"] = pd.qcut(df.x.rank(method="first"), 10, labels=False)
    per = df.groupby(["q", "day"]).y.mean().groupby("q")
    return per.mean().round(2), (per.mean() / per.std() * np.sqrt(per.count())).round(1)


def main():
    rows = []
    for market in ["NQ", "ES"]:
        z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
        F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"))
        disc = z["period"] == 0
        F = F[disc].reset_index(drop=True)
        y = z["px_at"][disc, 3].astype(float)
        day = z["day"][disc]
        print(market, "mean next 180 s move by decile (ticks, from P0, no cost)")
        for f in FEATS:
            m, t = by_decile(F[f].values, y, day)
            print(f"  {f:22s}", list(m.values), " t of d1/d10:", t.iloc[0], t.iloc[-1])
            for q in range(len(m)):
                rows.append({"market": market, "feature": f, "target": "move_180", "decile": q, "mean_ticks": m.iloc[q], "t": t.iloc[q]})
        sign = np.sign(F["move_10"].values)
        y_dir = y * sign
        print(market, "move of the next 180 s IN THE DIRECTION of the last 10 bars, by decile")
        for f in DIR_FEATS:
            m, t = by_decile(F[f].values, y_dir, day)
            print(f"  {f:22s}", list(m.values), " t of d1/d10:", t.iloc[0], t.iloc[-1])
            for q in range(len(m)):
                rows.append({"market": market, "feature": f, "target": "move_180_in_dir_of_move_10", "decile": q, "mean_ticks": m.iloc[q], "t": t.iloc[q]})
    pd.DataFrame(rows).to_csv(os.path.join(C.RESULTS, "deciles.csv"), index=False)


if __name__ == "__main__":
    main()
