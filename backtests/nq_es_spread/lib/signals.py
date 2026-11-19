"""
Spread signals: returns of every horizon, rolling beta and sigma (PAST days only), z, leader, anchors, sizes.

Index conventions
    d : row of the kept-day list (minutes.npz), oldest first
    j : minute of the trading window, j = 0 .. 480  <->  08:00 .. 16:00 New York (minute index m = 840 + j
        since 18:00 the evening before). A value at j is known at that minute close.
    second index of the second grid: 60 * j (+ seconds)

Returns between an anchor A and t (pre-registration, data_fixes 3):
    r = log(1 + (P_adj(t) - P_adj(A)) * 0.25 / P_true(A)),   P_true(A) = P_adj(A) * 0.25 - offset(day of A)
Adjusted differences contain no roll jump, so this is right inside a day, across nights and across rolls.

Versions: 'b1' (beta = 1), 'bg' (rolling global beta), 'bh' (rolling beta of the hour of the signal),
          'pts' (points version, used by the descriptive part and robustness only).
"""
import numpy as np

import _paths
from common import TICK

J0 = 840            # minute index of 08:00 (minutes since 18:00)
NJ = 481            # 08:00 .. 16:00
N_SLOT = 16         # half hours 08:00-16:00
J_0930 = 90
J_0900 = 60
J_1600 = 480
J_1530 = 450
J_1555 = 475
J_1255 = 295
J_1310 = 310
MIN_PAST_DAYS = 20
A_MNQ = 4                     # main size: 4 MNQ
ROLLING_H = {"R1": 1, "R5": 5, "R15": 15, "R30": 30, "R60": 60}
ANCHORED = ["A0930", "A1800", "BOX", "D1", "D2", "D3", "D5"]
HORIZONS = ["R1", "R5", "R15", "R30", "R60", "A0930", "A1800", "BOX", "D1", "D2", "D3", "D5"]
VERSIONS = ["b1", "bg", "bh"]
W_LIST = [20, 60, 120]


class Minutes:
    """Aligned minute data of both markets (s02) with true levels."""

    def __init__(self, path=None):
        if path is None:
            path = _paths.MINUTES_FILE
        z = np.load(path)
        self.days_ns = z["days"]
        self.n = len(self.days_ns)
        self.early = z["early"]
        self.night_ok = z["night_ok"]
        self.es4r = z["es4r_share"]
        self.off = {"nq": z["off_nq"], "es": z["off_es"]}
        self.adj = {}
        self.open1800 = {}
        for k in ["nq", "es"]:
            a = z[k].astype(np.float64)
            a[a < 0] = np.nan
            self.adj[k] = a
            self.open1800[k] = z["open1800_" + k].astype(np.float64)
        self.flat_j = np.where(self.early, J_1310, J_1555).astype(np.int64)
        self.last_entry_j = np.where(self.early, J_1255, J_1530).astype(np.int64)
        import pandas as pd
        self.days = pd.DatetimeIndex(self.days_ns.astype("datetime64[ns]"))

    def window(self, key):
        """Adjusted ticks on the 08:00-16:00 window, shape (n, 481)."""
        return self.adj[key][:, J0:J0 + NJ]

    def true_points(self, key, adj_ticks, day_rows):
        return adj_ticks * TICK - self.off[key][day_rows]


def log_ret(p_t, p_a, true_a):
    """log(1 + (P_adj(t) - P_adj(A)) * 0.25 / P_true(A)), all inputs broadcastable (ticks, ticks, points)."""
    return np.log1p((p_t - p_a) * TICK / true_a)


