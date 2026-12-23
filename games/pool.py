"""Soccer pool. Pick a club, then drag a striker back and knock the ball in."""

import random
import time
from math import acos, atan2, cos, hypot, pi, sin

import cairo

from .base import Game
from .paint import fill_round, rgb, scrim, text

FIELD = rgb("#2a8645")
FIELD_DARK = rgb("#195e31")
STAND = rgb("#0c1d15")
NET = rgb("#10261a")
LINE = (1, 1, 1, 0.5)
GOLD = rgb("#f6c945")
BALL = rgb("#f7f4ec")
BALL_MARK = rgb("#2a2a2e")
INK = rgb("#f4f4f6")
DARK_INK = rgb("#102018")
POST = rgb("#f4f4f6")
CUE = (1, 1, 1, 0.9)
CARD = (0.03, 0.09, 0.06, 0.78)
MUTED = (1, 1, 1, 0.7)
LIMIT = 3
DISC_R = 4.6
BALL_R = 3.23  # five percent smaller than it was
PAGE = 8
# Depth is 0 at your own goal and 1 toward the halfway line. Across is 0 at the top.
PLANS = (
    ((0.18, 0.30), (0.18, 0.70), (0.50, 0.22), (0.50, 0.78), (0.82, 0.50)),
    ((0.15, 0.50), (0.50, 0.18), (0.50, 0.50), (0.50, 0.82), (0.85, 0.50)),
    ((0.20, 0.25), (0.20, 0.75), (0.50, 0.50), (0.82, 0.25), (0.82, 0.75)),
    ((0.20, 0.20), (0.20, 0.50), (0.20, 0.80), (0.70, 0.35), (0.70, 0.65)),
    ((0.15, 0.50), (0.45, 0.28), (0.45, 0.72), (0.85, 0.30), (0.85, 0.70)),
    ((0.20, 0.50), (0.50, 0.20), (0.50, 0.80), (0.75, 0.50), (0.95, 0.50)),
)
# Short names and kit colors in the spirit of well-known clubs. Fill, then the stripe.
CLUBS = (
    ("Barca", "#a50044", "#004d98"),
    ("Madrid", "#f6f4ef", "#c4a035"),
    ("Atleti", "#d4212c", "#f4f4f6"),
    ("City", "#6cabdd", "#1c2c5b"),
    ("United", "#da291c", "#fbe122"),
    ("Liverpool", "#c8102e", "#00b2a9"),
    ("Chelsea", "#034694", "#f4f4f6"),
    ("Arsenal", "#ef0107", "#f4f4f6"),
    ("Bayern", "#dc052d", "#0066b2"),
    ("Dortmund", "#fde100", "#161616"),
    ("PSG", "#004170", "#da291c"),
    ("Juve", "#161616", "#f4f4f6"),
    ("Milan", "#fb090b", "#161616"),
    ("Inter", "#0c1f8a", "#161616"),
    ("Napoli", "#12a0d7", "#f4f4f6"),
    ("Roma", "#8e1f2f", "#f0bc42"),
    # Nations. The stripe color is the star.
    ("Morocco", "#c1272d", "#006233"),
    ("Brazil", "#f7d117", "#009c3b"),
    ("Argentina", "#75aadb", "#f4f4f6"),
    ("France", "#1f3f94", "#ed2939"),
    ("Germany", "#f4f4f6", "#161616"),
    ("Spain", "#c60b1e", "#ffc400"),
    ("Portugal", "#c8102e", "#046a38"),
    ("England", "#f4f4f6", "#1c2c5b"),
    ("Italy", "#1d5fc0", "#f4f4f6"),
    ("Holland", "#f36c21", "#1c2c5b"),
    ("Belgium", "#c8102e", "#fde100"),
    ("Croatia", "#f4f4f6", "#d71920"),
    ("Senegal", "#00853f", "#fdef42"),
    ("Egypt", "#ce1126", "#161616"),
    ("Algeria", "#f4f4f6", "#006233"),
    ("Tunisia", "#e70013", "#f4f4f6"),
    ("Nigeria", "#008751", "#f4f4f6"),
    ("Ghana", "#fcd116", "#161616"),
    ("Japan", "#1c3f95", "#f4f4f6"),
    ("Korea", "#cd2e3a", "#f4f4f6"),
    ("USA", "#f4f4f6", "#b22234"),
    ("Mexico", "#006847", "#ce1126"),
    ("Uruguay", "#5eb6e4", "#161616"),
    ("Turkey", "#e30a17", "#f4f4f6"),
)
NATION_START = 16
GROUP_NAMES = ("Clubs", "Nations")
# Round name, how it feels, top shot power, wait before it thinks, how well it plays (0 to 1),
# aim error in radians (a mouse drag is good to about 0.04), and how often it settles for a
# second or third best shot. Nobody out-hits you: the top power never goes above yours (5.8).
ROUNDS = (
    ("R16", "Easy", 4.8, 10, 0.25, 0.07, 0.35),
    ("QF", "Medium", 5.4, 8, 0.55, 0.06, 0.32),
    ("SF", "Hard", 5.6, 6, 0.75, 0.055, 0.30),
    ("Final", "Fierce", 5.8, 4, 0.95, 0.05, 0.28),
)
YOU_POWER = 5.8
KICK_POWER = 2.4  # the first touch of every kick-off is a soft one, for both sides

# ----- coins, club upgrades, missions -----
# Every key lives in the save file. Missing ones fall back to these.
NEW_KEYS = {"coins": 0, "xp": 0, "up_power": 0, "up_aim": 0, "up_cap": 0, "ball": 0, "balls": 1, "best_run": 0,
            "m_day": 0, "m_0": 0, "m_1": 0, "m_2": 0, "m_claim": 0}
# key, label, price of each level
UPGRADES = (
    ("power", "Power", (80, 140, 220, 320, 450)),
    ("aim", "Aim", (60, 120, 200)),
    ("cap", "Captain", (100, 200, 350)),
)
POWER_STEP = 0.03  # every Power level: all your shots hit this much harder
CAP_STEP = 0.06    # every Captain level: the star disc hits this much harder on top
AIM_REACH = (1.0, 1.5, 2.1, 2.8)  # the dotted guide gets longer, and from level 2 it bounces off the sides
BALLS = (
    ("Classic", "#f7f4ec", "#2a2a2e", 0),
    ("Night", "#2b2f3a", "#f6c945", 120),
    ("Neon", "#d7ff3a", "#1d2a00", 200),
    ("Fire", "#ff7a2a", "#2b0d00", 300),
    ("Gold", "#f6c945", "#6b4d00", 500),
)
# what to count, what it says, how many, the prize
MISSIONS = (
    ("win", "Win 2 matches", 2, 40),
    ("goal", "Score 6 goals", 6, 40),
    ("clean", "Win without conceding", 1, 50),
    ("cup", "Win a cup round", 1, 50),
    ("streak", "Reach a streak of 3", 3, 60),
    ("play", "Play 3 matches", 3, 30),
)
LEVEL_PRIZE = 40
CAPTAIN = 2  # which disc wears the star
CUP_PRIZE = 120


def _speed(body):
    return hypot(body["vx"], body["vy"])


def _light(color):
    return color[0] + color[1] + color[2] > 2.15


def _mix(color, other, amount):
    return tuple(color[i] + (other[i] - color[i]) * amount for i in range(3))


def _poly(cr, cx, cy, radius, sides, rot):
    cr.new_path()
    for k in range(sides):
        ang = rot - pi / 2 + k * 2 * pi / sides
        px, py = cx + cos(ang) * radius, cy + sin(ang) * radius
        if k == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.close_path()


def _star(cr, cx, cy, outer, inner, rot):
    """Five pointed star path."""
    cr.new_path()
    for k in range(10):
        ang = rot - pi / 2 + k * pi / 5
        radius = outer if k % 2 == 0 else inner
        px, py = cx + cos(ang) * radius, cy + sin(ang) * radius
        if k == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.close_path()


def _coin(cr, cx, cy, radius):
    cr.new_path()
    cr.arc(cx, cy, radius + 0.5, 0, 2 * pi)
    cr.set_source_rgb(0.42, 0.28, 0.02)
    cr.fill()
    shine = cairo.RadialGradient(cx - radius * 0.35, cy - radius * 0.4, radius * 0.1, cx, cy, radius)
    shine.add_color_stop_rgb(0, 1.0, 0.93, 0.55)
    shine.add_color_stop_rgb(1, 0.95, 0.68, 0.12)
    cr.new_path()
    cr.arc(cx, cy, radius, 0, 2 * pi)
    cr.set_source(shine)
    cr.fill()
    cr.new_path()
    cr.arc(cx, cy, radius * 0.6, 0, 2 * pi)
    cr.set_source_rgba(0.55, 0.36, 0.03, 0.7)
    cr.set_line_width(max(0.5, radius * 0.16))
    cr.stroke()


