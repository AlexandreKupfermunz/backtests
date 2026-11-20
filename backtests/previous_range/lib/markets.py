"""
Contracts of the "previous range" study. Same values as pre_open_box/pre_open/multi/markets.py.

Prices are in TICKS of the data file. Costs (assumptions, written in the pre-registration):
    slippage: 1 tick of the MICRO on every market or stop order (6E: the M6E tick is 2 data ticks)
    commission: per micro contract, round turn ($1.50, BTC $3.50)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Market:
    key: str
    name: str
    tick: float                 # price step of the data
    micro: str
    micro_point_value: float    # $ per 1.0 price point, micro contract
    micro_tick: float           # price step of the micro contract
    commission_micro_rt: float  # $ per micro, round turn
    main: bool                  # True: about 1000 days of data, used for the search

    @property
    def slip_ticks(self):
        return int(round(self.micro_tick / self.tick))

    @property
    def tick_value(self):
        """$ per data tick for 1 micro contract."""
        return self.tick * self.micro_point_value

    @property
    def commission_ticks(self):
        return self.commission_micro_rt / self.tick_value


MARKETS = {
    "NQ": Market("NQ", "Nasdaq 100", 0.25, "MNQ", 2.0, 0.25, 1.50, True),
    "ES": Market("ES", "S&P 500", 0.25, "MES", 5.0, 0.25, 1.50, True),
    "GC": Market("GC", "Or (COMEX)", 0.10, "MGC", 10.0, 0.10, 1.50, True),
    "BTC": Market("BTC", "Bitcoin (CME)", 5.0, "MBT", 0.10, 5.0, 3.50, True),
    "CL": Market("CL", "Petrole (NYMEX)", 0.01, "MCL", 100.0, 0.01, 1.50, False),
    "6E": Market("6E", "Euro / dollar", 0.00005, "M6E", 12500.0, 0.0001, 1.50, False),
    "RTY": Market("RTY", "Russell 2000", 0.10, "M2K", 5.0, 0.10, 1.50, False),
}

MAIN = ["NQ", "ES", "GC", "BTC"]
SHORT_HISTORY = ["CL", "6E", "RTY"]
