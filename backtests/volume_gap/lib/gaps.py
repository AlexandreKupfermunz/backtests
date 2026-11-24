"""
Volume gap detection.

Notation (your notation):
    t  candle length in minutes        n  candles before the gap candle      m  candles after
    x  size of the top and bottom zones of the gap candle, in % of its rows
    r  row size in ticks (NQ: 4 ticks = 1 point, like your Sierra Chart footprint)

For a candle i with k rows (rows of r ticks, from its low to its high):
    edge rows   e = max(1, round(x * k)) rows at the top and e rows at the bottom
    middle zone rows e .. k - 1 - e   (this is the "gap")

Features computed for every candidate candle (impulse: range >= 1.5 ATR, at least 5 rows, O != C):
    side         -1 bearish gap (C < O), +1 bullish gap (C > O)
    rng_atr      range of the candle / ATR
    own_edge     share of the gap candle volume in its top + bottom zones
    comp_edge    same share, for the CUMULATIVE profile of candles i - n .. i + m, on the price rows of candle i
                 (this answers "the candle may start exactly at the start of the impulse")
    poc_b_dist   POC of the n candles before: distance beyond the middle zone, in rows / k
                 (bearish: rows above the top of the middle zone). <= 0 means NOT on the right side.
    poc_a_dist   POC of the m candles after: distance beyond the middle zone on the other side, in rows / k
    imb_n        number of imbalances in the direction of the gap inside the middle zone
                 (sell imbalances for a bearish gap)
    imb_stack    longest run of consecutive imbalances in the direction of the gap inside the middle zone
    zone_lo, zone_hi   price of the middle zone, in ticks (bottom of its lowest row, top of its highest row)
    stack_lo, stack_hi price of the longest run (the one nearest to the middle if several), -1 if none
    cand_hi, cand_lo   high and low of the gap candle (ticks)
    confirm_ts   end of candle i + m: the gap is known at this time (POC after needs the m candles)
"""
import numpy as np
import pandas as pd

import config
from lib import footprint as F

MIN_NS = 60 * 1_000_000_000
DAY_NS = 86_400 * 1_000_000_000


