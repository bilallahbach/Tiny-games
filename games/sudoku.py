"""A 9×9 puzzle. Click a cell, then type a digit."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import rgb, text

BG = rgb("#121214")
LINE = rgb("#2c3344")
THICK = rgb("#8ea0c0")
GIVEN = rgb("#f4f4f6")
ENTRY = rgb("#7ec8ff")
BAD = rgb("#e07a6a")
PICK = rgb("#243044")
SAME = rgb("#1c2433")

DIGITS = {
    Gdk.KEY_1: 1, Gdk.KEY_2: 2, Gdk.KEY_3: 3, Gdk.KEY_4: 4, Gdk.KEY_5: 5,
    Gdk.KEY_6: 6, Gdk.KEY_7: 7, Gdk.KEY_8: 8, Gdk.KEY_9: 9,
    Gdk.KEY_KP_1: 1, Gdk.KEY_KP_2: 2, Gdk.KEY_KP_3: 3, Gdk.KEY_KP_4: 4,
    Gdk.KEY_KP_5: 5, Gdk.KEY_KP_6: 6, Gdk.KEY_KP_7: 7, Gdk.KEY_KP_8: 8, Gdk.KEY_KP_9: 9,
}
CLEAR = {Gdk.KEY_0, Gdk.KEY_KP_0, Gdk.KEY_BackSpace, Gdk.KEY_Delete, Gdk.KEY_space}


def _valid(board, index, value):
    row, col = divmod(index, 9)
    for step in range(9):
        if board[row * 9 + step] == value or board[step * 9 + col] == value:
            return False
    base_r, base_c = (row // 3) * 3, (col // 3) * 3
    for rr in range(base_r, base_r + 3):
        for cc in range(base_c, base_c + 3):
            if board[rr * 9 + cc] == value:
                return False
    return True


def _empty(board):
    for index, value in enumerate(board):
        if value == 0:
            return index
    return None


def _fill(board):
    index = _empty(board)
    if index is None:
        return True
    digits = list(range(1, 10))
    random.shuffle(digits)
    for value in digits:
        if not _valid(board, index, value):
            continue
        board[index] = value
        if _fill(board):
            return True
        board[index] = 0
    return False


def _count(board, limit):
    index = _empty(board)
    if index is None:
        return 1
    total = 0
    for value in range(1, 10):
        if not _valid(board, index, value):
            continue
        board[index] = value
        total += _count(board, limit)
        board[index] = 0
        if total >= limit:
            return total
    return total


def make_puzzle():
    solved = [0] * 81
    _fill(solved)
    puzzle = solved[:]
    given = set(range(81))
    order = list(range(81))
    random.shuffle(order)
    removed = 0
    for index in order:
        if removed >= 38:
            break
        saved = puzzle[index]
        puzzle[index] = 0
        if _count(puzzle, 2) == 1:
            given.discard(index)
            removed += 1
        else:
            puzzle[index] = saved
    return puzzle, given


def _conflict(board, index):
    value = board[index]
    if not value:
        return False
    row, col = divmod(index, 9)
    for step in range(9):
        other = row * 9 + step
        if other != index and board[other] == value:
            return True
        other = step * 9 + col
        if other != index and board[other] == value:
            return True
    base_r, base_c = (row // 3) * 3, (col // 3) * 3
    for rr in range(base_r, base_r + 3):
        for cc in range(base_c, base_c + 3):
            other = rr * 9 + cc
            if other != index and board[other] == value:
                return True
    return False


class SudokuGame(Game):
    game_id = "sudoku"
    title = "Sudoku"
    accent = (0.55, 0.78, 0.95)

    def begin(self):
        super().begin()
        self.board = []
        self.given = set()
        self.selected = 0
        self.phase = "play"

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self._deal()
        self.started = True
        return False

    def _deal(self):
        self.board, self.given = make_puzzle()
        self.selected = next(index for index in range(81) if index not in self.given)
        self.phase = "play"

    def _metrics(self, width, height):
        size = min(width, height) - 4
        origin_x = (width - size) / 2
        origin_y = (height - size) / 2
        return size / 9, origin_x, origin_y

    def _hit(self, x, y, width, height):
        cell, origin_x, origin_y = self._metrics(width, height)
        col = int((x - origin_x) / cell)
        row = int((y - origin_y) / cell)
        if col < 0 or row < 0 or col > 8 or row > 8:
            return None
        return row * 9 + col

    def _set(self, value):
        if self.phase != "play" or self.selected in self.given:
            return
        self.board[self.selected] = value
        if all(self.board) and not any(_conflict(self.board, index) for index in range(81)):
            self.phase = "won"
            self.record["cleared"] = int(self.record.get("cleared", 0)) + 1
            self._mark()

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase == "won" and keyval in {Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}:
            self._deal()
            return
        if keyval in (Gdk.KEY_Left, Gdk.KEY_KP_Left):
            self.selected = (self.selected - 1) % 81
        elif keyval in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            self.selected = (self.selected + 1) % 81
        elif keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
            self.selected = (self.selected - 9) % 81
        elif keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
            self.selected = (self.selected + 9) % 81
        elif keyval in CLEAR:
            self._set(0)
        elif keyval in DIGITS:
            self._set(DIGITS[keyval])

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase == "won":
            self._deal()
            return
        index = self._hit(x, y, width, height)
        if index is not None:
            self.selected = index

    def hud(self):
        if self.phase == "won":
            return "Solved"
        return "1–9"

    def menu_line(self):
        return f"Solved {int(self.record.get('cleared', 0))}"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.board:
            return
        cell, origin_x, origin_y = self._metrics(width, height)
        selected_value = self.board[self.selected]
        for index in range(81):
            row, col = divmod(index, 9)
            x = origin_x + col * cell
            y = origin_y + row * cell
            if index == self.selected:
                cr.set_source_rgb(*PICK)
                cr.rectangle(x, y, cell, cell)
                cr.fill()
            elif selected_value and self.board[index] == selected_value:
                cr.set_source_rgb(*SAME)
                cr.rectangle(x, y, cell, cell)
                cr.fill()
            value = self.board[index]
            if not value:
                continue
            if index in self.given:
                color = GIVEN
            elif _conflict(self.board, index):
                color = BAD
            else:
                color = ENTRY
            text(cr, str(value), x, y, cell, cell, max(7, cell * 0.55), color, weight="bold")
        cr.set_line_width(1)
        for step in range(10):
            cr.set_source_rgb(*(THICK if step % 3 == 0 else LINE))
            cr.move_to(origin_x + step * cell, origin_y)
            cr.line_to(origin_x + step * cell, origin_y + cell * 9)
            cr.move_to(origin_x, origin_y + step * cell)
            cr.line_to(origin_x + cell * 9, origin_y + step * cell)
            cr.stroke()
        if self.phase == "won":
            text(cr, "Solved", 4, height / 2 - 8, width - 8, 16, 12, GIVEN, weight="bold")


def self_check():
    random.seed(1)
    puzzle, given = make_puzzle()
    assert _count(puzzle[:], 2) == 1
    assert len(given) >= 81 - 38
    assert all(puzzle[index] for index in given)
    print("sudoku ok", len(given))
