"""Penalty Shootout. You shoot, then you go in goal.

Shooting: point at the goal, hold to fill the power bar, let go. Too soft and the
keeper gets there; past the green zone the ball flies high.
Saving: when they shoot, click where you want to dive (or use the arrows).
Five kicks each, then sudden death.
"""

import random
import time
from math import atan2, hypot, pi

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text
from .pool import CLUBS

DT = 1 / 60
GRASS = rgb("#1f7a3e")
GRASS_DARK = rgb("#186534")
INK = rgb("#f4f4f6")
MUTED = (1, 1, 1, 0.72)
CARD = (0.04, 0.1, 0.07, 0.86)
GOLD = rgb("#f6c945")
GOOD = rgb("#5fd37a")
BAD = rgb("#ef5350")
BALL = rgb("#f7f4ec")
DARK = rgb("#202028")
SKIN = rgb("#e8b98f")

GOAL_L = 48.0
GOAL_R = 152.0
GOAL_TOP = 18.0
GOAL_BOT = 52.0
SPOT = (100.0, 86.0)
HOME = (100.0, 40.0)  # where a keeper waits
SWEET = (0.5, 0.8)  # best part of the power bar

# name, chance their keeper reads you, keeper delay, keeper speed, frames their shot
# takes, chance they miss the goal, how much of their aim you get to see
LEVELS = (
    ("Easy", 0.34, 9, 1.8, 42, 0.14, 0.9),
    ("Medium", 0.50, 7, 2.2, 32, 0.09, 0.45),
    ("Hard", 0.62, 5, 2.5, 27, 0.05, 0.0),
)
CPU_SPOTS = tuple((x, y) for x in (GOAL_L + 10, 100.0, GOAL_R - 10) for y in (GOAL_TOP + 8, GOAL_BOT - 7))

KEYS_LEFT = (Gdk.KEY_Left, Gdk.KEY_a, Gdk.KEY_A)
KEYS_RIGHT = (Gdk.KEY_Right, Gdk.KEY_d, Gdk.KEY_D)
KEYS_UP = (Gdk.KEY_Up, Gdk.KEY_w, Gdk.KEY_W)
KEYS_DOWN = (Gdk.KEY_Down, Gdk.KEY_s, Gdk.KEY_S)
KEYS_FIRE = (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter)


def _clamp(value, low, high):
    return max(low, min(high, value))