def row_profile(cd, ks, r):
    """Cumulative profile of the candles ks on rows of r ticks. Returns (row numbers, bid, ask)."""
    lo_row = min(int(cd["L"][k]) // r for k in ks)
    hi_row = max(int(cd["H"][k]) // r for k in ks)
    nr = hi_row - lo_row + 1
    bid = np.zeros(nr)
    ask = np.zeros(nr)
    for k in ks:
        a = cd["prof_off"][k]
        b = cd["prof_off"][k + 1]
        levels = np.arange(cd["L"][k], cd["H"][k] + 1)
        rows = levels // r - lo_row
        np.add.at(bid, rows, cd["prof_bid"][a:b])
        np.add.at(ask, rows, cd["prof_ask"][a:b])
    return np.arange(lo_row, hi_row + 1), bid, ask


def poc_row(rows, vol):
    """Row with the most volume (tie: the one nearest to the middle of the profile)."""
    best = vol.max()
    cand = np.flatnonzero(vol >= best - 1e-9)
    mid = (len(rows) - 1) / 2.0
    j = cand[np.argmin(np.abs(cand - mid))]
    return int(rows[j])


def longest_run(flags):
    """(length, first index, last index) of the longest run of 1. Ties: the run nearest to the middle."""
    best_len = 0
    best = (-1, -1)
    best_dist = 1e9
    mid = (len(flags) - 1) / 2.0
    i = 0
    while i < len(flags):
        if flags[i] == 1:
            j = i
            while j + 1 < len(flags) and flags[j + 1] == 1:
                j += 1
            length = j - i + 1
            dist = abs((i + j) / 2.0 - mid)
            if length > best_len:
                best_len = length
                best = (i, j)
                best_dist = dist
            elif length == best_len and dist < best_dist:
                best = (i, j)
                best_dist = dist
            i = j + 1
        else:
            i += 1
    return best_len, best[0], best[1]


def candidates(cd, min_atr=1.5, min_rows=5, r=4):
    """Index of the candles that can be a gap candle (impulse), before the n / m conditions."""
    rng = (cd["H"] - cd["L"] + 1).astype(np.float64)
    rows = cd["H"] // r - cd["L"] // r + 1
    mod = (cd["start"] % DAY_NS) // MIN_NS
    ok = (rng >= min_atr * cd["atr"]) & (rows >= min_rows) & (cd["O"] != cd["C"]) & (mod >= config.SIGNAL_START)
    ok &= np.isfinite(cd["atr"])
    return np.flatnonzero(ok)


def gap_features(cd, i, t, n, m, x, r):
    """Features of candle i as a gap candle (dict), or None if the window i - n .. i + m is not usable."""
    nc = len(cd["O"])
    if i - n < 0 or i + m >= nc:
        return None
    day = cd["day"][i]
    # the n + m neighbours must be the same day and consecutive candles (no missing candle)
    for k in range(i - n, i + m + 1):
        if cd["day"][k] != day:
            return None
        if cd["start"][k] - cd["start"][i] != (k - i) * t * MIN_NS:
            return None
    confirm_ts = cd["start"][i + m] + t * MIN_NS
    if (confirm_ts % DAY_NS) // MIN_NS > config.SETUP_END:
        return None
    if cd["C"][i] < cd["O"][i]:
        side = -1
    else:
        side = 1
    # gap candle rows
    rows, bid, ask = row_profile(cd, [i], r)
    k = len(rows)
    e = max(1, int(round(x * k)))
    if k - 2 * e < 1:
        return None
    vol = bid + ask
    mid_lo_j = e
    mid_hi_j = k - 1 - e
    own_edge = (vol[:e].sum() + vol[k - e:].sum()) / vol.sum()
    # cumulative profile i - n .. i + m, restricted to the rows of candle i
    crows, cbid, cask = row_profile(cd, list(range(i - n, i + m + 1)), r)
    cvol = cbid + cask
    inside = (crows >= rows[0]) & (crows <= rows[-1])
    cv = cvol[inside]
    comp_edge = (cv[:e].sum() + cv[k - e:].sum()) / cv.sum()
    # POC before and after
    brows, bbid, bask = row_profile(cd, list(range(i - n, i)), r)
    arows, abid, aask = row_profile(cd, list(range(i + 1, i + m + 1)), r)
    pb = poc_row(brows, bbid + bask)
    pa = poc_row(arows, abid + aask)
    mid_top = rows[mid_hi_j]
    mid_bot = rows[mid_lo_j]
    if side == -1:
        poc_b_dist = (pb - mid_top) / k
        poc_a_dist = (mid_bot - pa) / k
    else:
        poc_b_dist = (mid_bot - pb) / k
        poc_a_dist = (pa - mid_top) / k
    # imbalances of the gap candle in the middle zone
    buy, sell = F.imbalances(bid, ask, config.IMB_RATIO, config.IMB_MIN_VOL)
    if side == -1:
        flags = sell[mid_lo_j:mid_hi_j + 1]
    else:
        flags = buy[mid_lo_j:mid_hi_j + 1]
    imb_n = int(flags.sum())
    run_len, j0, j1 = longest_run(flags)
    if run_len > 0:
        stack_lo = int(rows[mid_lo_j + j0]) * r
        stack_hi = int(rows[mid_lo_j + j1]) * r + r - 1
    else:
        stack_lo = -1
        stack_hi = -1
    return {
        "i": i, "day": int(day), "start": int(cd["start"][i]), "confirm_ts": int(confirm_ts), "side": side,
        "rng_atr": (cd["H"][i] - cd["L"][i] + 1) / cd["atr"][i], "rows": k,
        "own_edge": own_edge, "comp_edge": comp_edge, "poc_b_dist": poc_b_dist, "poc_a_dist": poc_a_dist,
        "imb_n": imb_n, "imb_stack": run_len,
        "zone_lo": int(mid_bot) * r, "zone_hi": int(mid_top) * r + r - 1,
        "stack_lo": stack_lo, "stack_hi": stack_hi,
        "cand_lo": int(cd["L"][i]), "cand_hi": int(cd["H"][i]),
        "last_close": int(cd["C"][i + m]),
    }


def gap_events(cd, t, n, m, x, r, min_atr=1.5):
    out = []
    for i in candidates(cd, min_atr=min_atr, r=r):
        f = gap_features(cd, i, t, n, m, x, r)
        if f is not None:
            out.append(f)
    return pd.DataFrame(out)


def is_gap(ev, vol_mode, thr, poc_d, imb_rule):
    """
    Boolean mask of the events that are volume gaps for one setting.
        vol_mode  'none', 'own' or 'comp'; thr = minimum share of the volume in the top + bottom zones
        poc_d     None, or maximum distance of both POC beyond the gap, in rows / k (and they must be beyond)
        imb_rule  'none', 'n1', 'n2', 'n3' (at least 1, 2, 3 imbalances), 's2', 's3' (2 or 3 consecutive)
    """
    ok = np.ones(len(ev), bool)
    if vol_mode == "own":
        ok &= ev["own_edge"].values >= thr
    elif vol_mode == "comp":
        ok &= ev["comp_edge"].values >= thr
    if poc_d is not None:
        b = ev["poc_b_dist"].values
        a = ev["poc_a_dist"].values
        ok &= (b > 0) & (b <= poc_d) & (a > 0) & (a <= poc_d)
    if imb_rule != "none":
        need = int(imb_rule[1])
        if imb_rule[0] == "n":
            ok &= ev["imb_n"].values >= need
        else:
            ok &= ev["imb_stack"].values >= need
    return ok