def horizon_inputs(mn, horizon):
    """
    For every (d, j): NQ return y, ES return x, anchor adjusted ticks and true points of both markets.
    NaN where the horizon is not defined.
    """
    n = mn.n
    nq = mn.window("nq")
    es = mn.window("es")
    shape = (n, NJ)
    a_nq = np.full(shape, np.nan)
    a_es = np.full(shape, np.nan)
    t_nq = np.full(shape, np.nan)
    t_es = np.full(shape, np.nan)
    if horizon in ROLLING_H:
        h = ROLLING_H[horizon]
        full_nq = mn.adj["nq"]
        full_es = mn.adj["es"]
        idx = J0 + np.arange(NJ) - h
        a_nq = full_nq[:, idx]
        a_es = full_es[:, idx]
        t_nq = a_nq * TICK - mn.off["nq"][:, None]
        t_es = a_es * TICK - mn.off["es"][:, None]
    elif horizon == "A0930" or horizon == "BOX":
        if horizon == "A0930":
            ja = J_0930
            valid = np.arange(NJ) > J_0930
        else:
            ja = J_0900
            valid = np.arange(NJ) == J_0930
        a_nq[:, :] = nq[:, ja][:, None]
        a_es[:, :] = es[:, ja][:, None]
        t_nq = a_nq * TICK - mn.off["nq"][:, None]
        t_es = a_es * TICK - mn.off["es"][:, None]
        a_nq[:, ~valid] = np.nan
        a_es[:, ~valid] = np.nan
    elif horizon == "A1800":
        ok = mn.night_ok
        a_nq[:, :] = np.where(ok, mn.open1800["nq"], np.nan)[:, None]
        a_es[:, :] = np.where(ok, mn.open1800["es"], np.nan)[:, None]
        t_nq = a_nq * TICK - mn.off["nq"][:, None]
        t_es = a_es * TICK - mn.off["es"][:, None]
    elif horizon[0] == "D":
        dd = int(horizon[1:])
        gap_days = (mn.days_ns - np.roll(mn.days_ns, dd)) / 86400e9
        for d in range(n):
            if d - dd < 0:
                continue
            if gap_days[d] > dd + 4:
                continue
            p_nq = mn.adj["nq"][d - dd, J0 + J_1600]
            p_es = mn.adj["es"][d - dd, J0 + J_1600]
            a_nq[d, :] = p_nq
            a_es[d, :] = p_es
            t_nq[d, :] = p_nq * TICK - mn.off["nq"][d - dd]
            t_es[d, :] = p_es * TICK - mn.off["es"][d - dd]
    else:
        raise ValueError(horizon)
    y = log_ret(nq, a_nq, t_nq)
    x = log_ret(es, a_es, t_es)
    return {"y": y, "x": x, "a_nq": a_nq, "a_es": a_es, "t_nq": t_nq, "t_es": t_es}


def slot_of_j():
    """Half hour slot of a return that ends at minute j (j = 0 goes to slot 0)."""
    s = (np.arange(NJ) - 1) // 30
    s = np.clip(s, 0, N_SLOT - 1)
    return s


def past_sums(daily):
    """daily: (n, ...) sums per day. Returns (n, ...) sums over the PAST W days, and the number of past days."""
    n = daily.shape[0]
    cum = np.concatenate([np.zeros((1,) + daily.shape[1:]), np.cumsum(daily, axis=0)], axis=0)
    out = {}
    for w in W_LIST:
        lo = np.maximum(np.arange(n) - w, 0)
        hi = np.arange(n)
        out[w] = (cum[hi] - cum[lo], hi - lo)
    return out


def slot_sums(x, y):
    """Per day and half-hour slot: n, sx, sy, sxx, syy, sxy over j = 1..480 (NaN ignored). (n, 16, 6)"""
    n = x.shape[0]
    slot = slot_of_j()
    out = np.zeros((n, N_SLOT, 6))
    ok = np.isfinite(x) & np.isfinite(y)
    ok[:, 0] = False
    xx = np.where(ok, x, 0.0)
    yy = np.where(ok, y, 0.0)
    for s in range(N_SLOT):
        cols = slot == s
        cols[0] = False
        o = ok[:, cols]
        a = xx[:, cols]
        b = yy[:, cols]
        out[:, s, 0] = o.sum(axis=1)
        out[:, s, 1] = a.sum(axis=1)
        out[:, s, 2] = b.sum(axis=1)
        out[:, s, 3] = (a * a).sum(axis=1)
        out[:, s, 4] = (b * b).sum(axis=1)
        out[:, s, 5] = (a * b).sum(axis=1)
    return out


