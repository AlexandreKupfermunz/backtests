"""
Path table: what the price does during the 3 minutes after each event.

For an event, the entry bar is j0 (the bar after the CUSUM bar), P0 = open of j0, T0 = ts[j0].
The window is every bar j >= j0 of the same day with ts[j] < T0 + 180 s.
All prices are in ticks, relative to P0 (so P0 = 0).

Stored per event:
    up_off[L-1]  = (j - j0) for the first bar of the window with high >= P0 + L, or -1 (L = 1..64)
    dn_off[L-1]  = (j - j0) for the first bar of the window with low  <= P0 - L, or -1
    px_at[h]     = open of the first bar with ts >= T0 + H[h] (the price for a market exit at H),
                   relative to P0. If the day ends first: close of the last bar.
    mfe_up[h]    = highest high - P0 over [T0, T0 + H[h])     (max move up)
    mfe_dn[h]    = P0 - lowest low over the same bars           (max move down)
    n_bars       = number of bars in the 180 s window

The exact order of the high and the low INSIDE a bar is unknown (range bars). When a TP and a stop
are reached in the same bar, the exit code takes the stop first.
"""
import numpy as np
from numba import njit

import common as C

HORIZONS = np.array(C.PATH_HORIZONS_S, dtype=np.int64)


@njit(cache=True)
def build_paths(o, h, l, c, ts, entry_idx, day_end_of_event, horizons_ns, n_levels, max_hold):
    n = len(entry_idx)
    nh = len(horizons_ns)
    up_off = np.full((n, n_levels), -1, dtype=np.int32)
    dn_off = np.full((n, n_levels), -1, dtype=np.int32)
    px_at = np.zeros((n, nh), dtype=np.int32)
    mfe_up = np.zeros((n, nh), dtype=np.int32)
    mfe_dn = np.zeros((n, nh), dtype=np.int32)
    n_bars = np.zeros(n, dtype=np.int32)
    exit_ok = np.ones(n, dtype=np.bool_)
    for e in range(n):
        j0 = entry_idx[e]
        end = day_end_of_event[e]
        p0 = o[j0]
        t0 = ts[j0]
        best_up = 0
        best_dn = 0
        hz = 0
        j = j0
        while j < end and ts[j] < t0 + max_hold:
            # market-exit prices and excursions for the horizons that end before this bar
            while hz < nh and ts[j] >= t0 + horizons_ns[hz]:
                px_at[e, hz] = o[j] - p0
                mfe_up[e, hz] = best_up
                mfe_dn[e, hz] = best_dn
                hz = hz + 1
            up = h[j] - p0
            if up > best_up:
                lev = best_up + 1
                while lev <= up and lev <= n_levels:
                    up_off[e, lev - 1] = j - j0
                    lev = lev + 1
                best_up = up
            dn = p0 - l[j]
            if dn > best_dn:
                lev = best_dn + 1
                while lev <= dn and lev <= n_levels:
                    dn_off[e, lev - 1] = j - j0
                    lev = lev + 1
                best_dn = dn
            j = j + 1
        n_bars[e] = j - j0
        # horizons not reached inside the loop
        while hz < nh:
            if j < end:
                px_at[e, hz] = o[j] - p0
            else:
                px_at[e, hz] = c[end - 1] - p0
                exit_ok[e] = False
            mfe_up[e, hz] = best_up
            mfe_dn[e, hz] = best_dn
            hz = hz + 1
    return up_off, dn_off, px_at, mfe_up, mfe_dn, n_bars, exit_ok
