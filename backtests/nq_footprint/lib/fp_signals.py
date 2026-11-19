"""
Signal configs of the footprint study (pre-registration 'signal' and 'families_cells') and their masks
over the candidate candles of f05.

A config = side x family x geometry (row size r, value area %, position limit, VA width) x window x filter.
Long rules are written below; short rules are the mirror (upper wick, delta signs reversed, H instead of L).
"""
import numpy as np
import pandas as pd

import footprint as fp

R_LIST = [1, 4]
V_LIST = [50, 60, 70, 80]
POS = {"mid": 0.5, "q33": 1.0 / 3.0, "q40": 0.4, "q60": 0.6, "body": None}
WIDTH = [np.inf, 0.25, 0.5, 1.0]
WINDOWS = {"pre": (8 * 60, 9 * 60 + 30), "open": (9 * 60 + 30, 11 * 60), "midday": (11 * 60, 14 * 60),
           "afternoon": (14 * 60, 15 * 60 + 50)}
FAMILIES = ["A_geometrie", "B_delta_bougie", "C_delta_va", "D_absorption_meche", "E_exhaustion", "F_imbalances",
            "G_volume", "H_forme"]


def filter_options(family):
    """List of (ftype, fa, fb, fc, label) for a filter family."""
    out = []
    if family in ["B_delta_bougie", "C_delta_va"]:
        for sens in ["absorption", "confirmation"]:
            for d in [0.0, 0.05, 0.10, 0.20]:
                out.append((sens, d, 0.0, 0.0, "%s d>=%.2f" % (sens, d)))
    elif family == "D_absorption_meche":
        for d in [0.0, 0.1, 0.2, 0.3]:
            for q in [0.1, 0.3]:
                out.append(("wick", d, q, 0.0, "wick delta <= -%.1f wick vol, wick >= %d%%" % (d, q * 100)))
    elif family == "E_exhaustion":
        for nrow in [1, 2]:
            for e in [0.01, 0.02, 0.05]:
                out.append(("exh", float(nrow), e, 0.0, "%d extreme row(s) <= %d%% of the volume" % (nrow, e * 100)))
    elif family == "F_imbalances":
        for sens in ["absorption", "confirmation"]:
            for zone in ["bougie", "va", "meche"]:
                for nmin in [1, 2, 3]:
                    for ratio in [3, 4]:
                        out.append((sens + "_" + zone, float(nmin), float(ratio), 0.0,
                                    "imb %s %s >= %d ratio %d" % (sens, zone, nmin, ratio)))
    elif family == "G_volume":
        for what in ["bougie", "va"]:
            for q in [1.0, 1.5, 2.0]:
                out.append(("vol_" + what, q, 0.0, 0.0, "volume %s >= %.1f x mean of 20" % (what, q)))
    elif family == "H_forme":
        for m in [0.5, 1.0, 1.5]:
            out.append(("range", m, 0.0, 0.0, "amplitude >= %.1f ATR" % m))
        for cp in [0.5, 0.75]:
            out.append(("close", cp, 0.0, 0.0, "close in the %d%% on the right side" % ((1 - cp) * 100)))
    return out


def config_table():
    rows = []
    for side in [1, -1]:
        for ri in range(2):
            for vi in range(4):
                for pos in POS:
                    for wi in range(4):
                        for win in WINDOWS:
                            rows.append((side, "A_geometrie", ri, vi, pos, wi, win, "none", 0.0, 0.0, 0.0, "none"))
        for fam in FAMILIES[1:]:
            for ri in range(2):
                for vi in [1, 2, 3]:
                    for pos in ["mid", "body"]:
                        for win in WINDOWS:
                            for (ft, fa, fb, fc, lab) in filter_options(fam):
                                rows.append((side, fam, ri, vi, pos, 0, win, ft, fa, fb, fc, lab))
    cols = ["side", "family", "ri", "vi", "pos", "wi", "window", "ftype", "fa", "fb", "fc", "filter"]
    t = pd.DataFrame(rows, columns=cols)
    t["r_ticks"] = [R_LIST[i] for i in t["ri"]]
    t["va_pct"] = [V_LIST[i] for i in t["vi"]]
    t["va_width_atr"] = [WIDTH[i] for i in t["wi"]]
    side_name = np.where(t["side"] == 1, "long", "short")
    t["cell"] = t["family"] + "|" + side_name
    t.index.name = "sig"
    return t


