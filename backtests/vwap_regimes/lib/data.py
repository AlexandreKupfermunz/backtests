"""Loads NQ 1 s bars (New York time) into one grid per day.

One grid = one row per second from 08:00:00 to 15:59:59 (28 800 seconds).
Prices in ticks (0.25 point). The close is carried forward on empty seconds,
where the volume is 0.
"""
import numpy as np

START_SEC = 8 * 3600
N_SEC = 8 * 3600  # 08:00 -> 16:00


def load_grid(npz_path):
    d = np.load(npz_path)
    day = d["day"]
    sec = d["sec"]
    order = np.lexsort((sec, day))
    day = day[order]
    sec = sec[order]
    h = d["h"][order]
    l = d["l"][order]
    c = d["c"][order]
    av = d["av"][order]
    bv = d["bv"][order]

    days, starts = np.unique(day, return_index=True)
    ends = np.append(starts[1:], len(day))

    kept_days = []
    H = []
    L = []
    C = []
    AV = []
    BV = []
    for di in range(len(days)):
        s = starts[di]
        e = ends[di]
        ss = sec[s:e]
        if not day_is_valid(ss):
            continue
        idx = ss - START_SEC
        hh = np.zeros(N_SEC, dtype=np.int32)
        ll = np.zeros(N_SEC, dtype=np.int32)
        cc = np.zeros(N_SEC, dtype=np.int32)
        aa = np.zeros(N_SEC, dtype=np.int32)
        bb = np.zeros(N_SEC, dtype=np.int32)
        filled = np.zeros(N_SEC, dtype=bool)
        hh[idx] = h[s:e]
        ll[idx] = l[s:e]
        cc[idx] = c[s:e]
        aa[idx] = av[s:e]
        bb[idx] = bv[s:e]
        filled[idx] = True
        # carry the close forward on empty seconds
        last = np.where(filled, np.arange(N_SEC), 0)
        np.maximum.accumulate(last, out=last)
        cc = cc[last]
        first = idx[0]
        cc[:first] = cc[first]
        empty = ~filled
        hh[empty] = cc[empty]
        ll[empty] = cc[empty]
        kept_days.append(days[di])
        H.append(hh)
        L.append(ll)
        C.append(cc)
        AV.append(aa)
        BV.append(bb)
    return {
        "days": np.array(kept_days),
        "h": np.stack(H),
        "l": np.stack(L),
        "c": np.stack(C),
        "av": np.stack(AV),
        "bv": np.stack(BV),
        "n_raw_days": len(days),
    }


def day_is_valid(ss):
    """Pre-registered filter: start <= 08:05, end >= 15:59:00,
    no hole > 300 s between 09:30 and 16:00."""
    if ss[0] > 8 * 3600 + 5 * 60:
        return False
    if ss[-1] < 15 * 3600 + 59 * 60:
        return False
    rth = ss[ss >= 9 * 3600 + 30 * 60]
    if len(rth) < 2:
        return False
    gaps = np.diff(np.concatenate(([9 * 3600 + 30 * 60], rth, [16 * 3600])))
    if gaps.max() > 300:
        return False
    return True
