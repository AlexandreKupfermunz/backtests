"""
Step m13: validation, ONCE.
Models retrained on all discovery days (minus the last day, embargo), validation events predicted.
Settings:
    frozen selection of the main grid (results/selection_<market>.json)  -> the only real test
    for information: the best settings of the discovery (main grid best t, extended grid top t)
Verdicts (frozen): CONFIRMED if mean > 0, t > 2 and better than the opposite side;
                   A SURVEILLER if mean > 0; REJECTED otherwise.
Output: results/validation_<market>.csv, data_cache/val_pred_<market>.npz, data_cache/val_trades_<market>.csv
Run:  python3 m13_validation.py NQ
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import common as C
import evaluate as EV
import exits
import model
from m11_walk_forward import target_ids

INFO_SETTINGS = {"NQ": [("T3", "NQ", 2, "F2 TP48 TR24"), ("T3", "MNQ", 0, "F2 TP48 TR48"), ("T3", "MNQ", 0, "F2 TP48 TR60"),
                        ("T3", "MNQ", 0, "F1 TP48 SL24"), ("T3", "NQ", 2, "F1 TP48 SL24"), ("T3", "NQ", 0, "F2 TP48 TR48")],
                 "ES": [("T4", "ES", 2, "F6 T180")]}


def main():
    market = sys.argv[1]
    t_start = time.time()
    F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"))
    feat = [c for c in F.columns if c not in ["t0", "day", "period"]]
    disc = (F.period == 0).values
    val = (F.period == 1).values
    disc_days = np.unique(F.day.values[disc])
    train = disc & (F.day.values != disc_days[-1])
    X_tr = F.loc[train, feat].values.astype(np.float32)
    X_va = F.loc[val, feat].values.astype(np.float32)
    day_tr = F.day.values[train]
    lab = np.load(os.path.join(C.WORK, "labels_" + market + C.SUFFIX + ".npz"))
    gross_all = lab["gross"]
    tid = target_ids(market)
    pred = np.zeros((8, val.sum()), dtype=np.float32)
    for i, k in enumerate(tid):
        for side in [0, 1]:
            y = gross_all[side, train, k].astype(np.float64)
            p, m = model.fit_predict(X_tr, y, day_tr, X_va)
            pred[2 * i + side] = p
    print("models trained", round(time.time() - t_start), flush=True)
    t0 = F.t0.values[val]
    day = F.day.values[val]
    np.savez(os.path.join(C.WORK, "val_pred_" + market + C.SUFFIX + ".npz"), pred=pred, t0=t0, day=day)
    gross = gross_all[:, val, :].astype(np.float64)
    exit_ds = lab["exit_ds"][:, val, :].astype(np.int64)
    days_u, day_pos = np.unique(day, return_inverse=True)
    n_days = len(days_u)
    cfg_id = {c["name"]: c["id"] for c in exits.make_configs(market)}
    with open(os.path.join(C.RESULTS, "selection_" + market + C.SUFFIX + ".json")) as fh:
        sel = json.load(fh)["selected"]
    settings = []
    if sel is not None:
        settings.append(("frozen selection", sel["signal"], sel["contract"], float(sel["theta"]), sel["exit"]))
    if C.HORIZON == "60min":
        # for information: the 3 best settings of the extended grid in discovery (enough trades)
        ext = pd.read_csv(os.path.join(C.RESULTS, "extended_grid_" + market + C.SUFFIX + ".csv"))
        ext = ext[ext.trades >= C.MIN_TRADES_SELECTION].sort_values("t", ascending=False).head(3)
        for _, r in ext.iterrows():
            settings.append(("for information", r.signal, r.contract, float(r.theta), r.exit))
    else:
        for s in INFO_SETTINGS[market]:
            settings.append(("for information",) + s)
    idx = np.arange(len(t0))
    rows = []
    trades_out = []
    for kind, sig, ct, th, ex in settings:
        ti = int(sig[1]) - 1
        pl = pred[2 * ti]
        ps = pred[2 * ti + 1]
        side = np.where(pl >= ps, 0, 1)
        cm = C.commission_ticks(ct)
        usd = C.TICK_USD[ct]
        take = (np.maximum(pl, ps) - cm) > th
        k = cfg_id[ex]
        g_real = gross[side, idx, k]
        g_opp = gross[1 - side, idx, k]
        exs = exit_ds[side, idx, k]
        R, O, N = EV.schedule(take, day_pos, t0, exs, g_real, g_opp, n_days)
        Rd = (R - cm * N) * usd
        Od = (O - cm * N) * usd
        g_long = gross[0, idx, k]
        Lr, Lo, Ln = EV.schedule(take, day_pos, t0, exs, g_long, g_long, n_days)
        Ld = (Lr - cm * Ln) * usd
        t = EV.t_stat(Rd)
        if Rd.mean() > 0 and t > 2 and Rd.mean() > Od.mean():
            verdict = "CONFIRMED"
        elif Rd.mean() > 0:
            verdict = "A SURVEILLER"
        else:
            verdict = "REJECTED"
        rows.append({"kind": kind, "setting": f"{sig} {ct} th{th} | {ex}", "days": n_days, "trades": int(N.sum()),
                     "trades_per_day": round(N.mean(), 2),
                     "gross_ticks_per_trade": round(R.sum() / max(N.sum(), 1), 2),
                     "net_ticks_per_trade": round(R.sum() / max(N.sum(), 1) - cm, 2),
                     "usd_per_day": round(Rd.mean(), 1), "t": round(t, 2),
                     "opposite_side_usd_per_day": round(Od.mean(), 1),
                     "same_trades_all_long_usd_per_day": round(Ld.mean(), 1),
                     "max_drawdown_usd": round(float((np.cumsum(Rd) - np.maximum.accumulate(np.cumsum(Rd))).min()), 0),
                     "verdict": verdict})
        if kind == "frozen selection":
            busy = -1
            cur = -1
            for e in range(len(t0)):
                if day[e] != cur:
                    cur = day[e]
                    busy = -1
                if not take[e] or t0[e] < busy:
                    continue
                trades_out.append({"event_pos": e, "t0": t0[e], "day": day[e], "side": int(side[e]),
                                   "gross_ticks": g_real[e], "exit_ds": int(exs[e])})
                busy = t0[e] + exs[e] * 100_000_000
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(C.RESULTS, "validation_" + market + C.SUFFIX + ".csv"), index=False)
    if trades_out:
        pd.DataFrame(trades_out).to_csv(os.path.join(C.WORK, "val_trades_" + market + C.SUFFIX + ".csv"), index=False)
    print(res.to_string(index=False))
    print("seconds", round(time.time() - t_start))


if __name__ == "__main__":
    main()
