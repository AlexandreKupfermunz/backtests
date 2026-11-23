"""
Step m06: recode by hand (plain Python loops, no project code except loading the arrays)
the path table and some features, on random events, and compare.

What is checked, for 400 random events per market:
    - CUSUM: the entry bar is the bar after a bar where the CUSUM fired (recomputed from the day start)
    - path table: up_off / dn_off for levels 1..64, px_at for 30/60/120/180 s
    - features: bar_imb, askvol_per_tick_5, n_buy_imb_10, efficiency_10, t60_move, t60_delta_ratio,
      and the other market's t60_delta_ratio
    - no look-ahead: the hand code reads only bars with index < j0 (own market) and only bars
      already closed at T0 (other market)
Run:  python3 m06_independent_check.py
Output: results/independent_check.csv
"""
import json
import os

import numpy as np
import pandas as pd

import _paths
import common as C
import data

N_CHECK = 400
if C.HORIZON == "60min":
    N_CHECK = 150
XA = C.BAR_WINDOWS[1]
XB = C.BAR_WINDOWS[2]
WT = C.TIME_WINDOWS[1]
OTHER = {"NQ": "ES", "ES": "NQ"}
RNG = np.random.default_rng(7)


def hand_cusum_fires(c, start, i_target, h):
    """Replays the CUSUM from the day start; True if it fires exactly at bar i_target."""
    s_pos = 0
    s_neg = 0
    for i in range(start + 1, i_target + 1):
        d = int(c[i]) - int(c[i - 1])
        s_pos = max(0, s_pos + d)
        s_neg = min(0, s_neg + d)
        fired = False
        if s_pos >= h or s_neg <= -h:
            fired = True
            s_pos = 0
            s_neg = 0
        if i == i_target:
            return fired
    return False


