"""
Return of price to a stack, invalidation, limit entries and exits (one pass on the range bars per stack).

For a sell stack (side -1, we SELL when price comes back up; a buy stack is the mirror image):

    1. ARMING   after the stack candle closes, the level is armed the first time a bar trades entirely more than
                CLEAR points below the near edge (price has left the level). Not armed within its life -> no trade.
    2. ORDERS   5 sell limits (prices in ticks), all live from the arming:
                    front  = near edge - 1 row   (just before the stack)
                    near   = near edge           (bottom of the stack)
                    mid    = middle of the stack
                    far    = far edge            (top of the stack)
                    beyond = far edge + 1 row    (just after the stack)
                A limit is filled when a bar trades 1 tick through it.
    3. INVALIDATION  ("price has already reacted on this level"), checked bar by bar AFTER the fill check:
                approach zone = within D points below the near edge.
                react : price entered the approach zone without filling, then traded REACT points lower
                        (it bounced before reaching the level) -> the level is dead.
                dwell : price stayed in the approach zone DWELL seconds in a row without filling -> dead.
                Modes: 0 none, 1 react D1, 2 react D2, 3 react + dwell D1, 4 react + dwell D2.
                A fill counts for a mode only if the level was not dead before the fill bar.
    4. EXITS    for every filled level, the 11 exits, real trade and mirror trade (same fill, opposite side).

Fills: stop + 1 tick (or bar open + 1 tick if the bar opens beyond), target only if traded through by 1 tick,
time exit / flat at the open of the first bar at or after the deadline - 1 tick, stop first if both in one bar,
the fill bar can hit the stop but not the target.
"""
import numpy as np
from numba import njit

LEVELS = ["front", "near", "mid", "far", "beyond"]
MODES = ["none", "react_D1", "react_D2", "react_dwell_D1", "react_dwell_D2"]
EXITS = [
    # name, stop ("zone" = beyond the far edge, or NQ points), target (R multiple or NQ points), time stop minutes
    ("zone_1R", "zone", ("R", 1.0), 0),
    ("zone_1.5R", "zone", ("R", 1.5), 0),
    ("zone_2R", "zone", ("R", 2.0), 0),
    ("zone_3R", "zone", ("R", 3.0), 0),
    ("zone_2R_30min", "zone", ("R", 2.0), 30),
    ("fix_tp5_sl5", 5.0, ("pts", 5.0), 0),
    ("fix_tp10_sl5", 5.0, ("pts", 10.0), 0),
    ("fix_tp10_sl10", 10.0, ("pts", 10.0), 0),
    ("fix_tp20_sl10", 10.0, ("pts", 20.0), 0),
    ("fix_tp20_sl20", 20.0, ("pts", 20.0), 0),
    ("fix_tp40_sl20", 20.0, ("pts", 40.0), 0),
]
MIN_NS = 60 * 1_000_000_000
SEC_NS = 1_000_000_000


def level_prices(st, row):
    side = st["side"]
    near = st["near"]
    far = st["far"]
    out = np.zeros((len(side), 5), np.int64)
    # side -1: price comes from below, "front" is below the near edge ; side +1: the mirror
    out[:, 0] = near + side * row
    out[:, 1] = near
    out[:, 2] = (near + far) // 2
    out[:, 3] = far
    out[:, 4] = far - side * row
    return out


def exit_distances(st, prices, scale, tick):
    """Stop and target distances in ticks, shape (stacks, 5, n_exits), and time stops in minutes."""
    side = st["side"]
    far = st["far"]
    height = np.abs(st["far"] - st["near"]) + 1
    buf = np.maximum(2, np.rint(0.25 * height)).astype(np.int64)
    ne = len(EXITS)
    sl = np.zeros((len(side), 5, ne), np.int64)
    tp = np.zeros((len(side), 5, ne), np.int64)
    tstop = np.zeros(ne, np.int64)
    for e, (name, stop, target, tmin) in enumerate(EXITS):
        tstop[e] = tmin
        for lv in range(5):
            p = prices[:, lv]
            if stop == "zone":
                # stop beyond the far edge (or beyond the entry if the entry is already past the far edge),
                # plus a buffer of max(2 ticks, 25 % of the stack height)
                d = np.maximum(-side * (far - p), 0) + buf
            else:
                d = np.full(len(side), int(round(stop * scale / tick)))
            if target[0] == "R":
                t = np.maximum(1, np.rint(target[1] * d)).astype(np.int64)
            else:
                t = np.full(len(side), int(round(target[1] * scale / tick)))
            sl[:, lv, e] = d
            tp[:, lv, e] = t
    return sl, tp, tstop


