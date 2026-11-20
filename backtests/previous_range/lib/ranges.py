"""
Opening ranges, reference ranges and trade events (pre-registration 'signals').

Instance = one open of one session on one local day, with complete data.
Opening range OR(L) = high / low of the bars STARTING in [open, open + L), L = 15, 30 or 60 min.
Reference range ("the range of the old open"), same L:
    same : the same session, previous instance (yesterday's NY open for today's NY open)
    prev : the instance just before in time (NY <- Europe the same day, Europe <- Asia, Asia <- NY the day before)
D = mean range of the 20 previous Globex days (18:00 -> 17:00 New York), in ticks: the scale of the asset.

Entry modes (decision time Td, decision price Pd):
    open  : Td = open,      Pd = last price before the open
    after : Td = open + L,  Pd = last price before Td (the current opening range is finished)
    break : the current OR(L) is entirely above (below) the reference range ; Td = first break of its low (high)
            after open + L and before the last signal time ; Pd = break level
Trade toward the reference range: short if Pd is above it, long if below. No trade if Pd is inside.
Entry: first bar starting at Td + 1 s (break: the bar after the breaking bar), at its open +/- slippage.
"""
import numpy as np
import pandas as pd

from sessions import MIN, SEC, SESSION_ORDER, SESSIONS, session_times

L_LIST = [15, 30, 60]
REFS = ["same", "prev"]
MODES = ["open", "after", "break"]
DAY = 86400 * SEC
MAX_GAP_MIN = 60
D_DAYS = 20
MAX_REF_AGE_DAYS = 5


def trade_date(ns):
    return (np.asarray(ns, dtype=np.int64) + 6 * 3600 * SEC) // DAY * DAY


def daily_scale(ts, h, l):
    """D per Globex trade date (int ns): mean (high - low) of the D_DAYS previous trade dates."""
    td = trade_date(ts)
    starts = np.flatnonzero(np.concatenate([[True], td[1:] != td[:-1]]))
    hi = np.maximum.reduceat(h, starts)
    lo = np.minimum.reduceat(l, starts)
    dates = td[starts]
    rng = (hi - lo).astype(np.float64)
    prev_mean = pd.Series(rng).shift(1).rolling(D_DAYS, min_periods=D_DAYS).mean().values
    return dict(zip(dates.tolist(), prev_mean.tolist()))


def build_instances(ts, h, l, c):
    first_day = pd.Timestamp(int(ts[0])).normalize() + pd.Timedelta(days=1)
    last_day = pd.Timestamp(int(ts[-1])).normalize() - pd.Timedelta(days=1)
    scale = daily_scale(ts, h, l)
    rows = []
    for key in SESSION_ORDER:
        st = session_times(SESSIONS[key], first_day, last_day)
        for _, r in st.iterrows():
            op = int(r["open_ns"])
            fl = int(r["flat_ns"])
            i0 = int(np.searchsorted(ts, op - 30 * MIN))
            i1 = int(np.searchsorted(ts, fl, side="right"))
            seg = ts[i0:i1]
            if len(seg) < 10:
                continue
            if seg[0] >= op or seg[-1] < fl - MAX_GAP_MIN * MIN:
                continue
            if np.max(np.diff(seg)) > MAX_GAP_MIN * MIN:
                continue
            row = {"session": key, "local_date": r["local_date"], "open_ns": op, "last_ns": int(r["last_ns"]),
                   "flat_ns": fl, "early": bool(r["early"]), "trade_date_ns": int(trade_date(op))}
            row["D"] = scale.get(row["trade_date_ns"], np.nan)
            for L in L_LIST:
                a = int(np.searchsorted(ts, op))
                b = int(np.searchsorted(ts, op + L * MIN))
                if b > a:
                    row["or%d_hi" % L] = int(h[a:b].max())
                    row["or%d_lo" % L] = int(l[a:b].min())
                else:
                    row["or%d_hi" % L] = np.nan
                    row["or%d_lo" % L] = np.nan
            rows.append(row)
    inst = pd.DataFrame(rows).sort_values("open_ns").reset_index(drop=True)
    inst["trade_date"] = pd.to_datetime(inst["trade_date_ns"]).dt.strftime("%Y-%m-%d")
    # reference instances
    inst["ref_prev"] = np.arange(len(inst)) - 1
    ref_same = np.full(len(inst), -1)
    last_of = {}
    for i in range(len(inst)):
        s = inst.loc[i, "session"]
        if s in last_of:
            ref_same[i] = last_of[s]
        last_of[s] = i
    inst["ref_same"] = ref_same
    for col in ["ref_prev", "ref_same"]:
        j = inst[col].values
        ok = j >= 0
        age = np.full(len(inst), np.inf)
        age[ok] = (inst["open_ns"].values[ok] - inst["open_ns"].values[j[ok]]) / DAY
        inst.loc[~(age <= MAX_REF_AGE_DAYS), col] = -1
    return inst


