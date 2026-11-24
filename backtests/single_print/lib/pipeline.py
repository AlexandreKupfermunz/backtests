"""
Main steps:
    build_single_prints : TPO profile of each session -> table of SPs
    build_levels        : levels (real + placebo)
    run_events          : pass on the data -> fills, path table, trailing
"""
import numpy as np
import pandas as pd

from . import engine
from . import exits
from .sessions import add_session_columns, bracket_index, session_end_utc
from .tpo import LEVEL_NAMES, single_prints_of_session


# ----------------------------------------------------------------------
# 1. Sessions, ATR
# ----------------------------------------------------------------------
def prepare(bars, cfg):
    bars = add_session_columns(bars, cfg.PROFILE_MODE)
    bars["t"] = (bars["ts"].astype("int64") // 1_000_000_000).astype(np.int64)
    sessions = sorted(bars["session"].unique())
    return bars, sessions


def session_table(bars, sessions):
    g = bars.groupby("session")
    st = pd.DataFrame({
        "high": g["h"].max(),
        "low": g["l"].min(),
        "close": g["c"].last(),
        "n_bars": g["c"].size(),
    }).reindex(sessions)
    prev_close = st["close"].shift(1)
    tr = np.maximum(st["high"] - st["low"],
                    np.maximum((st["high"] - prev_close).abs(), (st["low"] - prev_close).abs()))
    tr = tr.fillna(st["high"] - st["low"])
    # daily ATR known BEFORE the session: mean of the 14 previous sessions
    st["atrd_ticks"] = tr.rolling(14, min_periods=5).mean().shift(1)
    st["idx"] = np.arange(len(st))
    return st


def atr5_series(bars):
    """ATR(14) on 5 minute candles. Returns (candle end in s UTC, ATR in ticks)."""
    df = bars[["ts", "h", "l", "c"]].set_index("ts")
    five = pd.DataFrame({
        "h": df["h"].resample("5min").max(),
        "l": df["l"].resample("5min").min(),
        "c": df["c"].resample("5min").last(),
    }).dropna()
    prev_c = five["c"].shift(1)
    tr = np.maximum(five["h"] - five["l"],
                    np.maximum((five["h"] - prev_c).abs(), (five["l"] - prev_c).abs()))
    atr = tr.rolling(14, min_periods=5).mean()
    end_sec = (five.index.astype("int64") // 1_000_000_000).to_numpy() + 300
    return end_sec.astype(np.int64), atr.to_numpy()


def atr5_at(times, end_sec, atr):
    """ATR of the last 5 min candle finished before 'times'."""
    i = np.searchsorted(end_sec, times, side="right") - 1
    out = np.full(len(times), np.nan)
    ok = i >= 0
    out[ok] = atr[i[ok]]
    return out


# ----------------------------------------------------------------------
# 2. Single prints
# ----------------------------------------------------------------------
def build_single_prints(bars, sessions, st, cfg):
    # read the columns only once as numpy (no copy of the DataFrame)
    lo_all = bars["l"].to_numpy()
    hi_all = bars["h"].to_numpy()
    o_all = bars["o"].to_numpy()
    c_all = bars["c"].to_numpy()
    vol_all = bars["vol"].to_numpy()
    bid_all = bars["bid_vol"].to_numpy()
    ask_all = bars["ask_vol"].to_numpy()
    sec_all = bars["sec_ny"].to_numpy()
    prof_all = bars["in_profile"].to_numpy()
    groups = bars.groupby("session", sort=True).indices

    rows = []
    for sess in sessions:
        idx = groups[sess]
        idx = idx[prof_all[idx]]
        if len(idx) == 0:
            continue
        s_idx = int(st.loc[sess, "idx"])
        br = bracket_index(sec_all[idx], cfg.PROFILE_MODE, cfg.BRACKET_MINUTES)
        lo = lo_all[idx]
        hi = hi_all[idx]
        o = o_all[idx]
        c = c_all[idx]
        vol = vol_all[idx].astype(float)
        delta = ask_all[idx].astype(float) - bid_all[idx].astype(float)
        sps = single_prints_of_session(lo, hi, o, c, vol, delta, br,
                                       cfg.ROW_TICKS, cfg.MIN_SP_TICKS, cfg.INCLUDE_TAILS)
        n_in_session = len(sps)
        for sp in sps:
            sp["session"] = sess
            sp["created_idx"] = s_idx
            sp["n_sp_session"] = n_in_session
            sp["session_close"] = int(c[-1])
            rows.append(sp)
    sp = pd.DataFrame(rows)
    if len(sp) == 0:
        return sp
    sp.insert(0, "sp_id", np.arange(len(sp)))
    # where the session closed compared with the SP (above = +1)
    pos = np.zeros(len(sp), dtype=np.int8)
    pos[sp["session_close"] > sp["zone_hi"]] = 1
    pos[sp["session_close"] < sp["zone_lo"]] = -1
    sp["close_side"] = pos
    sp["atrd_ticks"] = st["atrd_ticks"].to_numpy()[sp["created_idx"].to_numpy()]
    return sp


def build_levels(sp, cfg):
    """One row per level. The placebos are shifted copies of the real SPs."""
    rng = np.random.default_rng(cfg.RANDOM_SEED)
    rows = []
    copies = [(0, 0)]
    for c in range(1, cfg.PLACEBO_COPIES + 1):
        copies.append((c, None))
    for rec in sp.itertuples(index=False):
        for (copy_id, _) in copies:
            if copy_id == 0:
                shift = 0
            else:
                mag = int(rng.integers(cfg.PLACEBO_MIN_SHIFT_TICKS, cfg.PLACEBO_MAX_SHIFT_TICKS + 1))
                if rng.random() < 0.5:
                    shift = -mag
                else:
                    shift = mag
            for name in LEVEL_NAMES:
                price = getattr(rec, name)
                if price < 0:
                    continue        # no IMB level for this SP
                rows.append({
                    "sp_id": rec.sp_id,
                    "copy": copy_id,
                    "level": name,
                    "price": int(price) + shift,
                    "zone_lo": int(rec.zone_lo) + shift,
                    "zone_hi": int(rec.zone_hi) + shift,
                    "created_idx": int(rec.created_idx),
                })
    lv = pd.DataFrame(rows)
    lv.insert(0, "gid", np.arange(len(lv)))
    lv["is_placebo"] = lv["copy"] > 0
    return lv


# ----------------------------------------------------------------------
# 3. Passage principal
# ----------------------------------------------------------------------
def run_events(bars, sessions, st, lv, cfg, progress=True):
    n_lv = len(lv)
    state = np.zeros(n_lv, dtype=np.int8)
    touched = np.zeros(n_lv, dtype=np.int8)
    n_fill = np.zeros(n_lv, dtype=np.int32)
    n_miss = np.zeros(n_lv, dtype=np.int32)
    seen_lo = np.zeros(n_lv, dtype=np.int8)
    seen_hi = np.zeros(n_lv, dtype=np.int8)

    lv_price = lv["price"].to_numpy().astype(np.int32)
    lv_zlo = lv["zone_lo"].to_numpy().astype(np.int32)
    lv_zhi = lv["zone_hi"].to_numpy().astype(np.int32)
    lv_created = lv["created_idx"].to_numpy()

    thresholds = exits.make_thresholds(cfg.PATH_MAX_TICKS)
    horizons = list(cfg.TIME_HORIZONS_MIN)
    five_end, five_atr = atr5_series(bars)

    # levels sorted by creation date to find the active ones fast
    order_created = np.argsort(lv_created, kind="stable")
    created_sorted = lv_created[order_created]

    ev_parts = []
    pt_parts = {"first_fav": [], "first_adv": [], "h_gain": [], "h_off": [],
                "end_gain": [], "end_off": [], "mfe": [], "mae": [], "trail": []}

    grouped = bars.groupby("session", sort=True)
    n_sess = len(sessions)
    for s_idx, sess in enumerate(sessions):
        if progress and s_idx % 50 == 0:
            print("  session %d / %d" % (s_idx, n_sess), flush=True)
        b = grouped.get_group(sess)
        p, wt = engine.make_waypoints(b["o"].to_numpy(), b["h"].to_numpy(),
                                      b["l"].to_numpy(), b["c"].to_numpy(),
                                      b["t"].to_numpy())
        if len(p) < 2:
            continue

        # active levels: created before this session, not too old
        lo_c = np.searchsorted(created_sorted, s_idx - cfg.MAX_AGE_SESSIONS, side="left")
        hi_c = np.searchsorted(created_sorted, s_idx, side="left")
        act = order_created[lo_c:hi_c]
        if len(act) > 0:
            act = act[np.argsort(lv_price[act], kind="stable")]

            end_sec = session_end_utc(sess)
            flat_sec = end_sec - cfg.FLAT_BEFORE_END_MIN * 60

            a_state = state[act].copy()
            a_touched = touched[act].copy()
            a_fill = n_fill[act].copy()
            a_miss = n_miss[act].copy()
            res = engine.detect_fills(p, wt, lv_price[act], a_state, a_touched, a_fill, a_miss,
                                      seen_lo[act].copy(), seen_hi[act].copy(), lv_zlo[act], lv_zhi[act],
                                      cfg.FILL_THROUGH_TICKS, cfg.REARM_TICKS, flat_sec, 200_000,
                                      cfg.MAX_FILLS_PER_SESSION)
            state[act] = a_state
            touched[act] = a_touched
            n_fill[act] = a_fill
            n_miss[act] = a_miss
            e_lvl, e_wp, e_side, e_fill_no, e_miss_no, e_trav, e_start = res

            if len(e_wp) > 0:
                gid = act[e_lvl]
                entry = lv_price[gid]
                t_entry = wt[e_wp + 1]
                end_wp_one = np.searchsorted(wt, flat_sec, side="left") - 1
                end_wp = np.full(len(e_wp), end_wp_one, dtype=np.int64)
                hor = np.empty((len(e_wp), len(horizons)), dtype=np.int64)
                for hh, m in enumerate(horizons):
                    w = np.searchsorted(wt, t_entry + m * 60, side="right") - 1
                    hor[:, hh] = np.minimum(w, end_wp)
                pt = engine.path_table(p, wt, e_wp.astype(np.int64), e_start, entry, e_side,
                                       thresholds, end_wp, hor)
                atr5 = atr5_at(t_entry, five_end, five_atr)
                size = (lv_zhi[gid] - lv_zlo[gid]).astype(float)
                atr5_fill = np.where(np.isfinite(atr5), atr5, np.nanmedian(five_atr))
                sl0, actv, trail, tp = exits.trailing_param_arrays(size, atr5_fill)
                tr = engine.trailing_sim(p, e_wp.astype(np.int64), e_start, entry, e_side, end_wp,
                                         sl0, actv, trail, tp, cfg.STOP_SLIPPAGE_TICKS)

                ev_parts.append(pd.DataFrame({
                    "gid": gid,
                    "session": sess,
                    "s_idx": s_idx,
                    "t_entry": t_entry,
                    "side": e_side,
                    "entry": entry,
                    "fill_no": e_fill_no,
                    "miss_no": e_miss_no,
                    "traversed": e_trav,
                    "atr5_ticks": atr5,
                }))
                names = ["first_fav", "first_adv", "h_gain", "h_off", "end_gain", "end_off", "mfe", "mae"]
                for name, arr in zip(names, pt):
                    pt_parts[name].append(arr)
                pt_parts["trail"].append(tr)

        # end of session: was the zone reached from below / from above?
        s_lo = int(p.min())
        s_hi = int(p.max())
        alive = order_created[np.searchsorted(created_sorted, s_idx - cfg.MAX_AGE_SESSIONS, side="left"):
                              np.searchsorted(created_sorted, s_idx, side="left")]
        seen_lo[alive[s_lo <= lv_zlo[alive]]] = 1
        seen_hi[alive[s_hi >= lv_zhi[alive]]] = 1

    if len(ev_parts) == 0:
        return pd.DataFrame(), None
    ev = pd.concat(ev_parts, ignore_index=True)
    paths = {}
    for name, parts in pt_parts.items():
        paths[name] = np.concatenate(parts, axis=0)
    paths["thresholds"] = thresholds
    paths["horizons"] = horizons
    return ev, paths


def enrich_events(ev, lv, sp, st, split):
    """Adds to each fill the info of its SP and of the level."""
    ev = ev.merge(lv[["gid", "sp_id", "copy", "is_placebo", "level", "zone_lo", "zone_hi"]], on="gid", how="left")
    cols = ["sp_id", "direction", "size_ticks", "created_idx", "bracket", "close_side",
            "HIGH", "LOW", "MID", "POC", "IMB", "n_sp_session"]
    ev = ev.merge(sp[cols], on="sp_id", how="left")
    ev["age"] = ev["s_idx"] - ev["created_idx"]
    ev["atrd_ticks"] = st["atrd_ticks"].to_numpy()[ev["s_idx"].to_numpy()]
    ev["size_ticks"] = ev["zone_hi"] - ev["zone_lo"]
    # price comes from above (long) or from below (short)
    approach = np.where(ev["side"] == 1, "from_above", "from_below")
    ev["approach"] = approach
    # POC above the middle? (+1 / 0 / -1)
    ev["poc_vs_mid"] = np.sign(ev["POC"] - ev["MID"]).astype(int)
    ev["split"] = ev["session"].map(split)
    ts_ny = pd.to_datetime(ev["t_entry"], unit="s", utc=True).dt.tz_convert("America/New_York")
    ev["hour_ny"] = ts_ny.dt.hour
    return ev
