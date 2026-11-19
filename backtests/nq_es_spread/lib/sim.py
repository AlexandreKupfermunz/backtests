"""
Simulation engine of the spread grid (numba). Pre-registration: 'grid', 'sizes', 'costs'.

One call of run_group() simulates every config of one (horizon, version, W):
    k (5) x side (2) x entry window (4) x exit (40 = target 2 x stop 4 x time 5) x type (3)
and, for the null test, the MIRROR sequence of every config (same entries, opposite direction,
exit levels mirrored around the entry z, dollar stop on the mirror's own loss).

Prices: adjusted ticks (int). PnL in $ for the main size: 4 MNQ (2 $ per NQ tick for the 4 contracts)
and b MES (1.25 $ per ES tick per contract).

Timeline of one trade (j = minute of the 08:00-16:00 window, second index = 60 j + seconds):
    signal at the close of minute j0  ->  entry fill = first bar opening at second 60 j0 + delay or later
    exit decided at a minute close (target, z stop, time, flat) or at a second (dollar stop)
    exit fill = first bar opening at decision second + delay or later
After an exit at minute x, the config needs a close with s.z <= k (at x or later) before a new entry.
"""
import numpy as np
from numba import njit, prange

BIG = 1 << 40
N_K = 5
K_LIST = np.array([1.0, 1.5, 2.0, 2.5, 3.0])
H_LIST = np.array([5, 15, 30, 60, 100000], dtype=np.int64)     # 100000 = end of session
H_LABELS = ["5", "15", "30", "60", "eod"]
TARGET_LABELS = ["zero", "half"]
STOP_LABELS = ["none", "z_k+1", "z_k+2", "dollar"]
TYPE_LABELS = ["pair", "laggard", "leader"]
SIDE_LABELS = ["nq_strong", "es_strong"]       # s = +1, s = -1
WINDOW_LABELS = ["preopen", "open", "midday", "afternoon"]
WIN_START = np.array([0, 90, 150, 360], dtype=np.int64)
WIN_END = np.array([90, 150, 360, 450], dtype=np.int64)
N_EXIT = 2 * 4 * 5
N_CFG = N_K * 2 * 4 * N_EXIT * 3          # 4800 per (horizon, version, W)
A_MNQ = 4
NQ_USD_PER_TICK = A_MNQ * 0.5             # 4 MNQ
ES_USD_PER_TICK_PER_LOT = 1.25
COMM = 1.5
LAST_SEC = 28800


def cfg_index(ki, si, w, tg, st, hi, typ):
    e = (tg * 4 + st) * 5 + hi
    return (((ki * 2 + si) * 4 + w) * N_EXIT + e) * 3 + typ


def cfg_table():
    """One row per config of a group: k, side, window, target, stop, time, type (labels and indices)."""
    import pandas as pd
    rows = []
    for ki in range(N_K):
        for si in range(2):
            for w in range(4):
                for tg in range(2):
                    for st in range(4):
                        for hi in range(5):
                            for typ in range(3):
                                rows.append((cfg_index(ki, si, w, tg, st, hi, typ), K_LIST[ki], SIDE_LABELS[si],
                                             WINDOW_LABELS[w], TARGET_LABELS[tg], STOP_LABELS[st], H_LABELS[hi],
                                             TYPE_LABELS[typ], ki, si, w, tg, st, hi, typ))
    cols = ["cfg", "k", "side", "window", "target", "stop", "time", "type", "ki", "si", "w", "tg", "st", "hi", "typ"]
    table = pd.DataFrame(rows, columns=cols).sort_values("cfg").reset_index(drop=True)
    return table


def minute_extremes(sec):
    """min / max of the last-known price over the seconds (60 i + 1 .. 60 i + 60) of each minute i. (n, 480)"""
    n = sec.shape[0]
    block = sec[:, 1:].reshape(n, 480, 60)
    return block.min(axis=2), block.max(axis=2)


