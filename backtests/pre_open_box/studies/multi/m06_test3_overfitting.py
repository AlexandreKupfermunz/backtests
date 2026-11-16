"""
Tests 3 and 4 (discovery part): luck, overfitting, drift, placebo, stability, choice of the setting, decision.

Everything here uses DISCOVERY days only. Validation is in m07_test4_validation.py.

Per cell (market x session x side):
  - null test: 2000 random-direction grids (same coin per day for every config, both sides together):
    p of the best t and p of the number of configs with t > 2
  - Benjamini-Hochberg over the 38 cells of the family (untested cells: p = 1) on the 'count' p
  - PBO (CSCV, 10 blocks), information
  - choice: box stop, smoothed t map (3x3), maximum over both flats; best other stop noted
  - chosen setting: trades, mean R, t, drift (always this side), fade, 4 discovery blocks,
    placebo (open +90 / +210 min), box 15 / 60 min
  - decision rule (5 conditions, written in the pre-registration)

Outputs: results/multi/cells_discovery.csv, results/multi/null/<cell>.npz
"""
import json
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.analysis.pbo import cscv_pbo
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS, shifted
from pre_open.multi.stats import (grid_stats, summary_numbers, null_test, best_smoothed, exit_slice, cell_sums,
                                  side_sign, bh_adjust)
from pre_open.multi.study import AtrTables, run_one, side_series, t_stat

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
GRID_DIR = os.path.join(OUT, "grid")
NULL_DIR = os.path.join(OUT, "null")
MARKETS_NOW = design.MARKETS_READY


def pbo_for(r, rm, direction, side, n_days):
    blocks = np.array_split(np.arange(n_days), design.PBO_BLOCKS)
    bc, bs, bq = [], [], []
    no_flip = np.zeros(n_days, dtype=np.bool_)
    for blk in blocks:
        mask = np.zeros(n_days, dtype=np.bool_)
        mask[blk] = True
        c, s, q = cell_sums(r, rm, direction, side_sign(side), mask, no_flip)
        bc.append(c.ravel())
        bs.append(s.ravel())
        bq.append(q.ravel())
    return cscv_pbo(np.stack(bc, 1), np.stack(bs, 1), np.stack(bq, 1), design.MIN_TRADES_CONFIG / 2)


def block_means(x, n_blocks):
    out = []
    for blk in np.array_split(np.arange(len(x)), n_blocks):
        v = x[blk]
        v = v[np.isfinite(v)]
        if len(v):
            out.append(float(v.mean()))
        else:
            out.append(np.nan)
    return out


