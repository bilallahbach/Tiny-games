"""8 Ball. Real rules: groups, fouls, ball in hand, and the 8 to win.

Aim with the mouse, scroll (or W/S) for power, click (or space) to shoot.
A and D nudge the aim a hair. Ball physics are shared with the bot, which plays
out every shot on a copy of the table before it picks one.
"""

import random
from math import atan2, ceil, cos, hypot, pi, sin, sqrt

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text

RAIL = rgb("#4a2f1d")
RAIL_LIGHT = rgb("#6b4429")
FELT = rgb("#1b6a49")
FELT_DARK = rgb("#17593d")
HOLE = rgb("#0b0d0c")
INK = rgb("#f4f4f6")
MUTED = (1, 1, 1, 0.7)
CARD = (0.04, 0.09, 0.07, 0.96)
CUE_BALL = rgb("#f5f2ea")
STRIPE_BASE = rgb("#f1eee4")
BALL_COLORS = {
    1: rgb("#f2c438"),
    2: rgb("#2f63c4"),
    3: rgb("#d8392f"),
    4: rgb("#7a3fa8"),
    5: rgb("#ee8a2a"),
    6: rgb("#1f9a5a"),
    7: rgb("#8a2c2c"),
    8: rgb("#16171a"),
}

SOLIDS = tuple(range(1, 8))
STRIPES = tuple(range(9, 16))

R = 3.0  # ball radius
D = R * 2
D2 = D * D
RAIL_W = 6
VMAX = 10.0  # full power, pixels per tick (16 ms)
DRAG = 0.9985
ROLL = 0.035  # cloth friction, pixels per tick per tick
STOP = 0.03
SUB = 1.2  # most a ball may move in one sub-step, keeps fast balls from tunnelling
BOUNCE = 0.8
GRAZE = 0.985
HIT = 0.96  # ball on ball restitution
CORNER_R = 5.8
SIDE_R = 5.2
CORNER_THROAT = CORNER_R + 1.5  # jaws open up, so shallow shots can still drop
SIDE_THROAT = SIDE_R + 0.7
AIM_STEP = 0.008
POWER_STEP = 0.05
STALL = 1500

AGAIN = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}
LEFT = {Gdk.KEY_a, Gdk.KEY_A, Gdk.KEY_Left, Gdk.KEY_KP_Left}
RIGHT = {Gdk.KEY_d, Gdk.KEY_D, Gdk.KEY_Right, Gdk.KEY_KP_Right}
MORE = {Gdk.KEY_w, Gdk.KEY_W, Gdk.KEY_Up, Gdk.KEY_KP_Up}
LESS = {Gdk.KEY_s, Gdk.KEY_S, Gdk.KEY_Down, Gdk.KEY_KP_Down}

# name, how it feels, shots tried per turn, aim error (radians), power error, reads the leave
LEVELS = (
    ("Easy", "forgiving", 3, 0.030, 0.14, False),
    ("Medium", "solid", 7, 0.012, 0.07, True),
    ("Pro", "ruthless", 12, 0.0045, 0.03, True),
)


def make_geo(width, height):
    left, top = RAIL_W, RAIL_W
    right, bottom = width - RAIL_W, height - RAIL_W
    mid = (left + right) / 2
    pockets = (
        (left, top, CORNER_R, CORNER_THROAT),
        (right, top, CORNER_R, CORNER_THROAT),
        (left, bottom, CORNER_R, CORNER_THROAT),
        (right, bottom, CORNER_R, CORNER_THROAT),
        (mid, top, SIDE_R, SIDE_THROAT),
        (mid, bottom, SIDE_R, SIDE_THROAT),
    )
    return (left, top, right, bottom, pockets)


def new_events():
    return {"first": None, "potted": [], "rail": False, "rails": set()}


def step(balls, ev, geo):
    """Advance one 16 ms tick. Returns False once every ball is at rest."""
    left, top, right, bottom, pockets = geo
    lo_x, hi_x = left + R, right - R
    lo_y, hi_y = top + R, bottom - R
    fastest = 0.0
    live = []
    for ball in balls:
        if not ball["alive"]:
            continue
        live.append(ball)
        vx, vy = ball["vx"], ball["vy"]
        if not (vx or vy):
            continue
        speed = hypot(vx, vy)
        slowed = speed * DRAG - ROLL
        if slowed <= STOP:
            ball["vx"] = ball["vy"] = 0.0
            continue
        k = slowed / speed
        ball["vx"] = vx * k
        ball["vy"] = vy * k
        if slowed > fastest:
            fastest = slowed
    if not fastest:
        return False
    count = int(fastest / SUB) + 1
    inv = 1.0 / count
    for _ in range(count):
        for ball in live:
            if ball["alive"] and (ball["vx"] or ball["vy"]):
                ball["x"] += ball["vx"] * inv
                ball["y"] += ball["vy"] * inv
        for ball in live:
            if not ball["alive"] or not (ball["vx"] or ball["vy"]):
                continue
            x, y = ball["x"], ball["y"]
            past = x < left or x > right or y < top or y > bottom
            throat = False
            for px, py, pr, zr in pockets:
                d2 = (x - px) ** 2 + (y - py) ** 2
                if d2 < pr * pr or (past and d2 < zr * zr):
                    ball["alive"] = False
                    ball["vx"] = ball["vy"] = 0.0
                    ev["potted"].append(ball["id"])
                    break
                if d2 < zr * zr:
                    throat = True
            if not ball["alive"] or throat:
                continue
            hit = False
            if x < lo_x:
                ball["x"] = lo_x
                if ball["vx"] < 0:
                    ball["vx"] = -ball["vx"] * BOUNCE
                    ball["vy"] *= GRAZE
                    hit = True
            elif x > hi_x:
                ball["x"] = hi_x
                if ball["vx"] > 0:
                    ball["vx"] = -ball["vx"] * BOUNCE
                    ball["vy"] *= GRAZE
                    hit = True
            if y < lo_y:
                ball["y"] = lo_y
                if ball["vy"] < 0:
                    ball["vy"] = -ball["vy"] * BOUNCE
                    ball["vx"] *= GRAZE
                    hit = True
            elif y > hi_y:
                ball["y"] = hi_y
                if ball["vy"] > 0:
                    ball["vy"] = -ball["vy"] * BOUNCE
                    ball["vx"] *= GRAZE
                    hit = True
            if hit:
                ev["rails"].add(ball["id"])
                if ev["first"] is not None:
                    ev["rail"] = True
        total = len(live)
        for i in range(total):
            a = live[i]
            if not a["alive"]:
                continue
            a_moves = a["vx"] or a["vy"]
            for j in range(i + 1, total):
                b = live[j]
                if not b["alive"]:
                    continue
                if not (a_moves or b["vx"] or b["vy"]):
                    continue
                dx = b["x"] - a["x"]
                if dx > D or dx < -D:
                    continue
                dy = b["y"] - a["y"]
                d2 = dx * dx + dy * dy
                if d2 >= D2 or d2 == 0:
                    continue
                dist = sqrt(d2)
                nx, ny = dx / dist, dy / dist
                push = (D - dist) * 0.5
                a["x"] -= nx * push
                a["y"] -= ny * push
                b["x"] += nx * push
                b["y"] += ny * push
                closing = (a["vx"] - b["vx"]) * nx + (a["vy"] - b["vy"]) * ny
                if closing <= 0:
                    continue
                share = closing * (1 + HIT) / 2
                a["vx"] -= share * nx
                a["vy"] -= share * ny
                b["vx"] += share * nx
                b["vy"] += share * ny
                a_moves = True
                if ev["first"] is None:
                    if a["id"] == 0:
                        ev["first"] = b["id"]
                    elif b["id"] == 0:
                        ev["first"] = a["id"]
    return True


