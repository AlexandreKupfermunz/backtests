"""
Recode by hand (simple Python loops, no numba, no engine).

For sessions drawn at random:
1. rebuild the path tick by tick from the bars;
2. rebuild the state machine of each active level, level by level;
3. compare the list of fills with the engine's list;
4. for random fills, redo 3 TP/SL exits and 2 trailing stops
   walking tick by tick, and compare.

    python scripts/s03_independent_check.py [file|cache] [n_sessions_checked] [n_sessions_replayed]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config as cfg                                     # noqa: E402
from lib.data_loader import load_bars, load_pre_open_cache   # noqa: E402
from lib import pipeline, exits                           # noqa: E402
from lib.sessions import session_end_utc                  # noqa: E402


def tick_path(b):
    """Path tick by tick: list of (price, time)."""
    out = []
    for row in b.itertuples(index=False):
        if row.c >= row.o:
            pts = [row.o, row.l, row.h, row.c]
        else:
            pts = [row.o, row.h, row.l, row.c]
        for v in pts:
            if len(out) == 0:
                out.append((v, row.t))
                continue
            x = out[-1][0]
            while x != v:
                if v > x:
                    x = x + 1
                else:
                    x = x - 1
                out.append((x, row.t))
    return out


def level_fills(path, L, state, touched, rearm, ft, last_entry, max_fills):
    """State machine of ONE level. Returns (list of (index, side), final state)."""
    fills = []
    n_today = 0
    if state == 2:
        state = 0
    p0 = path[0][0]
    if state == 1 and p0 < L:
        state = 0
        touched = 0
    if state == -1 and p0 > L:
        state = 0
        touched = 0
    for i in range(len(path)):
        x, t = path[i]
        if state == 0:
            if x >= L + rearm:
                state = 1
            elif x <= L - rearm:
                state = -1
            continue
        if state == 1:
            if x <= L - ft:
                if t < last_entry:
                    fills.append((i, 1))
                n_today += 1
                touched = 0
                if n_today >= max_fills:
                    state = 2
                else:
                    state = 0
            elif x <= L:
                touched = 1
            elif touched == 1 and x >= L + rearm:
                touched = 0
        elif state == -1:
            if x >= L + ft:
                if t < last_entry:
                    fills.append((i, -1))
                n_today += 1
                touched = 0
                if n_today >= max_fills:
                    state = 2
                else:
                    state = 0
            elif x >= L:
                touched = 1
            elif touched == 1 and x <= L - rearm:
                touched = 0
    return fills, state, touched


def walk_tp_sl(path, i0, entry, side, tp, sl, flat_t, slip):
    for i in range(i0, len(path)):
        x, t = path[i]
        if t >= flat_t:
            break
        g = side * (x - entry)
        if g >= tp + 1:
            return tp
        if g <= -sl:
            return -(sl + slip)
    last = i0
    for i in range(i0, len(path)):
        if path[i][1] < flat_t:
            last = i
    return side * (path[last][0] - entry) - slip


def walk_trail(path, i0, entry, side, sl0, act, trail, tp, flat_t, slip):
    best = 0
    stop = -sl0
    for i in range(i0, len(path)):
        x, t = path[i]
        if t >= flat_t:
            break
        g = side * (x - entry)
        if tp > 0 and g >= tp + 1:
            return tp
        if g <= stop:
            return stop - slip
        if g > best:
            best = g
        if best >= act:
            if best - trail > stop:
                stop = best - trail
    last = i0
    for i in range(i0, len(path)):
        if path[i][1] < flat_t:
            last = i
    return side * (path[last][0] - entry) - slip


def main():
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1])
    else:
        raw = cfg.RAW_FILE
    n_check = 6
    if len(sys.argv) > 2:
        n_check = int(sys.argv[2])
    # Python loops are slow: only the first sessions are replayed
    max_sessions = 40
    if len(sys.argv) > 3:
        max_sessions = int(sys.argv[3])
    out = cfg.RESULTS_DIR
    ev = pd.read_parquet(out / "events.parquet")
    lv = pd.read_parquet(out / "levels.parquet")
    pz = np.load(out / "paths.npz")
    paths = {k: pz[k] for k in pz.files}
    paths["horizons"] = list(paths["horizons"])

    use_cache = False
    if cfg.SOURCE == "pre_open_cache":
        if len(sys.argv) == 1 or sys.argv[1] == "cache":
            use_cache = True
    if use_cache:
        bars = load_pre_open_cache(cfg.PRE_OPEN_PARTS, cfg.CACHE_DIR, cfg.PRE_OPEN_TIMEZONE)
    else:
        bars = load_bars(raw, cfg.CACHE_DIR, cfg.TICK_SIZE, cfg.RAW_TIMEZONE)
    # keep only the start of the data (memory)
    cutoff = bars["ts"].iloc[0] + pd.Timedelta(days=int(max_sessions * 1.6) + 5)
    bars = bars[bars["ts"] < cutoff].reset_index(drop=True)
    bars, sessions = pipeline.prepare(bars, cfg)
    sessions = sessions[:max_sessions]
    grouped = bars.groupby("session", sort=True)
    rng = np.random.default_rng(3)

    # ALL sessions are replayed at the "state" level (states carry from one session to the next),
    # but only n_check sessions are compared in detail
    check_sessions = set(rng.choice(np.arange(1, len(sessions)), size=min(n_check, len(sessions) - 1), replace=False))
    state = {}
    touched = {}
    ok_fill = 0
    bad_fill = 0
    ok_exit = 0
    bad_exit = 0
    ev_index = {}
    for i, row in enumerate(ev[["gid", "s_idx", "side"]].itertuples(index=False)):
        ev_index.setdefault((row.s_idx, row.gid), []).append(i)

    for s_idx, sess in enumerate(sessions):
        b = grouped.get_group(sess)
        path = tick_path(b)
        flat_t = session_end_utc(sess) - cfg.FLAT_BEFORE_END_MIN * 60
        active = lv[(lv["created_idx"] < s_idx) & (lv["created_idx"] >= s_idx - cfg.MAX_AGE_SESSIONS)]
        for r in active.itertuples(index=False):
            st0 = state.get(r.gid, 0)
            to0 = touched.get(r.gid, 0)
            fills, st1, to1 = level_fills(path, r.price, st0, to0, cfg.REARM_TICKS, cfg.FILL_THROUGH_TICKS, flat_t,
                                          cfg.MAX_FILLS_PER_SESSION)
            state[r.gid] = st1
            touched[r.gid] = to1
            if s_idx not in check_sessions:
                continue
            mine = ev_index.get((s_idx, r.gid), [])
            if len(mine) == len(fills) and all(ev["side"].iat[m] == f[1] for m, f in zip(mine, fills)):
                ok_fill += 1
            else:
                bad_fill += 1
                print("  fills differ: session", sess, "level", r.gid, "engine", len(mine), "hand", len(fills))
                continue
            # sorties
            for m, (i0, side) in zip(mine, fills):
                e = ev.iloc[m]
                one = e.to_frame().T
                for (tp, sl) in [(8, 8), (20, 12), (40, 30)]:
                    tp_a = np.array([float(tp)])
                    sl_a = np.array([float(sl)])
                    sub = {k: (v[m:m + 1] if isinstance(v, np.ndarray) and v.ndim >= 1 and len(v) == len(ev) else v)
                           for k, v in paths.items()}
                    mine_res = exits.evaluate_tp_sl(tp_a, sl_a, "end", sub, cfg.STOP_SLIPPAGE_TICKS)[0]
                    hand = walk_tp_sl(path, i0, int(e["entry"]), side, tp, sl, flat_t, cfg.STOP_SLIPPAGE_TICKS)
                    if abs(mine_res - hand) < 1e-9:
                        ok_exit += 1
                    else:
                        bad_exit += 1
                        if bad_exit <= 10:
                            print("  TP/SL differ", tp, sl, "engine", mine_res, "hand", hand)
                for c in [0, 7]:
                    tc = exits.TRAILING_CONFIGS[c]
                    hand = walk_trail(path, i0, int(e["entry"]), side, tc["sl0"], tc["act"], tc["trail"], tc["tp"],
                                      flat_t, cfg.STOP_SLIPPAGE_TICKS)
                    mine_res = paths["trail"][m, c]
                    if abs(mine_res - hand) < 1e-6:
                        ok_exit += 1
                    else:
                        bad_exit += 1
                        if bad_exit <= 10:
                            print("  trailing differs", c, "engine", mine_res, "hand", hand)

    print("fills  : %d levels identical, %d different" % (ok_fill, bad_fill))
    print("exits  : %d identical, %d different" % (ok_exit, bad_exit))


if __name__ == "__main__":
    main()
