"""Falling blocks. Arrows or WASD move and turn, space drops, C holds a piece."""

import random

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text

COLS = 10
ROWS = 14

BG = rgb("#12141a")
WELL = rgb("#191c25")
GRID = (1, 1, 1, 0.045)
INK = rgb("#f4f4f6")
MUTED = rgb("#9aa3b5")
FLASH = (1, 1, 1, 0.85)
CARD = (0.07, 0.08, 0.11, 0.97)

SHAPES = {
    "I": (4, ((0, 1), (1, 1), (2, 1), (3, 1))),
    "O": (2, ((0, 0), (1, 0), (0, 1), (1, 1))),
    "T": (3, ((1, 0), (0, 1), (1, 1), (2, 1))),
    "S": (3, ((1, 0), (2, 0), (0, 1), (1, 1))),
    "Z": (3, ((0, 0), (1, 0), (1, 1), (2, 1))),
    "J": (3, ((0, 0), (0, 1), (1, 1), (2, 1))),
    "L": (3, ((2, 0), (0, 1), (1, 1), (2, 1))),
}
COLORS = {
    "I": rgb("#6cd0e6"),
    "O": rgb("#f0cf5a"),
    "T": rgb("#b58be0"),
    "S": rgb("#7dcea0"),
    "Z": rgb("#e06a5c"),
    "J": rgb("#6c8be0"),
    "L": rgb("#eca05a"),
}
GRAVITY = (800, 700, 610, 530, 450, 380, 320, 260, 210, 170, 135, 105, 85, 70, 60)
LINE_POINTS = {1: 100, 2: 300, 3: 500, 4: 800}
KICKS = ((0, 0), (-1, 0), (1, 0), (-2, 0), (2, 0), (0, -1))

LEFT = {Gdk.KEY_a, Gdk.KEY_A, Gdk.KEY_Left, Gdk.KEY_KP_Left}
RIGHT = {Gdk.KEY_d, Gdk.KEY_D, Gdk.KEY_Right, Gdk.KEY_KP_Right}
DOWN = {Gdk.KEY_s, Gdk.KEY_S, Gdk.KEY_Down, Gdk.KEY_KP_Down}
TURN = {Gdk.KEY_w, Gdk.KEY_W, Gdk.KEY_Up, Gdk.KEY_KP_Up, Gdk.KEY_x, Gdk.KEY_X}
TURN_BACK = {Gdk.KEY_z, Gdk.KEY_Z}
DROP = {Gdk.KEY_space}
HOLD = {Gdk.KEY_c, Gdk.KEY_C, Gdk.KEY_Shift_L, Gdk.KEY_Shift_R}
AGAIN = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}


def cells(kind, rot):
    size, base = SHAPES[kind]
    out = list(base)
    for _ in range(rot % 4):
        out = [(size - 1 - y, x) for x, y in out]
    return out