@njit(cache=True)
def next_arrays(zrow, s, k, nj):
    """next_above[j] = first j' >= j with s.z > k ; next_below[j] = first j' >= j with s.z <= k (NaN = neither)."""
    above = np.empty(nj + 1, dtype=np.int64)
    below = np.empty(nj + 1, dtype=np.int64)
    above[nj] = BIG
    below[nj] = BIG
    for j in range(nj - 1, -1, -1):
        v = zrow[j]
        above[j] = above[j + 1]
        below[j] = below[j + 1]
        if v == v:
            if s * v > k:
                above[j] = j
            else:
                below[j] = j
    return above, below


@njit(cache=True)
def leg_pnl_at(dn, de, bb, nq_px, es_px, e_nq, e_es, use_nq, use_es):
    out = 0.0
    if use_nq:
        out += dn * NQ_USD_PER_TICK * (nq_px - e_nq)
    if use_es:
        out += de * ES_USD_PER_TICK_PER_LOT * bb * (es_px - e_es)
    return out


@njit(cache=True)
def event_paths(d, j0, s, k, z, beta, sigma, a_nq, a_es, t_nq, t_es, b, pnq,
                nq_w, es_w, sl_nq, sn_nq, sl_es, sn_es, lo_nq, hi_nq, lo_es, hi_es,
                flat_j, delay_nq, delay_es, lvl, usd, ent, pts):
    """
    First hits after the signal at minute j0 (until the flat minute, inclusive):
      lvl[0..3] original : u <= 0, u <= k/2, u >= k+1, u >= k+2           (minute index)
      lvl[4..7] mirror   : u >= 2u0, u >= 2u0-k/2, u <= 2u0-k-1, u <= 2u0-k-2
      usd[0..5] dollar stop (second index): pair orig, pair mirror, NQ leg orig, NQ leg mirror, ES leg orig, ES leg mirror
    with u = s . z_anchored. ent = entry fills (NQ, ES) in adjusted ticks.
    pts = True: points version (z_anchored = (dNQ_pts - beta_pts dES_pts) / sigma_pts), robustness only.
    """
    u0 = s * z[d, j0]
    bt = beta[d, j0]
    sg = sigma[d, j0]
    A_nq = a_nq[d, j0]
    A_es = a_es[d, j0]
    T_nq = t_nq[d, j0]
    T_es = t_es[d, j0]
    bb = b[d, j0]
    je_nq = j0 * 60 + delay_nq
    je_es = j0 * 60 + delay_es
    if je_nq > LAST_SEC:
        je_nq = LAST_SEC
    if je_es > LAST_SEC:
        je_es = LAST_SEC
    e_nq = float(sn_nq[d, je_nq])
    e_es = float(sn_es[d, je_es])
    ent[0] = e_nq
    ent[1] = e_es
    je = je_nq
    if je_es > je:
        je = je_es
    if pts:
        L = sg * A_MNQ * 2.0
    else:
        L = sg * A_MNQ * 2.0 * pnq[d, j0]
    lv = np.empty(8)
    lv[0] = 0.0
    lv[1] = k / 2.0
    lv[2] = k + 1.0
    lv[3] = k + 2.0
    lv[4] = 2.0 * u0
    lv[5] = 2.0 * u0 - k / 2.0
    lv[6] = 2.0 * u0 - (k + 1.0)
    lv[7] = 2.0 * u0 - (k + 2.0)
    for i in range(8):
        lvl[i] = BIG
    for i in range(6):
        usd[i] = BIG
    dn_t = np.empty(6)
    de_t = np.empty(6)
    un_t = np.empty(6, dtype=np.bool_)
    ue_t = np.empty(6, dtype=np.bool_)
    for t in range(6):
        sign = 1.0
        if t % 2 == 1:
            sign = -1.0
        dn_t[t] = -s * sign
        de_t[t] = s * sign
        if t < 2:
            un_t[t] = True
            ue_t[t] = True
        elif t < 4:
            un_t[t] = True
            ue_t[t] = False
        else:
            un_t[t] = False
            ue_t[t] = True
    n_lvl = 0
    n_usd = 0
    for j in range(j0 + 1, flat_j + 1):
        # dollar stops between the previous close and this close (seconds 60(j-1)+1 .. 60 j), after the fill
        if n_usd < 6:
            first_sec = 60 * (j - 1) + 1
            if first_sec <= je:
                first_sec = je + 1
            last_sec = 60 * j
            if first_sec <= last_sec:
                for t in range(6):
                    if usd[t] != BIG:
                        continue
                    if dn_t[t] > 0:
                        pn = lo_nq[d, j - 1]
                    else:
                        pn = hi_nq[d, j - 1]
                    if de_t[t] > 0:
                        pe = lo_es[d, j - 1]
                    else:
                        pe = hi_es[d, j - 1]
                    worst = leg_pnl_at(dn_t[t], de_t[t], bb, pn, pe, e_nq, e_es, un_t[t], ue_t[t])
                    if worst > -L:
                        continue
                    for q in range(first_sec, last_sec + 1):
                        v = leg_pnl_at(dn_t[t], de_t[t], bb, sl_nq[d, q], sl_es[d, q], e_nq, e_es, un_t[t], ue_t[t])
                        if v <= -L:
                            usd[t] = q
                            n_usd += 1
                            break
        # z levels at the close of minute j
        if n_lvl < 8:
            pn = nq_w[d, j]
            pe = es_w[d, j]
            if pn == pn and pe == pe:
                if pts:
                    za = ((pn - A_nq) * 0.25 - bt * (pe - A_es) * 0.25) / sg
                else:
                    za = (np.log1p((pn - A_nq) * 0.25 / T_nq) - bt * np.log1p((pe - A_es) * 0.25 / T_es)) / sg
                u = s * za
                if lvl[0] == BIG and u <= lv[0]:
                    lvl[0] = j
                    n_lvl += 1
                if lvl[1] == BIG and u <= lv[1]:
                    lvl[1] = j
                    n_lvl += 1
                if lvl[2] == BIG and u >= lv[2]:
                    lvl[2] = j
                    n_lvl += 1
                if lvl[3] == BIG and u >= lv[3]:
                    lvl[3] = j
                    n_lvl += 1
                if lvl[4] == BIG and u >= lv[4]:
                    lvl[4] = j
                    n_lvl += 1
                if lvl[5] == BIG and u >= lv[5]:
                    lvl[5] = j
                    n_lvl += 1
                if lvl[6] == BIG and u <= lv[6]:
                    lvl[6] = j
                    n_lvl += 1
                if lvl[7] == BIG and u <= lv[7]:
                    lvl[7] = j
                    n_lvl += 1
        if n_lvl == 8 and n_usd == 6:
            break


