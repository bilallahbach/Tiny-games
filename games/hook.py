"""Run and jump with WASD. Tap S to dash across a gap."""

from math import sin
from random import Random

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, text

BG = rgb("#12141c")
SOLID = rgb("#3c4a66")
SOLID_TOP = rgb("#546484")
SPIKE = rgb("#ff5d6c")
EXIT = rgb("#7dcea0")
EXIT_IN = rgb("#e9fff4")
BODY = rgb("#ffe08a")
LEG = rgb("#e0b15a")
EYE = rgb("#1b1b22")
DASH = rgb("#b7ecff")
INK = rgb("#f4f4f6")

LEFT = {Gdk.KEY_a, Gdk.KEY_A, Gdk.KEY_Left, Gdk.KEY_KP_Left}
RIGHT = {Gdk.KEY_d, Gdk.KEY_D, Gdk.KEY_Right, Gdk.KEY_KP_Right}
JUMP = {Gdk.KEY_w, Gdk.KEY_W, Gdk.KEY_Up, Gdk.KEY_KP_Up, Gdk.KEY_space}
DASH_KEYS = {Gdk.KEY_s, Gdk.KEY_S, Gdk.KEY_Down, Gdk.KEY_KP_Down}
RETRY = {Gdk.KEY_r, Gdk.KEY_R}

COLS = 16
ROWS = 8
DASH_TICKS = 8


def _board(text):
    rows = [line for line in text.strip("\n").split("\n")]
    if len(rows) != ROWS or any(len(row) != COLS for row in rows):
        raise ValueError("level must be 16 by 8")
    return tuple(rows)


INTRO = (
    _board(
        """
................
................
................
................
................
P..............E
####..##########
################
"""
    ),
    _board(
        """
................
................
................
................
................
P..............E
####^^^^^^######
################
"""
    ),
    _board(
        """
................
..............E.
..............#.
..........##....
........##......
......##........
P...##..........
####............
"""
    ),
)


def _clamp(value, low, high):
    return max(low, min(high, value))


def _surface(grid, col):
    for row, line in enumerate(grid):
        if line[col] == "^":
            return None
        if line[col] == "#":
            return row
    return None


def _pads(grid):
    pads = []
    col = 0
    while col < COLS:
        top = _surface(grid, col)
        if top is None:
            col += 1
            continue
        end = col + 1
        while end < COLS and _surface(grid, end) == top:
            end += 1
        pads.append((col, end, top))
        col = end
    return pads


def _reaches(left, right):
    gap = right[0] - left[1]
    rise = left[2] - right[2]
    if gap < 0 or rise > 2 or rise < -4:
        return False
    if rise > 0:
        return gap <= 2
    if rise < 0:
        return gap <= 4
    return gap <= 6


def _linked(board):
    grid = [list(row) for row in board]
    pads = _pads(grid)
    if not pads:
        return False
    flat = "".join(board)
    if flat.count("P") != 1 or flat.count("E") != 1:
        return False
    start = _pad_with(grid, pads, "P")
    goal = _pad_with(grid, pads, "E")
    if start is None or goal is None:
        return False
    seen = {start}
    stack = [start]
    while stack:
        current = stack.pop()
        if current == goal:
            return True
        for other in range(len(pads)):
            if other in seen:
                continue
            if _reaches(pads[current], pads[other]) or _reaches(pads[other], pads[current]):
                seen.add(other)
                stack.append(other)
    return False


def _pad_with(grid, pads, mark):
    for row, line in enumerate(grid):
        for col, char in enumerate(line):
            if char != mark:
                continue
            for index, (col0, col1, top) in enumerate(pads):
                if col0 <= col < col1 and row == top - 1:
                    return index
    return None


def _stamp(grid, col0, col1, walk):
    for col in range(col0, col1):
        for row in range(walk + 1, ROWS):
            grid[row][col] = "#"


def _blank():
    return [["."] * COLS for _ in range(ROWS)]


def _spikes(grid, col0, col1, walk):
    if col1 - col0 < 3:
        return
    for col in range(col0 + 1, col1 - 1):
        if 0 <= col < COLS and walk + 1 < ROWS:
            grid[walk + 1][col] = "^"


