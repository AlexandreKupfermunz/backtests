"""Monte Carlo v3: the FUNDED part only, with the day counting done like Lucid.

What changes compared with lib/montecarlo_v2.py (kept intact for the old results):
- a day at +150 $ counts from the start of the funded account, whatever our "phase" (P1 or P2);
- the first cycle starts at 50 000 $ (start of the funded account), not when entering P2;
- we choose what we do after a payout (stay in P2 or go back to P1);
- we choose when we ask for the payout (only in P2, or as soon as Lucid says eligible)
  and from which amount.

With legacy=True, the counting is the one of v2 (to check that v3 == v2).

The eval is not simulated here: it does not depend on the funded policy.
EV per eval = TRADER_SPLIT * P(eval) * E[payouts | funded] - price of the eval.
"""
import numpy as np

from lib import contracts
from lib import lucid_rules as R

MODE_P1 = 1
MODE_P2 = 2
MODE_DONE = 3

AFTER_PAYOUT_P2 = "P2"
AFTER_PAYOUT_P1 = "P1"
PAYOUT_WHEN_P2_ONLY = "P2_ONLY"
PAYOUT_WHEN_ANY = "ANY"


class FundedPolicy:
    """Policy of the funded account.

    p1, p2        : PhasePlan (lib/policy.py). p2.refill = aim for what is missing to reach the goal.
    goal_profit   : profit (above 50 000) that moves from P1 to P2.
    after_payout  : "P2" (stay in P2) or "P1" (go back to P1 while the balance < goal).
    payout_when   : "P2_ONLY" (ask only in P2) or "ANY" (as soon as Lucid says eligible).
    min_payout    : no payout smaller than this amount is requested (Lucid: 500 $).
    legacy        : True = counting of v2 (P2 days only, cycle from the entry in P2).
    """

    def __init__(self, p1, p2, goal_profit=R.FUNDED_PHASE1_TARGET_PROFIT, after_payout=AFTER_PAYOUT_P2,
                 payout_when=PAYOUT_WHEN_P2_ONLY, min_payout=R.PAYOUT_MIN, legacy=False):
        self.p1 = p1
        self.p2 = p2
        self.goal_profit = float(goal_profit)
        self.after_payout = after_payout
        self.payout_when = payout_when
        self.min_payout = float(min_payout)
        self.legacy = bool(legacy)

    def to_dict(self):
        return {"p1": self.p1.to_dict(), "p2": self.p2.to_dict(), "goal_profit": self.goal_profit,
                "after_payout": self.after_payout, "payout_when": self.payout_when,
                "min_payout": self.min_payout, "legacy": self.legacy}


def _plan_costs(case, plan):
    tv = contracts.tick_value(case.symbol, plan.kind) * plan.count
    if not case.with_costs:
        return tv, 0.0
    if plan.kind == "mini":
        per_side = case.commission_mini
    else:
        per_side = case.commission_micro
    return tv, 2.0 * per_side * plan.count


def funded_brackets(mode, balance, floor, tick_value, commission, risk, target, refill, goal, with_costs):
    """Stop and target in ticks (same formula as montecarlo_v2.brackets)."""
    if with_costs:
        slip = 1
    else:
        slip = 0
    room = balance - floor - R.RISK_BUFFER
    budget = np.minimum(np.minimum(room, risk), R.dll_risk_cap())
    stop_ticks = np.floor((budget - commission) / tick_value).astype(np.int64) - slip

    # P1: target = min(target, what is missing to reach the goal)
    missing = np.full(len(mode), np.inf)
    m = mode == MODE_P1
    missing[m] = R.START_BALANCE + goal - balance[m]
    capped = missing >= target
    t_cap = np.floor((target + commission) / tick_value)
    safe_missing = np.where(capped, 0.0, missing)
    t_missing = np.ceil((safe_missing + commission) / tick_value)
    target_ticks = np.where(capped, t_cap, t_missing).astype(np.int64)

    # P2 with refill: aim for max(target, what is missing to reach the goal)
    if refill.any():
        want = np.maximum(R.START_BALANCE + goal - balance, target)
        t_refill = np.ceil((want + commission) / tick_value).astype(np.int64)
        target_ticks = np.where(refill, t_refill, target_ticks)
    return stop_ticks, target_ticks


