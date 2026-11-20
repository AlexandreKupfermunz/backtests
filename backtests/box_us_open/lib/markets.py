"""
Contracts of the box_us_open study.

Prices in the data files are in TICKS of 0.25 point (ES and NQ).
Costs (written in the pre-registration):
    slippage   : 1 tick on every market or stop order (stress test: 2 ticks), 0 on a touched limit
    commission : mini 2.20 $ per side (4.40 $ round turn), micro 0.79 $ per side (1.58 $ round turn)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Contract:
    key: str            # "ES_mini", "ES_micro", ...
    asset: str          # "ES" or "NQ"
    symbol: str         # ES, MES, NQ, MNQ
    tick_value: float   # $ per tick of 0.25 point
    comm_rt: float      # $ per contract, round turn
    is_mini: bool


CONTRACTS = {
    "ES_mini": Contract("ES_mini", "ES", "ES", 12.50, 4.40, True),
    "ES_micro": Contract("ES_micro", "ES", "MES", 1.25, 1.58, False),
    "NQ_mini": Contract("NQ_mini", "NQ", "NQ", 5.00, 4.40, True),
    "NQ_micro": Contract("NQ_micro", "NQ", "MNQ", 0.50, 1.58, False),
}
CELLS = ["ES_mini", "ES_micro", "NQ_mini", "NQ_micro"]
ASSETS = ["ES", "NQ"]

# Fixed distances in ticks, per asset (NQ moves about 5 times more ticks than ES per day)
FIXED_STOP_TICKS = {"ES": [8, 16, 32], "NQ": [40, 80, 160]}
FIXED_TARGET_TICKS = {"ES": [12, 24, 48], "NQ": [60, 120, 240]}
