"""2048. Arrow keys slide the board. Highest tile and score are kept."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text

BG = rgb("#121214")
EMPTY = rgb("#2a241f")
INK = rgb("#f7f4ef")
DARK = (0.29, 0.25, 0.22)
MUTED = rgb("#d9d3cb")

TILES = {
    2: rgb("#eee4da"),
    4: rgb("#ede0c8"),
    8: rgb("#f2b179"),
    16: rgb("#f59563"),
    32: rgb("#f67c5f"),
    64: rgb("#f65e3b"),
    128: rgb("#edcf72"),
    256: rgb("#edcc61"),
    512: rgb("#edc850"),
    1024: rgb("#edc53f"),
    2048: rgb("#edc22e"),
}
HOT = rgb("#3c2a6e")

ARROWS = {
    Gdk.KEY_Left: "left",
    Gdk.KEY_KP_Left: "left",
    Gdk.KEY_a: "left",
    Gdk.KEY_A: "left",
    Gdk.KEY_Right: "right",
    Gdk.KEY_KP_Right: "right",
    Gdk.KEY_d: "right",
    Gdk.KEY_D: "right",
    Gdk.KEY_Up: "up",
    Gdk.KEY_KP_Up: "up",
    Gdk.KEY_w: "up",
    Gdk.KEY_W: "up",
    Gdk.KEY_Down: "down",
    Gdk.KEY_KP_Down: "down",
    Gdk.KEY_s: "down",
    Gdk.KEY_S: "down",
}
RESTART = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}


def compress(line):
    tiles = [value for value in line if value]
    merged = []
    score = 0
    index = 0
    while index < len(tiles):
        if index + 1 < len(tiles) and tiles[index] == tiles[index + 1]:
            value = tiles[index] * 2
            merged.append(value)
            score += value
            index += 2
        else:
            merged.append(tiles[index])
            index += 1
    merged.extend([0] * (len(line) - len(merged)))
    return merged, score


def _transpose(board):
    return [list(row) for row in zip(*board)]


def move_board(board, direction):
    if direction == "left":
        rows = []
        score = 0
        for row in board:
            merged, gained = compress(row)
            rows.append(merged)
            score += gained
        return rows, score
    if direction == "right":
        flipped = [row[::-1] for row in board]
        moved, score = move_board(flipped, "left")
        return [row[::-1] for row in moved], score
    if direction == "up":
        moved, score = move_board(_transpose(board), "left")
        return _transpose(moved), score
    moved, score = move_board(_transpose(board), "right")
    return _transpose(moved), score


def can_move(board):
    for row in range(4):
        for col in range(4):
            value = board[row][col]
            if value == 0:
                return True
            if col + 1 < 4 and value == board[row][col + 1]:
                return True
            if row + 1 < 4 and value == board[row + 1][col]:
                return True
    return False


class Game2048(Game):
    game_id = "2048"
    title = "2048"
    accent = rgb("#edc22e")

    def begin(self):
        super().begin()
        self.phase = "playing"
        self.score = 0
        self.board = [[0, 0, 0, 0] for _ in range(4)]

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self._build()
        self.started = True
        return True

    def _build(self):
        self.board = [[0, 0, 0, 0] for _ in range(4)]
        self.score = 0
        self.phase = "playing"
        self._spawn()
        self._spawn()

    def _restart(self):
        if not self.started:
            return
        self._build()
        self._act("keep")

    def _spawn(self):
        empty = [(row, col) for row in range(4) for col in range(4) if self.board[row][col] == 0]
        if not empty:
            return
        row, col = random.choice(empty)
        self.board[row][col] = 4 if random.random() < 0.1 else 2

    def _top_tile(self):
        return max(max(row) for row in self.board)

    def _note(self):
        if self.score > int(self.record.get("best_score", 0)):
            self.record["best_score"] = self.score
            self._mark()
        top = self._top_tile()
        if self.score > 0 and top > int(self.record.get("best_tile", 0)):
            self.record["best_tile"] = top
            self._mark()

    def on_key(self, keyval):
        if not self.started:
            return
        if keyval in RESTART and (self.phase != "playing" or keyval in (Gdk.KEY_r, Gdk.KEY_R)):
            self._restart()
            return
        direction = ARROWS.get(keyval)
        if direction is None or self.phase != "playing":
            return
        moved, gained = move_board(self.board, direction)
        if moved == self.board:
            return
        self.board = moved
        self.score += gained
        self._spawn()
        self._note()
        if not can_move(self.board):
            self.phase = "over"

    def on_press(self, x, y, width, height):
        if self.phase != "playing":
            self._restart()

    def hud(self):
        return f"{self.score}   ·   {self._top_tile()}"

    def menu_line(self):
        score = int(self.record.get("best_score", 0))
        tile = int(self.record.get("best_tile", 0))
        if tile:
            return f"Best {score}   ·   {tile}"
        return f"Best {score}"

    def _metrics(self, width, height):
        gap = 2
        side = min(width - 6, height - 6)
        cell = (side - gap * 3) / 4
        board = cell * 4 + gap * 3
        return (width - board) / 2, (height - board) / 2, cell, gap

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        origin_x, origin_y, cell, gap = self._metrics(width, height)
        for row in range(4):
            for col in range(4):
                value = self.board[row][col]
                x = origin_x + col * (cell + gap)
                y = origin_y + row * (cell + gap)
                color = TILES.get(value, HOT if value else EMPTY)
                fill_round(cr, x, y, cell, cell, 4, color)
                if value:
                    fg = DARK if value in (2, 4) else (1, 1, 1)
                    size = cell * (0.40 if value < 100 else 0.32 if value < 1000 else 0.24)
                    text(cr, value, x, y, cell, cell, size, fg, weight="bold")
        if self.phase == "playing":
            return
        scrim(cr, width, height)
        text(cr, "No moves", 4, height / 2 - 20, width - 8, 14, 12, INK, weight="bold")
        text(cr, f"Score {self.score}", 4, height / 2 - 6, width - 8, 12, 9, MUTED)
        text(cr, "Space to retry", 4, height / 2 + 6, width - 8, 12, 9, INK)