def simulate_funded(case, policy, sampler, n_sims, rng, max_steps=None):
    """Simulates n_sims funded accounts that start at 50 000 $ (floor 48 000 $)."""
    if max_steps is None:
        max_steps = R.MAX_FUNDED_DAYS
    goal = policy.goal_profit
    mode = np.full(n_sims, MODE_P1, dtype=np.int64)
    balance = np.full(n_sims, R.START_BALANCE)
    floor = np.full(n_sims, R.initial_floor())
    highest = np.full(n_sims, R.START_BALANCE)
    locked = np.zeros(n_sims, dtype=bool)
    funded_days = np.zeros(n_sims, dtype=np.int64)
    valid_days = np.zeros(n_sims, dtype=np.int64)
    if policy.legacy:
        cycle_start = np.zeros(n_sims)       # like v2: set when entering P2
    else:
        cycle_start = np.full(n_sims, R.START_BALANCE)
    reached_p2 = np.zeros(n_sims, dtype=bool)
    payouts = np.zeros(n_sims, dtype=np.int64)
    payout_sum = np.zeros(n_sims)
    broken_end = np.zeros(n_sims, dtype=bool)
    trades = np.zeros(n_sims, dtype=np.int64)
    first_payout_day = np.full(n_sims, -1, dtype=np.int64)

    tv1, comm1 = _plan_costs(case, policy.p1)
    tv2, comm2 = _plan_costs(case, policy.p2)

    for step in range(max_steps):
        day = sampler.next()
        active = mode != MODE_DONE
        if not active.any():
            break
        long_row = case.pool_long_row[day]
        has_trade = active & (long_row >= 0)
        if case.flux == "A":
            side = case.pool_side[day]
        else:
            side = np.where(rng.random(n_sims) < 0.5, 1, -1)
        row = np.where(side == 1, long_row, long_row + 1)

        in_p2 = mode == MODE_P2
        tick_value = np.where(in_p2, tv2, tv1)
        commission = np.where(in_p2, comm2, comm1)
        risk = np.where(in_p2, policy.p2.risk, policy.p1.risk)
        target = np.where(in_p2, policy.p2.target, policy.p1.target)
        refill = in_p2 & policy.p2.refill
        stop_ticks, target_ticks = funded_brackets(mode, balance, floor, tick_value, commission,
                                                   risk, target, refill, goal, case.with_costs)

        no_room = active & (stop_ticks < 1)
        trade_now = has_trade & (~no_room) & (target_ticks >= 1)
        pnl = np.zeros(n_sims)
        if trade_now.any():
            idx = np.flatnonzero(trade_now)
            _, ticks, _ = case.book.query(row[idx], stop_ticks[idx], target_ticks[idx], case.with_costs)
            pnl[idx] = ticks * tick_value[idx] - commission[idx]
        balance = balance + pnl
        trades[trade_now] += 1

        broken = active & ((balance <= floor) | no_room)
        funded_days[active] += 1
        mode[broken] = MODE_DONE
        broken_end[broken] = True
        alive = active & (~broken)

        # end of day: floor (same rules as v2)
        new_high = np.maximum(highest, balance)
        trigger = balance >= R.START_BALANCE + R.LOCK_TRIGGER_PROFIT
        lock_now = alive & (locked | trigger)
        trail = np.maximum(floor, new_high - R.TRAILING_DRAWDOWN)
        floor = np.where(lock_now, R.locked_floor(), np.where(alive, trail, floor))
        locked = locked | lock_now
        highest = np.where(alive, new_high, highest)

        # days at +150 $
        good = alive & (pnl >= R.PHASE2_VALID_DAY_PROFIT)
        if policy.legacy:
            good = good & (mode == MODE_P2)          # state before the switch P1 -> P2
        valid_days[good] += 1

        # P1 -> P2
        m = alive & (mode == MODE_P1) & (balance >= R.START_BALANCE + goal)
        if m.any():
            mode[m] = MODE_P2
            reached_p2[m] = True
            if policy.legacy:
                valid_days[m] = 0
                cycle_start[m] = balance[m]

        # payout
        cycle_profit = balance - cycle_start
        amount = np.minimum(R.PAYOUT_SHARE * (balance - R.START_BALANCE), R.PAYOUT_CAP)
        can_pay = alive & (mode != MODE_DONE) & (valid_days >= R.PHASE2_MIN_VALID_DAYS)
        can_pay = can_pay & (cycle_profit > 0) & (amount >= R.PAYOUT_MIN) & (amount >= policy.min_payout)
        if policy.payout_when == PAYOUT_WHEN_P2_ONLY:
            can_pay = can_pay & (mode == MODE_P2)
        if can_pay.any():
            first = can_pay & (payouts == 0)
            first_payout_day[first] = funded_days[first]
            balance[can_pay] -= amount[can_pay]
            payout_sum[can_pay] += amount[can_pay]
            payouts[can_pay] += 1
            locked[can_pay] = True
            floor[can_pay] = R.locked_floor()
            valid_days[can_pay] = 0
            cycle_start[can_pay] = balance[can_pay]
            if policy.after_payout == AFTER_PAYOUT_P1:
                back = can_pay & (balance < R.START_BALANCE + goal)
                mode[back] = MODE_P1
            finished = can_pay & (payouts >= R.MAX_PAYOUTS)
            mode[finished] = MODE_DONE

        too_long = alive & (mode != MODE_DONE) & (funded_days >= R.MAX_FUNDED_DAYS)
        mode[too_long] = MODE_DONE

    return {"payouts": payouts, "payout_sum": payout_sum, "reached_p2": reached_p2,
            "funded_days": funded_days, "broken": broken_end, "trades": trades,
            "first_payout_day": first_payout_day}


def summarize_funded(result):
    trader = R.TRADER_SPLIT * result["payout_sum"]
    n = len(trader)
    has = result["payouts"] >= 1
    if has.any():
        first_day = float(result["first_payout_day"][has].mean())
    else:
        first_day = float("nan")
    return {
        "n_funded": n,
        "funded_payout": float(trader.mean()),
        "funded_payout_se": float(trader.std(ddof=1) / np.sqrt(n)),
        "p_one_payout": float(has.mean()),
        "mean_payouts": float(result["payouts"].mean()),
        "p_five_payouts": float((result["payouts"] >= R.MAX_PAYOUTS).mean()),
        "mean_funded_days": float(result["funded_days"].mean()),
        "first_payout_day": first_day,
        "mean_trades": float(result["trades"].mean()),
    }
