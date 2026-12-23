"""Mines with readable boards. Small, then medium, then a bigger harder map."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, text

# cols, rows, mines. Each board can be finished by reading the numbers.
LEVELS = (
    (5, 4, 3),
    (7, 5, 6),
    (9, 5, 10),
    (10, 5, 12),
    (11, 5, 14),
    (12, 5, 16),
    (12, 6, 18),
)

BG = rgb("#121214")
HIDDEN = rgb("#2a3140")
OPEN = rgb("#1a1e28")
FLAG = rgb("#e06a5c")
MINE = rgb("#f2f2f6")
INK = rgb("#f4f4f6")
NUMBERS = {
    1: rgb("#6cb6ff"),
    2: rgb("#7dcea0"),
    3: rgb("#e07a6a"),
    4: rgb("#b9a0e8"),
    5: rgb("#e0b15a"),
    6: rgb("#7ec8c8"),
    7: rgb("#f4f4f6"),
    8: rgb("#a8a8b4"),
}
FLAG_KEYS = {Gdk.KEY_f, Gdk.KEY_F}
RESTART = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}


class MinesGame(Game):
    game_id = "mines"
    title = "Mines"
    accent = (0.55, 0.72, 0.95)

    def begin(self):
        super().begin()
        self.phase = "play"
        self.flagging = False
        self.live = False
        self.seconds = 0
        self.board = []
        self.placed = False
        self._use_level(int(self.record.get("level", 1)))

    def _use_level(self, number):
        number = min(len(LEVELS), max(1, number))
        self.level_no = number
        self.cols, self.rows, self.mine_count = LEVELS[number - 1]

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self._reset(width, height)
        self.started = True
        return False

    def _reset(self, width, height):
        self.board_w = width
        self.board_h = height
        self._use_level(int(self.record.get("level", self.level_no)))
        self.phase = "play"
        self.flagging = False
        self.live = False
        self.seconds = 0
        self.placed = False
        self.board = [
            [{"mine": False, "open": False, "flag": False, "n": 0} for _ in range(self.cols)]
            for _ in range(self.rows)
        ]

    def _metrics(self, width, height):
        cell = min((width - 8) / self.cols, (height - 22) / self.rows)
        origin_x = (width - cell * self.cols) / 2
        origin_y = 2
        return cell, origin_x, origin_y

    def _flag_button(self, width, height):
        return (width - 46, height - 16, 44, 14)

    def _cell_at(self, x, y, width, height):
        cell, origin_x, origin_y = self._metrics(width, height)
        col = int((x - origin_x) / cell)
        row = int((y - origin_y) / cell)
        if col < 0 or row < 0 or col >= self.cols or row >= self.rows:
            return None
        return row, col

    def _neighbors(self, row, col):
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                rr, cc = row + dr, col + dc
                if 0 <= rr < self.rows and 0 <= cc < self.cols:
                    yield rr, cc

    def _number(self):
        for row in range(self.rows):
            for col in range(self.cols):
                cell = self.board[row][col]
                if cell["mine"]:
                    cell["n"] = 0
                    continue
                cell["n"] = sum(self.board[rr][cc]["mine"] for rr, cc in self._neighbors(row, col))

    def _flood(self, opened, flagged, row, col):
        stack = [(row, col)]
        while stack:
            rr, cc = stack.pop()
            if opened[rr][cc] or flagged[rr][cc]:
                continue
            if self.board[rr][cc]["mine"]:
                return False
            opened[rr][cc] = True
            if self.board[rr][cc]["n"] == 0:
                stack.extend(self._neighbors(rr, cc))
        return True

    def _readable(self, start):
        """True when every safe cell can be opened from the numbers, with no guess."""
        opened = [[False] * self.cols for _ in range(self.rows)]
        flagged = [[False] * self.cols for _ in range(self.rows)]
        if not self._flood(opened, flagged, *start):
            return False
        for _guard in range(self.rows * self.cols * 8):
            progress = False
            info = []
            for row in range(self.rows):
                for col in range(self.cols):
                    if not opened[row][col]:
                        continue
                    hidden = []
                    flags = 0
                    for rr, cc in self._neighbors(row, col):
                        if flagged[rr][cc]:
                            flags += 1
                        elif not opened[rr][cc]:
                            hidden.append((rr, cc))
                    need = self.board[row][col]["n"] - flags
                    if need < 0 or need > len(hidden):
                        return False
                    if not hidden:
                        continue
                    if need == 0:
                        for cell in hidden:
                            if not self._flood(opened, flagged, *cell):
                                return False
                        progress = True
                    elif need == len(hidden):
                        for rr, cc in hidden:
                            if not flagged[rr][cc]:
                                flagged[rr][cc] = True
                                progress = True
                    else:
                        info.append((set(hidden), need))
            if progress:
                continue
            for left, need_left in info:
                for right, need_right in info:
                    if left == right or not left < right:
                        continue
                    extra = right - left
                    gap = need_right - need_left
                    if gap == 0:
                        for cell in extra:
                            if not self._flood(opened, flagged, *cell):
                                return False
                        progress = True
                    elif gap == len(extra):
                        for rr, cc in extra:
                            if not flagged[rr][cc]:
                                flagged[rr][cc] = True
                                progress = True
            if not progress:
                break
        return all(
            opened[row][col] or self.board[row][col]["mine"]
            for row in range(self.rows)
            for col in range(self.cols)
        )

    def _place(self, safe):
        banned = {safe} | set(self._neighbors(*safe))
        spots = [
            (row, col)
            for row in range(self.rows)
            for col in range(self.cols)
            if (row, col) not in banned
        ]
        for _attempt in range(1500):
            for row in range(self.rows):
                for col in range(self.cols):
                    self.board[row][col] = {"mine": False, "open": False, "flag": False, "n": 0}
            random.shuffle(spots)
            for row, col in spots[: self.mine_count]:
                self.board[row][col]["mine"] = True
            self._number()
            if self._readable(safe):
                self.placed = True
                return
        self.placed = True

    def _open(self, row, col):
        cell = self.board[row][col]
        if cell["open"] or cell["flag"]:
            return
        cell["open"] = True
        if cell["mine"]:
            self.phase = "lost"
            self.live = False
            return
        if cell["n"] == 0:
            for rr, cc in self._neighbors(row, col):
                if not self.board[rr][cc]["open"]:
                    self._open(rr, cc)
        if self._cleared():
            self.phase = "won"
            self.live = False
            best = int(self.record.get("best_time", -1))
            if best < 0 or self.seconds < best:
                self.record["best_time"] = self.seconds
            cleared = max(int(self.record.get("cleared", 0)), self.level_no)
            self.record["cleared"] = cleared
            if self.level_no < len(LEVELS):
                self.record["level"] = self.level_no + 1
            self._mark()

    def _cleared(self):
        return all(cell["open"] or cell["mine"] for row in self.board for cell in row)

    def _mines_left(self):
        flags = sum(cell["flag"] for row in self.board for cell in row)
        return max(0, self.mine_count - flags)

    def timer_delay(self):
        if self.live and self.phase == "play":
            return 1000
        return None

    def on_timeout(self):
        if self.live and self.phase == "play":
            self.seconds += 1

    def on_key(self, keyval):
        if not self.started:
            return
        if keyval in FLAG_KEYS and self.phase == "play":
            self.flagging = not self.flagging
            return
        if self.phase in ("won", "lost") and keyval in RESTART:
            self._reset(self.board_w, self.board_h)
            self._act("stop")

    def _toggle_flag(self, row, col):
        cell = self.board[row][col]
        if cell["open"]:
            return
        cell["flag"] = not cell["flag"]

    def on_press(self, x, y, width, height, button=1):
        if not self.started:
            return
        if self.phase in ("won", "lost"):
            self._reset(width, height)
            self._act("stop")
            return
        fx, fy, fw, fh = self._flag_button(width, height)
        if fx <= x <= fx + fw and fy <= y <= fy + fh:
            self.flagging = not self.flagging
            return
        hit = self._cell_at(x, y, width, height)
        if hit is None:
            return
        row, col = hit
        if button == 3 or self.flagging:
            self._toggle_flag(row, col)
            return
        if not self.placed:
            self._place((row, col))
            self.live = True
            self._act("arm")
        cell = self.board[row][col]
        if cell["flag"] or cell["open"]:
            return
        self._open(row, col)
        if self.phase != "play":
            self._act("stop")

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "won":
            return "Done" if self.level_no >= len(LEVELS) else "Next"
        if self.phase == "lost":
            return "Boom"
        mark = "Flag" if self.flagging else "Dig"
        return f"{self.level_no}/{len(LEVELS)} {self._mines_left()} {mark}"

    def menu_line(self):
        level = int(self.record.get("level", 1))
        return f"Lv {min(len(LEVELS), max(1, level))}/{len(LEVELS)}"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.board:
            return
        cell, origin_x, origin_y = self._metrics(width, height)
        gap = max(1, cell * 0.08)
        for row in range(self.rows):
            for col in range(self.cols):
                item = self.board[row][col]
                x = origin_x + col * cell + gap / 2
                y = origin_y + row * cell + gap / 2
                w = cell - gap
                h = cell - gap
                if item["open"]:
                    fill_round(cr, x, y, w, h, 2, OPEN)
                    if item["mine"]:
                        fill_round(cr, x + w * 0.28, y + h * 0.28, w * 0.44, h * 0.44, w * 0.22, MINE)
                    elif item["n"]:
                        text(cr, str(item["n"]), x, y, w, h, max(7, cell * 0.46), NUMBERS[item["n"]], weight="bold")
                else:
                    fill_round(cr, x, y, w, h, 2, HIDDEN)
                    if item["flag"]:
                        self._draw_flag(cr, x, y, w, h)
        bx, by, bw, bh = self._flag_button(width, height)
        fill_round(cr, bx, by, bw, bh, 4, FLAG if self.flagging else HIDDEN)
        text(cr, "Flag" if self.flagging else "Dig", bx, by, bw, bh, 8, INK, weight="bold")
        if self.phase == "lost":
            text(cr, "Boom", 4, height / 2 - 10, width - 8, 16, 12, INK, weight="bold")
        elif self.phase == "won":
            label = "Done" if self.level_no >= len(LEVELS) else "Next"
            text(cr, label, 4, height / 2 - 10, width - 8, 16, 12, INK, weight="bold")

    def _draw_flag(self, cr, x, y, w, h):
        cr.set_source_rgb(*FLAG)
        cr.move_to(x + w * 0.32, y + h * 0.78)
        cr.line_to(x + w * 0.32, y + h * 0.22)
        cr.set_line_width(max(1.2, w * 0.08))
        cr.stroke()
        cr.move_to(x + w * 0.32, y + h * 0.22)
        cr.line_to(x + w * 0.72, y + h * 0.36)
        cr.line_to(x + w * 0.32, y + h * 0.50)
        cr.close_path()
        cr.fill()


def self_check():
    game = MinesGame({"best_time": -1, "level": 1, "cleared": 0})
    game.begin()
    game.ensure(200, 104)
    assert (game.cols, game.rows, game.mine_count) == LEVELS[0]
    game._place((0, 0))
    assert game.board[0][0]["mine"] is False
    assert sum(cell["mine"] for row in game.board for cell in row) == LEVELS[0][2]
    assert game._readable((0, 0))
    for cols, rows, mines in LEVELS[1:]:
        game.cols, game.rows, game.mine_count = cols, rows, mines
        game.board = [[{"mine": False, "open": False, "flag": False, "n": 0} for _ in range(cols)] for _ in range(rows)]
        game._place((0, 0))
        assert game._readable((0, 0))
        assert sum(cell["mine"] for row in game.board for cell in row) == mines
    game.cols, game.rows, game.mine_count = LEVELS[0]
    game.board = [
        [{"mine": False, "open": False, "flag": False, "n": 0} for _ in range(game.cols)]
        for _ in range(game.rows)
    ]
    game._place((0, 0))
    cell, origin_x, origin_y = game._metrics(200, 104)
    game.on_press(origin_x + cell * 1.5, origin_y + cell * 1.5, 200, 104, 3)
    assert game.board[1][1]["flag"]
    game._open(0, 0)
    assert game.board[0][0]["open"]
    assert not game.board[1][1]["open"]
    game.phase = "won"
    game.level_no = 1
    game.record["level"] = 2
    game._reset(200, 104)
    assert game.level_no == 2 and game.cols == LEVELS[1][0]
    print("mines ok")
