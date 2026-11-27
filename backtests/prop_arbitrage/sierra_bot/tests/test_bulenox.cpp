// test_bulenox.cpp: tests of bulenox_rules.h (Bulenox 50K EOD rules and brackets).
// Build: g++ -std=c++17 -O2 -I../src test_bulenox.cpp -o test_bulenox && ./test_bulenox

#include <cstdio>
#include <string>

#include "bulenox_rules.h"

using namespace bulenox;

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

static BracketParams Params(double risk, double target)
{
    BracketParams p;
    p.dll_enabled = true;
    p.daily_loss_limit = DEFAULT_DAILY_LOSS_LIMIT;
    p.dll_buffer = DEFAULT_DLL_BUFFER;
    p.risk = risk;
    p.target = target;
    return p;
}

static void TestFloor()
{
    // qualification: the floor trails, never locked
    double floor_value = StartFloor();
    double highest = START_BALANCE;
    bool locked = false;
    Check(floor_value == 47500.0, "starting floor 47 500");
    UpdateFloorEndOfDay(51000.0, floor_value, highest, locked, false);
    Check(floor_value == 48500.0 && !locked, "eval: floor = highest close - 2 500");
    UpdateFloorEndOfDay(50500.0, floor_value, highest, locked, false);
    Check(floor_value == 48500.0, "eval: the floor never goes down");
    UpdateFloorEndOfDay(52800.0, floor_value, highest, locked, false);
    Check(floor_value == 50300.0 && !locked, "eval: no lock at 50 100 (close 52 800 -> 50 300)");

    // Master: lock at 50 100 from a close at 52 600
    floor_value = StartFloor();
    highest = START_BALANCE;
    locked = false;
    UpdateFloorEndOfDay(52599.0, floor_value, highest, locked, true);
    Check(floor_value == 50099.0 && !locked, "Master: 52 599 -> not locked yet");
    UpdateFloorEndOfDay(53000.0, floor_value, highest, locked, true);
    Check(floor_value == 50100.0 && locked, "Master: close >= 52 600 -> floor locked at 50 100");
    UpdateFloorEndOfDay(56000.0, floor_value, highest, locked, true);
    Check(floor_value == 50100.0, "Master: the locked floor does not go up anymore");
}

static void TestRules()
{
    Check(EvalPassed(53000.0), "eval passed at +3 000");
    Check(!EvalPassed(52999.0), "eval not passed at +2 999");
    Check(MaxContracts(49000.0) == 2, "scaling: at a loss -> 2");
    Check(MaxContracts(51500.0) == 2, "scaling : +1 500 -> 2");
    Check(MaxContracts(51501.0) == 4, "scaling : +1 501 -> 4");
    Check(MaxContracts(54000.0) == 4, "scaling : +4 000 -> 4");
    Check(MaxContracts(54001.0) == 7, "scaling : +4 001 -> 7");
    Check(!DllRemoved(PHASE_EVAL, true), "DLL kept in eval");
    Check(!DllRemoved(PHASE_MASTER, false), "DLL kept on the Master before the lock");
    Check(DllRemoved(PHASE_MASTER, true), "DLL removed on the locked Master");
}

static void TestBrackets()
{
    BracketParams eval = Params(1000.0, 3000.0);
    // 1 NQ : tick 5 $, commission aller-retour 2 x 2,87
    Bracket b = ComputeBracket(PHASE_EVAL, 50000.0, 47500.0, 5.0, 5.74, eval);
    Check(b.stop_ticks == 197 && b.target_ticks == 602, "eval NQ_US 1 NQ: stop 197 ticks, target 602 ticks");
    Check(b.risk_dollars <= 1000.0, "eval: max loss <= DLL - buffer");
    Check(50000.0 + b.target_dollars >= 53000.0, "eval: the target really passes the eval (not 2 999.26 $)");
    // 2 NQ
    b = ComputeBracket(PHASE_EVAL, 50000.0, 47500.0, 10.0, 11.48, eval);
    Check(b.stop_ticks == 97 && b.target_ticks == 302, "eval NQ_ASIA 2 NQ: stop 97 ticks, target 302 ticks");
    // 2 GC : tick 20 $, commission 4 x 3,14
    b = ComputeBracket(PHASE_EVAL, 50000.0, 47500.0, 20.0, 12.56, eval);
    Check(b.stop_ticks == 48 && b.target_ticks == 151, "eval GC 2 GC: stop 48 ticks, target 151 ticks");
    // target reduced to what is missing
    b = ComputeBracket(PHASE_EVAL, 52000.0, 49500.0, 5.0, 5.74, eval);
    Check(b.target_ticks == 202 && 52000.0 + b.target_dollars >= 53000.0, "eval: target = what is missing (1 000 $)");
    // stop reduced near the floor: 300 - 50 = 250 $
    b = ComputeBracket(PHASE_EVAL, 47800.0, 47500.0, 5.0, 5.74, eval);
    Check(b.stop_ticks == 47, "eval: stop reduced near the floor");

    BracketParams master = Params(600.0, 600.0);
    b = ComputeBracket(PHASE_MASTER, 50000.0, 47500.0, 5.0, 5.74, master);
    Check(b.stop_ticks == 117 && b.target_ticks == 121, "Master 1 NQ : 600 / 600");
    b = ComputeBracket(PHASE_MASTER, 50000.0, 47500.0, 10.0, 6.28, master);
    Check(b.stop_ticks == 58 && b.target_ticks == 60, "Master 1 GC : 600 / 600");
    Check(b.risk_dollars <= 600.0, "Master: max loss <= 600");
}

int main()
{
    TestFloor();
    TestRules();
    TestBrackets();
    std::printf("\n");
    if (g_failures == 0)
    {
        std::printf("ALL TESTS PASS\n");
        return 0;
    }
    std::printf("%d FAILURE(S)\n", g_failures);
    return 1;
}