def judge(ev, group, before, breaking):
    """Apply the rules to one finished shot.

    group is "solid", "stripe" or None (open table); before is the set of balls
    that were on the table. Returns the foul, what happens next and any new group.
    """
    potted = ev["potted"]
    first = ev["first"]
    objects = [i for i in potted if i not in (0, 8)]
    scratch = 0 in potted
    eight = 8 in potted
    if group is None:
        legal = set(SOLIDS) | set(STRIPES)
        cleared = False
        own = ()
    else:
        own = SOLIDS if group == "solid" else STRIPES
        left = [i for i in own if i in before]
        cleared = not left
        legal = {8} if cleared else set(left)
    foul = ""
    if scratch:
        foul = "Scratch"
    elif first is None:
        foul = "No hit"
    elif first not in legal:
        foul = "Wrong ball"
    elif breaking:
        rails = len([i for i in ev["rails"] if i != 0])
        if not objects and not eight and rails < 4:
            foul = "Weak break"
    elif not objects and not eight and not ev["rail"]:
        foul = "No rail"
    result = {"foul": foul, "outcome": "turn", "assign": None, "objects": objects, "respot": False}
    if eight:
        if breaking:
            result["respot"] = True
            result["outcome"] = "foul" if scratch else "rerack"
            return result
        if group is not None and cleared and not foul:
            result["outcome"] = "win"
        else:
            result["outcome"] = "lose"
        return result
    if foul:
        result["outcome"] = "foul"
        return result
    if breaking:
        result["outcome"] = "continue" if objects else "turn"
        return result
    if group is None:
        solids = any(i in SOLIDS for i in objects)
        stripes = any(i in STRIPES for i in objects)
        if solids and not stripes:
            result["assign"] = "solid"
        elif stripes and not solids:
            result["assign"] = "stripe"
        if objects:
            result["outcome"] = "continue"
        return result
    if any(i in own for i in objects):
        result["outcome"] = "continue"
    return result


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    span = dx * dx + dy * dy
    if span < 1e-9:
        return hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / span
    t = max(0.0, min(1.0, t))
    return hypot(px - (ax + t * dx), py - (ay + t * dy))


def cast(balls, geo, x, y, wx, wy):
    """Where a cue ball leaving (x, y) along (wx, wy) first touches something."""
    left, top, right, bottom, _pockets = geo
    best = 1e9
    if wx > 1e-9:
        best = min(best, (right - R - x) / wx)
    elif wx < -1e-9:
        best = min(best, (left + R - x) / wx)
    if wy > 1e-9:
        best = min(best, (bottom - R - y) / wy)
    elif wy < -1e-9:
        best = min(best, (top + R - y) / wy)
    best = max(best, 0.0)
    found = None
    for ball in balls:
        if not ball["alive"] or ball["id"] == 0:
            continue
        fx, fy = ball["x"] - x, ball["y"] - y
        along = fx * wx + fy * wy
        if along <= 0:
            continue
        across2 = fx * fx + fy * fy - along * along
        if across2 >= D2:
            continue
        t = along - sqrt(D2 - across2)
        if 0 <= t < best:
            best = t
            found = ball
    return best, found


def rack_spots(geo):
    left, top, right, bottom, _pockets = geo
    cx = left + (right - left) * 0.70
    cy = (top + bottom) / 2
    along = R * sqrt(3) + 0.08
    across = D + 0.12
    spots = []
    for row in range(5):
        for k in range(row + 1):
            spots.append((cx + row * along, cy + (k - row / 2) * across))
    return spots


