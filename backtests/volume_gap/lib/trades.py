"""
Limit entries in the gap and exits, simulated on the range bars (one pass per event for all exits).

Direction: we trade IN THE DIRECTION OF THE GAP when price comes back into it
(bearish gap -> sell limit inside the gap, above the market; bullish gap -> buy limit below the market).
The MIRROR trade (same fill, opposite direction, mirrored stop and target) is also computed:
it is used for the null test (does the gap side matter, or is it only the geometry of the exits?).

Entry levels (bearish gap; bullish is symmetric):
    0 near   bottom of the gap (first price touched when price comes back up)
    1 mid    middle of the gap
    2 far    top of the gap
    3 stack  bottom of the longest run of sell imbalances in the gap (no trade if there is no run of 2+)
The order is placed at confirm_ts (close of candle i + m). It is skipped if price is already beyond the level.
It is cancelled at the expiry or at 15:50.

Fills (conservative, same rules as nq_footprint):
    limit entry / target : filled at the limit price only if a bar trades 1 tick through it
    stop                 : stop price + 1 tick (or bar open + 1 tick if the bar opens beyond the stop)
    time exit / flat     : open of the first bar at or after the deadline, 1 tick against us
    the fill bar can hit the stop, not the target; stop and target in the same bar -> stop
"""
import numpy as np
from numba import njit

LEVELS = ["near", "mid", "far", "stack"]
EXITS = [
    # (name, stop type, target, time stop in minutes or 0)
    ("zone_1R", "zone", ("R", 1.0), 0),
    ("zone_1.5R", "zone", ("R", 1.5), 0),
    ("zone_2R", "zone", ("R", 2.0), 0),
    ("zone_3R", "zone", ("R", 3.0), 0),
    ("candle_1R", "candle", ("R", 1.0), 0),
    ("candle_2R", "candle", ("R", 2.0), 0),
    ("fix_tp10_sl10", ("pts", 10), ("pts", 10), 0),
    ("fix_tp20_sl10", ("pts", 10), ("pts", 20), 0),
    ("fix_tp20_sl20", ("pts", 20), ("pts", 20), 0),
    ("fix_tp40_sl20", ("pts", 20), ("pts", 40), 0),
    ("zone_1.5R_30min", "zone", ("R", 1.5), 30),
    ("zone_2R_30min", "zone", ("R", 2.0), 30),
]
EXPIRIES = [30, 0]   # minutes after confirm_ts, 0 = until 15:50
MIN_NS = 60 * 1_000_000_000
DAY_NS = 86_400 * 1_000_000_000


def entry_prices(ev):
    """(events, 4) entry prices in ticks, -1 = no order."""
    side = ev["side"].values
    zlo = ev["zone_lo"].values
    zhi = ev["zone_hi"].values
    slo = ev["stack_lo"].values
    shi = ev["stack_hi"].values
    out = np.full((len(ev), 4), -1, np.int64)
    bear = side == -1
    out[:, 1] = (zlo + zhi) // 2
    out[bear, 0] = zlo[bear]
    out[bear, 2] = zhi[bear]
    out[~bear, 0] = zhi[~bear]
    out[~bear, 2] = zlo[~bear]
    has = (ev["imb_stack"].values >= 2)
    out[bear & has, 3] = slo[bear & has]
    out[~bear & has, 3] = shi[~bear & has]
    return out


