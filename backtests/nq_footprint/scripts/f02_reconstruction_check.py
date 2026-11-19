"""
Step f02: choose the footprint reconstruction method on ES (pre-registration 'method_choice_rule').

Reference = ES_1R (1 tick range bars: bid volume at the low level, ask volume at the high level).
Candidates = ES_4R (4 tick range bars, like the NQ file) rebuilt with M1 (uniform), M2 (path), M3 (path + side).
Candles: RTH 2 min candles (09:30-16:00) of the DISCOVERY days where both files exist.

Criterion 1: share of candles with the rebuilt POC at 1 tick or less from the reference POC (rows of 1 tick).
Criterion 2 (if the best two are within 0.5 point of %): agreement on the base signal (long / short / none).
Outputs: results/reconstruction_check.csv, results/reconstruction_choice.json
"""
import json
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths
import footprint as fp

METHODS = {0: "M1_uniforme", 1: "M2_chemin", 2: "M3_chemin_sens"}


def load(path):
    t = pq.read_table(path)
    return {c: t.column(c).to_numpy() for c in t.column_names}


def trade_dates(ts):
    return np.unique(((ts[::50] + 6 * 3600 * fp.SEC) // (86400 * fp.SEC)) * (86400 * fp.SEC))


def candle_starts(days_ns):
    out = []
    for d in days_ns:
        t0 = d + (9 * 60 + 30) * fp.MIN
        out.append(t0 + np.arange(195) * 2 * fp.MIN)
    return np.concatenate(out)


def features(bars, starts, method):
    n = len(starts)
    base = np.zeros((n, 8))
    feat = np.zeros((n, 2 * fp.N_ROW_FEAT))
    mask = np.ones(n, dtype=np.bool_)
    fp.candle_block(bars["ts"], bars["o"], bars["h"], bars["l"], bars["c"], bars["bv"], bars["av"], starts, method,
                    mask, base, feat)
    return base, feat


def signal(base, feat, r_idx, v=70, frac=0.5):
    """+1 long, -1 short, 0 none (core signal with VA top / bottom vs L + frac (H - L))."""
    cols = fp.feature_columns()
    off = r_idx * fp.N_ROW_FEAT
    O = base[:, 1]
    H = base[:, 2]
    L = base[:, 3]
    C = base[:, 4]
    poc_lo = feat[:, off + cols.index("poc_lo")]
    poc_hi = feat[:, off + cols.index("poc_hi")]
    va_lo = feat[:, off + cols.index("va%d_lo" % v)]
    va_hi = feat[:, off + cols.index("va%d_hi" % v)]
    body_lo = np.minimum(O, C)
    body_hi = np.maximum(O, C)
    long_ = (poc_hi < body_lo) & (va_hi < L + frac * (H - L))
    short = (poc_lo > body_hi) & (va_lo > H - frac * (H - L))
    out = np.zeros(len(O), dtype=np.int64)
    out[long_] = 1
    out[short] = -1
    return out


def main():
    ref = load(_paths.ES_BARS["ES_1R"])
    cand = load(_paths.ES_BARS["ES_4R"])
    days = np.intersect1d(trade_dates(ref["ts"]), trade_dates(cand["ts"]))
    dd = pd.DatetimeIndex(days.astype("datetime64[ns]"))
    import config
    keep = (dd >= _paths.DISCOVERY[0]) & (dd <= _paths.DISCOVERY[1]) & (dd.dayofweek < 5)
    keep = keep & (~dd.isin(pd.to_datetime(config.NYSE_HOLIDAYS)))
    days = days[np.asarray(keep)]
    starts = candle_starts(days)
    print("days", len(days), "candles", len(starts), flush=True)
    base_r, feat_r = features(ref, starts, 3)
    ok = np.isfinite(base_r[:, 5]) & (base_r[:, 7] >= 5)
    cols = fp.feature_columns()
    rows = []
    sig_ref = {0: signal(base_r, feat_r, 0), 1: signal(base_r, feat_r, 1)}
    for m, name in METHODS.items():
        base_c, feat_c = features(cand, starts, m)
        okc = ok & np.isfinite(base_c[:, 5]) & np.isfinite(feat_c[:, 0]) & np.isfinite(feat_r[:, 0])
        for ri, r in enumerate(fp.ROW_SIZES):
            off = ri * fp.N_ROW_FEAT

            def col(f, name_):
                return f[okc, off + cols.index(name_)]
            d_poc = np.abs(col(feat_c, "poc_lo") - col(feat_r, "poc_lo"))
            lo_c = col(feat_c, "va70_lo")
            hi_c = col(feat_c, "va70_hi")
            lo_r = col(feat_r, "va70_lo")
            hi_r = col(feat_r, "va70_hi")
            inter = np.maximum(0, np.minimum(hi_c, hi_r) - np.maximum(lo_c, lo_r) + 1)
            union = np.maximum(hi_c, hi_r) - np.minimum(lo_c, lo_r) + 1
            s_c = signal(base_c, feat_c, ri)[okc]
            s_r = sig_ref[ri][okc]
            row = {"method": name, "row_ticks": r, "candles": int(okc.sum()),
                   "poc_exact": float(np.mean(d_poc == 0)), "poc_within_1tick": float(np.mean(d_poc <= 1)),
                   "poc_within_4ticks": float(np.mean(d_poc <= 4)), "poc_median_abs_err_ticks": float(np.median(d_poc)),
                   "va70_low_median_abs_err": float(np.median(np.abs(lo_c - lo_r))),
                   "va70_high_median_abs_err": float(np.median(np.abs(hi_c - hi_r))),
                   "va70_jaccard_mean": float(np.mean(inter / union)),
                   "signal_agreement": float(np.mean(s_c == s_r)),
                   "ref_signal_share": float(np.mean(s_r != 0)), "rebuilt_signal_share": float(np.mean(s_c != 0)),
                   "recall_of_ref_signals": float(np.mean(s_c[s_r != 0] == s_r[s_r != 0])),
                   "precision_of_rebuilt_signals": float(np.mean(s_r[s_c != 0] == s_c[s_c != 0])),
                   "corr_candle_delta": float(np.corrcoef(base_c[okc, 6], base_r[okc, 6])[0, 1]),
                   "corr_va70_delta": float(np.corrcoef(col(feat_c, "va70_delta"), col(feat_r, "va70_delta"))[0, 1]),
                   "corr_lw_delta": float(np.corrcoef(col(feat_c, "lw_delta"), col(feat_r, "lw_delta"))[0, 1])}
            for z in ["c_imb_buy3", "c_imb_sell3", "lw_imb_sell3", "uw_imb_buy3"]:
                a = col(feat_c, z)
                b = col(feat_r, z)
                row["corr_" + z] = float(np.corrcoef(a, b)[0, 1])
                row["mean_" + z + "_rebuilt"] = float(a.mean())
                row["mean_" + z + "_ref"] = float(b.mean())
            rows.append(row)
        print(name, "done", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "reconstruction_check.csv"), index=False, float_format="%.4f")
    r1 = res[res["row_ticks"] == 1].sort_values("poc_within_1tick", ascending=False).reset_index(drop=True)
    choice = r1.loc[0, "method"]
    rule = "criterion 1 (POC within 1 tick)"
    if r1.loc[0, "poc_within_1tick"] - r1.loc[1, "poc_within_1tick"] < 0.005:
        top2 = r1.head(2).sort_values("signal_agreement", ascending=False)
        choice = top2.iloc[0]["method"]
        rule = "criterion 2 (agreement on the signal), the first two within 0.5 point"
    with open(os.path.join(_paths.OUT, "reconstruction_choice.json"), "w") as fh:
        json.dump({"chosen_method": choice, "rule_used": rule, "days": int(len(days)),
                   "chosen_at": pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="seconds")}, fh, indent=1)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(res.T.round(3).to_string())
    print("CHOICE:", choice, "|", rule)


if __name__ == "__main__":
    main()
