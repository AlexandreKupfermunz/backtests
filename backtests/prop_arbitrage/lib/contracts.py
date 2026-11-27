"""Mini and micro contracts: tick value and Lucid commissions per side."""
from lib import config

MICRO_OF = {"NQ": "MNQ", "ES": "MES", "GC": "MGC", "CL": "MCL"}

# value of one point per contract
MINI_POINT_VALUE = {"NQ": 20.0, "ES": 50.0, "GC": 100.0, "CL": 1000.0, "NG": 10000.0}
MICRO_POINT_VALUE = {"NQ": 2.0, "ES": 5.0, "GC": 10.0, "CL": 100.0}

# Lucid commissions per side and per contract
MINI_COMMISSION = {"NQ": 1.75, "ES": 1.75, "GC": 2.30, "CL": 2.00, "NG": 2.00}
MICRO_COMMISSION = {"NQ": 0.50, "ES": 0.50, "GC": 0.80, "CL": 0.50}

MAX_MINIS = 4
MAX_MICROS = 40


def tick_value(symbol, kind):
    """Value in $ of one tick for ONE contract ('mini' or 'micro')."""
    tick = config.TICK_SIZE[symbol]
    if kind == "mini":
        return tick * MINI_POINT_VALUE[symbol]
    else:
        return tick * MICRO_POINT_VALUE[symbol]


def commission_round_trip(symbol, kind, count):
    """Total round-trip commission for 'count' contracts."""
    if kind == "mini":
        per_side = MINI_COMMISSION[symbol]
    else:
        per_side = MICRO_COMMISSION[symbol]
    return 2.0 * per_side * count


def check_size(kind, count):
    if kind == "mini":
        if count > MAX_MINIS:
            raise ValueError("trop de minis")
    else:
        if count > MAX_MICROS:
            raise ValueError("trop de micros")


def dollars_to_ticks_floor(dollars, symbol, kind, count):
    """Whole number of ticks whose value does not exceed 'dollars'."""
    one_tick = tick_value(symbol, kind) * count
    ticks = int(dollars // one_tick)
    return ticks
