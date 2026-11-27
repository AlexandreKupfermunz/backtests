"""LucidFlex 50K rules (40 % consistency, DLL option ON or OFF) and trading policy.

ONLY source of truth for the Lucid rules. All amounts in $.
"""

EVAL_PRICE = 88.90
START_BALANCE = 50_000.0
TRAILING_DRAWDOWN = 2_000.0          # floor = highest close - 2 000
LOCK_TRIGGER_PROFIT = 2_100.0        # close >= +2 100 -> floor locked
LOCK_FLOOR_PROFIT = 100.0            # floor locked at +100

# Evaluation
EVAL_TARGET_PROFIT = 3_000.0
EVAL_CONSISTENCY = 0.40              # best day <= 40 % of the total profit
EVAL_DAILY_TARGET_CAP = 1_200.0
RISK_CAP = 2_000.0
RISK_BUFFER = 50.0                   # the stop stays at least 50 $ above the floor

# Funded
FUNDED_PHASE1_TARGET_PROFIT = 5_100.0
PHASE2_STOP = 300.0
PHASE2_TARGET = 300.0
PHASE2_VALID_DAY_PROFIT = 150.0
PHASE2_MIN_VALID_DAYS = 5
PAYOUT_SHARE = 0.50
PAYOUT_CAP = 2_000.0
PAYOUT_MIN = 500.0
TRADER_SPLIT = 0.90
MAX_PAYOUTS = 5

# Daily Loss Limit (option chosen at purchase, applies to the eval AND the funded account).
# Soft breach: the account survives, but no more trading until the next session.
# Policy: the maximum loss of a trade (stop + 1 tick of slippage + commissions)
# must stay DLL_BUFFER $ below the limit, so that Lucid never cuts before our stop.
DLL_ENABLED = True
DAILY_LOSS_LIMIT = 1_200.0
DLL_BUFFER = 100.0


def dll_risk_cap():
    """Maximum loss allowed per day because of the DLL (very large if DLL OFF)."""
    if DLL_ENABLED:
        return DAILY_LOSS_LIMIT - DLL_BUFFER
    return 1.0e12

# Simulation limits (not Lucid rules: the eval has no time limit)
MAX_EVAL_DAYS = 250
MAX_FUNDED_DAYS = 750


def initial_floor():
    return START_BALANCE - TRAILING_DRAWDOWN


def locked_floor():
    return START_BALANCE + LOCK_FLOOR_PROFIT


def update_floor_end_of_day(floor, highest_close, close_balance, locked):
    """Updates the floor at the end of the day. Returns (floor, highest_close, locked)."""
    if close_balance > highest_close:
        highest_close = close_balance
    if locked:
        return locked_floor(), highest_close, True
    if close_balance >= START_BALANCE + LOCK_TRIGGER_PROFIT:
        return locked_floor(), highest_close, True
    new_floor = highest_close - TRAILING_DRAWDOWN
    if new_floor < floor:
        new_floor = floor
    return new_floor, highest_close, False


def risk_budget(balance, floor, cap):
    """Maximum loss allowed for the trade of the day (stop + costs)."""
    room = balance - floor - RISK_BUFFER
    if room > cap:
        return cap
    return room


def eval_target(balance):
    """Target of the day in the eval: min(1 200, what is missing to reach +3 000)."""
    missing = START_BALANCE + EVAL_TARGET_PROFIT - balance
    if missing < EVAL_DAILY_TARGET_CAP:
        return missing
    return EVAL_DAILY_TARGET_CAP


def eval_passed(balance, best_day):
    """Target reached AND best day <= 40 % of the total profit."""
    profit = balance - START_BALANCE
    if profit < EVAL_TARGET_PROFIT:
        return False
    if best_day > EVAL_CONSISTENCY * profit:
        return False
    return True


def payout_amount(balance):
    """Payout amount requested (0 if below the minimum)."""
    profit = balance - START_BALANCE
    amount = PAYOUT_SHARE * profit
    if amount > PAYOUT_CAP:
        amount = PAYOUT_CAP
    if amount < PAYOUT_MIN:
        return 0.0
    return amount