class BlocksGame(Game):
    game_id = "blocks"
    title = "Blocks"
    accent = (0.42, 0.8, 0.9)

    def begin(self):
        super().begin()
        self._reset()
        self.phase = "ready"

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.started = True
        return False

    def _reset(self):
        self.board = [[None] * COLS for _ in range(ROWS)]
        self.bag = []
        self.score = 0
        self.lines = 0
        self.level = 1
        self.hold = None
        self.can_hold = True
        self.clearing = []
        self.flash = 0
        self.grace = 0
        self.nudged = False
        self.piece = None
        self.next_kind = self._draw()
        self.phase = "play"
        self._spawn()

    def _draw(self):
        if not self.bag:
            self.bag = list(SHAPES)
            random.shuffle(self.bag)
        return self.bag.pop()

    def _spawn(self, kind=None):
        if kind is None:
            kind = self.next_kind
            self.next_kind = self._draw()
        size = SHAPES[kind][0]
        self.piece = {"kind": kind, "rot": 0, "x": (COLS - size) // 2, "y": 0}
        self.grace = 0
        self.nudged = False
        self.can_hold = True
        if not self._fits(self.piece):
            self._finish()

    def _fits(self, piece, dx=0, dy=0, rot=None):
        turn = piece["rot"] if rot is None else rot
        for cx, cy in cells(piece["kind"], turn):
            x = piece["x"] + cx + dx
            y = piece["y"] + cy + dy
            if x < 0 or x >= COLS or y >= ROWS:
                return False
            if y >= 0 and self.board[y][x] is not None:
                return False
        return True

    def _grounded(self):
        return not self._fits(self.piece, dy=1)

    def _ghost_y(self):
        drop = 0
        while self._fits(self.piece, dy=drop + 1):
            drop += 1
        return self.piece["y"] + drop

    def gravity_ms(self):
        return GRAVITY[min(len(GRAVITY) - 1, self.level - 1)]

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase == "play":
            return self.gravity_ms()
        if self.phase == "clear":
            return 55
        return None

    def on_timeout(self):
        if self.phase == "clear":
            self.flash += 1
            if self.flash >= 6:
                self._remove_rows()
            return
        if self.phase != "play" or self.piece is None:
            return
        if self._fits(self.piece, dy=1):
            self.piece["y"] += 1
            return
        if self.nudged and self.grace < 6:
            self.nudged = False
            self.grace += 1
            return
        self._lock()

    def _lock(self):
        kind = self.piece["kind"]
        above = False
        for cx, cy in cells(kind, self.piece["rot"]):
            x = self.piece["x"] + cx
            y = self.piece["y"] + cy
            if y < 0:
                above = True
                continue
            self.board[y][x] = kind
        self.piece = None
        if above:
            self._finish()
            return
        full = [row for row in range(ROWS) if all(cell is not None for cell in self.board[row])]
        if full:
            self.clearing = full
            self.flash = 0
            self.phase = "clear"
            return
        self._spawn()

    def _remove_rows(self):
        count = len(self.clearing)
        kept = [row for index, row in enumerate(self.board) if index not in self.clearing]
        self.board = [[None] * COLS for _ in range(count)] + kept
        self.score += LINE_POINTS.get(count, 800) * self.level
        self.lines += count
        self.level = 1 + self.lines // 10
        self.clearing = []
        self.phase = "play"
        self._spawn()

    def _finish(self):
        self.phase = "over"
        self.piece = None
        changed = False
        if self.score > int(self.record.get("best_score", 0)):
            self.record["best_score"] = self.score
            changed = True
        if self.lines > int(self.record.get("best_lines", 0)):
            self.record["best_lines"] = self.lines
            changed = True
        if changed:
            self._mark()
        self._act("stop")

    def _shift(self, dx):
        if self._fits(self.piece, dx=dx):
            self.piece["x"] += dx
            if self._grounded():
                self.nudged = True

    def _turn(self, step):
        rot = (self.piece["rot"] + step) % 4
        for kx, ky in KICKS:
            if self._fits(self.piece, dx=kx, dy=ky, rot=rot):
                self.piece["x"] += kx
                self.piece["y"] += ky
                self.piece["rot"] = rot
                if self._grounded():
                    self.nudged = True
                return

    def _hard_drop(self):
        landing = self._ghost_y()
        self.score += 2 * (landing - self.piece["y"])
        self.piece["y"] = landing
        self._lock()

    def _swap_hold(self):
        if not self.can_hold:
            return
        current = self.piece["kind"]
        if self.hold is None:
            self.hold = current
            self._spawn()
        else:
            held = self.hold
            self.hold = current
            self._spawn(held)
        self.can_hold = False

    def _start(self):
        self._reset()
        self._act("arm")

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase == "ready":
            self._start()
            return
        if self.phase == "over":
            if keyval in AGAIN:
                self._start()
            return
        if self.phase != "play" or self.piece is None:
            return
        if keyval in LEFT:
            self._shift(-1)
        elif keyval in RIGHT:
            self._shift(1)
        elif keyval in DOWN:
            if self._fits(self.piece, dy=1):
                self.piece["y"] += 1
                self.score += 1
        elif keyval in TURN:
            self._turn(1)
        elif keyval in TURN_BACK:
            self._turn(-1)
        elif keyval in DROP:
            self._hard_drop()
        elif keyval in HOLD:
            self._swap_hold()

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase in ("ready", "over"):
            self._start()

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "ready":
            return "Any key"
        if self.phase == "over":
            return f"{self.score}"
        return f"L{self.level}  {self.score}"

    def menu_line(self):
        return f"Best {int(self.record.get('best_score', 0))}"

    def _block(self, cr, x, y, size, color, alpha=1.0):
        fill = (*color, alpha) if alpha < 1 else color
        fill_round(cr, x + 0.4, y + 0.4, size - 0.8, size - 0.8, max(1, size * 0.18), fill)
        if alpha >= 1:
            fill_round(cr, x + 1.2, y + 1.0, size - 2.4, max(1, size * 0.2), 0.8, (1, 1, 1, 0.28))

    def _preview(self, cr, kind, x, y, w, h):
        fill_round(cr, x, y, w, h, 3, WELL)
        if kind is None:
            return
        size = 5.4
        pts = cells(kind, 0)
        left = min(cx for cx, _ in pts)
        right = max(cx for cx, _ in pts)
        top = min(cy for _, cy in pts)
        bottom = max(cy for _, cy in pts)
        ox = x + (w - (right - left + 1) * size) / 2 - left * size
        oy = y + (h - (bottom - top + 1) * size) / 2 - top * size
        for cx, cy in pts:
            self._block(cr, ox + cx * size, oy + cy * size, size, COLORS[kind])

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        cell = (height - 4) / ROWS
        bx, by = 8, 2
        bw, bh = cell * COLS, cell * ROWS
        fill_round(cr, bx - 1, by - 1, bw + 2, bh + 2, 3, WELL)
        cr.set_source_rgba(*GRID)
        cr.set_line_width(0.6)
        for col in range(1, COLS):
            cr.move_to(bx + col * cell, by)
            cr.line_to(bx + col * cell, by + bh)
        for row in range(1, ROWS):
            cr.move_to(bx, by + row * cell)
            cr.line_to(bx + bw, by + row * cell)
        cr.stroke()
        for row in range(ROWS):
            for col in range(COLS):
                kind = self.board[row][col]
                if kind is not None:
                    self._block(cr, bx + col * cell, by + row * cell, cell, COLORS[kind])
        if self.piece is not None and self.phase == "play":
            ghost = self._ghost_y()
            kind = self.piece["kind"]
            for cx, cy in cells(kind, self.piece["rot"]):
                x = self.piece["x"] + cx
                y = ghost + cy
                if y >= 0:
                    self._block(cr, bx + x * cell, by + y * cell, cell, COLORS[kind], 0.2)
            for cx, cy in cells(kind, self.piece["rot"]):
                x = self.piece["x"] + cx
                y = self.piece["y"] + cy
                if y >= 0:
                    self._block(cr, bx + x * cell, by + y * cell, cell, COLORS[kind])
        if self.phase == "clear" and self.flash % 2 == 0:
            for row in self.clearing:
                fill_round(cr, bx, by + row * cell, bw, cell, 1, FLASH)
        px = bx + bw + 10
        pw = width - px - 6
        half = (pw - 4) / 2
        text(cr, "Hold", px, 2, half, 10, 7, MUTED)
        text(cr, "Next", px + half + 4, 2, half, 10, 7, MUTED)
        self._preview(cr, self.hold, px, 13, half, 22)
        self._preview(cr, self.next_kind, px + half + 4, 13, half, 22)
        text(cr, "Score", px, 42, pw, 10, 7, MUTED, align="left")
        text(cr, str(self.score), px, 51, pw, 16, 13, INK, weight="bold", align="left")
        text(cr, f"Lines {self.lines}", px, 71, pw, 11, 8, MUTED, align="left")
        text(cr, f"Level {self.level}", px, 83, pw, 11, 8, MUTED, align="left")
        if self.phase in ("ready", "over"):
            scrim(cr, width, height)
            fill_round(cr, 12, 12, width - 24, height - 24, 8, CARD)
        if self.phase == "ready":
            text(cr, "Blocks", 12, 16, width - 24, 22, 15, INK, weight="bold")
            text(cr, "A D  move      W  turn", 12, 42, width - 24, 12, 8, MUTED)
            text(cr, "S  soft drop      Space  drop", 12, 55, width - 24, 12, 8, MUTED)
            text(cr, "C  hold a piece", 12, 68, width - 24, 12, 8, MUTED)
        elif self.phase == "over":
            text(cr, "Over", 12, 16, width - 24, 22, 15, INK, weight="bold")
            text(cr, f"{self.score}", 12, 40, width - 24, 16, 12, INK, weight="bold")
            text(cr, f"{self.lines} lines  ·  best {int(self.record.get('best_score', 0))}", 12, 58, width - 24, 12, 8, MUTED)
            text(cr, "Space to play again", 12, 72, width - 24, 12, 8, MUTED)


def _put(game, kind, rot, x, y):
    game.piece = {"kind": kind, "rot": rot, "x": x, "y": y}


def self_check():
    for kind in SHAPES:
        for rot in range(4):
            assert len(set(cells(kind, rot))) == 4
        assert cells(kind, 4) == cells(kind, 0)
    game = BlocksGame({"best_score": 0, "best_lines": 0})
    game.begin()
    game.ensure(200, 104)
    assert game.started and game.phase == "ready"
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)
    game.on_key(Gdk.KEY_a)
    assert game.phase == "play" and game.piece is not None

    seen = []
    game.bag = []
    for _ in range(14):
        seen.append(game._draw())
    assert sorted(seen[:7]) == sorted(SHAPES) and sorted(seen[7:]) == sorted(SHAPES)

    _put(game, "T", 0, 3, 0)
    x = game.piece["x"]
    game.on_key(Gdk.KEY_Left)
    assert game.piece["x"] == x - 1
    for _ in range(12):
        game.on_key(Gdk.KEY_Left)
    assert game.piece["x"] >= 0 and all(game.piece["x"] + cx >= 0 for cx, _ in cells("T", game.piece["rot"]))
    game.on_key(Gdk.KEY_Up)
    assert game.piece["rot"] == 1
    assert all(0 <= game.piece["x"] + cx < COLS for cx, _ in cells("T", 1))
    before = game.score
    game.on_key(Gdk.KEY_s)
    assert game.score == before + 1

    held = game.piece["kind"]
    game.on_key(Gdk.KEY_c)
    assert game.hold == held and game.can_hold is False
    second = game.piece["kind"]
    game.on_key(Gdk.KEY_c)
    assert game.hold == held and game.piece["kind"] == second

    game.board = [[None] * COLS for _ in range(ROWS)]
    for col in range(4, COLS):
        game.board[ROWS - 1][col] = "O"
    _put(game, "I", 0, 0, ROWS - 2)
    assert game._fits(game.piece) and game._grounded()
    game.score = 0
    game.lines = 0
    game.level = 1
    game._lock()
    assert game.phase == "clear" and game.clearing == [ROWS - 1]
    for _ in range(6):
        game.on_timeout()
    assert game.phase == "play" and game.lines == 1 and game.score == 100
    assert all(cell is None for row in game.board for cell in row)

    game.board = [[None] * COLS for _ in range(ROWS)]
    _put(game, "I", 1, 3, 0)
    start = game.score
    game._hard_drop()
    assert game.board[ROWS - 1][5] == "I" and game.score > start and game.phase == "play"

    game.lines = 29
    game.level = 3
    assert game.gravity_ms() < GRAVITY[0]
    game.board = [[None] * COLS for _ in range(ROWS)]
    for row in range(ROWS):
        for col in range(COLS):
            game.board[row][col] = "Z" if col != 9 else None
    game.score = 500
    game._spawn("O")
    assert game.phase == "over" and game.record["best_score"] == 500
    game.draw(cairo.Context(surface), 200, 104)
    game.on_key(Gdk.KEY_space)
    assert game.phase == "play" and game.score == 0

    for level in range(1, 40):
        game.level = level
        assert 50 <= game.gravity_ms() <= 800
    game.phase = "play"
    game.draw(cairo.Context(surface), 200, 104)
    print("blocks ok")