def options(balls, geo, cue, targets):
    """Straight pots from the cue ball: (cost, ball, pocket, angle, speed needed)."""
    left, top, right, bottom, pockets = geo
    lo_x, hi_x = left + R, right - R
    lo_y, hi_y = top + R, bottom - R
    found = []
    others = [b for b in balls if b["alive"] and b["id"] != 0]
    cx, cy = cue
    decel = 0.04
    for target in others:
        if target["id"] not in targets:
            continue
        tx, ty = target["x"], target["y"]
        for index, (px, py, _pr, _zr) in enumerate(pockets):
            run = hypot(px - tx, py - ty)
            if run < 1e-6:
                continue
            ux, uy = (px - tx) / run, (py - ty) / run
            gx, gy = tx - ux * D, ty - uy * D
            if not (lo_x <= gx <= hi_x and lo_y <= gy <= hi_y):
                continue
            reach = hypot(gx - cx, gy - cy)
            if reach < 1e-6:
                continue
            wx, wy = (gx - cx) / reach, (gy - cy) / reach
            straight = wx * ux + wy * uy
            if straight < 0.12:
                continue
            blocked = False
            for other in others:
                if other is target:
                    continue
                ox, oy = other["x"], other["y"]
                if seg_dist(ox, oy, cx, cy, gx, gy) < D + 0.15:
                    blocked = True
                    break
                if hypot(ox - px, oy - py) > 6 and seg_dist(ox, oy, tx, ty, px, py) < D + 0.15:
                    blocked = True
                    break
            if blocked:
                continue
            cost = reach * 0.5 + run * 0.5 + (1 - straight) * 140
            need = sqrt(2 * decel * run) + 0.3
            arrive = need / (0.98 * straight)
            speed = min(VMAX, sqrt(arrive * arrive + 2 * decel * reach))
            found.append((cost, target["id"], index, atan2(wy, wx), speed))
    found.sort(key=lambda row: row[0])
    return found


def targets_for(balls, group):
    alive = {b["id"] for b in balls if b["alive"]}
    if group is None:
        return {i for i in alive if i not in (0, 8)}
    own = SOLIDS if group == "solid" else STRIPES
    left = {i for i in own if i in alive}
    return left or {8}


