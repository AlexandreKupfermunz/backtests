"""
Step r01: the 1:1 rule of results/nq_es/preregistration_room_tp.json.

The leader breaks its box first. Entry on the follower at the close of the leader's candle.
Target = the follower's box edge on the leader's side (= 1R). Stop = same distance on the other side.
Written as a plain bar-by-bar walk; the main variant is checked against the numba engine.
Outputs: results/nq_es/room_tp_trades.csv, room_tp_summary.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import core
import leader
from pre_open.multi.engine import simulate_targets


def walk(arr, i_entry, i_flat, side, fill, risk, check_dist, payoff, slip):
    """Profit in ticks and exit kind. Time exit first, then stop, then target (stop wins in the same bar)."""
    o = arr.o
    h = arr.h
    l = arr.l
    i = i_entry
    while True:
        if i >= i_flat:
            return side * (float(o[i]) - fill) - slip, "time"
        if side > 0:
            worst = float(l[i]) - fill
            best = float(h[i]) - fill
        else:
            worst = fill - float(h[i])
            best = fill - float(l[i])
        open_p = side * (float(o[i]) - fill)
        if worst <= -risk:
            loss_fill = -risk
            if open_p < -risk:
                loss_fill = open_p
            return loss_fill - slip, "stop"
        if best >= check_dist:
            return payoff, "target"
        i += 1


def t_stat(x):
    n = len(x)
    if n < 2:
        return np.nan
    sd = x.std(ddof=1)
    if sd == 0:
        return np.nan
    return float(x.mean() / sd * np.sqrt(n))


def main():
    markets, days = core.build_markets(_paths.DISCOVERY[0], _paths.VALIDATION[1], tfs=leader.TFS)
    period = np.where(np.asarray(days <= pd.Timestamp(_paths.DISCOVERY[1])), "discovery", "validation")
    rows = []
    checks = []
    for leader_key, traded_key in leader.PAIRS:
        mx = markets[traded_key]
        for tf in leader.TFS:
            sig = leader.Signal(markets, leader_key, traded_key, tf)
            d = sig.direction
            fill_follow = sig.raw + d * mx.slip
            edge = np.where(d > 0, mx.box_high, mx.box_low)
            room = d * (edge - fill_follow)
            flat = mx.flat_bar["session"]
            # engine check of the main variant (follow, touch, floor)
            risk_engine = room.copy()
            risk_engine[d == 0] = np.nan
            risk_engine[~(risk_engine > 0)] = np.nan
            risk_engine[risk_engine < mx.floor] = np.nan
            risk_engine[sig.entry_bar >= flat] = np.nan
            entry_engine = np.where(np.isfinite(risk_engine), sig.entry_bar, -1)
            profit_e, _ = simulate_targets(mx.arr.o, mx.arr.h, mx.arr.l, mx.arr.c, entry_engine, flat, mx.i_last,
                                           d.astype(np.int64), fill_follow, risk_engine, np.array([1.0]), mx.slip)
            r_engine = (profit_e[:, 0] - mx.comm) / risk_engine
            for j in np.flatnonzero(d != 0):
                if not (room[j] > 0):
                    continue
                if sig.entry_bar[j] >= flat[j]:
                    continue
                for mode in ["follow", "fader"]:
                    side = int(d[j])
                    if mode == "fader":
                        side = -side
                    fill = sig.raw[j] + side * mx.slip
                    risk = float(room[j])
                    for target_kind in ["touch", "through by 1 tick"]:
                        check = risk
                        if target_kind != "touch":
                            check = risk + 1.0
                        profit, how = walk(mx.arr, int(sig.entry_bar[j]), int(flat[j]), side, fill, risk, check, risk,
                                           mx.slip)
                        r = (profit - mx.comm) / risk
                        rows.append({"leader": leader_key, "traded": traded_key, "tf": tf, "mode": mode,
                                     "target": target_kind, "day": days[j], "period": period[j],
                                     "direction": side, "room_ticks": risk, "above_floor": risk >= mx.floor,
                                     "exit": how, "r": r,
                                     "break_even_win_rate": (1.0 + (mx.slip + mx.comm) / risk) / (2.0 + mx.slip / risk)})
                        if mode == "follow" and target_kind == "touch" and risk >= mx.floor:
                            checks.append(abs(r - r_engine[j]) < 1e-6)
    trades = pd.DataFrame(rows)
    trades.to_csv(os.path.join(_paths.OUT, "room_tp_trades.csv"), index=False, float_format="%.5f")
    print("engine check (main variant):", int(np.sum(checks)), "of", len(checks), "trades identical")

    summary = []
    for floor_name in ["floor 4x costs", "no floor"]:
        for keys, g in trades.groupby(["leader", "traded", "mode", "target", "tf", "period"]):
            if floor_name == "floor 4x costs":
                g = g[g["above_floor"]]
            x = g["r"].values
            if len(x) == 0:
                continue
            summary.append({"risk floor": floor_name, "leader": keys[0], "traded": keys[1], "mode": keys[2],
                            "target": keys[3], "tf": keys[4], "period": keys[5], "trades": len(x),
                            "win rate": float(np.mean(g["exit"].values == "target")),
                            "break-even win rate": float(g["break_even_win_rate"].mean()),
                            "median room ticks": float(np.median(g["room_ticks"].values)),
                            "mean R": float(x.mean()), "t": t_stat(x), "total R": float(x.sum())})
    summary = pd.DataFrame(summary)
    summary.to_csv(os.path.join(_paths.OUT, "room_tp_summary.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    main_rows = (summary["leader"] == "NQ") & (summary["mode"] == "follow") & (summary["target"] == "touch")
    print(summary[main_rows].round(3).to_string(index=False))
    other = (summary["risk floor"] == "floor 4x costs") & (summary["target"] == "touch") & (~main_rows)
    print(summary[other].round(3).to_string(index=False))
    through = (summary["risk floor"] == "floor 4x costs") & (summary["target"] != "touch") \
        & (summary["leader"] == "NQ") & (summary["mode"] == "follow")
    print(summary[through].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