class CandFeatures:
    """Features of the candidate candles (arrays of length n_cand)."""

    def __init__(self, cd, cand):
        cols = fp.feature_columns()
        nf = fp.N_ROW_FEAT
        ff = int(cd["feat_first"])
        d = cand[:, 0]
        k = cand[:, 1]
        f = k - ff
        self.side = cand[:, 2]
        self.day = d
        b = cd["base"][d, k]
        self.O = b[:, 1]
        self.H = b[:, 2]
        self.L = b[:, 3]
        self.C = b[:, 4]
        self.vol = b[:, 5]
        self.delta = b[:, 6]
        self.atr = cd["atr"][d, k]
        self.volm = cd["volm"][d, k]
        self.close_min = 18 * 60 + (k + 1) * 2 - 24 * 60
        feat = cd["feat"][d, f].astype(np.float64)
        self.f = {}
        for ri in range(2):
            for name in cols:
                self.f[(ri, name)] = feat[:, ri * nf + cols.index(name)]
        self.va_mean = cd["va_mean"][d, f].astype(np.float64)        # (n, 2, 4)

    def g(self, ri, name):
        return self.f[(ri, name)]


def mask(cf, row):
    """Boolean mask of the candidates that are signals of one config (row of config_table)."""
    s = int(row["side"])
    ri = int(row["ri"])
    v = V_LIST[int(row["vi"])]
    lo_win, hi_win = WINDOWS[row["window"]]
    m = (cf.side == s) & (cf.close_min >= lo_win) & (cf.close_min < hi_win)
    body_lo = np.minimum(cf.O, cf.C)
    body_hi = np.maximum(cf.O, cf.C)
    rng = cf.H - cf.L
    va_lo = cf.g(ri, "va%d_lo" % v)
    va_hi = cf.g(ri, "va%d_hi" % v)
    with np.errstate(invalid="ignore"):
        if s > 0:
            m = m & (cf.g(ri, "poc_hi") < body_lo)
            frac = POS[row["pos"]]
            if frac is None:
                limit = body_lo
            else:
                limit = cf.L + frac * rng
            m = m & (va_hi < limit)
        else:
            m = m & (cf.g(ri, "poc_lo") > body_hi)
            frac = POS[row["pos"]]
            if frac is None:
                limit = body_hi
            else:
                limit = cf.H - frac * rng
            m = m & (va_lo > limit)
        w = WIDTH[int(row["wi"])]
        if np.isfinite(w):
            m = m & ((va_hi - va_lo + 1) <= w * cf.atr)
        ft = row["ftype"]
        fa = float(row["fa"])
        fb = float(row["fb"])
        if ft == "none":
            pass
        elif ft == "absorption" or ft == "confirmation":
            if row["family"] == "B_delta_bougie":
                dl = cf.delta
                vol = cf.vol
            else:
                dl = cf.g(ri, "va%d_delta" % v)
                vol = cf.g(ri, "va%d_vol" % v)
            against = -s * dl                       # > 0 when aggression is against the trade (absorption)
            if ft == "absorption":
                m = m & (against > 0) & (against >= fa * vol)
            else:
                m = m & (against < 0) & (-against >= fa * vol)
        elif ft == "wick":
            if s > 0:
                wd = cf.g(ri, "lw_delta")
                wv = cf.g(ri, "lw_vol")
            else:
                wd = cf.g(ri, "uw_delta")
                wv = cf.g(ri, "uw_vol")
            against = -s * wd
            m = m & (against > 0) & (against >= fa * wv) & (wv >= fb * cf.vol)
        elif ft == "exh":
            nrow = int(fa)
            if s > 0:
                ext = cf.g(ri, "ext_lo%d" % nrow)
            else:
                ext = cf.g(ri, "ext_hi%d" % nrow)
            m = m & (ext <= fb * cf.vol)
        elif ft.startswith("absorption_") or ft.startswith("confirmation_"):
            sens, zone = ft.split("_")
            ratio = int(fb)
            if (sens == "absorption" and s > 0) or (sens == "confirmation" and s < 0):
                kind = "sell"
            else:
                kind = "buy"
            if zone == "bougie":
                name = "c_imb_%s%d" % (kind, ratio)
            elif zone == "va":
                name = "va%d_imb_%s%d" % (v, kind, ratio)
            else:
                if s > 0:
                    name = "lw_imb_%s%d" % (kind, ratio)
                else:
                    name = "uw_imb_%s%d" % (kind, ratio)
            m = m & (cf.g(ri, name) >= fa)
        elif ft == "vol_bougie":
            m = m & (cf.vol >= fa * cf.volm)
        elif ft == "vol_va":
            m = m & (cf.g(ri, "va%d_vol" % v) >= fa * cf.va_mean[:, ri, int(row["vi"])])
        elif ft == "range":
            m = m & (rng >= fa * cf.atr)
        elif ft == "close":
            if s > 0:
                pos_c = (cf.C - cf.L) / np.maximum(rng, 1)
            else:
                pos_c = (cf.H - cf.C) / np.maximum(rng, 1)
            m = m & (pos_c >= fa)
        else:
            raise ValueError(ft)
    m = m & np.isfinite(cf.atr)
    return m
