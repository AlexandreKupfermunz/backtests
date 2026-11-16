"""
Contract details for the multi-market study (NEXT_TESTS_multi_markets.md, section 4.2).

Prices are stored in TICKS (integer values held in float32/float64), so one tick is always 1.0
and the slippage is always a whole number of ticks. Dollars come back with tick_value.

Costs used in R (written in results/multi/preregistration.json before any result):
- slippage: 1 tick OF THE MICRO on every market order (entry, stop, time exit). No slippage on the target.
  For 6E the micro (M6E) tick is 0.0001 = 2 ticks of the 6E data, so its slippage is 2 data ticks.
- commission: per MICRO contract, round turn (the prop firms trade micros).
  These are ASSUMPTIONS (same $1.50 as MNQ in steps 14-23). Check them at the prop firm.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Market:
    key: str
    name: str
    tick: float                 # price step of the data (standard contract)
    point_value: float          # $ per 1.0 price point, standard contract
    micro: str
    micro_point_value: float    # $ per 1.0 price point, micro contract
    micro_tick: float           # price step of the micro contract
    commission_micro_rt: float  # $ per micro contract, round turn (assumption)
    range_ticks: int            # range bar size of the file
    sessions: tuple             # session keys tested on this market (table 4.5, frozen)
    independent: bool           # True if not an US equity index (NQ / ES / RTY are one family)

    @property
    def slip_ticks(self):
        """Slippage of 1 micro tick, in data ticks."""
        return round(self.micro_tick / self.tick)

    @property
    def micro_tick_value(self):
        """$ per data tick for 1 micro contract."""
        return self.tick * self.micro_point_value

    def commission_ticks(self):
        """Commission of 1 micro round turn, in data ticks."""
        return self.commission_micro_rt / self.micro_tick_value


MARKETS = {
    "NQ": Market("NQ", "Nasdaq 100", 0.25, 20.0, "MNQ", 2.0, 0.25, 1.50, 4,
                 ("newyork", "china", "london"), False),
    "ES": Market("ES", "S&P 500", 0.25, 50.0, "MES", 5.0, 0.25, 1.50, 1,
                 ("newyork", "china", "london"), False),
    "RTY": Market("RTY", "Russell 2000", 0.10, 50.0, "M2K", 5.0, 0.10, 1.50, 1,
                  ("newyork", "china"), False),
    "GC": Market("GC", "Gold (COMEX)", 0.10, 100.0, "MGC", 10.0, 0.10, 1.50, 1,
                 ("newyork", "china", "london", "comex"), True),
    "CL": Market("CL", "Crude oil (NYMEX)", 0.01, 1000.0, "MCL", 100.0, 0.01, 1.50, 1,
                 ("london", "nymex"), True),
    "6E": Market("6E", "Euro / US dollar", 0.00005, 125000.0, "M6E", 12500.0, 0.0001, 1.50, 1,
                 ("london", "ny0830"), True),
    "BTC": Market("BTC", "Bitcoin (CME)", 5.0, 5.0, "MBT", 0.10, 5.0, 3.50, 1,
                  ("newyork", "china", "london"), True),
}

MARKET_ORDER = ["NQ", "ES", "RTY", "GC", "CL", "6E", "BTC"]
