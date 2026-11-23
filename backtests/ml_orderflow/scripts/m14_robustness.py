"""
Step m14 (for information): robustness of the T3 NQ settings, discovery (out-of-fold, blocks 2..6)
and validation (model trained on discovery).
    - delay: the order reaches the market 1 ms ... 5 s after the event (entry = open of the first
      bar at or after T0 + delay, + 1 tick; exits simulated again from there)
    - extra slippage: 1, 2, 4 more ticks per trade (on top of the 2 ticks already in the labels)
    - P&L by month
Output: results/robustness_NQ.csv, results/robustness_months_NQ.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import evaluate as EV
import exits

SETTINGS = [("T3", "NQ", 2, "F2 TP48 TR24"), ("T3", "NQ", 2, "F1 TP48 SL24"), ("T3", "MNQ", 0, "F1 TP48 SL24"),
            ("T3", "MNQ", 0, "F2 TP48 TR60")]
DELAYS = [0.0, 0.001, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0]
EXTRA = [0, 1, 2, 4]


def period_inputs(period):
    F = pd.read_parquet(os.path.join(C.WORK, "features_NQ.parquet"), columns=["t0", "day", "period"])
    z = dict(np.load(os.path.join(C.WORK, "events_NQ.npz")))
    if period == "discovery":
        oof = dict(np.load(os.path.join(C.WORK, "oof_NQ.npz")))
        mask = (F.period == 0).values
        sub = oof["block"] >= 1
        ev_idx = np.flatnonzero(mask)[sub]
        pred = oof["pred"][:, sub]
    else:
        v = dict(np.load(os.path.join(C.WORK, "val_pred_NQ.npz")))
        ev_idx = np.flatnonzero((F.period == 1).values)
        pred = v["pred"]
    return ev_idx, pred, z, F


def main():
    sess = data.load_session("NQ")
    ts = sess["ts"]
    cfgs = exits.make_configs("NQ")
    by_name = {c["name"]: c for c in cfgs}
    rows = []
    month_rows = []
    for period in ["discovery", "validation"]:
        ev_idx, pred, z, F = period_inputs(period)
        j0 = z["entry_idx"][ev_idx].astype(np.int64)
        day_end = sess["day_end"][z["day"][ev_idx]]
        t_ev = ts[j0]
        day = z["day"][ev_idx]
        days_u, day_pos = np.unique(day, return_inverse=True)
        n_days = len(days_u)
        needed = sorted(set(s[3] for s in SETTINGS))
        sub_cfgs = [by_name[n] for n in needed]
        arr = exits.config_arrays(sub_cfgs)
        labels = {}
        for dl in DELAYS:
            if dl == 0.0:
                jd = j0.copy()
            else:
                jd = np.searchsorted(ts, t_ev + int(dl * C.SEC), side="left")
                jd = np.maximum(jd, j0)              # never before the entry bar of the event
            jd = np.minimum(jd, day_end - 1)
            g, ex = exits.simulate(sess, jd, day_end, arr)
            # exit time is measured from the delayed entry; the position is busy from the event
            ex = ex.astype(np.int64) + ((ts[jd] - t_ev) // 100_000_000)[None, :, None]
            labels[dl] = (g.astype(np.float64), ex)
        for sig, ct, th, exn in SETTINGS:
            ti = int(sig[1]) - 1
            pl = pred[2 * ti]
            ps = pred[2 * ti + 1]
            side = np.where(pl >= ps, 0, 1)
            cm = C.commission_ticks(ct)
            usd = C.TICK_USD[ct]
            take = (np.maximum(pl, ps) - cm) > th
            k = needed.index(exn)
            ii = np.arange(len(side))
            for dl in DELAYS:
                g, ex = labels[dl]
                R, O, N = EV.schedule(take, day_pos, t_ev, ex[side, ii, k], g[side, ii, k], g[1 - side, ii, k], n_days)
                for extra in EXTRA:
                    if dl != 0.0 and extra != 0:
                        continue
                    Rd = (R - (cm + extra) * N) * usd
                    rows.append({"period": period, "setting": f"{sig} {ct} th{th} | {exn}", "delay_s": dl,
                                 "extra_slippage_ticks": extra, "trades": int(N.sum()),
                                 "net_ticks_per_trade": round(R.sum() / max(N.sum(), 1) - cm - extra, 2),
                                 "usd_per_day": round(Rd.mean(), 1), "t": round(EV.t_stat(Rd), 2)})
            # months (no delay)
            g, ex = labels[0.0]
            R, O, N = EV.schedule(take, day_pos, t_ev, ex[side, ii, k], g[side, ii, k], g[1 - side, ii, k], n_days)
            Rd = (R - cm * N) * usd
            months = pd.to_datetime(days_u_to_ns(days_u, day, t_ev)).to_period("M").astype(str)
            m = pd.DataFrame({"month": months, "usd": Rd, "trades": N}).groupby("month").sum()
            for mo, r in m.iterrows():
                month_rows.append({"period": period, "setting": f"{sig} {ct} th{th} | {exn}", "month": mo,
                                   "trades": int(r.trades), "usd": round(r.usd, 0)})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(C.RESULTS, "robustness_NQ.csv"), index=False)
    mon = pd.DataFrame(month_rows)
    mon.to_csv(os.path.join(C.RESULTS, "robustness_months_NQ.csv"), index=False)
    print(res.to_string(index=False))
    piv = mon[mon.setting == "T3 NQ th2 | F2 TP48 TR24"].pivot_table(index="month", values=["trades", "usd"], aggfunc="sum")
    print(piv.T.to_string())


def days_u_to_ns(days_u, day, t_ev):
    out = []
    for d in days_u:
        out.append(t_ev[np.flatnonzero(day == d)[0]])
    return np.array(out)


if __name__ == "__main__":
    main()
