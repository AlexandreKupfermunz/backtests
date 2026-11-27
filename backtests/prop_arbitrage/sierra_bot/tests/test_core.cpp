// test_core.cpp: tests of lucid_core.h against the Python references.
// Build: g++ -std=c++17 -O2 -I../src test_core.cpp -o test_core && ./test_core

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include "lucid_core.h"

using namespace lucid;

static int g_failures = 0;

static void Check(bool ok, const std::string& name)
{
    if (ok)
    {
        std::printf("OK   %s\n", name.c_str());
    }
    else
    {
        std::printf("FAIL %s\n", name.c_str());
        g_failures = g_failures + 1;
    }
}

static std::vector<std::string> Split(const std::string& line)
{
    std::vector<std::string> out;
    std::stringstream ss(line);
    std::string item;
    while (std::getline(ss, item, ','))
    {
        out.push_back(item);
    }
    return out;
}

static AccountTimes TimesFor(const std::string& name)
{
    AccountTimes t;
    t.box_minutes = 30;
    t.entry_limit_minutes = 120;
    if (name == "NQ_US")
    {
        t.open_minute = 9 * 60 + 30; t.open_zone = ZONE_NEW_YORK;
        t.cut_minute = 15 * 60 + 55; t.cut_zone = ZONE_NEW_YORK;
    }
    else if (name == "NQ_ASIA")
    {
        t.open_minute = 9 * 60 + 30; t.open_zone = ZONE_SHANGHAI;
        t.cut_minute = 8 * 60 + 45; t.cut_zone = ZONE_BRUSSELS;
    }
    else if (name == "GC_US")
    {
        t.open_minute = 8 * 60 + 20; t.open_zone = ZONE_NEW_YORK;
        t.cut_minute = 15 * 60 + 55; t.cut_zone = ZONE_NEW_YORK;
    }
    else if (name == "CL_US")
    {
        t.open_minute = 9 * 60; t.open_zone = ZONE_NEW_YORK;
        t.cut_minute = 15 * 60 + 55; t.cut_zone = ZONE_NEW_YORK;
    }
    else
    {
        t.open_minute = 9 * 60; t.open_zone = ZONE_SHANGHAI;
        t.cut_minute = 8 * 60 + 45; t.cut_zone = ZONE_BRUSSELS;
    }
    return t;
}

static void TestSessions(const char* path)
{
    std::ifstream in(path);
    std::string line;
    std::getline(in, line);
    long rows = 0;
    long bad = 0;
    long skipped_calendar = 0;
    while (std::getline(in, line))
    {
        std::vector<std::string> f = Split(line);
        AccountTimes t = TimesFor(f[0]);
        i64 key = std::atoll(f[1].c_str());
        Session s = BuildSession(t, DaysFromKey(key));
        rows = rows + 1;
        if (s.holiday)
        {
            skipped_calendar = skipped_calendar + 1;
            continue;
        }
        i64 box = std::atoll(f[2].c_str());
        i64 open = std::atoll(f[3].c_str());
        i64 limit = std::atoll(f[4].c_str());
        i64 cut = std::atoll(f[5].c_str());
        if (s.half_day)
        {
            i64 half = LocalToUtc(ZONE_NEW_YORK, DaysFromKey(key) * DAY + HALF_DAY_CUT_MINUTE_NY * 60);
            if (half < cut)
            {
                cut = half;
            }
        }
        if (s.box_start_utc != box || s.open_utc != open || s.entry_limit_utc != limit || s.cut_utc != cut)
        {
            if (bad < 5)
            {
                std::printf("  gap %s %lld : box %lld/%lld open %lld/%lld cut %lld/%lld\n", f[0].c_str(), key,
                            s.box_start_utc, box, s.open_utc, open, s.cut_utc, cut);
            }
            bad = bad + 1;
        }
    }
    std::printf("  %ld rows, %ld US holidays skipped\n", rows, skipped_calendar);
    Check(rows > 15000 && bad == 0, "hours of the 5 accounts 2024-2035 == zoneinfo");
}

