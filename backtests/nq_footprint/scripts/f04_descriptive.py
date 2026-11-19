"""
Step f04: descriptive part, DISCOVERY days only (pre-registration 'descriptive_discovery_only').

    - how often the signal fires (by side, window, geometry)
    - mean move after the signal (close of the signal candle -> close N candles later, in NQ points, in the trade
      direction), compared with ALL candles of the same window (the drift)
    - separate looks at absorption (aggression against the trade: candle delta, wick delta, imbalances in the
      wick) and exhaustion (little volume on the extreme rows)
Costs of a round trip with time exits on MNQ: 2 ticks of slippage + 0.75 point of commission = 1.25 point.

Outputs: results/desc_signal_frequency.csv, results/desc_forward_moves.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import fp_signals as sg
from f05_outcomes import load_candles, candidates

N_LIST = [1, 2, 3, 5, 10, 15, 30]
COST_TIME_EXIT = 1.25


def forward_moves(cd, day_rows):
    """fwd[d, k, N] = C[k + N] - C[k] in points (NaN after the flat)."""
    base = cd["base"]
    C = base[:, :, 4]
    n_c = C.shape[1]
    out = np.full((len(cd["days_ns"]), n_c, len(N_LIST)), np.nan)
    for d in day_rows:
        flat_k = int((int(cd["flat_min"][d]) + 6 * 60) // 2) - 1      # last candle closing at or before the flat
        for ni, n in enumerate(N_LIST):
            for k in range(n_c):
                kk = k + n
                if kk > flat_k:
                    kk = flat_k
                if kk <= k:
                    continue
                out[d, k, ni] = (C[d, kk] - C[d, k]) * 0.25
    return out


def summarize(label, side, x):
    row = {"group": label, "side": side, "signals": int(np.sum(np.isfinite(x[:, 0])))}
    for ni, n in enumerate(N_LIST):
        v = x[:, ni]
        v = v[np.isfinite(v)]
        if len(v) > 1:
            row["N%d_mean_pts" % n] = float(v.mean())
            row["N%d_t" % n] = float(v.mean() / v.std(ddof=1) * np.sqrt(len(v)))
    return row


def main():
    cd = load_candles()
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    day_rows = np.flatnonzero(np.asarray((days >= _paths.DISCOVERY[0]) & (days <= _paths.DISCOVERY[1])))
    cand = candidates(cd, day_rows)
    cf = sg.CandFeatures(cd, cand)
    fwd = forward_moves(cd, day_rows)
    table = sg.config_table()
    rows_freq = []
    rows_fwd = []
    # all candles of each window (drift)
    ff = int(cd["feat_first"])
    for win, (a, b) in sg.WINDOWS.items():
        ks = [k for k in range(cd["base"].shape[1]) if a <= 18 * 60 + (k + 1) * 2 - 24 * 60 < b]
        x = fwd[day_rows][:, ks, :].reshape(-1, len(N_LIST))
        rows_fwd.append(summarize("all candles " + win + " (drift)", "long", x))
    cand_fwd = fwd[cand[:, 0], cand[:, 1], :] * cand[:, 2][:, None]
    # user's base signal, by window, and geometry variants
    for side in [1, -1]:
        sname = "long"
        if side < 0:
            sname = "short"
        for win in sg.WINDOWS:
            for ri in range(2):
                for vi in range(4):
                    for pos in sg.POS:
                        row = table[(table["family"] == "A_geometrie") & (table["side"] == side) & (table["ri"] == ri)
                                    & (table["vi"] == vi) & (table["pos"] == pos) & (table["wi"] == 0)
                                    & (table["window"] == win)].iloc[0]
                        m = sg.mask(cf, row)
                        rows_freq.append({"side": sname, "window": win, "r_ticks": sg.R_LIST[ri],
                                          "va_pct": sg.V_LIST[vi], "pos": pos, "signals": int(m.sum()),
                                          "per_day": float(m.sum() / len(day_rows))})
        base_rows = table[(table["family"] == "A_geometrie") & (table["side"] == side) & (table["ri"] == 0)
                          & (table["vi"] == 2) & (table["pos"] == "mid") & (table["wi"] == 0)]
        m_base = np.zeros(len(cand), dtype=bool)
        for _, row in base_rows.iterrows():
            m_base = m_base | sg.mask(cf, row)
        rows_fwd.append(summarize("base signal (1 tick, VA 70 %, below the middle), all windows", sname,
                                  cand_fwd[m_base]))
        poc_only = (cf.side == side)
        rows_fwd.append(summarize("POC in the wick only (all candidates)", sname, cand_fwd[poc_only]))
        # absorption / exhaustion splits inside the base signal
        s = side
        against = -s * cf.delta
        if s > 0:
            wd = cf.g(0, "lw_delta")
            wv = cf.g(0, "lw_vol")
            imb_abs = cf.g(0, "lw_imb_sell3")
            ext1 = cf.g(0, "ext_lo1")
        else:
            wd = cf.g(0, "uw_delta")
            wv = cf.g(0, "uw_vol")
            imb_abs = cf.g(0, "uw_imb_buy3")
            ext1 = cf.g(0, "ext_hi1")
        groups = {
            "absorption: candle delta against the trade": against > 0,
            "confirmation: candle delta in the trade direction": against < 0,
            "strong absorption: wick delta <= -20 % of the wick, wick >= 10 %": (-s * wd >= 0.2 * wv) & (wv >= 0.1 * cf.vol),
            "absorption: >= 1 imbalance against the trade in the wick": imb_abs >= 1,
            "exhaustion: extreme row <= 2 % of the volume": ext1 <= 0.02 * cf.vol,
            "no exhaustion: extreme row > 5 % of the volume": ext1 > 0.05 * cf.vol,
        }
        for lab, g in groups.items():
            rows_fwd.append(summarize(lab + " (inside the base signal)", sname, cand_fwd[m_base & g]))
    freq = pd.DataFrame(rows_freq)
    fwdt = pd.DataFrame(rows_fwd)
    freq.to_csv(os.path.join(_paths.OUT, "desc_signal_frequency.csv"), index=False, float_format="%.4f")
    fwdt.to_csv(os.path.join(_paths.OUT, "desc_forward_moves.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    pd.set_option("display.max_colwidth", 80)
    print(freq.groupby(["side", "r_ticks", "va_pct", "pos"])["per_day"].sum().unstack().round(2).to_string())
    cols = ["group", "side", "signals"] + ["N%d_mean_pts" % n for n in N_LIST] + ["N1_t", "N5_t", "N30_t"]
    print(fwdt[cols].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
