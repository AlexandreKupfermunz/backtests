// lucid_core.h
// Pure logic of the LucidBot bot, without any dependency on Sierra Chart.
// Tested on Linux against Python (zoneinfo and lib/montecarlo.py): see tests/.
//
// Content:
//   1. Civil dates (days since 1970) and weekdays
//   2. Time zones: New York, Shanghai, Brussels (official daylight saving rules)
//   3. Session window of an account (box, open, limit, cut)
//   4. US holidays and half sessions (CME, equities)
//   5. LucidFlex 50K rules and bracket policy (same as lib/montecarlo_v2.py)
//
// Convention: "civil seconds" = seconds since 1970-01-01 00:00 on a
// wall clock (no time zone). "UTC seconds" = real UTC seconds.

#pragma once

#include <cmath>
#include <cstdint>

namespace lucid {

typedef long long i64;

// ---------------------------------------------------------------------------
// 1. Dates civiles
// ---------------------------------------------------------------------------

// Days since 1970-01-01 (algorithm of H. Hinnant)
inline i64 DaysFromCivil(int year, int month, int day)
{
    int y = year;
    if (month <= 2)
    {
        y = y - 1;
    }
    int era = 0;
    if (y >= 0)
    {
        era = y / 400;
    }
    else
    {
        era = (y - 399) / 400;
    }
    int yoe = y - era * 400;
    int mp = 0;
    if (month > 2)
    {
        mp = month - 3;
    }
    else
    {
        mp = month + 9;
    }
    int doy = (153 * mp + 2) / 5 + day - 1;
    int doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return (i64)era * 146097 + doe - 719468;
}

inline void CivilFromDays(i64 z, int& year, int& month, int& day)
{
    z = z + 719468;
    i64 era = 0;
    if (z >= 0)
    {
        era = z / 146097;
    }
    else
    {
        era = (z - 146096) / 146097;
    }
    int doe = (int)(z - era * 146097);
    int yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int y = yoe + (int)era * 400;
    int doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    int mp = (5 * doy + 2) / 153;
    day = doy - (153 * mp + 2) / 5 + 1;
    if (mp < 10)
    {
        month = mp + 3;
    }
    else
    {
        month = mp - 9;
    }
    if (month <= 2)
    {
        y = y + 1;
    }
    year = y;
}

// 0 = dimanche, 1 = lundi, ..., 6 = samedi
inline int Weekday(i64 days)
{
    i64 w = (days + 4) % 7;
    if (w < 0)
    {
        w = w + 7;
    }
    return (int)w;
}

// The n-th 'weekday' of the month (n = 1, 2, ...). Returns days since 1970.
inline i64 NthWeekdayOfMonth(int year, int month, int weekday, int n)
{
    i64 first = DaysFromCivil(year, month, 1);
    int shift = (weekday - Weekday(first) + 7) % 7;
    return first + shift + 7 * (n - 1);
}

// The last 'weekday' of the month.
inline i64 LastWeekdayOfMonth(int year, int month, int weekday)
{
    int next_year = year;
    int next_month = month + 1;
    if (next_month == 13)
    {
        next_month = 1;
        next_year = year + 1;
    }
    i64 last = DaysFromCivil(next_year, next_month, 1) - 1;
    int back = (Weekday(last) - weekday + 7) % 7;
    return last - back;
}

inline i64 DateKey(i64 days)
{
    int y = 0;
    int m = 0;
    int d = 0;
    CivilFromDays(days, y, m, d);
    return (i64)y * 10000 + m * 100 + d;
}

inline i64 DaysFromKey(i64 key)
{
    int y = (int)(key / 10000);
    int m = (int)((key / 100) % 100);
    int d = (int)(key % 100);
    return DaysFromCivil(y, m, d);
}

inline i64 FloorDiv(i64 a, i64 b)
{
    i64 q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0)))
    {
        q = q - 1;
    }
    return q;
}

