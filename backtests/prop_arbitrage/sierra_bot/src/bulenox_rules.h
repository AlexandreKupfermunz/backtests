// bulenox_rules.h
// Bulenox 50K EOD rules (Option 2) and bracket computation, without any dependency on Sierra Chart.
// Dates, time zones and sessions come from lucid_core.h (already tested).
// Tested by tests/test_bulenox.cpp.
//
// Rules (official Bulenox page, pasted by Alexandre on 28 November 2026):
//   - end of day drawdown 2 500 $: floor = highest close - 2 500 $;
//   - Master only: from a close at 52 600 $, floor locked at 50 100 $ forever;
//     in qualification, the floor always trails (no lock);
//   - qualification: target +3 000 $, no consistency rule, no minimum number of days;
//   - daily loss limit 1 100 $ (soft: no more trading until the next session),
//     removed on the Master when the floor is locked;
//   - 50K scaling plan: profit <= 1 500 $: 2 contracts; <= 4 000 $: 4; above: 7.

#pragma once

#include <cmath>

namespace bulenox {

const double START_BALANCE = 50000.0;
const double EOD_DRAWDOWN = 2500.0;
const double LOCK_TRIGGER_PROFIT = 2600.0;   // Master: close at 52 600 $ ...
const double LOCK_FLOOR_PROFIT = 100.0;      // ... floor locked at 50 100 $
const double EVAL_TARGET_PROFIT = 3000.0;
const double RISK_BUFFER = 50.0;             // the stop stays at least 50 $ above the floor
const double DEFAULT_DAILY_LOSS_LIMIT = 1100.0;
const double DEFAULT_DLL_BUFFER = 100.0;     // margin below the DLL for slippage

enum Phase
{
    PHASE_EVAL = 0,
    PHASE_MASTER = 1,
    PHASE_STOP = 2
};

inline double StartFloor()
{
    return START_BALANCE - EOD_DRAWDOWN;
}

inline double LockedFloor()
{
    return START_BALANCE + LOCK_FLOOR_PROFIT;
}

// 50K scaling plan: max number of contracts (minis) depending on the profit.
inline int MaxContracts(double balance)
{
    double profit = balance - START_BALANCE;
    if (profit <= 1500.0)
    {
        return 2;
    }
    if (profit <= 4000.0)
    {
        return 4;
    }
    return 7;
}

// On the Master, the DLL disappears once the floor is locked.
inline bool DllRemoved(int phase, bool locked)
{
    if (phase == PHASE_MASTER && locked)
    {
        return true;
    }
    return false;
}

struct Bracket
{
    int stop_ticks;
    int target_ticks;
    double risk_dollars;     // planned max loss: (stop + 1 tick) x value + commissions
    double target_dollars;   // planned net gain at the target
};

struct BracketParams
{
    bool dll_enabled;
    double daily_loss_limit;
    double dll_buffer;
    double risk;             // perte max voulue (stop + 1 tick + commissions), en $
    double target;           // wanted net gain (after commissions), in $
};

inline double DllRiskCap(const BracketParams& p)
{
    if (p.dll_enabled)
    {
        return p.daily_loss_limit - p.dll_buffer;
    }
    return 1.0e12;
}

// Same formula as lucid::ComputeBracket:
//   budget   = min(balance - floor - 50, wanted risk, DLL - buffer)
//   stop     = floor((budget - commission) / tick_value) - 1
//   target   = floor((target + commission) / tick_value),
//              or ceil((missing + commission) / tick_value) in EVAL if what is missing is smaller OR EQUAL.
// "or equal" matters here: the eval target (3 000 $) is equal to what is missing at the start.
// With floor, the net gain would be 2 999.26 $ on 1 NQ and the eval would not be passed.
inline Bracket ComputeBracket(Phase phase, double balance, double floor_value,
                              double tick_value, double commission, const BracketParams& p)
{
    Bracket b;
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

    bool use_missing = false;
    double missing = 0.0;
    if (phase == PHASE_EVAL)
    {
        missing = START_BALANCE + EVAL_TARGET_PROFIT - balance;
        if (missing <= p.target)
        {
            use_missing = true;
        }
    }
    if (use_missing)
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
// can_lock = true only on the Master.
inline void UpdateFloorEndOfDay(double balance, double& floor_value, double& highest_close,
                                bool& locked, bool can_lock)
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
    if (can_lock && balance >= START_BALANCE + LOCK_TRIGGER_PROFIT)
    {
        locked = true;
        floor_value = LockedFloor();
        return;
    }
    double trail = highest_close - EOD_DRAWDOWN;
    if (trail > floor_value)
    {
        floor_value = trail;
    }
}

inline bool EvalPassed(double balance)
{
    if (balance - START_BALANCE >= EVAL_TARGET_PROFIT)
    {
        return true;
    }
    return false;
}

}  // namespace bulenox
