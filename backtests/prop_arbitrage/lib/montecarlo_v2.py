"""Monte Carlo v2 of a LucidFlex 50K account, with a policy per phase and the DLL.

Differences with lib/montecarlo.py (v1, kept as is for the old results):
- the size, the risk and the target of each phase come from a Policy (lib/policy.py);
- the maximum loss of a trade is capped by the DLL (lucid_rules.dll_risk_cap);
- the commissions per side are parameters of the case (else those of lib/contracts.py);
- one step alone can be simulated (eval only, phase 1 only, phase 2 only).

The "risk" covers the stop + 1 tick of slippage + the round-trip commissions:
    stop_ticks = floor((risk - commissions) / value of one tick) - 1
The target is a NET gain (after commissions):
    target_ticks = floor((target + commissions) / value of one tick)
or, if what is missing is smaller than the target:
    target_ticks = ceil((missing + commissions) / value of one tick)
"""
import math

import numpy as np

from lib import contracts
from lib import lucid_rules as R

PHASE_EVAL = 0
PHASE_FUNDED_1 = 1
PHASE_FUNDED_2 = 2
PHASE_DONE = 3

END_ACTIVE = 0
END_EVAL_BROKEN = 1
END_EVAL_TOO_LONG = 2
END_FUNDED_BROKEN = 3
END_FIVE_PAYOUTS = 4
END_FUNDED_TOO_LONG = 5
END_STAGE_DONE = 6


class CaseV2:
    """What the simulation needs for one account and one stream."""

    def __init__(self, symbol, book, pool_long_row, pool_side, flux,
                 commission_mini=None, commission_micro=None):
        self.symbol = symbol
        self.book = book
        self.pool_long_row = np.asarray(pool_long_row, dtype=np.int64)   # -1 = no trade
        self.pool_side = np.asarray(pool_side, dtype=np.int64)
        self.flux = flux
        if flux == "C":
            self.with_costs = False
        else:
            self.with_costs = True
        if commission_mini is None:
            self.commission_mini = contracts.MINI_COMMISSION[symbol]
        else:
            self.commission_mini = float(commission_mini)
        if commission_micro is None:
            self.commission_micro = contracts.MICRO_COMMISSION[symbol]
        else:
            self.commission_micro = float(commission_micro)

    def costs(self, plan):
        """(value of one tick for the size, round-trip commission) of a PhasePlan."""
        tv = contracts.tick_value(self.symbol, plan.kind) * plan.count
        if not self.with_costs:
            return tv, 0.0
        if plan.kind == "mini":
            per_side = self.commission_mini
        else:
            per_side = self.commission_micro
        return tv, 2.0 * per_side * plan.count


def bracket_one(phase, plan, balance, floor, tick_value, commission, with_costs):
    """Scalar version (reference for the C++ bot). Returns (stop_ticks, target_ticks)."""
    if with_costs:
        slip = 1
    else:
        slip = 0
    room = balance - floor - R.RISK_BUFFER
    budget = room
    if plan.risk < budget:
        budget = plan.risk
    if R.dll_risk_cap() < budget:
        budget = R.dll_risk_cap()
    stop_ticks = int(math.floor((budget - commission) / tick_value)) - slip

    if phase == PHASE_EVAL:
        missing = R.START_BALANCE + R.EVAL_TARGET_PROFIT - balance
    elif phase == PHASE_FUNDED_1:
        missing = R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT - balance
    else:
        missing = None
    if phase == PHASE_FUNDED_2 and plan.refill:
        refill = R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT - balance
        goal = plan.target
        if refill > goal:
            goal = refill
        target_ticks = int(math.ceil((goal + commission) / tick_value))
    elif missing is None or missing >= plan.target:
        target_ticks = int(math.floor((plan.target + commission) / tick_value))
    else:
        target_ticks = int(math.ceil((missing + commission) / tick_value))
    return stop_ticks, target_ticks


def _phase_arrays(case, policy, phase):
    """Per simulation: tick value, commission, wanted risk, wanted target, refill."""
    n = len(phase)
    tick_value = np.ones(n)
    commission = np.zeros(n)
    risk = np.zeros(n)
    target = np.zeros(n)
    refill = np.zeros(n, dtype=bool)
    plans = [(PHASE_EVAL, policy.eval), (PHASE_FUNDED_1, policy.phase1), (PHASE_FUNDED_2, policy.phase2)]
    for code, plan in plans:
        m = phase == code
        tv, comm = case.costs(plan)
        tick_value[m] = tv
        commission[m] = comm
        risk[m] = plan.risk
        target[m] = plan.target
        if code == PHASE_FUNDED_2 and plan.refill:
            refill[m] = True
    return tick_value, commission, risk, target, refill