// ---------------------------------------------------------------------------
// 2. Fuseaux horaires
// ---------------------------------------------------------------------------

enum Zone
{
    ZONE_NEW_YORK = 0,
    ZONE_SHANGHAI = 1,
    ZONE_BRUSSELS = 2
};

const i64 HOUR = 3600;
const i64 DAY = 86400;

// US daylight saving time (since 2007): from the 2nd Sunday of March at 02:00 local (07:00 UTC)
// to the 1st Sunday of November at 02:00 local summer time (06:00 UTC).
inline bool NewYorkIsDst(i64 utc)
{
    int y = 0;
    int m = 0;
    int d = 0;
    CivilFromDays(FloorDiv(utc, DAY), y, m, d);
    i64 start = NthWeekdayOfMonth(y, 3, 0, 2) * DAY + 7 * HOUR;
    i64 end = NthWeekdayOfMonth(y, 11, 0, 1) * DAY + 6 * HOUR;
    if (utc >= start && utc < end)
    {
        return true;
    }
    return false;
}

// EU daylight saving time (since 1996): from the last Sunday of March 01:00 UTC
// to the last Sunday of October 01:00 UTC.
inline bool BrusselsIsDst(i64 utc)
{
    int y = 0;
    int m = 0;
    int d = 0;
    CivilFromDays(FloorDiv(utc, DAY), y, m, d);
    i64 start = LastWeekdayOfMonth(y, 3, 0) * DAY + 1 * HOUR;
    i64 end = LastWeekdayOfMonth(y, 10, 0) * DAY + 1 * HOUR;
    if (utc >= start && utc < end)
    {
        return true;
    }
    return false;
}

// Local - UTC offset in seconds, at a given UTC instant.
inline i64 UtcOffset(Zone zone, i64 utc)
{
    if (zone == ZONE_SHANGHAI)
    {
        return 8 * HOUR;
    }
    if (zone == ZONE_NEW_YORK)
    {
        if (NewYorkIsDst(utc))
        {
            return -4 * HOUR;
        }
        return -5 * HOUR;
    }
    if (BrusselsIsDst(utc))
    {
        return 2 * HOUR;
    }
    return 1 * HOUR;
}

inline i64 UtcToLocal(Zone zone, i64 utc)
{
    return utc + UtcOffset(zone, utc);
}

// Local time -> UTC. Ambiguous or missing hours (Sunday 2 am)
// are never used here: the market is closed.
inline i64 LocalToUtc(Zone zone, i64 local)
{
    if (zone == ZONE_SHANGHAI)
    {
        return local - 8 * HOUR;
    }
    i64 standard = 0;
    i64 summer = 0;
    if (zone == ZONE_NEW_YORK)
    {
        standard = -5 * HOUR;
        summer = -4 * HOUR;
    }
    else
    {
        standard = 1 * HOUR;
        summer = 2 * HOUR;
    }
    i64 guess_summer = local - summer;
    if (UtcOffset(zone, guess_summer) == summer)
    {
        return guess_summer;
    }
    return local - standard;
}

// ---------------------------------------------------------------------------
// 3. Session window of an account
// ---------------------------------------------------------------------------

struct AccountTimes
{
    int open_minute;        // minutes since midnight, in open_zone
    Zone open_zone;
    int cut_minute;         // minutes since midnight, in cut_zone
    Zone cut_zone;
    int box_minutes;        // 30 (strategy A)
    int entry_limit_minutes; // 120
};

struct Session
{
    bool valid;
    i64 session_days;       // date of the session in the time zone of the open (days since 1970)
    i64 box_start_utc;
    i64 open_utc;
    i64 entry_limit_utc;
    i64 cut_utc;
    bool half_day;
    bool holiday;
};

// US holidays (equity market / CME equity): see section 4.
inline bool IsUsHoliday(i64 days);
inline bool IsUsHalfDay(i64 days);

