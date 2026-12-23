"""Mini Golf. Drag back anywhere and let go. Nine holes, fewest strokes wins.

Sand slows the ball, water costs a stroke, and some blocks move.
Right click cancels a shot.
"""

import time
from math import cos, hypot, pi, sin

import cairo

from .base import Game
from .paint import fill_round, rgb, text

DT = 1 / 60
GRASS = rgb("#2f9a4a")
GRASS_DARK = rgb("#247a3a")
SAND = rgb("#d8c27a")
WALL = rgb("#6b4a2a")
INK = rgb("#f4f4f6")
MUTED = (1, 1, 1, 0.72)
CARD = (0.04, 0.1, 0.07, 0.86)
GOLD = rgb("#f6c945")
BALL = rgb("#f7f4ec")
HOLE = rgb("#102018")
WATER = rgb("#2f7fd0")
MOVER = rgb("#d9534f")
MAX_STROKES = 8

# Each hole: tee, cup, par, walls (x, y, w, h), sand, water, movers.
# A mover is (x, y, w, h, axis, reach, period in frames).
HOLES = (
    ((28, 78), (168, 28), 2, ((70, 40, 8, 50),), (), (), ()),
    ((24, 30), (170, 74), 3, ((60, 20, 90, 7), (90, 55, 8, 40)), ((120, 30, 28, 16),), (), ()),
    ((30, 52), (160, 52), 2, ((80, 18, 8, 22), (80, 70, 8, 22)), (), (), ((122, 42, 7, 24, 1, 20, 150),)),
    ((26, 24), (150, 80), 3, ((50, 40, 100, 7), (100, 47, 7, 36)), ((40, 60, 24, 18),), (), ()),
    ((24, 57), (176, 57), 2, (), (), ((76, 16, 40, 30), (76, 70, 40, 28)), ()),
    ((22, 80), (172, 22), 3, ((48, 18, 7, 55), (100, 40, 7, 55), (140, 18, 7, 40)), (), (), ()),
    ((26, 28), (172, 84), 3, ((64, 16, 8, 46), (128, 52, 8, 46)), (), ((88, 66, 26, 20),), ()),
    ((24, 57), (174, 57), 3, ((150, 36, 6, 14), (150, 66, 6, 14)), ((40, 20, 24, 16),), (),
     ((64, 42, 7, 30, 1, 24, 180), (112, 42, 7, 30, 1, 24, 140))),
    ((30, 52), (168, 30), 4, ((70, 20, 8, 64), (110, 36, 8, 60), (145, 18, 8, 36)), ((78, 70, 26, 16),), (), ()),
)
BALL_R = 2.5
HOLE_R = 4.2


def _clamp(value, low, high):
    return max(low, min(high, value))