def _finish(pads):
    grid = _blank()
    for col0, col1, walk in pads:
        _stamp(grid, col0, col1, walk)
    col0, col1, walk = pads[0]
    grid[walk][col0 if col1 - col0 == 1 else min(col0 + 1, col1 - 1)] = "P"
    col0, col1, walk = pads[-1]
    grid[walk][col1 - 1] = "E"
    return grid


def _pit_level(level, rng):
    gap = 4 if level < 7 else 5 if level < 15 else 6
    left = 3 + rng.randrange(2)
    if left + gap > COLS - 3:
        gap = COLS - 3 - left
    pads = [(0, left, 5), (left + gap, COLS, 5)]
    grid = _finish(pads)
    _spikes(grid, left, left + gap, 5)
    return tuple("".join(row) for row in grid)


def _two_gap(level, rng):
    gap1 = 2
    gap2 = 5 if level < 20 else 6
    first = 3
    island = 3 + rng.randrange(2)
    landing = COLS - (first + gap1 + island + gap2)
    if landing < 3:
        gap2 -= 3 - landing
        landing = 3
    second = first + gap1
    third = second + island + gap2
    pads = [(0, first, 5), (second, second + island, 5), (third, COLS, 5)]
    grid = _finish(pads)
    _spikes(grid, second + island, third, 5)
    return tuple("".join(row) for row in grid)


def _stairs(level, rng):
    pads = []
    col = 0
    walk = 5
    for _ in range(3):
        width = 2 + rng.randrange(2)
        pads.append((col, col + width, walk))
        col += width
        walk -= 1
    pads.append((col, COLS, walk))
    return tuple("".join(row) for row in _finish(pads))