def brackets(phase, balance, floor, tick_value, commission, risk, target, with_costs, refill=None):
    """Vectorised version of bracket_one."""
    if with_costs:
        slip = 1
    else:
        slip = 0
    room = balance - floor - R.RISK_BUFFER
    budget = np.minimum(np.minimum(room, risk), R.dll_risk_cap())
    stop_ticks = np.floor((budget - commission) / tick_value).astype(np.int64) - slip

    missing = np.full(len(phase), np.inf)
    m = phase == PHASE_EVAL
    missing[m] = R.START_BALANCE + R.EVAL_TARGET_PROFIT - balance[m]
    m = phase == PHASE_FUNDED_1
    missing[m] = R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT - balance[m]
    capped = missing >= target
    t_cap = np.floor((target + commission) / tick_value)
    safe_missing = np.where(capped, 0.0, missing)
    t_missing = np.ceil((safe_missing + commission) / tick_value)
    target_ticks = np.where(capped, t_cap, t_missing).astype(np.int64)
    if refill is not None and refill.any():
        goal = np.maximum(R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT - balance, target)
        t_refill = np.ceil((goal + commission) / tick_value).astype(np.int64)
        target_ticks = np.where(refill, t_refill, target_ticks)
    return stop_ticks, target_ticks


def simulate(case, policy, sampler, n_sims, rng, start_phase=PHASE_EVAL, stop_at_phase=None,
             max_steps=None):
    """Simulates n_sims accounts. stop_at_phase: the step stops (success) when entering this phase."""
    if max_steps is None:
        max_steps = R.MAX_EVAL_DAYS + R.MAX_FUNDED_DAYS
    phase = np.full(n_sims, start_phase, dtype=np.int64)
    balance = np.full(n_sims, R.START_BALANCE)
    floor = np.full(n_sims, R.initial_floor())
    highest = np.full(n_sims, R.START_BALANCE)
    locked = np.zeros(n_sims, dtype=bool)
    best_day = np.zeros(n_sims)
    eval_days = np.zeros(n_sims, dtype=np.int64)
    funded_days = np.zeros(n_sims, dtype=np.int64)
    passed = np.zeros(n_sims, dtype=bool)
    reached_phase2 = np.zeros(n_sims, dtype=bool)
    payouts = np.zeros(n_sims, dtype=np.int64)
    payout_sum = np.zeros(n_sims)
    valid_days = np.zeros(n_sims, dtype=np.int64)
    cycle_start = np.zeros(n_sims)
    end_reason = np.zeros(n_sims, dtype=np.int64)
    trades = np.zeros(n_sims, dtype=np.int64)
    dll_hits = np.zeros(n_sims, dtype=np.int64)       # trades that lose more than the DLL (gap)
    worst_trade = np.zeros(n_sims)

    if start_phase == PHASE_FUNDED_1:
        passed[:] = True
    if start_phase == PHASE_FUNDED_2:
        passed[:] = True
        reached_phase2[:] = True
        balance[:] = R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT
        highest[:] = balance
        floor[:] = R.locked_floor()
        locked[:] = True
        cycle_start[:] = balance

    for step in range(max_steps):
        day = sampler.next()
        active = phase != PHASE_DONE
        if not active.any():
            break
        long_row = case.pool_long_row[day]
        has_trade = active & (long_row >= 0)

        # trade direction: real (A) or drawn at random (B, C)
        if case.flux == "A":
            side = case.pool_side[day]
        else:
            side = np.where(rng.random(n_sims) < 0.5, 1, -1)
        row = np.where(side == 1, long_row, long_row + 1)

        tick_value, commission, risk, target, refill = _phase_arrays(case, policy, phase)
        stop_ticks, target_ticks = brackets(phase, balance, floor, tick_value, commission,
                                            risk, target, case.with_costs, refill)

        # not enough room for a stop of at least 1 tick: the account is lost
        no_room = active & (stop_ticks < 1)
        trade_now = has_trade & (~no_room) & (target_ticks >= 1)

        pnl = np.zeros(n_sims)
        if trade_now.any():
            idx = np.flatnonzero(trade_now)
            _, ticks, _ = case.book.query(row[idx], stop_ticks[idx], target_ticks[idx], case.with_costs)
            pnl[idx] = ticks * tick_value[idx] - commission[idx]
        balance = balance + pnl
        trades[trade_now] += 1
        if R.DLL_ENABLED:
            dll_hits[trade_now & (pnl <= -R.DAILY_LOSS_LIMIT)] += 1
        worst_trade = np.minimum(worst_trade, pnl)

        # the account breaks if the balance touches the floor
        broken = active & ((balance <= floor) | no_room)
        in_eval = active & (phase == PHASE_EVAL)
        in_funded = active & ((phase == PHASE_FUNDED_1) | (phase == PHASE_FUNDED_2))
        eval_days[in_eval] += 1
        funded_days[in_funded] += 1

        m = broken & in_eval
        phase[m] = PHASE_DONE
        end_reason[m] = END_EVAL_BROKEN
        m = broken & in_funded
        phase[m] = PHASE_DONE
        end_reason[m] = END_FUNDED_BROKEN
        alive = active & (~broken)

        # end of day: floor
        new_high = np.maximum(highest, balance)
        trigger = balance >= R.START_BALANCE + R.LOCK_TRIGGER_PROFIT
        lock_now = alive & (locked | trigger)
        trail = np.maximum(floor, new_high - R.TRAILING_DRAWDOWN)
        floor = np.where(lock_now, R.locked_floor(), np.where(alive, trail, floor))
        locked = locked | lock_now
        highest = np.where(alive, new_high, highest)

        # eval: best day, success
        m = alive & (phase == PHASE_EVAL)
        best_day[m] = np.maximum(best_day[m], pnl[m])
        profit = balance - R.START_BALANCE
        ok = m & (profit >= R.EVAL_TARGET_PROFIT) & (best_day <= R.EVAL_CONSISTENCY * profit)
        if ok.any():
            passed[ok] = True
            phase[ok] = PHASE_FUNDED_1
            balance[ok] = R.START_BALANCE
            floor[ok] = R.initial_floor()
            highest[ok] = R.START_BALANCE
            locked[ok] = False
            if stop_at_phase == PHASE_FUNDED_1:
                phase[ok] = PHASE_DONE
                end_reason[ok] = END_STAGE_DONE
        too_long = m & (~ok) & (eval_days >= R.MAX_EVAL_DAYS)
        phase[too_long] = PHASE_DONE
        end_reason[too_long] = END_EVAL_TOO_LONG

        # phase 2: valid days (state BEFORE a possible switch 1 -> 2 that day)
        was_phase2 = alive & (phase == PHASE_FUNDED_2)
        good_day = was_phase2 & (pnl >= R.PHASE2_VALID_DAY_PROFIT)
        valid_days[good_day] += 1

        # phase 1 -> phase 2 (the day of the switch does not count as a valid day)
        m = alive & (phase == PHASE_FUNDED_1) & (balance >= R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT)
        if m.any():
            phase[m] = PHASE_FUNDED_2
            reached_phase2[m] = True
            valid_days[m] = 0
            cycle_start[m] = balance[m]
            if stop_at_phase == PHASE_FUNDED_2:
                phase[m] = PHASE_DONE
                end_reason[m] = END_STAGE_DONE

        cycle_profit = balance - cycle_start
        amount = np.minimum(R.PAYOUT_SHARE * (balance - R.START_BALANCE), R.PAYOUT_CAP)
        can_pay = was_phase2 & (valid_days >= R.PHASE2_MIN_VALID_DAYS) & (cycle_profit > 0) & (amount >= R.PAYOUT_MIN)
        if can_pay.any():
            balance[can_pay] -= amount[can_pay]
            payout_sum[can_pay] += amount[can_pay]
            payouts[can_pay] += 1
            locked[can_pay] = True
            floor[can_pay] = R.locked_floor()
            valid_days[can_pay] = 0
            cycle_start[can_pay] = balance[can_pay]
            finished = can_pay & (payouts >= R.MAX_PAYOUTS)
            phase[finished] = PHASE_DONE
            end_reason[finished] = END_FIVE_PAYOUTS
        too_long = alive & in_funded & (phase != PHASE_DONE) & (funded_days >= R.MAX_FUNDED_DAYS)
        phase[too_long] = PHASE_DONE
        end_reason[too_long] = END_FUNDED_TOO_LONG

    return {"passed": passed, "reached_phase2": reached_phase2, "payouts": payouts,
            "payout_sum": payout_sum, "eval_days": eval_days, "funded_days": funded_days,
            "end_reason": end_reason, "trades": trades, "dll_hits": dll_hits,
            "worst_trade": worst_trade}


def summarize(result):
    trader = R.TRADER_SPLIT * result["payout_sum"]
    net = trader - R.EVAL_PRICE
    n = len(net)
    if result["passed"].any():
        funded_days = float(result["funded_days"][result["passed"]].mean())
    else:
        funded_days = float("nan")
    total_trades = int(result["trades"].sum())
    if total_trades > 0:
        dll_rate = float(result["dll_hits"].sum()) / total_trades
    else:
        dll_rate = 0.0
    out = {
        "n_sims": n,
        "p_pass_eval": float(result["passed"].mean()),
        "p_reach_phase2": float(result["reached_phase2"].mean()),
        "p_at_least_one_payout": float((result["payouts"] >= 1).mean()),
        "mean_payouts_count": float(result["payouts"].mean()),
        "mean_trader_payout": float(trader.mean()),
        "ev_per_eval": float(net.mean()),
        "ev_se": float(net.std(ddof=1) / np.sqrt(n)),
        "mean_eval_days": float(result["eval_days"].mean()),
        "mean_funded_days_if_passed": funded_days,
        "dll_hit_rate_per_trade": dll_rate,
        "worst_trade": float(result["worst_trade"].min()),
    }
    return out
