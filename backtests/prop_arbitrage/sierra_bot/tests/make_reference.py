"""Builds the reference files to test lucid_core.h.

- sessions_ref.csv : UTC times of the box, the open, the limit and the cut
  for the 5 accounts, every weekday from 2024 to 2035, computed with zoneinfo.
- brackets_ref.csv : stop and target in ticks computed by lib/montecarlo_v2.bracket_one
  (the same formula as the Monte Carlo v2, with DLL) for 20 000 random states.

Usage (from prop_arbitrage/): python3 sierra_bot/tests/make_reference.py
"""
import csv
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from lib import lucid_rules as R  # noqa: E402
from lib import montecarlo_v2 as MC  # noqa: E402
from lib.policy import PhasePlan  # noqa: E402

ZONES = {"NY": ZoneInfo("America/New_York"), "SH": ZoneInfo("Asia/Shanghai"),
         "BX": ZoneInfo("Europe/Brussels")}

# account: (open, open time zone, cut, cut time zone)
ACCOUNTS = {
    "NQ_US": ("09:30", "NY", "15:55", "NY"),
    "NQ_ASIA": ("09:30", "SH", "08:45", "BX"),
    "GC_US": ("08:20", "NY", "15:55", "NY"),
    "CL_US": ("09:00", "NY", "15:55", "NY"),
    "GC_ASIA": ("09:00", "SH", "08:45", "BX"),
}


def to_utc_seconds(day, hhmm, zone):
    hour, minute = hhmm.split(":")
    local = datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=ZONES[zone])
    return int(local.timestamp())


def sessions_reference(path):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["account", "date_key", "box_start_utc", "open_utc", "limit_utc", "cut_utc"])
        day = date(2024, 1, 1)
        while day <= date(2035, 12, 31):
            if day.weekday() < 5:
                for name, (open_hm, open_zone, cut_hm, cut_zone) in ACCOUNTS.items():
                    open_utc = to_utc_seconds(day, open_hm, open_zone)
                    cut_day = datetime.fromtimestamp(open_utc, ZONES[cut_zone]).date()
                    cut_utc = to_utc_seconds(cut_day, cut_hm, cut_zone)
                    if cut_utc <= open_utc:
                        cut_utc = to_utc_seconds(cut_day + timedelta(days=1), cut_hm, cut_zone)
                    key = day.year * 10000 + day.month * 100 + day.day
                    writer.writerow([name, key, open_utc - 1800, open_utc, open_utc + 7200, cut_utc])
            day = day + timedelta(days=1)


def brackets_reference(path):
    """Random states -> stop and target from lib/montecarlo_v2.bracket_one (with DLL ON or OFF)."""
    rng = np.random.default_rng(1)
    n = 20000
    phase = rng.integers(0, 3, size=n)
    floor = np.where(rng.random(n) < 0.5, rng.uniform(48000, 50100, n), 50100.0)
    balance = floor + rng.uniform(60, 6000, n)
    tick_values = np.array([5.0, 10.0, 20.0, 0.5, 2.0, 10.0, 20.0, 1.0, 4.0, 10.0, 20.0, 1.0, 2.0])
    tick_value = tick_values[rng.integers(0, len(tick_values), size=n)]
    commission = rng.choice([3.5, 7.0, 14.0, 4.6, 9.2, 1.0, 2.0, 4.0, 6.4, 8.0], size=n)
    dll_on = rng.random(n) < 0.8
    dll = rng.choice([600.0, 1200.0, 1800.0], size=n)
    dll_buffer = rng.choice([0.0, 50.0, 100.0, 150.0], size=n)
    risk = rng.choice([300.0, 600.0, 1100.0, 2000.0, 1.0e9], size=n)
    target = rng.choice([200.0, 300.0, 600.0, 1200.0, 5100.0, 1.0e9], size=n)
    saved = (R.DLL_ENABLED, R.DAILY_LOSS_LIMIT, R.DLL_BUFFER)
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["phase", "balance", "floor", "tick_value", "commission", "dll_enabled", "dll",
                         "dll_buffer", "risk", "target", "stop_ticks", "target_ticks"])
        for k in range(n):
            R.DLL_ENABLED = bool(dll_on[k])
            R.DAILY_LOSS_LIMIT = float(dll[k])
            R.DLL_BUFFER = float(dll_buffer[k])
            plan = PhasePlan("mini", 1, float(risk[k]), float(target[k]))
            stop, tgt = MC.bracket_one(int(phase[k]), plan, float(balance[k]), float(floor[k]),
                                       float(tick_value[k]), float(commission[k]), True)
            writer.writerow([int(phase[k]), repr(float(balance[k])), repr(float(floor[k])),
                             repr(float(tick_value[k])), repr(float(commission[k])), int(dll_on[k]),
                             repr(float(dll[k])), repr(float(dll_buffer[k])), repr(float(risk[k])),
                             repr(float(target[k])), stop, tgt])
    R.DLL_ENABLED, R.DAILY_LOSS_LIMIT, R.DLL_BUFFER = saved


def main():
    sessions_reference(HERE / "sessions_ref.csv")
    brackets_reference(HERE / "brackets_ref.csv")
    print("references written in", HERE)


if __name__ == "__main__":
    main()
