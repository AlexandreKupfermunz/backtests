"""The 5 Lucid accounts (market + session) and ES as a reference.

Each hour is given in its own time zone. The conversions are done
with zoneinfo in lib/sessions.py.
"""

ACCOUNTS = {
    "NQ_US": {
        "number": 1, "symbol": "NQ", "label": "NQ (New York)",
        "open_tz": "America/New_York", "open": "09:30",
        "cut_tz": "America/New_York", "cut": "15:55",
        "calendar": "NY", "split": True, "lucid": True,
    },
    "NQ_ASIA": {
        "number": 2, "symbol": "NQ", "label": "NQ Chine (Shanghai)",
        "open_tz": "Asia/Shanghai", "open": "09:30",
        "cut_tz": "Europe/Brussels", "cut": "08:45",
        "calendar": "ASIA", "split": True, "lucid": True,
    },
    "GC_US": {
        "number": 3, "symbol": "GC", "label": "GC (Comex New York)",
        "open_tz": "America/New_York", "open": "08:20",
        "cut_tz": "America/New_York", "cut": "15:55",
        "calendar": "NY", "split": True, "lucid": True,
    },
    "CL_US": {
        "number": 4, "symbol": "CL", "label": "CL (NYMEX New York)",
        "open_tz": "America/New_York", "open": "09:00",
        "cut_tz": "America/New_York", "cut": "15:55",
        "calendar": "NY", "split": False, "lucid": True,
    },
    "GC_ASIA": {
        "number": 5, "symbol": "GC", "label": "GC Asie (Shanghai)",
        "open_tz": "Asia/Shanghai", "open": "09:00",
        "cut_tz": "Europe/Brussels", "cut": "08:45",
        "calendar": "ASIA", "split": True, "lucid": True,
    },
    "ES_US": {
        "number": 0, "symbol": "ES", "label": "ES (reference)",
        "open_tz": "America/New_York", "open": "09:30",
        "cut_tz": "America/New_York", "cut": "15:55",
        "calendar": "NY", "split": True, "lucid": False,
    },
}

LUCID_ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "CL_US", "GC_ASIA"]
ALL_ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "CL_US", "GC_ASIA", "ES_US"]

# Settings of the two entry strategies (in minutes)
STRATEGIES = {
    "A": {"label": "pre-open box 30 min", "level_start": -30, "level_end": 0, "first_candle": 0},
    "B": {"label": "opening range 15 min", "level_start": 0, "level_end": 15, "first_candle": 15},
}
CANDLE_MINUTES = 5
ENTRY_LIMIT_MINUTES = 120
