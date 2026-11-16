"""
Step e02: simulate every variant x candle x stop x flat x target, on discovery + validation days only.
The hold-out (2026-06-24 ->) is NOT computed.

Output: WORK/grid.npz (r, r_mirror, direction, days) and WORK/groups.csv (one row per group).
A group = traded market x variant (with k) x candle x follow/fade. Fade = mirror of follow.
"""
import os
import time

import numpy as np
import pandas as pd

import _paths
import core


def main():
    t0 = time.time()
    markets, days = core.build_markets(_paths.DISCOVERY[0], _paths.VALIDATION[1])
    print("common days", len(days), days[0].date(), days[-1].date(), round(time.time() - t0), "s", flush=True)
    feats = core.features(markets)
    rows = []
    r_list = []
    rm_list = []
    d_list = []
    for x_key in ["NQ", "ES"]:
        mk = markets[x_key]
        for variant, k, tf, en in core.variant_entries(markets, feats, x_key):
            r_act, r_mir = core.run_entries(mk, en)
            for fade in [False, True]:
                if fade:
                    rows.append({"market": x_key, "variant": variant, "k": k, "tf": tf, "mode": "fader"})
                    d_list.append(-en.direction)
                    r_list.append(r_mir)
                    rm_list.append(r_act)
                else:
                    rows.append({"market": x_key, "variant": variant, "k": k, "tf": tf, "mode": "suivre"})
                    d_list.append(en.direction.copy())
                    r_list.append(r_act)
                    rm_list.append(r_mir)
            print(x_key, variant, k, tf, "signals", int(np.sum(en.direction != 0)), round(time.time() - t0), "s", flush=True)
    groups = pd.DataFrame(rows)
    groups.to_csv(os.path.join(_paths.WORK, "groups.csv"), index_label="group")
    np.savez_compressed(os.path.join(_paths.WORK, "grid.npz"), r=np.stack(r_list), r_mirror=np.stack(rm_list),
                        direction=np.stack(d_list), days=days.values.astype("datetime64[ns]").astype(np.int64))
    feat_df = pd.DataFrame({"day": days})
    for key in feats:
        name = "_".join([str(x) for x in key])
        feat_df[name] = feats[key]
    feat_df.to_csv(os.path.join(_paths.WORK, "features.csv"), index=False)
    print("groups", len(groups), "done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
