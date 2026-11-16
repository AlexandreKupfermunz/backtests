"""
Leader study (results/nq_es/preregistration_leader.json).

The leader Y breaks its box first; the follower X has not closed a candle outside its box yet.
Entry on X at the close of Y's breakout candle. Follow = Y's direction, fade = the opposite.
Filters are defined with the LEADER's direction (the same days are used for follow and fade).

Exit index = ((stop_i * len(MODIFIERS) + modifier_i) * len(FLATS) + flat_i) * N_T + target_i
(last target slot = no target).
"""
import numpy as np

import core
from pre_open.multi.engine import simulate_targets

MINUTE_NS = 60 * 1_000_000_000
NO_TIME = np.iinfo(np.int64).max
TFS = [1, 2, 3, 5]
PAIRS = [("NQ", "ES"), ("ES", "NQ")]          # (leader, traded)
FILTERS = ["all", "room_big", "room_small", "strong", "weak", "early", "late"]
STOPS = ["box", "box_mid", "half_box", "full_box", "atr1", "atr2"]
MODIFIERS = ["none", "leader_fail"]
FLATS = ["session", "early", "60min"]
TARGETS = np.array([0.5, 1.0, 1.5, 2.0, 3.0, 5.0])
TARGET_LABELS = ["0.5", "1", "1.5", "2", "3", "5", "none"]
N_T = len(TARGETS) + 1
N_EX = len(STOPS) * len(MODIFIERS) * len(FLATS) * N_T
ROOM_CUT = 1.0 / 3.0
STRONG_CUT = 0.25


def exit_index(stop_i, modifier_i, flat_i, target_i):
    return ((stop_i * len(MODIFIERS) + modifier_i) * len(FLATS) + flat_i) * N_T + target_i


def exit_name(e):
    target_i = e % N_T
    rest = e // N_T
    flat_i = rest % len(FLATS)
    rest = rest // len(FLATS)
    modifier_i = rest % len(MODIFIERS)
    stop_i = rest // len(MODIFIERS)
    return STOPS[stop_i], MODIFIERS[modifier_i], FLATS[flat_i], TARGET_LABELS[target_i]


class Signal:
    """Leader signal of one pair and one candle size, on the common days."""

    def __init__(self, markets, leader, traded, tf):
        my = markets[leader]
        mx = markets[traded]
        by = my.br[tf]
        bx = mx.br[tf]
        dy = by["direction"]
        dx = bx["direction"]
        ey = by["signal_end"]
        ex = bx["signal_end"]
        first = (dy != 0) & ((dx == 0) | (ex > ey))
        self.leader = leader
        self.traded = traded
        self.tf = tf
        self.direction = np.where(first, dy, 0).astype(np.int64)
        self.entry_ns = np.where(first, ey, mx.open_ns).astype(np.int64)
        self.entry_bar = mx.bar_at(self.entry_ns)
        late = self.entry_bar > mx.i_last
        self.direction[late] = 0
        safe = np.minimum(self.entry_bar, len(mx.arr.ts) - 1)
        self.raw = mx.arr.o[safe].astype(np.float64)
        d = self.direction
        width_x = mx.box_high - mx.box_low
        width_y = my.box_high - my.box_low
        room_up = (mx.box_high - self.raw) / width_x
        room_down = (self.raw - mx.box_low) / width_x
        self.room = np.where(d > 0, room_up, room_down)
        beyond_up = (by["sig_close"] - my.box_high) / width_y
        beyond_down = (my.box_low - by["sig_close"]) / width_y
        self.strength = np.where(d > 0, beyond_up, beyond_down)
        self.early = self.entry_ns < mx.open_ns + 30 * MINUTE_NS
        self.fail_ns = leader_fail_times(my, d, self.entry_ns, tf, my.flat_session_ns)

    def mask(self, name):
        traded = self.direction != 0
        if name == "all":
            return traded
        if name == "room_big":
            return traded & (self.room >= ROOM_CUT)
        if name == "room_small":
            return traded & (self.room < ROOM_CUT)
        if name == "strong":
            return traded & (self.strength >= STRONG_CUT)
        if name == "weak":
            return traded & (self.strength < STRONG_CUT)
        if name == "early":
            return traded & self.early
        if name == "late":
            return traded & (~self.early)
        raise ValueError(name)


