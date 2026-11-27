"""Bracket engine on 1 second bars (prices in whole ticks).

Idea: for one trade, the "records" are computed only once:
- the maximum adverse excursion (MAE) over time, bar 0 included;
- the maximum favourable excursion (MFE) over time, from bar 1.
Then, for any stop S and target T (in ticks), the first bar where
MAE >= S and the first bar where MFE >= T are found by binary search.

Execution rules (worst case):
- entry = open of the first bar + 1 tick of slippage (against us);
- stop and target in the same bar = stop;
- the stop can be hit in the entry bar, the target only from the next bar;
- stop = stop order: filled at the stop, or at the open if the bar already opens beyond it
  (gap), then 1 tick of slippage;
- target = limit, filled at the target price, no slippage;
- forced cut: close of the last bar before the cut, 1 tick of slippage.
"""
import numpy as np

ENTRY_SLIP = 1
EXIT_SLIP = 1

OUTCOME_STOP = 0
OUTCOME_TARGET = 1
OUTCOME_CUT = 2
OUTCOME_NAMES = {0: "stop", 1: "target", 2: "cut"}

BIG = 10_000_000          # separates the rows in the search key
HALF = 5_000_000          # offset so that the values are positive
NO_BAR = 2_000_000_000    # "never hit"


def excursions(opens, highs, lows, side):
    """Excursions in ticks from the entry price (slippage included).

    side = +1 buy, -1 sell. Returns (entry_fill, adverse, favorable, open_adverse).
    """
    raw = int(opens[0])
    if side == 1:
        entry_fill = raw + ENTRY_SLIP
        adverse = entry_fill - lows
        favorable = highs - entry_fill
        open_adverse = entry_fill - opens
    else:
        entry_fill = raw - ENTRY_SLIP
        adverse = highs - entry_fill
        favorable = entry_fill - lows
        open_adverse = opens - entry_fill
    return entry_fill, adverse, favorable, open_adverse


def running_records(values):
    """Indices where the running maximum strictly increases, and the values."""
    running = np.maximum.accumulate(values)
    is_new = np.empty(len(values), dtype=bool)
    is_new[0] = True
    is_new[1:] = running[1:] > running[:-1]
    index = np.flatnonzero(is_new)
    return index, running[index]


def build_trade(opens, highs, lows, closes, side):
    """Builds the records of one trade. The arrays go from the entry bar
    to the last bar before the cut (whole ticks)."""
    opens = np.asarray(opens, dtype=np.int64)
    highs = np.asarray(highs, dtype=np.int64)
    lows = np.asarray(lows, dtype=np.int64)
    closes = np.asarray(closes, dtype=np.int64)
    entry_fill, adverse, favorable, open_adverse = excursions(opens, highs, lows, side)

    a_idx, a_val = running_records(adverse)
    a_open = open_adverse[a_idx]

    if len(favorable) >= 2:
        f_idx, f_val = running_records(favorable[1:])
        f_idx = f_idx + 1
    else:
        f_idx = np.zeros(0, dtype=np.int64)
        f_val = np.zeros(0, dtype=np.int64)

    if side == 1:
        cut_ticks = int(closes[-1]) - entry_fill - EXIT_SLIP
    else:
        cut_ticks = entry_fill - int(closes[-1]) - EXIT_SLIP

    trade = {
        "side": side, "entry_fill": entry_fill, "n_bars": len(opens),
        "a_idx": a_idx.astype(np.int64), "a_val": a_val.astype(np.int64),
        "a_open": a_open.astype(np.int64),
        "f_idx": f_idx.astype(np.int64), "f_val": f_val.astype(np.int64),
        "cut_ticks": cut_ticks,
    }
    return trade


