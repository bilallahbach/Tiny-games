"""Tap an arrow and it snakes off the board. A blocked arrow costs a heart."""

import random

import cairo

from .base import Game
from .paint import fill_round, rgb, scrim, text

BG = rgb("#14161f")
INK = rgb("#f4f4f6")
MUTED = rgb("#9aa3b5")
PAPER = (0.96, 0.95, 0.93)
PALETTE = (
    rgb("#ffb15a"),
    rgb("#7ec8ff"),
    rgb("#7dcea0"),
    rgb("#e06a5c"),
    rgb("#c9a0ff"),
    rgb("#f0d36a"),
)
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
HEARTS = 3


def _turn(direction, side):
    dx, dy = direction
    if side < 0:
        return (dy, -dx)
    return (-dy, dx)


def _inside(cell, cols, rows):
    return 0 <= cell[0] < cols and 0 <= cell[1] < rows


def _spec(level):
    if level <= 2:
        return 5, 4, 3, 2, 2, 0.0
    if level <= 5:
        return 6, 4, 4, 2, 3, 0.25
    if level <= 9:
        return 6, 5, 5, 2, 4, 0.45
    if level <= 14:
        return 7, 5, 6, 2, 4, 0.6
    arrows = min(8, 6 + (level - 14) // 3)
    return 8, 5, arrows, 2, 5, 0.7


def _grow(rng, cols, rows, occupied, head, direction, shortest, longest, bend):
    back = (-direction[0], -direction[1])
    cells = [head]
    target = rng.randint(shortest, longest)
    walk = back
    while len(cells) < target:
        if bend > 0 and len(cells) >= 2 and rng.random() < bend:
            options = [_turn(walk, -1), _turn(walk, 1), walk]
            rng.shuffle(options)
        else:
            options = [walk]
        moved = False
        for step in options:
            nxt = (cells[-1][0] + step[0], cells[-1][1] + step[1])
            if not _inside(nxt, cols, rows) or nxt in occupied or nxt in cells:
                continue
            if len(cells) == 1 and step != back:
                continue
            cells.append(nxt)
            walk = step
            moved = True
            break
        if not moved:
            break
    if len(cells) < shortest:
        return None
    return cells


def _is_blocked(arrows, index, cols, rows):
    direction = arrows[index]["dir"]
    cells = [tuple(cell) for cell in arrows[index]["cells"]]
    others = set()
    for other_index, other in enumerate(arrows):
        if other_index == index:
            continue
        for cell in other["cells"]:
            others.add(tuple(cell))
    guard = 0
    while cells and guard < 80:
        guard += 1
        nxt = (cells[0][0] + direction[0], cells[0][1] + direction[1])
        if _inside(nxt, cols, rows):
            tail = cells[-1]
            if nxt in others or (nxt in cells and nxt != tail):
                return True
            cells = [nxt] + cells[:-1]
        else:
            cells = cells[:-1]
    return False


def _solvable(arrows, cols, rows):
    pool = [{"dir": arrow["dir"], "cells": list(arrow["cells"])} for arrow in arrows]
    while pool:
        choice = None
        for index in range(len(pool)):
            if not _is_blocked(pool, index, cols, rows):
                choice = index
                break
        if choice is None:
            return False
        pool.pop(choice)
    return True


def _blocks_any(arrows, arrow, cols, rows):
    trial = arrows + [arrow]
    for index in range(len(arrows)):
        if _is_blocked(trial, index, cols, rows):
            return True
    return False


class PointersGame(Game):
    game_id = "pointers"
    title = "Pointers"
    accent = (1.0, 0.72, 0.38)

    def begin(self):
        super().begin()
        self.phase = "play"
        self.hint = True

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.width = width
        self.height = height
        self.level_no = max(1, int(self.record.get("level", 1)))
        self._deal()
        self.started = True
        return True

    def _deal(self):
        self.phase = "play"
        self.hearts = HEARTS
        self.bump_arrow = None
        self.bump_i = 0
        self.slide_index = None
        self.frames = []
        self.frame_i = 0
        self.tick = 0
        self.hint = self.level_no == 1
        self._generate()

    def _try_arrow(self, rng, cols, rows, arrows, occupied, shortest, longest, bend, prefer_block):
        candidates = []
        for col in range(cols):
            for row in range(rows):
                if (col, row) in occupied:
                    continue
                for direction in DIRS:
                    behind = (col - direction[0], row - direction[1])
                    if _inside(behind, cols, rows) and behind not in occupied:
                        candidates.append(((col, row), direction))
        rng.shuffle(candidates)
        fallback = None
        for head, direction in candidates[:90]:
            cells = _grow(rng, cols, rows, occupied, head, direction, shortest, longest, bend)
            if not cells:
                continue
            arrow = {"dir": direction, "cells": cells, "color": len(arrows) % len(PALETTE)}
            trial = arrows + [arrow]
            if _is_blocked(trial, len(arrows), cols, rows):
                continue
            if fallback is None:
                fallback = arrow
            if not prefer_block or _blocks_any(arrows, arrow, cols, rows):
                return arrow
        return fallback

    def _generate(self):
        cols, rows, want, shortest, longest, bend = _spec(self.level_no)
        rng = random.Random(10007 * self.level_no + 11)
        for _attempt in range(36):
            arrows = []
            occupied = set()
            for _count in range(want):
                arrow = self._try_arrow(
                    rng, cols, rows, arrows, occupied, shortest, longest, bend, prefer_block=bool(arrows)
                )
                if arrow is None:
                    break
                arrows.append(arrow)
                for cell in arrow["cells"]:
                    occupied.add(tuple(cell))
            if len(arrows) >= max(3, want - 1) and _solvable(arrows, cols, rows):
                self.cols = cols
                self.rows = rows
                self.arrows = arrows
                return
        self.cols = 4
        self.rows = 3
        self.arrows = [
            {"dir": (1, 0), "cells": [(1, 0), (0, 0)], "color": 0},
            {"dir": (0, 1), "cells": [(3, 0), (3, 1)], "color": 1},
            {"dir": (0, -1), "cells": [(2, 2), (2, 1)], "color": 2},
        ]

    def _frames(self, arrow):
        cells = [tuple(cell) for cell in arrow["cells"]]
        frames = [cells]
        guard = 0
        while cells and guard < 80:
            guard += 1
            nxt = (cells[0][0] + arrow["dir"][0], cells[0][1] + arrow["dir"][1])
            if _inside(nxt, self.cols, self.rows):
                cells = [nxt] + cells[:-1]
            else:
                cells = cells[:-1]
            frames.append([tuple(cell) for cell in cells])
        return frames

    def _metrics(self, width, height):
        cell = min(width / self.cols, height / self.rows)
        origin_x = (width - cell * self.cols) / 2
        origin_y = (height - cell * self.rows) / 2
        return cell, origin_x, origin_y

    def _xy(self, col, row, cell, origin_x, origin_y):
        return origin_x + (col + 0.5) * cell, origin_y + (row + 0.5) * cell

    def _hit(self, x, y, width, height):
        cell, origin_x, origin_y = self._metrics(width, height)
        if cell <= 0:
            return None
        col = int((x - origin_x) / cell)
        row = int((y - origin_y) / cell)
        if not _inside((col, row), self.cols, self.rows):
            return None
        for index, arrow in enumerate(self.arrows):
            if (col, row) in arrow["cells"]:
                return index
        return None

    def _begin_slide(self, index):
        self.slide_index = index
        self.frames = self._frames(self.arrows[index])
        self.frame_i = 0
        self.tick = 0
        self.phase = "slide"
        self.hint = False
        self._act("arm")

    def _begin_bump(self, index):
        self.hearts -= 1
        self.bump_arrow = index
        self.bump_i = 0
        self.phase = "bump"
        self._act("arm")

    def _finish_slide(self):
        del self.arrows[self.slide_index]
        self.slide_index = None
        self.frames = []
        if self.arrows:
            self.phase = "play"
            return
        self.level_no += 1
        self.record["level"] = self.level_no
        self.record["cleared"] = int(self.record.get("cleared", 0)) + 1
        self._mark()
        self.phase = "next"

    def _advance_slide(self):
        self.tick += 1
        if self.tick % 2:
            return
        self.frame_i += 1
        if self.frame_i >= len(self.frames) - 1:
            self._finish_slide()

    def _advance_bump(self):
        self.bump_i += 1
        if self.bump_i < 6:
            return
        self.bump_arrow = None
        self.phase = "fail" if self.hearts <= 0 else "play"

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase == "slide":
            return 28
        if self.phase == "bump":
            return 36
        if self.phase == "next":
            return 420
        return None

    def on_timeout(self):
        if self.phase == "slide":
            self._advance_slide()
        elif self.phase == "bump":
            self._advance_bump()
        elif self.phase == "next":
            self._deal()

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase == "fail":
            self._deal()
            return
        if self.phase != "play":
            return
        index = self._hit(x, y, width, height)
        if index is None:
            return
        if _is_blocked(self.arrows, index, self.cols, self.rows):
            self._begin_bump(index)
            return
        self._begin_slide(index)

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "fail":
            return "Again"
        if self.phase == "next":
            return "Nice"
        if self.hint:
            return "Tap"
        return f"L{self.level_no}  {self.hearts}"

    def menu_line(self):
        return f"Lv {max(1, int(self.record.get('level', 1)))}"

    def _slide_points(self, cell, origin_x, origin_y):
        frame = self.frames[self.frame_i]
        nxt = self.frames[self.frame_i + 1]
        blend = 0.5 if self.tick % 2 else 0.0
        direction = self.arrows[self.slide_index]["dir"]
        points = []
        for index, current in enumerate(frame):
            if index < len(nxt):
                target = nxt[index]
                alpha = 1.0
            elif not nxt and index == 0:
                target = (current[0] + direction[0], current[1] + direction[1])
                alpha = 1.0 - blend
            else:
                target = frame[index - 1]
                alpha = 1.0 - blend
            col = current[0] + (target[0] - current[0]) * blend
            row = current[1] + (target[1] - current[1]) * blend
            x, y = self._xy(col, row, cell, origin_x, origin_y)
            points.append((x, y, alpha))
        return points

    def _static_points(self, arrow, index, cell, origin_x, origin_y):
        ox, oy = 0.0, 0.0
        if self.phase == "bump" and index == self.bump_arrow:
            swing = (0, 4, 6, 3, -2, 0)
            amount = swing[min(self.bump_i, len(swing) - 1)]
            ox = arrow["dir"][0] * amount
            oy = arrow["dir"][1] * amount
        points = []
        for col, row in arrow["cells"]:
            x, y = self._xy(col, row, cell, origin_x, origin_y)
            points.append((x + ox, y + oy, 1.0))
        return points

    def _draw_arrow(self, cr, points, direction, color, cell):
        if not points:
            return
        width = max(2.2, cell * 0.34)
        cr.set_line_width(width)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for (x0, y0, a0), (x1, y1, a1) in zip(points, points[1:]):
            cr.set_source_rgba(color[0], color[1], color[2], min(a0, a1))
            cr.move_to(x0, y0)
            cr.line_to(x1, y1)
            cr.stroke()
        hx, hy, alpha = points[0]
        size = cell * 0.42
        dx, dy = direction
        px, py = -dy, dx
        cr.set_source_rgba(color[0], color[1], color[2], alpha)
        cr.move_to(hx + dx * size, hy + dy * size)
        cr.line_to(hx + px * size * 0.62 - dx * size * 0.35, hy + py * size * 0.62 - dy * size * 0.35)
        cr.line_to(hx - px * size * 0.62 - dx * size * 0.35, hy - py * size * 0.62 - dy * size * 0.35)
        cr.close_path()
        cr.fill()

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        cell, origin_x, origin_y = self._metrics(width, height)
        for row in range(self.rows):
            for col in range(self.cols):
                x, y = self._xy(col, row, cell, origin_x, origin_y)
                fill_round(cr, x - 0.8, y - 0.8, 1.6, 1.6, 0.8, (*PAPER, 0.16))
        for index, arrow in enumerate(self.arrows):
            if self.phase == "slide" and index == self.slide_index:
                if self.frame_i + 1 >= len(self.frames):
                    continue
                points = self._slide_points(cell, origin_x, origin_y)
            else:
                points = self._static_points(arrow, index, cell, origin_x, origin_y)
            self._draw_arrow(cr, points, arrow["dir"], PALETTE[arrow["color"] % len(PALETTE)], cell)
        if self.phase == "next":
            text(cr, "Nice", 8, height / 2 - 10, width - 16, 18, 13, INK, weight="bold")
        elif self.phase == "fail":
            scrim(cr, width, height)
            text(cr, "Again", 8, height / 2 - 10, width - 16, 18, 13, INK, weight="bold")


def self_check():
    game = PointersGame({"level": 1, "cleared": 0})
    game.begin()
    assert game.ensure(200, 104)
    assert game.hearts == HEARTS and len(game.arrows) >= 3
    assert _solvable(game.arrows, game.cols, game.rows)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)
    for level in range(1, 13):
        game.level_no = level
        game._deal()
        assert len(game.arrows) >= 3
        assert _solvable(game.arrows, game.cols, game.rows)
    game.cols, game.rows = 4, 3
    game.arrows = [
        {"dir": (1, 0), "cells": [(1, 1), (0, 1)], "color": 0},
        {"dir": (0, -1), "cells": [(2, 1), (2, 2)], "color": 1},
    ]
    game.phase = "play"
    game.hearts = 3
    assert _is_blocked(game.arrows, 0, 4, 3)
    assert not _is_blocked(game.arrows, 1, 4, 3)
    cell, origin_x, origin_y = game._metrics(200, 104)
    game.on_press(origin_x + 1.5 * cell, origin_y + 1.5 * cell, 200, 104)
    assert game.phase == "bump" and game.hearts == 2 and len(game.arrows) == 2
    for _ in range(8):
        game.on_timeout()
    assert game.phase == "play"
    game.hearts = 3
    game.level_no = 1
    game.record["cleared"] = 0
    game._begin_slide(1)
    guard = 0
    while game.phase == "slide" and guard < 80:
        game.on_timeout()
        guard += 1
    assert len(game.arrows) == 1 and game.phase == "play"
    game.draw(cairo.Context(surface), 200, 104)
    game._begin_slide(0)
    guard = 0
    while game.phase == "slide" and guard < 80:
        game.on_timeout()
        guard += 1
    assert game.phase == "next" and game.record["level"] == 2 and game.record["cleared"] == 1
    game.on_timeout()
    assert game.phase == "play" and game.level_no == 2 and game.hearts == HEARTS
    print("pointers ok")