def main():
    with open(os.path.join(C.RESULTS, "cusum_choice.json")) as fh:
        h_choice = json.load(fh)["h"]
    rows = []
    for market in ["NQ", "ES"]:
        s = data.load_session(market)
        oth = data.load_session(OTHER[market])
        z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
        F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"))
        pick = RNG.choice(len(z["entry_idx"]), N_CHECK, replace=False)
        pick = pick[np.argsort(z["day"][pick], kind="stable")]
        mism = {}
        cached_day = -1
        for e in pick:
            j0 = int(z["entry_idx"][e])
            d = int(z["day"][e])
            ds = int(s["day_start"][d])
            de = int(s["day_end"][d])
            last = j0 - 1
            if d != cached_day:
                ts_l = s["ts"][ds:de].tolist()
                o_l = s["o"][ds:de].tolist()
                h_l = s["h"][ds:de].tolist()
                l_l = s["l"][ds:de].tolist()
                c_l = s["c"][ds:de].tolist()
                cached_day = d
            t0 = int(s["ts"][j0])
            p0 = int(s["o"][j0])
            checks = {}
            checks["cusum"] = hand_cusum_fires(c_l, 0, last - ds, h_choice[market])

            # path table: one simple scan of the 180 s window, levels checked one by one
            win_h = []
            win_l = []
            j = j0
            while j < de and ts_l[j - ds] < t0 + C.MAX_HOLD:
                win_h.append(h_l[j - ds])
                win_l.append(l_l[j - ds])
                j += 1
            up_ok = True
            dn_ok = True
            for L in range(1, C.N_LEVELS + 1):
                up_first = -1
                dn_first = -1
                for k in range(len(win_h)):
                    if up_first < 0 and win_h[k] >= p0 + L:
                        up_first = k
                    if dn_first < 0 and win_l[k] <= p0 - L:
                        dn_first = k
                if up_first != z["up_off"][e, L - 1]:
                    up_ok = False
                if dn_first != z["dn_off"][e, L - 1]:
                    dn_ok = False
            checks["up_off"] = up_ok
            checks["dn_off"] = dn_ok
            px_ok = True
            for k, H in enumerate(C.PATH_HORIZONS_S):
                j = j0
                while j < de and ts_l[j - ds] < t0 + H * C.SEC:
                    j += 1
                if j < de:
                    want = o_l[j - ds] - p0
                else:
                    want = c_l[de - 1 - ds] - p0
                if want != z["px_at"][e, k]:
                    px_ok = False
            checks["px_at"] = px_ok

            # features (own market: only bars <= last)
            v = max(int(s["v"][last]), 1)
            want = (int(s["av"][last]) - int(s["bv"][last])) / v
            checks["bar_imb"] = abs(want - F["bar_imb"].iloc[e]) < 1e-5

            a = last - XA + 1
            if a >= ds:
                b_v = F["base_vol_per_bar"].iloc[e]
                ask = sum(int(s["av"][k]) for k in range(a, last + 1))
                move = int(s["c"][last]) - int(s["o"][a])
                want = ask / max(abs(move), {"NQ": 4, "ES": 1}[market]) / b_v
                checks["askvol_per_tick_A"] = abs(want - F[f"askvol_per_tick_{XA}"].iloc[e]) <= 1e-4 * max(1.0, abs(want))

            a = last - XB + 1
            if a >= ds:
                n = 0
                for k in range(a, last + 1):
                    if int(s["av"][k]) >= 3.0 * max(int(s["bv"][k]), 1):
                        n += 1
                checks["n_buy_imb_B"] = n == F[f"n_buy_imb_{XB}"].iloc[e]
            if a - 1 >= ds:
                path = 0
                for k in range(a, last + 1):
                    path += abs(int(s["c"][k]) - int(s["c"][k - 1]))
                net = abs(int(s["c"][last]) - int(s["c"][a - 1]))
                want = net / max(path, 1)
                checks["efficiency_B"] = abs(want - F[f"efficiency_{XB}"].iloc[e]) < 1e-5

            first = None
            dsum = 0
            vsum = 0
            k = last
            while k >= ds and s["ts"][k] >= t0 - WT * C.SEC:
                first = k
                dsum += int(s["av"][k]) - int(s["bv"][k])
                vsum += int(s["v"][k])
                k -= 1
            if first is not None:
                want_mv = int(s["c"][last]) - int(s["o"][first])
            else:
                want_mv = 0
            checks["tW_move"] = want_mv == F[f"t{WT}_move"].iloc[e]
            checks["tW_delta_ratio"] = abs(dsum / max(vsum, 1) - F[f"t{WT}_delta_ratio"].iloc[e]) < 1e-5

            # other market: bars closed at t0 = bars k with ts[k+1] <= t0, inside the same day
            day_ns = (t0 // C.DAY) * C.DAY
            od = np.flatnonzero(oth["day_ns"] == day_ns)
            name = OTHER[market].lower() + f"_t{WT}_delta_ratio"
            got = F[name].iloc[e]
            if len(od) == 0:
                checks["other_t60_delta"] = bool(np.isnan(got))
            else:
                ods = int(oth["day_start"][od[0]])
                ode = int(oth["day_end"][od[0]])
                n_started = int(np.searchsorted(oth["ts"], t0, side="right"))
                dsum = 0
                vsum = 0
                cnt = 0
                k = min(ode, n_started) - 1          # last bar started at or before t0
                k = k - 1                            # the one before it is closed
                while k >= ods and oth["ts"][k] >= t0 - WT * C.SEC:
                    if oth["ts"][k + 1] <= t0:
                        dsum += int(oth["av"][k]) - int(oth["bv"][k])
                        vsum += int(oth["v"][k])
                        cnt += 1
                    k -= 1
                if cnt == 0:
                    checks["other_t60_delta"] = bool(np.isnan(got))
                else:
                    checks["other_t60_delta"] = abs(dsum / max(vsum, 1) - got) < 1e-5
            for k, ok in checks.items():
                if k not in mism:
                    mism[k] = [0, 0]
                mism[k][0] += 1
                if not ok:
                    mism[k][1] += 1
        for k, (n, bad) in mism.items():
            rows.append({"market": market, "check": k, "events_checked": n, "mismatches": bad})
            print(market, k, n, "checked,", bad, "mismatches", flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(C.RESULTS, "independent_check.csv"), index=False)


if __name__ == "__main__":
    main()
