"""
Alexandre's idea (19 Nov 2026): stop = a fraction of the box SIZE, measured from the entry price,
target = a multiple of that stop. NQ and ES, New York / China / London opens, longs and shorts.
DISCOVERY only (2024-02-22 -> 2025-08-25). Amendment written in results/multi/preregistration.json before running.

Stop fractions: 0.25, 0.5, 0.75, 1.0 x (box high - box low)
Targets: 1 ... 10 x stop, or none. Candles 1, 2, 3, 5, 10, 15 min. Flats: end of session, early.
=> 4 x 11 x 6 x 2 = 528 configs per cell.

Same decision rules as test 4 (rule 2 = 70 % of the 528 configs > 0), null test 2000 runs,
Benjamini-Hochberg over a family of 50 (the 38 cells of the plan + these 12).
Main version: minimum risk rule (no trade if costs > 25 % of the risk). Information: same grid without it.

Outputs: results/multi/fraction_cells.csv, results/multi/fraction_configs.csv, results/multi/fraction_validation.csv
"""
import json
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.stats import cell_sums, t_from_sums, side_sign, smooth, bh_adjust
from pre_open.multi.study import SessionDays, simulate, side_series, t_stat, max_drawdown, N_T

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
FRACTIONS = [0.25, 0.5, 0.75, 1.0]
MARKETS_HERE = ["NQ", "ES"]
SESSIONS_HERE = ["newyork", "china", "london"]
FAMILY = 50


def exit_index(frac_i, flat_i, target_i):
    return (frac_i * len(design.FLATS) + flat_i) * N_T + target_i


def exit_name(tf, frac_i, flat_i, target_i):
    return (str(tf) + "min|stop " + str(FRACTIONS[frac_i]) + " box|tp" + design.TARGET_LABELS[target_i]
            + "|flat_" + design.FLATS[flat_i])


def fraction_risk(br, fraction):
    risk = fraction * (br["box_high"] - br["box_low"])
    risk = np.asarray(risk, dtype=np.float64)
    risk[br["direction"] == 0] = np.nan
    risk[~(risk > 0)] = np.nan
    return risk


def run_fraction_grid(arr, market, sd, min_risk):
    slip = market.slip_ticks
    comm = market.commission_ticks()
    floor = design.min_risk_ticks(market)
    n_tf = len(design.TIMEFRAMES)
    n_ex = len(FRACTIONS) * len(design.FLATS) * N_T
    n_d = len(sd)
    direction = np.zeros((n_tf, n_d), dtype=np.int64)
    r_act = np.full((n_tf, n_ex, n_d), np.nan, dtype=np.float32)
    r_mir = np.full((n_tf, n_ex, n_d), np.nan, dtype=np.float32)
    for ti, tf in enumerate(design.TIMEFRAMES):
        br = sd.breakouts(tf, slip)
        direction[ti] = br["direction"]
        for fr_i, fr in enumerate(FRACTIONS):
            risk = fraction_risk(br, fr)
            if min_risk:
                risk[risk < floor] = np.nan
            for fl_i, flat in enumerate(design.FLATS):
                e0 = exit_index(fr_i, fl_i, 0)
                r, _ = simulate(arr, sd, br, risk, flat, slip, comm)
                rm, _ = simulate(arr, sd, br, risk, flat, slip, comm, mirror=True)
                r_act[ti, e0:e0 + N_T, :] = r.T
                r_mir[ti, e0:e0 + N_T, :] = rm.T
    return direction, r_act, r_mir


def stats(r, rm, direction, side, mask, flip=None):
    if flip is None:
        flip = np.zeros(direction.shape[1], dtype=np.bool_)
    cnt, s, q = cell_sums(r, rm, direction, side_sign(side), mask, flip)
    mean, t = t_from_sums(cnt, s, q)
    return cnt, mean, t


def summary(cnt, mean, t):
    ok = cnt >= design.MIN_TRADES_CONFIG
    if not ok.any():
        return {"evaluable": 0, "share > 0": np.nan, "best t": np.nan, "t > 2": 0}
    return {"evaluable": int(ok.sum()), "share > 0": float(np.mean(mean[ok] > 0)),
            "best t": float(np.nanmax(np.where(ok, t, np.nan))), "t > 2": int(np.sum(ok & (t > 2)))}


def choose(cnt, t):
    """Smoothed t map (candle x target) for each stop fraction and flat; best point overall."""
    best = (-np.inf, None)
    for fr_i in range(len(FRACTIONS)):
        for fl_i in range(len(design.FLATS)):
            e0 = exit_index(fr_i, fl_i, 0)
            mat = np.where(cnt[:, e0:e0 + N_T] >= design.MIN_TRADES_CONFIG, t[:, e0:e0 + N_T], np.nan)
            sm = smooth(mat)
            if np.isfinite(sm).any():
                a, b = np.unravel_index(np.nanargmax(sm), sm.shape)
                if sm[a, b] > best[0]:
                    best = (float(sm[a, b]), (int(a), fr_i, fl_i, int(b)))
    return best