def exit_levels(ev, entry, pts_scale, tick):
    """
    Stop and target distances (ticks, > 0) for every event x level x exit, for a trade in the gap direction.
    Returns sl_dist, tp_dist of shape (events, 4, n_exits) and time_stop minutes (n_exits).
    """
    side = ev["side"].values
    zlo = ev["zone_lo"].values
    zhi = ev["zone_hi"].values
    height = zhi - zlo + 1
    buf = np.maximum(2, np.rint(0.25 * height)).astype(np.int64)
    zone_stop = np.where(side == -1, zhi + buf, zlo - buf)
    cand_stop = np.where(side == -1, ev["cand_hi"].values + 2, ev["cand_lo"].values - 2)
    ne = len(EXITS)
    sl = np.zeros((len(ev), 4, ne), np.int64)
    tp = np.zeros((len(ev), 4, ne), np.int64)
    tstop = np.zeros(ne, np.int64)
    for j, (name, st, tg, tmin) in enumerate(EXITS):
        tstop[j] = tmin
        for lv in range(4):
            p = entry[:, lv]
            if st == "zone":
                d = np.abs(zone_stop - p)
            elif st == "candle":
                d = np.abs(cand_stop - p)
            else:
                d = np.full(len(ev), int(round(st[1] * pts_scale / tick)))
            d = np.maximum(d, 1)
            if tg[0] == "R":
                t = np.maximum(1, np.rint(tg[1] * d)).astype(np.int64)
            else:
                t = np.full(len(ev), int(round(tg[1] * pts_scale / tick)))
            sl[:, lv, j] = d
            tp[:, lv, j] = t
    return sl, tp, tstop


@njit(cache=True)
def _run(ts, o, h, l, start_idx, side, price, last_close, exp_ts, flat_ts, sl, tp, tstop_ns, through, slip,
         out_pnl, out_mir, out_fill_ts, out_exit_ts):
    """
    One event x one level x one expiry per row. sl, tp: (rows, n_exits) in ticks.
    out_pnl / out_mir: pnl in ticks before commission (NaN = no fill). out_fill_ts: fill time (or -1).
    """
    nrow = len(side)
    ne = sl.shape[1]
    nb = len(ts)
    for r in range(nrow):
        P = price[r]
        s = side[r]
        out_fill_ts[r] = -1
        for e in range(ne):
            out_pnl[r, e] = np.nan
            out_mir[r, e] = np.nan
            out_exit_ts[r, e] = -1
        if P < 0:
            continue
        # price already beyond the level when the order is placed
        if s == -1 and last_close[r] >= P:
            continue
        if s == 1 and last_close[r] <= P:
            continue
        # entry
        j = start_idx[r]
        fill = -1
        while j < nb and ts[j] < exp_ts[r]:
            if s == -1:
                if h[j] >= P + through:
                    fill = j
                    break
            else:
                if l[j] <= P - through:
                    fill = j
                    break
            j += 1
        if fill < 0:
            continue
        out_fill_ts[r] = ts[fill]
        # exits: real trade (direction s) and mirror (direction -s), all exits in one pass
        for mirror in range(2):
            d = s
            if mirror == 1:
                d = -s
            done = np.zeros(ne, np.bool_)
            res = np.zeros(ne)
            ex_ts = np.full(ne, -1, np.int64)
            n_done = 0
            deadline = np.empty(ne, np.int64)
            for e in range(ne):
                deadline[e] = flat_ts[r]
                if tstop_ns[e] > 0:
                    if ts[fill] + tstop_ns[e] < flat_ts[r]:
                        deadline[e] = ts[fill] + tstop_ns[e]
            k = fill
            while k < nb and n_done < ne:
                for e in range(ne):
                    if done[e]:
                        continue
                    stop = P - d * sl[r, e]
                    target = P + d * tp[r, e]
                    # time exit / flat (not on the fill bar)
                    if k > fill and ts[k] >= deadline[e]:
                        res[e] = d * (o[k] - d * slip - P)
                        ex_ts[e] = ts[k]
                        done[e] = True
                        n_done += 1
                        continue
                    hit_stop = False
                    if d == 1 and l[k] <= stop:
                        hit_stop = True
                    if d == -1 and h[k] >= stop:
                        hit_stop = True
                    if hit_stop:
                        px = stop
                        if k > fill:
                            if d == 1 and o[k] < stop:
                                px = o[k]
                            if d == -1 and o[k] > stop:
                                px = o[k]
                        res[e] = d * (px - d * slip - P)
                        ex_ts[e] = ts[k]
                        done[e] = True
                        n_done += 1
                        continue
                    if k > fill:
                        if d == 1 and h[k] >= target + through:
                            res[e] = d * (target - P)
                            ex_ts[e] = ts[k]
                            done[e] = True
                            n_done += 1
                        elif d == -1 and l[k] <= target - through:
                            res[e] = d * (target - P)
                            ex_ts[e] = ts[k]
                            done[e] = True
                            n_done += 1
                k += 1
            for e in range(ne):
                if not done[e]:
                    # data ended: close at the last close
                    res[e] = d * (o[nb - 1] - d * slip - P)
                    ex_ts[e] = ts[nb - 1]
                if mirror == 0:
                    out_pnl[r, e] = res[e]
                    out_exit_ts[r, e] = ex_ts[e]
                else:
                    out_mir[r, e] = res[e]


