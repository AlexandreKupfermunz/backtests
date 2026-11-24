"""
Engine: price path, level touches, path table, trailing stops.

The price path
-----------------
A range bar only has O, H, L, C. We assume the path:
    up bar   (C >= O) : O -> L -> H -> C
    down bar (C <  O) : O -> H -> L -> C
Each point of this path is a "waypoint". Between two waypoints
price moves in a straight line (up or down), so we always know in
which order it touches the prices.

The levels
-----------
Each level has a state:
    0  : not armed (price is too close, we wait for it to move away)
    1  : armed for a LONG (price is above, we wait for it to come down)
   -1  : armed for a SHORT (price is below)
    2  : blocked until the next session (MAX_FILLS_PER_SESSION reached)
The level arms when price moves REARM_TICKS away.
A limit order is placed AT the level. It is filled if price trades through
the level by FILL_THROUGH_TICKS (otherwise we call it "touched without fill").
After a fill, the level goes back to 0: price must move away
again before a second trade.
"""
import numpy as np
from numba import njit

INT_BIG = 2_000_000_000


@njit(cache=True)
def make_waypoints(o, h, l, c, t):
    n = len(o)
    p = np.empty(4 * n, dtype=np.int32)
    wt = np.empty(4 * n, dtype=np.int64)
    m = 0
    for i in range(n):
        if c[i] >= o[i]:
            a = l[i]
            b = h[i]
        else:
            a = h[i]
            b = l[i]
        for v in (o[i], a, b, c[i]):
            if m > 0 and p[m - 1] == v:
                continue
            p[m] = v
            wt[m] = t[i]
            m = m + 1
    return p[:m], wt[:m]


@njit(cache=True)
def _watch_add(j, watch, nw, in_watch):
    if in_watch[j] == 0:
        watch[nw] = j
        in_watch[j] = 1
        nw = nw + 1
    return nw