class GolfGame(Game):
    game_id = "golf"
    title = "Mini Golf"
    accent = (0.35, 0.78, 0.45)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.hole = 0
        self.strokes = 0
        self.total = 0
        self.card = []
        self.ball = [0.0, 0.0]
        self.vel = [0.0, 0.0]
        self.aim = None
        self.dragging = False
        self.sink = 0
        self.last = None
        self.acc = 0.0
        self.note = ""
        self.tick = 0
        self.wet = 0
        self.last_spot = [0.0, 0.0]
        self.fx = []

    def ensure(self, width, height):
        if width < 80 or height < 60:
            return False
        self.width = width
        self.height = height
        if self.started:
            return False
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

    def _start(self):
        self.hole = 0
        self.total = 0
        self.card = []
        self.phase = "play"
        self._tee()
        self._act("arm")

    def _tee(self):
        tee = HOLES[self.hole][0]
        self.ball = [float(tee[0]), float(tee[1])]
        self.last_spot = list(self.ball)
        self.vel = [0.0, 0.0]
        self.strokes = 0
        self.sink = 0
        self.wet = 0
        self.aim = None
        self.dragging = False
        self.fx = []
        self.note = ""

    def timer_delay(self):
        if self.phase in ("play", "sunk"):
            return 16
        return None

    def on_press(self, x, y, width, height, button=1):
        if button == 3:
            self.dragging = False
            self.aim = None
            return
        if self.phase == "home":
            self._start()
            return
        if self.phase == "done":
            self.phase = "home"
            return
        if not self._ready():
            return
        # drag from anywhere, so a ball by the edge can still be pulled back
        self.dragging = True
        self.anchor = (x, y)
        self.aim = (x, y)

    def _ready(self):
        return self.phase == "play" and not self.wet and hypot(*self.vel) <= 0.15

    def _shot(self):
        """Velocity the current drag would give, or None for a drag too short to count."""
        if self.aim is None:
            return None
        dx = self.anchor[0] - self.aim[0]
        dy = self.anchor[1] - self.aim[1]
        dist = hypot(dx, dy)
        power = min(4.2, dist * 0.075)
        if power < 0.25:
            return None
        return [dx / dist * power, dy / dist * power]

    def on_motion(self, x, y, width, height):
        if self.dragging:
            self.aim = (x, y)
            return True
        return False

    def on_button_release(self, x, y, width, height, button=1):
        if not self.dragging:
            return
        self.aim = (x, y)
        shot = self._shot()
        self.dragging = False
        self.aim = None
        if shot and self._ready():
            self.last_spot = list(self.ball)
            self.vel = shot
            self.strokes += 1
            self.note = ""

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
        self.tick += 1
        for p in self.fx:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
        self.fx = [p for p in self.fx if p[4] > 0]
        if self.phase == "sunk":
            self.sink -= 1
            if self.sink <= 0:
                self._advance()
            return
        if self.phase != "play":
            return
        if self.wet:
            self.wet -= 1
            if not self.wet:
                self.ball = list(self.last_spot)
                self.note = ""
                self._check_limit()
            return
        self._hit_movers()
        if hypot(*self.vel) < 0.04:
            if self.vel != [0.0, 0.0]:
                self.vel = [0.0, 0.0]
                self._check_limit()
            return
        self.ball[0] += self.vel[0]
        self.ball[1] += self.vel[1]
        drag = 0.94 if self._inside(HOLES[self.hole][4]) else 0.982
        self.vel[0] *= drag
        self.vel[1] *= drag
        self._walls()
        if self._inside(HOLES[self.hole][5]):
            self.vel = [0.0, 0.0]
            self.strokes += 1
            self.wet = 50
            self.note = "Splash! +1"
            self._spray((0.7, 0.85, 1.0))
            return
        cup = HOLES[self.hole][1]
        if hypot(self.ball[0] - cup[0], self.ball[1] - cup[1]) < HOLE_R and hypot(*self.vel) < 2.4:
            self.ball = [float(cup[0]), float(cup[1])]
            self.vel = [0.0, 0.0]
            self.dragging = False
            self.phase = "sunk"
            self.sink = 55
            over = self.strokes - HOLES[self.hole][2]
            if self.strokes == 1:
                self.note = "Hole in one!"
            else:
                self.note = {-2: "Eagle!", -1: "Birdie!", 0: "Par"}.get(over, f"+{over}" if over > 0 else "Eagle!")
            self._spray(GOLD)

    def _advance(self):
        self.card.append(self.strokes)
        self.total += self.strokes
        self.hole += 1
        if self.hole >= len(HOLES):
            self.phase = "done"
            best = self._n("best9")
            if best == 0 or self.total < best:
                self._put("best9", self.total)
            self._put("rounds", self._n("rounds") + 1)
            self._act("stop")
        else:
            self.phase = "play"
            self._tee()

    def _check_limit(self):
        if self.strokes >= MAX_STROKES:
            self.phase = "sunk"
            self.sink = 55
            self.note = "Pick up - next hole"

    def _spray(self, colour):
        for i in range(14):
            angle = i * pi / 7
            self.fx.append([self.ball[0], self.ball[1], cos(angle) * 0.6, sin(angle) * 0.6, 26, colour])

    def _mover_rects(self, tick):
        for x, y, w, h, axis, reach, period in HOLES[self.hole][6]:
            shift = sin(tick * 2 * pi / period) * reach
            yield (x + shift, y, w, h) if axis == 0 else (x, y + shift, w, h)

    def _hit_movers(self):
        """A moving block always knocks the ball out sideways, clear of its path.

        Pushing the ball along the way the block travels could pin it against the
        edge of the course, or shove it again and again so you never got a shot.
        """
        for (x, y, w, h), mover in zip(self._mover_rects(self.tick), HOLES[self.hole][6]):
            near_x, near_y = _clamp(self.ball[0], x, x + w), _clamp(self.ball[1], y, y + h)
            if hypot(self.ball[0] - near_x, self.ball[1] - near_y) >= BALL_R:
                continue
            across = 0 if mover[4] == 1 else 1  # the direction the block does not move in
            low, size = (x, w) if across == 0 else (y, h)
            side = -1 if self.ball[across] < low + size / 2 else 1
            self.ball[across] = low - BALL_R - 0.1 if side < 0 else low + size + BALL_R + 0.1
            self.vel[across] = side * max(abs(self.vel[across]) * 0.7, 0.55)

    def _inside(self, areas):
        return any(x <= self.ball[0] <= x + w and y <= self.ball[1] <= y + h for x, y, w, h in areas)

    def _walls(self):
        # course bounds
        if self.ball[0] < 8 + BALL_R:
            self.ball[0] = 8 + BALL_R
            self.vel[0] = abs(self.vel[0]) * 0.7
        elif self.ball[0] > self.width - 8 - BALL_R:
            self.ball[0] = self.width - 8 - BALL_R
            self.vel[0] = -abs(self.vel[0]) * 0.7
        if self.ball[1] < 16 + BALL_R:
            self.ball[1] = 16 + BALL_R
            self.vel[1] = abs(self.vel[1]) * 0.7
        elif self.ball[1] > self.height - 6 - BALL_R:
            self.ball[1] = self.height - 6 - BALL_R
            self.vel[1] = -abs(self.vel[1]) * 0.7
        for x, y, w, h in HOLES[self.hole][3]:
            self._hit_box(x, y, w, h)

    def _hit_box(self, x, y, w, h):
        cx = _clamp(self.ball[0], x, x + w)
        cy = _clamp(self.ball[1], y, y + h)
        dx, dy = self.ball[0] - cx, self.ball[1] - cy
        dist = hypot(dx, dy)
        if dist >= BALL_R:
            return
        if dist < 0.01:
            # centre of the wall: push out the short way
            left, right = self.ball[0] - x, x + w - self.ball[0]
            top, bot = self.ball[1] - y, y + h - self.ball[1]
            nearest = min(left, right, top, bot)
            if nearest == left:
                self.ball[0] = x - BALL_R
                self.vel[0] = -abs(self.vel[0]) * 0.7
            elif nearest == right:
                self.ball[0] = x + w + BALL_R
                self.vel[0] = abs(self.vel[0]) * 0.7
            elif nearest == top:
                self.ball[1] = y - BALL_R
                self.vel[1] = -abs(self.vel[1]) * 0.7
            else:
                self.ball[1] = y + h + BALL_R
                self.vel[1] = abs(self.vel[1]) * 0.7
            return
        nx, ny = dx / dist, dy / dist
        self.ball[0] = cx + nx * BALL_R
        self.ball[1] = cy + ny * BALL_R
        closing = self.vel[0] * nx + self.vel[1] * ny
        if closing < 0:
            self.vel[0] -= 1.7 * closing * nx
            self.vel[1] -= 1.7 * closing * ny

    def hud(self):
        if self.phase in ("play", "sunk"):
            return f"Hole {self.hole + 1}  {self.strokes}"
        if self.phase == "done":
            return str(self.total)
        best = self._n("best9")
        return f"Best {best}" if best else "9 holes"

    def menu_line(self):
        best = self._n("best9")
        return f"Best {best}" if best else "9 holes"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*GRASS)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if self.phase == "home":
            text(cr, "Mini Golf", 8, 12, width - 16, 18, 14, INK, weight="bold")
            text(cr, "Drag back and let go", 8, 38, width - 16, 12, 8, MUTED)
            text(cr, "Nine holes. Water costs a stroke.", 8, 52, width - 16, 12, 8, MUTED)
            best = self._n("best9")
            text(cr, f"Best {best}  -  tap to play" if best else "Tap to tee off", 8, 74, width - 16, 12, 9, GOLD)
            return
        if self.phase == "done":
            self._draw_card(cr, width, height)
            return
        self._draw_hole(cr, width, height)

    def _draw_card(self, cr, width, height):
        par = sum(hole[2] for hole in HOLES)
        over = self.total - par
        verdict = "Level par" if not over else f"{over:+d} to par"
        text(cr, "Scorecard", 8, 4, width - 16, 14, 11, INK, weight="bold")
        cell = (width - 16) / len(HOLES)
        for i, strokes in enumerate(self.card):
            x = 8 + i * cell
            colour = GOLD if strokes < HOLES[i][2] else INK if strokes == HOLES[i][2] else (1.0, 0.62, 0.55)
            fill_round(cr, x + 1, 22, cell - 2, 40, 3, CARD)
            text(cr, str(i + 1), x, 23, cell, 10, 6.5, MUTED)
            text(cr, str(HOLES[i][2]), x, 35, cell, 10, 7, MUTED)
            text(cr, str(strokes), x, 48, cell, 12, 9, colour, weight="bold")
        text(cr, f"{self.total} strokes  ({verdict})", 8, 68, width - 16, 14, 10, GOLD, weight="bold")
        text(cr, "Tap for home", 8, 86, width - 16, 12, 8, MUTED)

    def _draw_hole(self, cr, width, height):
        cr.set_source_rgb(*GRASS_DARK)
        cr.rectangle(6, 14, width - 12, height - 18)
        cr.fill()
        _tee, cup, par, walls, sands, waters, _movers = HOLES[self.hole]
        for x, y, w, h in waters:
            fill_round(cr, x, y, w, h, 4, WATER)
        for x, y, w, h in sands:
            fill_round(cr, x, y, w, h, 3, SAND)
        for x, y, w, h in walls:
            fill_round(cr, x, y, w, h, 1.5, WALL)
        for x, y, w, h in self._mover_rects(self.tick):
            fill_round(cr, x, y, w, h, 1.5, MOVER)
        cr.new_path()
        cr.arc(cup[0], cup[1], HOLE_R, 0, 2 * pi)
        cr.set_source_rgb(*HOLE)
        cr.fill()
        cr.set_source_rgb(*INK)
        cr.set_line_width(1)
        cr.move_to(cup[0], cup[1])
        cr.line_to(cup[0], cup[1] - 12)
        cr.stroke()
        cr.rectangle(cup[0], cup[1] - 12, 7, 4)
        cr.set_source_rgb(*GOLD)
        cr.fill()
        shot = self._shot() if self.dragging else None
        if shot:
            self._draw_preview(cr, shot)
        if not self.wet:
            cr.new_path()
            cr.arc(self.ball[0], self.ball[1], BALL_R, 0, 2 * pi)
            cr.set_source_rgb(*BALL)
            cr.fill()
        for px, py, _vx, _vy, life, colour in self.fx:
            cr.set_source_rgba(*colour, min(1.0, life / 12))
            cr.rectangle(px, py, 1.6, 1.6)
            cr.fill()
        text(cr, f"Hole {self.hole + 1}/{len(HOLES)}   Par {par}   Shots {self.strokes}", 8, 1, width - 16, 12, 7.5, INK, align="left")
        if self.note:
            text(cr, self.note, 0, height / 2 - 8, width, 12, 10, GOLD, weight="bold")

    def _draw_preview(self, cr, shot):
        """Dots for the first part of the roll, including the bounces off walls."""
        ball, vel = list(self.ball), list(self.vel)
        self.vel = list(shot)
        power = hypot(*shot) / 4.2
        cr.set_source_rgba(1.0, 1.0 - 0.6 * power, 1.0 - power, 0.9)
        for step in range(1, 25):
            self.ball[0] += self.vel[0]
            self.ball[1] += self.vel[1]
            self.vel[0] *= 0.982
            self.vel[1] *= 0.982
            self._walls()
            if step % 3 == 0:
                cr.new_path()
                cr.arc(self.ball[0], self.ball[1], 0.9, 0, 2 * pi)
                cr.fill()
        self.ball, self.vel = ball, vel
        fill_round(cr, self.width - 46, 4, 40, 4, 2, (0, 0, 0, 0.35))
        fill_round(cr, self.width - 46, 4, 40 * power, 4, 2, GOLD)