class EightGame(Game):
    game_id = "eight"
    title = "8 Ball"
    accent = (0.2, 0.72, 0.6)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.level = 1
        self.balls = []
        self.geo = None
        self.groups = {"you": None, "cpu": None}
        self.turn = "you"
        self.breaker = "you"
        self.breaking = True
        self.in_hand = False
        self.angle = 0.0
        self.power = 0.6
        self.mouse = None
        self.key_aim = False
        self.place_pos = None
        self.ev = new_events()
        self.before = set()
        self.shooter = "you"
        self.shot_group = None
        self.shot_break = True
        self.ticks = 0
        self.note = ""
        self.note_ticks = 0
        self.winner = ""
        self.reason = ""
        self.cpu_stage = ""
        self.cpu_wait = 0
        self.plan = None
        self.plan_best = None
        self.stick = None

    def ensure(self, width, height):
        if width < 80 or height < 60:
            return False
        if self.started:
            return False
        self.started = True
        self.width = width
        self.height = height
        self.geo = make_geo(width, height)
        return False

    # ----- setup -----

    def _ball(self, ident, x, y):
        return {"id": ident, "x": x, "y": y, "vx": 0.0, "vy": 0.0, "alive": True}

    def _head(self):
        left, top, right, bottom, _pockets = self.geo
        return left + (right - left) * 0.25, (top + bottom) / 2

    def _rack(self, breaker):
        spots = rack_spots(self.geo)
        solids = list(SOLIDS)
        stripes = list(STRIPES)
        random.shuffle(solids)
        random.shuffle(stripes)
        order = [None] * 15
        order[4] = 8
        order[10] = solids.pop()
        order[14] = stripes.pop()
        rest = solids + stripes
        random.shuffle(rest)
        for index in range(15):
            if order[index] is None:
                order[index] = rest.pop()
        hx, hy = self._head()
        self.balls = [self._ball(0, hx, hy)]
        for ident, (x, y) in zip(order, spots):
            self.balls.append(self._ball(ident, x, y))
        self.balls.sort(key=lambda b: b["id"])
        self.groups = {"you": None, "cpu": None}
        self.turn = breaker
        self.breaker = breaker
        self.breaking = True
        self.in_hand = False
        self.winner = ""
        self.reason = ""
        self.stick = None
        self.note = "Break"
        self.note_ticks = 150
        self._next_phase()

    def _next_phase(self):
        self.key_aim = False
        if self.turn == "you":
            self.phase = "place" if self.in_hand else "you"
            if self.phase == "you":
                self._aim_from_mouse()
            else:
                self.place_pos = self.mouse or self._head()
        else:
            self.phase = "cpu"
            self.cpu_stage = "wait"
            self.cpu_wait = 0
            self.plan = None
            self.plan_best = None
            self.stick = None
        self._act("arm")

    # ----- helpers -----

    def _cue(self):
        return self.balls[0]

    def _aim_from_mouse(self):
        if self.mouse is None or not self.balls or not self.balls[0]["alive"]:
            return
        cue = self.balls[0]
        dx, dy = self.mouse[0] - cue["x"], self.mouse[1] - cue["y"]
        if hypot(dx, dy) >= 4:
            self.angle = atan2(dy, dx)

    def _legal_spot(self, x, y):
        left, top, right, bottom, pockets = self.geo
        if not (left + R <= x <= right - R and top + R <= y <= bottom - R):
            return False
        for px, py, pr, _zr in pockets:
            if hypot(x - px, y - py) < pr + 1.5:
                return False
        for ball in self.balls[1:]:
            if ball["alive"] and hypot(ball["x"] - x, ball["y"] - y) < D + 0.3:
                return False
        return True

    def _clamp_spot(self, x, y):
        left, top, right, bottom, _pockets = self.geo
        return max(left + R, min(right - R, x)), max(top + R, min(bottom - R, y))

    def _remaining(self, group):
        own = SOLIDS if group == "solid" else STRIPES
        return [i for i in own if self.balls[i]["alive"]]

    def _fire(self, angle, power):
        cue = self.balls[0]
        speed = VMAX * max(0.05, min(1.0, power))
        cue["vx"] = cos(angle) * speed
        cue["vy"] = sin(angle) * speed
        self.ev = new_events()
        self.before = {b["id"] for b in self.balls if b["alive"]}
        self.shooter = self.turn
        self.shot_group = self.groups[self.turn]
        self.shot_break = self.breaking
        self.phase = "roll"
        self.ticks = 0
        self.stick = None
        self.note = ""
        self.note_ticks = 0
        self._act("arm")

    # ----- turn flow -----

    def _finish(self):
        for ball in self.balls:
            ball["vx"] = ball["vy"] = 0.0
        shooter = self.shooter
        other = "cpu" if shooter == "you" else "you"
        res = judge(self.ev, self.shot_group, self.before, self.shot_break)
        outcome = res["outcome"]
        if outcome == "rerack":
            self._rack(shooter)
            self.note = "8 on break, re-rack"
            self.note_ticks = 150
            return
        if res["respot"]:
            self._respot_eight()
        if outcome in ("win", "lose"):
            self.winner = shooter if outcome == "win" else other
            if outcome == "win":
                self.reason = "Sank the 8"
            elif res["foul"]:
                self.reason = f"8 with a foul ({res['foul'].lower()})"
            else:
                self.reason = "8 sunk too early"
            self._over()
            return
        if res["assign"]:
            self.groups[shooter] = res["assign"]
            self.groups[other] = "stripe" if res["assign"] == "solid" else "solid"
        self.breaking = False
        if outcome == "continue":
            self.turn = shooter
            self.in_hand = False
            self.note = "Again"
        elif outcome == "foul":
            self.turn = other
            self.in_hand = True
            self.note = res["foul"]
        else:
            self.turn = other
            self.in_hand = False
            self.note = "Miss" if shooter == "you" else "Your turn"
        if res["assign"]:
            kind = res["assign"]
            if shooter == "you":
                self.note = "You are " + ("solids" if kind == "solid" else "stripes")
            else:
                self.note = "Foe has " + ("solids" if kind == "solid" else "stripes")
        self.note_ticks = 110
        if self.in_hand and self.turn == "cpu":
            self.note = res["foul"] + ", foe places"
        elif self.in_hand:
            self.note = res["foul"] + ", place the ball"
        self._next_phase()

    def _respot_eight(self):
        eight = self.balls[8]
        spots = rack_spots(self.geo)
        x, y = spots[0]
        while not self._free(x, y, 8):
            x += D + 0.2
        eight.update(x=x, y=y, vx=0.0, vy=0.0, alive=True)

    def _free(self, x, y, skip):
        for ball in self.balls:
            if ball["alive"] and ball["id"] != skip and hypot(ball["x"] - x, ball["y"] - y) < D + 0.1:
                return False
        return True

    def _over(self):
        self.phase = "over"
        self.record["played"] = int(self.record.get("played", 0)) + 1
        if self.winner == "you":
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self.record["streak"] = int(self.record.get("streak", 0)) + 1
            self.record["best_streak"] = max(int(self.record.get("best_streak", 0)), int(self.record["streak"]))
        else:
            self.record["streak"] = 0
        self._mark()
        self._act("keep")

    # ----- bot -----

    def _bot_spot(self, who="cpu"):
        """Ball in hand: stand where the cue ball has the easiest pot."""
        left, top, right, bottom, _pockets = self.geo
        group = self.groups[who]
        targets = targets_for(self.balls, group)
        best = None
        for gx in range(7):
            for gy in range(4):
                x = left + R + 8 + (right - left - 2 * R - 16) * gx / 6
                y = top + R + 6 + (bottom - top - 2 * R - 12) * gy / 3
                if not self._legal_spot(x, y):
                    continue
                found = options(self.balls, self.geo, (x, y), targets)
                score = found[0][0] if found else 999.0
                if best is None or score < best[0]:
                    best = (score, x, y)
        if best is None:
            return self._head()
        return best[1], best[2]

    def _candidates(self, who):
        level = LEVELS[self.level]
        group = self.groups[who]
        cue = self.balls[0]
        out = []
        if self.breaking:
            apex = rack_spots(self.geo)[0]
            base = atan2(apex[1] - cue["y"], apex[0] - cue["x"])
            for jitter, speed in ((0.0, VMAX), (0.012, VMAX * 0.94), (-0.012, VMAX * 0.94)):
                out.append((base + jitter, speed))
            return out
        targets = targets_for(self.balls, group)
        found = options(self.balls, self.geo, (cue["x"], cue["y"]), targets)
        for _cost, _ident, _pocket, angle, speed in found[: level[2]]:
            out.append((angle, speed))
            out.append((angle, min(VMAX, speed * 1.3 + 0.3)))
            if self.level >= 2:
                out.append((angle, min(VMAX, speed * 1.7 + 0.6)))
        # Safe contact: touch a legal ball softly so a miss is never a foul
        reachable = []
        for ident in targets:
            ball = self.balls[ident]
            if not ball["alive"]:
                continue
            dx, dy = ball["x"] - cue["x"], ball["y"] - cue["y"]
            reachable.append((hypot(dx, dy), atan2(dy, dx)))
        reachable.sort()
        for _dist, angle in reachable[:3]:
            out.append((angle, 1.6))
            out.append((angle, 3.2))
        if not found:
            for _ in range(6):
                out.append((random.uniform(-pi, pi), random.choice((2.4, 4.0))))
        return out

    def _grade(self, res, sim, who):
        outcome = res["outcome"]
        if outcome == "win":
            return 10000.0
        if outcome == "lose":
            return -10000.0
        group = res["assign"] or self.groups[who]
        pots = res["objects"]
        score = 0.0
        if res["foul"]:
            score -= 260 if res["foul"] in ("Weak break", "No rail") else 420
        if group is None:
            score += 90 * len(pots)
        else:
            own = SOLIDS if group == "solid" else STRIPES
            for ident in pots:
                score += 90 if ident in own else -70
        if outcome == "continue":
            score += 30
        if not LEVELS[self.level][5] or self.breaking:
            return score
        cue = sim[0]
        if outcome == "continue" and cue["alive"]:
            found = options(sim, self.geo, (cue["x"], cue["y"]), targets_for(sim, group))
            if found:
                score += max(0.0, 70 - found[0][0] * 0.4)
        elif outcome == "turn":
            other_group = None
            if group is not None:
                other_group = "stripe" if group == "solid" else "solid"
            if cue["alive"]:
                found = options(sim, self.geo, (cue["x"], cue["y"]), targets_for(sim, other_group))
                score -= 4 * len(found[:8])
                if found and found[0][0] < 90:
                    score -= 40
        return score

    def _try(self, angle, speed, who):
        sim = [dict(b) for b in self.balls]
        cue = sim[0]
        cue["vx"] = cos(angle) * speed
        cue["vy"] = sin(angle) * speed
        ev = new_events()
        before = {b["id"] for b in sim if b["alive"]}
        ticks = 0
        while ticks < 900 and step(sim, ev, self.geo):
            ticks += 1
        res = judge(ev, self.groups[who], before, self.breaking)
        return self._grade(res, sim, who)

    def _plan(self, who):
        best = None
        for angle, speed in self._candidates(who):
            score = self._try(angle, speed, who)
            if best is None or score > best[0]:
                best = (score, angle, speed)
            yield
        self.plan_best = best

    def _bot_fire(self):
        level = LEVELS[self.level]
        if self.plan_best is None:
            angle, speed = random.uniform(-pi, pi), 3.0
        else:
            _score, angle, speed = self.plan_best
        angle += random.gauss(0, level[3])
        if self.level == 0 and random.random() < 0.12:
            angle += random.gauss(0, 0.05)
        power = speed / VMAX * (1 + random.gauss(0, level[4]))
        self._fire(angle, max(0.06, min(1.0, power)))

    # ----- timer -----

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase in ("roll", "cpu") or self.note_ticks > 0:
            return 16
        return None

    def on_timeout(self):
        if self.note_ticks > 0:
            self.note_ticks -= 1
        if self.phase == "roll":
            self.ticks += 1
            moving = step(self.balls, self.ev, self.geo)
            if not moving or self.ticks > STALL:
                self._finish()
        elif self.phase == "cpu":
            self._cpu_tick()

    def _cpu_tick(self):
        self.cpu_wait += 1
        stage = self.cpu_stage
        if stage == "wait":
            if self.cpu_wait < 24:
                return
            if self.in_hand:
                x, y = self._bot_spot()
                cue = self.balls[0]
                cue.update(x=x, y=y, vx=0.0, vy=0.0, alive=True)
                self.in_hand = False
                self.cpu_stage = "placed"
                self.cpu_wait = 0
                return
            self.cpu_stage = "think"
            self.plan = self._plan("cpu")
            return
        if stage == "placed":
            if self.cpu_wait < 20:
                return
            self.cpu_stage = "think"
            self.plan = self._plan("cpu")
            return
        if stage == "think":
            for _ in range(2):
                try:
                    next(self.plan)
                except StopIteration:
                    self.cpu_stage = "aim"
                    self.cpu_wait = 0
                    best = self.plan_best
                    if best is not None:
                        self.stick = (best[1], min(1.0, best[2] / VMAX))
                    return
            return
        if stage == "aim":
            if self.cpu_wait < 26:
                return
            self._bot_fire()

    # ----- input -----

    def on_motion(self, x, y, width, height):
        if self.phase not in ("you", "place"):
            return False
        last = self.mouse
        self.mouse = (x, y)
        if self.phase == "place":
            self.place_pos = self.mouse
            return True
        if self.key_aim and last is not None and hypot(x - last[0], y - last[1]) < 3:
            self.mouse = last
            return False
        self.key_aim = False
        self._aim_from_mouse()
        return True

    def on_scroll(self, delta):
        if self.phase != "you" or not delta:
            return False
        self.power = max(0.05, min(1.0, self.power - POWER_STEP * (1 if delta > 0 else -1)))
        return True

    def on_press(self, x, y, width, height, button=1):
        if not self.started:
            return
        if self.phase == "home":
            if button == 1:
                self._home_press(x, y)
            return
        if self.phase == "over":
            if button == 3:
                self.phase = "home"
            else:
                self._rack(self.winner or "you")
            return
        if button != 1:
            return
        self.mouse = (x, y)
        if self.phase == "place":
            spot = self._clamp_spot(x, y)
            if not self._legal_spot(*spot):
                return
            self.balls[0].update(x=spot[0], y=spot[1], vx=0.0, vy=0.0, alive=True)
            self.in_hand = False
            self.phase = "you"
            self.key_aim = False
            self._aim_from_mouse()
            return
        if self.phase == "you":
            if not self.key_aim:
                self._aim_from_mouse()
            self._fire(self.angle, self.power)

    def on_key(self, keyval):
        if self.phase == "home":
            if Gdk.KEY_1 <= keyval <= Gdk.KEY_3:
                self._start(keyval - Gdk.KEY_1)
            return
        if self.phase == "over":
            if keyval in AGAIN or keyval in (Gdk.KEY_r, Gdk.KEY_R):
                self._rack(self.winner or "you")
            return
        if self.phase != "you":
            return
        if keyval in LEFT:
            self.angle -= AIM_STEP
            self.key_aim = True
        elif keyval in RIGHT:
            self.angle += AIM_STEP
            self.key_aim = True
        elif keyval in MORE:
            self.power = min(1.0, self.power + POWER_STEP)
        elif keyval in LESS:
            self.power = max(0.05, self.power - POWER_STEP)
        elif keyval in AGAIN:
            self._fire(self.angle, self.power)

    def on_leave(self):
        pass

    def on_blur(self):
        pass

    def _level_rect(self, index):
        return (14, 28 + index * 24, self.width - 28, 20)

    def _inside(self, x, y, rect):
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def _home_press(self, x, y):
        for index in range(len(LEVELS)):
            if self._inside(x, y, self._level_rect(index)):
                self._start(index)
                return

    def _start(self, index):
        self.level = index
        self._rack("you")

    # ----- text -----

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "home":
            wins = int(self.record.get("wins", 0))
            return f"Won {wins}" if wins else ""
        if self.phase == "over":
            return "Win" if self.winner == "you" else "Lost"
        if self.phase == "place":
            return "Place"
        if self.turn != "you" or self.phase == "cpu":
            return "Foe"
        group = self.groups["you"]
        if group is None:
            return "Open"
        left = len(self._remaining(group))
        if not left:
            return "Eight"
        return ("Solids " if group == "solid" else "Stripes ") + str(left)

    def menu_line(self):
        return f"Won {int(self.record.get('wins', 0))}"

    # ----- drawing -----

    def _paint_ball(self, cr, ball, alpha=1.0):
        x, y, ident = ball["x"], ball["y"], ball["id"]
        cr.new_path()
        cr.arc(x + 0.35, y + 0.55, R + 0.3, 0, 2 * pi)
        cr.set_source_rgba(0, 0, 0, 0.35 * alpha)
        cr.fill()
        if ident == 0:
            cr.new_path()
            cr.arc(x, y, R, 0, 2 * pi)
            cr.set_source_rgba(*CUE_BALL, alpha)
            cr.fill()
        else:
            color = BALL_COLORS[ident if ident <= 8 else ident - 8]
            cr.save()
            cr.new_path()
            cr.arc(x, y, R, 0, 2 * pi)
            cr.clip()
            if ident > 8:
                cr.set_source_rgba(*STRIPE_BASE, alpha)
                cr.paint()
                cr.set_source_rgba(*color, alpha)
                cr.rectangle(x - R, y - 1.35, D, 2.7)
                cr.fill()
            else:
                cr.set_source_rgba(*color, alpha)
                cr.paint()
            cr.restore()
        cr.new_path()
        cr.arc(x - 0.9, y - 0.95, 0.6, 0, 2 * pi)
        cr.set_source_rgba(1, 1, 1, 0.55 * alpha)
        cr.fill()

    def _draw_table(self, cr, width, height):
        left, top, right, bottom, pockets = self.geo
        fill_round(cr, 0, 0, width, height, 5, RAIL)
        fill_round(cr, 1, 1, width - 2, height - 2, 4, RAIL_LIGHT)
        fill_round(cr, 2, 2, width - 4, height - 4, 3, RAIL)
        cr.set_source_rgb(*FELT)
        cr.rectangle(left, top, right - left, bottom - top)
        cr.fill()
        cr.set_source_rgba(*FELT_DARK, 0.7)
        cr.set_line_width(1)
        cr.rectangle(left + 0.5, top + 0.5, right - left - 1, bottom - top - 1)
        cr.stroke()
        hx, _hy = self._head()
        cr.set_source_rgba(1, 1, 1, 0.1)
        cr.move_to(hx, top + 1)
        cr.line_to(hx, bottom - 1)
        cr.stroke()
        for px, py, pr, _zr in pockets:
            cr.new_path()
            cr.arc(px, py, pr, 0, 2 * pi)
            cr.set_source_rgb(*HOLE)
            cr.fill()

    def _draw_rail_info(self, cr, width, height):
        for who, x0, step_x in (("you", 14, 4.8), ("cpu", width - 14, -4.8)):
            group = self.groups[who]
            if group is None:
                continue
            for n, ident in enumerate(self._remaining(group)):
                ball = {"id": ident, "x": x0 + n * step_x, "y": 3.0, "vx": 0, "vy": 0, "alive": True}
                cr.save()
                cr.translate(ball["x"], ball["y"])
                cr.scale(0.58, 0.58)
                ball["x"], ball["y"] = 0, 0
                self._paint_ball(cr, ball)
                cr.restore()
        if self.phase == "you":
            bx, by, bw = 14, height - 5.2, 46
            fill_round(cr, bx, by, bw, 3.2, 1.6, (0, 0, 0, 0.45))
            shade = 0.45 + 0.55 * self.power
            fill_round(cr, bx, by, max(2.0, bw * self.power), 3.2, 1.6, (0.95, 0.55 + 0.3 * (1 - self.power), 0.25, shade))

    def _draw_stick(self, cr, cue, angle, power):
        wx, wy = cos(angle), sin(angle)
        pull = R + 1.8 + 9 * power
        tipx, tipy = cue["x"] - wx * pull, cue["y"] - wy * pull
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(2.0)
        cr.set_source_rgba(0.85, 0.7, 0.45, 0.95)
        cr.move_to(tipx - wx * 2.5, tipy - wy * 2.5)
        cr.line_to(tipx - wx * 46, tipy - wy * 46)
        cr.stroke()
        cr.set_line_width(2.0)
        cr.set_source_rgba(0.85, 0.92, 0.98, 1)
        cr.move_to(tipx, tipy)
        cr.line_to(tipx - wx * 2.5, tipy - wy * 2.5)
        cr.stroke()
        cr.set_line_cap(cairo.LINE_CAP_BUTT)

    def _draw_guide(self, cr, cue, angle):
        wx, wy = cos(angle), sin(angle)
        reach, hit = cast(self.balls, self.geo, cue["x"], cue["y"], wx, wy)
        gx, gy = cue["x"] + wx * reach, cue["y"] + wy * reach
        cr.set_line_width(0.9)
        cr.set_source_rgba(1, 1, 1, 0.5)
        cr.move_to(cue["x"] + wx * R, cue["y"] + wy * R)
        cr.line_to(gx, gy)
        cr.stroke()
        cr.new_path()
        cr.arc(gx, gy, R, 0, 2 * pi)
        cr.set_source_rgba(1, 1, 1, 0.7)
        cr.stroke()
        if hit is None:
            return
        nx, ny = hit["x"] - gx, hit["y"] - gy
        size = hypot(nx, ny) or 1.0
        nx, ny = nx / size, ny / size
        cr.set_line_width(1.1)
        cr.set_source_rgba(1, 0.9, 0.4, 0.8)
        cr.move_to(hit["x"] + nx * R, hit["y"] + ny * R)
        cr.line_to(hit["x"] + nx * 24, hit["y"] + ny * 24)
        cr.stroke()
        along = wx * nx + wy * ny
        sx, sy = wx - along * nx, wy - along * ny
        mag = hypot(sx, sy)
        if mag > 0.08:
            cr.set_line_width(0.9)
            cr.set_source_rgba(1, 1, 1, 0.4)
            cr.move_to(gx + sx / mag * R, gy + sy / mag * R)
            cr.line_to(gx + sx / mag * 11, gy + sy / mag * 11)
            cr.stroke()

    def _draw_match(self, cr, width, height):
        self._draw_table(cr, width, height)
        for ball in self.balls:
            if ball["alive"] and ball["id"] != 0:
                self._paint_ball(cr, ball)
        cue = self.balls[0]
        if cue["alive"] and self.phase != "place":
            self._paint_ball(cr, cue)
        if self.phase == "you" and cue["alive"]:
            self._draw_guide(cr, cue, self.angle)
            self._draw_stick(cr, cue, self.angle, self.power)
        elif self.phase == "cpu" and self.stick is not None and cue["alive"]:
            self._draw_stick(cr, cue, self.stick[0], self.stick[1])
        elif self.phase == "place" and self.place_pos is not None:
            spot = self._clamp_spot(*self.place_pos)
            ghost = {"id": 0, "x": spot[0], "y": spot[1], "vx": 0, "vy": 0, "alive": True}
            if self._legal_spot(*spot):
                self._paint_ball(cr, ghost, 0.9)
            else:
                self._paint_ball(cr, ghost, 0.35)
                cr.new_path()
                cr.arc(spot[0], spot[1], R + 1, 0, 2 * pi)
                cr.set_source_rgba(0.95, 0.3, 0.25, 0.9)
                cr.set_line_width(0.9)
                cr.stroke()
        self._draw_rail_info(cr, width, height)
        if self.note_ticks > 0 and self.note:
            w = min(width - 20, 12 + len(self.note) * 4.6)
            fill_round(cr, (width - w) / 2, height - 24, w, 12, 5, (0.02, 0.05, 0.04, 0.82))
            text(cr, self.note, (width - w) / 2, height - 24, w, 12, 8, INK, weight="bold")

    def _draw_home(self, cr, width, height):
        fill_round(cr, 0, 0, width, height, 5, RAIL)
        fill_round(cr, 4, 4, width - 8, height - 8, 4, FELT)
        text(cr, "8 Ball", 0, 5, width, 18, 12, INK, weight="bold")
        for index, (name, feel, _n, _a, _p, _l) in enumerate(LEVELS):
            x, y, w, h = self._level_rect(index)
            fill_round(cr, x, y, w, h, 6, (0.03, 0.09, 0.06, 0.78))
            text(cr, name, x + 8, y, w * 0.45, h, 10, INK, weight="bold", align="left")
            text(cr, feel, x + w * 0.4, y, w * 0.6 - 8, h, 8, MUTED, align="right")

    def _draw_over(self, cr, width, height):
        self._draw_table(cr, width, height)
        for ball in self.balls:
            if ball["alive"]:
                self._paint_ball(cr, ball)
        scrim(cr, width, height)
        fill_round(cr, 20, 22, width - 40, 60, 8, CARD)
        won = self.winner == "you"
        text(cr, "You win" if won else "Foe wins", 20, 26, width - 40, 22, 13, INK, weight="bold")
        text(cr, self.reason, 26, 48, width - 52, 14, 8, MUTED)
        text(cr, "Click for another rack", 26, 64, width - 52, 14, 8, INK)

    def draw(self, cr, width, height):
        if not self.started or self.geo is None:
            cr.set_source_rgb(*FELT)
            cr.rectangle(0, 0, width, height)
            cr.fill()
            return
        if self.phase == "home":
            self._draw_home(cr, width, height)
        elif self.phase == "over":
            self._draw_over(cr, width, height)
        else:
            self._draw_match(cr, width, height)


