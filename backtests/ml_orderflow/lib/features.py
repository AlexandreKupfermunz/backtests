"""
Features computed at the event time T0 = ts[j0] (the open of the entry bar).

No look-ahead: own-market features use only bars <= j0 - 1 (bar j0 - 1 is the last CLOSED bar),
plus P0 (the open of j0, a price we see at T0). Other-market features use only bars that are
already closed at T0 (a bar is closed when the next bar has started, at or before T0).

Notation: x = window in bars, W = window in seconds, R = range of one bar (NQ 4 ticks, ES 1 tick).

Baselines (to compare a value to "normal" for this time of day): for every kept day and every
30-minute slot we take the median volume per bar, bar duration, trade size and path length per
minute. The baseline of day d is the median of the 20 previous kept days (at least 5), same slot.
Nothing from day d itself is used.
"""
import numpy as np
from numba import njit

import common as C

BAR_RANGE = {"NQ": 4, "ES": 1}
BAR_WINDOWS = C.BAR_WINDOWS
TIME_WINDOWS = C.TIME_WINDOWS       # seconds
IMB_RATIO = 3.0                    # 300 %: ask >= 3 x bid (or the opposite)
SLOT = 30 * C.MIN
N_SLOTS = 48
BASE_DAYS = 20
BASE_MIN_DAYS = 5


# ----------------------------------------------------------------------------- helpers on bars

def prefix(x):
    """S[k] = x[0] + ... + x[k-1], so a window sum over bars [a, b) is S[b] - S[a]."""
    out = np.zeros(len(x) + 1, dtype=np.float64)
    np.cumsum(x, out=out[1:])
    return out


@njit(cache=True)
def streak_and_runmax(imb_sign, c, h, l, day_start, day_end, tod, t_0300, t_0930):
    """
    Per bar, using bars up to this one:
        streak: number of bars in a row with the same non-zero imbalance sign (signed)
        hi03 / lo03: session high / low since 03:00 (or since day start if earlier)
        hi93 / lo93: high / low since 09:30 (0 before 09:30)
    """
    n = len(c)
    streak = np.zeros(n, dtype=np.int32)
    hi03 = np.zeros(n, dtype=np.int64)
    lo03 = np.zeros(n, dtype=np.int64)
    hi93 = np.zeros(n, dtype=np.int64)
    lo93 = np.zeros(n, dtype=np.int64)
    for d in range(len(day_start)):
        s = day_start[d]
        e = day_end[d]
        run = 0
        cur_hi = -1
        cur_lo = -1
        rth_hi = -1
        rth_lo = -1
        for k in range(s, e):
            sg = imb_sign[k]
            if sg == 0:
                run = 0
            elif run * sg > 0:
                run = run + sg
            else:
                run = sg
            streak[k] = run
            if tod[k] >= t_0300:
                if cur_hi < 0:
                    cur_hi = h[k]
                    cur_lo = l[k]
                else:
                    if h[k] > cur_hi:
                        cur_hi = h[k]
                    if l[k] < cur_lo:
                        cur_lo = l[k]
            hi03[k] = cur_hi
            lo03[k] = cur_lo
            if tod[k] >= t_0930:
                if rth_hi < 0:
                    rth_hi = h[k]
                    rth_lo = l[k]
                else:
                    if h[k] > rth_hi:
                        rth_hi = h[k]
                    if l[k] < rth_lo:
                        rth_lo = l[k]
            hi93[k] = rth_hi
            lo93[k] = rth_lo
    return streak, hi03, lo03, hi93, lo93


@njit(cache=True)
def divergence(last, c, cum_delta, x, start_ok):
    """
    Position of the last close inside the [min, max] of the closes of the last x bars (0..1),
    minus the same position for the cumulative delta. +1 = price at the top but delta at the
    bottom (sellers while price rises), -1 = the opposite. NaN if the window is not complete.
    """
    n = len(last)
    out = np.full(n, np.nan)
    for e in range(n):
        b = last[e]
        a = b - x + 1
        if a < start_ok[e]:
            continue
        pmin = c[a]
        pmax = c[a]
        dmin = cum_delta[a]
        dmax = cum_delta[a]
        for k in range(a, b + 1):
            if c[k] < pmin:
                pmin = c[k]
            if c[k] > pmax:
                pmax = c[k]
            if cum_delta[k] < dmin:
                dmin = cum_delta[k]
            if cum_delta[k] > dmax:
                dmax = cum_delta[k]
        if pmax > pmin:
            pp = (c[b] - pmin) / (pmax - pmin)
        else:
            pp = 0.5
        if dmax > dmin:
            dp = (cum_delta[b] - dmin) / (dmax - dmin)
        else:
            dp = 0.5
        out[e] = pp - dp
    return out