@njit(cache=True)
def detect_fills(p, wt, lv_price, state, touched, n_fill, n_miss,
                 seen_lo, seen_hi, zone_lo, zone_hi,
                 fill_through, rearm, last_entry_sec, max_events, max_fills_session):
    """
    Walks the path of one session and returns the fills.
    lv_price must be sorted (ascending). The state arrays are modified.
    Output (one row per fill):
        lvl, wp, side, fill_no, miss_no, traversed, start_price
    """
    n_lv = len(lv_price)
    out_lvl = np.empty(max_events, dtype=np.int32)
    out_wp = np.empty(max_events, dtype=np.int32)
    out_side = np.empty(max_events, dtype=np.int8)
    out_fill_no = np.empty(max_events, dtype=np.int32)
    out_miss_no = np.empty(max_events, dtype=np.int32)
    out_trav = np.empty(max_events, dtype=np.int8)
    out_start = np.empty(max_events, dtype=np.int32)
    ne = 0

    watch = np.empty(n_lv + 1, dtype=np.int32)
    in_watch = np.zeros(n_lv, dtype=np.int8)
    nw = 0

    n = len(p)
    if n == 0:
        return out_lvl[:0], out_wp[:0], out_side[:0], out_fill_no[:0], out_miss_no[:0], out_trav[:0], out_start[:0]

    fills_today = np.zeros(n_lv, dtype=np.int32)

    # session open: a gap through an armed level disarms it
    p0 = p[0]
    for j in range(n_lv):
        if state[j] == 2:
            state[j] = 0           # level blocked yesterday: re-activate it
        if state[j] == 1 and p0 < lv_price[j]:
            state[j] = 0
            touched[j] = 0
        elif state[j] == -1 and p0 > lv_price[j]:
            state[j] = 0
            touched[j] = 0
        if state[j] == 0 or touched[j] == 1:
            nw = _watch_add(j, watch, nw, in_watch)

    run_min = p0
    run_max = p0

    for k in range(n):
        x = p[k]
        if x < run_min:
            run_min = x
        if x > run_max:
            run_max = x

        # 1) arming and missed touches (only the watched levels)
        i = nw - 1
        while i >= 0:
            j = watch[i]
            L = lv_price[j]
            remove = False
            if state[j] == 0:
                if x >= L + rearm:
                    state[j] = 1
                    remove = True
                elif x <= L - rearm:
                    state[j] = -1
                    remove = True
            elif touched[j] == 1:
                if state[j] == 1 and x >= L + rearm:
                    n_miss[j] += 1
                    touched[j] = 0
                    remove = True
                elif state[j] == -1 and x <= L - rearm:
                    n_miss[j] += 1
                    touched[j] = 0
                    remove = True
            else:
                remove = True
            if remove:
                in_watch[j] = 0
                nw = nw - 1
                watch[i] = watch[nw]
            i = i - 1

        if k + 1 >= n:
            break
        a = x
        b = p[k + 1]
        # the fill happens in the bar of the end point of the segment
        can_trade = wt[k + 1] < last_entry_sec

        # 2) segment a -> b
        if b < a:
            lo_i = np.searchsorted(lv_price, b, side="left")
            hi_i = np.searchsorted(lv_price, a + fill_through, side="left")
            for jj in range(hi_i - 1, lo_i - 1, -1):     # from highest to lowest
                j = jj
                if state[j] != 1:
                    continue
                L = lv_price[j]
                fill_px = L - fill_through
                if fill_px >= b and fill_px < a:
                    if can_trade and ne < max_events:
                        mn = run_min
                        if fill_px < mn:
                            mn = fill_px
                        trav = 0
                        if (seen_lo[j] == 1 or mn <= zone_lo[j]) and (seen_hi[j] == 1 or run_max >= zone_hi[j]):
                            trav = 1
                        out_lvl[ne] = j
                        out_wp[ne] = k
                        out_side[ne] = 1
                        out_fill_no[ne] = n_fill[j]
                        out_miss_no[ne] = n_miss[j]
                        out_trav[ne] = trav
                        out_start[ne] = fill_px
                        ne = ne + 1
                    n_fill[j] += 1
                    fills_today[j] += 1
                    touched[j] = 0
                    if fills_today[j] >= max_fills_session:
                        state[j] = 2       # blocked until the next session
                    else:
                        state[j] = 0
                        nw = _watch_add(j, watch, nw, in_watch)
                elif L >= b:
                    touched[j] = 1
                    nw = _watch_add(j, watch, nw, in_watch)
        elif b > a:
            lo_i = np.searchsorted(lv_price, a - fill_through, side="right")
            hi_i = np.searchsorted(lv_price, b, side="right")
            for jj in range(lo_i, hi_i):                 # from lowest to highest
                j = jj
                if state[j] != -1:
                    continue
                L = lv_price[j]
                fill_px = L + fill_through
                if fill_px <= b and fill_px > a:
                    if can_trade and ne < max_events:
                        mx = run_max
                        if fill_px > mx:
                            mx = fill_px
                        trav = 0
                        if (seen_lo[j] == 1 or run_min <= zone_lo[j]) and (seen_hi[j] == 1 or mx >= zone_hi[j]):
                            trav = 1
                        out_lvl[ne] = j
                        out_wp[ne] = k
                        out_side[ne] = -1
                        out_fill_no[ne] = n_fill[j]
                        out_miss_no[ne] = n_miss[j]
                        out_trav[ne] = trav
                        out_start[ne] = fill_px
                        ne = ne + 1
                    n_fill[j] += 1
                    fills_today[j] += 1
                    touched[j] = 0
                    if fills_today[j] >= max_fills_session:
                        state[j] = 2
                    else:
                        state[j] = 0
                        nw = _watch_add(j, watch, nw, in_watch)
                elif L <= b:
                    touched[j] = 1
                    nw = _watch_add(j, watch, nw, in_watch)

    return (out_lvl[:ne], out_wp[:ne], out_side[:ne], out_fill_no[:ne],
            out_miss_no[:ne], out_trav[:ne], out_start[:ne])