def _fallback(level):
    grid = [["."] * COLS for _ in range(ROWS)]
    gap = 2 if level < 2 else min(6, 3 + level // 4)
    left = 4
    _stamp(grid, 0, left, 5)
    _stamp(grid, left + gap, COLS, 5)
    if gap >= 5:
        for col in range(left + 1, left + gap - 1):
            grid[6][col] = "^"
    grid[5][1] = "P"
    grid[5][COLS - 1] = "E"
    return tuple("".join(row) for row in grid)


def _from_tops(tops, pits, patches):
    grid = _blank()
    for col, top in enumerate(tops):
        for row in range(top, ROWS):
            grid[row][col] = "#"
    for col, row in pits:
        grid[row][col] = "^"
    for col in patches:
        grid[tops[col] - 1][col] = "^"
    grid[tops[1] - 1][1] = "P"
    grid[tops[COLS - 1] - 1][COLS - 1] = "E"
    return grid


def _course(level, rng):
    """Ground with hurdles, platforms, spike pits and patches, climbs and drops, and a wide dash gap."""
    base = 6
    tops = [base] * (2 + rng.randrange(4))
    pits = []
    patches = []
    wide_used = False
    end = COLS - 3
    guard = 0
    while len(tops) < end and guard < 12:
        guard += 1
        room = end - len(tops)
        tail = 4 + rng.randrange(2)
        options = []
        if room >= 5:
            options += ["hurdle", "pit"]
            if len(tops) >= 4:
                options += ["patch"]
        if room >= 7 and level >= 3:
            options += ["platform"]
        if room >= 6 and level >= 4:
            if base >= 5:
                options += ["rise", "rise"]
            if base <= 4:
                options += ["drop", "drop"]
        if level >= 5 and not wide_used and room >= 9:
            options += ["wide", "wide"]
        if not options:
            break
        kind = options[rng.randrange(len(options))]
        start = len(tops)
        if kind == "hurdle":
            height = 1 + rng.randrange(2 if level < 9 else 3)
            tops += [base - height] * (1 + rng.randrange(3)) + [base] * tail
        elif kind == "platform":
            height = 1 + rng.randrange(2)
            tops += [base - height] * (3 + rng.randrange(3)) + [base] * tail
        elif kind == "patch":
            width = 1 + rng.randrange(2 if level < 12 else 3)
            tops += [base] * (width + tail)
            patches += range(start, start + width)
        elif kind == "pit":
            gap = 2 + rng.randrange(2 if level < 10 else 3)
            tops += [base + 1] * gap + [base] * tail
            if gap >= 3:
                pits += [(col, base) for col in range(start + 1, start + gap - 1)]
        elif kind == "rise":
            base -= 1 + rng.randrange(2)
            tops += [base] * (tail + 1)
        elif kind == "drop":
            base += 1 + rng.randrange(min(2, 6 - base))
            tops += [base] * (tail + 1)
        else:
            gap = 5 if level < 16 else 6
            tops += [base + 1] * gap + [base] * tail
            pits += [(col, base) for col in range(start + 1, start + gap - 1)]
            wide_used = True
    tops += [base] * (COLS - len(tops))
    tops = tops[:COLS]
    tops[COLS - 1] = tops[COLS - 2]
    pits = [(col, row) for col, row in pits if col < COLS and tops[col] == row + 1]
    patches = [col for col in patches if 1 < col < COLS - 1 and tops[col] == tops[col - 1] == tops[col + 1]
               or 1 < col < COLS - 1 and tops[col] <= tops[col - 1]]
    return tuple("".join(row) for row in _from_tops(tops, pits, patches))


def _generate(level):
    rng = Random(10007 * level + 11)
    builders = [_course, _course, _course, _pit_level, _two_gap]
    if level >= 7:
        builders.append(_stairs)
    return builders[rng.randrange(len(builders))](level, rng)


def make_level(level):
    level = max(1, int(level))
    if level <= len(INTRO):
        board = INTRO[level - 1]
    else:
        board = _generate(level)
        if not _linked(board):
            board = _fallback(level)
    return board


class HookGame(Game):
    game_id = "hook"
    title = "Dash"
    accent = (1.0, 0.78, 0.42)

    def begin(self):
        super().begin()
        self.phase = "play"
        self.held = set()
        self.moved = False
        self.dashed = False

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.width = width
        self.height = height
        self.level_no = max(1, int(self.record.get("level", 1)))
        self._layout()
        self._load()
        self.started = True
        return True

    def _layout(self):
        self.tile = min(self.width / COLS, self.height / ROWS)
        self.origin_x = (self.width - self.tile * COLS) / 2
        self.origin_y = (self.height - self.tile * ROWS) / 2
        self.w = self.tile * 0.56
        self.h = self.tile * 0.8
        self.speed = self.tile * 0.17
        self.jump_v = self.tile * 0.46
        self.gravity = self.tile * 0.028
        self.dash_v = self.tile * 0.8

    def _load(self):
        self.grid = [list(row) for row in make_level(self.level_no)]
        self.record["level"] = self.level_no
        self._mark()
        self.spawn = self._find_start()
        self.phase = "play"
        self.dashed = False
        self._spawn()

    def _find_start(self):
        for row_index, row in enumerate(self.grid):
            for col, char in enumerate(row):
                if char == "P":
                    row[col] = "."
                    x = self.origin_x + col * self.tile + (self.tile - self.w) / 2
                    y = self.origin_y + (row_index + 1) * self.tile - self.h
                    return x, y
        return self.origin_x + self.tile, self.origin_y + self.tile

    def _spawn(self):
        self.x, self.y = self.spawn
        self.vx = 0.0
        self.vy = 0.0
        self.grounded = self._solid_below()
        self.coyote = 6 if self.grounded else 0
        self.jump_buffer = 0
        self.dash = 0
        self.dash_left = 1
        self.trail = []
        self.land = 0
        self.pop = 0
        self.frame = 0
        self.face = 1
        self.phase = "play"

    def _solid_below(self):
        foot_x = self.x + self.w * 0.5
        foot_y = self.y + self.h + 0.5
        col, row = self._cell(foot_x, foot_y)
        return self._solid(col, row)

    def _cell(self, x, y):
        col = int((x - self.origin_x) / self.tile)
        row = int((y - self.origin_y) / self.tile)
        return col, row

    def _solid(self, col, row):
        if col < 0 or col >= COLS or row < 0:
            return True
        if row >= ROWS:
            return False
        return self.grid[row][col] == "#"

    def _on_floor(self):
        col, row = self._cell(self.x + self.w * 0.5, self.y + self.h + 0.8)
        return self._solid(col, row)

    def _overlaps(self, x, y, kind):
        pad = self.tile * 0.16 if kind == "spike" else 0
        left = x + pad
        top = y + pad
        right = x + self.w - pad
        bottom = y + self.h - pad
        col0, row0 = self._cell(left, top)
        col1, row1 = self._cell(right - 0.01, bottom - 0.01)
        hits = []
        for row in range(row0, row1 + 1):
            for col in range(col0, col1 + 1):
                if kind == "solid" and self._solid(col, row):
                    hits.append((col, row))
                elif kind == "spike" and 0 <= row < ROWS and 0 <= col < COLS and self.grid[row][col] == "^":
                    hits.append((col, row))
                elif kind == "exit" and 0 <= row < ROWS and 0 <= col < COLS and self.grid[row][col] == "E":
                    hits.append((col, row))
        return hits

    def timer_delay(self):
        if self.started and self.phase in ("play", "pop", "next"):
            return 20
        return None

    def on_timeout(self):
        self.frame += 1
        if self.land > 0:
            self.land -= 1
        if self.phase == "pop":
            self.pop += 1
            if self.pop > 8:
                self._spawn()
            return
        if self.phase == "next":
            self.pop += 1
            if self.pop > 10:
                self._load()
            return
        if self.phase != "play":
            return
        self._steer()
        self._fall()
        self._touch()

    def _steer(self):
        if self.dash > 0:
            self.vx = self.face * self.dash_v
            return
        direction = 0
        if "L" in self.held:
            direction -= 1
        if "R" in self.held:
            direction += 1
        self.vx = direction * self.speed
        if direction:
            self.face = direction
            self.moved = True

    def _fall(self):
        before = self.x
        self.x += self.vx
        self._push("x")
        if self.dash > 0:
            self.trail.append((self.x, self.y))
            self.trail = self.trail[-5:]
            self.dash -= 1
            if self.x == before and self.vx != 0:
                self.dash = 0
            elif not self._on_floor():
                self.dash_air = True
            elif self.dash_air and abs(self.x - self.dash_from) > self.tile * 0.9:
                self.dash = 0
                self.grounded = True
                self.vy = 0
                self.dash_left = 1
                return
            if self.dash == 0 and self._on_floor():
                self.dash_left = 1
                self.grounded = True
                self.vy = 0
            return
        if self.trail:
            self.trail = self.trail[1:]
        if self.grounded and self._on_floor():
            self.vy = 0
            self.dash_left = 1
            return
        if self.grounded:
            self.grounded = False
            self.coyote = 6
        self.vy = min(self.tile * 0.5, self.vy + self.gravity)
        was_ground = self.grounded
        self.y += self.vy
        self.grounded = False
        self._push("y")
        if self.grounded:
            self.dash_left = 1
            self.coyote = 6
            if not was_ground:
                self.land = 4
                if "U" in self.held or self.jump_buffer > 0:
                    self._hop()
        elif self.coyote > 0:
            self.coyote -= 1
        if self.jump_buffer > 0:
            self.jump_buffer -= 1

    def _push(self, axis):
        hits = self._overlaps(self.x, self.y, "solid")
        if not hits:
            return
        tile = self.tile
        if axis == "x":
            if self.vx > 0:
                self.x = min(self.origin_x + col * tile for col, _row in hits) - self.w
            elif self.vx < 0:
                self.x = max(self.origin_x + (col + 1) * tile for col, _row in hits)
            self.vx = 0
            return
        if self.vy >= 0:
            self.y = min(self.origin_y + row * tile for _col, row in hits) - self.h
            self.vy = 0
            self.grounded = True
        else:
            self.y = max(self.origin_y + (row + 1) * tile for _col, row in hits)
            self.vy = 0

    def _touch(self):
        if self.y > self.origin_y + self.tile * ROWS:
            self._die()
            return
        if self._overlaps(self.x, self.y, "spike"):
            self._die()
            return
        if self._overlaps(self.x, self.y, "exit"):
            self._clear()

    def _die(self):
        self.phase = "pop"
        self.pop = 0
        self.dash = 0
        self.vx = 0
        self.vy = 0

    def _clear(self):
        self.level_no += 1
        self.record["cleared"] = int(self.record.get("cleared", 0)) + 1
        self.record["level"] = self.level_no
        self._mark()
        self.phase = "next"
        self.pop = 0
        self.dash = 0

    def _hop(self):
        self.vy = -self.jump_v
        self.grounded = False
        self.coyote = 0
        self.jump_buffer = 0

    def _press_jump(self):
        if self.phase != "play":
            return
        if self.grounded or self.coyote > 0:
            self._hop()
            self.moved = True
            return
        self.jump_buffer = 6

    def _press_dash(self):
        if self.phase != "play" or self.dash_left <= 0 or self.dash > 0:
            return
        if "L" in self.held:
            self.face = -1
        elif "R" in self.held:
            self.face = 1
        self.dash = DASH_TICKS
        self.dash_left = 0
        self.dash_from = self.x
        self.dash_air = False
        self.dashed = True
        self.moved = True
        self.vy = 0

    def _key_flag(self, keyval):
        if keyval in LEFT:
            return "L"
        if keyval in RIGHT:
            return "R"
        if keyval in JUMP:
            return "U"
        if keyval in DASH_KEYS:
            return "F"
        return None

    def on_key(self, keyval):
        if not self.started:
            return
        if keyval in RETRY and self.phase in ("play", "pop"):
            self._spawn()
            self._act("arm")
            return
        if self.phase != "play":
            return
        flag = self._key_flag(keyval)
        if flag is None:
            return
        fresh = flag not in self.held
        self.held.add(flag)
        if flag == "U" and fresh:
            self._press_jump()
        if flag == "F" and fresh:
            self._press_dash()

    def on_blur(self):
        self.held.clear()

    def on_release(self, keyval):
        flag = self._key_flag(keyval)
        if flag is not None:
            self.held.discard(flag)

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "next":
            return "Nice"
        if not self.moved:
            return "WASD"
        if self.level_no >= 2 and not self.dashed:
            return "S dash"
        return f"L{self.level_no}"

    def menu_line(self):
        return f"Lv {max(1, int(self.record.get('level', 1)))}"

    def _draw_spike(self, cr, x, y, tile):
        cr.set_source_rgb(*SPIKE)
        cr.move_to(x + tile * 0.5, y + tile * 0.15)
        cr.line_to(x + tile * 0.82, y + tile * 0.88)
        cr.line_to(x + tile * 0.18, y + tile * 0.88)
        cr.close_path()
        cr.fill()

    def _draw_player(self, cr):
        squash = self.land > 0
        body_w = self.w * (1.2 if squash else 1)
        body_h = self.h * (0.72 if squash else 0.72)
        left = self.x + self.w / 2 - body_w / 2
        top = self.y + self.h - body_h
        fill_round(cr, left + 0.4, self.y + self.h - 2.2, 2.2, 2.4, 1, LEG)
        fill_round(cr, left + body_w - 2.8, self.y + self.h - 2.2, 2.2, 2.4, 1, LEG)
        fill_round(cr, left, top, body_w, body_h, 2.4, BODY)
        eye_x = left + body_w * (0.68 if self.face > 0 else 0.28)
        fill_round(cr, eye_x, top + body_h * 0.28, 1.7, 1.7, 0.8, EYE)
        if self.dash_left and self.phase == "play" and self.dash <= 0:
            tip = self.x + self.w + 2 if self.face > 0 else self.x - 2
            mid = self.y + self.h * 0.45
            cr.set_source_rgb(*DASH)
            cr.move_to(tip, mid)
            cr.line_to(tip - self.face * 3.2, mid - 2.2)
            cr.line_to(tip - self.face * 3.2, mid + 2.2)
            cr.close_path()
            cr.fill()

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        shake = sin(self.frame) * 1.2 if self.phase == "pop" else 0
        cr.save()
        cr.translate(shake, 0)
        tile = self.tile
        for row in range(ROWS):
            for col in range(COLS):
                char = self.grid[row][col]
                x = self.origin_x + col * tile
                y = self.origin_y + row * tile
                if char == "#":
                    fill_round(cr, x + 0.4, y + 0.4, tile - 0.8, tile - 0.8, 1.5, SOLID)
                    fill_round(cr, x + 1.2, y + 1.1, tile - 2.4, 1.6, 0.8, SOLID_TOP)
                elif char == "^":
                    self._draw_spike(cr, x, y, tile)
                elif char == "E":
                    pulse = 0.75 + 0.25 * sin(self.frame * 0.2)
                    fill_round(cr, x + 2, y + 1, tile - 4, tile - 2, 2, EXIT)
                    fill_round(cr, x + tile * 0.38, y + 3, tile * 0.22, tile * 0.35, 1, (*EXIT_IN, pulse))
        for index, (tx, ty) in enumerate(self.trail):
            fade = 0.18 + 0.1 * index
            fill_round(cr, tx, ty + self.h * 0.28, self.w, self.h * 0.72, 2, (*DASH, fade))
        if self.phase != "pop" or self.frame % 2 == 0:
            self._draw_player(cr)
        cr.restore()


def _column_supports(game, col, floor_row):
    for delta in range(3):
        if game._solid(col, floor_row - delta):
            return True
    return False


def _gap_ahead(game):
    col, row = game._cell(game.x + game.w * 0.5, game.y + game.h + 0.8)
    if not game._solid(col, row):
        col -= 1
    empty = 0
    for step in range(1, 8):
        if _column_supports(game, col + step, row):
            break
        empty += 1
    return empty


def _blocked(game):
    col, row = game._cell(game.x + game.w + 1.5, game.y + game.h * 0.45)
    return game._solid(col, row)


def _hazard_ahead(game):
    col, row = game._cell(game.x + game.w * 0.5, game.y + game.h + 0.8)
    feet = row - 1
    if feet < 0:
        return False
    right = game.x + game.w
    for step in (1, 2, 3):
        ahead = col + step
        if 0 <= ahead < COLS and game.grid[feet][ahead] == "^":
            dist = game.origin_x + ahead * game.tile - right
            return 0 < dist <= game.tile * 1.3
    return False


def _play(game, limit=700):
    game.held.add("R")
    for _ in range(limit):
        if game.phase != "play":
            return game.phase
        if game.grounded and game.dash <= 0:
            gap = _gap_ahead(game)
            if gap >= 5 and game.dash_left:
                game.on_key(Gdk.KEY_s)
                game.on_release(Gdk.KEY_s)
            elif 0 < gap or _blocked(game) or _hazard_ahead(game):
                game.on_key(Gdk.KEY_w)
                game.on_release(Gdk.KEY_w)
        game.on_timeout()
        if game.phase != "play":
            return game.phase
    return game.phase


def self_check():
    for level in range(1, 41):
        board = make_level(level)
        assert len(board) == ROWS
        assert all(len(row) == COLS for row in board)
        assert _linked(board)
    again = make_level(12)
    assert make_level(12) == again
    assert make_level(4) != make_level(9)
    game = HookGame({"level": 1, "cleared": 0})
    game.begin()
    assert game.ensure(200, 104)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)
    for _ in range(8):
        game.on_timeout()
    assert game.grounded
    start = game.x
    game.on_key(Gdk.KEY_d)
    for _ in range(12):
        game.on_timeout()
    assert game.x > start and game.phase == "play"
    game.on_key(Gdk.KEY_w)
    assert game.vy < 0
    game.on_release(Gdk.KEY_w)
    game.on_release(Gdk.KEY_d)
    assert "U" not in game.held and "R" not in game.held
    game._spawn()
    game.on_key(Gdk.KEY_s)
    assert game.dash == DASH_TICKS and game.dash_left == 0
    x0 = game.x
    game.on_release(Gdk.KEY_s)
    for _ in range(4):
        game.on_timeout()
    assert game.x > x0 + game.speed * 4
    assert game.dash > 0
    game.on_key(Gdk.KEY_s)
    assert game.dash_left == 0 and game.dash > 0
    game.on_release(Gdk.KEY_s)
    game.held.discard("R")
    game.level_no = 2
    game._load()
    game.draw(cairo.Context(surface), 200, 104)
    assert _play(game) == "next"
    game.level_no = 1
    game._load()
    assert _play(game) == "next" and game.level_no == 2
    game.level_no = 30
    game._load()
    game.draw(cairo.Context(surface), 200, 104)
    assert game.phase == "play"
    print("hook ok")
