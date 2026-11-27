"""Monte Carlo of a LucidFlex 50K account: eval then funded (phase 1, phase 2).

All simulations move forward together, day by day (vectorised).
The rules come from lib/lucid_rules.py. The trading policy:
- eval    : risk = min(balance - floor - 50, 2 000) ; target = min(1 200, missing) ;
- phase 1 : risk = balance - floor - 50 ; target = what is missing to reach +5 100 ;
- phase 2 : stop 300 $ / target 300 $ (stop reduced if the floor is too close).
The "risk" covers the stop + 1 tick of slippage + the commissions: the stop in ticks
is therefore floor((risk - commissions) / value of one tick) - 1.
"""
import numpy as np

from lib import bracket
from lib import contracts
from lib import lucid_rules as R

PHASE_EVAL = 0
PHASE_FUNDED_1 = 1
PHASE_FUNDED_2 = 2
PHASE_DONE = 3


class IndependentBlockSampler:
    """Block bootstrap of 'block' consecutive days (circular), one stream per simulation."""

    def __init__(self, n_pool, n_sims, block, rng):
        self.n_pool = n_pool
        self.block = block
        self.rng = rng
        self.start = rng.integers(0, n_pool, size=n_sims)
        self.pos = np.zeros(n_sims, dtype=np.int64)

    def next(self):
        index = (self.start + self.pos) % self.n_pool
        self.pos = self.pos + 1
        renew = self.pos >= self.block
        n_renew = int(renew.sum())
        if n_renew > 0:
            self.start[renew] = self.rng.integers(0, self.n_pool, size=n_renew)
            self.pos[renew] = 0
        return index


class MappedSampler:
    """Uses common date indices, translated into indices of the pool of one account (-1 = no session)."""

    def __init__(self, date_index_stream, date_to_pool):
        self.stream = date_index_stream
        self.date_to_pool = date_to_pool

    def next(self):
        return self.date_to_pool[self.stream.current]


class SharedDates:
    """One sequence of dates shared by several accounts (block bootstrap)."""

    def __init__(self, n_dates, n_sims, block, rng):
        self.sampler = IndependentBlockSampler(n_dates, n_sims, block, rng)
        self.current = None

    def advance(self):
        self.current = self.sampler.next()


class Case:
    """What the simulation needs for one account, one strategy and one stream."""

    def __init__(self, symbol, book, pool_long_row, pool_side, sizes, flux):
        self.symbol = symbol
        self.book = book
        self.pool_long_row = np.asarray(pool_long_row, dtype=np.int64)   # -1 = no trade
        self.pool_side = np.asarray(pool_side, dtype=np.int64)
        self.sizes = sizes            # {"eval": n minis, "phase1": n minis, "phase2": n micros}
        self.flux = flux              # "A", "B" or "C"
        if flux == "C":
            self.with_costs = False
        else:
            self.with_costs = True


def _size_arrays(case, phase):
    """Value of one tick (for the size) and round-trip commission, per phase."""
    n_eval = case.sizes["eval"]
    n_p1 = case.sizes["phase1"]
    n_p2 = case.sizes["phase2"]
    tv_mini = contracts.tick_value(case.symbol, "mini")
    tv_micro = contracts.tick_value(case.symbol, "micro")
    tick_value = np.zeros(len(phase))
    commission = np.zeros(len(phase))
    is_eval = phase == PHASE_EVAL
    is_p1 = phase == PHASE_FUNDED_1
    is_p2 = phase == PHASE_FUNDED_2
    tick_value[is_eval] = tv_mini * n_eval
    tick_value[is_p1] = tv_mini * n_p1
    tick_value[is_p2] = tv_micro * n_p2
    if case.with_costs:
        commission[is_eval] = contracts.commission_round_trip(case.symbol, "mini", n_eval)
        commission[is_p1] = contracts.commission_round_trip(case.symbol, "mini", n_p1)
        commission[is_p2] = contracts.commission_round_trip(case.symbol, "micro", n_p2)
    return tick_value, commission


