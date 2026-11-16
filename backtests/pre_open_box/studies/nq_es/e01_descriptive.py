"""
Step e01: how NQ and ES move together around the New York open (DISCOVERY days only, no strategy).

1. Correlation of returns and lead-lag (1 s, 5 s, 60 s), per window: 09:00-09:30, 09:30-10:00, 10:00-15:55.
   lag k > 0 = NQ now vs ES k steps LATER (NQ leads if this is > 0).
2. Box breakouts (box 09:00-09:30): same side? who breaks first? does the other one follow?
3. Relative strength at 09:30 (z of 09:00-09:30) and what comes next.
Outputs: results/nq_es/desc_leadlag.csv, desc_breakouts.csv, desc_strength.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import core

SEC_NS = 1_000_000_000
WINDOWS = [("09:00-09:30", 540 * 60, 570 * 60), ("09:30-10:00", 570 * 60, 600 * 60), ("10:00-15:55", 600 * 60, 955 * 60)]
LAGS = [-5, -3, -2, -1, 0, 1, 2, 3, 5]


def price_grid(mk, days, step_s, start_s, end_s):
    """Last close at or before each grid time, shape (n_days, n_points), log prices."""
    offsets = np.arange(start_s, end_s + 1, step_s, dtype=np.int64) * SEC_NS
    out = np.empty((len(days), len(offsets)))
    for j, d in enumerate(days.values.astype("datetime64[ns]").astype(np.int64)):
        i = np.searchsorted(mk.arr.ts, d + offsets, side="right") - 1
        out[j] = np.log(mk.arr.c[np.maximum(i, 0)].astype(np.float64))
    return out


def lagged_corr(a, b, lag):
    """corr(a[t], b[t + lag]) inside each day (rows = days)."""
    if lag > 0:
        x = a[:, :-lag]
        y = b[:, lag:]
    elif lag < 0:
        x = a[:, -lag:]
        y = b[:, :lag]
    else:
        x = a
        y = b
    x = x.ravel()
    y = y.ravel()
    ok = np.isfinite(x) & np.isfinite(y)
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def leadlag(markets, days):
    rows = []
    for step in [1, 5, 60]:
        for name, a, b in WINDOWS:
            nq = np.diff(price_grid(markets["NQ"], days, step, a, b), axis=1)
            es = np.diff(price_grid(markets["ES"], days, step, a, b), axis=1)
            row = {"step_s": step, "window": name}
            for lag in LAGS:
                row["lag " + str(lag)] = lagged_corr(nq, es, lag)
            rows.append(row)
            print(row, flush=True)
    return pd.DataFrame(rows)


def breakouts(markets):
    rows = []
    for tf in core.TFS:
        bn = markets["NQ"].br[tf]
        be = markets["ES"].br[tf]
        dn = bn["direction"]
        de = be["direction"]
        en = bn["signal_end"]
        ee = be["signal_end"]
        both = (dn != 0) & (de != 0)
        same = both & (dn == de)
        nq_first = (dn != 0) & ((de == 0) | (en < ee))
        es_first = (de != 0) & ((dn == 0) | (ee < en))
        together = both & (en == ee)
        follow_after_nq = nq_first & (de == dn)
        follow_after_es = es_first & (dn == de)
        gap_min = np.abs(en - ee)[both] / 60e9
        rows.append({"candle_min": tf, "days": len(dn), "both break": int(both.sum()),
                     "same side (share of both)": same.sum() / max(both.sum(), 1),
                     "NQ first": int(nq_first.sum()), "ES first": int(es_first.sum()), "same candle": int(together.sum()),
                     "ES follows NQ same side (share)": follow_after_nq.sum() / max(nq_first.sum(), 1),
                     "NQ follows ES same side (share)": follow_after_es.sum() / max(es_first.sum(), 1),
                     "median gap between breakouts (min)": float(np.median(gap_min)) if len(gap_min) else np.nan})
    return pd.DataFrame(rows)


def strength(markets, feats, days):
    """Does the relative strength at 09:30 say something about the next returns? (correlations, discovery)."""
    nq = markets["NQ"]
    es = markets["ES"]
    rel = feats[("NQ", "pre")] - feats[("ES", "pre")]
    rows = []
    for label, minutes in [("09:30 -> 10:00", 30), ("09:30 -> 10:30", 60), ("09:30 -> 15:55", 385)]:
        t_end = nq.open_ns + minutes * 60 * SEC_NS
        r_nq = np.log(nq.close_before(t_end) / nq.close_before(nq.open_ns))
        r_es = np.log(es.close_before(t_end) / es.close_before(es.open_ns))
        beta = np.nanmedian(r_nq / np.where(np.abs(r_es) > 1e-5, r_es, np.nan))
        spread = r_nq - beta * r_es
        for target_name, y in [("NQ return", r_nq), ("ES return", r_es), ("NQ - beta x ES", spread)]:
            ok = np.isfinite(rel) & np.isfinite(y)
            c = float(np.corrcoef(rel[ok], y[ok])[0, 1])
            n = int(ok.sum())
            rows.append({"horizon": label, "what": target_name, "corr (signal, next return)": c,
                         "t (approx)": c * np.sqrt(max(n - 2, 1)) / np.sqrt(max(1 - c * c, 1e-12)), "days": n})
    for key in ["NQ", "ES"]:
        other = core.OTHER[key]
        mk_o = markets[other]
        z_first = feats[(key, "first", 5)]
        t0 = mk_o.open_ns + 5 * 60 * SEC_NS
        for label, minutes in [("09:35 -> 10:05", 30), ("09:35 -> 15:55", 380)]:
            r_o = np.log(mk_o.close_before(t0 + minutes * 60 * SEC_NS) / mk_o.close_before(t0))
            ok = np.isfinite(z_first) & np.isfinite(r_o)
            c = float(np.corrcoef(z_first[ok], r_o[ok])[0, 1])
            n = int(ok.sum())
            rows.append({"horizon": label, "what": other + " return after the first 5 min of " + key,
                         "corr (signal, next return)": c,
                         "t (approx)": c * np.sqrt(max(n - 2, 1)) / np.sqrt(max(1 - c * c, 1e-12)), "days": n})
    return pd.DataFrame(rows)


def main():
    markets, days = core.build_markets(_paths.DISCOVERY[0], _paths.DISCOVERY[1])
    feats = core.features(markets)
    pd.set_option("display.width", 250)
    br = breakouts(markets)
    br.to_csv(os.path.join(_paths.OUT, "desc_breakouts.csv"), index=False, float_format="%.4f")
    print(br.round(3).to_string(index=False))
    st = strength(markets, feats, days)
    st.to_csv(os.path.join(_paths.OUT, "desc_strength.csv"), index=False, float_format="%.4f")
    print(st.round(3).to_string(index=False))
    ll = leadlag(markets, days)
    ll.to_csv(os.path.join(_paths.OUT, "desc_leadlag.csv"), index=False, float_format="%.4f")
    print(ll.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
