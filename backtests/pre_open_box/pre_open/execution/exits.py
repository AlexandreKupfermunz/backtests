"""
Exit models: where the stop is, where the target is, how the stop moves.

All targets and trailing distances are in R (R = initial risk in points).

stop_type:
    "box"      stop at the other side of the box (the original idea)
    "box_mid"  stop at the middle of the box
    "points"   fixed stop in points
    "atr"      stop = k x ATR(14) of 5 min candles at the signal

trail_type:
    "none"       stop never moves
    "breakeven"  stop goes to entry when the trade reaches +trigger R
    "trail"      once the trade reaches +trigger R, the stop follows the
                 best price at distance R (never goes back)
    "step"       step trailing: every +step R, the stop jumps one step.
                 step 1R: at +1R stop = 0R, at +2R stop = +1R, ...

tp_r = 0 means no take profit (exit by stop or by time).
"""
from dataclasses import dataclass

TRAIL_CODES = {"none": 0, "breakeven": 1, "trail": 2, "step": 3}


@dataclass(frozen=True)
class ExitConfig:
    stop_type: str
    stop_value: float
    tp_r: float
    trail_type: str
    trail_trigger_r: float
    trail_distance_r: float
    flat_time: str

    @property
    def stop_label(self):
        if self.stop_type == "points":
            return "sl" + str(int(self.stop_value)) + "pts"
        elif self.stop_type == "atr":
            return "sl" + str(self.stop_value) + "atr"
        else:
            return "sl_" + self.stop_type

    @property
    def tp_label(self):
        if self.tp_r > 0:
            return "tp" + str(self.tp_r) + "R"
        else:
            return "no_tp"

    @property
    def trail_label(self):
        if self.trail_type == "none":
            return "fixed"
        elif self.trail_type == "breakeven":
            return "be@" + str(self.trail_trigger_r) + "R"
        elif self.trail_type == "trail":
            return "trail" + str(self.trail_distance_r) + "R@" + str(self.trail_trigger_r) + "R"
        else:
            return "step" + str(self.trail_trigger_r) + "R"

    @property
    def name(self):
        return "|".join([self.stop_label, self.tp_label, self.trail_label, "flat" + self.flat_time])

    def first_stop_move_r(self):
        """Profit in R where the stop first moves. Used to drop useless combos."""
        if self.trail_type == "none":
            return None
        else:
            return self.trail_trigger_r


STOPS = [("box", 0.0), ("box_mid", 0.0), ("points", 15.0), ("points", 25.0), ("points", 40.0),
         ("atr", 1.5), ("atr", 3.0)]
TAKE_PROFITS_R = [1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 0.0]
TRAILS = [
    ("none", 0.0, 0.0),
    ("breakeven", 1.0, 0.0),
    ("trail", 0.0, 1.0),     # trail at 1R from the start
    ("trail", 1.0, 0.5),     # after +1R, trail at 0.5R
    ("trail", 2.0, 1.0),     # after +2R, trail at 1R
    ("step", 1.0, 0.0),
    ("step", 0.5, 0.0),
]
FLAT_TIMES = ["15:55", "12:00"]


def build_exit_grid():
    grid = []
    for stop_type, stop_value in STOPS:
        for tp_r in TAKE_PROFITS_R:
            for trail_type, trigger, distance in TRAILS:
                for flat_time in FLAT_TIMES:
                    cfg = ExitConfig(stop_type, stop_value, tp_r, trail_type, trigger, distance, flat_time)
                    first_move = cfg.first_stop_move_r()
                    # If the stop only starts to move at or after the target,
                    # it never moves. Same trades as "fixed": skip it.
                    if first_move is not None and tp_r > 0 and first_move >= tp_r:
                        continue
                    grid.append(cfg)
    return grid