const int HALF_DAY_CUT_MINUTE_NY = 13 * 60 + 10;   // 13:10 NY (5 min before 13:15)

inline Session BuildSession(const AccountTimes& t, i64 session_days)
{
    Session s;
    s.valid = true;
    s.session_days = session_days;
    s.half_day = false;
    s.holiday = false;

    i64 open_local = session_days * DAY + (i64)t.open_minute * 60;
    s.open_utc = LocalToUtc(t.open_zone, open_local);
    s.box_start_utc = s.open_utc - (i64)t.box_minutes * 60;
    s.entry_limit_utc = s.open_utc + (i64)t.entry_limit_minutes * 60;

    // the cut is on the same civil day as the open, in the time zone of the cut
    i64 open_in_cut_zone = UtcToLocal(t.cut_zone, s.open_utc);
    i64 cut_day = FloorDiv(open_in_cut_zone, DAY);
    i64 cut_local = cut_day * DAY + (i64)t.cut_minute * 60;
    s.cut_utc = LocalToUtc(t.cut_zone, cut_local);
    if (s.cut_utc <= s.open_utc)
    {
        s.cut_utc = LocalToUtc(t.cut_zone, cut_local + DAY);
    }

    int wd = Weekday(session_days);
    if (wd == 0 || wd == 6)
    {
        s.valid = false;
    }

    // US calendar only for the accounts that open in New York
    if (t.open_zone == ZONE_NEW_YORK)
    {
        if (IsUsHoliday(session_days))
        {
            s.valid = false;
            s.holiday = true;
        }
        else if (IsUsHalfDay(session_days))
        {
            s.half_day = true;
            i64 half_cut = LocalToUtc(ZONE_NEW_YORK, session_days * DAY + (i64)HALF_DAY_CUT_MINUTE_NY * 60);
            if (half_cut < s.cut_utc)
            {
                s.cut_utc = half_cut;
            }
        }
    }
    return s;
}

// The session that concerns 'now_utc': the one whose window [box, cut + 1 h]
// contains now, else the next one. Returns the session (valid or not).
inline Session SelectSession(const AccountTimes& t, i64 now_utc, bool& is_current)
{
    i64 today = FloorDiv(UtcToLocal(t.open_zone, now_utc), DAY);
    is_current = false;
    Session next;
    next.valid = false;
    for (i64 d = today - 1; d <= today + 4; d++)
    {
        Session s = BuildSession(t, d);
        if (!s.valid)
        {
            continue;
        }
        if (now_utc >= s.box_start_utc && now_utc < s.cut_utc + HOUR)
        {
            is_current = true;
            return s;
        }
        if (s.box_start_utc > now_utc)
        {
            if (!next.valid)
            {
                next = s;
            }
        }
    }
    return next;
}

// ---------------------------------------------------------------------------
// 4. US holidays and half sessions
// ---------------------------------------------------------------------------

inline i64 EasterSunday(int year)
{
    int a = year % 19;
    int b = year / 100;
    int c = year % 100;
    int d = b / 4;
    int e = b % 4;
    int f = (b + 8) / 25;
    int g = (b - f + 1) / 3;
    int h = (19 * a + b - d - g + 15) % 30;
    int i = c / 4;
    int k = c % 4;
    int l = (32 + 2 * e + 2 * i - h - k) % 7;
    int m = (a + 11 * h + 22 * l) / 451;
    int month = (h + l - 7 * m + 114) / 31;
    int day = ((h + l - 7 * m + 114) % 31) + 1;
    return DaysFromCivil(year, month, day);
}

// Fixed holiday, moved to Friday if it falls on a Saturday, to Monday on a Sunday.
inline i64 ObservedFixed(int year, int month, int day)
{
    i64 d = DaysFromCivil(year, month, day);
    int wd = Weekday(d);
    if (wd == 6)
    {
        return d - 1;
    }
    if (wd == 0)
    {
        return d + 1;
    }
    return d;
}