def self_check():
    game = GolfGame({})
    game.begin()
    game.ensure(200, 104)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)
    game._start()
    for hole in range(len(HOLES)):
        game.hole = hole
        game._tee()
        game.on_press(100, 60, 200, 104)
        game.on_motion(80, 50, 200, 104)
        game.draw(cairo.Context(surface), 200, 104)
        game.on_button_release(80, 50, 200, 104)
        assert game.strokes == 1
        for _ in range(400):
            game._step()
            assert 0 < game.ball[0] < 200 and 0 < game.ball[1] < 104
    # a ball left in a moving block's path is knocked clear and can be played again
    for hole, spec in enumerate(HOLES):
        for x, y, w, h, _axis, reach, _period in spec[6]:
            for spot in (y - reach + 3, y + h / 2, y + h + reach - 3):
                game.hole = hole
                game._tee()
                game.ball = [x + w / 2, float(spot)]
                for _ in range(600):
                    game._step()
                resting = list(game.ball)
                for _ in range(300):
                    game._step()
                assert game.ball == resting and game._ready()
    # a drop in the cup finishes the round
    game.hole = len(HOLES) - 1
    game._tee()
    game.phase = "play"
    cup = HOLES[game.hole][1]
    game.ball = [cup[0] + 1.0, float(cup[1])]
    game.vel = [0.2, 0.0]
    game.strokes = 2
    game._step()
    assert game.phase == "sunk"
    for _ in range(60):
        game._step()
    assert game.phase == "done" and game._n("best9")
    game.draw(cairo.Context(surface), 200, 104)
    print("golf ok")

if __name__ == "__main__":
    self_check()