class TradeBook:
    """Several trades (rows) stored flat for vectorised queries."""

    def __init__(self, trades):
        self.n_rows = len(trades)
        a_rows, a_vals, a_idx, a_open = [], [], [], []
        f_rows, f_vals, f_idx = [], [], []
        cut = np.zeros(self.n_rows, dtype=np.int64)
        for row in range(self.n_rows):
            t = trades[row]
            a_rows.append(np.full(len(t["a_val"]), row, dtype=np.int64))
            a_vals.append(t["a_val"])
            a_idx.append(t["a_idx"])
            a_open.append(t["a_open"])
            f_rows.append(np.full(len(t["f_val"]), row, dtype=np.int64))
            f_vals.append(t["f_val"])
            f_idx.append(t["f_idx"])
            cut[row] = t["cut_ticks"]
        self.a_key = self._keys(a_rows, a_vals)
        self.a_idx = self._cat(a_idx)
        self.a_open = self._cat(a_open)
        self.a_end = self._ends(a_rows)
        self.f_key = self._keys(f_rows, f_vals)
        self.f_idx = self._cat(f_idx)
        self.f_end = self._ends(f_rows)
        self.cut = cut

    @staticmethod
    def _cat(parts):
        if len(parts) == 0:
            return np.zeros(0, dtype=np.int64)
        return np.concatenate(parts).astype(np.int64)

    def _keys(self, rows, values):
        r = self._cat(rows)
        v = self._cat(values)
        return r * BIG + (v + HALF)

    def _ends(self, rows):
        r = self._cat(rows)
        counts = np.bincount(r, minlength=self.n_rows)
        return np.cumsum(counts)

    @classmethod
    def from_arrays(cls, arrays):
        book = cls.__new__(cls)
        for name in ["a_key", "a_idx", "a_open", "a_end", "f_key", "f_idx", "f_end", "cut"]:
            setattr(book, name, arrays[name])
        book.n_rows = len(book.cut)
        return book

    def to_arrays(self):
        out = {}
        for name in ["a_key", "a_idx", "a_open", "a_end", "f_key", "f_idx", "f_end", "cut"]:
            out[name] = getattr(self, name)
        return out

    def _first_bar(self, keys, idx, ends, rows, level):
        """First bar where the record >= level (NO_BAR if never)."""
        query = rows * BIG + (level + HALF)
        pos = np.searchsorted(keys, query, side="left")
        found = pos < ends[rows]
        bar = np.full(len(rows), NO_BAR, dtype=np.int64)
        safe = np.where(found, pos, 0)
        bar[found] = idx[safe[found]]
        return bar, safe, found

    def query(self, rows, stop_ticks, target_ticks, with_costs=True):
        """Result of each row for one stop/target (ticks, >= 1).

        Returns (outcome, pnl_ticks, exit_bar). pnl_ticks is for 1 contract,
        slippage included if with_costs, else without any slippage.
        """
        rows = np.asarray(rows, dtype=np.int64)
        stop_ticks = np.broadcast_to(np.asarray(stop_ticks, dtype=np.int64), rows.shape)
        target_ticks = np.broadcast_to(np.asarray(target_ticks, dtype=np.int64), rows.shape)
        if with_costs:
            stop_level = stop_ticks
            target_level = target_ticks
        else:
            # no entry slippage: distances measured from the raw open
            stop_level = stop_ticks + ENTRY_SLIP
            target_level = target_ticks - ENTRY_SLIP

        stop_bar, stop_pos, stop_found = self._first_bar(self.a_key, self.a_idx, self.a_end, rows, stop_level)
        target_bar, _, _ = self._first_bar(self.f_key, self.f_idx, self.f_end, rows, target_level)

        outcome = np.full(len(rows), OUTCOME_CUT, dtype=np.int64)
        is_stop = stop_found & (stop_bar <= target_bar)
        is_target = (~is_stop) & (target_bar < NO_BAR)
        outcome[is_stop] = OUTCOME_STOP
        outcome[is_target] = OUTCOME_TARGET

        pnl = np.zeros(len(rows), dtype=np.int64)
        gap = self.a_open[stop_pos]
        if with_costs:
            stop_fill = np.maximum(stop_ticks, gap)
            pnl_stop = -(stop_fill + EXIT_SLIP)
            pnl_cut = self.cut[rows]
        else:
            stop_fill = np.maximum(stop_ticks, gap - ENTRY_SLIP)
            pnl_stop = -stop_fill
            pnl_cut = self.cut[rows] + ENTRY_SLIP + EXIT_SLIP
        pnl[is_stop] = pnl_stop[is_stop]
        pnl[is_target] = target_ticks[is_target]
        is_cut = outcome == OUTCOME_CUT
        pnl[is_cut] = pnl_cut[is_cut]

        exit_bar = np.full(len(rows), -1, dtype=np.int64)
        exit_bar[is_stop] = stop_bar[is_stop]
        exit_bar[is_target] = target_bar[is_target]
        return outcome, pnl, exit_bar


def simulate_slow(opens, highs, lows, closes, side, stop_ticks, target_ticks):
    """Bar by bar version, simple, to check TradeBook in the tests."""
    raw = int(opens[0])
    if side == 1:
        entry = raw + ENTRY_SLIP
        stop_price = entry - stop_ticks
        target_price = entry + target_ticks
    else:
        entry = raw - ENTRY_SLIP
        stop_price = entry + stop_ticks
        target_price = entry - target_ticks
    for i in range(len(opens)):
        if side == 1:
            stop_hit = lows[i] <= stop_price
            target_hit = (i >= 1) and (highs[i] >= target_price)
        else:
            stop_hit = highs[i] >= stop_price
            target_hit = (i >= 1) and (lows[i] <= target_price)
        if stop_hit:
            if side == 1:
                fill = min(stop_price, int(opens[i])) - EXIT_SLIP
                return "stop", fill - entry, i
            else:
                fill = max(stop_price, int(opens[i])) + EXIT_SLIP
                return "stop", entry - fill, i
        if target_hit:
            return "target", target_ticks, i
    if side == 1:
        return "cut", int(closes[-1]) - EXIT_SLIP - entry, -1
    else:
        return "cut", entry - (int(closes[-1]) + EXIT_SLIP), -1