def ols_beta(s):
    """s[..., 6] = n, sx, sy, sxx, syy, sxy -> slope of y on x (with intercept)."""
    n = s[..., 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        cov = s[..., 5] - s[..., 1] * s[..., 2] / n
        var = s[..., 3] - s[..., 1] ** 2 / n
        b = cov / var
    return b


def rms_resid(s, beta):
    """uncentered RMS of y - beta x from the sums."""
    n = s[..., 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        v = (s[..., 4] - 2 * beta * s[..., 5] + beta * beta * s[..., 3]) / n
    return np.sqrt(np.maximum(v, 0.0))


def rolling_betas(mn, x30=None, y30=None):
    """
    Betas used by the anchored horizons: from the 30 min horizon. Returns dict W -> (beta_global (n,),
    beta_hour (n, 8)). NaN when fewer than MIN_PAST_DAYS past days.
    """
    if x30 is None:
        inp = horizon_inputs(mn, "R30")
        x30 = inp["x"]
        y30 = inp["y"]
    sums = slot_sums(x30, y30)
    past = past_sums(sums)
    out = {}
    for w in W_LIST:
        s, ndays = past[w]
        bg = ols_beta(s.sum(axis=1))
        hour = s.reshape(s.shape[0], 8, 2, 6).sum(axis=2)
        bh = ols_beta(hour)
        bad = ndays < MIN_PAST_DAYS
        bg[bad] = np.nan
        bh[bad] = np.nan
        out[w] = (bg, bh)
    return out


def beta_grid(version, bg, bh):
    """beta for every (d, j) from the day's global beta or the hour beta of the slot of j."""
    n = bg.shape[0]
    if version == "b1":
        return np.ones((n, NJ))
    if version == "bg":
        return np.repeat(bg[:, None], NJ, axis=1)
    hour_of_j = slot_of_j() // 2
    return bh[:, hour_of_j]


def minute_sums(x, y, pool=2):
    """Per day and minute j: n, sxx, syy, sxy, pooled over j-pool..j+pool (NaN ignored). (n, NJ, 4)"""
    ok = np.isfinite(x) & np.isfinite(y)
    xx = np.where(ok, x, 0.0)
    yy = np.where(ok, y, 0.0)
    base = np.stack([ok.astype(np.float64), xx * xx, yy * yy, xx * yy], axis=-1)
    out = np.zeros_like(base)
    for k in range(-pool, pool + 1):
        if k < 0:
            out[:, -k:, :] += base[:, :k, :]
        elif k > 0:
            out[:, :-k, :] += base[:, k:, :]
        else:
            out += base
    return out


def build_signal(mn, horizon, version, w, betas30=None, cache=None):
    """
    Everything the simulation needs for one (horizon, version, W):
        z, beta, sigma, leader (1 = NQ leader), b (MES count), pnq (true NQ price at the signal),
        anchors a_nq, a_es (adjusted ticks), t_nq, t_es (true points). Arrays (n, NJ).
    """
    if cache is not None and horizon in cache:
        inp = cache[horizon]
    else:
        inp = horizon_inputs(mn, horizon)
        if cache is not None:
            cache[horizon] = inp
    x = inp["x"]
    y = inp["y"]
    n = mn.n
    if betas30 is None:
        betas30 = rolling_betas(mn)
    if horizon in ROLLING_H:
        sums = slot_sums(x, y)
        s, ndays = past_sums(sums)[w]
        bad_day = ndays < MIN_PAST_DAYS
        if version == "b1":
            beta = np.ones((n, NJ))
        elif version == "bg":
            b = ols_beta(s.sum(axis=1))
            beta = np.repeat(b[:, None], NJ, axis=1)
        else:
            hour = s.reshape(n, 8, 2, 6).sum(axis=2)
            b = ols_beta(hour)
            beta = b[:, slot_of_j() // 2]
        slot = slot_of_j()
        s_j = s[:, slot, :]                      # (n, NJ, 6)
        sigma = rms_resid(s_j, beta)
        with np.errstate(divide="ignore", invalid="ignore"):
            sd_y = np.sqrt(s_j[..., 4] / s_j[..., 0])
            sd_x = np.sqrt(s_j[..., 3] / s_j[..., 0])
        sigma[bad_day, :] = np.nan
    else:
        bg, bh = betas30[w]
        beta = beta_grid(version, bg, bh)
        if horizon == "BOX":
            ms = minute_sums(x, y, pool=0)
        else:
            ms = minute_sums(x, y, pool=2)
        past, ndays = past_sums(ms)[w]
        with np.errstate(divide="ignore", invalid="ignore"):
            nn = past[..., 0]
            var = (past[..., 2] - 2 * beta * past[..., 3] + beta * beta * past[..., 1]) / nn
            sigma = np.sqrt(np.maximum(var, 0.0))
            sd_y = np.sqrt(past[..., 2] / nn)
            sd_x = np.sqrt(past[..., 1] / nn)
        bad_day = ndays < MIN_PAST_DAYS
        sigma[bad_day, :] = np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        e = y - beta * x
        z = e / sigma
        lead_nq = np.abs(y) / sd_y >= np.abs(x) / sd_x
    z[~np.isfinite(z)] = np.nan
    nq = mn.window("nq")
    es = mn.window("es")
    p_nq = nq * TICK - mn.off["nq"][:, None]
    p_es = es * TICK - mn.off["es"][:, None]
    with np.errstate(invalid="ignore"):
        if version == "b1":
            hedge = np.ones((n, NJ))
        else:
            hedge = beta
        b_exact = hedge * A_MNQ * 2.0 * p_nq / (5.0 * p_es)
        b_int = np.clip(np.rint(b_exact), 1, 10)
    b_int[~np.isfinite(b_int)] = 1
    return {"z": z, "beta": beta, "sigma": sigma, "leader_nq": lead_nq.astype(np.int8),
            "b": b_int.astype(np.int64), "b_exact": b_exact, "pnq": p_nq, "pes": p_es,
            "a_nq": inp["a_nq"], "a_es": inp["a_es"], "t_nq": inp["t_nq"], "t_es": inp["t_es"],
            "e": e, "y": y, "x": x}


def build_points_signal(mn, horizon, w):
    """
    Points version for a rolling horizon (robustness only): e = dNQ_pts - beta_pts dES_pts, beta_pts by OLS on
    point changes (all minutes 08:00-16:00, W past days), sigma_pts by half-hour slot. Hedge: b = a x 2 x beta_pts / 5.
    The simulation uses it with pts=True (z anchored computed in points).
    """
    h = ROLLING_H[horizon]
    full_nq = mn.adj["nq"]
    full_es = mn.adj["es"]
    idx = J0 + np.arange(NJ) - h
    a_nq = full_nq[:, idx]
    a_es = full_es[:, idx]
    nq = mn.window("nq")
    es = mn.window("es")
    y = (nq - a_nq) * TICK
    x = (es - a_es) * TICK
    n = mn.n
    sums = slot_sums(x, y)
    s, ndays = past_sums(sums)[w]
    b = ols_beta(s.sum(axis=1))
    beta = np.repeat(b[:, None], NJ, axis=1)
    s_j = s[:, slot_of_j(), :]
    sigma = rms_resid(s_j, beta)
    with np.errstate(divide="ignore", invalid="ignore"):
        sd_y = np.sqrt(s_j[..., 4] / s_j[..., 0])
        sd_x = np.sqrt(s_j[..., 3] / s_j[..., 0])
        z = (y - beta * x) / sigma
        lead_nq = np.abs(y) / sd_y >= np.abs(x) / sd_x
    z[ndays < MIN_PAST_DAYS, :] = np.nan
    z[~np.isfinite(z)] = np.nan
    with np.errstate(invalid="ignore"):
        b_exact = beta * A_MNQ * 2.0 / 5.0
        b_int = np.clip(np.rint(b_exact), 1, 10)
    b_int[~np.isfinite(b_int)] = 1
    ones = np.ones((n, NJ))
    p_nq = nq * TICK - mn.off["nq"][:, None]
    return {"z": z, "beta": beta, "sigma": sigma, "leader_nq": lead_nq.astype(np.int8), "b": b_int.astype(np.int64),
            "b_exact": b_exact, "pnq": p_nq, "a_nq": a_nq, "a_es": a_es, "t_nq": ones, "t_es": ones}
