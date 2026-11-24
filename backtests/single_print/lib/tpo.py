"""
TPO profile of a session and detection of single prints.

Method:
1. The session is cut into 30 minute letters.
2. For each letter, we take its low and its high.
   Range bars do not skip prices: the whole range is used.
3. For each price row, we count how many letters touched it.
4. A single print = a run of rows touched by ONE letter only.
   Runs stuck to the high or the low of the session are
   "tails". They are removed unless INCLUDE_TAILS = True.

The levels of an SP (in ticks):
    HIGH, LOW, MID  : top, bottom, middle of the zone
    POC             : price with the most volume in the zone (letter that created it)
    IMB             : price with the biggest delta in the direction of the SP
                      (approximate: 4 tick bars, see README)
"""
import numpy as np

LEVEL_NAMES = ["HIGH", "LOW", "MID", "POC", "IMB"]


def bracket_ranges(lo, hi, o, c, bracket):
    """Low, high, open and close of each letter."""
    letters = np.unique(bracket)
    out = []
    for b in letters:
        idx = np.nonzero(bracket == b)[0]
        first = idx[0]
        last = idx[-1]
        out.append((int(b), int(lo[idx].min()), int(hi[idx].max()), int(o[first]), int(c[last]), first, last))
    return out


def row_counts(brackets, row_ticks):
    """Number of letters per row. Returns (first row, count, owner)."""
    row_min = None
    row_max = None
    for (b, lo, hi, o, c, first, last) in brackets:
        r_lo = lo // row_ticks
        r_hi = hi // row_ticks
        if row_min is None or r_lo < row_min:
            row_min = r_lo
        if row_max is None or r_hi > row_max:
            row_max = r_hi

    n_rows = row_max - row_min + 1
    count = np.zeros(n_rows, dtype=np.int32)
    owner = np.full(n_rows, -1, dtype=np.int32)
    for k, (b, lo, hi, o, c, first, last) in enumerate(brackets):
        a = lo // row_ticks - row_min
        z = hi // row_ticks - row_min
        count[a:z + 1] += 1
        owner[a:z + 1] = k          # only useful where count == 1
    return row_min, count, owner


def find_runs(count, owner):
    """Runs of rows with count == 1 and the same owner."""
    runs = []
    n = len(count)
    i = 0
    while i < n:
        if count[i] == 1:
            j = i
            while j + 1 < n and count[j + 1] == 1 and owner[j + 1] == owner[i]:
                j = j + 1
            runs.append((i, j, int(owner[i])))
            i = j + 1
        else:
            i = i + 1
    return runs


def _volume_levels(bars_lo, bars_hi, vol, delta, zone_lo, zone_hi, direction):
    """POC and imbalance level in the zone, spreading the volume
    of each bar evenly over its ticks."""
    size = zone_hi - zone_lo + 1
    v = np.zeros(size, dtype=np.float64)
    d = np.zeros(size, dtype=np.float64)
    for i in range(len(bars_lo)):
        a = bars_lo[i]
        z = bars_hi[i]
        width = z - a + 1
        a2 = max(a, zone_lo)
        z2 = min(z, zone_hi)
        if a2 > z2:
            continue
        v[a2 - zone_lo:z2 - zone_lo + 1] += vol[i] / width
        d[a2 - zone_lo:z2 - zone_lo + 1] += delta[i] / width

    mid = (zone_lo + zone_hi) / 2.0
    ticks = np.arange(zone_lo, zone_hi + 1)

    if v.max() <= 0:
        poc = int(round(mid))
    else:
        best = np.nonzero(v >= v.max() - 1e-9)[0]
        # tie: the one nearest to the middle
        k = best[np.argmin(np.abs(ticks[best] - mid))]
        poc = int(ticks[k])

    signed = d * direction
    if signed.max() <= 0:
        imb = -1
    else:
        imb = int(ticks[np.argmax(signed)])
    return poc, imb


def single_prints_of_session(lo, hi, o, c, vol, delta, bracket, row_ticks, min_sp_ticks, include_tails):
    """All the SPs of a session (list of dicts)."""
    if len(lo) == 0:
        return []
    brackets = bracket_ranges(lo, hi, o, c, bracket)
    if len(brackets) < 2:
        return []
    row_min, count, owner = row_counts(brackets, row_ticks)
    n_rows = len(count)
    out = []
    for (a, z, k) in find_runs(count, owner):
        is_tail = (a == 0) or (z == n_rows - 1)
        if is_tail and not include_tails:
            continue
        zone_lo = (row_min + a) * row_ticks
        zone_hi = (row_min + z) * row_ticks + row_ticks - 1
        size = zone_hi - zone_lo
        if size < min_sp_ticks:
            continue

        b, b_lo, b_hi, b_open, b_close, first, last = brackets[k]
        if b_close > b_open:
            direction = 1
        elif b_close < b_open:
            direction = -1
        else:
            # letter without direction: look where the rest of the session was
            direction = 0

        sl = slice(first, last + 1)
        poc, imb = _volume_levels(lo[sl], hi[sl], vol[sl], delta[sl], zone_lo, zone_hi, direction)
        mid = int(round((zone_lo + zone_hi) / 2.0))
        out.append({
            "bracket": b,
            "zone_lo": zone_lo,
            "zone_hi": zone_hi,
            "size_ticks": size,
            "direction": direction,
            "is_tail": bool(is_tail),
            "HIGH": zone_hi,
            "LOW": zone_lo,
            "MID": mid,
            "POC": poc,
            "IMB": imb,
        })
    return out
