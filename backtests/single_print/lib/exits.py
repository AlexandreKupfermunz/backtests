"""
The tested exits.

Two families:
1. TP / SL (fixed, in SP size, in 5 min ATR, in daily ATR,
   or target = another level of the same SP). They are computed after
   the fact with the path table, without simulating again.
2. Trailing stops: simulated during the pass on the data
   (see TRAILING_CONFIGS).

Fill rules (the same as in the other projects):
    - entry : limit order at the level, filled if price trades through by 1 tick
    - TP    : limit order, counted only if price trades through it by 1 tick
    - SL    : stop order, exit at the stop minus 1 tick
    - time exit / end of session: at market, minus 1 tick
"""
import numpy as np

INT_BIG = 2_000_000_000


def make_thresholds(max_ticks):
    """Grid of thresholds of the path table (in ticks)."""
    th = set(range(1, 81))
    th.update(range(82, 161, 2))
    th.update(range(164, max_ticks + 1, 4))
    # exact values for the fixed TP/SL in ticks (TP: needs tp + 1)
    for tp in TICK_TP:
        th.add(tp + 1)
    for sl in TICK_SL:
        th.add(sl)
    th = [x for x in th if x <= max_ticks + 1]
    return np.array(sorted(th), dtype=np.int32)


def snap_index(thresholds, values):
    """Index of the nearest threshold for each value (array)."""
    values = np.asarray(values, dtype=np.float64)
    idx = np.searchsorted(thresholds, values)
    idx = np.clip(idx, 1, len(thresholds) - 1)
    left = thresholds[idx - 1]
    right = thresholds[idx]
    choose_left = (values - left) <= (right - values)
    idx = np.where(choose_left, idx - 1, idx)
    return idx


# ----------------------------------------------------------------------
# Famille 1 : TP / SL
# ----------------------------------------------------------------------
TICK_TP = [4, 8, 12, 16, 20, 30, 40, 60, 80, 120, 160]
TICK_SL = [4, 8, 12, 16, 20, 30, 40, 60, 80, 120]
SIZE_TP = [0.25, 0.5, 1.0, 1.5, 2.0]
SIZE_SL = [0.25, 0.5, 1.0]
ATR5_TP = [1.0, 2.0, 3.0, 5.0]
ATR5_SL = [1.0, 2.0, 3.0]
ATRD_TP = [0.02, 0.05, 0.10, 0.20]
ATRD_SL = [0.02, 0.05, 0.10]
LEVEL_SL_TICKS = [8, 16, 30]
HOLD_LIMITS = ["30m", "120m", "end"]     # maximum time in the trade


def tp_sl_configs():
    """Liste de dict : unit, tp, sl, hold."""
    out = []
    for hold in HOLD_LIMITS:
        for tp in TICK_TP:
            for sl in TICK_SL:
                out.append({"unit": "ticks", "tp": tp, "sl": sl, "hold": hold})
        for tp in SIZE_TP:
            for sl in SIZE_SL:
                out.append({"unit": "size", "tp": tp, "sl": sl, "hold": hold})
        for tp in ATR5_TP:
            for sl in ATR5_SL:
                out.append({"unit": "atr5", "tp": tp, "sl": sl, "hold": hold})
        for tp in ATRD_TP:
            for sl in ATRD_SL:
                out.append({"unit": "atrd", "tp": tp, "sl": sl, "hold": hold})
    return out


def config_name(cfg):
    return "%s_tp%s_sl%s_%s" % (cfg["unit"], cfg["tp"], cfg["sl"], cfg["hold"])


def tp_sl_ticks(cfg, ev):
    """TP and SL in ticks for each fill (arrays)."""
    unit = cfg["unit"]
    n = len(ev)
    if unit == "ticks":
        tp = np.full(n, float(cfg["tp"]))
        sl = np.full(n, float(cfg["sl"]))
    elif unit == "size":
        tp = cfg["tp"] * ev["size_ticks"].to_numpy(dtype=float)
        sl = cfg["sl"] * ev["size_ticks"].to_numpy(dtype=float)
    elif unit == "atr5":
        tp = cfg["tp"] * ev["atr5_ticks"].to_numpy(dtype=float)
        sl = cfg["sl"] * ev["atr5_ticks"].to_numpy(dtype=float)
    elif unit == "atrd":
        tp = cfg["tp"] * ev["atrd_ticks"].to_numpy(dtype=float)
        sl = cfg["sl"] * ev["atrd_ticks"].to_numpy(dtype=float)
    else:
        raise ValueError(unit)
    tp = np.maximum(np.round(tp), 1)
    sl = np.maximum(np.round(sl), 1)
    return tp, sl