static void TestBrackets(const char* path)
{
    std::ifstream in(path);
    std::string line;
    std::getline(in, line);
    long rows = 0;
    long bad = 0;
    while (std::getline(in, line))
    {
        std::vector<std::string> f = Split(line);
        Phase phase = (Phase)std::atoi(f[0].c_str());
        double balance = std::atof(f[1].c_str());
        double floor_value = std::atof(f[2].c_str());
        double tick_value = std::atof(f[3].c_str());
        double commission = std::atof(f[4].c_str());
        BracketParams p;
        p.dll_enabled = (std::atoi(f[5].c_str()) != 0);
        p.daily_loss_limit = std::atof(f[6].c_str());
        p.dll_buffer = std::atof(f[7].c_str());
        p.risk = std::atof(f[8].c_str());
        p.target = std::atof(f[9].c_str());
        int stop = std::atoi(f[10].c_str());
        int target = std::atoi(f[11].c_str());
        Bracket b = ComputeBracket(phase, balance, floor_value, tick_value, commission, p);
        rows = rows + 1;
        if (b.stop_ticks != stop || b.target_ticks != target)
        {
            bad = bad + 1;
        }
    }
    std::printf("  %ld states tested\n", rows);
    Check(rows == 20000 && bad == 0, "brackets == lib/montecarlo_v2.py (20 000 states, DLL ON and OFF)");
}

static void TestCalendar()
{
    // Holidays seen in the NQ data (session ended before 13:00 NY, results/split.json)
    // + days missing from the data (Good Friday, Christmas, New Year).
    const char* expected_holidays[] = {
        "20240329", "20240527", "20240619", "20240704", "20240902", "20241128", "20241225",
        "20250101", "20250120", "20250217", "20250418", "20250526", "20250619", "20250704",
        "20250901", "20251127", "20251225", "20260101", "20260119", "20260216", "20260403",
        "20260525", "20260619", "20260703", "20260907", "20261126"};
    const char* expected_half[] = {"20240703", "20241129", "20241224", "20250703", "20251128", "20251224"};
    std::set<i64> holidays;
    std::set<i64> halves;
    for (i64 d = DaysFromCivil(2024, 3, 4); d <= DaysFromCivil(2026, 11, 26); d++)
    {
        if (IsUsHoliday(d) && Weekday(d) != 0 && Weekday(d) != 6)
        {
            holidays.insert(DateKey(d));
        }
        if (IsUsHalfDay(d))
        {
            halves.insert(DateKey(d));
        }
    }
    std::set<i64> want_h;
    for (const char* k : expected_holidays)
    {
        want_h.insert(std::atoll(k));
    }
    std::set<i64> want_half;
    for (const char* k : expected_half)
    {
        want_half.insert(std::atoll(k));
    }
    for (i64 k : holidays)
    {
        if (want_h.count(k) == 0)
        {
            std::printf("  extra holiday: %lld\n", k);
        }
    }
    for (i64 k : want_h)
    {
        if (holidays.count(k) == 0)
        {
            std::printf("  missing holiday: %lld\n", k);
        }
    }
    Check(holidays == want_h, "US holidays 2024-2026 == Sierra data");
    Check(halves == want_half, "US half sessions 2024-2026 == Sierra data");
}

static void TestSelectSession()
{
    AccountTimes asia = TimesFor("NQ_ASIA");
    // Tuesday 1 December 2026 22:00 NY = in the middle of the trade of the Shanghai session of Wednesday 2
    i64 now = LocalToUtc(ZONE_NEW_YORK, DaysFromCivil(2026, 12, 1) * DAY + 22 * HOUR);
    bool current = false;
    Session s = SelectSession(asia, now, current);
    Check(current && DateKey(s.session_days) == 20261202, "current Asia session that crosses NY midnight");
    i64 open_ny = UtcToLocal(ZONE_NEW_YORK, s.open_utc);
    i64 cut_ny = UtcToLocal(ZONE_NEW_YORK, s.cut_utc);
    Check((open_ny % DAY) == 20 * HOUR + 30 * 60, "open NQ China winter = 20:30 NY");
    Check((cut_ny % DAY) == 2 * HOUR + 45 * 60, "cut NQ China winter = 02:45 NY");
    // mismatch week of March 2027
    Session m = BuildSession(asia, DaysFromCivil(2027, 3, 16));
    Check((UtcToLocal(ZONE_NEW_YORK, m.cut_utc) % DAY) == 3 * HOUR + 45 * 60, "cut in mismatch week = 03:45 NY");
    Check((UtcToLocal(ZONE_NEW_YORK, m.open_utc) % DAY) == 21 * HOUR + 30 * 60, "open in mismatch week = 21:30 NY");
    // Saturday: no session, the next one is Monday
    AccountTimes us = TimesFor("NQ_US");
    i64 saturday = LocalToUtc(ZONE_NEW_YORK, DaysFromCivil(2026, 12, 5) * DAY + 12 * HOUR);
    Session n = SelectSession(us, saturday, current);
    Check(!current && DateKey(n.session_days) == 20261207, "weekend -> next session Monday");
}

