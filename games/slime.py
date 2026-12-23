"""Heads. Big-headed football, side on: run, jump, head it, kick it.

Pick any club or nation and play in their shirt. Exhibition, a Cup from the
round of 16 to the final, or a Streak that gets harder with every win. The bot
reads where the ball is going, so there is no kick-off trick that wins.
Keys: A and D run, W jumps, space kicks. A mouse works too: slide to move,
click to kick, right click to jump.
"""

import random
import time
from collections import deque
from math import ceil, cos, hypot, pi, sin, sqrt

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text
from .pool import CLUBS, GROUP_NAMES, NATION_START

STAND = rgb("#0b1424")
BOARDS = ((0.15, 0.3, 0.7), (0.72, 0.18, 0.18), (0.92, 0.8, 0.25), (0.2, 0.55, 0.35), (0.85, 0.85, 0.9))
TURF = rgb("#26803f")
TURF_DARK = rgb("#195f31")
BACK = rgb("#1b5a32")
BACK_DARK = rgb("#154a29")
LINE = (1, 1, 1, 0.55)
INK = rgb("#f4f4f6")
MUTED = (1, 1, 1, 0.72)
CARD = (0.03, 0.08, 0.06, 0.82)
DARK_INK = rgb("#102018")
GOLD = rgb("#f6c945")
SKINS = (rgb("#f2c9a0"), rgb("#d9a273"), rgb("#b57b4f"), rgb("#8a5a3a"), rgb("#f6d6b8"))
HAIRS = (rgb("#2b1d14"), rgb("#5a3a22"), rgb("#c9a24a"), rgb("#111111"), rgb("#8a3b1e"))
BALL_WHITE = rgb("#f7f4ec")
BALL_DARK = rgb("#25252a")

DT = 0.025  # one physics step, 40 a second whatever the screen costs
MATCH_SECONDS = 60
RUN_SECONDS = 45
SPEED = 2.4
JUMP_V = 4.5
PLAYER_G = 0.38
BALL_R = 4.0
HEAD_R = 7.0
HEAD_Y = 13.5
BODY_R = 4.2
BODY_Y = 4.2
BALL_G = 0.2
BALL_MAX = 6.4
KICK_V = 4.5
KICK_COOL = 20
SWING = 10
POST = 14.0
CROSS_H = 26.0
PICKS = 8
LEVELS = (
    ("R16", "Easy", -0.3),
    ("QF", "Medium", 0.2),
    ("SF", "Hard", 0.55),
    ("Final", "Fierce", 0.9),
)
ORBS = ("rocket", "giant", "freeze", "speed")
ORB_COLORS = {
    "rocket": (1.0, 0.55, 0.2),
    "giant": (0.45, 0.85, 0.4),
    "freeze": (0.55, 0.85, 1.0),
    "speed": (1.0, 0.85, 0.3),
}
ICE = (0.6, 0.88, 1.0)

LEFT = {Gdk.KEY_a, Gdk.KEY_A, Gdk.KEY_Left, Gdk.KEY_KP_Left}
RIGHT = {Gdk.KEY_d, Gdk.KEY_D, Gdk.KEY_Right, Gdk.KEY_KP_Right}
JUMP = {Gdk.KEY_w, Gdk.KEY_W, Gdk.KEY_Up, Gdk.KEY_KP_Up}
KICK = {
    Gdk.KEY_space, Gdk.KEY_s, Gdk.KEY_S, Gdk.KEY_Down, Gdk.KEY_KP_Down,
    Gdk.KEY_k, Gdk.KEY_K, Gdk.KEY_j, Gdk.KEY_J, Gdk.KEY_z, Gdk.KEY_Z,
}
AGAIN = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}


def _clamp(value, low, high):
    return max(low, min(high, value))


def _mix(color, other, amount):
    return tuple(color[i] + (other[i] - color[i]) * amount for i in range(3))


def _star(cr, cx, cy, outer, inner, rot):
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


def bot_traits(skill):
    """What a skill from 0 to 1 means: how late it sees the ball, how fast, how sure."""
    return {
        "lag": int(round(14 * (1 - skill))),
        "speed": SPEED * max(0.2, 0.4 + 0.6 * skill),
        "error": (1 - skill) * 30,
        "sure": max(0.05, 0.2 + 0.8 * skill),
        "jumpy": max(0.05, 0.2 + 0.8 * skill),
        "guard": min(70.0, 24 + (1 - skill) * 50),
        "hold": int(round(8 * (1 - skill) ** 1.5)),
    }