def _brackets(phase, balance, floor, tick_value, commission, with_costs):
    """Stop and target in ticks for each simulation according to the policy."""
    room = balance - floor - R.RISK_BUFFER
    if with_costs:
        exit_slip = 1
    else:
        exit_slip = 0
    stop_ticks = np.zeros(len(phase), dtype=np.int64)
    target_ticks = np.zeros(len(phase), dtype=np.int64)

    # eval
    m = phase == PHASE_EVAL
    budget = np.minimum(room[m], R.RISK_CAP)
    stop_ticks[m] = np.floor((budget - commission[m]) / tick_value[m]).astype(np.int64) - exit_slip
    missing = R.START_BALANCE + R.EVAL_TARGET_PROFIT - balance[m]
    capped = missing >= R.EVAL_DAILY_TARGET_CAP
    t_cap = np.floor((R.EVAL_DAILY_TARGET_CAP + commission[m]) / tick_value[m])
    t_missing = np.ceil((missing + commission[m]) / tick_value[m])
    target_ticks[m] = np.where(capped, t_cap, t_missing).astype(np.int64)

    # phase 1
    m = phase == PHASE_FUNDED_1
    budget = room[m]
    stop_ticks[m] = np.floor((budget - commission[m]) / tick_value[m]).astype(np.int64) - exit_slip
    missing = R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT - balance[m]
    target_ticks[m] = np.ceil((missing + commission[m]) / tick_value[m]).astype(np.int64)

    # phase 2: distances of 300 $, stop reduced if the floor is too close
    m = phase == PHASE_FUNDED_2
    plan_stop = np.floor(R.PHASE2_STOP / tick_value[m]).astype(np.int64)
    room_stop = np.floor((room[m] - commission[m]) / tick_value[m]).astype(np.int64) - exit_slip
    stop_ticks[m] = np.minimum(plan_stop, room_stop)
    target_ticks[m] = np.floor(R.PHASE2_TARGET / tick_value[m]).astype(np.int64)
    return stop_ticks, target_ticks


def simulate(case, sampler, n_sims, rng, shared_dates=None, max_steps=None):
    """Simulates n_sims accounts. Returns a dict of arrays (one element per account)."""
    if max_steps is None:
        max_steps = R.MAX_EVAL_DAYS + R.MAX_FUNDED_DAYS
    phase = np.full(n_sims, PHASE_EVAL, dtype=np.int64)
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
    end_reason = np.zeros(n_sims, dtype=np.int64)   # 0 active, 1 eval broken, 2 eval too long, 3 funded broken, 4 5 payouts, 5 funded too long
    first_step_done = np.full(n_sims, -1, dtype=np.int64)

    for step in range(max_steps):
        if shared_dates is not None:
            shared_dates.advance()
        day = sampler.next()
        active = phase != PHASE_DONE
        if not active.any():
            break
        if shared_dates is None:
            valid_pool = np.ones(n_sims, dtype=bool)
        else:
            valid_pool = day >= 0
        safe_day = np.where(valid_pool, day, 0)
        long_row = case.pool_long_row[safe_day]
        has_trade = active & valid_pool & (long_row >= 0)

        # trade direction: real (A) or drawn at random (B, C)
        if case.flux == "A":
            side = case.pool_side[safe_day]
        else:
            side = np.where(rng.random(n_sims) < 0.5, 1, -1)
        row = np.where(side == 1, long_row, long_row + 1)

        tick_value, commission = _size_arrays(case, phase)
        stop_ticks, target_ticks = _brackets(phase, balance, floor, tick_value, commission, case.with_costs)

        # not enough room for a stop of at least 1 tick: the account is lost
        no_room = active & (stop_ticks < 1)
        trade_now = has_trade & (~no_room) & (target_ticks >= 1)

        pnl = np.zeros(n_sims)
        if trade_now.any():
            idx = np.flatnonzero(trade_now)
            _, ticks, _ = case.book.query(row[idx], stop_ticks[idx], target_ticks[idx], case.with_costs)
            pnl[idx] = ticks * tick_value[idx] - commission[idx]
        balance = balance + pnl

        # the account breaks if the balance touches the floor
        broken = active & ((balance <= floor) | no_room)
        in_eval = active & (phase == PHASE_EVAL)
        in_funded = active & ((phase == PHASE_FUNDED_1) | (phase == PHASE_FUNDED_2))
        eval_days[in_eval & valid_pool] += 1
        funded_days[in_funded & valid_pool] += 1

        m = broken & in_eval
        phase[m] = PHASE_DONE
        end_reason[m] = 1
        m = broken & in_funded
        phase[m] = PHASE_DONE
        end_reason[m] = 3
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
        too_long = m & (~ok) & (eval_days >= R.MAX_EVAL_DAYS)
        phase[too_long] = PHASE_DONE
        end_reason[too_long] = 2

        # phase 2: valid days (we look at the state BEFORE a possible switch 1 -> 2 that day)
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
            end_reason[finished] = 4
        too_long = alive & in_funded & (phase != PHASE_DONE) & (funded_days >= R.MAX_FUNDED_DAYS)
        phase[too_long] = PHASE_DONE
        end_reason[too_long] = 5
        newly_done = (phase == PHASE_DONE) & (first_step_done < 0)
        first_step_done[newly_done] = step

    return {"passed": passed, "reached_phase2": reached_phase2, "payouts": payouts,
            "payout_sum": payout_sum, "eval_days": eval_days, "funded_days": funded_days,
            "end_reason": end_reason, "steps": first_step_done}


def summarize(result):
    trader = R.TRADER_SPLIT * result["payout_sum"]
    net = trader - R.EVAL_PRICE
    n = len(net)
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
        "mean_funded_days_if_passed": float(result["funded_days"][result["passed"]].mean()) if result["passed"].any() else float("nan"),
        "p_eval_too_long": float((result["end_reason"] == 2).mean()),
    }
    return out