def leader_fail_times(my, direction, start_ns, tf, flat_ns):
    """End time of the first leader candle (after the breakout) that closes back inside its box."""
    out = np.full(len(direction), NO_TIME, dtype=np.int64)
    width = tf * MINUTE_NS
    for j in range(len(direction)):
        if direction[j] == 0:
            continue
        a = np.searchsorted(my.arr.ts, start_ns[j], side="left")
        b = np.searchsorted(my.arr.ts, flat_ns[j], side="left")
        if b <= a:
            continue
        seg = my.arr.ts[a:b]
        k = (seg - my.open_ns[j]) // width
        last = np.concatenate([np.flatnonzero(np.diff(k)), [len(k) - 1]])
        ends = my.open_ns[j] + (k[last] + 1) * width
        closes = my.arr.c[a + last].astype(np.float64)
        if direction[j] > 0:
            back_inside = closes <= my.box_high[j]
        else:
            back_inside = closes >= my.box_low[j]
        hit = np.flatnonzero(back_inside & (ends <= flat_ns[j]))
        if len(hit) > 0:
            out[j] = ends[hit[0]]
    return out


def risk_ticks(mx, sig, stop):
    d = sig.direction
    fill = sig.raw + d * mx.slip
    width = mx.box_high - mx.box_low
    if stop == "box":
        risk = np.where(d > 0, fill - mx.box_low, mx.box_high - fill)
    elif stop == "box_mid":
        risk = d * (fill - (mx.box_high + mx.box_low) / 2.0)
    elif stop == "half_box":
        risk = 0.5 * width
    elif stop == "full_box":
        risk = 1.0 * width
    elif stop == "atr1":
        risk = mx.atr.at(sig.tf, sig.entry_ns)
    elif stop == "atr2":
        risk = 2.0 * mx.atr.at(sig.tf, sig.entry_ns)
    else:
        raise ValueError(stop)
    risk = np.asarray(risk, dtype=np.float64).copy()
    risk[d == 0] = np.nan
    risk[~(risk > 0)] = np.nan
    risk[risk < mx.floor] = np.nan
    return risk


def flat_bars(mx, sig, flat, modifier):
    if flat == "session":
        bars = mx.flat_bar["session"].copy()
    elif flat == "early":
        bars = mx.flat_bar["early"].copy()
    else:
        bars = np.minimum(mx.bar_at(sig.entry_ns + 60 * MINUTE_NS), mx.flat_bar["session"])
    if modifier == "leader_fail":
        has_fail = sig.fail_ns < NO_TIME
        fail_bar = mx.bar_at(np.where(has_fail, sig.fail_ns, 0))
        bars = np.where(has_fail, np.minimum(bars, fail_bar), bars)
    return bars.astype(np.int64)


def simulate(mx, sig, risk, flat_bar, mirror):
    d = sig.direction.copy()
    if mirror:
        d = -d
    fill = sig.raw + d * mx.slip
    r = risk.copy()
    r[sig.entry_bar >= flat_bar] = np.nan
    r[d == 0] = np.nan
    entry_bar = np.where(np.isfinite(r), sig.entry_bar, -1)
    profit, _ = simulate_targets(mx.arr.o, mx.arr.h, mx.arr.l, mx.arr.c, entry_bar, flat_bar, mx.i_last,
                                 d.astype(np.int64), fill, r, TARGETS, mx.slip)
    return (profit - mx.comm) / r[:, None]


def run_signal(mx, sig):
    """R and mirror R, shape (N_EX, n_days), float32."""
    n = len(sig.direction)
    r_act = np.full((N_EX, n), np.nan, dtype=np.float32)
    r_mir = np.full((N_EX, n), np.nan, dtype=np.float32)
    for si, stop in enumerate(STOPS):
        risk = risk_ticks(mx, sig, stop)
        for mi, modifier in enumerate(MODIFIERS):
            for fi, flat in enumerate(FLATS):
                fb = flat_bars(mx, sig, flat, modifier)
                e0 = exit_index(si, mi, fi, 0)
                r_act[e0:e0 + N_T] = simulate(mx, sig, risk, fb, False).T
                r_mir[e0:e0 + N_T] = simulate(mx, sig, risk, fb, True).T
    return r_act, r_mir


def follow_rate(mx, sig, mask):
    """Share of days where X touches its box edge in the leader's direction before the other edge (before 15:55)."""
    n_first = 0
    n_days = 0
    for j in np.flatnonzero(mask):
        a = sig.entry_bar[j]
        b = mx.flat_bar["session"][j]
        if b <= a:
            continue
        hi = mx.arr.h[a:b]
        lo = mx.arr.l[a:b]
        up = np.flatnonzero(hi >= mx.box_high[j])
        down = np.flatnonzero(lo <= mx.box_low[j])
        i_up = len(hi)
        i_down = len(hi)
        if len(up) > 0:
            i_up = up[0]
        if len(down) > 0:
            i_down = down[0]
        n_days += 1
        if sig.direction[j] > 0 and i_up < i_down:
            n_first += 1
        if sig.direction[j] < 0 and i_down < i_up:
            n_first += 1
    if n_days == 0:
        return np.nan, 0
    return n_first / n_days, n_days