@njit(cache=True)
def tracker_of(typ, leader_nq, mode):
    """Index of the dollar-stop tracker used by a trade type (pair, laggard leg, leader leg)."""
    if typ == 0:
        tr = 0
    elif typ == 1:
        if leader_nq == 1:
            tr = 4
        else:
            tr = 2
    else:
        if leader_nq == 1:
            tr = 2
        else:
            tr = 4
    return tr + mode


@njit(cache=True)
def exit_outcome(d, j0, s, lvl, usd, ent, tg, st, H, typ, mode, leader_nq, bb, flat_j,
                 delay_nq, delay_es, slip, sn_nq, sn_es):
    """Net PnL ($), exit minute (for the sequence), extra cost of +1 tick per order, decision second."""
    if mode == 0:
        t_hit = lvl[tg]
        s1 = lvl[2]
        s2 = lvl[3]
    else:
        t_hit = lvl[4 + tg]
        s1 = lvl[6]
        s2 = lvl[7]
    jd = flat_j
    if H < 100000:
        if j0 + H < jd:
            jd = j0 + H
    if t_hit < jd:
        jd = t_hit
    if st == 1:
        if s1 < jd:
            jd = s1
    elif st == 2:
        if s2 < jd:
            jd = s2
    dec = jd * 60
    if st == 3:
        tr = tracker_of(typ, leader_nq, mode)
        if usd[tr] < dec:
            dec = usd[tr]
    jx_nq = dec + delay_nq
    jx_es = dec + delay_es
    if jx_nq > LAST_SEC:
        jx_nq = LAST_SEC
    if jx_es > LAST_SEC:
        jx_es = LAST_SEC
    x_nq = float(sn_nq[d, jx_nq])
    x_es = float(sn_es[d, jx_es])
    if mode == 0:
        dn = -s
        de = s
    else:
        dn = s
        de = -s
    cost_nq = A_MNQ * (2.0 * slip * 0.5 + COMM)
    cost_es = bb * (2.0 * slip * 1.25 + COMM)
    pnl_nq = dn * NQ_USD_PER_TICK * (x_nq - ent[0]) - cost_nq
    pnl_es = de * ES_USD_PER_TICK_PER_LOT * bb * (x_es - ent[1]) - cost_es
    if typ == 0:
        pnl = pnl_nq + pnl_es
        extra = A_MNQ * 1.0 + bb * 2.5
    else:
        use_nq = False
        if typ == 1:
            if leader_nq == 0:
                use_nq = True
        else:
            if leader_nq == 1:
                use_nq = True
        if use_nq:
            pnl = pnl_nq
            extra = A_MNQ * 1.0
        else:
            pnl = pnl_es
            extra = bb * 2.5
    exit_min = (dec + 59) // 60
    return pnl, exit_min, extra, dec, x_nq, x_es


