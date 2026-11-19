"""
Step s03: descriptive part, DISCOVERY days only (pre-registration 'descriptive_discovery_only').

    A. beta and correlation by hour (1, 5, 15 min returns) and by regime (vol, CPI, FOMC, big tech earnings)
    B. mean reversion: AR(1) half-life of the intraday spread, variance ratios, autocorrelation of
       consecutive residual windows, daily cointegration (Engle-Granger, Johansen)
    C. central table: horizon x k x delay H (events, convergence, continuation, $ per pair, baseline)
    D. who converges: leader leg vs laggard leg, against the drift
    E. extra: events per hour with sigma by slot vs global sigma, versions bg / b1 / points

Fixed descriptive setting: version bg, W = 60. Outputs: results/desc_*.csv and results/desc_summary.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from numba import njit

import _paths
import signals as sgn
import calendars
from common import TICK

H_DESC = np.array([5, 15, 30, 60, 100000], dtype=np.int64)
H_NAMES = ["5", "15", "30", "60", "eod"]
K_DESC = [1.0, 1.5, 2.0, 2.5, 3.0]
W_DESC = 60
VERSION_DESC = "bg"
N_BOOT = 500
RNG = np.random.default_rng(5)
BIG = 1 << 40


# ----------------------------------------------------------------------------- A. beta and correlation
def full_log_levels(mn):
    """log true price on the full minute grid (18:00 -> 16:59), (n, 1380)."""
    out = {}
    for k in ["nq", "es"]:
        p = mn.adj[k] * TICK - mn.off[k][:, None]
        out[k] = np.log(p)
    return out


def beta_corr(x, y):
    ok = np.isfinite(x) & np.isfinite(y)
    x = x[ok]
    y = y[ok]
    if len(x) < 30:
        return np.nan, np.nan, len(x)
    c = np.cov(x, y)
    return c[0, 1] / c[0, 0], c[0, 1] / np.sqrt(c[0, 0] * c[1, 1]), len(x)


def part_a(mn, disc, L):
    rows = []
    for h in [1, 5, 15]:
        y = L["nq"][:, h:] - L["nq"][:, :-h]
        x = L["es"][:, h:] - L["es"][:, :-h]
        end_minute = np.arange(h, 1380)
        hour = (end_minute - 1) // 60            # 0 = 18:00-19:00 ... 22 = 16:00-17:00
        for hr in range(23):
            cols = hour == hr
            # non-overlapping returns only (every h-th minute) to keep the counts honest
            cols = cols & ((end_minute % h) == 0)
            b, c, nobs = beta_corr(x[disc][:, cols].ravel(), y[disc][:, cols].ravel())
            label = "{:02d}:00".format((18 + hr) % 24)
            rows.append({"table": "by_hour", "h_min": h, "hour": label, "regime": "all", "beta": b, "corr": c,
                         "n": nobs})
    by_hour = pd.DataFrame(rows)

    # regimes, RTH 09:30-16:00 (minute index 930 .. 1320 since 18:00)
    days = mn.days
    disc_days = days[disc]
    y5 = L["nq"][:, 5:] - L["nq"][:, :-5]
    rth5 = (np.arange(5, 1380) >= 930 + 5) & (np.arange(5, 1380) <= 1320) & ((np.arange(5, 1380) % 5) == 0)
    rv = np.sqrt(np.nansum(y5[:, rth5] ** 2, axis=1))
    rv_med = np.nanmedian(rv[disc])
    cpi = np.asarray(days.isin(pd.to_datetime(calendars.CPI_DAYS)))
    fomc = np.asarray(days.isin(pd.to_datetime(calendars.FOMC_DAYS)))
    earn = np.asarray(days.isin(calendars.reaction_days(disc_days)))
    regimes = {"all": np.ones(mn.n, bool), "vol_high": rv > rv_med, "vol_low": rv <= rv_med, "cpi": cpi,
               "fomc": fomc, "earnings_reaction": earn, "no_event": ~(cpi | fomc | earn)}
    rows = []
    for h in [1, 5, 15]:
        y = L["nq"][:, h:] - L["nq"][:, :-h]
        x = L["es"][:, h:] - L["es"][:, :-h]
        end_minute = np.arange(h, 1380)
        windows = {"RTH 09:30-16:00": (end_minute > 930) & (end_minute <= 1320),
                   "08:30-09:30": (end_minute > 870) & (end_minute <= 930),
                   "14:00-15:00": (end_minute > 1200) & (end_minute <= 1260)}
        for wname, wcols in windows.items():
            cols = wcols & ((end_minute % h) == 0)
            for rname, rmask in regimes.items():
                sel = disc & rmask
                b, c, nobs = beta_corr(x[sel][:, cols].ravel(), y[sel][:, cols].ravel())
                rows.append({"table": "by_regime", "h_min": h, "hour": wname, "regime": rname,
                             "days": int(sel.sum()), "beta": b, "corr": c, "n": nobs})
    by_regime = pd.DataFrame(rows)
    return pd.concat([by_hour, by_regime], ignore_index=True)


# ----------------------------------------------------------------------------- B. mean reversion
def day_bootstrap(stat_fn, per_day, n_boot=N_BOOT):
    """per_day: list of per-day arrays/tuples; stat_fn(list) -> float. Returns (stat, low 2.5 %, high 97.5 %)."""
    est = stat_fn(per_day)
    vals = []
    n = len(per_day)
    for _ in range(n_boot):
        pick = RNG.integers(0, n, n)
        vals.append(stat_fn([per_day[i] for i in pick]))
    return est, float(np.nanpercentile(vals, 2.5)), float(np.nanpercentile(vals, 97.5))


def part_b(mn, disc, L, betas30):
    bg = betas30[W_DESC][0]
    rows = []
    rth = np.arange(930, 1321)
    S = L["nq"][:, rth] - bg[:, None] * L["es"][:, rth]
    d_idx = np.flatnonzero(disc & np.isfinite(bg))
    # AR(1) half-life
    for dt in [1, 5, 15, 30, 60]:
        per_day_dm = []
        per_day_an = []
        for d in d_idx:
            s = S[d, ::dt]
            s = s[np.isfinite(s)]
            if len(s) < 4:
                continue
            x = s - s.mean()
            per_day_dm.append((x[:-1], x[1:]))
            a = s - s[0]
            per_day_an.append((a[:-1], a[1:] - a[:-1]))

        def phi_dm(lst):
            num = sum(float(np.dot(p[0], p[1])) for p in lst)
            den = sum(float(np.dot(p[0], p[0])) for p in lst)
            return num / den

        def phi_an(lst):
            num = sum(float(np.dot(p[0], p[1])) for p in lst)
            den = sum(float(np.dot(p[0], p[0])) for p in lst)
            return 1.0 + num / den

        for name, fn, data in [("ar1_centered_by_day", phi_dm, per_day_dm), ("ar1_anchored_0930", phi_an, per_day_an)]:
            phi, lo, hi = day_bootstrap(fn, data)
            hl = np.nan
            if 0 < phi < 1:
                hl = dt * np.log(0.5) / np.log(phi)
            rows.append({"measure": name, "step_min": dt, "value": phi, "ci_low": lo, "ci_high": hi,
                         "half_life_min": hl})
    # variance ratios of 1 min increments
    inc = np.diff(S, axis=1)
    per_day = [inc[d][np.isfinite(inc[d])] for d in d_idx]
    for q in [5, 15, 30, 60]:
        def vr(lst, q=q):
            num = 0.0
            nn = 0
            v1 = 0.0
            n1 = 0
            for a in lst:
                if len(a) <= q:
                    continue
                c = np.cumsum(np.concatenate([[0.0], a]))
                sq = c[q:] - c[:-q]
                num += float(np.sum(sq ** 2))
                nn += len(sq)
                v1 += float(np.sum(a ** 2))
                n1 += len(a)
            return (num / nn) / (q * v1 / n1)
        val, lo, hi = day_bootstrap(vr, per_day)
        rows.append({"measure": "variance_ratio_1min_increments", "step_min": q, "value": val, "ci_low": lo,
                     "ci_high": hi, "half_life_min": np.nan})
    # autocorrelation between consecutive non-overlapping residual windows (rolling horizons)
    for h in [1, 5, 15, 30, 60]:
        e_now = (L["nq"][:, rth[h::h]] - L["nq"][:, rth[:-h:h]]) - bg[:, None] * (L["es"][:, rth[h::h]] - L["es"][:, rth[:-h:h]])
        per_day = []
        for d in d_idx:
            e = e_now[d]
            e = e[np.isfinite(e)]
            if len(e) >= 3:
                per_day.append((e[:-1], e[1:]))

        def ac(lst):
            a = np.concatenate([p[0] for p in lst])
            b = np.concatenate([p[1] for p in lst])
            return float(np.corrcoef(a, b)[0, 1])
        val, lo, hi = day_bootstrap(ac, per_day)
        rows.append({"measure": "autocorr_next_window", "step_min": h, "value": val, "ci_low": lo, "ci_high": hi,
                     "half_life_min": np.nan})
    intraday = pd.DataFrame(rows)

    # daily cointegration on continuous (roll corrected) log levels at 16:00
    from statsmodels.tsa.stattools import coint
    from statsmodels.tsa.vector_ar.vecm import coint_johansen
    daily = {}
    for k in ["nq", "es"]:
        p_adj = mn.adj[k][:, 1320]
        p_true = p_adj * TICK - mn.off[k]
        r = np.log1p((p_adj[1:] - p_adj[:-1]) * TICK / p_true[:-1])
        lvl = np.concatenate([[np.log(p_true[0])], np.log(p_true[0]) + np.cumsum(r)])
        daily[k] = lvl
    sel = disc & np.isfinite(daily["nq"]) & np.isfinite(daily["es"])
    ln = daily["nq"][sel]
    le = daily["es"][sel]
    eg_stat, eg_p, _ = coint(ln, le)
    jo = coint_johansen(np.column_stack([ln, le]), det_order=0, k_ar_diff=1)
    X = np.column_stack([np.ones(len(le)), le])
    coef = np.linalg.lstsq(X, ln, rcond=None)[0]
    res = ln - X @ coef
    phi = float(np.dot(res[:-1] - res[:-1].mean(), res[1:] - res[1:].mean()) / np.dot(res[:-1] - res[:-1].mean(), res[:-1] - res[:-1].mean()))
    daily_out = {"days": int(sel.sum()), "eg_tstat": float(eg_stat), "eg_pvalue": float(eg_p),
                 "eg_beta": float(coef[1]), "johansen_trace_r0": float(jo.lr1[0]),
                 "johansen_trace_r0_crit_95": float(jo.cvt[0, 1]), "johansen_trace_r1": float(jo.lr1[1]),
                 "johansen_trace_r1_crit_95": float(jo.cvt[1, 1]), "daily_resid_ar1": phi}
    if 0 < phi < 1:
        daily_out["daily_resid_half_life_days"] = float(np.log(0.5) / np.log(phi))
    # multi-day convergence: residual of D-day returns vs residual of the next D days
    rows = []
    bg_d = np.nan_to_num(bg, nan=np.nanmedian(bg))
    for D in [1, 2, 3, 5]:
        e = (daily["nq"][D:] - daily["nq"][:-D]) - bg_d[D:] * (daily["es"][D:] - daily["es"][:-D])
        a = e[:-D]
        b = e[D:]
        m = sel[D:][:-D] & sel[2 * D:] & np.isfinite(a) & np.isfinite(b)
        cc = float(np.corrcoef(a[m], b[m])[0, 1])
        rows.append({"D_days": D, "corr_next_D_days": cc, "n": int(m.sum())})
    daily_out["multi_day_autocorr"] = rows
    return intraday, daily_out


# ----------------------------------------------------------------------------- C / D. events
@njit(cache=True)
def event_metrics(z, beta, sigma, a_nq, a_es, t_nq, t_es, b, pnq, leader, nq_w, es_w, flat_j, last_entry_j,
                  day_list, k, h_list, crossing_only, rolling_z):
    """
    Events: minute closes j in 08:00-15:30 (or last entry) where |z| > k and |z| <= k one minute before
    (crossing_only), or every minute with finite z (k = 0, baseline).
    Per event and delay H: hit 0, hit k/2, hit k+1 (anchored z), u at the end, NQ and ES moves (ticks),
    rolling |z| back to <= k/2 (illustration of the trap).
    """
    nh = h_list.shape[0]
    cap = 400_000
    out = np.zeros((cap, 8))
    per_h = np.zeros((cap, nh, 7))
    n = 0
    for dd in range(day_list.shape[0]):
        d = day_list[dd]
        fj = flat_j[d]
        lej = last_entry_j[d]
        for j0 in range(0, lej):
            zz = z[d, j0]
            if zz != zz:
                continue
            if crossing_only:
                if abs(zz) <= k:
                    continue
                if j0 > 0:
                    zp = z[d, j0 - 1]
                    if zp == zp and abs(zp) > k:
                        continue
            s = 1.0
            if zz < 0:
                s = -1.0
            if n >= cap:
                break
            u0 = s * zz
            bt = beta[d, j0]
            sg = sigma[d, j0]
            out[n, 0] = d
            out[n, 1] = j0
            out[n, 2] = s
            out[n, 3] = u0
            out[n, 4] = b[d, j0]
            out[n, 5] = leader[d, j0]
            out[n, 6] = sg
            out[n, 7] = pnq[d, j0]
            hit0 = BIG
            hith = BIG
            hitk = BIG
            hitr = BIG
            u_at = np.full(fj + 1, np.nan)
            for j in range(j0 + 1, fj + 1):
                pn = nq_w[d, j]
                pe = es_w[d, j]
                if pn == pn and pe == pe:
                    za = (np.log1p((pn - a_nq[d, j0]) * 0.25 / t_nq[d, j0]) - bt * np.log1p((pe - a_es[d, j0]) * 0.25 / t_es[d, j0])) / sg
                    u = s * za
                    u_at[j] = u
                    if hit0 == BIG and u <= 0.0:
                        hit0 = j
                    if hith == BIG and u <= k / 2.0:
                        hith = j
                    if hitk == BIG and u >= k + 1.0:
                        hitk = j
                if rolling_z:
                    zr = z[d, j]
                    if hitr == BIG and zr == zr and s * zr <= k / 2.0:
                        hitr = j
            for hi in range(nh):
                je = fj
                if h_list[hi] < 100000:
                    if j0 + h_list[hi] < fj:
                        je = j0 + h_list[hi]
                if hit0 <= je:
                    per_h[n, hi, 0] = 1.0
                if hith <= je:
                    per_h[n, hi, 1] = 1.0
                if hitk <= je:
                    per_h[n, hi, 2] = 1.0
                per_h[n, hi, 3] = u_at[je]
                per_h[n, hi, 4] = nq_w[d, je] - nq_w[d, j0]
                per_h[n, hi, 5] = es_w[d, je] - es_w[d, j0]
                if hitr <= je:
                    per_h[n, hi, 6] = 1.0
            n += 1
    return out[:n], per_h[:n]


def drift_tables(mn, disc_rows):
    """Mean move (ticks) of each market from minute j to j+H (or the flat) over discovery days. (NJ, nH)"""
    nq = mn.window("nq")[disc_rows]
    es = mn.window("es")[disc_rows]
    out = {"nq": np.full((sgn.NJ, len(H_DESC)), np.nan), "es": np.full((sgn.NJ, len(H_DESC)), np.nan)}
    for hi, H in enumerate(H_DESC):
        for j in range(sgn.NJ):
            if H < 100000:
                je = min(j + H, sgn.J_1555)
            else:
                je = sgn.J_1555
            if je <= j:
                continue
            out["nq"][j, hi] = np.nanmean(nq[:, je] - nq[:, j])
            out["es"][j, hi] = np.nanmean(es[:, je] - es[:, j])
    return out


def pair_usd(ev, ph, hi):
    """Gross $ of the convergence pair (4 MNQ, b MES) and of each leg, from minute-close prices."""
    s = ev[:, 2]
    b = ev[:, 4]
    nq_leg = -s * 2.0 * ph[:, hi, 4]
    es_leg = s * 1.25 * b * ph[:, hi, 5]
    return nq_leg + es_leg, nq_leg, es_leg


def summarize(ev, ph, k, horizon, base=None):
    rows = []
    cost = 10.0 + 4.0 * ev[:, 4]
    days = len(np.unique(ev[:, 0]))
    for hi, hname in enumerate(H_NAMES):
        gross, nq_leg, es_leg = pair_usd(ev, ph, hi)
        net = gross - cost
        conv = ev[:, 3] - ph[:, hi, 3]
        conv_pts = conv * ev[:, 6] * ev[:, 7]
        ok = np.isfinite(net) & np.isfinite(conv)
        row = {"horizon": horizon, "k": k, "H": hname, "events": int(len(ev)), "event_days": days,
               "share_back_to_0": float(np.mean(ph[:, hi, 0])), "share_back_to_k/2": float(np.mean(ph[:, hi, 1])),
               "share_reaches_k+1": float(np.mean(ph[:, hi, 2])),
               "mean_convergence_sigma": float(np.mean(conv[ok])),
               "mean_convergence_ptsNQ": float(np.mean(conv_pts[ok])),
               "mean_gross_usd_pair": float(np.mean(gross[ok])),
               "mean_net_usd_pair": float(np.mean(net[ok])),
               "share_net_positive": float(np.mean(net[ok] > 0)),
               "breakeven_sigma_median": float(np.median(cost / (ev[:, 6] * 8.0 * ev[:, 7]))),
               "rolling_z_back_to_k/2": float(np.mean(ph[:, hi, 6]))}
        if base is not None:
            row["base_mean_convergence_sigma"] = base[hi][0]
            row["base_mean_gross_usd_pair"] = base[hi][1]
            row["base_mean_net_usd_pair"] = base[hi][2]
        rows.append(row)
    return rows


def part_cd(mn, disc_rows, betas30, cache):
    nq_w = np.ascontiguousarray(mn.window("nq"))
    es_w = np.ascontiguousarray(mn.window("es"))
    drift = drift_tables(mn, disc_rows)
    central = []
    who = []
    for horizon in sgn.HORIZONS:
        sg = sgn.build_signal(mn, horizon, VERSION_DESC, W_DESC, betas30, cache)
        args = (np.ascontiguousarray(sg["z"]), sg["beta"], sg["sigma"], sg["a_nq"], sg["a_es"], sg["t_nq"],
                sg["t_es"], sg["b"].astype(np.float64), sg["pnq"], sg["leader_nq"].astype(np.float64), nq_w, es_w,
                mn.flat_j, mn.last_entry_j, disc_rows)
        rolling = horizon in sgn.ROLLING_H
        ev0, ph0 = event_metrics(*args, 0.0, H_DESC, False, False)
        base = []
        for hi in range(len(H_NAMES)):
            gross, _, _ = pair_usd(ev0, ph0, hi)
            conv = ev0[:, 3] - ph0[:, hi, 3]
            ok = np.isfinite(gross) & np.isfinite(conv)
            base.append((float(np.mean(conv[ok])), float(np.mean(gross[ok])),
                         float(np.mean(gross[ok] - 10.0 - 4.0 * ev0[ok, 4]))))
        for k in K_DESC:
            ev, ph = event_metrics(*args, k, H_DESC, True, rolling)
            if len(ev) == 0:
                continue
            central += summarize(ev, ph, k, horizon, base)
            # who converges
            for hi, hname in enumerate(H_NAMES):
                gross, nq_leg, es_leg = pair_usd(ev, ph, hi)
                j0 = ev[:, 1].astype(int)
                s = ev[:, 2]
                drift_nq = -s * 2.0 * drift["nq"][j0, hi]
                drift_es = s * 1.25 * ev[:, 4] * drift["es"][j0, hi]
                lead_nq = ev[:, 5] == 1
                leader_leg = np.where(lead_nq, nq_leg, es_leg)
                lagger_leg = np.where(lead_nq, es_leg, nq_leg)
                leader_drift = np.where(lead_nq, drift_nq, drift_es)
                lagger_drift = np.where(lead_nq, drift_es, drift_nq)
                ok = np.isfinite(leader_leg) & np.isfinite(lagger_leg)
                who.append({"horizon": horizon, "k": k, "H": hname, "events": int(ok.sum()),
                            "share_leader_is_NQ": float(np.mean(lead_nq[ok])),
                            "leader_leg_usd": float(np.mean(leader_leg[ok])),
                            "leader_leg_minus_drift_usd": float(np.mean(leader_leg[ok] - leader_drift[ok])),
                            "laggard_leg_usd": float(np.mean(lagger_leg[ok])),
                            "laggard_leg_minus_drift_usd": float(np.mean(lagger_leg[ok] - lagger_drift[ok])),
                            "pair_usd": float(np.mean(gross[ok]))})
        print(horizon, "done", flush=True)
    return pd.DataFrame(central), pd.DataFrame(who)


# ----------------------------------------------------------------------------- E. extra
def points_signal(mn, horizon, w):
    """Points version for a rolling horizon: e = dNQ - beta_pts dES (points), sigma by slot (W days)."""
    h = sgn.ROLLING_H[horizon]
    full_nq = mn.adj["nq"] * TICK
    full_es = mn.adj["es"] * TICK
    idx = sgn.J0 + np.arange(sgn.NJ)
    y = full_nq[:, idx] - full_nq[:, idx - h]
    x = full_es[:, idx] - full_es[:, idx - h]
    sums = sgn.slot_sums(x, y)
    s, nd = sgn.past_sums(sums)[w]
    beta = sgn.ols_beta(s.sum(axis=1))
    s_j = s[:, sgn.slot_of_j(), :]
    sigma = sgn.rms_resid(s_j, beta[:, None])
    sigma[nd < sgn.MIN_PAST_DAYS] = np.nan
    return (y - beta[:, None] * x) / sigma


def part_e(mn, disc_rows, betas30, cache):
    rows = []
    for horizon in ["R5", "R15", "R60"]:
        zs = {}
        for v in ["bg", "b1"]:
            zs[v] = sgn.build_signal(mn, horizon, v, W_DESC, betas30, cache)["z"]
        zs["points"] = points_signal(mn, horizon, W_DESC)
        # global sigma (all slots pooled) for comparison with the slot sigma
        sg = sgn.build_signal(mn, horizon, "bg", W_DESC, betas30, cache)
        sums = sgn.slot_sums(sg["x"], sg["y"])
        s, nd = sgn.past_sums(sums)[W_DESC]
        tot = s.sum(axis=1)
        sig_glob = sgn.rms_resid(tot, sg["beta"][:, 0])
        zs["bg_global_sigma"] = sg["e"] / sig_glob[:, None]
        base = zs["bg"][disc_rows]
        for v, zz in zs.items():
            a = zz[disc_rows]
            ok = np.isfinite(a) & np.isfinite(base)
            corr = float(np.corrcoef(a[ok], base[ok])[0, 1])
            ev_v = np.abs(a) > 2
            ev_b = np.abs(base) > 2
            jacc = float(np.sum(ev_v & ev_b) / max(np.sum(ev_v | ev_b), 1))
            row = {"horizon": horizon, "version": v, "corr_with_bg": corr, "share_minutes_|z|>2": float(np.mean(ev_v[ok])),
                   "overlap_|z|>2_with_bg": jacc}
            for hr, (a0, a1) in enumerate([(0, 90), (90, 150), (150, 360), (360, 450)]):
                row["share_|z|>2_" + ["preopen", "open", "midday", "afternoon"][hr]] = float(np.mean(ev_v[:, a0:a1][ok[:, a0:a1]]))
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    t0 = time.time()
    mn = sgn.Minutes()
    disc = np.asarray((mn.days >= _paths.DISCOVERY[0]) & (mn.days <= _paths.DISCOVERY[1]))
    disc_rows = np.flatnonzero(disc).astype(np.int64)
    L = full_log_levels(mn)
    betas30 = sgn.rolling_betas(mn)
    cache = {}
    a = part_a(mn, disc, L)
    a.to_csv(os.path.join(_paths.OUT, "desc_beta_corr.csv"), index=False, float_format="%.4f")
    print("A done", round(time.time() - t0), "s", flush=True)
    intraday, daily = part_b(mn, disc, L, betas30)
    intraday.to_csv(os.path.join(_paths.OUT, "desc_mean_reversion.csv"), index=False, float_format="%.5f")
    print("B done", round(time.time() - t0), "s", flush=True)
    central, who = part_cd(mn, disc_rows, betas30, cache)
    central.to_csv(os.path.join(_paths.OUT, "desc_central_table.csv"), index=False, float_format="%.4f")
    who.to_csv(os.path.join(_paths.OUT, "desc_who_converges.csv"), index=False, float_format="%.4f")
    print("C/D done", round(time.time() - t0), "s", flush=True)
    e = part_e(mn, disc_rows, betas30, cache)
    e.to_csv(os.path.join(_paths.OUT, "desc_versions.csv"), index=False, float_format="%.4f")
    summary = {"discovery_days": int(disc.sum()), "daily": daily,
               "beta30_bg_W60_median_discovery": float(np.nanmedian(betas30[W_DESC][0][disc])),
               "seconds": round(time.time() - t0)}
    with open(os.path.join(_paths.OUT, "desc_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
