"""
Step m12: trade the out-of-fold predictions of the discovery (blocks 2..6), as frozen in
results/preregistration_etape2.json.

Main grid     : 4 targets x 4 theta x 2 contracts = 32 settings (each signal with its own exit).
Extended grid : 4 signals x 4 theta x 130 exits x 2 contracts = 4160 settings.
Also: the same exits WITHOUT model (always long / always short on every event) as reference.
Output: results/main_grid_<m>.csv, results/extended_grid_<m>.csv, results/chance_<m>.json,
        results/no_model_<m>.csv, results/selection_<m>.json
Run:  python3 m12_evaluate.py NQ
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

N_DRAWS = 2000
if C.HORIZON == "60min":
    THETA = {"NQ": [0, 4, 8, 16], "ES": [0, 1, 2, 4]}
else:
    THETA = {"NQ": [0, 2, 4, 8], "ES": [0, 0.5, 1, 2]}
RNG = np.random.default_rng(2026)


def main():
    market = sys.argv[1]
    t_start = time.time()
    oof = dict(np.load(os.path.join(C.WORK, "oof_" + market + C.SUFFIX + ".npz")))
    F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"), columns=["t0", "day", "period"])
    disc = (F.period == 0).values
    t0_all = F.t0.values[disc]
    lab = np.load(os.path.join(C.WORK, "labels_" + market + C.SUFFIX + ".npz"))
    gross = lab["gross"][:, disc, :]
    exit_ds = lab["exit_ds"][:, disc, :]
    tested = oof["block"] >= 1
    pred = oof["pred"][:, tested]
    gross = gross[:, tested, :].astype(np.float64)
    exit_ds = exit_ds[:, tested, :].astype(np.int64)
    t0 = t0_all[tested]
    day = oof["day"][tested]
    block = oof["block"][tested]
    days_u, day_pos = np.unique(day, return_inverse=True)
    n_days = len(days_u)
    block_of_day = np.array([block[day_pos == d][0] for d in range(n_days)])
    flips = RNG.random((N_DRAWS, n_days)) < 0.5
    cfgs = exits.make_configs(market)
    cfg_name = [c["name"] for c in cfgs]
    fam_of = [exits.FAM_NAMES[c["fam"]] for c in cfgs]
    tid = list(oof["target_ids"])
    contracts = C.CONTRACTS[market]
    idx = np.arange(len(t0))

    # ---------------- reference: no model
    ref_rows = []
    for k in range(len(cfgs)):
        for side in [0, 1]:
            take = np.ones(len(t0), dtype=bool)
            R, O, N = EV.schedule(take, day_pos, t0, exit_ds[side, :, k], gross[side, :, k], gross[1 - side, :, k], n_days)
            for ct in contracts:
                cm = C.commission_ticks(ct)
                usd = C.TICK_USD[ct]
                daily = (R - cm * N) * usd
                ref_rows.append({"exit": cfg_name[k], "side": ["long", "short"][side], "contract": ct,
                                 "trades": int(N.sum()), "gross_ticks_per_trade": round(R.sum() / max(N.sum(), 1), 3),
                                 "usd_per_day": round(daily.mean(), 1), "t": round(EV.t_stat(daily), 2)})
    ref = pd.DataFrame(ref_rows)
    ref.to_csv(os.path.join(C.RESULTS, "no_model_" + market + C.SUFFIX + ".csv"), index=False)
    print("reference done", round(time.time() - t_start), flush=True)

    # ---------------- all settings
    rows = []
    draw_t = {}                       # key -> t of the 2000 draws (only kept as running maxima per cell)
    cell_max_draw = {}
    grid_max_draw = {"main": np.full(N_DRAWS, -np.inf), "extended": np.full(N_DRAWS, -np.inf)}
    grid_count_draw = {"main": np.zeros(N_DRAWS), "extended": np.zeros(N_DRAWS)}
    all_daily = {"main": {}, "extended": {}}
    for ti in range(4):
        pl = pred[2 * ti]
        ps = pred[2 * ti + 1]
        side_arr = np.where(pl >= ps, 0, 1)
        best = np.maximum(pl, ps)
        for ct in contracts:
            cm = C.commission_ticks(ct)
            usd = C.TICK_USD[ct]
            for th in THETA[market]:
                take = (best - cm) > th
                for k in range(len(cfgs)):
                    g_real = gross[side_arr, idx, k]
                    g_opp = gross[1 - side_arr, idx, k]
                    ex = exit_ds[side_arr, idx, k]
                    R, O, N = EV.schedule(take, day_pos, t0, ex, g_real, g_opp, n_days)
                    Rd = (R - cm * N) * usd
                    Od = (O - cm * N) * usd
                    t_real = EV.t_stat(Rd)
                    tdraw = EV.t_of_draws(Rd, Od, flips)
                    blocks_pos = 0
                    for b in range(1, model.N_BLOCKS):
                        if Rd[block_of_day == b].mean() > 0:
                            blocks_pos += 1
                    is_main = k == tid[ti]
                    grids = ["extended"]
                    if is_main:
                        grids.append("main")
                    for g in grids:
                        if g == "main":
                            cell = "T" + str(ti + 1) + " " + ct
                        else:
                            cell = fam_of[k] + " " + ct
                        key = (g, cell)
                        if key not in cell_max_draw:
                            cell_max_draw[key] = np.full(N_DRAWS, -np.inf)
                        cell_max_draw[key] = np.maximum(cell_max_draw[key], tdraw)
                        grid_max_draw[g] = np.maximum(grid_max_draw[g], tdraw)
                        grid_count_draw[g] += tdraw > 2
                        name = f"T{ti + 1} {ct} th{th} | {cfg_name[k]}"
                        all_daily[g][name] = Rd
                        rows.append({"key": name, "grid": g, "cell": cell, "signal": "T" + str(ti + 1), "contract": ct,
                                     "theta": th, "exit": cfg_name[k], "trades": int(N.sum()),
                                     "trades_per_day": round(N.mean(), 1),
                                     "gross_ticks_per_trade": round(R.sum() / max(N.sum(), 1), 3),
                                     "net_ticks_per_trade": round(R.sum() / max(N.sum(), 1) - cm, 3),
                                     "usd_per_day": round(Rd.mean(), 1), "t": round(t_real, 2),
                                     "opposite_side_usd_per_day": round(Od.mean(), 1),
                                     "blocks_positive": blocks_pos})
        print("signal", ti + 1, "done", round(time.time() - t_start), flush=True)
    res = pd.DataFrame(rows)
    chance = {}
    for g in ["main", "extended"]:
        sub = res[res.grid == g].copy()
        best_t = sub.t.max()
        n_t2 = int((sub.t > 2).sum())
        p_best = float((grid_max_draw[g] >= best_t).mean())
        p_count = float((grid_count_draw[g] >= n_t2).mean())
        cells = sorted(sub.cell.unique())
        p_cells = []
        for cell in cells:
            obs = sub[sub.cell == cell].t.max()
            p_cells.append(float((cell_max_draw[(g, cell)] >= obs).mean()))
        passed, p_adj = EV.bh(p_cells)
        srs = np.array([d.mean() / d.std(ddof=1) if d.std(ddof=1) > 0 else 0.0 for d in all_daily[g].values()])
        best_row = sub.sort_values("t", ascending=False).iloc[0]
        best_name = best_row.key
        dsr, sr, sr0 = EV.deflated_sharpe(all_daily[g][best_name], srs)
        chance[g] = {"settings": int(len(sub)), "best_t": float(best_t), "best_setting": best_name,
                     "chance_median_best_t": float(np.median(grid_max_draw[g])), "p_best_t": p_best,
                     "n_t_above_2": n_t2, "chance_median_n_t_above_2": float(np.median(grid_count_draw[g])),
                     "p_count": p_count, "positive_settings": int((sub.usd_per_day > 0).sum()),
                     "cells": {c: {"p": p, "p_bh": float(pa), "passes_bh": bool(ok)}
                               for c, p, pa, ok in zip(cells, p_cells, p_adj, passed)},
                     "dsr_best": dsr, "daily_sr_best": sr, "sr0": sr0, "tested_days": int(n_days)}
        sub.sort_values("t", ascending=False).to_csv(os.path.join(C.RESULTS, g + "_grid_" + market + C.SUFFIX + ".csv"), index=False)
    with open(os.path.join(C.RESULTS, "chance_" + market + C.SUFFIX + ".json"), "w") as fh:
        json.dump(chance, fh, indent=1)
    # ---------------- frozen selection (main grid)
    main = res[res.grid == "main"]
    ok = main[(main.usd_per_day > 0) & (main.blocks_positive >= 3) & (main.trades >= C.MIN_TRADES_SELECTION)]
    if len(ok) > 0:
        sel = ok.sort_values("t", ascending=False).iloc[0].to_dict()
    else:
        sel = None
    with open(os.path.join(C.RESULTS, "selection_" + market + C.SUFFIX + ".json"), "w") as fh:
        json.dump({"rule": "main grid, highest t with mean > 0, >= 3 of 5 blocks positive, >= " + str(C.MIN_TRADES_SELECTION) + " trades",
                   "selected": sel}, fh, indent=1, default=str)
    print(json.dumps({g: {k: v for k, v in chance[g].items() if k != "cells"} for g in chance}, indent=1))
    print("selected:", sel)
    print("seconds", round(time.time() - t_start))


if __name__ == "__main__":
    main()