def build_events(inst, ts, o, h, l, c):
    """One line per (instance, L, reference, mode) with a trade toward the reference range."""
    rows = []
    for i in range(len(inst)):
        r = inst.iloc[i]
        D = r["D"]
        if not np.isfinite(D) or D <= 0:
            continue
        op = int(r["open_ns"])
        last = int(r["last_ns"])
        flat_idx = int(np.searchsorted(ts, int(r["flat_ns"]) + SEC))
        if flat_idx >= len(ts):
            continue
        for L in L_LIST:
            cur_hi = r["or%d_hi" % L]
            cur_lo = r["or%d_lo" % L]
            for ref in REFS:
                j = int(r["ref_" + ref])
                if j < 0:
                    continue
                ref_hi = inst.iloc[j]["or%d_hi" % L]
                ref_lo = inst.iloc[j]["or%d_lo" % L]
                if not (np.isfinite(ref_hi) and np.isfinite(ref_lo)):
                    continue
                ref_hi = int(ref_hi)
                ref_lo = int(ref_lo)
                for mode in MODES:
                    side = 0
                    td = 0
                    pd_ = 0
                    e = -1
                    if mode == "open" or mode == "after":
                        if mode == "open":
                            td = op
                        else:
                            td = op + L * MIN
                        k = int(np.searchsorted(ts, td)) - 1
                        if k < 0:
                            continue
                        pd_ = int(c[k])
                        if pd_ > ref_hi:
                            side = -1
                        elif pd_ < ref_lo:
                            side = 1
                        else:
                            continue
                        e = int(np.searchsorted(ts, td + SEC))
                    else:
                        if not (np.isfinite(cur_hi) and np.isfinite(cur_lo)):
                            continue
                        a = int(np.searchsorted(ts, op + L * MIN))
                        b = int(np.searchsorted(ts, last))
                        if b <= a:
                            continue
                        if cur_lo > ref_hi:
                            side = -1
                            hit = np.flatnonzero(l[a:b] <= int(cur_lo) - 1)
                            pd_ = int(cur_lo) - 1
                        elif cur_hi < ref_lo:
                            side = 1
                            hit = np.flatnonzero(h[a:b] >= int(cur_hi) + 1)
                            pd_ = int(cur_hi) + 1
                        else:
                            continue
                        if len(hit) == 0:
                            continue
                        e = a + int(hit[0]) + 1
                        td = int(ts[a + int(hit[0])])
                    if e >= flat_idx or ts[e] >= last:
                        continue
                    if side < 0:
                        dist0 = pd_ - ref_hi
                    else:
                        dist0 = ref_lo - pd_
                    if dist0 < 1:
                        continue
                    t_entry = int(ts[e])
                    end60 = min(int(np.searchsorted(ts, t_entry + 60 * MIN)), flat_idx)
                    end120 = min(int(np.searchsorted(ts, t_entry + 120 * MIN)), flat_idx)
                    struct = -1.0
                    if mode != "open" and np.isfinite(cur_hi):
                        if side < 0:
                            struct = float(cur_hi + 1)
                        else:
                            struct = float(cur_lo - 1)
                    rows.append((i, r["session"], r["local_date"], r["trade_date"], L, ref, mode, side, td, e,
                                 int(o[e]), ref_hi, ref_lo, struct, D, dist0, flat_idx, end60, end120))
    cols = ["inst", "session", "local_date", "trade_date", "L", "ref", "mode", "side", "td_ns", "e", "E0", "ref_hi",
            "ref_lo", "struct_px", "D", "dist0", "flat_idx", "end60", "end120"]
    return pd.DataFrame(rows, columns=cols)