def one_setting(arr, market, session, first, last, tf, fr_i, fl_i, tg_i):
    sd = SessionDays(arr, session, first, last)
    br = sd.breakouts(tf, market.slip_ticks)
    risk = fraction_risk(br, FRACTIONS[fr_i])
    risk[risk < design.min_risk_ticks(market)] = np.nan
    r, _ = simulate(arr, sd, br, risk, design.FLATS[fl_i], market.slip_ticks, market.commission_ticks())
    rm, _ = simulate(arr, sd, br, risk, design.FLATS[fl_i], market.slip_ticks, market.commission_ticks(), mirror=True)
    return pd.DataFrame({"direction": br["direction"], "r": r[:, tg_i], "r_mirror": rm[:, tg_i]})


def main():
    rows = []
    config_rows = []
    rng = np.random.default_rng(design.NULL_SEED)
    for key in MARKETS_HERE:
        m = MARKETS[key]
        arr = MarketArrays(key)
        for skey in SESSIONS_HERE:
            t0 = time.time()
            sd = SessionDays(arr, SESSIONS[skey], design.DISCOVERY[0], design.DISCOVERY[1])
            mask = np.ones(len(sd), dtype=np.bool_)
            direction, r, rm = run_fraction_grid(arr, m, sd, True)
            d_raw, r_raw, rm_raw = run_fraction_grid(arr, m, sd, False)
            null = {"long": ([], []), "short": ([], [])}
            for _ in range(design.N_NULL_RUNS):
                flip = rng.random(len(sd)) < 0.5
                for side in design.SIDES:
                    c, mn, tt = stats(r, rm, direction, side, mask, flip)
                    sm = summary(c, mn, tt)
                    null[side][0].append(sm["best t"])
                    null[side][1].append(sm["t > 2"])
            for side in design.SIDES:
                cnt, mean, t = stats(r, rm, direction, side, mask)
                sm = summary(cnt, mean, t)
                c2, m2, t2 = stats(r_raw, rm_raw, d_raw, side, mask)
                sm_raw = summary(c2, m2, t2)
                nb = np.array(null[side][0])
                nc = np.array(null[side][1])
                if np.isfinite(sm["best t"]):
                    p_best = float((1 + np.sum(nb >= sm["best t"])) / (1 + len(nb)))
                else:
                    p_best = 1.0
                if sm["t > 2"] > 0:
                    p_count = float((1 + np.sum(nc >= sm["t > 2"])) / (1 + len(nc)))
                else:
                    p_count = 1.0
                row = {"market": key, "session": skey, "side": side, "cell": key + "|" + skey + "|" + side,
                       "days": len(sd), "evaluable configs": sm["evaluable"], "share configs > 0": sm["share > 0"],
                       "best t": sm["best t"], "luck best t (median)": float(np.nanmedian(nb)), "p best": p_best,
                       "configs t > 2": sm["t > 2"], "luck configs t > 2 (95 %)": float(np.percentile(nc, 95)),
                       "p count": p_count,
                       "NO min risk: evaluable": sm_raw["evaluable"], "NO min risk: share > 0": sm_raw["share > 0"],
                       "NO min risk: best t": sm_raw["best t"]}
                for fr_i, fr in enumerate(FRACTIONS):
                    sel = np.zeros(cnt.shape, dtype=bool)
                    for fl_i in range(len(design.FLATS)):
                        e0 = exit_index(fr_i, fl_i, 0)
                        sel[:, e0:e0 + N_T] = True
                    ok = sel & (cnt >= design.MIN_TRADES_CONFIG)
                    if ok.any():
                        row["share > 0, stop " + str(fr)] = float(np.mean(mean[ok] > 0))
                        row["best t, stop " + str(fr)] = float(np.nanmax(np.where(ok, t, np.nan)))
                    else:
                        row["share > 0, stop " + str(fr)] = np.nan
                        row["best t, stop " + str(fr)] = np.nan
                    ok2 = sel & (c2 >= design.MIN_TRADES_CONFIG)
                    if ok2.any():
                        row["NO min risk: share > 0, stop " + str(fr)] = float(np.mean(m2[ok2] > 0))
                    else:
                        row["NO min risk: share > 0, stop " + str(fr)] = np.nan
                best = choose(cnt, t)
                if best[1] is not None:
                    a, fr_i, fl_i, tg_i = best[1]
                    tf = design.TIMEFRAMES[a]
                    one = one_setting(arr, m, SESSIONS[skey], design.DISCOVERY[0], design.DISCOVERY[1], tf, fr_i,
                                      fl_i, tg_i)
                    one["local_date"] = 0
                    brk, drift, fade = side_series(one, side)
                    n1, m1, tt1 = t_stat(brk)
                    _, md, _ = t_stat(drift)
                    _, mf, _ = t_stat(fade)
                    blocks = []
                    for blk in np.array_split(np.arange(len(brk)), design.N_DISCOVERY_BLOCKS):
                        v = brk[blk]
                        v = v[np.isfinite(v)]
                        if len(v):
                            blocks.append(float(v.mean()))
                        else:
                            blocks.append(np.nan)
                    row.update({"chosen": exit_name(tf, fr_i, fl_i, tg_i), "chosen smoothed t": best[0],
                                "chosen trades": n1, "chosen mean R": m1, "chosen t": tt1, "drift mean R": md,
                                "fade mean R": mf, "blocks mean R": json.dumps([round(b, 3) for b in blocks]),
                                "blocks positive": int(np.sum(np.array(blocks) > 0)),
                                "_tf": tf, "_fr": fr_i, "_fl": fl_i, "_tg": tg_i})
                rows.append(row)
                for a in range(cnt.shape[0]):
                    for fr_i in range(len(FRACTIONS)):
                        for fl_i in range(len(design.FLATS)):
                            for tg_i in range(N_T):
                                e = exit_index(fr_i, fl_i, tg_i)
                                config_rows.append({"market": key, "session": skey, "side": side,
                                                    "tf": design.TIMEFRAMES[a], "stop fraction": FRACTIONS[fr_i],
                                                    "flat": design.FLATS[fl_i], "target": design.TARGET_LABELS[tg_i],
                                                    "trades": int(cnt[a, e]), "mean R": mean[a, e], "t": t[a, e],
                                                    "NO min risk trades": int(c2[a, e]),
                                                    "NO min risk mean R": m2[a, e]})
            print(key, skey, round(time.time() - t0, 1), "s", flush=True)
        del arr

    res = pd.DataFrame(rows)
    old = pd.read_csv(os.path.join(OUT, "cells_discovery.csv"))
    family_p = np.concatenate([res["p count"].values, old["p count"].values])
    adj = bh_adjust(family_p, FAMILY)
    res["p count BH (50)"] = adj[:len(res)]
    r1 = res["chosen trades"].fillna(0) >= design.MIN_TRADES_CELL
    r2 = res["share configs > 0"].fillna(0) >= design.SHARE_BOX_POSITIVE
    r3 = res["p count BH (50)"] <= design.BH_Q
    r4 = (res["chosen mean R"] > res["drift mean R"]) & (res["chosen mean R"] > res["fade mean R"])
    r5 = res["blocks positive"].fillna(0) >= 3
    res["rule1"] = r1
    res["rule2"] = r2
    res["rule3"] = r3
    res["rule4"] = r4
    res["rule5"] = r5
    res["retained"] = r1 & r2 & r3 & r4 & r5

    # validation, only as information, for cells that pass every rule except the luck rule
    val_rows = []
    info = r1 & r2 & r4 & r5
    for key in MARKETS_HERE:
        sub = res[info & (res["market"] == key)]
        if len(sub) == 0:
            continue
        m = MARKETS[key]
        arr = MarketArrays(key)
        for _, c in sub.iterrows():
            one = one_setting(arr, m, SESSIONS[c["session"]], design.VALIDATION[0], design.VALIDATION[1],
                              int(c["_tf"]), int(c["_fr"]), int(c["_fl"]), int(c["_tg"]))
            brk, drift, _ = side_series(one, c["side"])
            n, mean, t = t_stat(brk)
            _, md, _ = t_stat(drift)
            if bool(c["retained"]):
                status = "officiel"
            else:
                status = "INFORMATION (rate la regle 3)"
            val_rows.append({"cell": c["cell"], "status": status, "setting": c["chosen"],
                             "discovery mean R": c["chosen mean R"], "discovery t": c["chosen t"],
                             "validation trades": n, "validation mean R": mean, "validation t": t,
                             "validation max DD R": max_drawdown(brk), "validation drift mean R": md})
        del arr
    res = res.drop(columns=[c for c in res.columns if c.startswith("_")])
    res.to_csv(os.path.join(OUT, "fraction_cells.csv"), index=False, float_format="%.4f")
    pd.DataFrame(config_rows).to_csv(os.path.join(OUT, "fraction_configs.csv"), index=False, float_format="%.4f")
    val = pd.DataFrame(val_rows)
    val.to_csv(os.path.join(OUT, "fraction_validation.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 50)
    a = ["cell", "share configs > 0", "best t", "luck best t (median)", "p best", "configs t > 2",
         "luck configs t > 2 (95 %)", "p count", "p count BH (50)"]
    print(res[a].round(3).to_string(index=False))
    b = ["cell"] + [c for c in res.columns if c.startswith("share > 0, stop") or c.startswith("best t, stop")]
    print(res[b].round(2).to_string(index=False))
    c = ["cell", "NO min risk: share > 0"] + [x for x in res.columns if x.startswith("NO min risk: share > 0, stop")]
    print(res[c].round(2).to_string(index=False))
    d = ["cell", "chosen", "chosen trades", "chosen mean R", "chosen t", "drift mean R", "fade mean R",
         "blocks mean R", "rule1", "rule2", "rule3", "rule4", "rule5", "retained"]
    print(res[d].round(3).to_string(index=False))
    if len(val):
        print(val.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
