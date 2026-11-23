"""
Step m15: recode by hand the validation trades of the frozen setting (plain Python loops):
delayed entry bar, one position at a time, exit (hand_trade of m10), $ per trade.
Compares with data_cache/val_trades_<market><suffix>.csv written by m13.
Run:  MLOF_ENTRY_DELAY_MS=100 python3 m15_hand_check_validation.py NQ
"""
import json
import os
import sys

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import exits
from m10_check_exits import hand_trade, window_lists


def main():
    market = sys.argv[1]
    with open(os.path.join(C.RESULTS, "selection_" + market + C.SUFFIX + ".json")) as fh:
        sel = json.load(fh)["selected"]
    if sel is None:
        print(market, "no frozen selection: nothing to check")
        return
    s = data.load_session(market)
    z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
    v = dict(np.load(os.path.join(C.WORK, "val_pred_" + market + C.SUFFIX + ".npz")))
    F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"), columns=["period"])
    ev = np.flatnonzero((F.period == 1).values)
    cfg = {c["name"]: c for c in exits.make_configs(market)}[sel["exit"]]
    ti = int(sel["signal"][1]) - 1
    cm = C.commission_ticks(sel["contract"])
    th = float(sel["theta"])
    ts = s["ts"]
    mine = []
    busy = -1
    cur = -1
    for pos in range(len(ev)):
        e = ev[pos]
        d = int(z["day"][e])
        if d != cur:
            cur = d
            busy = -1
        pl = float(v["pred"][2 * ti][pos])
        ps = float(v["pred"][2 * ti + 1][pos])
        if pl >= ps:
            side = 0
            best = pl
        else:
            side = 1
            best = ps
        if not (best - cm > th):
            continue
        j0 = int(z["entry_idx"][e])
        t0 = int(ts[j0])
        if t0 < busy:
            continue
        end = int(s["day_end"][d])
        jd = j0
        while jd < end - 1 and ts[jd] < t0 + C.ENTRY_DELAY_MS * 1_000_000:
            jd += 1
        w = window_lists(s, jd, end)
        g = hand_trade(w, side, cfg)
        # exit time: replay to find the exit bar (same rules) -> use the engine's exit time only for the
        # schedule would not be independent, so we replay the window here
        exit_ns = replay_exit_time(w, side, cfg)
        mine.append({"t0": t0, "side": side, "gross_ticks": g})
        busy = exit_ns
    mine = pd.DataFrame(mine)
    theirs = pd.read_csv(os.path.join(C.WORK, "val_trades_" + market + C.SUFFIX + ".csv"))
    same_n = len(mine) == len(theirs)
    n_eq = 0
    if same_n:
        n_eq = int(((mine.t0.values == theirs.t0.values) & (mine.side.values == theirs.side.values)
                    & (mine.gross_ticks.values == theirs.gross_ticks.values)).sum())
    print(market, "hand trades", len(mine), "| m13 trades", len(theirs), "| identical", n_eq)
    pd.DataFrame([{"market": market, "setting": sel["key"], "hand_trades": len(mine), "m13_trades": len(theirs),
                   "identical": n_eq}]).to_csv(os.path.join(C.RESULTS, "hand_check_validation_" + market + C.SUFFIX + ".csv"), index=False)


def replay_exit_time(w, side, cfg):
    """Same loop as hand_trade, but returns the timestamp of the exit bar."""
    ts = w["ts"]
    sign = 1
    if side == 1:
        sign = -1
    entry = w["o"][0] + sign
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
    j = 0
    while j < w["end"] and ts[j] < ts[0] + cfg["cap_s"] * C.SEC:
        hi = w["h"][j]
        lo = w["l"][j]
        if side == 0:
            if stop is not None and lo <= stop:
                return ts[j]
            if target is not None and hi >= target + 1:
                return ts[j]
            fav = hi
            better = fav > best
        else:
            if stop is not None and hi >= stop:
                return ts[j]
            if target is not None and lo <= target - 1:
                return ts[j]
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
                cand = entry - sign * cfg["sl"] + sign * (gain // cfg["step"]) * cfg["step"]
                if (cand - stop) * sign > 0:
                    stop = cand
            elif fam == 5:
                if gain >= cfg["be"] and (entry - stop) * sign > 0:
                    stop = entry
        j += 1
    if j < w["end"]:
        return ts[j]
    return w["last_ts"]


if __name__ == "__main__":
    main()