class PoolGame(Game):
    game_id = "pool"
    title = "Pool"
    accent = (0.95, 0.78, 0.28)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.mode = ""
        self.turn = "you"
        self.you_score = 0
        self.cpu_score = 0
        self.drag = None
        self.drag_disc = None
        self.shown = False
        self.winner = ""
        self.goal_side = ""
        self.pause = 0
        self.roll_ticks = 0
        self.cpu_wait = 0
        self.you = []
        self.cpu = []
        self.ball = {"x": 0.0, "y": 0.0, "vx": 0.0, "vy": 0.0, "spin": 0.0}
        self.you_id = 0
        self.cpu_id = 1
        self.pick_for = "you"
        self.page = 0
        self.wheel = 0.0
        self.round_index = 0
        self.cpu_power = YOU_POWER
        self.cpu_pause = 8
        self.skill = 0.7
        self.aim = 0.05
        self.slip = 0.2
        self.kick = True
        self.thinking = False
        self.plan_queue = []
        self.plan_done = []
        self.plan_checks = []
        self.plan_stage = 1
        self.plan_best = None
        self.plan_ball = (0.0, 0.0)
        self.group = 0
        self.fx = []
        self.trail = []
        self.hits = []
        self.recording = False
        self.goal_ball = (0.0, 0.0)
        self.streak = 0
        self.reward = None
        self.note = ""
        self.club_ball = 0
        self.cache = None
        if not hasattr(self, "plan"):
            self.plan = 0

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.width = width
        self.height = height
        self.mouth_top = height * 0.34
        self.mouth_bot = height * 0.66
        self.started = True
        return True

    def _body(self, x, y):
        return {"x": x, "y": y, "vx": 0.0, "vy": 0.0, "spin": 0.0, "pop": 0.0, "cap": False}

    def _spot(self, depth, across, side):
        span = self.width * 0.36
        x = 16 + depth * span
        if side == "cpu":
            x = self.width - x
        y = 12 + across * (self.height - 24)
        return x, y

    def _place(self):
        count = len(PLANS)
        pick = random.randrange(count - 1)
        if pick >= self.plan % count:
            pick += 1
        self.plan = pick
        yours = PLANS[pick]
        theirs = yours
        self.kick = True
        self.you = [self._body(*self._spot(depth, across, "you")) for depth, across in yours]
        self.cpu = [self._body(*self._spot(depth, across, "cpu")) for depth, across in theirs]
        self.you[CAPTAIN]["cap"] = True
        self.cpu[CAPTAIN]["cap"] = True
        self.ball = self._body(self.width * 0.50, self.height * 0.50)
        self.drag = None
        self.drag_disc = None
        self.thinking = False
        self.cpu_wait = 0
        self.trail = []

    def _group_of(self, index):
        return 1 if int(index) >= NATION_START else 0

    def _group_range(self, group):
        return range(NATION_START, len(CLUBS)) if group else range(NATION_START)

    def _club(self, index):
        index = int(index) % len(CLUBS)
        name, fill, mark = CLUBS[index]
        return name, rgb(fill), rgb(mark)

    def _kit(self, side):
        return self._club(self.you_id if side == "you" else self.cpu_id)[1:]

    def _round(self):
        return ROUNDS[max(0, min(len(ROUNDS) - 1, self.round_index))]

    def _next_foe(self, you_id, round_index, previous):
        others = [index for index in self._group_range(self._group_of(you_id)) if index != you_id]
        pick = others[(you_id + 2 + round_index * 4) % len(others)]
        if pick == previous:
            pick = others[(others.index(pick) + 1) % len(others)]
        return pick

    def _save_cup(self):
        self.record["cup_on"] = 1
        self.record["cup_round"] = self.round_index
        self.record["cup_you"] = self.you_id
        self.record["cup_foe"] = self.cpu_id
        self._mark()

    def _resume_cup(self):
        you_id = int(self.record.get("cup_you", 0))
        foe_id = int(self.record.get("cup_foe", 1))
        if not 0 <= you_id < len(CLUBS):
            you_id = 0
        if not 0 <= foe_id < len(CLUBS) or foe_id == you_id:
            foe_id = self._next_foe(you_id, 0, -1)
        self.mode = "cup"
        self.you_id = you_id
        self.cpu_id = foe_id
        self.round_index = max(0, min(len(ROUNDS) - 1, int(self.record.get("cup_round", 0))))
        self.phase = "tie"

    # ----- coins, levels, missions -----

    def _n(self, key):
        try:
            return int(self.record.get(key, NEW_KEYS.get(key, 0)))
        except (TypeError, ValueError):
            return NEW_KEYS.get(key, 0)

    def _put(self, key, value):
        self.record[key] = int(value)
        self._mark()

    def _earn(self, amount):
        self._put("coins", self._n("coins") + int(amount))

    def _level(self):
        """Team level from lifetime XP: (level, xp into it, xp it takes)."""
        xp = self._n("xp")
        level = 0
        while xp >= 60 + 25 * level:
            xp -= 60 + 25 * level
            level += 1
        return level + 1, xp, 60 + 25 * level

    def _ladder(self, steps):
        """Opponent settings between the cup rounds, for the streak mode."""
        steps = max(0.0, min(len(ROUNDS) - 1.0, steps))
        low = int(steps)
        high = min(len(ROUNDS) - 1, low + 1)
        mix = steps - low
        a, b = ROUNDS[low], ROUNDS[high]
        blend = lambda i: a[i] + (b[i] - a[i]) * mix
        return blend(2), int(round(blend(3))), blend(4), blend(5), blend(6)

    def _day(self):
        return int(time.strftime("%Y%m%d"))

    def _missions(self):
        """Today's three missions: kind, text, target, prize, progress, claimed."""
        today = self._day()
        if self._n("m_day") != today:
            self.record["m_day"] = today
            for slot in range(3):
                self.record[f"m_{slot}"] = 0
            self.record["m_claim"] = 0
            self._mark()
        picks = random.Random(today).sample(range(len(MISSIONS)), 3)
        claimed = self._n("m_claim")
        out = []
        for slot, index in enumerate(picks):
            kind, label, target, prize = MISSIONS[index]
            out.append({
                "kind": kind, "text": label, "target": target, "prize": prize,
                "progress": min(target, self._n(f"m_{slot}")), "claimed": bool(claimed >> slot & 1),
            })
        return out

    def _credit(self, kind, amount=1, peak=False):
        for slot, mission in enumerate(self._missions()):
            if mission["kind"] != kind or mission["claimed"]:
                continue
            now = self._n(f"m_{slot}")
            self._put(f"m_{slot}", max(now, amount) if peak else now + amount)

    def _claimable(self):
        return sum(1 for m in self._missions() if m["progress"] >= m["target"] and not m["claimed"])

    def _claim(self, slot):
        mission = self._missions()[slot]
        if mission["claimed"]:
            self.note = "Already claimed"
        elif mission["progress"] < mission["target"]:
            self.note = f"{mission['progress']} of {mission['target']} so far"
        else:
            self._earn(mission["prize"])
            self._put("m_claim", self._n("m_claim") | (1 << slot))
            self.note = f"+{mission['prize']} coins"
            self._coin_burst(self.width * 0.8, 16)

    def _power_for(self, disc):
        scale = 1 + POWER_STEP * self._n("up_power")
        if disc.get("cap"):
            scale *= 1 + CAP_STEP * self._n("up_cap")
        return YOU_POWER * scale

    def _price(self, key):
        """Price of the next level, or None when it is maxed out."""
        for name, _label, prices in UPGRADES:
            if name == key:
                level = self._n(f"up_{key}")
                return prices[level] if level < len(prices) else None
        return None

    def _buy_upgrade(self, key):
        price = self._price(key)
        label = next(row[1] for row in UPGRADES if row[0] == key)
        if price is None:
            self.note = f"{label} is maxed out"
            return
        if self._n("coins") < price:
            self.note = f"{price - self._n('coins')} more coins for {label}"
            return
        self._put("coins", self._n("coins") - price)
        self._put(f"up_{key}", self._n(f"up_{key}") + 1)
        level = self._n(f"up_{key}")
        if key == "power":
            self.note = f"Power {level}: shots +{round(POWER_STEP * level * 100)}%"
        elif key == "cap":
            self.note = f"Captain {level}: star disc +{round(CAP_STEP * level * 100)}%"
        else:
            self.note = f"Aim {level}: longer guide" + (" with bounces" if level >= 2 else "")
        self._coin_burst(self.width * 0.5, 40)

    def _buy_ball(self):
        index = self.club_ball
        name, _base, _mark, price = BALLS[index]
        owned = self._n("balls") >> index & 1
        if owned:
            self._put("ball", index)
            self.note = f"{name} ball on"
            return
        if self._n("coins") < price:
            self.note = f"{price - self._n('coins')} more coins for {name}"
            return
        self._put("coins", self._n("coins") - price)
        self._put("balls", self._n("balls") | (1 << index))
        self._put("ball", index)
        self.note = f"{name} ball unlocked"
        self._coin_burst(self.width * 0.5, 80)

    def _skin(self):
        name, base, mark, _price = BALLS[max(0, min(len(BALLS) - 1, self._n("ball")))]
        return rgb(base), rgb(mark)

    def _finish_match(self, you_won):
        """Pay out coins and XP, and move the missions along."""
        self._credit("play")
        if you_won:
            self._credit("win")
            if self.cpu_score == 0:
                self._credit("clean")
            if self.mode == "cup":
                self._credit("cup")
            if self.mode == "run":
                self._credit("streak", self.streak, peak=True)
        lines = []
        if you_won:
            if self.mode == "cup":
                base = 25 + 12 * self.round_index
            elif self.mode == "run":
                base = 18 + 6 * min(self.streak, 12)
            else:
                base = 20
            lines.append(("Win", base))
        else:
            lines.append(("Played", 5))
        if self.you_score:
            lines.append(("Goals", 3 * self.you_score))
        if you_won and self.cpu_score == 0:
            lines.append(("Clean sheet", 10))
        coins = sum(amount for _label, amount in lines)
        xp = 10 + (12 if you_won else 0) + 3 * self.you_score
        before = self._level()[0]
        self._put("xp", self._n("xp") + xp)
        after = self._level()[0]
        level_up = 0
        if after > before:
            level_up = after
            lines.append(("Level up", LEVEL_PRIZE * (after - before)))
            coins += LEVEL_PRIZE * (after - before)
        self._earn(coins)
        self.reward = {"coins": coins, "lines": lines, "level": level_up}

    def _bonus(self, amount, label):
        self._earn(amount)
        if self.reward is not None:
            self.reward["coins"] += amount
            self.reward["lines"].append((label, amount))

    def _coin_burst(self, x, count):
        self._act("arm")
        for _ in range(min(count, 24)):
            self._spawn("coin", x + random.uniform(-10, 10), self.height * 0.5 + random.uniform(-6, 6),
                        random.uniform(-1.2, 1.2), random.uniform(-3.2, -1.4), random.randint(30, 52), GOLD, random.uniform(0.8, 1.1))

    def _arm_match(self):
        if self.mode == "cup":
            _name, _label, power, pause, skill, aim, slip = self._round()
        elif self.mode == "run":
            power, pause, skill, aim, slip = self._ladder(self.streak * 0.5)
        else:
            power, pause, skill, aim, slip = YOU_POWER, 8, 0.7, 0.05, 0.2
        self.reward = None
        self.fx = []
        self.cpu_power = power
        self.cpu_pause = pause
        self.skill = skill
        self.aim = aim
        self.slip = slip
        self.you_score = 0
        self.cpu_score = 0
        self.winner = ""
        self.goal_side = ""
        self.shown = False
        self.turn = "you"
        self.phase = "you"
        self.cpu_wait = 0
        self._place()

    def _discs(self):
        return self.you + self.cpu

    def _still(self):
        return _speed(self.ball) < 0.06 and all(_speed(body) < 0.06 for body in self._discs())

    def _cap(self, power):
        return min(power, KICK_POWER) if self.kick else power

    def _launch(self, body, pull, power_scale):
        dx = body["x"] - pull[0]
        dy = body["y"] - pull[1]
        dist = hypot(dx, dy)
        if dist < 4:
            return False
        force = min(dist, 42) / 42 * power_scale
        body["vx"] = dx / dist * force
        body["vy"] = dy / dist * force
        return True

    def _integrate(self, body):
        body["x"] += body["vx"]
        body["y"] += body["vy"]
        body["spin"] += _speed(body) * 0.18
        body["vx"] *= 0.972
        body["vy"] *= 0.972
        if _speed(body) < 0.06:
            body["vx"] = 0.0
            body["vy"] = 0.0

    def _walls(self, body, radius, scores):
        top = 5 + radius
        bottom = self.height - 5 - radius
        if body["y"] < top:
            body["y"] = top
            self._thud(body, abs(body["vy"]), body["x"], top - radius)
            body["vy"] = abs(body["vy"]) * 0.82
        elif body["y"] > bottom:
            body["y"] = bottom
            self._thud(body, abs(body["vy"]), body["x"], bottom + radius)
            body["vy"] = -abs(body["vy"]) * 0.82
        in_mouth = self.mouth_top < body["y"] < self.mouth_bot
        if scores and in_mouth:
            if body["x"] <= 6:
                return "cpu"
            if body["x"] >= self.width - 6:
                return "you"
            return None
        left = 8 + radius
        right = self.width - 8 - radius
        if body["x"] < left:
            body["x"] = left
            self._thud(body, abs(body["vx"]), left - radius, body["y"])
            body["vx"] = abs(body["vx"]) * 0.82
        elif body["x"] > right:
            body["x"] = right
            self._thud(body, abs(body["vx"]), right + radius, body["y"])
            body["vx"] = -abs(body["vx"]) * 0.82
        return None

    def _thud(self, body, speed, x, y):
        if self.recording and speed > 1.3:
            self.hits.append((x, y, speed, 1))
            body["pop"] = max(body.get("pop", 0.0), min(1.0, speed / 4))

    def _bump(self, left, right, left_r, right_r):
        dx = right["x"] - left["x"]
        dy = right["y"] - left["y"]
        dist = hypot(dx, dy) or 0.01
        reach = left_r + right_r
        if dist >= reach:
            return
        nx = dx / dist
        ny = dy / dist
        overlap = reach - dist
        left["x"] -= nx * overlap * 0.5
        left["y"] -= ny * overlap * 0.5
        right["x"] += nx * overlap * 0.5
        right["y"] += ny * overlap * 0.5
        rel = (left["vx"] - right["vx"]) * nx + (left["vy"] - right["vy"]) * ny
        if rel <= 0:
            return
        push = rel * 0.98
        if self.recording and rel > 0.9:
            self.hits.append((left["x"] + nx * left_r, left["y"] + ny * left_r, rel, 0))
            kick = min(1.0, rel / 3)
            left["pop"] = max(left.get("pop", 0.0), kick)
            right["pop"] = max(right.get("pop", 0.0), kick)
        left["vx"] -= push * nx
        left["vy"] -= push * ny
        right["vx"] += push * nx
        right["vy"] += push * ny

    def _pairs(self, bodies):
        for index, left in enumerate(bodies):
            for right in bodies[index + 1:]:
                self._bump(left, right, DISC_R, DISC_R)

    def _advance(self, you, cpu, ball):
        """One physics tick over the given bodies. Returns "you" or "cpu" when the ball scores."""
        discs = you + cpu
        for body in discs:
            self._integrate(body)
        self._integrate(ball)
        for body in discs:
            self._walls(body, DISC_R, False)
        scored = self._walls(ball, BALL_R, True)
        for _ in range(3):
            for disc in discs:
                self._bump(disc, ball, DISC_R, BALL_R)
            for disc in you:
                for foe in cpu:
                    self._bump(disc, foe, DISC_R, DISC_R)
            self._pairs(you)
            self._pairs(cpu)
        return scored

    def _step_roll(self):
        self.hits = []
        self.recording = True
        scored = self._advance(self.you, self.cpu, self.ball)
        self.recording = False
        self._react()
        if scored:
            self.goal_ball = (self.ball["vx"] * 0.6, self.ball["vy"] * 0.6)
            self._freeze()
            self.goal_side = scored
            self.phase = "goal"
            self.pause = 0
            self._celebrate(scored)
            return
        self.roll_ticks += 1
        if self._still() or self.roll_ticks > 260:
            self._finish_roll()

    def _spawn(self, kind, x, y, vx, vy, life, color, size=1.0, vr=0.0):
        if len(self.fx) >= 140:
            return
        self.fx.append({
            "kind": kind, "x": x, "y": y, "vx": vx, "vy": vy, "life": life, "max": life,
            "color": color, "size": size, "rot": random.uniform(0, 6.3), "vr": vr,
        })

    def _react(self):
        """Dust and sparks where things hit, a fading trail behind a fast ball."""
        for x, y, strength, kind in self.hits[:5]:
            if kind == 0:
                for _ in range(2 + int(min(3, strength))):
                    angle = random.uniform(0, 6.3)
                    speed = random.uniform(0.5, 1.4)
                    self._spawn("spark", x, y, cos(angle) * speed, sin(angle) * speed, random.randint(7, 12), (1, 0.97, 0.8))
                self._spawn("ring", x, y, 0, 0, 9, (1, 1, 1), 1.0)
            else:
                for _ in range(2):
                    self._spawn("dust", x, y, random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), random.randint(10, 15), (0.85, 1, 0.85), 1.2)
        ball = self.ball
        if _speed(ball) > 1.4:
            self.trail.append((ball["x"], ball["y"]))
            del self.trail[:-9]
        elif self.trail:
            del self.trail[0]
        for body in self._discs() + [ball]:
            if body.get("pop", 0.0):
                body["pop"] *= 0.8
                if body["pop"] < 0.03:
                    body["pop"] = 0.0

    def _tick_fx(self):
        alive = []
        for p in self.fx:
            p["life"] -= 1
            if p["life"] <= 0:
                continue
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            if p["kind"] == "coin":
                p["vy"] += 0.09
                p["vx"] *= 0.98
            if p["kind"] in ("conf", "star"):
                p["vy"] += 0.04
                p["vx"] *= 0.985
                p["rot"] += p["vr"]
            elif p["kind"] == "spark":
                p["vx"] *= 0.9
                p["vy"] *= 0.9
            alive.append(p)
        self.fx = alive

    def _celebrate(self, side):
        """Confetti out of the net, gold stars, and a shock ring."""
        right = side == "you"
        gx = self.width - 4 if right else 4
        gy = self.height / 2
        fill, mark = self._kit(side)
        palette = (fill, mark, GOLD, (1, 1, 1))
        direction = -1 if right else 1
        for _ in range(58):
            angle = random.uniform(-2.5, 2.5) * 0.5 + (pi if right else 0) + random.uniform(-0.7, 0.7)
            speed = random.uniform(0.8, 3.6)
            self._spawn(
                "conf", gx + direction * random.uniform(0, 8), gy + random.uniform(-14, 14),
                cos(angle) * speed, sin(angle) * speed - random.uniform(0.2, 1.2),
                random.randint(48, 90), random.choice(palette), random.uniform(0.8, 1.3), random.uniform(-0.4, 0.4),
            )
        for _ in range(9):
            angle = (pi if right else 0) + random.uniform(-1.1, 1.1)
            speed = random.uniform(1.0, 2.4)
            self._spawn("star", gx, gy, cos(angle) * speed, sin(angle) * speed - 0.6, random.randint(40, 70), GOLD, random.uniform(0.9, 1.4), random.uniform(-0.2, 0.2))
        self._spawn("ring", gx, gy, 0, 0, 22, GOLD, 3.0)
        if side == "you":
            for _ in range(7):
                angle = pi + random.uniform(-0.9, 0.9)
                speed = random.uniform(1.2, 2.6)
                self._spawn("coin", gx, gy, cos(angle) * speed, sin(angle) * speed - 1.4, random.randint(40, 62), GOLD, 1.0)

    def _net_roll(self):
        """After the goal the ball rolls on into the net and settles."""
        ball = self.ball
        vx, vy = self.goal_ball
        ball["x"] += vx
        ball["y"] += vy
        vx *= 0.88
        vy *= 0.88
        left_net = self.goal_side == "cpu"
        low, high = (BALL_R, 8 - 0.5) if left_net else (self.width - 8 + 0.5, self.width - BALL_R)
        if ball["x"] < low:
            ball["x"] = low
            vx = abs(vx) * 0.4
        elif ball["x"] > high:
            ball["x"] = high
            vx = -abs(vx) * 0.4
        ball["y"] = max(self.mouth_top + BALL_R, min(self.mouth_bot - BALL_R, ball["y"]))
        ball["spin"] += _speed({"vx": vx, "vy": vy}) * 0.18
        self.goal_ball = (vx, vy)

    def _freeze(self):
        for body in self._discs() + [self.ball]:
            body["vx"] = 0.0
            body["vy"] = 0.0

    def _finish_roll(self):
        self._freeze()
        self.phase = "cpu" if self.turn == "you" else "you"
        self.cpu_wait = 0
        self.thinking = False

    def _finish_cup(self, you_won):
        if not you_won:
            self.winner = "out"
            self.phase = "over"
            self.record["cup_on"] = 0
            self._mark()
            return
        if self.round_index >= len(ROUNDS) - 1:
            self.winner = "cup"
            self.phase = "over"
            self.record["cups"] = int(self.record.get("cups", 0)) + 1
            self.record["cup_on"] = 0
            self._bonus(CUP_PRIZE, "Cup")
            self._mark()
            return
        self.round_index += 1
        self.cpu_id = self._next_foe(self.you_id, self.round_index, self.cpu_id)
        self._save_cup()
        self.phase = "tie"

    def _score(self):
        if self.goal_side == "you":
            self.you_score += 1
            self._credit("goal")
        else:
            self.cpu_score += 1
        if self.you_score < LIMIT and self.cpu_score < LIMIT:
            self._place()
            self.turn = "cpu" if self.goal_side == "you" else "you"
            self.phase = self.turn
            self.cpu_wait = 0
            return
        you_won = self.you_score > self.cpu_score
        if self.mode == "run":
            if you_won:
                self.streak += 1
                self._put("best_run", max(self._n("best_run"), self.streak))
        self._finish_match(you_won)
        if self.mode == "cup":
            self._finish_cup(you_won)
            return
        self.winner = "you" if you_won else "cpu"
        self.phase = "over"
        if you_won:
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self._mark()

    def _targets(self, goal_x):
        """Spots in a goal to aim the ball at: straight in, the posts, and two bank shots."""
        mid = self.height * 0.5
        wall_top = 5 + BALL_R
        wall_bottom = self.height - 5 - BALL_R
        return (
            (goal_x, mid),
            (goal_x, self.mouth_top + 4),
            (goal_x, self.mouth_bot - 4),
            (goal_x, 2 * wall_top - mid),
            (goal_x, 2 * wall_bottom - mid),
        )

    def _shots(self, discs, ball, goal_x, fracs, straight_fracs):
        """Shots worth trying for one side: (disc index, angle, power fraction)."""
        reach = DISC_R + BALL_R
        out = []
        for index, disc in enumerate(discs):
            for tx, ty in self._targets(goal_x):
                dx, dy = tx - ball["x"], ty - ball["y"]
                length = hypot(dx, dy) or 1
                contact_x = ball["x"] - dx / length * reach
                contact_y = ball["y"] - dy / length * reach
                angle = atan2(contact_y - disc["y"], contact_x - disc["x"])
                for frac in fracs:
                    out.append((index, angle, frac))
            straight = atan2(ball["y"] - disc["y"], ball["x"] - disc["x"])
            for frac in straight_fracs:
                out.append((index, straight, frac))
        return out

    def _play_out(self, you, cpu, ball, side, index, angle, frac, power):
        """Play one shot out on copies of the table, using the real physics."""
        you = [dict(body) for body in you]
        cpu = [dict(body) for body in cpu]
        ball = dict(ball)
        shooter = (you if side == "you" else cpu)[index]
        force = frac * power
        shooter["vx"] = cos(angle) * force
        shooter["vy"] = sin(angle) * force
        scored = None
        ticks = 0
        for ticks in range(1, 241):
            scored = self._advance(you, cpu, ball)
            if scored:
                break
            if _speed(ball) < 0.06 and all(_speed(body) < 0.06 for body in you + cpu):
                break
        return scored, ticks, you, cpu, ball

    def _grade(self, scored, ticks, you, ball):
        """How good the table looks for the bot once a shot has settled."""
        if scored == "cpu":
            return 1000 - ticks * 0.2
        if scored == "you":
            return -1000
        width = self.width
        mid = self.height * 0.5
        value = (width - ball["x"]) * 0.55
        if ball["x"] < width * 0.45:
            value += 14 - min(14, abs(ball["y"] - mid) * 0.35)
        start = self.plan_ball
        if hypot(ball["x"] - start[0], ball["y"] - start[1]) < 2:
            value -= 45
        near = min(hypot(body["x"] - ball["x"], body["y"] - ball["y"]) for body in you)
        if ball["x"] > width * 0.3:
            value -= max(0.0, 38 - near) * 0.8
        if ball["x"] > width * 0.78 and abs(ball["y"] - mid) < (self.mouth_bot - self.mouth_top) * 0.7:
            value -= 35
        return value

    def _think_start(self):
        shots = self._shots(self.cpu, self.ball, 0.0, (0.55, 0.8, 1.0), (0.8, 1.0))
        random.shuffle(shots)
        keep = max(6, int(len(shots) * (0.3 + 0.7 * self.skill)))
        self.plan_queue = shots[:keep]
        self.plan_done = []
        self.plan_best = None
        self.plan_checks = []
        self.plan_ball = (self.ball["x"], self.ball["y"])
        self.plan_stage = 1
        self.thinking = True

    def _think_second(self):
        """Look one move further: drop shots that leave you a clean goal."""
        ranked = sorted(self.plan_done, reverse=True)
        picks = [shot for shot in ranked if shot[0] < 900][:3]
        self.plan_checks = []
        for value, index, angle, frac in picks:
            _scored, _ticks, you, cpu, ball = self._play_out(
                self.you, self.cpu, self.ball, "cpu", index, angle, frac, self._cap(self.cpu_power)
            )
            replies = self._shots(you, ball, float(self.width), (1.0,), (1.0,))
            self.plan_checks.append({"shot": (value, index, angle, frac), "table": (you, cpu, ball), "replies": replies, "threat": False})
        self.plan_stage = 2

    def _think_step(self, count=2):
        """Spend a little time on the plan. Returns True once the bot has made up its mind."""
        for _ in range(count):
            if self.plan_stage == 1:
                if self.plan_queue:
                    index, angle, frac = self.plan_queue.pop()
                    scored, ticks, you, _cpu, ball = self._play_out(
                        self.you, self.cpu, self.ball, "cpu", index, angle, frac, self._cap(self.cpu_power)
                    )
                    noise = (1 - self.skill) * 70
                    value = self._grade(scored, ticks, you, ball) + random.gauss(0, noise)
                    self.plan_done.append((value, index, angle, frac))
                    continue
                best = max(self.plan_done) if self.plan_done else None
                if self.skill >= 0.6 and best is not None and best[0] < 900:
                    self._think_second()
                    continue
                self.plan_best = best
                if best is not None and self.plan_done:
                    self.plan_best = self._settle([tuple(row) for row in self.plan_done])
                return True
            work = [check for check in self.plan_checks if check["replies"] and not check["threat"]]
            if not work:
                break
            check = work[0]
            index, angle, frac = check["replies"].pop()
            you, cpu, ball = check["table"]
            scored = self._play_out(you, cpu, ball, "you", index, angle, frac, 5.8)[0]
            if scored == "you":
                check["threat"] = True
        if self.plan_stage == 2 and not any(c["replies"] and not c["threat"] for c in self.plan_checks):
            hurt = {c["shot"] for c in self.plan_checks if c["threat"]}
            options = [
                (shot[0] - (500 if shot in hurt else 0), *shot[1:]) for shot in self.plan_done
            ]
            self.plan_best = self._settle(options)
            return True
        return False

    def _settle(self, options):
        """The best shot, or now and then the second or third best, as a person would."""
        if not options:
            return None
        ranked = sorted(options, reverse=True)
        if len(ranked) > 1 and random.random() < self.slip:
            fallbacks = [row for row in ranked[1:4] if row[0] > -900]
            if fallbacks:
                return random.choice(fallbacks)
        return ranked[0]

    def _cpu_fire(self):
        _value, index, angle, frac = self.plan_best
        angle += random.gauss(0, self.aim)
        disc = self.cpu[index]
        force = frac * self._cap(self.cpu_power) * (1 + random.gauss(0, self.aim * 0.8))
        self.kick = False
        disc["vx"] = cos(angle) * force
        disc["vy"] = sin(angle) * force
        self.thinking = False
        self.turn = "cpu"
        self.phase = "roll"
        self.roll_ticks = 0

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase in ("roll", "goal", "cpu") or self.fx:
            return 16
        return None

    def on_timeout(self):
        self._tick_fx()
        if self.phase == "roll":
            self._step_roll()
        elif self.phase == "goal":
            self.pause += 1
            self._net_roll()
            if self.pause > 62:
                self._score()
        elif self.phase == "cpu":
            self.cpu_wait += 1
            if self.cpu_wait <= self.cpu_pause:
                return
            if not self.thinking:
                self._think_start()
            if self._think_step() and self.plan_best is not None:
                self._cpu_fire()

    def _pick_you(self, x, y):
        best = None
        best_dist = DISC_R + 8
        for disc in self.you:
            dist = hypot(x - disc["x"], y - disc["y"])
            if dist <= best_dist:
                best = disc
                best_dist = dist
        return best

    def _inside(self, x, y, rect):
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def _home_rect(self, kind):
        half = (self.width - 16 - 4) / 2
        if kind == "show":
            return (6, 5, half + 2, 27)
        if kind == "cup":
            return (6 + half + 6, 5, half + 2, 27)
        if kind == "run":
            return (6, 35, half + 2, 27)
        if kind == "missions":
            return (6 + half + 6, 35, half + 2, 27)
        return (6, 65, self.width - 12, 21)

    def _new_rect(self):
        x, y, w, _h = self._home_rect("cup")
        return (x + w - 27, y + 3, 24, 11)

    def _mission_rect(self, slot):
        return (6, 17 + slot * 24, self.width - 12, 22)

    def _club_rect(self, row):
        return (6, 17 + row * 18, self.width - 12, 16)

    def _club_buy_rect(self, row):
        x, y, w, h = self._club_rect(row)
        return (x + w - 54, y + 1.5, 51, h - 3)

    def _pick_rect(self, slot):
        col = slot % 2
        row = slot // 2
        gap = 4
        left = 6
        cell_w = (self.width - 12 - gap) / 2
        return (left + col * (cell_w + gap), 16 + row * 18, cell_w, 16)

    def _footer_rect(self, kind):
        if kind == "back":
            return (6, self.height - 15, 46, 13)
        if kind == "group":
            return (self.width / 2 - 28, self.height - 15, 56, 13)
        return (self.width - 52, self.height - 15, 46, 13)

    def _pages(self):
        return (len(self._group_range(self.group)) + PAGE - 1) // PAGE

    def _slot_club(self, slot):
        members = self._group_range(self.group)
        offset = self.page * PAGE + slot
        if offset >= len(members):
            return None
        return members[offset]

    def _hit_club(self, x, y):
        for slot in range(PAGE):
            index = self._slot_club(slot)
            if index is None:
                return None
            if self._inside(x, y, self._pick_rect(slot)):
                return index
        return None

    def _pick_back(self):
        if self.pick_for == "cpu":
            self.pick_for = "you"
            self.group = self._group_of(self.you_id)
            self.page = 0
            self.wheel = 0.0
            return
        self.phase = "home"

    def _home_press(self, x, y):
        if self._inside(x, y, self._home_rect("show")):
            self.mode = "show"
            self.pick_for = "you"
            self.group = 0
            self.page = 0
            self.wheel = 0.0
            self.phase = "pick"
            return
        if self._inside(x, y, self._home_rect("run")):
            self.mode = "run"
            self.pick_for = "you"
            self.group = 0
            self.page = 0
            self.wheel = 0.0
            self.streak = 0
            self.phase = "pick"
            return
        if self._inside(x, y, self._home_rect("missions")):
            self.note = "Tap a finished mission to claim it"
            self.phase = "missions"
            return
        if self._inside(x, y, self._home_rect("club")):
            self.note = "Spend coins on your team"
            self.club_ball = max(0, min(len(BALLS) - 1, self._n("ball")))
            self.phase = "club"
            return
        if not self._inside(x, y, self._home_rect("cup")):
            return
        saved = int(self.record.get("cup_on", 0))
        if saved and self._inside(x, y, self._new_rect()):
            self.record["cup_on"] = 0
            self._mark()
            saved = 0
        if saved:
            self._resume_cup()
            return
        self.mode = "cup"
        self.pick_for = "you"
        self.group = 0
        self.page = 0
        self.wheel = 0.0
        self.phase = "pick"

    def _pick_press(self, x, y):
        if self._inside(x, y, self._footer_rect("back")):
            self._pick_back()
            return
        if self._inside(x, y, self._footer_rect("next")):
            self.page = (self.page + 1) % self._pages()
            return
        if self._inside(x, y, self._footer_rect("group")):
            self.group = 1 - self.group
            self.page = 0
            self.wheel = 0.0
            return
        index = self._hit_club(x, y)
        if index is None:
            return
        if self.pick_for == "cpu" and index == self.you_id:
            return
        if self.pick_for == "you":
            self.you_id = index
            if self.mode == "cup":
                self.round_index = 0
                self.cpu_id = self._next_foe(index, 0, -1)
                self._save_cup()
                self.phase = "tie"
            elif self.mode == "run":
                self.streak = 0
                self.cpu_id = self._next_foe(index, 0, -1)
                self._arm_match()
            else:
                self.pick_for = "cpu"
                self.group = self._group_of(index)
                self.page = 0
                self.wheel = 0.0
            return
        self.cpu_id = index
        self._arm_match()

    def _missions_press(self, x, y):
        if self._inside(x, y, self._footer_rect("back")):
            self.phase = "home"
            return
        for slot in range(3):
            if self._inside(x, y, self._mission_rect(slot)):
                self._claim(slot)
                return

    def _club_press(self, x, y):
        if self._inside(x, y, self._footer_rect("back")):
            self.phase = "home"
            return
        for row, (key, _label, _prices) in enumerate(UPGRADES):
            if self._inside(x, y, self._club_rect(row)):
                self._buy_upgrade(key)
                return
        row = len(UPGRADES)
        if self._inside(x, y, self._club_buy_rect(row)):
            self._buy_ball()
        elif self._inside(x, y, self._club_rect(row)):
            self.club_ball = (self.club_ball + 1) % len(BALLS)
            owned = self._n("balls") >> self.club_ball & 1
            name, _base, _mark, price = BALLS[self.club_ball]
            self.note = f"{name} · " + ("yours" if owned else f"{price} coins")

    def on_scroll(self, delta):
        if self.phase != "pick" or not delta:
            return False
        self.wheel += delta
        moved = False
        pages = self._pages()
        while self.wheel >= 1:
            self.wheel -= 1
            self.page = (self.page + 1) % pages
            moved = True
        while self.wheel <= -1:
            self.wheel += 1
            self.page = (self.page - 1) % pages
            moved = True
        return moved

    def on_motion(self, x, y, width, height):
        if self.drag is None:
            return False
        self.drag = (x, y)
        return True

    def on_press(self, x, y, width, height, button=1):
        if not self.started:
            return
        if button == 3 and self.phase == "pick":
            self._pick_back()
            return
        if button == 3 and self.phase in ("missions", "club"):
            self.phase = "home"
            return
        if button != 1:
            return
        if self.phase == "home":
            self._home_press(x, y)
            return
        if self.phase == "missions":
            self._missions_press(x, y)
            return
        if self.phase == "club":
            self._club_press(x, y)
            return
        if self.phase == "pick":
            self._pick_press(x, y)
            return
        if self.phase == "tie":
            self._arm_match()
            return
        if self.phase == "over":
            if self.mode == "run" and self.winner == "you":
                self.cpu_id = self._next_foe(self.you_id, self.streak, self.cpu_id)
                self._arm_match()
            else:
                self.phase = "home"
            return
        disc = self._pick_you(x, y)
        if self.phase != "you" or disc is None:
            return
        self.drag_disc = disc
        self.drag = (x, y)

    def on_button_release(self, x, y, width, height, button=1):
        if self.drag is None or button != 1:
            return
        pull = self.drag
        disc = self.drag_disc
        self.drag = None
        self.drag_disc = None
        if self.phase != "you" or disc is None:
            return
        if not self._launch(disc, pull, self._cap(self._power_for(disc))):
            return
        self.kick = False
        self.shown = True
        self.turn = "you"
        self.phase = "roll"
        self.roll_ticks = 0
        self._act("arm")

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "home":
            return f"{self._n('coins')}c · Lv {self._level()[0]}"
        if self.phase == "missions":
            return "Missions"
        if self.phase == "club":
            return f"{self._n('coins')}c"
        if self.phase == "pick":
            return "You" if self.pick_for == "you" else "Foe"
        if self.phase == "tie":
            return self._round()[0]
        if self.phase == "over":
            if self.mode == "run":
                return f"Streak {self.streak}"
            if self.winner == "cup":
                return "Cup"
            if self.winner == "out":
                return "Out"
            index = self.you_id if self.winner == "you" else self.cpu_id
            return self._club(index)[0]
        if self.phase == "you" and self.kick:
            return "Soft kick"
        if self.phase == "you" and not self.shown:
            return self._round()[0] if self.mode == "cup" else "Drag"
        score = f"{self.you_score}-{self.cpu_score}"
        if self.mode == "cup":
            return f"{self._round()[0]} {score}"
        if self.mode == "run":
            return f"S{self.streak} {score}"
        return score

    def menu_line(self):
        return f"Lv {self._level()[0]} · {self._n('coins')}c"

    def _disc(self, cr, body, radius, fill, mark, lift=0.0):
        x = body["x"]
        y = body["y"]
        r = radius * (1 + 0.16 * body.get("pop", 0.0))
        cr.save()
        cr.translate(x + 0.7, y + 1.4)
        cr.scale(1.0, 0.8)
        cr.new_path()
        cr.arc(0, 0, radius * (1 - lift * 0.04), 0, 2 * pi)
        cr.set_source_rgba(0, 0, 0, max(0.1, 0.32 - lift * 0.03))
        cr.fill()
        cr.restore()
        y -= lift
        cr.new_path()
        cr.arc(x, y, r + 0.6, 0, 2 * pi)
        cr.set_source_rgb(0.04, 0.07, 0.05)
        cr.fill()
        shine = cairo.RadialGradient(x - r * 0.38, y - r * 0.42, r * 0.1, x, y, r * 1.05)
        shine.add_color_stop_rgb(0, *_mix(fill, (1, 1, 1), 0.34))
        shine.add_color_stop_rgb(0.55, *fill)
        shine.add_color_stop_rgb(1, *_mix(fill, (0, 0, 0), 0.26))
        cr.new_path()
        cr.arc(x, y, r, 0, 2 * pi)
        cr.set_source(shine)
        cr.fill()
        cr.save()
        cr.new_path()
        cr.arc(x, y, r, 0, 2 * pi)
        cr.clip()
        if body.get("cap"):
            _star(cr, x, y, r * 0.66, r * 0.28, body["spin"] * 0.5)
            cr.set_source_rgb(*mark)
            cr.fill()
        else:
            cr.translate(x, y)
            cr.rotate(body["spin"] * 0.5)
            cr.rectangle(-r, -r * 0.2, r * 2, r * 0.4)
            cr.set_source_rgba(*mark, 0.92)
            cr.fill()
        cr.restore()
        if body.get("cap"):
            cr.new_path()
            cr.arc(x, y, r * 0.9, 0, 2 * pi)
            cr.set_source_rgba(*GOLD, 0.95)
            cr.set_line_width(0.8)
            cr.stroke()

    def _ball(self, cr, body):
        x = body["x"]
        y = body["y"]
        r = BALL_R * (1 + 0.12 * body.get("pop", 0.0))
        base, patch = self._skin()
        cr.save()
        cr.translate(x + 0.6, y + 1.2)
        cr.scale(1.0, 0.8)
        cr.new_path()
        cr.arc(0, 0, BALL_R, 0, 2 * pi)
        cr.set_source_rgba(0, 0, 0, 0.3)
        cr.fill()
        cr.restore()
        cr.new_path()
        cr.arc(x, y, r + 0.5, 0, 2 * pi)
        cr.set_source_rgb(0.05, 0.07, 0.06)
        cr.fill()
        shine = cairo.RadialGradient(x - r * 0.4, y - r * 0.4, r * 0.1, x, y, r)
        shine.add_color_stop_rgb(0, *_mix(base, (1, 1, 1), 0.7))
        shine.add_color_stop_rgb(1, *_mix(base, (0, 0, 0), 0.16))
        cr.new_path()
        cr.arc(x, y, r, 0, 2 * pi)
        cr.set_source(shine)
        cr.fill()
        cr.save()
        cr.new_path()
        cr.arc(x, y, r, 0, 2 * pi)
        cr.clip()
        spin = body["spin"]
        cr.set_source_rgb(*patch)
        # a patch in the middle and a few on the edge, so the roll reads
        _poly(cr, x, y, r * 0.5, 5, spin)
        cr.fill()
        for k in range(5):
            ang = spin + k * 2 * pi / 5 + pi / 5
            _poly(cr, x + cos(ang) * r * 1.05, y + sin(ang) * r * 1.05, r * 0.42, 5, ang)
            cr.fill()
        cr.restore()

    def _swatch(self, cr, cx, cy, radius, fill, mark):
        cr.new_path()
        cr.arc(cx, cy, radius + 0.7, 0, 2 * pi)
        cr.set_source_rgb(0.04, 0.07, 0.05)
        cr.fill()
        shine = cairo.RadialGradient(cx - radius * 0.38, cy - radius * 0.42, radius * 0.1, cx, cy, radius * 1.05)
        shine.add_color_stop_rgb(0, *_mix(fill, (1, 1, 1), 0.3))
        shine.add_color_stop_rgb(0.55, *fill)
        shine.add_color_stop_rgb(1, *_mix(fill, (0, 0, 0), 0.22))
        cr.new_path()
        cr.arc(cx, cy, radius, 0, 2 * pi)
        cr.set_source(shine)
        cr.fill()
        cr.save()
        cr.new_path()
        cr.arc(cx, cy, radius, 0, 2 * pi)
        cr.clip()
        cr.translate(cx, cy)
        cr.rotate(-0.5)
        cr.rectangle(-radius, -radius * 0.2, radius * 2, radius * 0.4)
        cr.set_source_rgba(*mark, 0.92)
        cr.fill()
        cr.restore()

    def _guide(self, x, y, ux, uy, length, bounce):
        """Points along the dotted guide. From Aim level 2 it carries on off the top and bottom walls."""
        top = 5 + BALL_R
        bottom = self.height - 5 - BALL_R
        pts = [(x, y)]
        left = length
        for _ in range(3 if bounce else 1):
            if uy > 1e-6:
                reach = (bottom - y) / uy
            elif uy < -1e-6:
                reach = (top - y) / uy
            else:
                reach = 1e9
            step = min(left, max(reach, 0.0))
            x += ux * step
            y += uy * step
            pts.append((x, y))
            left -= step
            if left <= 0.5 or not bounce:
                break
            uy = -uy
        return pts, (ux, uy)

    def _cue(self, cr):
        if self.drag is None or self.phase != "you":
            return
        disc = self.drag_disc
        if disc is None:
            return
        dx = disc["x"] - self.drag[0]
        dy = disc["y"] - self.drag[1]
        dist = hypot(dx, dy)
        if dist < 2:
            return
        ux, uy = dx / dist, dy / dist
        cap = self._cap(self._power_for(disc))
        power = min(dist, 42) / 42 * cap / YOU_POWER
        shown = min(1.0, power)
        level = min(len(AIM_REACH) - 1, self._n("up_aim"))
        reach = (8 + power * 38) * AIM_REACH[level]
        color = _mix((1, 1, 1), (1.0, 0.45, 0.2), shown)
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        # the pull back, a short band on the far side of the striker
        cr.set_source_rgba(*color, 0.55)
        cr.set_line_width(1.4)
        cr.move_to(disc["x"] - ux * (DISC_R + 1), disc["y"] - uy * (DISC_R + 1))
        cr.line_to(disc["x"] - ux * (DISC_R + 1 + shown * 9), disc["y"] - uy * (DISC_R + 1 + shown * 9))
        cr.stroke()
        # dotted line out in front, with an arrow head
        cr.set_dash([1.2, 2.4])
        cr.set_source_rgba(*color, 0.95)
        cr.set_line_width(1.5)
        sx, sy = disc["x"] + ux * (DISC_R + 2), disc["y"] + uy * (DISC_R + 2)
        pts, (ex_dir_x, ex_dir_y) = self._guide(sx, sy, ux, uy, reach, level >= 2)
        cr.move_to(*pts[0])
        for point in pts[1:]:
            cr.line_to(*point)
        cr.stroke()
        cr.set_dash([])
        cr.set_line_width(1.5)
        ex, ey = pts[-1]
        heading = atan2(ex_dir_y, ex_dir_x)
        for turn in (2.6, -2.6):
            cr.move_to(ex, ey)
            cr.line_to(ex + cos(heading + turn) * 3.6, ey + sin(heading + turn) * 3.6)
        cr.stroke()
        cr.new_path()
        cr.arc(disc["x"], disc["y"], DISC_R + 2.6, 0, 2 * pi)
        cr.set_source_rgba(*color, 0.9)
        cr.set_line_width(1.1)
        cr.stroke()
        cr.restore()

    def _build_pitch(self, cr, width, height):
        top = 5
        bottom = height - 5
        cr.set_source_rgb(*STAND)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        # crowd and advertising boards
        crowd = random.Random(11)
        palette = ((0.9, 0.25, 0.25), (0.95, 0.95, 0.95), (0.25, 0.45, 0.9), (0.95, 0.8, 0.25), (0.55, 0.6, 0.65))
        for band_top in (0.0, height - 3.0):
            x = 0.0
            while x < width:
                cr.set_source_rgba(*crowd.choice(palette), crowd.uniform(0.55, 0.95))
                cr.rectangle(x, band_top + crowd.uniform(0.0, 1.6), 1.5, 1.4)
                cr.fill()
                x += crowd.uniform(1.8, 2.8)
        boards = ((0.15, 0.3, 0.7), (0.7, 0.18, 0.18), (0.9, 0.8, 0.25), (0.2, 0.55, 0.35))
        for i in range(int(width // 14) + 1):
            cr.set_source_rgb(*boards[i % len(boards)])
            cr.rectangle(i * 14, 3.1, 12, 1.5)
            cr.rectangle(i * 14, height - 4.6, 12, 1.5)
            cr.fill()
        # mown stripes, dark green lines across the pitch
        count = 10
        band = width / count
        for i in range(count):
            cr.set_source_rgb(*(FIELD if i % 2 == 0 else FIELD_DARK))
            cr.rectangle(i * band, top, band + 0.6, bottom - top)
            cr.fill()
        mid_y = height / 2
        goal_h = self.mouth_bot - self.mouth_top
        cr.set_source_rgba(*LINE)
        cr.set_line_width(1)
        cr.rectangle(8.5, top + 0.5, width - 17, bottom - top - 1)
        cr.stroke()
        cr.move_to(width / 2, top + 0.5)
        cr.line_to(width / 2, bottom - 0.5)
        cr.stroke()
        cr.new_path()
        cr.arc(width / 2, mid_y, 15, 0, 2 * pi)
        cr.stroke()
        cr.new_path()
        cr.arc(width / 2, mid_y, 1.1, 0, 2 * pi)
        cr.fill()
        box_h = min(bottom - top - 12, goal_h * 1.9)
        small_h = goal_h * 1.15
        for sign, edge in ((1, 8.5), (-1, width - 8.5)):
            cr.rectangle(edge if sign > 0 else edge - 26, mid_y - box_h / 2, 26, box_h)
            cr.stroke()
            cr.rectangle(edge if sign > 0 else edge - 11, mid_y - small_h / 2, 11, small_h)
            cr.stroke()
            spot = edge + sign * 19
            cr.new_path()
            cr.arc(spot, mid_y, 0.9, 0, 2 * pi)
            cr.fill()
            reach = acos(max(-1, min(1, (26 - 19) / 14)))
            cr.new_path()
            if sign > 0:
                cr.arc(spot, mid_y, 14, -reach, reach)
            else:
                cr.arc(spot, mid_y, 14, pi - reach, pi + reach)
            cr.stroke()
        for cx, cy, a0 in ((8.5, top + 0.5, 0), (width - 8.5, top + 0.5, pi / 2), (width - 8.5, bottom - 0.5, pi), (8.5, bottom - 0.5, 3 * pi / 2)):
            cr.new_path()
            cr.arc(cx, cy, 3, a0, a0 + pi / 2)
            cr.stroke()
        # the two nets
        for left in (True, False):
            nx = 0 if left else width - 8
            cr.set_source_rgb(*NET)
            cr.rectangle(nx, self.mouth_top, 8, goal_h)
            cr.fill()
            cr.save()
            cr.rectangle(nx, self.mouth_top, 8, goal_h)
            cr.clip()
            cr.set_source_rgba(1, 1, 1, 0.26)
            cr.set_line_width(0.6)
            for k in range(-10, int(goal_h) + 10, 3):
                cr.move_to(nx, self.mouth_top + k)
                cr.line_to(nx + 8, self.mouth_top + k + 8)
                cr.move_to(nx, self.mouth_top + k + 8)
                cr.line_to(nx + 8, self.mouth_top + k)
            cr.stroke()
            cr.restore()
            cr.set_source_rgb(*POST)
            cr.rectangle(nx, self.mouth_top - 1.4, 8, 1.6)
            cr.rectangle(nx, self.mouth_bot - 0.2, 8, 1.6)
            cr.fill()
            post_x = 6.8 if left else width - 8
            cr.rectangle(post_x, self.mouth_top - 1.4, 1.2, 1.6)
            cr.rectangle(post_x, self.mouth_bot - 0.2, 1.2, 1.6)
            cr.fill()

    def _draw_pitch(self, cr, width, height):
        key = (int(width), int(height))
        if self.cache is None or self.cache[0] != key:
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, key[0], key[1])
            self._build_pitch(cairo.Context(surface), width, height)
            self.cache = (key, surface)
        cr.set_source_surface(self.cache[1], 0, 0)
        cr.paint()

    def _draw_stars(self, cr, width):
        """Goals as stars on the top board: gold once scored, a hollow outline until then."""
        for score, x0, sign in ((self.you_score, 11.0, 1), (self.cpu_score, width - 11.0, -1)):
            span = 6 * (LIMIT - 1)
            pill = x0 - 5.5 if sign > 0 else x0 - span - 5.5
            fill_round(cr, pill, 0.4, span + 11, 5.6, 2.8, (0.02, 0.05, 0.04, 0.78))
            for k in range(LIMIT):
                cx = x0 + sign * k * 6
                _star(cr, cx, 3.2, 2.5, 1.1, 0.0)
                if k < score:
                    cr.set_source_rgb(*GOLD)
                    cr.fill()
                else:
                    cr.set_source_rgba(1, 1, 1, 0.3)
                    cr.set_line_width(0.6)
                    cr.stroke()

    def _draw_fx(self, cr):
        for p in self.fx:
            fade = min(1.0, p["life"] / 14)
            r, g, b = p["color"]
            kind = p["kind"]
            if kind == "conf":
                cr.save()
                cr.translate(p["x"], p["y"])
                cr.rotate(p["rot"])
                w = 2.8 * p["size"]
                h = 0.5 + 1.4 * p["size"] * abs(cos(p["rot"] * 1.7))
                cr.rectangle(-w / 2, -h / 2, w, h)
                cr.set_source_rgba(r, g, b, fade)
                cr.fill()
                cr.restore()
            elif kind == "coin":
                cr.push_group()
                _coin(cr, p["x"], p["y"], 2.2 * p["size"])
                cr.pop_group_to_source()
                cr.paint_with_alpha(fade)
            elif kind == "star":
                _star(cr, p["x"], p["y"], 2.6 * p["size"], 1.1 * p["size"], p["rot"])
                cr.set_source_rgba(r, g, b, fade)
                cr.fill()
            elif kind == "spark":
                cr.rectangle(p["x"] - 0.6, p["y"] - 0.6, 1.2, 1.2)
                cr.set_source_rgba(r, g, b, fade)
                cr.fill()
            elif kind == "dust":
                grow = 1 - p["life"] / p["max"]
                cr.new_path()
                cr.arc(p["x"], p["y"], p["size"] * (1 + grow * 1.8), 0, 2 * pi)
                cr.set_source_rgba(r, g, b, 0.3 * (1 - grow))
                cr.fill()
            elif kind == "ring":
                grow = 1 - p["life"] / p["max"]
                cr.new_path()
                cr.arc(p["x"], p["y"], p["size"] * (1.5 + grow * 8), 0, 2 * pi)
                cr.set_source_rgba(r, g, b, 0.85 * (1 - grow))
                cr.set_line_width(1.1)
                cr.stroke()

    def _shout(self, cr, label, cx, cy, size, fill, scale=1.0):
        cr.save()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(size)
        ext = cr.text_extents(label)
        cr.translate(cx, cy)
        cr.scale(scale, scale)
        cr.move_to(-ext.x_advance / 2, -ext.y_bearing - ext.height / 2)
        cr.text_path(label)
        cr.set_source_rgba(0.02, 0.06, 0.04, 0.9)
        cr.set_line_width(2.6)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
        cr.set_source_rgb(*fill)
        cr.fill()
        cr.restore()

    def _draw_goal(self, cr, width, height):
        t = min(1.0, self.pause / 9)
        ease = 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2
        fade = 1.0 if self.pause < 52 else max(0.0, (62 - self.pause) / 10)
        fill, mark = self._kit(self.goal_side)
        cr.push_group()
        band = 27 * min(1.0, ease)
        cr.set_source_rgba(0.02, 0.05, 0.04, 0.64)
        cr.rectangle(0, height / 2 - band / 2, width, band)
        cr.fill()
        cr.set_source_rgb(*fill)
        cr.rectangle(0, height / 2 - band / 2, width, 1.6)
        cr.rectangle(0, height / 2 + band / 2 - 1.6, width, 1.6)
        cr.fill()
        cr.set_source_rgb(*mark)
        cr.rectangle(0, height / 2 - band / 2 + 1.6, width, 0.8)
        cr.rectangle(0, height / 2 + band / 2 - 2.4, width, 0.8)
        cr.fill()
        self._shout(cr, "GOAL!", width / 2, height / 2 - 3.5, 15, GOLD, 0.4 + 0.6 * ease)
        text(cr, self._club(self.you_id if self.goal_side == "you" else self.cpu_id)[0], 0, height / 2 + 4, width, 10, 7.5, INK, weight="bold")
        cr.pop_group_to_source()
        cr.paint_with_alpha(fade)

    def _draw_net_flash(self, cr, width):
        if self.phase != "goal" or self.pause > 14:
            return
        left = self.goal_side == "cpu"
        nx = 0 if left else width - 8
        cr.set_source_rgba(1, 1, 1, 0.5 * (1 - self.pause / 14))
        cr.rectangle(nx, self.mouth_top, 8, self.mouth_bot - self.mouth_top)
        cr.fill()

    def _chip(self, cr, right, y, amount, size=8.5):
        """Coin and amount, ending at the right edge."""
        label = str(amount)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(size)
        wide = cr.text_extents(label).x_advance
        text(cr, label, right - wide - 1, y, wide + 2, 12, size, GOLD, weight="bold", align="right")
        _coin(cr, right - wide - 7, y + 6, 4.1)

    def _draw_home(self, cr, width, height):
        self._draw_pitch(cr, width, height)
        scrim(cr, width, height)
        saved = int(self.record.get("cup_on", 0))
        cup_line = "R16 to the final"
        if saved:
            name = ROUNDS[max(0, min(len(ROUNDS) - 1, int(self.record.get("cup_round", 0))))][0]
            foe = self._club(int(self.record.get("cup_foe", 1)))[0]
            cup_line = f"{name} · {foe}"
        best = self._n("best_run")
        missions = self._missions()
        done = sum(1 for m in missions if m["claimed"])
        ready = self._claimable()
        tiles = (
            ("show", "Exhibition", "Pick both teams"),
            ("cup", "Cup", cup_line),
            ("run", "Streak", f"Best {best}" if best else "Win to climb"),
            ("missions", "Missions", "Claim your coins!" if ready else f"{done}/3 done today"),
        )
        for kind, title, subtitle in tiles:
            x, y, w, h = self._home_rect(kind)
            fill_round(cr, x, y, w, h, 6, CARD)
            if kind == "missions" and ready:
                fill_round(cr, x, y, w, h, 6, (0.95, 0.78, 0.28, 0.22))
            narrow = 28 if kind == "cup" and saved else 8
            text(cr, title, x + 7, y + 2, w - 14 - narrow, 13, 9.5, INK, weight="bold", align="left")
            text(cr, subtitle, x + 7, y + 15, w - 12, 10, 7, GOLD if (kind == "missions" and ready) else MUTED, align="left")
            if kind == "missions" and ready:
                cr.new_path()
                cr.arc(x + w - 8, y + 8, 3.4, 0, 2 * pi)
                cr.set_source_rgb(1.0, 0.36, 0.3)
                cr.fill()
        if saved:
            nx, ny, nw, nh = self._new_rect()
            fill_round(cr, nx, ny, nw, nh, 3, (0.95, 0.78, 0.28, 0.9))
            text(cr, "New", nx, ny, nw, nh, 7, DARK_INK, weight="bold")
        x, y, w, h = self._home_rect("club")
        fill_round(cr, x, y, w, h, 6, CARD)
        text(cr, "Club", x + 7, y + 1, 40, h - 2, 9.5, INK, weight="bold", align="left")
        ups = self._n("up_power") + self._n("up_aim") + self._n("up_cap")
        text(cr, f"Upgrades {ups}/{sum(len(row[2]) for row in UPGRADES)} · {BALLS[min(self._n('ball'), len(BALLS) - 1)][0]} ball", x + 44, y + 1, w - 50, h - 2, 7, MUTED, align="right")
        # coins and team level
        self._chip(cr, 58, height - 14, self._n("coins"))
        level, into, need = self._level()
        text(cr, f"Lv {level}", width - 112, height - 14, 24, 12, 8, INK, weight="bold", align="left")
        bx, by, bw = width - 86, height - 10, 78
        fill_round(cr, bx, by, bw, 4.4, 2.2, (1, 1, 1, 0.18))
        fill_round(cr, bx, by, max(3.0, bw * into / need), 4.4, 2.2, GOLD)
        self._draw_fx(cr)

    def _draw_missions(self, cr, width, height):
        self._draw_pitch(cr, width, height)
        scrim(cr, width, height)
        text(cr, "Missions", 8, 1, 90, 15, 10.5, INK, weight="bold", align="left")
        self._chip(cr, width - 8, 2, self._n("coins"))
        for slot, mission in enumerate(self._missions()):
            x, y, w, h = self._mission_rect(slot)
            complete = mission["progress"] >= mission["target"]
            fill_round(cr, x, y, w, h, 5, CARD)
            if complete and not mission["claimed"]:
                fill_round(cr, x, y, w, h, 5, (0.95, 0.78, 0.28, 0.25))
            text(cr, mission["text"], x + 7, y + 1.5, w - 70, 11, 8, INK, align="left")
            bar_w = w - 78
            fill_round(cr, x + 7, y + h - 7.5, bar_w, 3.6, 1.8, (1, 1, 1, 0.16))
            fill_round(cr, x + 7, y + h - 7.5, max(0.0, bar_w * mission["progress"] / mission["target"]), 3.6, 1.8, GOLD if not mission["claimed"] else (0.5, 0.8, 0.5))
            text(cr, f"{mission['progress']}/{mission['target']}", x + 7 + bar_w + 3, y + h - 11, 22, 10, 6.5, MUTED, align="left")
            bx, by, bw, bh = x + w - 46, y + 3, 41, h - 6
            if mission["claimed"]:
                fill_round(cr, bx, by, bw, bh, 4, (1, 1, 1, 0.1))
                text(cr, "Done", bx, by, bw, bh, 7.5, MUTED)
            elif complete:
                fill_round(cr, bx, by, bw, bh, 4, (0.96, 0.79, 0.27, 0.96))
                text(cr, f"Claim {mission['prize']}", bx, by, bw, bh, 7.5, DARK_INK, weight="bold")
            else:
                fill_round(cr, bx, by, bw, bh, 4, (1, 1, 1, 0.08))
                _coin(cr, bx + 9, by + bh / 2, 3.4)
                text(cr, str(mission["prize"]), bx + 14, by, bw - 16, bh, 8, GOLD, weight="bold", align="left")
        self._draw_footer_note(cr, width, height)
        self._draw_fx(cr)

    def _draw_footer_note(self, cr, width, height):
        bx, by, bw, bh = self._footer_rect("back")
        fill_round(cr, bx, by, bw, bh, 4, CARD)
        text(cr, "Back", bx, by, bw, bh, 8, INK)
        if self.note:
            text(cr, self.note, bx + bw + 6, by, width - bw - 18, bh, 7.5, MUTED, align="left")

    def _draw_club(self, cr, width, height):
        self._draw_pitch(cr, width, height)
        scrim(cr, width, height)
        text(cr, "Club", 8, 1, 60, 15, 10.5, INK, weight="bold", align="left")
        level, into, need = self._level()
        text(cr, f"Lv {level}", 46, 1, 30, 15, 7.5, MUTED, align="left")
        self._chip(cr, width - 8, 2, self._n("coins"))
        for row, (key, label, prices) in enumerate(UPGRADES):
            x, y, w, h = self._club_rect(row)
            fill_round(cr, x, y, w, h, 5, CARD)
            text(cr, label, x + 7, y, 46, h, 8.5, INK, weight="bold", align="left")
            level = self._n(f"up_{key}")
            for k in range(len(prices)):
                px = x + 54 + k * 8
                fill_round(cr, px, y + h / 2 - 3, 6, 6, 1.6, GOLD if k < level else (1, 1, 1, 0.18))
            self._buy_button(cr, self._club_buy_rect(row), self._price(key))
        row = len(UPGRADES)
        x, y, w, h = self._club_rect(row)
        fill_round(cr, x, y, w, h, 5, CARD)
        text(cr, "Ball", x + 7, y, 46, h, 8.5, INK, weight="bold", align="left")
        name, base, mark, price = BALLS[self.club_ball]
        owned = bool(self._n("balls") >> self.club_ball & 1)
        bx, by = x + 60, y + h / 2
        cr.new_path()
        cr.arc(bx, by, 5.2, 0, 2 * pi)
        cr.set_source_rgb(0.04, 0.07, 0.05)
        cr.fill()
        cr.new_path()
        cr.arc(bx, by, 4.6, 0, 2 * pi)
        cr.set_source_rgb(*rgb(base))
        cr.fill()
        _poly(cr, bx, by, 2.3, 5, 0.3)
        cr.set_source_rgb(*rgb(mark))
        cr.fill()
        text(cr, name, x + 70, y, 52, h, 8, INK, align="left")
        brect = self._club_buy_rect(row)
        if self.club_ball == self._n("ball"):
            fill_round(cr, *brect, 4, (1, 1, 1, 0.08))
            text(cr, "On", *brect, 7.5, MUTED)
        elif owned:
            fill_round(cr, *brect, 4, (0.96, 0.79, 0.27, 0.96))
            text(cr, "Use", *brect, 8, DARK_INK, weight="bold")
        else:
            self._buy_button(cr, brect, price)
        self._draw_footer_note(cr, width, height)
        self._draw_fx(cr)

    def _buy_button(self, cr, rect, price):
        x, y, w, h = rect
        if price is None:
            fill_round(cr, x, y, w, h, 4, (1, 1, 1, 0.08))
            text(cr, "MAX", x, y, w, h, 7.5, MUTED, weight="bold")
            return
        ok = self._n("coins") >= price
        fill_round(cr, x, y, w, h, 4, (0.96, 0.79, 0.27, 0.96) if ok else (1, 1, 1, 0.1))
        _coin(cr, x + 9, y + h / 2, 3.5)
        text(cr, str(price), x + 14, y, w - 16, h, 8, DARK_INK if ok else MUTED, weight="bold", align="left")

    def _draw_pick(self, cr, width, height):
        self._draw_pitch(cr, width, height)
        scrim(cr, width, height)
        title = "Your team" if self.pick_for == "you" else "Their team"
        text(cr, title, 6, 0, width - 12, 15, 11, INK, weight="bold")
        for slot in range(PAGE):
            index = self._slot_club(slot)
            if index is None:
                break
            x, y, w, h = self._pick_rect(slot)
            fill_round(cr, x, y, w, h, 4, CARD)
            name, fill, mark = self._club(index)
            self._swatch(cr, x + 10, y + h / 2, 5.4, fill, mark)
            text(cr, name, x + 19, y, w - 22, h, 8, INK, align="left")
            if self.pick_for == "cpu" and index == self.you_id:
                fill_round(cr, x, y, w, h, 4, (0.02, 0.05, 0.03, 0.62))
        bx, by, bw, bh = self._footer_rect("back")
        fill_round(cr, bx, by, bw, bh, 4, CARD)
        text(cr, "Back", bx, by, bw, bh, 8, INK)
        gx, gy, gw, gh = self._footer_rect("group")
        fill_round(cr, gx, gy, gw, gh, 4, (0.96, 0.79, 0.27, 0.92))
        text(cr, GROUP_NAMES[1 - self.group], gx, gy, gw, gh, 8, DARK_INK, weight="bold")
        nx, ny, nw, nh = self._footer_rect("next")
        fill_round(cr, nx, ny, nw, nh, 4, CARD)
        text(cr, "Next", nx, ny, nw, nh, 8, INK)

    def _draw_tie(self, cr, width, height):
        self._draw_pitch(cr, width, height)
        scrim(cr, width, height)
        name, label = self._round()[:2]
        text(cr, name, 8, 3, width - 16, 18, 15, INK, weight="bold")
        text(cr, label, 8, 21, width - 16, 11, 8.5, MUTED)
        you_name, you_fill, you_mark = self._club(self.you_id)
        foe_name, foe_fill, foe_mark = self._club(self.cpu_id)
        self._swatch(cr, width * 0.28, 44, 7.5, you_fill, you_mark)
        self._swatch(cr, width * 0.72, 44, 7.5, foe_fill, foe_mark)
        text(cr, "vs", 0, 38, width, 12, 8, MUTED)
        text(cr, you_name, width * 0.28 - 38, 54, 76, 11, 8, INK)
        text(cr, foe_name, width * 0.72 - 38, 54, 76, 11, 8, INK)
        if self.reward:
            self._draw_reward(cr, width, 68)
        text(cr, "Kick", 8, height - 15, width - 16, 12, 10, INK, weight="bold")
        self._draw_fx(cr)

    def _draw_reward(self, cr, width, y):
        reward = self.reward
        label = f"+{reward['coins']}"
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10)
        wide = cr.text_extents(label).x_advance
        left = (width - wide - 12) / 2
        _coin(cr, left + 4.5, y + 6, 4.6)
        text(cr, label, left + 11, y - 1, wide + 4, 14, 10, GOLD, weight="bold", align="left")
        text(cr, " · ".join(f"{name} {amount}" for name, amount in reward["lines"]), 4, y + 12, width - 8, 10, 6.8, MUTED)

    def _jump(self, side, index):
        """Hop for the side that just scored."""
        if self.phase != "goal" or side != self.goal_side:
            return 0.0
        t = self.pause - index * 3
        if t < 0 or t > 44:
            return 0.0
        return abs(sin(t * 0.3)) * 4.2 * (1 - t / 44)

    def _draw_match(self, cr, width, height):
        self._draw_pitch(cr, width, height)
        self._draw_net_flash(cr, width)
        self._draw_stars(cr, width)
        cpu_fill, cpu_mark = self._kit("cpu")
        you_fill, you_mark = self._kit("you")
        for k, (x, y) in enumerate(self.trail):
            cr.new_path()
            cr.arc(x, y, BALL_R * (0.35 + 0.5 * k / max(1, len(self.trail))), 0, 2 * pi)
            cr.set_source_rgba(1, 1, 1, 0.05 + 0.2 * k / max(1, len(self.trail)))
            cr.fill()
        lifted = [(disc, "cpu", i) for i, disc in enumerate(self.cpu)] + [(disc, "you", i) for i, disc in enumerate(self.you)]
        lifted.sort(key=lambda item: item[0]["y"])
        for disc, side, index in lifted:
            fill, mark = (cpu_fill, cpu_mark) if side == "cpu" else (you_fill, you_mark)
            self._disc(cr, disc, DISC_R, fill, mark, self._jump(side, index))
        self._ball(cr, self.ball)
        if self.phase == "you" and self.drag is None:
            ring = (0.08, 0.1, 0.1, 0.85) if _light(you_fill) else (1, 1, 1, 0.55)
            cr.set_source_rgba(*ring)
            cr.set_line_width(0.9)
            for disc in self.you:
                cr.new_path()
                cr.arc(disc["x"], disc["y"], DISC_R + 2.1, 0, 2 * pi)
                cr.stroke()
        self._cue(cr)
        if self.phase == "goal":
            self._draw_goal(cr, width, height)
        self._draw_fx(cr)

    def _draw_over(self, cr, width, height):
        self._draw_match(cr, width, height)
        scrim(cr, width, height)
        sub_extra = ""
        if self.mode == "run":
            title = f"Streak {self.streak}"
            if self.winner == "you":
                subtitle = "Tap for the next one"
            else:
                subtitle = f"Lost {self.you_score}-{self.cpu_score} · best {self._n('best_run')}"
        elif self.winner == "cup":
            title, subtitle = "Cup", self._club(self.you_id)[0]
        elif self.winner == "out":
            title, subtitle = "Out", self._round()[0]
        elif self.winner == "you":
            title, subtitle = self._club(self.you_id)[0], "Win"
        else:
            title, subtitle = self._club(self.cpu_id)[0], "Win"
        text(cr, title, 8, height / 2 - 36, width - 16, 20, 14, INK, weight="bold")
        text(cr, subtitle, 8, height / 2 - 16, width - 16, 12, 8.5, MUTED)
        if self.reward:
            self._draw_reward(cr, width, height / 2 + 2)
            if self.reward["level"]:
                self._shout(cr, f"LEVEL {self.reward['level']}!", width / 2, height / 2 + 34, 11, GOLD)
        self._draw_fx(cr)

    def draw(self, cr, width, height):
        if not self.started:
            cr.set_source_rgb(*FIELD)
            cr.rectangle(0, 0, width, height)
            cr.fill()
            return
        if self.phase == "home":
            self._draw_home(cr, width, height)
        elif self.phase == "missions":
            self._draw_missions(cr, width, height)
        elif self.phase == "club":
            self._draw_club(cr, width, height)
        elif self.phase == "pick":
            self._draw_pick(cr, width, height)
        elif self.phase == "tie":
            self._draw_tie(cr, width, height)
        elif self.phase == "over":
            self._draw_over(cr, width, height)
        else:
            self._draw_match(cr, width, height)