class PenaltyGame(Game):
    game_id = "penalty"
    title = "Penalties"
    accent = (0.95, 0.78, 0.3)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.level = 1
        self.foe = 1
        self.you = 0
        self.cpu = 0
        self.kicks_you = 0
        self.kicks_cpu = 0
        self.turn = "you"
        self.history = {"you": [], "cpu": []}
        self.last = None
        self.acc = 0.0
        self.done_wait = 0
        self._reset_kick()

    def ensure(self, width, height):
        if width < 80 or height < 60:
            return False
        self.width = width
        self.height = height
        self.started = True
        return False

    def _n(self, key):
        try:
            return int(self.record.get(key, 0))
        except (TypeError, ValueError):
            return 0

    def _put(self, key, value):
        self.record[key] = int(value)
        self._mark()

    def _team(self):
        return self._n("team") % len(CLUBS)

    def _home_rect(self, index):
        return (24, 21 + index * 20, self.width - 48, 17)

    # ----- match flow -----

    def _start(self, level):
        self.level = level
        self.foe = random.choice([i for i in range(len(CLUBS)) if i != self._team()])
        self.you = self.cpu = 0
        self.kicks_you = self.kicks_cpu = 0
        self.turn = "you"
        self.history = {"you": [], "cpu": []}
        self.phase = "play"
        self.done_wait = 0
        self.last = None
        self.acc = 0.0
        self._reset_kick()
        self._act("arm")

    def _reset_kick(self):
        self.ball = [SPOT[0], SPOT[1]]
        self.target = (100.0, 34.0)
        self.aim = (100.0, 34.0)
        self.power = 0.0
        self.power_way = 1
        self.charging = False
        self.flying = False
        self.flight = 0
        self.flight_len = 1
        self.keeper = [HOME[0], HOME[1]]
        self.dive = None
        self.delay = 0
        self.ready = 0
        self.result = ""
        self.wait = 0
        if self.turn == "cpu":
            self._plan_cpu()

    def _plan_cpu(self):
        tx, ty = random.choice(CPU_SPOTS)
        tx += random.uniform(-5, 5)
        ty += random.uniform(-4, 4)
        if random.random() < LEVELS[self.level][5]:
            if random.random() < 0.5:
                tx = random.choice((GOAL_L - 8, GOAL_R + 8))
            else:
                ty = GOAL_TOP - 8
        self.target = (tx, ty)
        self.ready = 75

    def _shoot(self, tx, ty, power):
        """Your kick. Power sets the pace; overhitting lifts and sprays the ball."""
        power = _clamp(power, 0.0, 1.0)
        over = max(0.0, power - SWEET[1])
        spread = 1.0 + over * 45 + max(0.0, SWEET[0] - power) * 4
        tx += random.uniform(-spread, spread)
        ty += random.uniform(-spread, spread) * 0.6 - over * 70
        self.target = (tx, ty)
        self.flight_len = int(36 - 22 * power)
        self.flight = 0
        self.flying = True
        _name, read, delay, _pace, _time, _miss, _hint = LEVELS[self.level]
        self.delay = delay
        if random.random() < read:
            self.dive = (tx + random.uniform(-9, 9), ty + random.uniform(-6, 6))
        else:
            self.dive = random.choice(CPU_SPOTS)

    def _kick_cpu(self):
        self.flight_len = LEVELS[self.level][4]
        self.flight = 0
        self.flying = True

    def _dive_to(self, x, y):
        if self.phase == "play" and self.turn == "cpu" and self.flying and self.dive is None:
            self.dive = (_clamp(x, GOAL_L + 7, GOAL_R - 7), _clamp(y, GOAL_TOP + 7, GOAL_BOT - 7))
            self.delay = 0

    def _outcome(self):
        """'goal', 'save', 'post' or 'miss' once the ball arrives."""
        x, y = self.ball
        if x < GOAL_L - 2.5 or x > GOAL_R + 2.5 or y < GOAL_TOP - 2.5:
            return "miss"
        if x < GOAL_L + 2 or x > GOAL_R - 2 or y < GOAL_TOP + 2:
            return "post"
        reach = 1.0 if self.turn == "you" else 1.2  # your gloves are a bit bigger
        dx = (x - self.keeper[0]) / (11.0 * reach)
        dy = (y - self.keeper[1]) / (12.0 * reach)
        return "save" if dx * dx + dy * dy <= 1.0 else "goal"

    def _judge(self):
        self.flying = False
        outcome = self._outcome()
        scored = outcome == "goal"
        if self.turn == "you":
            self.kicks_you += 1
            self.you += scored
            self.result = {"goal": "GOAL!", "save": "Saved", "post": "Off the post!",
                           "miss": "Over!" if self.ball[1] < GOAL_TOP else "Wide!"}[outcome]
        else:
            self.kicks_cpu += 1
            self.cpu += scored
            self.result = {"goal": "They score", "save": "You save it!",
                           "post": "Off the post!", "miss": "They miss!"}[outcome]
        self.history[self.turn].append(bool(scored))
        self.wait = 65

    def _decided(self):
        if self.kicks_you < 5 or self.kicks_cpu < 5:
            return (self.you > self.cpu + max(0, 5 - self.kicks_cpu)
                    or self.cpu > self.you + max(0, 5 - self.kicks_you))
        return self.kicks_you == self.kicks_cpu and self.you != self.cpu

    def _next(self):
        if self._decided():
            self._finish()
            return
        self.turn = "cpu" if self.turn == "you" else "you"
        self._reset_kick()

    def _finish(self):
        self.phase = "done"
        self.done_wait = 30
        self._put("played", self._n("played") + 1)
        if self.you > self.cpu:
            self._put("wins", self._n("wins") + 1)

    # ----- input -----

    def timer_delay(self):
        if self.phase == "play" or self.done_wait:
            return 16
        return None

    def _set_aim(self, x, y):
        self.aim = (_clamp(x, GOAL_L - 4, GOAL_R + 4), _clamp(y, GOAL_TOP - 3, GOAL_BOT - 3))

    def _can_shoot(self):
        return self.phase == "play" and self.turn == "you" and not self.flying and not self.wait

    def _charge(self):
        if self._can_shoot() and not self.charging:
            self.charging = True
            self.power = 0.0
            self.power_way = 1

    def _release(self):
        if self.charging and self._can_shoot():
            self.charging = False
            self._shoot(self.aim[0], self.aim[1], self.power)

    def on_motion(self, x, y, width, height):
        if self.phase == "play" and self.turn == "you" and not self.flying and not self.wait:
            self._set_aim(x, y)
        return False

    def on_press(self, x, y, width, height, button=1):
        if self.phase == "home":
            for index in range(4):
                rx, ry, rw, rh = self._home_rect(index)
                if rx <= x <= rx + rw and ry <= y <= ry + rh:
                    if index == 0:
                        step = -1 if x < width / 2 else 1
                        self._put("team", (self._team() + step) % len(CLUBS))
                    else:
                        self._start(index - 1)
                    return
            return
        if self.phase == "done":
            if not self.done_wait:
                self.phase = "home"
            return
        if self.turn == "cpu":
            self._dive_to(x, y)
        elif self._can_shoot():
            self._set_aim(x, y)
            self._charge()

    def on_button_release(self, x, y, width, height, button=1):
        self._release()

    def on_key(self, keyval):
        if self.phase == "done":
            if keyval in KEYS_FIRE and not self.done_wait:
                self.phase = "home"
            return
        if self.phase != "play":
            return
        if self.turn == "cpu":
            if keyval in KEYS_LEFT:
                self._dive_to(GOAL_L + 10, 40)
            elif keyval in KEYS_RIGHT:
                self._dive_to(GOAL_R - 10, 40)
            elif keyval in KEYS_UP:
                self._dive_to(100, GOAL_TOP + 8)
            elif keyval in KEYS_DOWN or keyval in KEYS_FIRE:
                self._dive_to(100, GOAL_BOT - 8)
            return
        x, y = self.aim
        if keyval in KEYS_LEFT:
            self._set_aim(x - 7, y)
        elif keyval in KEYS_RIGHT:
            self._set_aim(x + 7, y)
        elif keyval in KEYS_UP:
            self._set_aim(x, y - 5)
        elif keyval in KEYS_DOWN:
            self._set_aim(x, y + 5)
        elif keyval in KEYS_FIRE:
            self._charge()

    def on_release(self, keyval):
        if keyval in KEYS_FIRE:
            self._release()

    def on_blur(self):
        self.charging = False
        self.power = 0.0
        self.last = None

    # ----- physics -----

    def on_timeout(self):
        now = time.monotonic()
        gap = DT if self.last is None else now - self.last
        self.last = now
        self.acc = min(self.acc + gap, 0.08)
        steps = 0
        while self.acc >= DT and steps < 3:
            self.acc -= DT
            self._step()
            steps += 1

    def _step(self):
        if self.done_wait:
            self.done_wait -= 1
        if self.phase != "play":
            return
        if self.charging:
            self.power += 0.02 * self.power_way
            if self.power >= 1.0 or self.power <= 0.0:
                self.power = _clamp(self.power, 0.0, 1.0)
                self.power_way = -self.power_way
        if self.ready:
            self.ready -= 1
            if not self.ready:
                self._kick_cpu()
            return
        if self.dive is not None and (self.flying or self.wait > 45):
            if self.delay:
                self.delay -= 1
            else:
                pace = LEVELS[self.level][3] if self.turn == "you" else 3.2
                dx, dy = self.dive[0] - self.keeper[0], self.dive[1] - self.keeper[1]
                dist = hypot(dx, dy)
                move = min(pace, dist)
                if dist:
                    self.keeper[0] += dx / dist * move
                    self.keeper[1] += dy / dist * move
        if self.flying:
            self.flight += 1
            t = min(1.0, self.flight / self.flight_len)
            self.ball = [SPOT[0] + (self.target[0] - SPOT[0]) * t, SPOT[1] + (self.target[1] - SPOT[1]) * t]
            if t >= 1.0:
                self._judge()
            return
        if self.wait:
            self.wait -= 1
            if not self.wait:
                self._next()

    # ----- drawing -----

    def hud(self):
        if self.phase in ("play", "done"):
            return f"{self.you}-{self.cpu}"
        return f"Won {self._n('wins')}"

    def menu_line(self):
        wins = self._n("wins")
        return f"Won {wins}" if wins else "Best of 5"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*GRASS)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        if self.phase == "home":
            self._draw_home(cr, width, height)
            return
        self._draw_pitch(cr, width, height)
        if self.phase == "done":
            scrim(cr, width, height)
            title = "You win!" if self.you > self.cpu else "CPU wins"
            text(cr, title, 8, height / 2 - 18, width - 16, 16, 13, INK, weight="bold")
            text(cr, f"{self.you} - {self.cpu}", 8, height / 2 + 2, width - 16, 14, 11, GOLD, weight="bold")
            text(cr, "Tap to continue", 8, height - 18, width - 16, 12, 8, MUTED)

    def _draw_home(self, cr, width, height):
        text(cr, "Penalties", 8, 3, width - 16, 15, 12, INK, weight="bold")
        name, fill, stripe = CLUBS[self._team()]
        for index, label in enumerate((name,) + tuple(level[0] for level in LEVELS)):
            x, y, w, h = self._home_rect(index)
            fill_round(cr, x, y, w, h, 4, CARD)
            text(cr, label, x, y, w, h, 9, GOLD if index == 0 else INK, weight="bold")
            if index == 0:
                text(cr, "<", x + 5, y, 10, h, 10, MUTED, align="left")
                text(cr, ">", x + w - 15, y, 10, h, 10, MUTED, align="right")
                for cx, colour in ((x + 22, fill), (x + w - 22, stripe)):
                    cr.new_path()
                    cr.arc(cx, y + h / 2, 3.5, 0, 2 * pi)
                    cr.set_source_rgb(*rgb(colour))
                    cr.fill()

    def _draw_pitch(self, cr, width, height):
        cr.set_source_rgb(*GRASS_DARK)
        cr.rectangle(0, GOAL_BOT + 12, width, 12)
        cr.fill()
        cr.rectangle(0, GOAL_BOT + 36, width, height)
        cr.fill()
        # net
        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(0.6)
        x = GOAL_L + 8
        while x < GOAL_R:
            cr.move_to(x, GOAL_TOP)
            cr.line_to(x, GOAL_BOT)
            x += 8
        y = GOAL_TOP + 7
        while y < GOAL_BOT:
            cr.move_to(GOAL_L, y)
            cr.line_to(GOAL_R, y)
            y += 7
        cr.stroke()
        cr.set_source_rgb(*INK)
        cr.set_line_width(2)
        cr.move_to(GOAL_L, GOAL_BOT)
        cr.line_to(GOAL_L, GOAL_TOP)
        cr.line_to(GOAL_R, GOAL_TOP)
        cr.line_to(GOAL_R, GOAL_BOT)
        cr.stroke()
        cr.set_line_width(1)
        cr.move_to(0, GOAL_BOT)
        cr.line_to(width, GOAL_BOT)
        cr.stroke()

        mine, theirs = CLUBS[self._team()], CLUBS[self.foe]
        keeper_kit, kicker_kit = (theirs, mine) if self.turn == "you" else (mine, theirs)
        self._draw_keeper(cr, keeper_kit)
        if not self.flying and not self.wait:
            self._draw_kicker(cr, kicker_kit)
        t = self.flight / self.flight_len if self.flying or self.wait else 0.0
        cr.new_path()
        cr.arc(self.ball[0], self.ball[1], 3.6 - 1.2 * min(1.0, t), 0, 2 * pi)
        cr.set_source_rgb(*BALL)
        cr.fill()
        cr.new_path()
        cr.arc(self.ball[0], self.ball[1], 1.0, 0, 2 * pi)
        cr.set_source_rgb(*DARK)
        cr.fill()

        if self._can_shoot():
            cr.set_source_rgba(*GOLD, 0.95)
            cr.set_line_width(1)
            cr.new_path()
            cr.arc(self.aim[0], self.aim[1], 3.5, 0, 2 * pi)
            cr.stroke()
            cr.move_to(self.aim[0] - 6, self.aim[1])
            cr.line_to(self.aim[0] + 6, self.aim[1])
            cr.move_to(self.aim[0], self.aim[1] - 6)
            cr.line_to(self.aim[0], self.aim[1] + 6)
            cr.stroke()
            left, wide, top = 50, 100, height - 7
            fill_round(cr, left, top, wide, 5, 2, (0, 0, 0, 0.45))
            fill_round(cr, left + wide * SWEET[0], top, wide * (SWEET[1] - SWEET[0]), 5, 0, (0.4, 0.85, 0.45, 0.75))
            if self.charging:
                cr.set_source_rgb(*INK)
                cr.rectangle(left + wide * self.power - 1, top - 2, 2, 9)
                cr.fill()
        if self.turn == "cpu" and self.phase == "play":
            hint = LEVELS[self.level][6]
            # a tell from the kicker: a faint arrow toward the side they favour
            if self.ready and self.ready < 45 and hint:
                side = self.target[0] - 100
                lean = -1 if side < -15 else 1 if side > 15 else 0
                cr.set_source_rgba(*GOLD, hint)
                cr.set_line_width(1.4)
                cr.move_to(SPOT[0], SPOT[1] - 14)
                cr.line_to(SPOT[0] + lean * 14, SPOT[1] - 24)
                cr.stroke()
            if not self.wait:
                label = "Click to dive!" if self.flying else "You are in goal"
                text(cr, label, 0, height - 12, width, 11, 8, GOLD if self.flying else INK, weight="bold")

        self._dots(cr, self.history["you"], 6, mine)
        self._dots(cr, self.history["cpu"], width - 42, theirs)
        text(cr, f"{self.you} - {self.cpu}", 0, 1, width, 12, 10, INK, weight="bold")
        if self.result:
            text(cr, self.result, 0, 56, width, 14, 12, GOLD, weight="bold")

    def _dots(self, cr, marks, left, kit):
        text(cr, kit[0], left, 1, 40, 8, 6, MUTED, align="left")
        start = max(0, len(marks) - 1) // 5 * 5
        shown = marks[start:]
        for i in range(5):
            cr.new_path()
            cr.arc(left + 3 + i * 8, 13, 2.6, 0, 2 * pi)
            if i < len(shown):
                cr.set_source_rgb(*(GOOD if shown[i] else BAD))
                cr.fill()
            else:
                cr.set_source_rgba(1, 1, 1, 0.4)
                cr.set_line_width(0.8)
                cr.stroke()

    def _draw_keeper(self, cr, kit):
        x, y = self.keeper
        tilt = _clamp(atan2(x - HOME[0], 26), -1.15, 1.15)
        cr.save()
        cr.translate(x, y)
        cr.rotate(tilt)
        cr.set_source_rgb(*SKIN)
        cr.new_path()
        cr.arc(0, -8.5, 3.2, 0, 2 * pi)
        cr.fill()
        fill_round(cr, -4, -5.5, 8, 10, 2, rgb(kit[1]))
        cr.set_source_rgb(*rgb(kit[2]))
        cr.rectangle(-1, -5.5, 2, 10)
        cr.fill()
        cr.set_source_rgb(*DARK)
        cr.rectangle(-3.5, 4.5, 2.5, 6)
        cr.rectangle(1, 4.5, 2.5, 6)
        cr.fill()
        cr.set_source_rgb(*GOLD)
        for side in (-1, 1):  # gloves
            cr.new_path()
            cr.arc(side * 8, -7, 2.3, 0, 2 * pi)
            cr.fill()
        cr.restore()

    def _draw_kicker(self, cr, kit):
        run = self.ready / 75 if self.turn == "cpu" else 0.0
        x, y = SPOT[0] - 9 - run * 14, SPOT[1] - 2 + run * 6
        cr.set_source_rgb(*SKIN)
        cr.new_path()
        cr.arc(x, y - 8, 3.0, 0, 2 * pi)
        cr.fill()
        fill_round(cr, x - 3.5, y - 5, 7, 8, 2, rgb(kit[1]))
        cr.set_source_rgb(*rgb(kit[2]))
        cr.rectangle(x - 1, y - 5, 2, 8)
        cr.fill()
        cr.set_source_rgb(*DARK)
        cr.rectangle(x - 3, y + 3, 2, 5)
        cr.rectangle(x + 1, y + 3, 2, 5)
        cr.fill()


def self_check():
    game = PenaltyGame({"wins": 0})
    game.begin()
    game.ensure(200, 104)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)
    game._start(1)
    # the ball ends up where it was aimed, and a wild shot can miss
    game._shoot(70.0, 26.0, 0.65)
    while game.flying:
        game._step()
    assert abs(game.ball[0] - 70) < 3 and abs(game.ball[1] - 26) < 3
    game._reset_kick()
    game._shoot(GOAL_R - 4, GOAL_TOP + 4, 1.0)
    while game.flying:
        game._step()
    assert game.result != "GOAL!"
    # play whole shootouts to the end, diving on their kicks
    for level in range(3):
        game._start(level)
        for _ in range(20000):
            if game.phase != "play":
                break
            if game._can_shoot():
                game._shoot(random.choice(CPU_SPOTS)[0], 30.0, 0.65)
            elif game.turn == "cpu" and game.flying and game.flight == 6:
                game._dive_to(*game.target)
            game._step()
            game.draw(cairo.Context(surface), 200, 104)
        assert game.phase == "done" and game.you != game.cpu
    assert game.hud() and game.menu_line()
    print("penalty ok")


if __name__ == "__main__":
    self_check()