def evaluate_tp_sl(tp_ticks, sl_ticks, hold, paths, slip):
    """
    Gross result in ticks (before commission) of each fill.
    tp_ticks / sl_ticks : arrays (one per fill). NaN = no trade.
    paths : dict of the path table (same rows as the fills).
    """
    th = paths["thresholds"]
    ff = paths["first_fav"]
    fa = paths["first_adv"]
    n = ff.shape[0]
    rows = np.arange(n)

    valid = np.isfinite(tp_ticks) & np.isfinite(sl_ticks)
    tp_safe = np.where(valid, tp_ticks, 1.0)
    sl_safe = np.where(valid, sl_ticks, 1.0)

    # TP: must reach tp + 1; rounded to the grid
    i_tp = snap_index(th, tp_safe + 1)
    tp_real = th[i_tp] - 1
    i_sl = snap_index(th, sl_safe)
    sl_real = th[i_sl]

    f = ff[rows, i_tp]
    a = fa[rows, i_sl]
    # too far for the table: never reached within the 80 measured points
    f = np.where(tp_safe + 1 > th[-1], INT_BIG, f)
    a = np.where(sl_safe > th[-1], INT_BIG, a)

    if hold == "end":
        lim = paths["end_off"]
        gain_lim = paths["end_gain"]
    else:
        minutes = int(hold.replace("m", ""))
        hi = paths["horizons"].index(minutes)
        lim = paths["h_off"][:, hi]
        gain_lim = paths["h_gain"][:, hi]

    out = np.empty(n, dtype=np.float64)
    hit_tp = (f < a) & (f < lim)
    hit_sl = (a < f) & (a < lim)
    other = ~(hit_tp | hit_sl)
    out[hit_tp] = tp_real[hit_tp]
    out[hit_sl] = -(sl_real[hit_sl] + slip)
    out[other] = gain_lim[other] - slip
    out[~valid] = np.nan
    return out


# ----------------------------------------------------------------------
# Family 2: trailing stops (simulated in the main pass)
# ----------------------------------------------------------------------
def _trailing_list():
    out = []
    # in ticks: initial stop, trailing distance, activation = distance
    for sl0 in [12, 20, 40]:
        for trail in [8, 16, 30]:
            for act_mult in [1, 2]:
                out.append({"unit": "ticks", "sl0": sl0, "trail": trail, "act": trail * act_mult, "tp": 0})
    # breakeven then fixed target
    for sl0 in [12, 20]:
        for be in [8, 16]:
            for tp in [30, 60]:
                out.append({"unit": "ticks_be", "sl0": sl0, "trail": be, "act": be, "tp": tp})
    # in 5 min ATR
    for sl0 in [1.0, 2.0, 3.0]:
        for trail in [1.0, 2.0]:
            out.append({"unit": "atr5", "sl0": sl0, "trail": trail, "act": trail, "tp": 0})
    # in SP size
    for sl0 in [0.5, 1.0]:
        for trail in [0.25, 0.5]:
            out.append({"unit": "size", "sl0": sl0, "trail": trail, "act": trail, "tp": 0})
    return out


TRAILING_CONFIGS = _trailing_list()


def trailing_name(cfg):
    return "trail_%s_sl%s_tr%s_act%s_tp%s" % (cfg["unit"], cfg["sl0"], cfg["trail"], cfg["act"], cfg["tp"])


def trailing_param_arrays(size_ticks, atr5_ticks):
    """Parameters (fills x settings) for trailing_sim."""
    n = len(size_ticks)
    nc = len(TRAILING_CONFIGS)
    sl0 = np.zeros((n, nc), dtype=np.int32)
    act = np.zeros((n, nc), dtype=np.int32)
    trail = np.zeros((n, nc), dtype=np.int32)
    tp = np.zeros((n, nc), dtype=np.int32)
    for c, cfg in enumerate(TRAILING_CONFIGS):
        if cfg["unit"] == "atr5":
            base = atr5_ticks
        elif cfg["unit"] == "size":
            base = size_ticks
        else:
            base = np.ones(n)
        sl0[:, c] = np.maximum(np.round(cfg["sl0"] * base), 1)
        trail[:, c] = np.maximum(np.round(cfg["trail"] * base), 1)
        act[:, c] = np.maximum(np.round(cfg["act"] * base), 1)
        tp[:, c] = cfg["tp"]
    return sl0, act, trail, tp