def simulate(bars, ev, pts_scale, tick, through=1, slip=1, expiries=None, return_exit_ts=False):
    """
    All outcomes of the events ev. Returns pnl, mirror (events, 4 levels, n_expiries, n_exits) in ticks before
    commission (NaN = no trade) and fill_ts (events, 4, n_expiries). With return_exit_ts, also the exit
    time of the real trade (events, 4, n_expiries, n_exits).
    """
    if expiries is None:
        expiries = EXPIRIES
    ts = bars["ts"]
    entry = entry_prices(ev)
    sl, tp, tstop = exit_levels(ev, entry, pts_scale, tick)
    nev = len(ev)
    ne = len(EXITS)
    nx = len(expiries)
    start_idx = np.searchsorted(ts, ev["confirm_ts"].values, side="left")
    flat = ev["day"].values * DAY_NS + 15 * 60 * MIN_NS + 55 * MIN_NS
    cancel = ev["day"].values * DAY_NS + 15 * 60 * MIN_NS + 50 * MIN_NS
    rows = {"start": [], "side": [], "price": [], "last": [], "exp": [], "flat": [], "sl": [], "tp": []}
    for lv in range(4):
        for xi, xm in enumerate(expiries):
            if xm == 0:
                exp_ts = cancel
            else:
                exp_ts = np.minimum(ev["confirm_ts"].values + xm * MIN_NS, cancel)
            rows["start"].append(start_idx)
            rows["side"].append(ev["side"].values)
            rows["price"].append(entry[:, lv])
            rows["last"].append(ev["last_close"].values)
            rows["exp"].append(exp_ts)
            rows["flat"].append(flat)
            rows["sl"].append(sl[:, lv, :])
            rows["tp"].append(tp[:, lv, :])
    for kk in rows:
        rows[kk] = np.concatenate(rows[kk]).astype(np.int64)
    nrow = len(rows["side"])
    out_pnl = np.empty((nrow, ne))
    out_mir = np.empty((nrow, ne))
    out_fill = np.empty(nrow, np.int64)
    out_exit = np.empty((nrow, ne), np.int64)
    _run(ts, bars["o"].astype(np.int64), bars["h"].astype(np.int64), bars["l"].astype(np.int64),
         rows["start"], rows["side"], rows["price"], rows["last"], rows["exp"], rows["flat"],
         rows["sl"].reshape(nrow, ne), rows["tp"].reshape(nrow, ne), tstop * MIN_NS, through, slip,
         out_pnl, out_mir, out_fill, out_exit)
    # rows are ordered level, expiry, event
    pnl = out_pnl.reshape(4, nx, nev, ne).transpose(2, 0, 1, 3)
    mir = out_mir.reshape(4, nx, nev, ne).transpose(2, 0, 1, 3)
    fill_ts = out_fill.reshape(4, nx, nev).transpose(2, 0, 1)
    if return_exit_ts:
        exit_ts = out_exit.reshape(4, nx, nev, ne).transpose(2, 0, 1, 3)
        return pnl, mir, fill_ts, exit_ts
    return pnl, mir, fill_ts
