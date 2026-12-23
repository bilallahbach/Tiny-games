"""Snake on a tiny grid. Walls and your own tail end the run."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text

BG = rgb("#121214")
HEAD = rgb("#d8ffe8")
BODY = rgb("#3dd68c")
FOOD = rgb("#ff5d73")
INK = rgb("#f4f4f6")
MUTED = rgb("#c8c8d0")

ARROWS = {
    Gdk.KEY_Left: (-1, 0),
    Gdk.KEY_KP_Left: (-1, 0),
    Gdk.KEY_a: (-1, 0),
    Gdk.KEY_A: (-1, 0),
    Gdk.KEY_Right: (1, 0),
    Gdk.KEY_KP_Right: (1, 0),
    Gdk.KEY_d: (1, 0),
    Gdk.KEY_D: (1, 0),
    Gdk.KEY_Up: (0, -1),
    Gdk.KEY_KP_Up: (0, -1),
    Gdk.KEY_w: (0, -1),
    Gdk.KEY_W: (0, -1),
    Gdk.KEY_Down: (0, 1),
    Gdk.KEY_KP_Down: (0, 1),
    Gdk.KEY_s: (0, 1),
    Gdk.KEY_S: (0, 1),
}
RESTART = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}


class SnakeGame(Game):
    game_id = "snake"
    title = "Snake"
    accent = BODY

    def begin(self):
        super().begin()
        self.phase = "playing"
        self.score = 0
        self.queue = []

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self._build(width, height)
        self.started = True
        return True

    def _build(self, width, height):
        self.board_w = width
        self.board_h = height
        self.cell = 8
        self.cols = max(8, width // self.cell)
        self.rows = max(6, height // self.cell)
        self.origin_x = (width - self.cols * self.cell) // 2
        self.origin_y = (height - self.rows * self.cell) // 2
        cx = self.cols // 2
        cy = self.rows // 2
        self.snake = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]
        self.direction = (1, 0)
        self.queue = []
        self.score = 0
        self.phase = "playing"
        self._place_food()
        self._note_best()

    def _place_food(self):
        occupied = set(self.snake)
        open_cells = [
            (x, y)
            for x in range(self.cols)
            for y in range(self.rows)
            if (x, y) not in occupied
        ]
        if not open_cells:
            self.food = None
            self.phase = "won"
            self._note_best()
            return
        self.food = random.choice(open_cells)

    @property
    def level(self):
        return 1 + self.score // 5

    @property
    def delay_ms(self):
        return max(60, 180 - (self.level - 1) * 16)

    def timer_delay(self):
        if self.started and self.phase == "playing":
            return self.delay_ms
        return None

    def _restart(self):
        if not self.started:
            return
        self._build(self.board_w, self.board_h)
        self._act("arm")

    def on_key(self, keyval):
        if keyval in RESTART and (self.phase != "playing" or keyval in (Gdk.KEY_r, Gdk.KEY_R)):
            self._restart()
            return
        if self.phase != "playing":
            return
        direction = ARROWS.get(keyval)
        if direction is None:
            return
        last = self.queue[-1] if self.queue else self.direction
        if direction[0] + last[0] == 0 and direction[1] + last[1] == 0:
            return
        if len(self.queue) < 2:
            self.queue.append(direction)

    def on_press(self, x, y, width, height):
        if self.phase != "playing":
            self._restart()

    def on_timeout(self):
        if self.started and self.phase == "playing":
            self._step()

    def _step(self):
        if self.queue:
            self.direction = self.queue.pop(0)
        dx, dy = self.direction
        hx, hy = self.snake[0]
        nx, ny = hx + dx, hy + dy
        if nx < 0 or ny < 0 or nx >= self.cols or ny >= self.rows:
            self.phase = "dead"
            self._note_best()
            return
        will_eat = self.food == (nx, ny)
        body = self.snake if will_eat else self.snake[:-1]
        if (nx, ny) in body:
            self.phase = "dead"
            self._note_best()
            return
        self.snake.insert(0, (nx, ny))
        if will_eat:
            self.score += 1
            self._note_best()
            self._place_food()
        else:
            self.snake.pop()

    def _note_best(self):
        if self.score > int(self.record.get("best_score", 0)):
            self.record["best_score"] = self.score
            self._mark()
        if self.level > int(self.record.get("best_level", 1)):
            self.record["best_level"] = self.level
            self._mark()

    def hud(self):
        return f"{self.score}   Lv {self.level}"

    def menu_line(self):
        score = int(self.record.get("best_score", 0))
        level = int(self.record.get("best_level", 1))
        return f"Best {score}   ·   Lv {level}"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        for index, (x, y) in enumerate(self.snake):
            px = self.origin_x + x * self.cell + 1
            py = self.origin_y + y * self.cell + 1
            fill_round(cr, px, py, self.cell - 2, self.cell - 2, 2, HEAD if index == 0 else BODY)
        if self.food is not None:
            fx, fy = self.food
            cx = self.origin_x + fx * self.cell + self.cell / 2
            cy = self.origin_y + fy * self.cell + self.cell / 2
            cr.set_source_rgb(*FOOD)
            cr.arc(cx, cy, self.cell * 0.32, 0, 6.2832)
            cr.fill()
        if self.phase == "playing":
            return
        scrim(cr, width, height)
        title = "Board clear" if self.phase == "won" else "Crashed"
        text(cr, title, 4, height / 2 - 22, width - 8, 16, 12, INK, weight="bold")
        text(cr, f"Score {self.score}   ·   Lv {self.level}", 4, height / 2 - 6, width - 8, 14, 9, MUTED)
        text(cr, "Space to retry", 4, height / 2 + 8, width - 8, 14, 9, INK)
