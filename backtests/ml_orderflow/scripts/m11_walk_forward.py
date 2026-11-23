"""
Step m11: walk-forward on the discovery days only.
6 blocks of days; for block b = 2..6 the models are trained on blocks 1..b-1 minus their last day
(embargo) and predict block b. 4 targets x 2 sides = 8 models per block.
Output: data_cache/oof_<market>.npz  pred[8, n_disc_events] (NaN in block 1), block[n_disc_events]
        results/feature_importance_<market>.csv (gain, summed over blocks)
Run:  python3 m11_walk_forward.py NQ
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import common as C
import exits
import model


def target_ids(market):
    cfgs = exits.make_configs(market)
    by_name = {c["name"]: c["id"] for c in cfgs}
    out = []
    for t in ["T1", "T2", "T3", "T4"]:
        out.append(by_name[model.TARGETS[market][t]])
    return out


def main():
    market = sys.argv[1]
    t_start = time.time()
    F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"))
    disc = (F.period == 0).values
    X = F.loc[disc, [c for c in F.columns if c not in ["t0", "day", "period"]]].reset_index(drop=True)
    feat_names = list(X.columns)
    X = X.values.astype(np.float32)
    day = F.day.values[disc]
    L = np.load(os.path.join(C.WORK, "labels_" + market + C.SUFFIX + ".npz"))["gross"]
    tid = target_ids(market)
    Y = np.zeros((8, disc.sum()), dtype=np.float64)
    for i, k in enumerate(tid):
        Y[2 * i] = L[0, disc, k]          # long
        Y[2 * i + 1] = L[1, disc, k]      # short
    del L
    blocks = model.blocks_of_days(np.unique(day))
    block_of_event = np.zeros(len(day), dtype=np.int8)
    for b, days_b in enumerate(blocks):
        block_of_event[np.isin(day, days_b)] = b
    pred = np.full((8, len(day)), np.nan, dtype=np.float32)
    importance = np.zeros((8, len(feat_names)))
    for b in range(1, model.N_BLOCKS):
        train_days = np.concatenate(blocks[:b])[:-1]          # embargo: drop the last day
        tr = np.isin(day, train_days)
        te = block_of_event == b
        for i in range(8):
            p, m = model.fit_predict(X[tr], Y[i, tr], day[tr], X[te])
            pred[i, te] = p
            importance[i] += m.booster_.feature_importance(importance_type="gain")
        print(market, "block", b + 1, "train events", int(tr.sum()), "test events", int(te.sum()),
              "seconds", round(time.time() - t_start), flush=True)
    np.savez(os.path.join(C.WORK, "oof_" + market + C.SUFFIX + ".npz"), pred=pred, block=block_of_event, day=day,
             target_ids=np.array(tid))
    names = []
    for t in ["T1", "T2", "T3", "T4"]:
        for side in ["long", "short"]:
            names.append(t + "_" + side)
    imp = pd.DataFrame(importance.T, index=feat_names, columns=names)
    imp["total_share"] = imp.sum(axis=1) / imp.values.sum()
    imp.sort_values("total_share", ascending=False).to_csv(os.path.join(C.RESULTS, "feature_importance_" + market + C.SUFFIX + ".csv"))
    print("done", round(time.time() - t_start))


if __name__ == "__main__":
    main()
