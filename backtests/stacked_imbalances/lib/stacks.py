"""
Stacks of diagonal imbalances in each candle ("3 in a row").

Rows of r ticks (NQ: 4 ticks = 1 point, like your Sierra Chart footprint).
    sell imbalance at row p : bid(p) >= x * ask(p + 1 row) and bid(p) >= min_vol
    buy  imbalance at row p : ask(p) >= x * bid(p - 1 row) and ask(p) >= min_vol
A stack = a maximal run of consecutive rows with the same kind of imbalance, at least 2 rows.

How it is traded (support / resistance, contrarian):
    sell stack -> sellers were aggressive there. When price is below it and comes back UP to it, we SELL.
    buy stack  -> buyers were aggressive there. When price is above it and comes back DOWN to it, we BUY.
    side = -1 for a sell stack (we short), +1 for a buy stack (we go long).
    near edge = the edge price touches first when it comes back (bottom of a sell stack, top of a buy stack)
    far edge  = the other edge
"""
import numpy as np
from numba import njit

DAY_NS = 86_400 * 1_000_000_000
MIN_NS = 60 * 1_000_000_000


@njit(cache=True)
def _find(L, H, off, pbid, pask, r, ratio, min_vol, ok, out_k, out_side, out_len, out_lo, out_hi):
    """Fills the output arrays, returns the number of stacks."""
    n = 0
    nc = len(L)
    for k in range(nc):
        if not ok[k]:
            continue
        row0 = L[k] // r
        row1 = H[k] // r
        nr = row1 - row0 + 1
        bid = np.zeros(nr)
        ask = np.zeros(nr)
        a = off[k]
        for p in range(L[k], H[k] + 1):
            j = p // r - row0
            bid[j] += pbid[a + p - L[k]]
            ask[j] += pask[a + p - L[k]]
        sell = np.zeros(nr, np.int8)
        buy = np.zeros(nr, np.int8)
        for i in range(nr):
            if bid[i] >= min_vol:
                above = 0.0
                if i + 1 < nr:
                    above = ask[i + 1]
                if bid[i] >= ratio * above:
                    sell[i] = 1
            if ask[i] >= min_vol:
                below = 0.0
                if i - 1 >= 0:
                    below = bid[i - 1]
                if ask[i] >= ratio * below:
                    buy[i] = 1
        for kind in range(2):
            i = 0
            while i < nr:
                f = 0
                if kind == 0:
                    f = sell[i]
                else:
                    f = buy[i]
                if f == 1:
                    j = i
                    while j + 1 < nr:
                        g = 0
                        if kind == 0:
                            g = sell[j + 1]
                        else:
                            g = buy[j + 1]
                        if g == 1:
                            j += 1
                        else:
                            break
                    if j - i + 1 >= 2:
                        out_k[n] = k
                        if kind == 0:
                            out_side[n] = -1
                        else:
                            out_side[n] = 1
                        out_len[n] = j - i + 1
                        out_lo[n] = (row0 + i) * r
                        out_hi[n] = (row0 + j) * r + r - 1
                        n += 1
                    i = j + 1
                else:
                    i += 1
    return n


def find_stacks(cd, t, r, ratio, min_vol, start_min, end_min):
    """DataFrame-like dict of stacks. lo / hi = price of the stack in ticks (bottom of lowest row, top of highest)."""
    mod = (cd["start"] % DAY_NS) // MIN_NS
    close_mod = mod + t
    ok = (mod >= start_min) & (close_mod <= end_min)
    cap = int(len(cd["L"]) * 6)
    out_k = np.empty(cap, np.int64)
    out_side = np.empty(cap, np.int8)
    out_len = np.empty(cap, np.int64)
    out_lo = np.empty(cap, np.int64)
    out_hi = np.empty(cap, np.int64)
    n = _find(cd["L"].astype(np.int64), cd["H"].astype(np.int64), cd["prof_off"], cd["prof_bid"].astype(np.float64),
              cd["prof_ask"].astype(np.float64), r, ratio, min_vol, ok, out_k, out_side, out_len, out_lo, out_hi)
    k = out_k[:n]
    side = out_side[:n].astype(np.int64)
    lo = out_lo[:n]
    hi = out_hi[:n]
    near = np.where(side == -1, lo, hi)
    far = np.where(side == -1, hi, lo)
    return {"k": k, "side": side, "length": out_len[:n], "lo": lo, "hi": hi, "near": near, "far": far,
            "form_ts": cd["start"][k] + t * MIN_NS, "day": cd["day"][k], "cand_start": cd["start"][k],
            "cand_close": cd["C"][k].astype(np.int64)}