def _center(rect):
    x, y, w, h = rect
    return x + w / 2, y + h / 2


def self_check():
    game = PoolGame({"wins": 0, "cups": 0, "cup_on": 0, "cup_round": 0, "cup_you": 0, "cup_foe": 1})
    game.begin()
    assert game.ensure(200, 104)
    assert game.phase == "home"
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)

    game.on_press(*_center(game._home_rect("show")), 200, 104, 1)
    assert game.phase == "pick" and game.pick_for == "you"
    game.on_press(*_center(game._pick_rect(0)), 200, 104, 1)
    assert game.you_id == 0 and game.pick_for == "cpu"
    game.on_press(*_center(game._pick_rect(0)), 200, 104, 1)
    assert game.phase == "pick" and game.cpu_id == 1
    game.on_press(*_center(game._pick_rect(1)), 200, 104, 1)
    assert game.phase == "you" and game.cpu_id == 1
    assert game._kit("you")[0] == rgb("#a50044")
    assert game._kit("cpu")[0] == rgb("#f6f4ef")
    assert len(game.you) == 5 and len(game.cpu) == 5
    assert DISC_R < 5 and BALL_R < DISC_R
    first = [(round(disc["x"], 1), round(disc["y"], 1)) for disc in game.you]
    game._place()
    game.phase = "you"
    second = [(round(disc["x"], 1), round(disc["y"], 1)) for disc in game.you]
    assert first != second
    disc = game.you[2]
    game.on_press(disc["x"], disc["y"], 200, 104, 1)
    game.on_motion(disc["x"] - 30, disc["y"], 200, 104)
    game.on_button_release(disc["x"] - 30, disc["y"], 200, 104, 1)
    assert game.phase == "roll" and disc["vx"] > 0
    striker = game.you[0]
    striker["x"] = game.ball["x"] - DISC_R - BALL_R + 0.5
    striker["y"] = game.ball["y"]
    striker["vx"] = 3
    game.ball["vx"] = 0
    game._bump(striker, game.ball, DISC_R, BALL_R)
    assert game.ball["vx"] > 0
    game.ball["x"] = 197
    game.ball["y"] = 52
    game.ball["vx"] = 2
    assert game._walls(game.ball, BALL_R, True) == "you"
    game.draw(cairo.Context(surface), 200, 104)
    for plan in PLANS:
        assert len(plan) == 5
        spots = [game._spot(d, a, "you") for d, a in plan]
        for i, one in enumerate(spots):
            for other in spots[i + 1:]:
                assert hypot(one[0] - other[0], one[1] - other[1]) > DISC_R * 2 + 3, plan

    # fair play: same shape both sides, mirrored, and nobody has more power than you
    for _ in range(12):
        game._place()
        assert [(round(d["x"], 3), round(d["y"], 3)) for d in game.cpu] == [
            (round(game.width - d["x"], 3), round(d["y"], 3)) for d in game.you
        ]
    assert all(row[2] <= YOU_POWER for row in ROUNDS)
    # the first touch of a kick-off is soft, and it never scores on its own
    for plan in range(len(PLANS)):
        game._place()
        game.you = [game._body(*game._spot(d, a, "you")) for d, a in PLANS[plan]]
        game.cpu = [game._body(*game._spot(d, a, "cpu")) for d, a in PLANS[plan]]
        game.cpu_power, game.skill, game.slip = YOU_POWER, 1.0, 0.0
        assert game.kick
        game.phase = "cpu"
        game._think_start()
        while not game._think_step(count=50):
            pass
        assert game.plan_best[0] < 900, (plan, game.plan_best)
    game._place()
    first = game.you[0]
    assert game._cap(YOU_POWER) == KICK_POWER
    game.phase = "you"
    game.hud() == "Soft kick"
    game.on_press(first["x"], first["y"], 200, 104, 1)
    game.on_motion(first["x"] - 40, first["y"], 200, 104)
    game.on_button_release(first["x"] - 40, first["y"], 200, 104, 1)
    assert 0 < hypot(first["vx"], first["vy"]) <= KICK_POWER + 1e-6 and not game.kick
    assert game._cap(YOU_POWER) == YOU_POWER

    # a goal throws confetti, the ball rolls on into the net, and the match carries on
    game.phase = "roll"
    game.turn = "you"
    game.ball.update(x=190.0, y=52.0, vx=4.0, vy=0.0)
    for _ in range(12):
        game._step_roll()
        if game.phase == "goal":
            break
    assert game.phase == "goal" and game.goal_side == "you"
    assert len([p for p in game.fx if p["kind"] == "conf"]) > 20
    assert game.timer_delay() == 16
    for _ in range(70):
        game.on_timeout()
        game.draw(cairo.Context(surface), 200, 104)
        if game.phase != "goal":
            break
    assert game.phase in ("cpu", "you") and game.you_score == 1
    assert game.ball["x"] == 100 or game.phase != "goal"
    for _ in range(120):
        game.on_timeout()
    assert not game.fx and game.timer_delay() in (None, 16)

    # nations sit next to the clubs, Morocco first
    assert CLUBS[NATION_START][0] == "Morocco" and CLUBS[NATION_START - 1][0] == "Roma"
    assert len({row[0] for row in CLUBS}) == len(CLUBS)
    nations = PoolGame({"wins": 0, "cups": 0, "cup_on": 0, "cup_round": 0, "cup_you": 0, "cup_foe": 1})
    nations.begin()
    assert nations.ensure(200, 104)
    nations.on_press(*_center(nations._home_rect("show")), 200, 104, 1)
    assert nations.group == 0 and nations._slot_club(0) == 0
    nations.on_press(*_center(nations._footer_rect("group")), 200, 104, 1)
    assert nations.group == 1 and nations._slot_club(0) == NATION_START
    assert nations._pages() == (len(CLUBS) - NATION_START + PAGE - 1) // PAGE
    nations.draw(cairo.Context(surface), 200, 104)
    nations.on_press(*_center(nations._pick_rect(0)), 200, 104, 1)
    assert nations.you_id == NATION_START and nations.pick_for == "cpu" and nations.group == 1
    assert nations._kit("you")[0] == rgb("#c1272d") and nations._kit("you")[1] == rgb("#006233")
    nations.draw(cairo.Context(surface), 200, 104)
    for index in range(NATION_START, len(CLUBS)):
        assert nations._group_of(index) == 1
    for round_index in range(4):
        foe = nations._next_foe(NATION_START, round_index, -1)
        assert foe >= NATION_START and foe != NATION_START
    assert nations._next_foe(0, 0, -1) < NATION_START

    cup = PoolGame({"wins": 0, "cups": 0, "cup_on": 0, "cup_round": 0, "cup_you": 0, "cup_foe": 1})
    cup.begin()
    assert cup.ensure(200, 104)
    cup.on_press(*_center(cup._home_rect("cup")), 200, 104, 1)
    assert cup.phase == "pick" and cup.mode == "cup"
    cup.on_press(*_center(cup._pick_rect(0)), 200, 104, 1)
    assert cup.phase == "tie" and cup.record["cup_on"] == 1
    assert cup.cpu_id != cup.you_id
    first_foe = cup.cpu_id
    cup.on_press(20, 20, 200, 104, 1)
    assert cup.phase == "you" and cup.cpu_power == ROUNDS[0][2]
    cup.you_score = 2
    cup.goal_side = "you"
    cup._score()
    assert cup.phase == "tie" and cup.round_index == 1 and cup.cpu_id != first_foe
    cup.on_press(20, 20, 200, 104, 1)
    assert cup.cpu_power == ROUNDS[1][2] > ROUNDS[0][2]
    cup.round_index = 3
    cup.you_score = 2
    cup.goal_side = "you"
    cup._score()
    assert cup.phase == "over" and cup.winner == "cup" and cup.record["cups"] == 1
    assert cup.record["cup_on"] == 0
    cup.draw(cairo.Context(surface), 200, 104)
    cup.on_press(20, 20, 200, 104, 1)
    assert cup.phase == "home"

    lost = PoolGame({"wins": 0, "cups": 0, "cup_on": 1, "cup_round": 2, "cup_you": 4, "cup_foe": 9})
    lost.begin()
    assert lost.ensure(200, 104)
    lost.on_press(*_center(lost._home_rect("cup")), 200, 104, 1)
    assert lost.phase == "tie" and lost.you_id == 4 and lost.round_index == 2
    lost._arm_match()
    lost.cpu_score = 2
    lost.goal_side = "cpu"
    lost._score()
    assert lost.phase == "over" and lost.winner == "out" and lost.record["cup_on"] == 0
    powers = [row[2] for row in ROUNDS]
    assert powers == sorted(powers) and len(powers) == 4

    # the ball is 5% smaller than the old 3.4, and only the captain wears the star
    assert abs(BALL_R - 3.4 * 0.95) < 0.01
    fresh = PoolGame({})
    fresh.begin()
    fresh.ensure(200, 104)
    fresh._place()
    assert [d["cap"] for d in fresh.you] == [i == CAPTAIN for i in range(5)]
    assert [d["cap"] for d in fresh.cpu] == [i == CAPTAIN for i in range(5)]
    fresh.draw(cairo.Context(surface), 200, 104)

    # coins: a win pays, a clean sheet pays more, a loss still pays a little
    eco = PoolGame({"m_day": 0})
    eco.begin()
    eco.ensure(200, 104)
    eco.draw(cairo.Context(surface), 200, 104)
    eco.mode = "show"
    eco._arm_match()
    eco.you_score, eco.cpu_score = 3, 0
    eco._finish_match(True)
    assert eco.reward["coins"] == 20 + 9 + 10
    first_coins = eco._n("coins")
    assert first_coins == eco.reward["coins"] > 0
    eco.you_score, eco.cpu_score = 1, 3
    eco._finish_match(False)
    assert eco._n("coins") == first_coins + 5 + 3
    assert eco._level()[0] >= 1 and eco._n("xp") > 0

    # levels come from XP and pay a bonus
    lv = PoolGame({"xp": 59})
    lv.begin()
    lv.ensure(200, 104)
    lv.mode = "show"
    lv._arm_match()
    lv.you_score, lv.cpu_score = 3, 1
    assert lv._level()[0] == 1
    lv._finish_match(True)
    assert lv._level()[0] == 2 and lv.reward["level"] == 2
    assert any(name == "Level up" for name, _ in lv.reward["lines"])
    lv.draw(cairo.Context(surface), 200, 104)

    # club: upgrades cost coins, make shots harder, and stop at the top
    club = PoolGame({"coins": 100})
    club.begin()
    club.ensure(200, 104)
    club.on_press(*_center(club._home_rect("club")), 200, 104, 1)
    assert club.phase == "club"
    club.draw(cairo.Context(surface), 200, 104)
    base_power = club._power_for({"cap": False})
    assert base_power == YOU_POWER
    club.on_press(*_center(club._club_rect(0)), 200, 104, 1)
    assert club._n("up_power") == 1 and club._n("coins") == 20
    assert abs(club._power_for({"cap": False}) - YOU_POWER * 1.03) < 1e-9
    club.on_press(*_center(club._club_rect(0)), 200, 104, 1)
    assert club._n("up_power") == 1 and "more coins" in club.note
    club.record["coins"] = 5000
    for _ in range(8):
        club.on_press(*_center(club._club_rect(0)), 200, 104, 1)
        club.on_press(*_center(club._club_rect(1)), 200, 104, 1)
        club.on_press(*_center(club._club_rect(2)), 200, 104, 1)
    assert club._n("up_power") == 5 and club._n("up_aim") == 3 and club._n("up_cap") == 3
    assert club._price("power") is None
    assert club._power_for({"cap": True}) > club._power_for({"cap": False})
    # balls: browse, buy, equip
    row = len(UPGRADES)
    club.on_press(*_center(club._club_rect(row)), 200, 104, 1)
    assert club.club_ball == 1
    club.on_press(*_center(club._club_buy_rect(row)), 200, 104, 1)
    assert club._n("ball") == 1 and club._n("balls") & 2
    club.draw(cairo.Context(surface), 200, 104)
    # the longer guide bounces off the walls once Aim is 2 or more
    pts, _dir = club._guide(100.0, 50.0, 0.0, 1.0, 200.0, True)
    assert len(pts) > 2
    pts, _dir = club._guide(100.0, 50.0, 0.0, 1.0, 200.0, False)
    assert len(pts) == 2
    club.phase = "you"
    club._arm_match()
    drag = club.you[CAPTAIN]
    club.on_press(drag["x"], drag["y"], 200, 104, 1)
    club.on_motion(drag["x"] - 30, drag["y"] + 4, 200, 104)
    club.draw(cairo.Context(surface), 200, 104)
    club.on_button_release(drag["x"] - 30, drag["y"] + 4, 200, 104, 1)
    assert club.phase == "roll"
    club.on_press(0, 0, 200, 104, 3)
    club.phase = "club"
    club.on_press(0, 0, 200, 104, 3)
    assert club.phase == "home"

    # missions: three a day, progress counts, a finished one can be claimed once
    mis = PoolGame({})
    mis.begin()
    mis.ensure(200, 104)
    todays = mis._missions()
    assert len(todays) == 3 and len({m["kind"] for m in todays}) == 3
    assert [m["text"] for m in todays] == [m["text"] for m in mis._missions()]
    kind = todays[0]["kind"]
    mis._credit(kind, todays[0]["target"])
    assert mis._claimable() >= 1
    mis.on_press(*_center(mis._home_rect("missions")), 200, 104, 1)
    assert mis.phase == "missions"
    mis.draw(cairo.Context(surface), 200, 104)
    mis.on_press(*_center(mis._mission_rect(1)), 200, 104, 1)
    before = mis._n("coins")
    mis.on_press(*_center(mis._mission_rect(0)), 200, 104, 1)
    gained = mis._n("coins") - before
    assert gained == todays[0]["prize"], (gained, todays[0])
    mis.on_press(*_center(mis._mission_rect(0)), 200, 104, 1)
    assert mis._n("coins") - before == gained
    mis.draw(cairo.Context(surface), 200, 104)
    mis.record["m_day"] = 1  # a new day wipes progress
    assert all(m["progress"] == 0 and not m["claimed"] for m in mis._missions())

    # streak: every win makes the next foe tougher, one loss ends it, the best is kept
    run = PoolGame({})
    run.begin()
    run.ensure(200, 104)
    run.on_press(*_center(run._home_rect("run")), 200, 104, 1)
    assert run.phase == "pick" and run.mode == "run"
    run.on_press(*_center(run._pick_rect(0)), 200, 104, 1)
    assert run.phase == "you" and run.streak == 0
    easy = run.cpu_power, run.skill
    for step in range(1, 4):
        run.you_score, run.cpu_score = 2, 0
        run.goal_side = "you"
        run._score()
        assert run.phase == "over" and run.winner == "you" and run.streak == step
        run.draw(cairo.Context(surface), 200, 104)
        run.on_press(10, 10, 200, 104, 1)
        assert run.phase == "you"
    assert (run.cpu_power, run.skill) > easy and run.cpu_power <= YOU_POWER
    assert run._n("best_run") == 3
    run.you_score, run.cpu_score = 0, 2
    run.goal_side = "cpu"
    run._score()
    assert run.phase == "over" and run.winner == "cpu" and run.streak == 3
    run.draw(cairo.Context(surface), 200, 104)
    run.on_press(10, 10, 200, 104, 1)
    assert run.phase == "home" and run._n("best_run") == 3
    for steps in (0, 1, 2, 3, 9):
        power, pause, skill, aim, slip = run._ladder(steps)
        assert power <= YOU_POWER and 0 < skill <= 1
    run.draw(cairo.Context(surface), 200, 104)
    assert run.hud() and run.menu_line().startswith("Lv ")
    print("pool ok")