class SlimeGame(Game):
    game_id = "slime"
    title = "Heads"
    accent = (1.0, 0.48, 0.35)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.mode = ""
        self.you_id = 0
        self.cpu_id = 1
        self.pick_for = "you"
        self.group = 0
        self.page = 0
        self.wheel = 0.0
        self.round_index = 0
        self.level = 0.5
        self.level_name = "Medium"
        self.streak = 0
        self.you_score = 0
        self.cpu_score = 0
        self.clock = 0
        self.golden = False
        self.winner = ""
        self.pause = 0
        self.tick = 0
        self.held = set()
        self.pointer = None
        self.fx = []
        self.shake = 0
        self.goal_side = ""
        self.hint = True
        self.cache = None
        self.last = None
        self.acc = 0.0
        self.orb = None
        self.orb_wait = 0
        self.seen = deque(maxlen=14)
        self.traits = bot_traits(0.5)
        self.you_traits = None
        self.jump_buffer = 0
        self.kick_buffer = 0
        self.stale = 0
        self.mouse = bool(int(self.record.get("mouse", 0)))
        self.orbs_on = bool(int(self.record.get("orbs", 1)))
        self.you = {}
        self.cpu = {}
        self.ball = {"x": 0.0, "y": 0.0, "vx": 0.0, "vy": 0.0, "spin": 0.0}

    def ensure(self, width, height):
        if width < 80 or height < 60:
            return False
        if self.started:
            return False
        self.width = width
        self.height = height
        self.ground = height - 14
        self.started = True
        self._players()
        return False

    # ----- teams -----

    def _club(self, index):
        index = int(index) % len(CLUBS)
        name, fill, mark = CLUBS[index]
        return name, rgb(fill), rgb(mark)

    def _kit(self, side):
        return self._club(self.you_id if side == "you" else self.cpu_id)[1:]

    def _look(self, index):
        return SKINS[(index * 3 + 1) % len(SKINS)], HAIRS[(index * 5 + 2) % len(HAIRS)]

    def _group_of(self, index):
        return 1 if int(index) >= NATION_START else 0

    def _members(self, group):
        return range(NATION_START, len(CLUBS)) if group else range(NATION_START)

    def _next_foe(self, you_id, salt, previous):
        others = [i for i in self._members(self._group_of(you_id)) if i != you_id]
        pick = others[(you_id * 7 + 3 + salt * 5) % len(others)]
        if pick == previous:
            pick = others[(others.index(pick) + 1) % len(others)]
        return pick

    # ----- players and ball -----

    def _fresh(self, side, x, face):
        return {
            "side": side, "x": x, "lift": 0.0, "vel": 0.0, "vx": 0.0, "face": face, "run": 0.0,
            "kick": -1, "cool": 0, "hit": False, "squash": 0.0, "cheer": 0, "giant": 0, "fast": 0,
            "frozen": 0, "rocket": False, "grounded": True, "err": 0.0, "err_wait": 0, "traits": None, "hold": 0, "last_move": 0,
        }

    def _players(self):
        self.you = self._fresh("you", self.width * 0.28, 1)
        self.cpu = self._fresh("cpu", self.width * 0.72, -1)
        self.cpu["traits"] = self.traits
        self.you["traits"] = self.you_traits
        self.ball = {"x": self.width / 2 + random.uniform(-9, 9), "y": self.ground - 54, "vx": 0.0, "vy": 0.0, "spin": 0.0}
        self.seen.clear()
        self.stale = 0

    # ----- match flow -----

    def _arm_match(self, seconds=MATCH_SECONDS):
        self.you_score = 0
        self.cpu_score = 0
        self.golden = False
        self.winner = ""
        self.clock = int(seconds / DT)
        self.traits = bot_traits(self.level)
        self.fx = []
        self.orb = None
        self.orb_wait = 200
        self._kickoff()

    def _kickoff(self):
        self._players()
        self.phase = "ready"
        self.pause = 46
        self.last = None
        self.acc = 0.0
        self.held.clear()
        self._act("arm")

    def _score(self, side):
        if side == "you":
            self.you_score += 1
        else:
            self.cpu_score += 1
        self.goal_side = side
        self.phase = "goal"
        self.pause = 0
        self.shake = 8
        scorer = self.you if side == "you" else self.cpu
        scorer["cheer"] = 80
        self._celebrate(side)

    def _after_goal(self):
        if self.golden:
            self._conclude()
            return
        self._kickoff()

    def _conclude(self):
        you_won = self.you_score > self.cpu_score
        self.winner = "you" if you_won else "cpu"
        if you_won:
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self._mark()
        if self.mode == "cup":
            self._finish_cup(you_won)
        elif self.mode == "run":
            if you_won:
                self.streak += 1
                self.record["best_streak"] = max(int(self.record.get("best_streak", 0)), self.streak)
                self._mark()
            self.phase = "over"
        else:
            self.phase = "over"
        self.pause = 0

    def _round(self):
        return LEVELS[_clamp(self.round_index, 0, len(LEVELS) - 1)]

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
        self.round_index = _clamp(int(self.record.get("cup_round", 0)), 0, len(LEVELS) - 1)
        self.phase = "tie"

    def _finish_cup(self, you_won):
        if not you_won:
            self.winner = "out"
            self.phase = "over"
            self.record["cup_on"] = 0
            self._mark()
            return
        if self.round_index >= len(LEVELS) - 1:
            self.winner = "cup"
            self.phase = "over"
            self.record["cups"] = int(self.record.get("cups", 0)) + 1
            self.record["cup_on"] = 0
            self._mark()
            return
        self.round_index += 1
        self.cpu_id = self._next_foe(self.you_id, self.round_index, self.cpu_id)
        self._save_cup()
        self.phase = "tie"

    def _start_cup_match(self):
        self.level = self._round()[2]
        self._arm_match()

    def _start_run_match(self):
        self.level = min(1.0, -0.3 + 0.12 * self.streak)
        self._arm_match(RUN_SECONDS)

    # ----- input -----

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase in ("ready", "play", "goal") or self.fx:
            return 20
        return None

    def on_blur(self):
        self.held.clear()
        self.pointer = None
        self.last = None

    def on_leave(self):
        pass

    def on_motion(self, x, y, width, height):
        if self.mouse and self.phase in ("ready", "play"):
            self.pointer = x
        return False

    def on_scroll(self, delta):
        if self.phase in ("ready", "play") and self.mouse and delta:
            self.jump_buffer = 6
            return False
        if self.phase == "pick" and delta:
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
        return False

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase in ("ready", "play"):
            if keyval in LEFT or keyval in RIGHT:
                self.held.add(keyval)
                self.pointer = None
            elif keyval in JUMP:
                self.held.add(keyval)
                self.jump_buffer = 6
            elif keyval in KICK:
                self.kick_buffer = 6
            return
        if self.phase == "over" and keyval in AGAIN:
            self._over_press()
        elif self.phase == "tie" and keyval in AGAIN:
            self._start_cup_match()

    def on_release(self, keyval):
        self.held.discard(keyval)

    def _inside(self, x, y, rect):
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def _home_rect(self, index):
        return (6, 5 + index * 24, self.width - 12, 21)

    def _toggle_rect(self, which):
        w = (self.width - 16) / 2
        return (6 + which * (w + 4), self.height - 22, w, 16)

    def _pick_rect(self, slot):
        col = slot % 2
        row = slot // 2
        gap = 4
        cell_w = (self.width - 12 - gap) / 2
        return (6 + col * (cell_w + gap), 16 + row * 18, cell_w, 16)

    def _footer_rect(self, kind):
        if kind == "back":
            return (6, self.height - 15, 46, 13)
        if kind == "group":
            return (self.width / 2 - 28, self.height - 15, 56, 13)
        return (self.width - 52, self.height - 15, 46, 13)

    def _level_rect(self, index):
        col = index % 2
        row = index // 2
        w = (self.width - 16) / 2
        return (6 + col * (w + 4), 26 + row * 31, w, 27)

    def _pages(self):
        return (len(self._members(self.group)) + PICKS - 1) // PICKS

    def _slot_club(self, slot):
        members = self._members(self.group)
        offset = self.page * PICKS + slot
        return members[offset] if offset < len(members) else None

    def _hit_club(self, x, y):
        for slot in range(PICKS):
            index = self._slot_club(slot)
            if index is None:
                return None
            if self._inside(x, y, self._pick_rect(slot)):
                return index
        return None

    def on_press(self, x, y, width, height, button=1):
        if not self.started:
            return
        if self.phase in ("ready", "play"):
            if self.mouse:
                if button == 1:
                    self.kick_buffer = 6
                elif button == 3:
                    self.jump_buffer = 6
                self.pointer = x
            return
        if button == 3 and self.phase == "pick":
            self._pick_back()
            return
        if button != 1:
            return
        if self.phase == "home":
            self._home_press(x, y)
        elif self.phase == "pick":
            self._pick_press(x, y)
        elif self.phase == "level":
            self._level_press(x, y)
        elif self.phase == "tie":
            self._start_cup_match()
        elif self.phase == "over":
            self._over_press()

    def _home_press(self, x, y):
        for which in (0, 1):
            if self._inside(x, y, self._toggle_rect(which)):
                if which == 0:
                    self.mouse = not self.mouse
                    self.record["mouse"] = int(self.mouse)
                else:
                    self.orbs_on = not self.orbs_on
                    self.record["orbs"] = int(self.orbs_on)
                self._mark()
                return
        for index, mode in enumerate(("show", "cup", "run")):
            if not self._inside(x, y, self._home_rect(index)):
                continue
            if mode == "cup" and int(self.record.get("cup_on", 0)):
                self._resume_cup()
                return
            self.mode = mode
            self.pick_for = "you"
            self.group = 0
            self.page = 0
            self.wheel = 0.0
            self.streak = 0
            self.phase = "pick"
            return

    def _pick_back(self):
        if self.pick_for == "cpu":
            self.pick_for = "you"
            self.group = self._group_of(self.you_id)
            self.page = 0
            return
        self.phase = "home"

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
                self._start_run_match()
            else:
                self.pick_for = "cpu"
                self.group = self._group_of(index)
                self.page = 0
                self.wheel = 0.0
            return
        self.cpu_id = index
        self.phase = "level"

    def _level_press(self, x, y):
        if self._inside(x, y, self._footer_rect("back")):
            self.phase = "pick"
            return
        for index, (_name, label, skill) in enumerate(LEVELS):
            if self._inside(x, y, self._level_rect(index)):
                self.level = skill
                self.level_name = label
                self._arm_match()
                return

    def _over_press(self):
        if self.mode == "run":
            if self.winner == "you":
                self.cpu_id = self._next_foe(self.you_id, self.streak, self.cpu_id)
                self._start_run_match()
                return
            self.streak = 0
        if self.mode == "show" and self.winner:
            self.phase = "level"
            return
        self.phase = "home"

    # ----- physics -----

    def on_timeout(self):
        now = time.monotonic()
        gap = DT if self.last is None else now - self.last
        self.last = now
        self.acc = min(self.acc + gap, 0.12)
        steps = 0
        while self.acc >= DT and steps < 4:
            self.acc -= DT
            self._tick()
            steps += 1

    def _tick(self):
        self.tick += 1
        self._tick_fx()
        if self.shake:
            self.shake -= 1
        if self.phase == "ready":
            self._idle(self.you)
            self._idle(self.cpu)
            self.pause -= 1
            if self.pause <= 0:
                self.phase = "play"
                self.hint = False
        elif self.phase == "play":
            self._step_play()
        elif self.phase == "goal":
            self._step_goal()

    def _idle(self, p):
        p["squash"] *= 0.8
        if p["cheer"]:
            p["cheer"] -= 1

    def _controls(self, p, foe):
        """What a player wants this tick: (run -1/0/1, jump, kick)."""
        if p["traits"] is None:
            move = 0
            if self.held & LEFT:
                move -= 1
            if self.held & RIGHT:
                move += 1
            if not move and self.pointer is not None:
                gap = self.pointer - p["x"]
                if abs(gap) > 2:
                    move = 1 if gap > 0 else -1
            jump = self.jump_buffer > 0 or bool(self.held & JUMP)
            kick = self.kick_buffer > 0
            if self.jump_buffer:
                self.jump_buffer -= 1
            if self.kick_buffer:
                self.kick_buffer -= 1
            return move, jump, kick
        return self._bot(p, foe)

    def _step_play(self):
        you, cpu = self.you, self.cpu
        self.seen.append((self.ball["x"], self.ball["y"], self.ball["vx"], self.ball["vy"]))
        order = ((you, cpu), (cpu, you)) if self.tick % 2 else ((cpu, you), (you, cpu))
        for p, foe in order:
            move, jump, kick = self._controls(p, foe)
            self._move(p, move, jump, kick)
        self._separate(you, cpu)
        self._ball_step()
        self._orbs()
        if self.golden is False:
            self.clock -= 1
            if self.clock <= 0:
                if self.you_score == self.cpu_score:
                    self.golden = True
                else:
                    self._conclude()
                    return
        self.stale = self.stale + 1 if hypot(self.ball["vx"], self.ball["vy"]) < 0.25 and self.ball["y"] > self.ground - 8 else 0
        if self.stale > 120:
            self.ball.update(x=self.width / 2, y=self.ground - 54, vx=0.0, vy=0.0)
            self.stale = 0

    def _move(self, p, move, jump, kick):
        speed = SPEED if p["traits"] is None else p["traits"]["speed"]
        if p["fast"]:
            speed *= 1.35
            p["fast"] -= 1
        if p["giant"]:
            p["giant"] -= 1
        if p["frozen"]:
            p["frozen"] -= 1
            move, jump, kick = 0, False, False
        want = move * speed
        p["vx"] += (want - p["vx"]) * 0.45
        if abs(p["vx"]) < 0.05:
            p["vx"] = 0.0
        p["x"] = _clamp(p["x"] + p["vx"], POST + 9, self.width - POST - 9)
        if move and p["traits"] is None:
            p["face"] = 1 if move > 0 else -1
        else:
            p["face"] = 1 if p["side"] == "you" else -1
        p["run"] += abs(p["vx"]) * 0.3
        grounded = p["lift"] <= 0
        if jump and grounded:
            p["vel"] = JUMP_V
            p["lift"] = 0.01
            self._puff(p["x"], self.ground, 3)
        if p["lift"] > 0 or p["vel"] > 0:
            p["vel"] -= PLAYER_G
            p["lift"] += p["vel"]
            if p["lift"] <= 0:
                p["lift"] = 0.0
                if p["vel"] < -2.5:
                    p["squash"] = min(1.0, -p["vel"] / 5)
                    self._puff(p["x"], self.ground, 4)
                p["vel"] = 0.0
        p["grounded"] = p["lift"] <= 0
        p["squash"] *= 0.82
        if p["cool"]:
            p["cool"] -= 1
        if p["kick"] >= 0:
            p["kick"] += 1
            if p["kick"] > SWING:
                p["kick"] = -1
        if kick and p["kick"] < 0 and p["cool"] <= 0:
            p["kick"] = 0
            p["cool"] = KICK_COOL
            p["hit"] = False
        if p["cheer"]:
            p["cheer"] -= 1

    def _separate(self, a, b):
        if abs(a["lift"] - b["lift"]) > 17:
            return
        gap = b["x"] - a["x"]
        need = 15.5 + (4 if a["giant"] else 0) + (4 if b["giant"] else 0)
        if abs(gap) < need:
            push = (need - abs(gap)) / 2
            sign = 1 if gap >= 0 else -1
            a["x"] = _clamp(a["x"] - sign * push, POST + 9, self.width - POST - 9)
            b["x"] = _clamp(b["x"] + sign * push, POST + 9, self.width - POST - 9)

    def _scale(self, p):
        return 1.34 if p["giant"] else 1.0

    def _bounce(self, cx, cy, r, pvx, pvy, e):
        ball = self.ball
        dx = ball["x"] - cx
        dy = ball["y"] - cy
        reach = BALL_R + r
        d2 = dx * dx + dy * dy
        if d2 >= reach * reach:
            return 0.0
        d = sqrt(d2) or 0.01
        nx, ny = dx / d, dy / d
        ball["x"] = cx + nx * reach
        ball["y"] = cy + ny * reach
        rel = (ball["vx"] - pvx) * nx + (ball["vy"] - pvy) * ny
        if rel >= 0:
            return 0.0
        ball["vx"] -= (1 + e) * rel * nx
        ball["vy"] -= (1 + e) * rel * ny
        return -rel

    def _touch_player(self, p):
        s = self._scale(p)
        pvx, pvy = p["vx"], -p["vel"]
        base = self.ground - p["lift"]
        hit = self._bounce(p["x"], base - HEAD_Y * s, HEAD_R * s, pvx, pvy, 0.88)
        if hit:
            self.ball["vx"] += p["face"] * 0.55
            self.ball["vy"] -= 0.3
            self._impact(self.ball["x"], self.ball["y"], hit)
        hit = self._bounce(p["x"], base - BODY_Y * s, BODY_R * s, pvx, pvy, 0.6)
        if hit:
            self._impact(self.ball["x"], self.ball["y"], hit * 0.6)
        if 2 <= p["kick"] <= 6 and not p["hit"]:
            foot_x = p["x"] + p["face"] * 7 * s
            foot_y = base - 3 * s
            dx = self.ball["x"] - foot_x
            dy = self.ball["y"] - foot_y
            if hypot(dx, dy) < BALL_R + 6.2 * s:
                self._strike(p, dx, dy)
                p["hit"] = True

    def _strike(self, p, dx, dy):
        ball = self.ball
        dirx = p["face"] * 1.0 + dx * 0.05
        diry = -0.42 + dy * 0.1
        size = hypot(dirx, diry) or 1.0
        power = KICK_V * (1.5 if p["rocket"] else 1.0)
        ball["vx"] = dirx / size * power + p["vx"] * 0.3
        ball["vy"] = diry / size * power - p["vel"] * 0.15
        if p["rocket"]:
            p["rocket"] = False
            self.shake = 6
            for _ in range(10):
                self._spawn("spark", ball["x"], ball["y"], -p["face"] * random.uniform(0.5, 2.2), random.uniform(-1, 1), 12, (1, 0.6, 0.2))
        self._impact(ball["x"], ball["y"], 3.0)

    def _ball_step(self):
        ball = self.ball
        ball["vy"] += BALL_G
        ball["x"] += ball["vx"]
        ball["y"] += ball["vy"]
        ball["vx"] *= 0.9985
        ball["spin"] += ball["vx"] * 0.12
        for p in ((self.you, self.cpu) if self.tick % 2 else (self.cpu, self.you)):
            self._touch_player(p)
        # caught low between two players: pop it up rather than let it squirt out behind someone
        low, high = sorted((self.you["x"], self.cpu["x"]))
        if low < ball["x"] < high and high - low < 2 * HEAD_R + 2 * BALL_R + 4 and ball["y"] > self.ground - 22:
            ball["vy"] = min(ball["vy"], -2.6)
            ball["vx"] *= 0.3
            ball["y"] = min(ball["y"], self.ground - 22)
        self._frame()
        speed = hypot(ball["vx"], ball["vy"])
        if speed > BALL_MAX:
            ball["vx"] *= BALL_MAX / speed
            ball["vy"] *= BALL_MAX / speed
        floor = self.ground - BALL_R
        if ball["y"] > floor:
            ball["y"] = floor
            if ball["vy"] > 0:
                if ball["vy"] > 1.4:
                    self._puff(ball["x"], self.ground, 2)
                ball["vy"] = -ball["vy"] * 0.74
                if abs(ball["vy"]) < 0.5:
                    ball["vy"] = 0.0
            ball["vx"] *= 0.975
        if ball["y"] < 4 + BALL_R:
            ball["y"] = 4 + BALL_R
            ball["vy"] = abs(ball["vy"]) * 0.6
        cross = self.ground - CROSS_H
        if ball["x"] < POST - 3 and ball["y"] > cross:
            self._score("cpu")
        elif ball["x"] > self.width - POST + 3 and ball["y"] > cross:
            self._score("you")

    def _frame(self):
        """Posts, crossbars and the roof of each goal."""
        ball = self.ball
        cross = self.ground - CROSS_H
        for post_x in (POST, self.width - POST):
            hit = self._bounce(post_x, cross, 1.6, 0.0, 0.0, 0.7)
            if hit:
                self._impact(ball["x"], ball["y"], hit)
        if ball["y"] < cross:
            if ball["x"] < POST:
                ball["x"] = POST
                ball["vx"] = abs(ball["vx"]) * 0.65
            elif ball["x"] > self.width - POST:
                ball["x"] = self.width - POST
                ball["vx"] = -abs(ball["vx"]) * 0.65
        if ball["x"] < 3 + BALL_R:
            ball["x"] = 3 + BALL_R
            ball["vx"] = abs(ball["vx"]) * 0.4
        elif ball["x"] > self.width - 3 - BALL_R:
            ball["x"] = self.width - 3 - BALL_R
            ball["vx"] = -abs(ball["vx"]) * 0.4

    def _step_goal(self):
        self.pause += 1
        ball = self.ball
        ball["vy"] += BALL_G
        ball["x"] += ball["vx"]
        ball["y"] += ball["vy"]
        ball["vx"] *= 0.93
        floor = self.ground - BALL_R
        if ball["y"] > floor:
            ball["y"] = floor
            ball["vy"] = -ball["vy"] * 0.4 if abs(ball["vy"]) > 0.8 else 0.0
        low, high = (3 + BALL_R, POST - 1) if self.goal_side == "cpu" else (self.width - POST + 1, self.width - 3 - BALL_R)
        ball["x"] = _clamp(ball["x"], low, high)
        for p in (self.you, self.cpu):
            p["vx"] *= 0.8
            if p["cheer"]:
                p["cheer"] -= 1
            if p["side"] == self.goal_side and p["lift"] <= 0 and p["cheer"] > 20 and self.pause % 28 == 4:
                p["vel"] = 3.6
                p["lift"] = 0.01
            if p["lift"] > 0 or p["vel"] > 0:
                p["vel"] -= PLAYER_G
                p["lift"] += p["vel"]
                if p["lift"] <= 0:
                    p["lift"] = 0.0
                    p["vel"] = 0.0
            p["squash"] *= 0.8
        if self.pause > 70:
            self._after_goal()

    # ----- orbs -----

    def _orbs(self):
        if not self.orbs_on:
            return
        if self.orb is None:
            self.orb_wait -= 1
            if self.orb_wait <= 0:
                kind = random.choice(ORBS)
                self.orb = {"kind": kind, "x": random.uniform(self.width * 0.3, self.width * 0.7), "y": 8.0, "vy": 0.0, "life": 420}
            return
        orb = self.orb
        orb["vy"] = min(1.1, orb["vy"] + 0.02)
        orb["y"] = min(self.ground - 14, orb["y"] + orb["vy"])
        orb["life"] -= 1
        if orb["life"] <= 0:
            self.orb = None
            self.orb_wait = 260
            return
        for p in (self.you, self.cpu):
            s = self._scale(p)
            base = self.ground - p["lift"]
            near = hypot(p["x"] - orb["x"], base - BODY_Y * s - orb["y"]) < 10 * s or hypot(p["x"] - orb["x"], base - HEAD_Y * s - orb["y"]) < 12 * s
            if near:
                self._take(p, orb["kind"])
                self.orb = None
                self.orb_wait = random.randint(300, 460)
                return

    def _take(self, p, kind):
        foe = self.cpu if p is self.you else self.you
        if kind == "rocket":
            p["rocket"] = True
        elif kind == "giant":
            p["giant"] = 220
        elif kind == "speed":
            p["fast"] = 200
        elif kind == "freeze":
            foe["frozen"] = 60
        for _ in range(12):
            angle = random.uniform(0, 2 * pi)
            self._spawn("spark", p["x"], self.ground - p["lift"] - 10, cos(angle) * 1.6, sin(angle) * 1.6, 14, ORB_COLORS[kind])
        self._spawn("ring", p["x"], self.ground - p["lift"] - 10, 0, 0, 16, ORB_COLORS[kind], 2.0)

    # ----- bot -----

    def _predict(self, ball, steps):
        """Where the ball goes if nobody touches it. Walls and the floor, nothing else."""
        x, y, vx, vy = ball
        out = []
        cross = self.ground - CROSS_H
        floor = self.ground - BALL_R
        for _ in range(steps):
            vy += BALL_G
            x += vx
            y += vy
            vx *= 0.9985
            if y > floor:
                y = floor
                vy = -vy * 0.74 if vy > 1.0 else 0.0
                vx *= 0.975
            if y < 4 + BALL_R:
                y = 4 + BALL_R
                vy = abs(vy) * 0.6
            if y < cross:
                if x < POST:
                    x = POST
                    vx = abs(vx) * 0.65
                elif x > self.width - POST:
                    x = self.width - POST
                    vx = -abs(vx) * 0.65
            out.append((x, y))
        return out

    def _jump_hits(self, me, path, move, speed):
        """Would a jump right now put my head where the ball will be?"""
        x, lift, vel = me["x"], 0.0, JUMP_V
        for t in range(1, 30):
            vel -= PLAYER_G
            lift += vel
            if lift <= 0 or t > len(path):
                return False
            x = _clamp(x + move * speed, POST + 9, self.width - POST - 9)
            bx, by = path[t - 1]
            if by > self.ground - 22:
                continue
            if hypot(bx - x, by - (self.ground - lift - HEAD_Y)) < BALL_R + HEAD_R - 1.0:
                return True
        return False

    def _bot(self, me, foe):
        traits = me["traits"]
        fwd = 1 if me["side"] == "you" else -1
        own_goal = POST if fwd > 0 else self.width - POST
        lag = min(traits["lag"], len(self.seen) - 1) if self.seen else 0
        seen = self.seen[-1 - lag] if self.seen else (self.ball["x"], self.ball["y"], 0.0, 0.0)
        path = self._predict(seen, 50 + lag)[lag:]
        if me["err_wait"] <= 0:
            me["err"] = random.gauss(0, traits["error"])
            me["err_wait"] = 22
        me["err_wait"] -= 1
        speed = traits["speed"] * (1.35 if me["fast"] else 1.0)
        ball = self.ball
        cross = self.ground - CROSS_H
        # the first moment it is low enough to play and close enough to reach
        aim = None
        for t, (bx, by) in enumerate(path, 1):
            if by > self.ground - 24 and abs(bx - me["x"]) <= speed * t + 14:
                aim = bx
                break
        # will it end up in my net if I do nothing?
        threat = None
        for t, (bx, by) in enumerate(path, 1):
            if (bx - own_goal) * fwd < 2 and by > cross:
                threat = bx
                break
        if aim is None:
            aim = path[-1][0]
        aim += me["err"]
        depth = (ball["x"] - own_goal) * fwd  # how far up the pitch the ball is, from my goal
        coming = seen[2] * fwd < -0.3
        ahead = (ball["x"] - me["x"]) * fwd > 0
        if threat is not None:
            desired = own_goal + fwd * 10 if (threat - me["x"]) * fwd < 0 else aim - fwd * 9
        elif depth < self.width * 0.5 or coming:
            desired = aim - fwd * 9
        elif ahead and abs(ball["x"] - me["x"]) < 70:
            desired = aim - fwd * 9
        else:
            desired = own_goal + fwd * traits["guard"]
        if self.orb is not None and depth > self.width * 0.5 and abs(self.orb["x"] - me["x"]) < 40:
            desired = self.orb["x"]
        gap = desired - me["x"]
        move = 0 if abs(gap) < 2.2 else (1 if gap > 0 else -1)
        if me["hold"] > 0:  # a slow player keeps going the way it was going
            me["hold"] -= 1
            move = me["last_move"]
        else:
            me["hold"] = traits["hold"]
            me["last_move"] = move
        # head it when it is up there and close
        jump = False
        if me["lift"] <= 0 and random.random() < traits["jumpy"] and self._jump_hits(me, path, move, speed):
            jump = True
        # swing when the ball is about to be at my foot
        kick = False
        if me["kick"] < 0 and me["cool"] <= 0:
            foot_x = me["x"] + fwd * 7
            foot_y = self.ground - me["lift"] - 3
            soon_x = ball["x"] + ball["vx"] * 2.5
            soon_y = ball["y"] + ball["vy"] * 2.5
            if hypot(soon_x - foot_x, soon_y - foot_y) < 12 and (soon_x - me["x"]) * fwd > -2 and random.random() < traits["sure"]:
                kick = True
        return move, jump, kick

    # ----- effects -----

    def _spawn(self, kind, x, y, vx, vy, life, color, size=1.0, vr=0.0):
        if len(self.fx) >= 130:
            return
        self.fx.append({
            "kind": kind, "x": x, "y": y, "vx": vx, "vy": vy, "life": life, "max": life,
            "color": color, "size": size, "rot": random.uniform(0, 6.3), "vr": vr,
        })

    def _puff(self, x, y, count):
        for _ in range(count):
            self._spawn("dust", x + random.uniform(-4, 4), y - 1, random.uniform(-0.5, 0.5), random.uniform(-0.3, 0.0), random.randint(9, 14), (0.9, 1, 0.9), 1.2)

    def _impact(self, x, y, strength):
        if strength < 1.2:
            return
        for _ in range(2 + int(min(4, strength))):
            angle = random.uniform(0, 2 * pi)
            speed = random.uniform(0.6, 1.8)
            self._spawn("spark", x, y, cos(angle) * speed, sin(angle) * speed, random.randint(7, 12), (1, 0.97, 0.8))
        self._spawn("ring", x, y, 0, 0, 9, (1, 1, 1), 1.0)
        if strength > 4:
            self.shake = max(self.shake, 3)

    def _tick_fx(self):
        alive = []
        for p in self.fx:
            p["life"] -= 1
            if p["life"] <= 0:
                continue
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            if p["kind"] in ("conf", "star"):
                p["vy"] += 0.045
                p["vx"] *= 0.985
                p["rot"] += p["vr"]
            elif p["kind"] == "spark":
                p["vx"] *= 0.9
                p["vy"] *= 0.9
            alive.append(p)
        self.fx = alive

    def _celebrate(self, side):
        right = side == "you"
        gx = self.width - 6 if right else 6
        gy = self.ground - CROSS_H / 2
        fill, mark = self._kit(side)
        palette = (fill, mark, GOLD, (1, 1, 1))
        for _ in range(60):
            angle = (pi if right else 0) + random.uniform(-1.3, 1.3)
            speed = random.uniform(0.8, 3.8)
            self._spawn(
                "conf", gx, gy + random.uniform(-14, 14), cos(angle) * speed, sin(angle) * speed - random.uniform(0.2, 1.4),
                random.randint(50, 95), random.choice(palette), random.uniform(0.8, 1.3), random.uniform(-0.4, 0.4),
            )
        for _ in range(9):
            angle = (pi if right else 0) + random.uniform(-1.2, 1.2)
            speed = random.uniform(1.0, 2.5)
            self._spawn("star", gx, gy, cos(angle) * speed, sin(angle) * speed - 0.7, random.randint(40, 70), GOLD, random.uniform(0.9, 1.4), random.uniform(-0.2, 0.2))
        self._spawn("ring", gx, gy, 0, 0, 22, GOLD, 3.0)

    # ----- text -----

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "home":
            cups = int(self.record.get("cups", 0))
            return f"Cups {cups}" if cups else ""
        if self.phase == "pick":
            return "You" if self.pick_for == "you" else "Foe"
        if self.phase == "level":
            return "Level"
        if self.phase == "tie":
            return self._round()[0]
        if self.phase == "over":
            if self.winner == "cup":
                return "Cup"
            if self.winner == "out":
                return "Out"
            if self.mode == "run":
                return f"Streak {self.streak}"
            return "Win" if self.winner == "you" else "Lost"
        score = f"{self.you_score}-{self.cpu_score}"
        if self.golden:
            return f"{score} Golden"
        seconds = max(0, ceil(self.clock * DT))
        if self.mode == "cup":
            return f"{self._round()[0]} {score} {seconds}"
        if self.mode == "run":
            return f"#{self.streak + 1} {score} {seconds}"
        return f"{score} {seconds // 60}:{seconds % 60:02d}"

    def menu_line(self):
        cups = int(self.record.get("cups", 0))
        streak = int(self.record.get("best_streak", 0))
        if cups:
            return f"Cups {cups}"
        if streak > 1:
            return f"Streak {streak}"
        return f"Won {int(self.record.get('wins', 0))}"

    # ----- drawing -----

    def _build_scene(self, cr, width, height):
        ground = self.ground
        cr.set_source_rgb(*STAND)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        crowd = random.Random(5)
        palette = ((0.9, 0.25, 0.25), (0.95, 0.95, 0.95), (0.25, 0.45, 0.9), (0.95, 0.8, 0.25), (0.6, 0.65, 0.7), (0.5, 0.3, 0.7))
        for row in range(5):
            y = 2.5 + row * 4.2
            x = crowd.uniform(0, 2)
            while x < width:
                cr.set_source_rgba(*crowd.choice(palette), crowd.uniform(0.5, 0.95))
                cr.rectangle(x, y + crowd.uniform(-0.8, 0.8), 2.0, 2.4)
                cr.fill()
                x += crowd.uniform(2.4, 3.6)
        for i in range(int(width // 16) + 1):
            cr.set_source_rgb(*BOARDS[i % len(BOARDS)])
            cr.rectangle(i * 16, 24, 14, 5)
            cr.fill()
        top = 29
        cr.set_source_rgb(*BACK)
        cr.rectangle(0, top, width, ground - top)
        cr.fill()
        band = width / 10
        for i in range(0, 10, 2):
            cr.set_source_rgb(*BACK_DARK)
            cr.rectangle(i * band, top, band, ground - top)
            cr.fill()
        for i in range(10):
            cr.set_source_rgb(*(TURF if i % 2 == 0 else TURF_DARK))
            cr.rectangle(i * band, ground, band + 0.6, height - ground)
            cr.fill()
        cr.set_source_rgba(*LINE)
        cr.set_line_width(1)
        cr.move_to(0, ground + 0.5)
        cr.line_to(width, ground + 0.5)
        cr.stroke()
        cr.move_to(width / 2, ground - 12)
        cr.line_to(width / 2, ground)
        cr.stroke()
        cr.save()
        cr.translate(width / 2, ground)
        cr.scale(1, 0.18)
        cr.new_path()
        cr.arc(0, 0, 26, pi, 2 * pi)
        cr.restore()
        cr.stroke()
        self._goal_frames(cr, width)

    def _goal_frames(self, cr, width):
        ground = self.ground
        cross = ground - CROSS_H
        for left in (True, False):
            nx = 3 if left else width - POST
            span = POST - 3
            cr.save()
            cr.rectangle(nx, cross, span, CROSS_H)
            cr.clip()
            cr.set_source_rgba(0.02, 0.05, 0.04, 0.55)
            cr.paint()
            cr.set_source_rgba(1, 1, 1, 0.3)
            cr.set_line_width(0.6)
            for k in range(-int(CROSS_H), int(CROSS_H) + 12, 4):
                cr.move_to(nx, cross + k)
                cr.line_to(nx + span, cross + k + span)
                cr.move_to(nx, cross + k + span)
                cr.line_to(nx + span, cross + k)
            cr.stroke()
            cr.restore()
            post_x = POST if left else width - POST
            cr.set_source_rgb(0.96, 0.96, 0.98)
            cr.set_line_width(2)
            cr.move_to(post_x, ground)
            cr.line_to(post_x, cross)
            cr.line_to(post_x + (-span if left else span), cross)
            cr.stroke()

    def _player(self, cr, p, kit, look, hurry):
        fill, mark = kit
        skin, hair = look
        s = self._scale(p)
        face = p["face"]
        light = fill[0] + fill[1] + fill[2] > 2.2
        shorts = _mix(mark, (0, 0, 0), 0.35) if light else _mix(fill, (0, 0, 0), 0.45)
        base = self.ground - p["lift"]
        # shadow
        cr.save()
        cr.translate(p["x"], self.ground + 0.8)
        cr.scale(1.0, 0.25)
        cr.new_path()
        cr.arc(0, 0, 7.5 * s * max(0.4, 1 - p["lift"] / 70), 0, 2 * pi)
        cr.set_source_rgba(0, 0, 0, 0.32)
        cr.fill()
        cr.restore()
        squash = p["squash"]
        cr.save()
        cr.translate(p["x"], base)
        cr.scale(face * s * (1 + 0.14 * squash), s * (1 - 0.14 * squash))
        frozen = p["frozen"] > 0
        if frozen:
            fill, mark = _mix(fill, (0.6, 0.85, 1.0), 0.55), _mix(mark, (0.6, 0.85, 1.0), 0.55)
            skin = _mix(skin, (0.6, 0.85, 1.0), 0.5)
        # collar of the shirt, tucked under the head
        hx, hy = 0.0, -HEAD_Y
        fill_round(cr, -6.2, -10.0, 12.4, 8.2, 3.0, fill)
        cr.set_source_rgb(*mark)
        cr.rectangle(-6.2, -4.6, 12.4, 1.4)
        cr.fill()
        # shoes: they run, hang in the air and swing at the ball
        cheer = p["cheer"] > 0 or (self.phase == "goal" and p["side"] == self.goal_side)
        grounded = p["lift"] <= 0
        for front in (False, True):
            if front and p["kick"] >= 0:
                reach = min(1.0, p["kick"] / 6)
                sx, sy = 3.2 + 7.0 * reach, -1.8 - 2.4 * reach
            elif grounded:
                phase = sin(p["run"] + (0 if front else pi))
                sx, sy = (3.4 if front else -3.4) + phase * 1.8, -1.8 - max(0.0, phase) * 2.2 * min(1.0, abs(p["vx"]))
            else:
                sx, sy = (4.2 if front else -3.0), -2.6 if front else -3.4
            cr.new_path()
            cr.save()
            cr.translate(sx, sy)
            cr.scale(1.0, 0.62)
            cr.arc(0, 0, 3.3, 0, 2 * pi)
            cr.restore()
            cr.set_source_rgb(0.07, 0.07, 0.09)
            cr.fill()
            cr.new_path()
            cr.save()
            cr.translate(sx + 0.3, sy - 0.5)
            cr.scale(1.0, 0.6)
            cr.arc(0, 0, 2.7, pi, 2 * pi)
            cr.restore()
            cr.set_source_rgb(*mark)
            cr.fill()
        cr.new_path()
        cr.arc(hx, hy, HEAD_R + 0.6, 0, 2 * pi)
        cr.set_source_rgb(0.05, 0.06, 0.07)
        cr.fill()
        shine = cairo.RadialGradient(hx - 2.5, hy - 3, 1, hx, hy, HEAD_R)
        shine.add_color_stop_rgb(0, *_mix(skin, (1, 1, 1), 0.25))
        shine.add_color_stop_rgb(1, *_mix(skin, (0, 0, 0), 0.14))
        cr.new_path()
        cr.arc(hx, hy, HEAD_R, 0, 2 * pi)
        cr.set_source(shine)
        cr.fill()
        cr.new_path()
        cr.arc(hx - 0.6, hy, HEAD_R + 0.3, pi * 0.98, pi * 2.02)
        cr.close_path()
        cr.set_source_rgb(*hair)
        cr.fill()
        # eyes follow the ball
        bx = (self.ball["x"] - p["x"]) * face
        by = self.ball["y"] - (base - HEAD_Y)
        size = hypot(bx, by) or 1.0
        look_x, look_y = bx / size * 0.9, by / size * 0.9
        for ex in (0.4, 4.3):
            cr.new_path()
            cr.arc(ex, hy - 0.8, 2.0, 0, 2 * pi)
            cr.set_source_rgb(1, 1, 1)
            cr.fill()
            cr.new_path()
            cr.arc(ex + look_x, hy - 0.8 + look_y, 1.0, 0, 2 * pi)
            cr.set_source_rgb(0.05, 0.05, 0.08)
            cr.fill()
        cr.set_line_width(1.0)
        cr.set_source_rgb(0.2, 0.08, 0.06)
        if cheer or (p["side"] == self.goal_side and self.phase == "goal"):
            cr.new_path()
            cr.arc(2.9, hy + 3.2, 1.9, 0, pi)
            cr.close_path()
            cr.fill()
        elif p["kick"] >= 0 or hurry:
            cr.new_path()
            cr.arc(3.0, hy + 3.8, 1.1, 0, 2 * pi)
            cr.fill()
        else:
            cr.new_path()
            cr.arc(2.8, hy + 2.5, 1.7, 0.2, pi - 0.2)
            cr.stroke()
        cr.restore()
        if p["giant"] or p["fast"] or p["rocket"] or frozen:
            color = ICE if frozen else (ORB_COLORS["giant"] if p["giant"] else ORB_COLORS["speed"] if p["fast"] else ORB_COLORS["rocket"])
            cr.new_path()
            cr.arc(p["x"], base - 10 * s, 14 * s + sin(self.tick * 0.3), 0, 2 * pi)
            cr.set_source_rgba(*color, 0.5)
            cr.set_line_width(1)
            cr.stroke()

    def _ball_draw(self, cr):
        ball = self.ball
        x, y = ball["x"], ball["y"]
        if hypot(ball["vx"], ball["vy"]) > 4.6:
            for k in range(1, 5):
                cr.new_path()
                cr.arc(x - ball["vx"] * k * 0.6, y - ball["vy"] * k * 0.6, BALL_R * (1 - k * 0.15), 0, 2 * pi)
                cr.set_source_rgba(1, 1, 1, 0.16 - k * 0.03)
                cr.fill()
        cr.save()
        cr.translate(x, self.ground + 0.8)
        cr.scale(1.0, 0.25)
        cr.new_path()
        cr.arc(0, 0, BALL_R * max(0.4, 1 - (self.ground - y) / 90), 0, 2 * pi)
        cr.set_source_rgba(0, 0, 0, 0.3)
        cr.fill()
        cr.restore()
        cr.new_path()
        cr.arc(x, y, BALL_R + 0.5, 0, 2 * pi)
        cr.set_source_rgb(0.05, 0.07, 0.06)
        cr.fill()
        shine = cairo.RadialGradient(x - 1.8, y - 1.8, 0.5, x, y, BALL_R)
        shine.add_color_stop_rgb(0, 1, 1, 1)
        shine.add_color_stop_rgb(1, *_mix(BALL_WHITE, (0, 0, 0), 0.16))
        cr.new_path()
        cr.arc(x, y, BALL_R, 0, 2 * pi)
        cr.set_source(shine)
        cr.fill()
        cr.save()
        cr.new_path()
        cr.arc(x, y, BALL_R, 0, 2 * pi)
        cr.clip()
        cr.set_source_rgb(*BALL_DARK)
        _poly(cr, x, y, BALL_R * 0.5, 5, ball["spin"])
        cr.fill()
        for k in range(5):
            ang = ball["spin"] + k * 2 * pi / 5 + pi / 5
            _poly(cr, x + cos(ang) * BALL_R * 1.05, y + sin(ang) * BALL_R * 1.05, BALL_R * 0.42, 5, ang)
            cr.fill()
        cr.restore()

    def _orb_draw(self, cr):
        orb = self.orb
        if orb is None:
            return
        if orb["life"] < 90 and (orb["life"] // 6) % 2:
            return
        color = ORB_COLORS[orb["kind"]]
        x, y = orb["x"], orb["y"] + sin(self.tick * 0.2) * 1.2
        cr.new_path()
        cr.arc(x, y, 9.5 + sin(self.tick * 0.3), 0, 2 * pi)
        cr.set_source_rgba(*color, 0.28)
        cr.fill()
        cr.new_path()
        cr.arc(x, y, 6.2, 0, 2 * pi)
        cr.set_source_rgb(0.05, 0.08, 0.07)
        cr.fill()
        cr.new_path()
        cr.arc(x, y, 5.2, 0, 2 * pi)
        cr.set_source_rgb(*color)
        cr.fill()
        cr.set_source_rgb(0.05, 0.08, 0.07)
        cr.set_line_width(1.1)
        kind = orb["kind"]
        if kind == "rocket":
            cr.move_to(x - 2.5, y + 2.5)
            cr.line_to(x + 2.5, y - 2.5)
            cr.move_to(x + 0.2, y - 2.8)
            cr.line_to(x + 2.8, y - 2.8)
            cr.line_to(x + 2.8, y - 0.2)
            cr.stroke()
        elif kind == "giant":
            cr.move_to(x, y + 2.8)
            cr.line_to(x, y - 2.6)
            cr.move_to(x - 2.2, y - 0.6)
            cr.line_to(x, y - 2.8)
            cr.line_to(x + 2.2, y - 0.6)
            cr.stroke()
        elif kind == "speed":
            for off in (-1.8, 1.0):
                cr.move_to(x + off - 1.4, y - 2.4)
                cr.line_to(x + off + 1.2, y)
                cr.line_to(x + off - 1.4, y + 2.4)
            cr.stroke()
        else:
            for k in range(3):
                ang = k * pi / 3
                cr.move_to(x - cos(ang) * 3, y - sin(ang) * 3)
                cr.line_to(x + cos(ang) * 3, y + sin(ang) * 3)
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

    def _scene(self, cr, width, height):
        key = (int(width), int(height))
        if self.cache is None or self.cache[0] != key:
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, key[0], key[1])
            self._build_scene(cairo.Context(surface), width, height)
            self.cache = (key, surface)
        cr.set_source_surface(self.cache[1], 0, 0)
        cr.paint()

    def _scoreboard(self, cr, width, height):
        you_name, you_fill, you_mark = self._club(self.you_id)
        cpu_name, cpu_fill, cpu_mark = self._club(self.cpu_id)
        y = self.ground + 1
        h = height - self.ground - 2
        fill_round(cr, 4, y, width - 8, h, 4, (0.02, 0.05, 0.04, 0.55))
        self._swatch(cr, 11, y + h / 2, 3.6, you_fill, you_mark)
        self._swatch(cr, width - 11, y + h / 2, 3.6, cpu_fill, cpu_mark)
        text(cr, you_name, 17, y, width / 2 - 34, h, 7.5, INK, weight="bold", align="left")
        text(cr, cpu_name, width / 2 + 17, y, width / 2 - 34, h, 7.5, INK, weight="bold", align="right")
        text(cr, f"{self.you_score}   {self.cpu_score}", width / 2 - 14, y, 28, h, 9, GOLD, weight="bold")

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
        _star(cr, cx, cy, radius * 0.68, radius * 0.29, 0.0)
        cr.set_source_rgb(*mark)
        cr.fill()

    def _draw_match(self, cr, width, height):
        cr.save()
        if self.shake:
            cr.translate(random.uniform(-1, 1), random.uniform(-0.8, 0.8))
        self._scene(cr, width, height)
        if self.phase == "goal":
            left = self.goal_side == "cpu"
            cr.set_source_rgba(1, 1, 1, max(0.0, 0.5 - self.pause * 0.04))
            cr.rectangle(3 if left else width - POST, self.ground - CROSS_H, POST - 3, CROSS_H)
            cr.fill()
        self._scoreboard(cr, width, height)
        you_kit, cpu_kit = self._kit("you"), self._kit("cpu")
        you_look, cpu_look = self._look(self.you_id), self._look(self.cpu_id)
        self._player(cr, self.cpu, cpu_kit, cpu_look, False)
        self._player(cr, self.you, you_kit, you_look, abs(self.ball["x"] - self.you["x"]) < 18)
        self._orb_draw(cr)
        self._ball_draw(cr)
        self._draw_fx(cr)
        cr.restore()
        if self.phase == "ready":
            text(cr, "GO!" if self.pause < 14 else "Ready", 0, 30, width, 16, 11, INK, weight="bold")
            if self.hint and self.pause >= 14:
                keys = "Move mouse · click kick · right click jump" if self.mouse else "A D run · W jump · space kick"
                fill_round(cr, 14, 48, width - 28, 12, 6, CARD)
                text(cr, keys, 14, 48, width - 28, 12, 7.5, INK)
        elif self.phase == "goal":
            self._draw_goal(cr, width, height)

    def _draw_goal(self, cr, width, height):
        t = min(1.0, self.pause / 9)
        ease = 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2
        fade = 1.0 if self.pause < 60 else max(0.0, (70 - self.pause) / 10)
        fill, mark = self._kit(self.goal_side)
        name = self._club(self.you_id if self.goal_side == "you" else self.cpu_id)[0]
        cr.push_group()
        band = 26 * min(1.0, ease)
        mid = 44
        cr.set_source_rgba(0.02, 0.05, 0.04, 0.62)
        cr.rectangle(0, mid - band / 2, width, band)
        cr.fill()
        cr.set_source_rgb(*fill)
        cr.rectangle(0, mid - band / 2, width, 1.6)
        cr.rectangle(0, mid + band / 2 - 1.6, width, 1.6)
        cr.fill()
        cr.set_source_rgb(*mark)
        cr.rectangle(0, mid - band / 2 + 1.6, width, 0.8)
        cr.rectangle(0, mid + band / 2 - 2.4, width, 0.8)
        cr.fill()
        self._shout(cr, "GOAL!", width / 2, mid - 3.5, 15, GOLD, 0.4 + 0.6 * ease)
        text(cr, name, 0, mid + 4, width, 10, 7.5, INK, weight="bold")
        cr.pop_group_to_source()
        cr.paint_with_alpha(fade)

    def _draw_home(self, cr, width, height):
        self._scene(cr, width, height)
        scrim(cr, width, height)
        saved = int(self.record.get("cup_on", 0))
        cup = "R16 to the final"
        if saved:
            cup = f"{LEVELS[_clamp(int(self.record.get('cup_round', 0)), 0, 3)][0]} · {self._club(int(self.record.get('cup_foe', 1)))[0]}"
        best = int(self.record.get("best_streak", 0))
        rows = (
            ("Exhibition", "Any two teams"),
            ("Cup", cup),
            ("Streak", f"Best {best}" if best else "Win to go on"),
        )
        for index, (title, sub) in enumerate(rows):
            x, y, w, h = self._home_rect(index)
            fill_round(cr, x, y, w, h, 6, CARD)
            text(cr, title, x + 8, y, w * 0.5, h, 10.5, INK, weight="bold", align="left")
            text(cr, sub, x + w * 0.38, y, w * 0.62 - 8, h, 8, MUTED, align="right")
        for which, label in ((0, "Mouse on" if self.mouse else "Mouse off"), (1, "Orbs on" if self.orbs_on else "Orbs off")):
            x, y, w, h = self._toggle_rect(which)
            fill_round(cr, x, y, w, h, 5, (0.96, 0.79, 0.27, 0.9) if (self.mouse if which == 0 else self.orbs_on) else CARD)
            lit = self.mouse if which == 0 else self.orbs_on
            text(cr, label, x, y, w, h, 8, DARK_INK if lit else INK, weight="bold")

    def _draw_pick(self, cr, width, height):
        self._scene(cr, width, height)
        scrim(cr, width, height)
        title = "Your team" if self.pick_for == "you" else "Their team"
        text(cr, title, 6, 0, width - 12, 15, 11, INK, weight="bold")
        for slot in range(PICKS):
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

    def _draw_level(self, cr, width, height):
        self._scene(cr, width, height)
        scrim(cr, width, height)
        text(cr, "How hard?", 6, 0, width - 12, 15, 11, INK, weight="bold")
        notes = ("slow to react", "reads the ball", "quick and sharp", "hardly misses")
        for index, (_name, label, _skill) in enumerate(LEVELS):
            x, y, w, h = self._level_rect(index)
            fill_round(cr, x, y, w, h, 6, CARD)
            text(cr, label, x, y + 3, w, 12, 10, INK, weight="bold")
            text(cr, notes[index], x, y + 15, w, 9, 7, MUTED)
        bx, by, bw, bh = self._footer_rect("back")
        fill_round(cr, bx, by, bw, bh, 4, CARD)
        text(cr, "Back", bx, by, bw, bh, 8, INK)

    def _draw_tie(self, cr, width, height):
        self._scene(cr, width, height)
        scrim(cr, width, height)
        name, label, _skill = self._round()
        text(cr, name, 8, 4, width - 16, 20, 16, INK, weight="bold")
        text(cr, label, 8, 24, width - 16, 12, 9, MUTED)
        you_name, you_fill, you_mark = self._club(self.you_id)
        foe_name, foe_fill, foe_mark = self._club(self.cpu_id)
        self._swatch(cr, width * 0.28, 54, 8, you_fill, you_mark)
        self._swatch(cr, width * 0.72, 54, 8, foe_fill, foe_mark)
        text(cr, "vs", 0, 46, width, 14, 9, MUTED)
        text(cr, you_name, width * 0.28 - 38, 66, 76, 14, 8.5, INK)
        text(cr, foe_name, width * 0.72 - 38, 66, 76, 14, 8.5, INK)
        text(cr, "Kick off", 8, height - 22, width - 16, 16, 12, INK, weight="bold")

    def _draw_over(self, cr, width, height):
        self._draw_match(cr, width, height)
        scrim(cr, width, height)
        if self.winner == "cup":
            title, sub = "Cup", self._club(self.you_id)[0]
        elif self.winner == "out":
            title, sub = "Out", f"{self._round()[0]} · {self.you_score}-{self.cpu_score}"
        elif self.mode == "run" and self.winner == "you":
            title, sub = f"Streak {self.streak}", "Click for the next one"
        elif self.mode == "run":
            title, sub = f"Streak {self.streak}", f"Lost {self.you_score}-{self.cpu_score}"
        elif self.winner == "you":
            title, sub = self._club(self.you_id)[0], f"Win {self.you_score}-{self.cpu_score}"
        else:
            title, sub = self._club(self.cpu_id)[0], f"Win {self.cpu_score}-{self.you_score}"
        text(cr, title, 8, height / 2 - 18, width - 16, 20, 14, INK, weight="bold")
        text(cr, sub, 8, height / 2 + 2, width - 16, 14, 9, MUTED)

    def draw(self, cr, width, height):
        if not self.started:
            cr.set_source_rgb(*STAND)
            cr.rectangle(0, 0, width, height)
            cr.fill()
            return
        if self.phase == "home":
            self._draw_home(cr, width, height)
        elif self.phase == "pick":
            self._draw_pick(cr, width, height)
        elif self.phase == "level":
            self._draw_level(cr, width, height)
        elif self.phase == "tie":
            self._draw_tie(cr, width, height)
        elif self.phase == "over":
            self._draw_over(cr, width, height)
        else:
            self._draw_match(cr, width, height)



def _center(rect):
    return rect[0] + rect[2] / 2, rect[1] + rect[3] / 2


def self_check():
    import cairo

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)

    def paint(game):
        game.draw(cairo.Context(surface), 200, 104)

    record = {"wins": 0, "cups": 0, "cup_on": 0, "cup_round": 0, "cup_you": 0, "cup_foe": 1, "best_streak": 0, "mouse": 0, "orbs": 1}
    game = SlimeGame(dict(record))
    game.begin()
    game.ensure(200, 104)
    assert game.phase == "home"
    paint(game)

    # exhibition: pick both sides, choose a level, kick off
    game.on_press(*_center(game._home_rect(0)), 200, 104, 1)
    assert game.phase == "pick" and game.mode == "show"
    paint(game)
    game.on_press(*_center(game._footer_rect("group")), 200, 104, 1)
    assert game.group == 1
    morocco = next(i for i, c in enumerate(CLUBS) if c[0].lower().startswith("moro"))
    for _ in range(game._pages()):
        hit = [s for s in range(PICKS) if game._slot_club(s) == morocco]
        if hit:
            game.on_press(*_center(game._pick_rect(hit[0])), 200, 104, 1)
            break
        game.on_press(*_center(game._footer_rect("next")), 200, 104, 1)
    assert game.you_id == morocco and game.pick_for == "cpu"
    other = [s for s in range(PICKS) if game._slot_club(s) not in (None, morocco)][0]
    game.on_press(*_center(game._pick_rect(other)), 200, 104, 1)
    assert game.phase == "level"
    paint(game)
    game.on_press(*_center(game._level_rect(1)), 200, 104, 1)
    assert game.phase == "ready" and game.level_name == "Medium"
    paint(game)

    # kick-off waits, then the ball drops
    for _ in range(60):
        game._tick()
    assert game.phase == "play"
    y0 = game.ball["y"]

    # physics: gravity, floor, jump, kick, goals
    game.ball.update(x=100.0, y=20.0, vx=0.0, vy=0.0)
    game.you["x"], game.cpu["x"] = 40.0, 160.0
    for _ in range(200):
        game._ball_step()
        assert game.ball["y"] <= game.ground - BALL_R + 0.01
        assert 0 <= game.ball["x"] <= 200
    game.ball.update(x=30.0, y=game.ground - BALL_R, vx=-3.0, vy=0.0)
    for _ in range(40):
        game._ball_step()
        if game.phase == "goal":
            break
    assert game.phase == "goal" and game.cpu_score == 1 and game.goal_side == "cpu"
    paint(game)
    for _ in range(80):
        game._tick()
    assert game.phase in ("ready", "play")
    for _ in range(60):
        game._tick()
    assert game.phase == "play"

    # human controls
    game.you_traits = None
    game.you["traits"] = None
    game.cpu["x"] = 170.0
    game.you.update(x=60.0, lift=0.0, vel=0.0, vx=0.0)
    game.on_key(Gdk.KEY_d)
    game._step_play()
    assert game.you["x"] > 60.0
    game.on_release(Gdk.KEY_d)
    game.on_key(Gdk.KEY_w)
    for _ in range(3):
        game._step_play()
    assert game.you["lift"] > 0
    game.on_release(Gdk.KEY_w)
    for _ in range(60):
        game._step_play()
    assert game.you["lift"] == 0
    game.you.update(x=60.0, face=1)
    game.cpu["x"] = 170.0
    game.ball.update(x=67.0, y=game.ground - 6, vx=0.0, vy=0.0)
    game.on_key(Gdk.KEY_space)
    for _ in range(8):
        game._step_play()
        if game.ball["vx"] > 1.0:
            break
    assert game.ball["vx"] > 1.0, game.ball

    # a ball in the air never gets stuck
    game.stale = 0
    game.ball.update(x=100.0, y=game.ground - BALL_R, vx=0.0, vy=0.0)
    for _ in range(130):
        game.you["x"], game.cpu["x"] = 20.0, 180.0
        game._step_play()
    assert game.ball["y"] < game.ground - BALL_R - 5 or game.stale < 120

    # a whole match plays out between two bots, golden goal included, and the table adds up
    game.begin()
    game.ensure(200, 104)
    game.mode = "show"
    game.level = 0.7
    game.you_traits = bot_traits(0.6)
    game._arm_match(20)
    ticks = 0
    while game.phase != "over" and ticks < 40000:
        game._tick()
        ticks += 1
    assert game.phase == "over" and game.winner in ("you", "cpu") and ticks < 40000
    assert game.you_score != game.cpu_score
    paint(game)

    # power-ups
    game.begin()
    game.ensure(200, 104)
    game.mode = "show"
    game._arm_match()
    for kind in ORBS:
        game._take(game.you, kind)
    assert game.you["rocket"] and game.you["giant"] and game.you["fast"] and game.cpu["frozen"]
    paint(game)

    # cup: win a round, lose a round
    game = SlimeGame(dict(record))
    game.begin()
    game.ensure(200, 104)
    game.on_press(*_center(game._home_rect(1)), 200, 104, 1)
    assert game.mode == "cup"
    game.on_press(*_center(game._pick_rect(0)), 200, 104, 1)
    assert game.phase == "tie" and game.record["cup_on"] == 1
    paint(game)
    game.on_press(10, 10, 200, 104, 1)
    assert game.phase == "ready" and game.level == LEVELS[0][2]
    game.you_score, game.cpu_score = 2, 1
    game._conclude()
    assert game.phase == "tie" and game.round_index == 1 and game.record["wins"] == 1
    game.you_score, game.cpu_score = 0, 3
    game._start_cup_match()
    game.you_score, game.cpu_score = 0, 3
    game._conclude()
    assert game.phase == "over" and game.winner == "out" and game.record["cup_on"] == 0
    paint(game)
    game.round_index = len(LEVELS) - 1
    game.mode = "cup"
    game.you_score, game.cpu_score = 3, 0
    game._conclude()
    assert game.winner == "cup" and game.record["cups"] == 1
    paint(game)

    # streak mode
    game.begin()
    game.ensure(200, 104)
    game.on_press(*_center(game._home_rect(2)), 200, 104, 1)
    game.on_press(*_center(game._pick_rect(0)), 200, 104, 1)
    assert game.mode == "run" and game.phase == "ready"
    game.you_score, game.cpu_score = 1, 0
    game._conclude()
    assert game.streak == 1 and game.record["best_streak"] == 1
    paint(game)
    game.you_score, game.cpu_score = 0, 1
    game._conclude()
    assert game.winner == "cpu"

    # toggles
    game.begin()
    game.ensure(200, 104)
    game.on_press(*_center(game._toggle_rect(0)), 200, 104, 1)
    game.on_press(*_center(game._toggle_rect(1)), 200, 104, 1)
    assert game.mouse and not game.orbs_on
    assert game.record["mouse"] == 1 and game.record["orbs"] == 0
    print("heads ok")


if __name__ == "__main__":
    self_check()
