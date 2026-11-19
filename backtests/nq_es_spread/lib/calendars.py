"""
Event days for the descriptive regimes (discovery period only). Dates written from memory of the public
calendars (BLS CPI release, FOMC statement, company earnings), checked to about +/- 1 day.
Earnings are released AFTER the close, so the reaction day is the next trading day.
"""
import pandas as pd

CPI_DAYS = [  # 08:30 New York
    "2024-03-12", "2024-04-10", "2024-05-15", "2024-06-12", "2024-07-11", "2024-08-14", "2024-09-11",
    "2024-10-10", "2024-11-13", "2024-12-11",
    "2025-01-15", "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13", "2025-06-11", "2025-07-15",
    "2025-08-12",
]

FOMC_DAYS = [  # statement at 14:00 New York
    "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-09-18", "2024-11-07", "2024-12-18",
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30",
]

# report dates (after the close) of MSFT, GOOGL, META, AMZN, AAPL, NVDA
EARNINGS_REPORT_DAYS = [
    "2024-04-24", "2024-04-25", "2024-04-30", "2024-05-02", "2024-05-22",
    "2024-07-23", "2024-07-30", "2024-07-31", "2024-08-01", "2024-08-28",
    "2024-10-29", "2024-10-30", "2024-10-31", "2024-11-20",
    "2025-01-29", "2025-01-30", "2025-02-04", "2025-02-06", "2025-02-26",
    "2025-04-24", "2025-04-30", "2025-05-01", "2025-05-28",
    "2025-07-23", "2025-07-30", "2025-07-31",
]


def reaction_days(trading_days):
    """Next trading day after each earnings report (trading_days: sorted DatetimeIndex)."""
    out = []
    for d in pd.to_datetime(EARNINGS_REPORT_DAYS):
        k = trading_days.searchsorted(d, side="right")
        if k < len(trading_days):
            out.append(trading_days[k])
    return pd.DatetimeIndex(sorted(set(out)))