def main():
    os.makedirs(NULL_DIR, exist_ok=True)
    rows = []
    for key in MARKETS_NOW:
        m = MARKETS[key]
        arr = MarketArrays(key)
        atr = AtrTables(arr, design.TIMEFRAMES)
        for skey in m.sessions:
            t0 = time.time()
            z = np.load(os.path.join(GRID_DIR, key + "_" + skey + ".npz"))
            r, rm, direction = z["r_act"], z["r_mir"], z["direction"].astype(np.int64)
            n_days = direction.shape[1]
            all_days = np.ones(n_days, dtype=np.bool_)
            nulls = null_test(r, rm, direction, all_days, design.N_NULL_RUNS, design.NULL_SEED)
            for side in design.SIDES:
                cnt, mean, t = grid_stats(r, rm, direction, side, all_days)
                num = summary_numbers(cnt, mean, t)
                nb, nc = nulls[side]
                np.savez_compressed(os.path.join(NULL_DIR, key + "_" + skey + "_" + side + ".npz"),
                                    best_t=nb, count_t2=nc)
                if np.isfinite(num["best t"]):
                    p_best = float((1 + np.sum(nb >= num["best t"])) / (1 + len(nb)))
                else:
                    p_best = 1.0
                if num["configs t > 2"] > 0:
                    p_count = float((1 + np.sum(nc >= num["configs t > 2"])) / (1 + len(nc)))
                else:
                    p_count = 1.0
                pbo = pbo_for(r, rm, direction, side, n_days)
                ev = cnt >= design.MIN_TRADES_CONFIG
                box_mask = np.zeros(cnt.shape, dtype=bool)
                for fi in range(len(design.FLATS)):
                    e0, e1 = exit_slice(0, fi)
                    box_mask[:, e0:e1] = True
                share_box = float(np.mean(mean[ev & box_mask] > 0)) if (ev & box_mask).any() else np.nan
                (box_best, box_pos), _ = best_smoothed(t, cnt, 0)
                alt = (-np.inf, None, None)
                for si in range(1, len(design.STOPS)):
                    (b, pos), _ = best_smoothed(t, cnt, si)
                    if pos is not None and b > alt[0]:
                        alt = (b, pos, si)
                row = {"market": key, "session": skey, "side": side, "cell": key + "|" + skey + "|" + side,
                       "discovery days": n_days, "evaluable configs": num["evaluable configs"],
                       "share configs > 0": num["share > 0"], "share box configs > 0": share_box,
                       "best t": num["best t"], "luck best t (median)": float(np.nanmedian(nb)),
                       "p best": p_best, "configs t > 2": num["configs t > 2"],
                       "luck configs t > 2 (median)": float(np.median(nc)),
                       "luck configs t > 2 (95 %)": float(np.percentile(nc, 95)), "p count": p_count,
                       "PBO": pbo["pbo"]}
                if box_pos is None:
                    row["chosen"] = ""
                    rows.append(row)
                    continue
                tf_i, flat_i, tgt_i = box_pos
                tf = design.TIMEFRAMES[tf_i]
                flat = design.FLATS[flat_i]
                tgt = design.TARGET_LABELS[tgt_i]
                e = exit_slice(0, flat_i)[0] + tgt_i
                row.update({"chosen": design.config_name(tf_i, 0, flat_i, tgt_i), "chosen tf": tf,
                            "chosen flat": flat, "chosen target": tgt, "chosen smoothed t": box_best,
                            "chosen raw t": float(t[tf_i, e]), "chosen trades": int(cnt[tf_i, e]),
                            "chosen mean R": float(mean[tf_i, e])})
                if alt[1] is not None:
                    a_tf, a_fl, a_tg = alt[1]
                    row.update({"best other stop": design.config_name(a_tf, alt[2], a_fl, a_tg),
                                "best other stop smoothed t": alt[0],
                                "other stop better on discovery": bool(alt[0] > box_best)})
                # chosen setting, day by day (discovery)
                one = run_one(arr, m, SESSIONS[skey], design.DISCOVERY[0], design.DISCOVERY[1], tf, "box", flat,
                              tgt, atr)
                brk, drift, fade = side_series(one, side)
                n1, m1, t1 = t_stat(brk)
                _, md, tdr = t_stat(drift)
                _, mf, _ = t_stat(fade)
                blocks = block_means(brk, design.N_DISCOVERY_BLOCKS)
                row.update({"check trades": n1, "check mean R": m1, "check t": t1,
                            "drift mean R": md, "fade mean R": mf,
                            "beats drift and fade": bool(m1 > md and m1 > mf),
                            "blocks mean R": json.dumps([round(b, 3) for b in blocks]),
                            "blocks positive": int(np.sum(np.array(blocks) > 0))})
                for shift in design.PLACEBO_SHIFTS_MIN:
                    sess = shifted(SESSIONS[skey], open_shift_min=shift)
                    pl = run_one(arr, m, sess, design.DISCOVERY[0], design.DISCOVERY[1], tf, "box", flat, tgt, atr)
                    b, _, _ = side_series(pl, side)
                    n_p, m_p, t_p = t_stat(b)
                    row["placebo +" + str(shift) + " mean R"] = m_p
                    row["placebo +" + str(shift) + " t"] = t_p
                for bm in design.BOX_CHECK_MINUTES:
                    sess = shifted(SESSIONS[skey], open_shift_min=0, box_minutes=bm)
                    bx = run_one(arr, m, sess, design.DISCOVERY[0], design.DISCOVERY[1], tf, "box", flat, tgt, atr)
                    b, _, _ = side_series(bx, side)
                    n_b, m_b, t_b = t_stat(b)
                    row["box " + str(bm) + " min mean R"] = m_b
                    row["box " + str(bm) + " min t"] = t_b
                rows.append(row)
            print(key, skey, round(time.time() - t0, 1), "s", flush=True)
        del arr, atr

    res = pd.DataFrame(rows)
    res["p count BH"] = bh_adjust(res["p count"].values, design.N_CELLS_FAMILY)
    res["p best BH"] = bh_adjust(res["p best"].values, design.N_CELLS_FAMILY)
    r1 = res["chosen trades"].fillna(0) >= design.MIN_TRADES_CELL
    r2 = res["share box configs > 0"].fillna(0) >= design.SHARE_BOX_POSITIVE
    r3 = res["p count BH"] <= design.BH_Q
    r4 = res["beats drift and fade"].fillna(False).astype(bool)
    r5 = res["blocks positive"].fillna(0) >= 3
    res["rule1 trades"] = r1
    res["rule2 share box"] = r2
    res["rule3 luck BH"] = r3
    res["rule4 drift fade"] = r4
    res["rule5 blocks"] = r5
    res["retained (discovery)"] = r1 & r2 & r3 & r4 & r5
    res.to_csv(os.path.join(OUT, "cells_discovery.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 60)
    a = ["cell", "share box configs > 0", "best t", "luck best t (median)", "p best", "configs t > 2",
         "luck configs t > 2 (median)", "p count", "p count BH", "PBO"]
    print(res[a].round(4).to_string(index=False))
    b = ["cell", "chosen", "chosen smoothed t", "check trades", "check mean R", "check t", "drift mean R",
         "fade mean R", "blocks mean R", "rule1 trades", "rule2 share box", "rule3 luck BH", "rule4 drift fade",
         "rule5 blocks", "retained (discovery)"]
    print(res[b].round(3).to_string(index=False))
    c = ["cell", "placebo +90 mean R", "placebo +90 t", "placebo +210 mean R", "placebo +210 t",
         "box 15 min mean R", "box 15 min t", "box 60 min mean R", "box 60 min t", "best other stop",
         "best other stop smoothed t", "other stop better on discovery"]
    print(res[c].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
