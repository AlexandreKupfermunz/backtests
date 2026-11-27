"""Compares the trades of the bot in Replay with the backtest (side and entry time).

Usage (from prop_arbitrage/):
    python3 sierra_bot/tests/compare_replay.py PATH/log_ACCOUNT.csv NQ_US

The log comes from Sierra: <Data Files Folder>\\LucidBot\\log_<bot>_REPLAY.csv (Replay)
The backtest account: NQ_US, NQ_ASIA, GC_US or GC_ASIA.
"""
import csv
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent.parent / "data_cache"
BRUSSELS = ZoneInfo("Europe/Brussels")
NEW_YORK = ZoneInfo("America/New_York")


def bot_entries(log_path):
    entries = {}
    with open(log_path, newline="", encoding="utf-8", errors="replace") as handle:
        for row in csv.DictReader(handle):
            event = row["event"]
            if event == "ENTRY SENT" or (event.startswith("ENTR") and "ENVOY" in event):   # second form: older French build
                side = 1
                if row["detail"].startswith("SELL") or row["detail"].startswith("VENTE"):   # VENTE = logs of the older French build
                    side = -1
                entries[row["session"]] = (side, row["ny_time"])
            elif event == "NO TRADE" or event == "PAS DE TRADE":
                entries[row["session"]] = (0, "")
    return entries


def backtest_entries(account):
    out = {}
    with open(CACHE / ("days_%s_A.csv" % account), newline="") as handle:
        for row in csv.DictReader(handle):
            key = row["day"].replace("-", "")
            side = int(float(row["side"]))
            ny_time = ""
            if side != 0:
                naive = datetime.utcfromtimestamp(int(float(row["entry_sec"])))
                ny_time = naive.replace(tzinfo=BRUSSELS).astimezone(NEW_YORK).strftime("%H:%M")
            out[key] = (side, ny_time)
    return out


def main():
    log_path = sys.argv[1]
    account = sys.argv[2]
    bot = bot_entries(log_path)
    ref = backtest_entries(account)
    same = 0
    diff = 0
    missing = 0
    for session in sorted(bot):
        if session not in ref:
            missing = missing + 1
            print("%s : not in the backtest (hold-out, holiday or excluded day)" % session)
            continue
        if bot[session] == ref[session]:
            same = same + 1
        else:
            diff = diff + 1
            print("%s : bot %s, backtest %s" % (session, bot[session], ref[session]))
    print("identical: %d, different: %d, missing from the backtest: %d" % (same, diff, missing))


if __name__ == "__main__":
    main()
