"""
Step m16 (preregistered for the 60-minute study, BEFORE validation): delay test.
The frozen selection and the 3 best settings of the extended grid (discovery, out-of-fold) are
simulated again with the order reaching the market 1 s, 5 s and 30 s after the event (instead of
100 ms). Same decisions (same predictions), exits simulated again from the delayed entry.
FRAGILE if the selected setting keeps less than half of its mean $ per day with 1 s.
Output: results/<h>/delay_test_<market>.csv
Run:  MLOF_HORIZON=60min python3 m16_delay_test.py NQ
"""
import json
import os
import sys

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import evaluate as EV
import exits

DELAYS_MS = [C.ENTRY_DELAY_MS, 1000, 5000, 30000]


def main():
    market = sys.argv[1]
    with open(os.path.join(C.RESULTS, "selection_" + market + C.SUFFIX + ".json")) as fh:
        sel = json.load(fh)["selected"]
    settings = []
    if sel is not None:
        settings.append(("frozen selection", sel["signal"], sel["contract"], float(sel["theta"]), sel["exit"]))
    ext = pd.read_csv(os.path.join(C.RESULTS, "extended_grid_" + market + C.SUFFIX + ".csv"))
    ext = ext[ext.trades >= C.MIN_TRADES_SELECTION].sort_values("t", ascending=False).head(3)
    for _, r in ext.iterrows():
        settings.append(("for information", r.signal, r.contract, float(r.theta), r.exit))
    sess = data.load_session(market)
    ts = sess["ts"]
    z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
    oof = dict(np.load(os.path.join(C.WORK, "oof_" + market + C.SUFFIX + ".npz")))
    disc_idx = np.flatnonzero(z["period"] == 0)
    te = oof["block"] >= 1
    ev = disc_idx[te]
    pred = oof["pred"][:, te]
    j0 = z["entry_idx"][ev].astype(np.int64)
    day = z["day"][ev]
    day_end = sess["day_end"][day]
    t_ev = ts[j0]
    days_u, day_pos = np.unique(day, return_inverse=True)
    n_days = len(days_u)
    by_name = {c["name"]: c for c in exits.make_configs(market)}
    names = sorted(set(s[4] for s in settings))
    arr = exits.config_arrays([by_name[n] for n in names])
    labels = {}
    for dl in DELAYS_MS:
        jd = np.searchsorted(ts, t_ev + dl * 1_000_000, side="left")
        jd = np.maximum(jd, j0)
        jd = np.minimum(jd, day_end - 1)
        g, ex = exits.simulate(sess, jd, day_end, arr)
        ex = ex.astype(np.int64) + ((ts[jd] - t_ev) // 100_000_000)[None, :, None]
        labels[dl] = (g.astype(np.float64), ex)
    rows = []
    ii = np.arange(len(ev))
    for kind, sig, ct, th, exn in settings:
        ti = int(sig[1]) - 1
        pl = pred[2 * ti]
        ps = pred[2 * ti + 1]
        side = np.where(pl >= ps, 0, 1)
        cm = C.commission_ticks(ct)
        usd = C.TICK_USD[ct]
        take = (np.maximum(pl, ps) - cm) > th
        k = names.index(exn)
        base = None
        for dl in DELAYS_MS:
            g, ex = labels[dl]
            R, O, N = EV.schedule(take, day_pos, t_ev, ex[side, ii, k], g[side, ii, k], g[1 - side, ii, k], n_days)
            Rd = (R - cm * N) * usd
            if base is None:
                base = Rd.mean()
            rows.append({"kind": kind, "setting": f"{sig} {ct} th{th} | {exn}", "delay_ms": dl, "trades": int(N.sum()),
                         "net_ticks_per_trade": round(R.sum() / max(N.sum(), 1) - cm, 2),
                         "usd_per_day": round(Rd.mean(), 1), "t": round(EV.t_stat(Rd), 2),
                         "share_of_base_mean": round(Rd.mean() / base, 2) if base and base > 0 else np.nan})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(C.RESULTS, "delay_test_" + market + C.SUFFIX + ".csv"), index=False)
    print(res.to_string(index=False))
    if sel is not None:
        r1 = res[(res.kind == "frozen selection") & (res.delay_ms == 1000)].iloc[0]
        if r1.share_of_base_mean != r1.share_of_base_mean or r1.share_of_base_mean < 0.5:
            print("FROZEN SELECTION: FRAGILE (keeps less than half of its mean with 1 s)")
        else:
            print("FROZEN SELECTION: not fragile at 1 s")


if __name__ == "__main__":
    main()