inline bool IsUsHoliday(i64 days)
{
    int y = 0;
    int m = 0;
    int d = 0;
    CivilFromDays(days, y, m, d);
    // New Year: not moved to 31 December if it falls on a Saturday
    i64 new_year = DaysFromCivil(y, 1, 1);
    if (Weekday(new_year) == 0)
    {
        new_year = new_year + 1;
    }
    if (days == new_year)
    {
        return true;
    }
    if (days == NthWeekdayOfMonth(y, 1, 1, 3))
    {
        return true;   // Martin Luther King
    }
    if (days == NthWeekdayOfMonth(y, 2, 1, 3))
    {
        return true;   // Presidents Day
    }
    if (days == EasterSunday(y) - 2)
    {
        return true;   // Vendredi saint
    }
    if (days == LastWeekdayOfMonth(y, 5, 1))
    {
        return true;   // Memorial Day
    }
    if (y >= 2022 && days == ObservedFixed(y, 6, 19))
    {
        return true;   // Juneteenth
    }
    if (days == ObservedFixed(y, 7, 4))
    {
        return true;   // Independence Day
    }
    if (days == NthWeekdayOfMonth(y, 9, 1, 1))
    {
        return true;   // Labor Day
    }
    if (days == NthWeekdayOfMonth(y, 11, 4, 4))
    {
        return true;   // Thanksgiving
    }
    if (days == ObservedFixed(y, 12, 25))
    {
        return true;   // Noël
    }
    return false;
}

inline bool IsUsHalfDay(i64 days)
{
    if (IsUsHoliday(days))
    {
        return false;
    }
    int wd = Weekday(days);
    if (wd == 0 || wd == 6)
    {
        return false;
    }
    int y = 0;
    int m = 0;
    int d = 0;
    CivilFromDays(days, y, m, d);
    if (m == 7 && d == 3)
    {
        return true;
    }
    if (days == NthWeekdayOfMonth(y, 11, 4, 4) + 1)
    {
        return true;   // day after Thanksgiving
    }
    if (m == 12 && d == 24)
    {
        return true;
    }
    return false;
}

// ---------------------------------------------------------------------------
// 5. LucidFlex 50K rules and policy (same as lib/lucid_rules.py and lib/montecarlo_v2.py)
// ---------------------------------------------------------------------------

const double START_BALANCE = 50000.0;
const double TRAILING_DRAWDOWN = 2000.0;
const double LOCK_TRIGGER_PROFIT = 2100.0;
const double LOCK_FLOOR_PROFIT = 100.0;
const double EVAL_TARGET_PROFIT = 3000.0;
const double EVAL_CONSISTENCY = 0.40;
const double RISK_BUFFER = 50.0;             // the stop stays at least 50 $ above the floor
const double FUNDED_PHASE1_TARGET_PROFIT = 5100.0;
const double DEFAULT_DAILY_LOSS_LIMIT = 1200.0;   // DLL ON option of the LucidFlex 50K
const double DEFAULT_DLL_BUFFER = 100.0;          // margin below the DLL for slippage
const double PHASE2_VALID_DAY_PROFIT = 150.0;
const int PHASE2_MIN_VALID_DAYS = 5;
const double PAYOUT_SHARE = 0.50;
const double PAYOUT_CAP = 2000.0;
const double PAYOUT_MIN = 500.0;
const int MAX_PAYOUTS = 5;
const int MAX_MINIS = 4;
const int MAX_MICROS = 40;

enum Phase
{
    PHASE_EVAL = 0,
    PHASE_FUNDED_1 = 1,
    PHASE_FUNDED_2 = 2,
    PHASE_STOP = 3
};

inline double LockedFloor()
{
    return START_BALANCE + LOCK_FLOOR_PROFIT;
}

struct Bracket
{
    int stop_ticks;
    int target_ticks;
    double risk_dollars;     // planned max loss: (stop + 1 tick) x value + commissions
    double target_dollars;   // planned net gain at the target
};

