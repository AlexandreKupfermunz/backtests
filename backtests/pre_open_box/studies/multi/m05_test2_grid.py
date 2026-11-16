"""
Test 2: the full grid, DISCOVERY days only (2024-02-22 -> 2025-08-25). Nothing is computed on validation.

For every market x session (CL, 6E, RTY wait for data): 6 candle sizes x 6 stops x 2 flats x 11 targets
= 792 configs, longs and shorts (each side = one cell). Also the mirror trades (same entry, opposite side)
for the null test of test 3.

Outputs:
  results/multi/grid/<market>_<session>.npz   R per day (actual and mirror), direction, dates
  results/multi/grid_configs.csv              trades, mean R, t of every config of every cell
  results/multi/grid_cells.csv                one line per cell: share > 0, best t, configs t > 2
"""
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.stats import grid_stats, summary_numbers, exit_slice
from pre_open.multi.study import SessionDays, AtrTables, run_grid

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
GRID_DIR = os.path.join(OUT, "grid")
MARKETS_NOW = design.MARKETS_READY


def main():
    os.makedirs(GRID_DIR, exist_ok=True)
    names = design.all_config_names()
    n_t = len(design.TARGETS) + 1
    config_rows = []
    cell_rows = []
    for key in MARKETS_NOW:
        m = MARKETS[key]
        arr = MarketArrays(key)
        atr = AtrTables(arr, design.TIMEFRAMES)
        for skey in m.sessions:
            t0 = time.time()
            sd = SessionDays(arr, SESSIONS[skey], design.DISCOVERY[0], design.DISCOVERY[1])
            direction, r_act, r_mir, extras = run_grid(arr, m, sd, atr)
            np.savez_compressed(os.path.join(GRID_DIR, key + "_" + skey + ".npz"),
                                dates=sd.local.values.astype("datetime64[ns]").astype(np.int64),
                                direction=direction.astype(np.int8), r_act=r_act, r_mir=r_mir,
                                box_size=extras[0]["box_size"])
            all_days = np.ones(len(sd), dtype=bool)
            for side in design.SIDES:
                cnt, mean, t = grid_stats(r_act, r_mir, direction, side, all_days)
                num = summary_numbers(cnt, mean, t)
                box_ok = np.zeros(cnt.shape, dtype=bool)
                for fi in range(len(design.FLATS)):
                    e0, e1 = exit_slice(0, fi)
                    box_ok[:, e0:e1] = True
                ev = cnt >= design.MIN_TRADES_CONFIG
                share_box = float(np.mean(mean[ev & box_ok] > 0)) if (ev & box_ok).any() else np.nan
                if num["evaluable configs"] > 0:
                    a, e = np.unravel_index(np.nanargmax(np.where(ev, t, np.nan)), t.shape)
                    best_name = names[a * cnt.shape[1] + e]
                else:
                    best_name = ""
                cell_rows.append({"market": key, "session": skey, "side": side, "days": len(sd),
                                  "signal days (5 min)": int(np.sum(direction[design.TIMEFRAMES.index(5)]
                                                                    == (1 if side == "long" else -1))),
                                  "evaluable configs": num["evaluable configs"], "share configs > 0": num["share > 0"],
                                  "share box-stop configs > 0": share_box, "best t": num["best t"],
                                  "best config": best_name, "configs t > 2": num["configs t > 2"],
                                  "median box ticks": float(np.nanmedian(extras[0]["box_size"]))})
                for a in range(cnt.shape[0]):
                    for e in range(cnt.shape[1]):
                        config_rows.append({"market": key, "session": skey, "side": side,
                                            "config": names[a * cnt.shape[1] + e],
                                            "tf": design.TIMEFRAMES[a],
                                            "stop": design.STOPS[e // (len(design.FLATS) * n_t)],
                                            "flat": design.FLATS[(e // n_t) % len(design.FLATS)],
                                            "target": design.TARGET_LABELS[e % n_t],
                                            "trades": int(cnt[a, e]), "mean R": mean[a, e], "t": t[a, e]})
            print(key, skey, len(sd), "days", round(time.time() - t0, 1), "s", flush=True)
        del arr, atr
    cells = pd.DataFrame(cell_rows)
    cells.to_csv(os.path.join(OUT, "grid_cells.csv"), index=False, float_format="%.4f")
    pd.DataFrame(config_rows).to_csv(os.path.join(OUT, "grid_configs.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    print(cells.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