static void TestLucid()
{
    double floor_value = 48000.0;
    double highest = 50000.0;
    bool locked = false;
    UpdateFloorEndOfDay(51000.0, floor_value, highest, locked);
    Check(floor_value == 49000.0 && !locked, "floor follows the highest close");
    UpdateFloorEndOfDay(50500.0, floor_value, highest, locked);
    Check(floor_value == 49000.0, "floor never goes down");
    UpdateFloorEndOfDay(52100.0, floor_value, highest, locked);
    Check(floor_value == 50100.0 && locked, "lock at 50 100");
    Check(EvalPassed(53000.0, 1200.0), "eval passed");
    Check(!EvalPassed(53000.0, 1300.0), "consistance 40 %");
    Check(PayoutAmount(55100.0) == 2000.0, "payout capped");
    Check(PayoutAmount(50900.0) == 0.0, "payout below the minimum");
    BracketParams p;
    p.dll_enabled = true;
    p.daily_loss_limit = DEFAULT_DAILY_LOSS_LIMIT;
    p.dll_buffer = DEFAULT_DLL_BUFFER;
    p.risk = 1100.0;
    p.target = 1200.0;
    Bracket b = ComputeBracket(PHASE_EVAL, 50000.0, 48000.0, 5.0, 3.5, p);
    Check(b.stop_ticks == 218 && b.target_ticks == 240, "eval 1 NQ at the start with DLL: stop 218 ticks (54.5 pts), target 240 ticks");
    Check(b.risk_dollars <= 1100.0, "eval max loss <= DLL - buffer");
    p.dll_enabled = false;
    p.risk = 2000.0;
    b = ComputeBracket(PHASE_EVAL, 50000.0, 48000.0, 5.0, 3.5, p);
    Check(b.stop_ticks == 388 && b.target_ticks == 240, "eval 1 NQ without DLL, risk 2000: old bracket 388 / 240");
    p.dll_enabled = true;
    p.risk = 1100.0;
    p.target = 5100.0;
    b = ComputeBracket(PHASE_FUNDED_1, 50000.0, 48000.0, 5.0, 3.5, p);
    Check(b.stop_ticks == 218 && b.target_ticks == 1020, "phase 1 1 NQ: stop capped by the DLL, target = everything missing");
    p.risk = 300.0;
    p.target = 300.0;
    b = ComputeBracket(PHASE_FUNDED_2, 55100.0, 50100.0, 0.5, 1.0, p);
    Check(b.stop_ticks == 597 && b.target_ticks == 602, "phase 2 1 MNQ : 300 $ / 300 $ nets");
}

int main(int argc, char** argv)
{
    const char* folder = ".";
    if (argc > 1)
    {
        folder = argv[1];
    }
    std::string sessions = std::string(folder) + "/sessions_ref.csv";
    std::string brackets = std::string(folder) + "/brackets_ref.csv";
    TestSessions(sessions.c_str());
    TestBrackets(brackets.c_str());
    TestCalendar();
    TestSelectSession();
    TestLucid();
    std::printf("\n");
    if (g_failures == 0)
    {
        std::printf("ALL TESTS PASS\n");
        return 0;
    }
    std::printf("%d FAILURE(S)\n", g_failures);
    return 1;
}