@njit(cache=True)
def _exit_pass(ts, o, h, l, fill, P, d, sl, tp, deadline, through, slip, res, res_ts):
    """All exits of one trade of direction d (1 long, -1 short) entered at P on bar fill. res in ticks, res_ts exit time."""
    nb = len(ts)
    ne = len(sl)
    done = np.zeros(ne, np.bool_)
    n_done = 0
    k = fill
    while k < nb and n_done < ne:
        for e in range(ne):
            if done[e]:
                continue
            stop = P - d * sl[e]
            target = P + d * tp[e]
            if k > fill and ts[k] >= deadline[e]:
                res[e] = d * (o[k] - d * slip - P)
                res_ts[e] = ts[k]
                done[e] = True
                n_done += 1
                continue
            hit = False
            if d == 1 and l[k] <= stop:
                hit = True
            if d == -1 and h[k] >= stop:
                hit = True
            if hit:
                px = stop
                if k > fill:
                    if d == 1 and o[k] < stop:
                        px = o[k]
                    if d == -1 and o[k] > stop:
                        px = o[k]
                res[e] = d * (px - d * slip - P)
                res_ts[e] = ts[k]
                done[e] = True
                n_done += 1
                continue
            if k > fill:
                if d == 1 and h[k] >= target + through:
                    res[e] = d * (target - P)
                    res_ts[e] = ts[k]
                    done[e] = True
                    n_done += 1
                elif d == -1 and l[k] <= target - through:
                    res[e] = d * (target - P)
                    res_ts[e] = ts[k]
                    done[e] = True
                    n_done += 1
        k += 1
    for e in range(ne):
        if not done[e]:
            res[e] = d * (o[nb - 1] - d * slip - P)
            res_ts[e] = ts[nb - 1]


@njit(cache=True)
def run(ts, o, h, l, start_idx, side, near, prices, life_end, flat, clear, near_d, react, dwell_ns, sl, tp,
        tstop_ns, through, slip, out_fill_ts, out_valid, out_pnl, out_mir, out_arm_ts, out_exit_ts):
    """
    out_fill_ts (stacks, 5) fill time or -1 ; out_valid (stacks, 5 levels, 5 modes) ;
    out_pnl / out_mir (stacks, 5, n_exits) ticks before commission, NaN when not filled ; out_arm_ts (stacks) ;
    out_exit_ts (stacks, 5, n_exits) exit time of the real trade.
    near_d: the 2 values of D in ticks.
    """
    ns = len(side)
    nb = len(ts)
    ne = sl.shape[2]
    for r in range(ns):
        s = side[r]
        Ne = near[r]
        out_arm_ts[r] = -1
        for lv in range(5):
            out_fill_ts[r, lv] = -1
            for m in range(5):
                out_valid[r, lv, m] = False
            for e in range(ne):
                out_pnl[r, lv, e] = np.nan
                out_mir[r, lv, e] = np.nan
                out_exit_ts[r, lv, e] = -1
        # 1. arming
        j = start_idx[r]
        armed = False
        while j < nb and ts[j] < life_end[r]:
            if s == -1:
                if h[j] < Ne - clear:
                    armed = True
            else:
                if l[j] > Ne + clear:
                    armed = True
            if armed:
                break
            j += 1
        if not armed:
            continue
        out_arm_ts[r] = ts[j]
        j += 1
        # 2-3. fills and invalidation
        fill_bar = np.full(5, -1, np.int64)
        n_filled = 0
        approached = np.zeros(2, np.bool_)
        dwell_start = np.full(2, -1, np.int64)
        react_dead = np.full(2, -1, np.int64)     # bar index of death
        dwell_dead = np.full(2, -1, np.int64)
        while j < nb and ts[j] < life_end[r] and n_filled < 5:
            for lv in range(5):
                if fill_bar[lv] >= 0:
                    continue
                P = prices[r, lv]
                if s == -1 and h[j] >= P + through:
                    fill_bar[lv] = j
                    n_filled += 1
                elif s == 1 and l[j] <= P - through:
                    fill_bar[lv] = j
                    n_filled += 1
            for q in range(2):
                D = near_d[q]
                inzone = False
                if s == -1 and h[j] >= Ne - D:
                    inzone = True
                if s == 1 and l[j] <= Ne + D:
                    inzone = True
                if inzone:
                    approached[q] = True
                    if dwell_start[q] < 0:
                        dwell_start[q] = ts[j]
                    elif dwell_dead[q] < 0 and ts[j] - dwell_start[q] >= dwell_ns:
                        dwell_dead[q] = j
                else:
                    dwell_start[q] = -1
                    if approached[q] and react_dead[q] < 0:
                        if s == -1 and l[j] <= Ne - D - react:
                            react_dead[q] = j
                        if s == 1 and h[j] >= Ne + D + react:
                            react_dead[q] = j
            j += 1
        # 4. exits
        for lv in range(5):
            fb = fill_bar[lv]
            if fb < 0:
                continue
            out_fill_ts[r, lv] = ts[fb]
            # validity per mode: dead strictly before the fill bar -> not valid
            out_valid[r, lv, 0] = True
            for q in range(2):
                rd = react_dead[q]
                dd = dwell_dead[q]
                ok_react = rd < 0 or rd >= fb
                ok_dwell = dd < 0 or dd >= fb
                out_valid[r, lv, 1 + q] = ok_react
                out_valid[r, lv, 3 + q] = ok_react and ok_dwell
            P = prices[r, lv]
            deadline = np.empty(ne, np.int64)
            for e in range(ne):
                deadline[e] = flat[r]
                if tstop_ns[e] > 0 and ts[fb] + tstop_ns[e] < flat[r]:
                    deadline[e] = ts[fb] + tstop_ns[e]
            res = np.zeros(ne)
            res_ts = np.full(ne, -1, np.int64)
            _exit_pass(ts, o, h, l, fb, P, s, sl[r, lv], tp[r, lv], deadline, through, slip, res, res_ts)
            for e in range(ne):
                out_pnl[r, lv, e] = res[e]
                out_exit_ts[r, lv, e] = res_ts[e]
            _exit_pass(ts, o, h, l, fb, P, -s, sl[r, lv], tp[r, lv], deadline, through, slip, res, res_ts)
            for e in range(ne):
                out_mir[r, lv, e] = res[e]
