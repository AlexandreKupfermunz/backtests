"""Trading policy per phase (eval, funded phase 1, funded phase 2).

A PhasePlan says, for one phase:
- kind   : "mini" or "micro";
- count  : number of contracts;
- risk   : maximum loss wanted on the trade, in $ (stop + 1 tick of slippage + commissions);
- target : net gain wanted on the trade, in $ (after commissions).

The real loss is also capped by:
- the room above the floor (balance - floor - RISK_BUFFER);
- the DLL (DAILY_LOSS_LIMIT - DLL_BUFFER) if the DLL option is active.
These rules come from lib/lucid_rules.py (only source of truth).
"""
import json

from lib import config


class PhasePlan:
    def __init__(self, kind, count, risk, target, refill=False):
        self.kind = kind
        self.count = int(count)
        self.risk = float(risk)
        self.target = float(target)
        # phase 2 only: True = aim for what is missing to get back to +5 100 $
        # (at least 'target'), instead of a fixed target
        self.refill = bool(refill)

    def to_dict(self):
        return {"kind": self.kind, "count": self.count, "risk": self.risk, "target": self.target,
                "refill": self.refill}

    @classmethod
    def from_dict(cls, d):
        refill = False
        if "refill" in d:
            refill = d["refill"]
        return cls(d["kind"], d["count"], d["risk"], d["target"], refill)

    def __repr__(self):
        return "%s x%d risk %.0f $ target %.0f $" % (self.kind, self.count, self.risk, self.target)


class Policy:
    def __init__(self, eval_plan, phase1_plan, phase2_plan):
        self.eval = eval_plan
        self.phase1 = phase1_plan
        self.phase2 = phase2_plan

    def to_dict(self):
        return {"eval": self.eval.to_dict(), "phase1": self.phase1.to_dict(), "phase2": self.phase2.to_dict()}

    @classmethod
    def from_dict(cls, d):
        return cls(PhasePlan.from_dict(d["eval"]), PhasePlan.from_dict(d["phase1"]),
                   PhasePlan.from_dict(d["phase2"]))


def old_policy(account):
    """Old policy (DLL OFF) with the sizes of selection.json.

    Eval 2 000 / 1 200, phase 1 the whole cushion / everything missing, phase 2 300 / 300.
    For phase 2, the old 300 $ stop was a price distance: here the risk
    includes the costs, so phase 2 is only approximately the same.
    """
    with open(config.RESULTS_DIR / "selection.json") as handle:
        selection = json.load(handle)
    brackets = selection["accounts"][account]["brackets"]
    eval_plan = PhasePlan("mini", brackets["eval"]["count"], 2000.0, 1200.0)
    phase1_plan = PhasePlan("mini", brackets["phase1"]["count"], 1.0e9, 1.0e9)
    phase2_plan = PhasePlan("micro", brackets["phase2"]["count"], 300.0, 300.0)
    return Policy(eval_plan, phase1_plan, phase2_plan)


def load_optimized(path=None):
    """Frozen policies per account (results/policy_dll.json)."""
    if path is None:
        path = config.RESULTS_DIR / "policy_dll.json"
    with open(path) as handle:
        data = json.load(handle)
    out = {}
    for account in data["accounts"]:
        out[account] = Policy.from_dict(data["accounts"][account]["policy"])
    return out