@njit(parallel=True, cache=True)
def run_group(z, beta, sigma, a_nq, a_es, t_nq, t_es, b, pnq, leader,
              nq_w, es_w, sl_nq, sn_nq, sl_es, sn_es, lo_nq, hi_nq, lo_es, hi_es,
              flat_j, last_entry_j, day_list, delay, slip, out, extra2):
    """
    out[cfg, dd, 0:3] = trades, sum, sum of squares (original) ; out[cfg, dd, 3:6] = same for the mirror.
    extra2[cfg, dd] = extra cost if slippage were +1 tick per order (original).
    day_list[dd] = row d of the day.
    """
    nj = z.shape[1]
    n_use = day_list.shape[0]
    for dd in prange(n_use):
        d = day_list[dd]
        fj = flat_j[d]
        lej = last_entry_j[d]
        lvl_c = np.empty((nj, 8), dtype=np.int64)
        usd_c = np.empty((nj, 6), dtype=np.int64)
        ent_c = np.empty((nj, 2))
        done = np.zeros(nj, dtype=np.bool_)
        for ki in range(N_K):
            k = K_LIST[ki]
            for si in range(2):
                s = 1.0
                if si == 1:
                    s = -1.0
                above, below = next_arrays(z[d], s, k, nj)
                done[:] = False
                for w in range(4):
                    ws = WIN_START[w]
                    we = WIN_END[w]
                    if lej < we:
                        we = lej
                    if ws >= we:
                        continue
                    if above[ws] >= we:
                        continue
                    for tg in range(2):
                        for st in range(4):
                            for hi in range(5):
                                H = H_LIST[hi]
                                for typ in range(3):
                                    cfg = cfg_index_nb(ki, si, w, tg, st, hi, typ)
                                    for mode in range(2):
                                        j = ws
                                        armed = True
                                        while j < we:
                                            if armed:
                                                j0 = above[j]
                                                if j0 >= we:
                                                    break
                                                if not done[j0]:
                                                    event_paths(d, j0, s, k, z, beta, sigma, a_nq, a_es, t_nq, t_es,
                                                                b, pnq, nq_w, es_w, sl_nq, sn_nq, sl_es, sn_es,
                                                                lo_nq, hi_nq, lo_es, hi_es, fj, delay, delay,
                                                                lvl_c[j0], usd_c[j0], ent_c[j0], False)
                                                    done[j0] = True
                                                pnl, xm, extra, dec, x_nq, x_es = exit_outcome(
                                                    d, j0, s, lvl_c[j0], usd_c[j0], ent_c[j0], tg, st, H, typ,
                                                    mode, leader[d, j0], b[d, j0], fj, delay, delay, slip,
                                                    sn_nq, sn_es)
                                                base = mode * 3
                                                out[cfg, dd, base] += 1.0
                                                out[cfg, dd, base + 1] += pnl
                                                out[cfg, dd, base + 2] += pnl * pnl
                                                if mode == 0:
                                                    extra2[cfg, dd] += extra
                                                j = xm
                                                armed = False
                                            else:
                                                jr = below[j]
                                                if jr >= we:
                                                    break
                                                j = jr + 1
                                                armed = True


