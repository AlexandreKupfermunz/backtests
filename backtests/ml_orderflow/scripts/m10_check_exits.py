"""
Step m10: checks of the exit engine.
A) F1 fixed TP/SL and F6 time exits, all events: engine vs the path table (step 1, other code).
B) All 130 exits, 300 random events per market and both sides: engine vs a plain Python loop
   written separately here (real prices, no flipping trick).
Output: results/exit_engine_check.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import exits

RNG = np.random.default_rng(11)


def table_fixed(z, o, k, s, side):
    """Fixed TP k / SL s from the path table (same rules)."""
    j0 = z["entry_idx"].astype(np.int64)
    p0 = z["p0"].astype(np.int64)
    if side == 0:
        tp_bar = z["up_off"][:, k + 1].astype(np.int64)
        sl_bar = z["dn_off"][:, s - 2].astype(np.int64)
    else:
        tp_bar = z["dn_off"][:, k + 1].astype(np.int64)
        sl_bar = z["up_off"][:, s - 2].astype(np.int64)
    out = np.full(len(j0), np.nan)
    tp_first = (tp_bar >= 0) & ((sl_bar < 0) | (tp_bar < sl_bar))
    stopped = (sl_bar >= 0) & ~tp_first
    timed = ~tp_first & ~stopped
    out[tp_first] = k
    idx = np.flatnonzero(stopped)
    op = o[j0[idx] + sl_bar[idx]] - p0[idx]
    if side == 0:
        out[idx] = np.minimum(1 - s, op) - 2
    else:
        out[idx] = -1 - (np.maximum(s - 1, op) + 1)
    px = z["px_at"][:, 3].astype(np.float64)
    if side == 0:
        out[timed] = px[timed] - 2
    else:
        out[timed] = -px[timed] - 2
    return out


def window_lists(s, j0, end):
    """Plain Python lists of the bars from j0 to the end of the day (at most 200 000 bars)."""
    stop = min(end, j0 + 200000)
    w = {}
    for k in ["ts", "o", "h", "l", "c"]:
        w[k] = s[k][j0:stop].tolist()
    w["end"] = stop - j0
    w["last_close"] = int(s["c"][end - 1])
    w["last_ts"] = int(s["ts"][end - 1])
    w["full"] = stop == end
    return w


def hand_trade(w, side, cfg):
    """Plain loop on real prices. side 0 long, 1 short. w = window_lists (index 0 = entry bar)."""
    ts = w["ts"]
    end = w["end"]
    j0 = 0
    p0 = w["o"][0]
    t0 = ts[0]
    sign = 1 if side == 0 else -1
    entry = p0 + sign
    fam = cfg["fam"]
    stop = None
    if fam in (1, 4, 5):
        stop = entry - sign * cfg["sl"]
    if fam in (2, 3):
        stop = entry - sign * cfg["trail"]
    target = None
    if cfg["tp"] > 0:
        target = entry + sign * cfg["tp"]
    best = entry
    j = j0
    while j < end and ts[j] < t0 + cfg["cap_s"] * C.SEC:
        hi = w["h"][j]
        lo = w["l"][j]
        op = w["o"][j]
        if side == 0:
            if stop is not None and lo <= stop:
                return min(stop, op) - 1 - entry
            if target is not None and hi >= target + 1:
                return target - entry
            fav = hi
            better = fav > best
        else:
            if stop is not None and hi >= stop:
                return entry - (max(stop, op) + 1)
            if target is not None and lo <= target - 1:
                return entry - target
            fav = lo
            better = fav < best
        if better:
            best = fav
            gain = (best - entry) * sign
            if fam in (2, 3):
                cand = best - sign * cfg["trail"]
                if (cand - stop) * sign > 0:
                    stop = cand
            elif fam == 4:
                n_steps = gain // cfg["step"]
                cand = entry - sign * cfg["sl"] + sign * n_steps * cfg["step"]
                if (cand - stop) * sign > 0:
                    stop = cand
            elif fam == 5:
                if gain >= cfg["be"] and (entry - stop) * sign > 0:
                    stop = entry
        j += 1
    if j < end:
        return (w["o"][j] - sign) * sign - entry * sign
    return (w["last_close"] - sign) * sign - entry * sign


def main():
    rows = []
    for market in ["NQ", "ES"]:
        s = data.load_session(market)
        z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
        L = dict(np.load(os.path.join(C.WORK, "labels_" + market + C.SUFFIX + ".npz")))
        cfgs = exits.make_configs(market)
        o = s["o"].astype(np.int64)
        bad_a = 0
        n_a = 0
        part_a = C.HORIZON == "3min" and C.ENTRY_DELAY_MS == 0      # the path table only covers 3 min, no delay
        for c in cfgs:
            if not part_a:
                break
            if c["fam"] == 1:
                for side in [0, 1]:
                    want = table_fixed(z, o, c["tp"], c["sl"], side)
                    got = L["gross"][side, :, c["id"]]
                    n_a += len(want)
                    bad_a += int(np.sum(want != got))
            if c["fam"] == 6:
                k = [30, 60, 120, 180].index(c["cap_s"])
                px = z["px_at"][:, k].astype(np.int64)
                for side in [0, 1]:
                    if side == 0:
                        want = px - 2
                    else:
                        want = -px - 2
                    got = L["gross"][side, :, c["id"]]
                    n_a += len(want)
                    bad_a += int(np.sum(want != got))
        rows.append({"market": market, "check": "A: F1 and F6 vs path table (all events)", "compared": n_a, "mismatches": bad_a})
        print(market, "A", n_a, bad_a, flush=True)
        n_pick = 300
        if C.HORIZON == "60min":
            n_pick = 60
        pick = RNG.choice(len(z["entry_idx"]), n_pick, replace=False)
        bad_b = {}
        n_b = {}
        for e in pick:
            j0 = int(z["entry_idx"][e])
            end = int(s["day_end"][z["day"][e]])
            # delayed entry, found with a plain loop
            jd = j0
            while jd < end - 1 and s["ts"][jd] < s["ts"][j0] + C.ENTRY_DELAY_MS * 1_000_000:
                jd += 1
            w = window_lists(s, jd, end)
            for c in cfgs:
                f = exits.FAM_NAMES[c["fam"]]
                for side in [0, 1]:
                    want = hand_trade(w, side, c)
                    got = int(L["gross"][side, e, c["id"]])
                    n_b[f] = n_b.get(f, 0) + 1
                    if want != got:
                        bad_b[f] = bad_b.get(f, 0) + 1
        for f in n_b:
            rows.append({"market": market, "check": "B: hand loop, " + f, "compared": n_b[f], "mismatches": bad_b.get(f, 0)})
            print(market, "B", f, n_b[f], bad_b.get(f, 0), flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(C.RESULTS, "exit_engine_check.csv"), index=False)


if __name__ == "__main__":
    main()
