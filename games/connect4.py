"""Connect Four. Pick easy, medium, or hard, then drop a disc."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, text

COLS = 7
ROWS = 6
YOU = 1
CPU = 2
ORDER = (3, 2, 4, 1, 5, 0, 6)
BG = rgb("#12345c")
BOARD = rgb("#1d5fa8")
HOLE = rgb("#0c2748")
MINE = rgb("#f0d15a")
THEIRS = rgb("#e15b55")
INK = rgb("#f4f4f6")
GOLD = rgb("#e6c15a")
LEVELS = ("easy", "medium", "hard")
NEXT = {Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space}
LEFT = {Gdk.KEY_Left, Gdk.KEY_KP_Left, Gdk.KEY_a, Gdk.KEY_A}
RIGHT = {Gdk.KEY_Right, Gdk.KEY_KP_Right, Gdk.KEY_d, Gdk.KEY_D}


def new_board():
    return [[0 for _ in range(COLS)] for _ in range(ROWS)]


def legal(board):
    return [col for col in range(COLS) if board[0][col] == 0]


def drop(board, col, piece):
    if board[0][col]:
        return None
    for row in range(ROWS - 1, -1, -1):
        if board[row][col] == 0:
            board[row][col] = piece
            return row
    return None


def lift(board, col):
    for row in range(ROWS):
        if board[row][col]:
            board[row][col] = 0
            return


def line_at(board, row, col):
    piece = board[row][col]
    if not piece:
        return []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        cells = []
        for step in range(-3, 4):
            rr, cc = row + dr * step, col + dc * step
            if 0 <= rr < ROWS and 0 <= cc < COLS and board[rr][cc] == piece:
                cells.append((rr, cc))
            else:
                cells = []
            if len(cells) >= 4:
                return cells[:4]
    return []


def winner(board):
    for row in range(ROWS):
        for col in range(COLS):
            cells = line_at(board, row, col)
            if cells:
                return board[row][col], cells
    return 0, []


def _windows(board):
    found = []
    for row in range(ROWS):
        for col in range(COLS - 3):
            found.append([board[row][col + step] for step in range(4)])
    for col in range(COLS):
        for row in range(ROWS - 3):
            found.append([board[row + step][col] for step in range(4)])
    for row in range(ROWS - 3):
        for col in range(COLS - 3):
            found.append([board[row + step][col + step] for step in range(4)])
        for col in range(3, COLS):
            found.append([board[row + step][col - step] for step in range(4)])
    return found


def heuristic(board, piece):
    other = YOU if piece == CPU else CPU
    if winner(board)[0] == piece:
        return 100000
    if winner(board)[0] == other:
        return -100000
    score = sum(1 for row in range(ROWS) if board[row][3] == piece) * 3
    score -= sum(1 for row in range(ROWS) if board[row][3] == other) * 3
    for window in _windows(board):
        score += _window_score(window, piece, other)
    return score


def _window_score(window, piece, other):
    mine = window.count(piece)
    theirs = window.count(other)
    empty = window.count(0)
    if mine == 4:
        return 100
    if mine == 3 and empty == 1:
        return 6
    if mine == 2 and empty == 2:
        return 2
    if theirs == 3 and empty == 1:
        return -7
    if theirs == 2 and empty == 2:
        return -2
    return 0


def winning_column(board, piece):
    for col in legal(board):
        row = drop(board, col, piece)
        won = winner(board)[0] == piece
        lift(board, col)
        if won:
            return col
        del row
    return None


def gives_win(board, col, piece):
    other = YOU if piece == CPU else CPU
    drop(board, col, piece)
    found = winning_column(board, other) is not None
    lift(board, col)
    return found


def choose_column(board, level):
    open_cols = legal(board)
    if not open_cols:
        return None
    if level == "easy":
        if random.random() < 0.4:
            take = winning_column(board, CPU)
            if take is not None:
                return take
        if random.random() < 0.35:
            block = winning_column(board, YOU)
            if block is not None:
                return block
        return random.choice(open_cols)
    if level == "medium":
        take = winning_column(board, CPU)
        if take is not None:
            return take
        block = winning_column(board, YOU)
        if block is not None:
            return block
        safe = [col for col in open_cols if not gives_win(board, col, CPU)]
        pool = safe or open_cols
        return min(pool, key=lambda col: (abs(col - 3), col))
    return _hard_column(board)


def _hard_column(board):
    best_col = legal(board)[0]
    best_score = -10 ** 9
    for col in ORDER:
        if board[0][col]:
            continue
        drop(board, col, CPU)
        score = _search(board, 4, False, -10 ** 9, 10 ** 9)
        lift(board, col)
        if score > best_score:
            best_score = score
            best_col = col
    return best_col


def _search(board, depth, cpu_turn, alpha, beta):
    who, _cells = winner(board)
    if who == CPU:
        return 100000 + depth
    if who == YOU:
        return -100000 - depth
    open_cols = [col for col in ORDER if board[0][col] == 0]
    if not open_cols:
        return 0
    if depth == 0:
        return heuristic(board, CPU)
    if cpu_turn:
        value = -10 ** 9
        for col in open_cols:
            drop(board, col, CPU)
            value = max(value, _search(board, depth - 1, False, alpha, beta))
            lift(board, col)
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value
    value = 10 ** 9
    for col in open_cols:
        drop(board, col, YOU)
        value = min(value, _search(board, depth - 1, True, alpha, beta))
        lift(board, col)
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value


def _contains(rect, x, y):
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


class ConnectGame(Game):
    game_id = "connect"
    title = "Connect 4"
    accent = MINE

    def begin(self):
        super().begin()
        self.phase = "pick"
        self.level = "medium"
        self.pick = 1
        self.column = 3
        self.board = new_board()
        self.win_cells = []
        self.view = (200, 104)

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        self.view = (width, height)
        if self.started:
            return False
        self.started = True
        return False

    def _levels(self, width, height):
        bw, bh = 58, 22
        gap = 4
        x = (width - (bw * 3 + gap * 2)) / 2
        y = height / 2 - 2
        return [(level, (x + index * (bw + gap), y, bw, bh)) for index, level in enumerate(LEVELS)]

    def _choose(self, level):
        self.level = level
        self.pick = LEVELS.index(level)
        self._round()

    def _round(self):
        self.board = new_board()
        self.win_cells = []
        self.column = 3
        self.phase = "play"

    def _play(self, col):
        if self.phase != "play" or col not in legal(self.board):
            return
        drop(self.board, col, YOU)
        who, cells = winner(self.board)
        if who or not legal(self.board):
            self._finish(who, cells)
            return
        self.phase = "bot"
        self._act("arm")

    def _finish(self, who, cells):
        self.win_cells = cells
        self.phase = "over"
        if who == YOU:
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self._mark()
        self._act("stop")

    def timer_delay(self):
        if self.started and self.phase == "bot":
            return 650
        return None

    def on_timeout(self):
        if self.phase != "bot":
            return
        col = choose_column(self.board, self.level)
        if col is None:
            self._finish(0, [])
            return
        drop(self.board, col, CPU)
        who, cells = winner(self.board)
        if who or not legal(self.board):
            self._finish(who, cells)
            return
        self.phase = "play"

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase == "pick":
            if keyval in LEFT:
                self.pick = (self.pick - 1) % 3
            elif keyval in RIGHT:
                self.pick = (self.pick + 1) % 3
            elif Gdk.KEY_1 <= keyval <= Gdk.KEY_3:
                self._choose(LEVELS[keyval - Gdk.KEY_1])
            elif Gdk.KEY_KP_1 <= keyval <= Gdk.KEY_KP_3:
                self._choose(LEVELS[keyval - Gdk.KEY_KP_1])
            elif keyval in NEXT:
                self._choose(LEVELS[self.pick])
            return
        if self.phase == "over" and keyval in NEXT:
            self._round()
            return
        if self.phase != "play":
            return
        if keyval in LEFT:
            self.column = (self.column - 1) % COLS
        elif keyval in RIGHT:
            self.column = (self.column + 1) % COLS
        elif Gdk.KEY_1 <= keyval <= Gdk.KEY_7:
            self._play(keyval - Gdk.KEY_1)
        elif Gdk.KEY_KP_1 <= keyval <= Gdk.KEY_KP_7:
            self._play(keyval - Gdk.KEY_KP_1)
        elif keyval in NEXT:
            self._play(self.column)

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase == "pick":
            for level, rect in self._levels(width, height):
                if _contains(rect, x, y):
                    self._choose(level)
            return
        if self.phase == "over":
            self._round()
            return
        if self.phase != "play":
            return
        col = self._column_at(x, y, width, height)
        if col is None:
            return
        self.column = col
        self._play(col)

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "pick":
            return "Choose level"
        if self.phase == "over":
            who = winner(self.board)[0]
            if who == YOU:
                return "You win"
            if who == CPU:
                return "CPU wins"
            return "Draw"
        if self.phase == "bot":
            return "CPU"
        return "Your drop"

    def menu_line(self):
        return f"Won {int(self.record.get('wins', 0))}"

    def _metrics(self, width, height):
        cell = min((width - 8) / COLS, (height - 6) / ROWS)
        origin_x = (width - cell * COLS) / 2
        origin_y = (height - cell * ROWS) / 2
        return cell, origin_x, origin_y

    def _column_at(self, x, y, width, height):
        cell, origin_x, origin_y = self._metrics(width, height)
        if not (origin_y - 2 <= y <= origin_y + cell * ROWS + 2):
            return None
        col = int((x - origin_x) / cell)
        if 0 <= col < COLS:
            return col
        return None

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if self.phase == "pick":
            text(cr, "Level", 8, 12, width - 16, 16, 12, INK, weight="bold")
            for index, (level, rect) in enumerate(self._levels(width, height)):
                hot = index == self.pick
                fill_round(cr, *rect, 6, GOLD if hot else (1, 1, 1, 0.12))
                text(cr, level.capitalize(), rect[0], rect[1], rect[2], rect[3], 9, BG if hot else INK, weight="bold")
            return
        cell, origin_x, origin_y = self._metrics(width, height)
        fill_round(cr, origin_x - 2, origin_y - 2, cell * COLS + 4, cell * ROWS + 4, 6, BOARD)
        hot = set(self.win_cells)
        for row in range(ROWS):
            for col in range(COLS):
                cx = origin_x + col * cell + cell / 2
                cy = origin_y + row * cell + cell / 2
                radius = cell * 0.36
                piece = self.board[row][col]
                color = HOLE if not piece else MINE if piece == YOU else THEIRS
                if self.phase == "play" and not piece and col == self.column and row == self._ghost_row(col):
                    color = (0.94, 0.82, 0.35, 0.45)
                fill_round(cr, cx - radius, cy - radius, radius * 2, radius * 2, radius, color)
                if (row, col) in hot:
                    cr.set_source_rgb(*INK)
                    cr.set_line_width(1.4)
                    cr.arc(cx, cy, radius + 0.4, 0, 6.3)
                    cr.stroke()
        if self.phase == "over":
            who = winner(self.board)[0]
            title = "You win" if who == YOU else "CPU wins" if who == CPU else "Draw"
            text(cr, title, 4, 1, width - 8, 12, 9, INK, weight="bold")

    def _ghost_row(self, col):
        for row in range(ROWS - 1, -1, -1):
            if self.board[row][col] == 0:
                return row
        return None


def self_check():
    board = new_board()
    for col in range(4):
        drop(board, col, YOU)
    assert winner(board)[0] == YOU
    board = new_board()
    drop(board, 0, YOU)
    drop(board, 0, CPU)
    assert board[5][0] == YOU and board[4][0] == CPU
    board = new_board()
    for col in (0, 1, 2):
        drop(board, col, YOU)
    assert winning_column(board, YOU) == 3
    assert choose_column(board, "medium") == 3
    board = new_board()
    assert choose_column(board, "hard") in legal(board)
    game = ConnectGame({"wins": 0})
    game.begin()
    game._choose("easy")
    game._play(3)
    assert game.board[5][3] == YOU
    assert game.phase == "bot"
    print("connect ok")