@njit(cache=True)
def path_table(p, wt, ev_wp, ev_start, ev_entry, ev_side, thresholds,
               end_wp, horizon_wp):
    """
    For each fill: at which segment (counted from the entry) the gain
    reaches +th ticks, and the loss reaches -th ticks, for each th.
    Not reached before the end = INT_BIG.
    Also: price (in ticks of gain) at each horizon and at the end, MFE, MAE.
    """
    ne = len(ev_wp)
    nt = len(thresholds)
    nh = horizon_wp.shape[1]
    first_fav = np.full((ne, nt), INT_BIG, dtype=np.int32)
    first_adv = np.full((ne, nt), INT_BIG, dtype=np.int32)
    h_gain = np.zeros((ne, nh), dtype=np.int32)
    h_off = np.zeros((ne, nh), dtype=np.int32)
    end_gain = np.zeros(ne, dtype=np.int32)
    end_off = np.zeros(ne, dtype=np.int32)
    mfe = np.zeros(ne, dtype=np.int32)
    mae = np.zeros(ne, dtype=np.int32)
    tmax = thresholds[nt - 1]

    for e in range(ne):
        k = ev_wp[e]
        side = ev_side[e]
        entry = ev_entry[e]
        last = end_wp[e]

        g_start = side * (ev_start[e] - entry)       # = -fill_through
        fav = 0
        adv = -g_start
        ti_f = 0
        while ti_f < nt and thresholds[ti_f] <= fav:
            first_fav[e, ti_f] = 0
            ti_f += 1
        ti_a = 0
        while ti_a < nt and thresholds[ti_a] <= adv:
            first_adv[e, ti_a] = 0
            ti_a += 1

        s = k
        while s < last:
            g1 = side * (p[s + 1] - entry)
            off = s - k
            if g1 > fav:
                fav = g1
                while ti_f < nt and thresholds[ti_f] <= fav:
                    first_fav[e, ti_f] = off
                    ti_f += 1
            if -g1 > adv:
                adv = -g1
                while ti_a < nt and thresholds[ti_a] <= adv:
                    first_adv[e, ti_a] = off
                    ti_a += 1
            s += 1
            if fav >= tmax and adv >= tmax:
                break

        mfe[e] = fav
        mae[e] = adv
        if last > k:
            end_gain[e] = side * (p[last] - entry)
            end_off[e] = last - k
        else:
            end_gain[e] = g_start
            end_off[e] = 0
        for hh in range(nh):
            w = horizon_wp[e, hh]
            if w > k:
                h_gain[e, hh] = side * (p[w] - entry)
                h_off[e, hh] = w - k
            else:
                h_gain[e, hh] = g_start
                h_off[e, hh] = 0
    return first_fav, first_adv, h_gain, h_off, end_gain, end_off, mfe, mae


@njit(cache=True)
def trailing_sim(p, ev_wp, ev_start, ev_entry, ev_side, end_wp,
                 sl0, act, trail, tp, slip):
    """
    Trailing stop. For each fill e and each setting c:
        sl0[e,c]   : initial stop (ticks below the entry for a long)
        act[e,c]   : trailing starts when the gain reaches act
        trail[e,c] : distance from the stop to the best price
        tp[e,c]    : target (0 = no target)
    Returns the gross result in ticks (before commission).
    Stop hit -> exit at the stop minus 'slip' tick(s).
    """
    ne = len(ev_wp)
    nc = sl0.shape[1]
    res = np.zeros((ne, nc), dtype=np.float32)
    for e in range(ne):
        side = ev_side[e]
        entry = ev_entry[e]
        k = ev_wp[e]
        last = end_wp[e]
        for c in range(nc):
            best = 0
            stop_g = -sl0[e, c]
            done = False
            g_prev = side * (ev_start[e] - entry)
            # the start (entry -> fill price) is a drop of the gain
            if g_prev <= stop_g:
                res[e, c] = stop_g - slip
                continue
            s = k
            while s < last:
                g1 = side * (p[s + 1] - entry)
                if g1 > g_prev:
                    # the gain goes up: target?
                    if tp[e, c] > 0 and g1 >= tp[e, c] + 1:
                        res[e, c] = tp[e, c]
                        done = True
                        break
                    if g1 > best:
                        best = g1
                    if best >= act[e, c]:
                        new_stop = best - trail[e, c]
                        if new_stop > stop_g:
                            stop_g = new_stop
                else:
                    # the gain goes down: stop?
                    if g1 <= stop_g:
                        res[e, c] = stop_g - slip
                        done = True
                        break
                g_prev = g1
                s += 1
            if not done:
                if last > k:
                    res[e, c] = side * (p[last] - entry) - slip
                else:
                    res[e, c] = side * (ev_start[e] - entry) - slip
    return res
