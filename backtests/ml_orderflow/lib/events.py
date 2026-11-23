"""
Event sampling with a symmetric CUSUM filter on the bar close (in ticks).

Idea: we add up the price changes. When the sum of the up moves reaches +h ticks, or the sum of
the down moves reaches -h ticks, we create an event and reset both sums. So there are more events
when the market moves, and almost none when it is flat.

Timing (no look-ahead):
    bar i closes the CUSUM -> we only know it when bar i+1 opens.
    event time = ts[i+1], entry bar = i+1, reference price P0 = open of bar i+1.
"""
import numpy as np
from numba import njit

import common as C


@njit(cache=True)
def cusum_one_day(close, ts, tod, start, end, h, first_event, last_entry):
    """Returns the indices of the ENTRY bars (i+1) and the CUSUM side (+1 up, -1 down)."""
    n = end - start
    entry_idx = np.empty(n, dtype=np.int64)
    side = np.empty(n, dtype=np.int8)
    k = 0
    s_pos = 0
    s_neg = 0
    for i in range(start + 1, end - 1):
        diff = close[i] - close[i - 1]
        s_pos = s_pos + diff
        if s_pos < 0:
            s_pos = 0
        s_neg = s_neg + diff
        if s_neg > 0:
            s_neg = 0
        fired = 0
        if s_pos >= h:
            fired = 1
        elif s_neg <= -h:
            fired = -1
        if fired != 0:
            s_pos = 0
            s_neg = 0
            j = i + 1
            if tod[j] >= first_event and tod[j] <= last_entry:
                entry_idx[k] = j
                side[k] = fired
                k = k + 1
    return entry_idx[:k], side[:k]


def tod_of(ts):
    return ts - (ts // C.DAY) * C.DAY


def cusum_events(sess, h):
    """All events of all kept days. Returns (entry_idx, cusum_side, day_number)."""
    close = sess["c"].astype(np.int64)
    ts = sess["ts"]
    tod = tod_of(ts)
    all_idx = []
    all_side = []
    all_day = []
    for d in range(len(sess["day_start"])):
        s = int(sess["day_start"][d])
        e = int(sess["day_end"][d])
        idx, sd = cusum_one_day(close, ts, tod, s, e, h, C.FIRST_EVENT, C.LAST_ENTRY)
        all_idx.append(idx)
        all_side.append(sd)
        all_day.append(np.full(len(idx), d, dtype=np.int32))
    return np.concatenate(all_idx), np.concatenate(all_side), np.concatenate(all_day)
