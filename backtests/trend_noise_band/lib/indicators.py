"""
Indicators on 5-minute bars.
They run on ALL bars (overnight included), like on a 24h chart.
Only the noise band uses regular trading hours (09:30-16:00 New York).
"""
import numpy as np
import pandas as pd


def sma(close, length):
    return close.rolling(length, min_periods=length).mean()


def efficiency_ratio(close, length):
    """
    Kaufman efficiency ratio:
    |net move over N bars| / sum of |bar-to-bar moves| over the same N bars.
    1 = straight line, close to 0 = noise.
    """
    net = (close - close.shift(length)).abs()
    path = close.diff().abs().rolling(length, min_periods=length).sum()
    er = net / path
    er = er.where(path > 0, 0.0)
    return er


def atr(bars, length):
    """Wilder ATR."""
    prev_close = bars["close"].shift(1)
    tr = pd.concat([
        bars["high"] - bars["low"],
        (bars["high"] - prev_close).abs(),
        (bars["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / length, adjust=False, min_periods=length).mean()


def prior_high(high, length):
    """Highest high of the N bars BEFORE the current bar."""
    return high.shift(1).rolling(length, min_periods=length).max()


def prior_low(low, length):
    return low.shift(1).rolling(length, min_periods=length).min()


def noise_band(bars, n_days, gap_adjust):
    """
    Noise band of Zarattini, Aziz & Barbon (2024), on 5-minute bars.

    For each day d and each bar close time tau (09:35 ... 16:00):
        move_d(tau)  = |close(tau) / open_d - 1|
        sigma_d(tau) = mean of move(tau) over the previous n_days days (today excluded)
        upper = max(open_d, prev_close) * (1 + sigma)   if gap_adjust, else open_d * (1 + sigma)
        lower = min(open_d, prev_close) * (1 - sigma)   if gap_adjust, else open_d * (1 - sigma)
    open_d = open of the 09:30 bar, prev_close = close of the previous day's 15:55 bar.

    Returns two Series aligned on bars.index (NaN outside regular hours).
    """
    start = bars.index
    minutes = start.hour * 60 + start.minute
    rth = (minutes >= 9 * 60 + 30) & (minutes < 16 * 60)
    rth_bars = bars[rth].copy()
    rth_bars["day"] = rth_bars.index.normalize()
    rth_bars["tod"] = rth_bars.index.strftime("%H:%M")

    opens = rth_bars[rth_bars["tod"] == "09:30"].set_index("day")["open"]
    closes_1555 = rth_bars[rth_bars["tod"] == "15:55"].set_index("day")["close"]

    days = opens.index
    prev_close = closes_1555.reindex(days).shift(1)
    # If yesterday had no 15:55 bar (half day), use its last regular-hours close.
    last_close = rth_bars.groupby("day")["close"].last().reindex(days).shift(1)
    prev_close = prev_close.fillna(last_close)

    rth_bars = rth_bars[rth_bars["day"].isin(days)]
    rth_bars["day_open"] = rth_bars["day"].map(opens)
    rth_bars["move"] = (rth_bars["close"] / rth_bars["day_open"] - 1.0).abs()

    move_table = rth_bars.pivot_table(index="day", columns="tod", values="move", aggfunc="first")
    move_table = move_table.reindex(days)
    sigma_table = move_table.shift(1).rolling(n_days, min_periods=max(10, n_days - 4)).mean()

    sigma_long = sigma_table.stack().rename("sigma").reset_index()
    rth_bars = rth_bars.reset_index().merge(sigma_long, on=["day", "tod"], how="left").set_index("start")

    pc = rth_bars["day"].map(prev_close)
    do = rth_bars["day_open"]
    if gap_adjust:
        up_base = np.maximum(do, pc.fillna(do))
        low_base = np.minimum(do, pc.fillna(do))
    else:
        up_base = do
        low_base = do
    upper = up_base * (1.0 + rth_bars["sigma"])
    lower = low_base * (1.0 - rth_bars["sigma"])

    upper = upper.reindex(bars.index)
    lower = lower.reindex(bars.index)
    return upper, lower


def noise_details(bars, n_days, gap_adjust=True):
    """
    Same noise band as noise_band(), plus its parts, aligned on bars.index (NaN outside 09:30-16:00):
    day_open, sigma, upper, lower, z = (close / day_open - 1) / sigma.
    """
    upper, lower = noise_band(bars, n_days, gap_adjust)
    start = bars.index
    minutes = start.hour * 60 + start.minute
    rth = (minutes >= 9 * 60 + 30) & (minutes < 16 * 60)
    rth_bars = bars[rth].copy()
    rth_bars["day"] = rth_bars.index.normalize()
    rth_bars["tod"] = rth_bars.index.strftime("%H:%M")
    opens = rth_bars[rth_bars["tod"] == "09:30"].set_index("day")["open"]
    rth_bars = rth_bars[rth_bars["day"].isin(opens.index)]
    rth_bars["day_open"] = rth_bars["day"].map(opens)
    rth_bars["move"] = (rth_bars["close"] / rth_bars["day_open"] - 1.0).abs()
    table = rth_bars.pivot_table(index="day", columns="tod", values="move", aggfunc="first").reindex(opens.index)
    sigma_table = table.shift(1).rolling(n_days, min_periods=max(10, n_days - 4)).mean()
    sigma_long = sigma_table.stack().rename("sigma").reset_index()
    merged = rth_bars.reset_index().merge(sigma_long, on=["day", "tod"], how="left").set_index("start")
    out = pd.DataFrame(index=bars.index)
    out["day_open"] = merged["day_open"].reindex(bars.index)
    out["sigma"] = merged["sigma"].reindex(bars.index)
    out["upper"] = upper
    out["lower"] = lower
    out["z"] = (bars["close"] / out["day_open"] - 1.0) / out["sigma"]
    return out


def compute_all(bars, p):
    """All indicators needed by the rules, for one parameter set."""
    out = pd.DataFrame(index=bars.index)
    close = bars["close"]
    out["ma"] = sma(close, p["ma_len"])
    out["ma_up"] = out["ma"] > out["ma"].shift(1)
    out["ma_down"] = out["ma"] < out["ma"].shift(1)
    out["hh"] = prior_high(bars["high"], p["breakout_len"])
    out["ll"] = prior_low(bars["low"], p["breakout_len"])
    out["er"] = efficiency_ratio(close, p["er_len"])
    out["atr"] = atr(bars, p["atr_len"])
    upper, lower = noise_band(bars, p["noise_days"], p["noise_gap_adjust"])
    out["upper"] = upper
    out["lower"] = lower
    return out