// Bracket settings (inputs of the study). Default values = frozen config
// of the backtest (results/policy_final.json).
struct BracketParams
{
    bool dll_enabled;          // DLL option bought at Lucid
    double daily_loss_limit;   // 1 200 $ on the 50K
    double dll_buffer;         // the max loss of a trade stays dll_buffer $ below the DLL
    double risk;               // perte max voulue (stop + 1 tick + commissions), en $
    double target;             // wanted net gain (after commissions), in $
};

inline double DllRiskCap(const BracketParams& p)
{
    if (p.dll_enabled)
    {
        return p.daily_loss_limit - p.dll_buffer;
    }
    return 1.0e12;
}

// tick_value = value of one tick for the total size (e.g. 1 NQ = 5 $, 4 NQ = 20 $)
// commission = round-trip commission for the total size
// Same computation as bracket_one() in lib/montecarlo_v2.py:
//   budget = min(balance - floor - 50, wanted risk, DLL - buffer)
//   stop   = floor((budget - commission) / tick_value) - 1
//   target = floor((target + commission) / tick_value),
//            or ceil((missing + commission) / tick_value) if what is missing is smaller
inline Bracket ComputeBracket(Phase phase, double balance, double floor_value,
                              double tick_value, double commission, const BracketParams& p)
{
    Bracket b;
    b.stop_ticks = 0;
    b.target_ticks = 0;
    double budget = balance - floor_value - RISK_BUFFER;
    if (p.risk < budget)
    {
        budget = p.risk;
    }
    double dll_cap = DllRiskCap(p);
    if (dll_cap < budget)
    {
        budget = dll_cap;
    }
    b.stop_ticks = (int)std::floor((budget - commission) / tick_value) - 1;

    bool has_missing = false;
    double missing = 0.0;
    if (phase == PHASE_EVAL)
    {
        has_missing = true;
        missing = START_BALANCE + EVAL_TARGET_PROFIT - balance;
    }
    else if (phase == PHASE_FUNDED_1)
    {
        has_missing = true;
        missing = START_BALANCE + FUNDED_PHASE1_TARGET_PROFIT - balance;
    }
    if (has_missing && missing < p.target)
    {
        b.target_ticks = (int)std::ceil((missing + commission) / tick_value);
    }
    else
    {
        b.target_ticks = (int)std::floor((p.target + commission) / tick_value);
    }
    b.risk_dollars = (b.stop_ticks + 1) * tick_value + commission;
    b.target_dollars = b.target_ticks * tick_value - commission;
    return b;
}

// Floor at the end of the day (after the trade of the day).
inline void UpdateFloorEndOfDay(double balance, double& floor_value, double& highest_close, bool& locked)
{
    if (balance > highest_close)
    {
        highest_close = balance;
    }
    if (locked)
    {
        floor_value = LockedFloor();
        return;
    }
    if (balance >= START_BALANCE + LOCK_TRIGGER_PROFIT)
    {
        locked = true;
        floor_value = LockedFloor();
        return;
    }
    double trail = highest_close - TRAILING_DRAWDOWN;
    if (trail > floor_value)
    {
        floor_value = trail;
    }
}

inline bool EvalPassed(double balance, double best_day)
{
    double profit = balance - START_BALANCE;
    if (profit < EVAL_TARGET_PROFIT)
    {
        return false;
    }
    if (best_day > EVAL_CONSISTENCY * profit)
    {
        return false;
    }
    return true;
}

inline double PayoutAmount(double balance)
{
    double amount = PAYOUT_SHARE * (balance - START_BALANCE);
    if (amount > PAYOUT_CAP)
    {
        amount = PAYOUT_CAP;
    }
    if (amount < PAYOUT_MIN)
    {
        return 0.0;
    }
    return amount;
}

}  // namespace lucid