def self_check():
    import time

    record = {"wins": 0, "played": 0, "streak": 0, "best_streak": 0}
    game = EightGame(record)
    game.begin()
    game.ensure(200, 104)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    cr = cairo.Context(surface)
    game.draw(cr, 200, 104)
    game.on_press(100, game._level_rect(2)[1] + 5, 200, 104, 1)
    assert game.phase == "you" and game.level == 2
    assert len(game.balls) == 16 and game.balls[8]["id"] == 8
    # rack: nobody overlaps, the 8 sits in the middle, back corners are one of each
    live = game.balls
    for i in range(16):
        for j in range(i + 1, 16):
            assert hypot(live[i]["x"] - live[j]["x"], live[i]["y"] - live[j]["y"]) >= D, (i, j)
    spots = rack_spots(game.geo)
    mid_ball = [b for b in live[1:] if abs(b["x"] - spots[4][0]) < 1e-6 and abs(b["y"] - spots[4][1]) < 1e-6][0]
    assert mid_ball["id"] == 8
    corners = [b["id"] for b in live[1:] if abs(b["x"] - spots[10][0]) < 1e-6 and (abs(b["y"] - spots[10][1]) < 1e-6 or abs(b["y"] - spots[14][1]) < 1e-6)]
    assert len(corners) == 2 and (corners[0] in SOLIDS) != (corners[1] in SOLIDS)
    game.draw(cr, 200, 104)

    geo = game.geo
    # head-on hit hands the speed over
    table = [game._ball(0, 60.0, 52.0), game._ball(1, 80.0, 52.0)]
    table[0]["vx"] = 3.0
    ev = new_events()
    for _ in range(40):
        step(table, ev, geo)
    assert ev["first"] == 1 and table[1]["x"] > 85 and table[0]["x"] < 82, table
    # slow roll into the corner goes down, cue stays up
    table = [game._ball(0, 30.0, 60.0), game._ball(1, 40.0, 14.0)]
    table[1]["vx"] = -2.3
    table[1]["vy"] = -0.54
    ev = new_events()
    for _ in range(120):
        step(table, ev, geo)
    assert ev["potted"] == [1], ev
    # a fast ball bounces off a rail instead of tunnelling through it
    table = [game._ball(0, 100.0, 52.0)]
    table[0]["vy"] = 10.0
    for _ in range(60):
        step(table, new_events(), geo)
        assert geo[1] <= table[0]["y"] <= geo[3]

    ev = {"first": 3, "potted": [], "rail": True, "rails": set()}
    assert judge(ev, None, set(range(16)), False)["outcome"] == "turn"
    ev = {"first": 3, "potted": [3], "rail": False, "rails": set()}
    res = judge(ev, None, set(range(16)), False)
    assert res["outcome"] == "continue" and res["assign"] == "solid"
    ev = {"first": 12, "potted": [12, 14], "rail": True, "rails": set()}
    assert judge(ev, None, set(range(16)), False)["assign"] == "stripe"
    ev = {"first": 12, "potted": [12, 3], "rail": True, "rails": set()}
    res = judge(ev, None, set(range(16)), False)
    assert res["assign"] is None and res["outcome"] == "continue"
    ev = {"first": 12, "potted": [], "rail": True, "rails": set()}
    assert judge(ev, "solid", set(range(16)), False) == {"foul": "Wrong ball", "outcome": "foul", "assign": None, "objects": [], "respot": False}
    ev = {"first": 3, "potted": [], "rail": False, "rails": set()}
    assert judge(ev, "solid", set(range(16)), False)["foul"] == "No rail"
    ev = {"first": 3, "potted": [0, 3], "rail": True, "rails": set()}
    assert judge(ev, "solid", set(range(16)), False)["foul"] == "Scratch"
    ev = {"first": None, "potted": [], "rail": False, "rails": set()}
    assert judge(ev, "solid", set(range(16)), False)["foul"] == "No hit"
    cleared = {0, 8, 9, 10}
    ev = {"first": 8, "potted": [8], "rail": True, "rails": set()}
    assert judge(ev, "solid", cleared, False)["outcome"] == "win"
    ev = {"first": 8, "potted": [8, 0], "rail": True, "rails": set()}
    assert judge(ev, "solid", cleared, False)["outcome"] == "lose"
    ev = {"first": 3, "potted": [8], "rail": True, "rails": set()}
    assert judge(ev, "solid", set(range(16)), False)["outcome"] == "lose"
    ev = {"first": 8, "potted": [], "rail": True, "rails": set()}
    assert judge(ev, "solid", set(range(16)), False)["foul"] == "Wrong ball"
    ev = {"first": 9, "potted": [], "rail": True, "rails": set()}
    assert judge(ev, "solid", cleared, False)["foul"] == "Wrong ball"
    ev = {"first": 5, "potted": [], "rail": True, "rails": {1, 2, 3, 4}}
    assert judge(ev, None, set(range(16)), True)["foul"] == ""
    ev = {"first": 5, "potted": [], "rail": True, "rails": {1, 2}}
    assert judge(ev, None, set(range(16)), True)["foul"] == "Weak break"
    ev = {"first": 5, "potted": [8], "rail": True, "rails": {1, 2, 3, 4}}
    assert judge(ev, None, set(range(16)), True)["outcome"] == "rerack"

    # the planner finds the pot that is sitting there
    game.begin()
    game.ensure(200, 104)
    game.level = 2
    game.geo = make_geo(200, 104)
    game.balls = [game._ball(0, 70.0, 70.0), game._ball(1, 150.0, 70.0), game._ball(9, 60.0, 20.0)]
    for ident in range(2, 16):
        if ident != 9:
            game.balls.append(game._ball(ident, 1000.0 + ident, 1000.0))
            game.balls[-1]["alive"] = False
    game.balls.sort(key=lambda b: b["id"])
    game.groups = {"you": None, "cpu": "solid"}
    game.breaking = False
    found = options(game.balls, game.geo, (70.0, 70.0), {1})
    assert found, "straight pot is there"
    random.seed(4)
    game.plan_best = None
    for _ in game._plan("cpu"):
        pass
    score, angle, speed = game.plan_best
    assert score >= 100, game.plan_best

    # bots on both sides finish whole games
    random.seed(7)
    finished = 0
    started = time.time()
    longest = 0.0
    for match in range(3):
        game.begin()
        game.ensure(200, 104)
        game.level = 1
        game._rack("you" if match % 2 == 0 else "cpu")
        shots = 0
        while game.phase != "over" and shots < 160:
            shots += 1
            if game.phase == "place":
                spot = game._bot_spot("you")
                game.balls[0].update(x=spot[0], y=spot[1], vx=0.0, vy=0.0, alive=True)
                game.in_hand = False
                game.phase = "you"
            who = game.turn
            if game.phase == "cpu":
                if game.in_hand:
                    spot = game._bot_spot()
                    game.balls[0].update(x=spot[0], y=spot[1], vx=0.0, vy=0.0, alive=True)
                    game.in_hand = False
            tick = time.time()
            game.plan_best = None
            for _ in game._plan(who):
                pass
            longest = max(longest, time.time() - tick)
            _s, angle, speed = game.plan_best
            game._fire(angle, speed / VMAX)
            for _ in range(STALL + 5):
                game.on_timeout()
                if game.phase != "roll":
                    break
            assert game.phase != "roll"
        if game.phase == "over":
            finished += 1
            game.draw(cr, 200, 104)
    assert finished >= 1, "bots should finish at least one rack"
    print(f"eight ok ({finished}/3 racks cleared, slowest plan {longest * 1000:.0f} ms, {time.time() - started:.1f}s)")