@njit(cache=True)
def cfg_index_nb(ki, si, w, tg, st, hi, typ):
    e = (tg * 4 + st) * 5 + hi
    return (((ki * 2 + si) * 4 + w) * N_EXIT + e) * 3 + typ


@njit(cache=True)
def trades_one_config(z, beta, sigma, a_nq, a_es, t_nq, t_es, b, pnq, leader,
                      nq_w, es_w, sl_nq, sn_nq, sl_es, sn_es, lo_nq, hi_nq, lo_es, hi_es,
                      flat_j, last_entry_j, day_list, ki, si, w, tg, st, hi, typ, mode,
                      delay_nq, delay_es, slip, pts):
    """
    Trades of ONE config (same rules as run_group), with separate delays per leg (execution checks).
    Columns: d, j0 (signal minute), entry NQ, entry ES, decision second, exit minute, pnl, extra,
             b, leader_nq, z at signal, exit NQ, exit ES (fills in adjusted ticks).
    """
    nj = z.shape[1]
    k = K_LIST[ki]
    s = 1.0
    if si == 1:
        s = -1.0
    H = H_LIST[hi]
    cap = day_list.shape[0] * 60
    res = np.zeros((cap, 13))
    n = 0
    lvl = np.empty(8, dtype=np.int64)
    usd = np.empty(6, dtype=np.int64)
    ent = np.empty(2)
    for dd in range(day_list.shape[0]):
        d = day_list[dd]
        fj = flat_j[d]
        we = WIN_END[w]
        if last_entry_j[d] < we:
            we = last_entry_j[d]
        ws = WIN_START[w]
        if ws >= we:
            continue
        above, below = next_arrays(z[d], s, k, nj)
        j = ws
        armed = True
        while j < we:
            if armed:
                j0 = above[j]
                if j0 >= we:
                    break
                event_paths(d, j0, s, k, z, beta, sigma, a_nq, a_es, t_nq, t_es, b, pnq, nq_w, es_w,
                            sl_nq, sn_nq, sl_es, sn_es, lo_nq, hi_nq, lo_es, hi_es, fj, delay_nq, delay_es,
                            lvl, usd, ent, pts)
                pnl, xm, extra, dec, x_nq, x_es = exit_outcome(d, j0, s, lvl, usd, ent, tg, st, H, typ, mode, leader[d, j0],
                                                   b[d, j0], fj, delay_nq, delay_es, slip, sn_nq, sn_es)
                if n < cap:
                    res[n, 0] = d
                    res[n, 1] = j0
                    res[n, 2] = ent[0]
                    res[n, 3] = ent[1]
                    res[n, 4] = dec
                    res[n, 5] = xm
                    res[n, 6] = pnl
                    res[n, 7] = extra
                    res[n, 8] = b[d, j0]
                    res[n, 9] = leader[d, j0]
                    res[n, 10] = z[d, j0]
                    res[n, 11] = x_nq
                    res[n, 12] = x_es
                    n += 1
                j = xm
                armed = False
            else:
                jr = below[j]
                if jr >= we:
                    break
                j = jr + 1
                armed = True
    return res[:n]