# ----------------------------------------------------------------------------- baselines

def slot_of(tod):
    return (tod // SLOT).astype(np.int64)


def daily_slot_medians(sess):
    """For every day and slot: median v per bar, bar duration (s), trade size, path length per minute."""
    n_days = len(sess["day_start"])
    out = {}
    for name in ["v", "dur", "tsize", "pl"]:
        out[name] = np.full((n_days, N_SLOTS), np.nan)
    ts = sess["ts"]
    tod = ts - (ts // C.DAY) * C.DAY
    c = sess["c"].astype(np.int64)
    for d in range(n_days):
        s = int(sess["day_start"][d])
        e = int(sess["day_end"][d])
        slots = slot_of(tod[s:e])
        v = sess["v"][s:e].astype(np.float64)
        nt = np.maximum(sess["nt"][s:e].astype(np.float64), 1.0)
        dur = np.diff(ts[s:e]).astype(np.float64) / C.SEC
        absd = np.abs(np.diff(c[s:e])).astype(np.float64)
        for sl in np.unique(slots):
            m = slots == sl
            if m.sum() < 5:
                continue
            out["v"][d, sl] = np.median(v[m])
            out["tsize"][d, sl] = np.median(v[m] / nt[m])
            m2 = m[:-1]
            if m2.sum() > 1:
                out["dur"][d, sl] = np.median(dur[m2])
                out["pl"][d, sl] = absd[m2].sum() / (dur[m2].sum() / 60.0)
    return out


def rolling_baseline(daily):
    """Baseline of day d = median of days d-20 .. d-1 (at least 5 values), per slot."""
    out = {}
    for name, arr in daily.items():
        n_days = arr.shape[0]
        b = np.full_like(arr, np.nan)
        for d in range(n_days):
            a = max(0, d - BASE_DAYS)
            if d - a < BASE_MIN_DAYS:
                continue
            block = arr[a:d]
            ok = np.sum(~np.isnan(block), axis=0) >= BASE_MIN_DAYS
            med = np.full(arr.shape[1], np.nan)
            for sl in np.flatnonzero(ok):
                med[sl] = np.nanmedian(block[:, sl])
            b[d] = med
        out[name] = b
    return out


# ----------------------------------------------------------------------------- own-market features

def own_features(market, sess, ev, base, levels):
    """
    sess can be a block of days (day_start / day_end relative to the block).
    ev["day_local"] = day index inside the block, ev["day"] = global day index (for baselines and levels).
    """
    R = BAR_RANGE[market]
    o = sess["o"].astype(np.int64)
    h = sess["h"].astype(np.int64)
    l = sess["l"].astype(np.int64)
    c = sess["c"].astype(np.int64)
    v = sess["v"].astype(np.float64)
    av = sess["av"].astype(np.float64)
    bv = sess["bv"].astype(np.float64)
    nt = sess["nt"].astype(np.float64)
    ts = sess["ts"]
    tod = ts - (ts // C.DAY) * C.DAY
    j0 = ev["entry_idx"].astype(np.int64)
    last = j0 - 1                       # last closed bar
    day = ev["day"].astype(np.int64)
    dstart = sess["day_start"][ev["day_local"].astype(np.int64)]
    t0 = ts[j0]
    tod0 = t0 - (t0 // C.DAY) * C.DAY
    slot0 = slot_of(tod0)
    b_v = base["v"][day, slot0]
    b_dur = base["dur"][day, slot0]
    b_ts = base["tsize"][day, slot0]
    b_pl = base["pl"][day, slot0]

    F = {}
    # --- the last closed bar (Alexandre 2 and 3)
    vl = np.maximum(v[last], 1.0)
    F["bar_imb"] = (av[last] - bv[last]) / vl
    F["bar_vol_rel"] = v[last] / b_v
    big_enough = v[last] >= b_v
    buy_imb_bar = (av >= IMB_RATIO * np.maximum(bv, 1.0))
    sell_imb_bar = (bv >= IMB_RATIO * np.maximum(av, 1.0))
    F["bar_buy_imb"] = (buy_imb_bar[last] & big_enough).astype(np.float64)
    F["bar_sell_imb"] = (sell_imb_bar[last] & big_enough).astype(np.float64)
    F["bar_dir"] = np.sign(c[last] - o[last]).astype(np.float64)
    F["bar_dur_rel"] = (ts[j0] - ts[last]) / C.SEC / b_dur
    F["gap_p0"] = (o[j0] - c[last]).astype(np.float64)
    F["cusum_side"] = ev["cusum_side"].astype(np.float64)

    # --- windows in bars (Alexandre 1, 4, 5 and more)
    imb_sign = np.zeros(len(v), dtype=np.int64)
    imb_sign[buy_imb_bar] = 1
    imb_sign[sell_imb_bar] = -1
    S_v = prefix(v)
    S_av = prefix(av)
    S_bv = prefix(bv)
    S_nt = prefix(nt)
    S_buy = prefix(buy_imb_bar.astype(np.float64))
    S_sell = prefix(sell_imb_bar.astype(np.float64))
    absd = np.zeros(len(c))
    absd[1:] = np.abs(np.diff(c))
    S_abs = prefix(absd)
    bdir = np.sign(c - o)
    rev = np.zeros(len(c))
    rev[1:] = (bdir[1:] * bdir[:-1] < 0).astype(np.float64)
    S_rev = prefix(rev)
    for x in BAR_WINDOWS:
        a = last - x + 1                 # first bar of the window
        ok = a >= dstart
        a_safe = np.where(ok, a, dstart)
        b = last + 1
        sv = S_v[b] - S_v[a_safe]
        sav = S_av[b] - S_av[a_safe]
        sbv = S_bv[b] - S_bv[a_safe]
        snt = S_nt[b] - S_nt[a_safe]
        move = (c[last] - o[a_safe]).astype(np.float64)       # net move of the window, ticks
        denom = np.maximum(np.abs(move), float(R))
        nan = np.where(ok, 1.0, np.nan)
        F[f"askvol_per_tick_{x}"] = sav / denom / b_v * nan
        F[f"bidvol_per_tick_{x}"] = sbv / denom / b_v * nan
        F[f"vol_per_tick_{x}"] = sv / denom / b_v * nan
        F[f"delta_ratio_{x}"] = (sav - sbv) / np.maximum(sv, 1.0) * nan
        F[f"delta_rel_{x}"] = (sav - sbv) / (b_v * x) * nan
        F[f"move_{x}"] = move * nan
        F[f"move_rel_{x}"] = move / b_pl * nan
        F[f"n_buy_imb_{x}"] = (S_buy[b] - S_buy[a_safe]) * nan
        F[f"n_sell_imb_{x}"] = (S_sell[b] - S_sell[a_safe]) * nan
        F[f"net_imb_{x}"] = F[f"n_buy_imb_{x}"] - F[f"n_sell_imb_{x}"]
        # efficiency: net close-to-close move / sum of |close-to-close moves|, both from the
        # close BEFORE the window (bar a - 1) to the last close. 1 = straight line, 0 = no progress.
        ok_prev = a - 1 >= dstart
        a_prev = np.where(ok_prev, a, dstart + 1)
        net_cc = np.abs(c[last] - c[a_prev - 1]).astype(np.float64)
        path = S_abs[b] - S_abs[a_prev]
        nan_prev = np.where(ok_prev, 1.0, np.nan)
        F[f"efficiency_{x}"] = net_cc / np.maximum(path, 1.0) * nan_prev
        F[f"reversals_{x}"] = (S_rev[b] - S_rev[a_safe + 1]) / x * nan
        dur = (ts[j0] - ts[a_safe]).astype(np.float64) / C.SEC
        F[f"speed_{x}"] = (b_dur * x) / np.maximum(dur, 0.001) * nan     # > 1 = faster than normal
        F[f"trade_size_rel_{x}"] = sv / np.maximum(snt, 1.0) / b_ts * nan
    F[f"accel_{BAR_WINDOWS[1]}_{BAR_WINDOWS[-1]}"] = F[f"speed_{BAR_WINDOWS[1]}"] / F[f"speed_{BAR_WINDOWS[-1]}"]

    streak, hi03, lo03, hi93, lo93 = streak_and_runmax(imb_sign, c, h, l, sess["day_start"], sess["day_end"],
                                                      tod, 3 * C.HOUR, 9 * C.HOUR + 30 * C.MIN)
    F["imb_streak"] = streak[last].astype(np.float64)

    # --- windows in seconds
    for W in TIME_WINDOWS:
        a = np.searchsorted(ts, t0 - W * C.SEC, side="left")
        a = np.maximum(a, dstart)
        b = last + 1
        sv = S_v[b] - S_v[a]
        sav = S_av[b] - S_av[a]
        sbv = S_bv[b] - S_bv[a]
        nb = (b - a).astype(np.float64)
        has = nb > 0
        a_safe = np.where(has, a, last)
        F[f"t{W}_move"] = np.where(has, c[last] - o[a_safe], 0).astype(np.float64)
        F[f"t{W}_move_rel"] = F[f"t{W}_move"] / (b_pl * W / 60.0)
        F[f"t{W}_delta_ratio"] = (sav - sbv) / np.maximum(sv, 1.0)
        F[f"t{W}_vol_rel"] = sv / (b_v * W / b_dur)
        F[f"t{W}_path_rel"] = (S_abs[b] - S_abs[np.minimum(a + 1, b)]) / (b_pl * W / 60.0)

    # --- divergence price / cumulative delta (per day the cumulative delta restarts, but only
    #     the shape inside the window matters, so a global cumulative sum is fine)
    cum_delta = np.cumsum(av - bv)
    for x in C.DIVERGENCE_WINDOWS:
        F[f"divergence_{x}"] = divergence(last, c.astype(np.float64), cum_delta, x, dstart)

    # --- session levels (distances in ticks, signed: price - level)
    p = c[last].astype(np.float64)
    rng03 = (hi03[last] - lo03[last]).astype(np.float64)
    F["dist_hi03"] = p - hi03[last]
    F["dist_lo03"] = p - lo03[last]
    F["pos_in_range03"] = (p - lo03[last]) / np.maximum(rng03, 1.0)
    rth = tod0 >= 9 * C.HOUR + 30 * C.MIN
    F["dist_hi93"] = np.where(rth, p - hi93[last], np.nan)
    F["dist_lo93"] = np.where(rth, p - lo93[last], np.nan)
    pv = (h + l) / 2.0 * v
    S_pv = prefix(pv)
    i03 = np.searchsorted(ts, (t0 // C.DAY) * C.DAY + 3 * C.HOUR, side="left")
    i93 = np.searchsorted(ts, (t0 // C.DAY) * C.DAY + 9 * C.HOUR + 30 * C.MIN, side="left")
    b = last + 1
    vw03 = (S_pv[b] - S_pv[i03]) / np.maximum(S_v[b] - S_v[i03], 1.0)
    F["dist_vwap03"] = p - vw03
    vw93 = (S_pv[b] - S_pv[np.minimum(i93, b)]) / np.maximum(S_v[b] - S_v[np.minimum(i93, b)], 1.0)
    F["dist_vwap93"] = np.where(rth, p - vw93, np.nan)
    F["cum_delta_ratio03"] = ((S_av[b] - S_av[i03]) - (S_bv[b] - S_bv[i03])) / np.maximum(S_v[b] - S_v[i03], 1.0)
    i93c = np.minimum(i93, b)
    F["cum_delta_ratio93"] = np.where(rth, ((S_av[b] - S_av[i93c]) - (S_bv[b] - S_bv[i93c]))
                                      / np.maximum(S_v[b] - S_v[i93c], 1.0), np.nan)

    # box 09:00-09:30 and previous day RTH levels
    box_hi, box_lo, prev_hi, prev_lo, prev_cl = levels
    F["dist_box_hi"] = np.where(rth, p - box_hi[day], np.nan)
    F["dist_box_lo"] = np.where(rth, p - box_lo[day], np.nan)
    F["dist_prev_hi"] = p - prev_hi[day]
    F["dist_prev_lo"] = p - prev_lo[day]
    F["dist_prev_close"] = p - prev_cl[day]
    for name in ["dist_hi03", "dist_lo03", "dist_hi93", "dist_lo93", "dist_vwap03", "dist_vwap93",
                 "dist_box_hi", "dist_box_lo", "dist_prev_hi", "dist_prev_lo", "dist_prev_close"]:
        F[name + "_rel"] = F[name] / (b_pl * 5.0)     # in "typical 5-minute path lengths"

    # --- volatility regime and time
    F["base_pl_per_min"] = b_pl
    F["base_vol_per_bar"] = b_v
    F["minutes_since_0300"] = (tod0 - 3 * C.HOUR) / C.MIN
    F["minutes_since_0930"] = (tod0 - (9 * C.HOUR + 30 * C.MIN)) / C.MIN
    F["weekday"] = ((t0 // C.DAY + 3) % 7).astype(np.float64)        # 0 = Monday (1970-01-01 was a Thursday)
    news = np.zeros(len(t0))
    for hh, mm in [(8, 30), (10, 0), (14, 0)]:
        st = hh * C.HOUR + mm * C.MIN
        news = np.where((tod0 >= st) & (tod0 < st + 5 * C.MIN), 1.0, news)
    F["news_window"] = news
    return F


def day_levels(sess):
    """Per kept day: box 09:00-09:30 high/low, previous kept day RTH high/low/close (NaN if > 4 days)."""
    n_days = len(sess["day_start"])
    ts = sess["ts"]
    tod = ts - (ts // C.DAY) * C.DAY
    box_hi = np.full(n_days, np.nan)
    box_lo = np.full(n_days, np.nan)
    rth_hi = np.full(n_days, np.nan)
    rth_lo = np.full(n_days, np.nan)
    rth_cl = np.full(n_days, np.nan)
    for d in range(n_days):
        s = int(sess["day_start"][d])
        e = int(sess["day_end"][d])
        t = tod[s:e]
        m = (t >= 9 * C.HOUR) & (t < 9 * C.HOUR + 30 * C.MIN)
        if m.any():
            box_hi[d] = sess["h"][s:e][m].max()
            box_lo[d] = sess["l"][s:e][m].min()
        m = t >= 9 * C.HOUR + 30 * C.MIN
        if m.any():
            rth_hi[d] = sess["h"][s:e][m].max()
            rth_lo[d] = sess["l"][s:e][m].min()
            rth_cl[d] = sess["c"][s:e][m][-1]
    prev_hi = np.full(n_days, np.nan)
    prev_lo = np.full(n_days, np.nan)
    prev_cl = np.full(n_days, np.nan)
    day_ns = sess["day_ns"]
    for d in range(1, n_days):
        if day_ns[d] - day_ns[d - 1] <= 4 * C.DAY:
            prev_hi[d] = rth_hi[d - 1]
            prev_lo[d] = rth_lo[d - 1]
            prev_cl[d] = rth_cl[d - 1]
    return box_hi, box_lo, prev_hi, prev_lo, prev_cl


# ----------------------------------------------------------------------------- other-market features

def cross_features(prefix_name, other, other_base, t0):
    """
    Features of the OTHER market at time t0, only with its bars already closed at t0.
    Bar k is closed at t0 if bar k+1 started at or before t0.
    """
    ts = other["ts"]
    c = other["c"].astype(np.int64)
    o = other["o"].astype(np.int64)
    v = other["v"].astype(np.float64)
    av = other["av"].astype(np.float64)
    bv = other["bv"].astype(np.float64)
    S_v = prefix(v)
    S_av = prefix(av)
    S_bv = prefix(bv)
    # number of bars started at or before t0 -> the last one is still open
    n_started = np.searchsorted(ts, t0, side="right")
    b = n_started - 1                      # bars [.., b) are closed
    day_of_t0 = (t0 // C.DAY) * C.DAY
    o_day = np.searchsorted(other["day_ns"], day_of_t0)
    o_day_safe = np.minimum(o_day, len(other["day_ns"]) - 1)
    same_day = (other["day_ns"][o_day_safe] == day_of_t0) & (b >= 1)
    dstart = other["day_start"][o_day_safe]
    tod0 = t0 - day_of_t0
    slot0 = slot_of(tod0)
    b_pl = other_base["pl"][o_day_safe, slot0]
    b_v = other_base["v"][o_day_safe, slot0]
    b_dur = other_base["dur"][o_day_safe, slot0]
    F = {}
    for W in TIME_WINDOWS:
        a = np.searchsorted(ts, t0 - W * C.SEC, side="left")
        a = np.maximum(a, dstart)
        ok = same_day & (b > a) & (b >= dstart + 1)
        a_s = np.where(ok, a, 0)
        b_s = np.where(ok, b, 1)
        sv = S_v[b_s] - S_v[a_s]
        mv = (c[b_s - 1] - o[a_s]).astype(np.float64)
        nan = np.where(ok, 1.0, np.nan)
        F[f"{prefix_name}_t{W}_move_rel"] = mv / (b_pl * W / 60.0) * nan
        F[f"{prefix_name}_t{W}_delta_ratio"] = ((S_av[b_s] - S_av[a_s]) - (S_bv[b_s] - S_bv[a_s])) / np.maximum(sv, 1.0) * nan
        F[f"{prefix_name}_t{W}_vol_rel"] = sv / (b_v * W / b_dur) * nan
    return F
