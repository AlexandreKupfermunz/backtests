"""
Step l01: leader grid on discovery + validation days (the hold-out is not computed), plus the
descriptive numbers of the pre-registration (discovery only).

Outputs: WORK/leader_grid.npz, WORK/leader_groups.csv, results/nq_es/leader_descriptive.csv
"""
import os
import time

import numpy as np
import pandas as pd

import _paths
import core
import leader


def main():
    t0 = time.time()
    markets, days = core.build_markets(_paths.DISCOVERY[0], _paths.VALIDATION[1], tfs=leader.TFS)
    disc = np.asarray((days >= _paths.DISCOVERY[0]) & (days <= _paths.DISCOVERY[1]))
    print("common days", len(days), round(time.time() - t0), "s", flush=True)
    rows = []
    r_list = []
    rm_list = []
    d_list = []
    desc = []
    for leader_key, traded_key in leader.PAIRS:
        mx = markets[traded_key]
        for tf in leader.TFS:
            sig = leader.Signal(markets, leader_key, traded_key, tf)
            r_act, r_mir = leader.run_signal(mx, sig)
            for name in leader.FILTERS:
                m = sig.mask(name)
                d = np.where(m, sig.direction, 0).astype(np.int64)
                for mode in ["suivre", "fader"]:
                    rows.append({"leader": leader_key, "traded": traded_key, "tf": tf, "filter": name, "mode": mode})
                    if mode == "suivre":
                        d_list.append(d)
                        r_list.append(r_act)
                        rm_list.append(r_mir)
                    else:
                        d_list.append(-d)
                        r_list.append(r_mir)
                        rm_list.append(r_act)
                in_disc = m & disc
                rate, n = leader.follow_rate(mx, sig, in_disc)
                median_room = np.nan
                fail_share = np.nan
                if np.any(in_disc):
                    median_room = float(np.median(sig.room[in_disc]))
                    fail_share = float(np.mean(sig.fail_ns[in_disc] < leader.NO_TIME))
                desc.append({"leader": leader_key, "traded": traded_key, "tf": tf, "filter": name,
                             "discovery days": int(np.sum(in_disc)),
                             "X touches its edge on the leader side first (share)": rate,
                             "median room at entry (box fraction)": median_room,
                             "leader fails before 15:55 (share)": fail_share})
            print(leader_key, "->", traded_key, tf, "signals", int(np.sum(sig.direction != 0)),
                  round(time.time() - t0), "s", flush=True)
    groups = pd.DataFrame(rows)
    groups.to_csv(os.path.join(_paths.WORK, "leader_groups.csv"), index_label="group")
    np.savez(os.path.join(_paths.WORK, "leader_grid.npz"), r=np.stack(r_list), r_mirror=np.stack(rm_list),
             direction=np.stack(d_list), days=days.values.astype("datetime64[ns]").astype(np.int64))
    desc = pd.DataFrame(desc)
    desc.to_csv(os.path.join(_paths.OUT, "leader_descriptive.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    print(desc[desc["filter"].isin(["all", "room_big", "room_small"])].round(3).to_string(index=False))
    print("done", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
