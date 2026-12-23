"""Pet campaign. One pet per color, row, and column, and pets cannot touch."""

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import draw_suit, fill_round, rgb, text
from .petdoku_levels import LEVELS

BG = rgb("#12141a")
INK = rgb("#f4f4f6")
PAPER = rgb("#f7f1e4")
MARK = rgb("#1a1c24")
GOLD = rgb("#e6c15a")
BAD = rgb("#ffd0c8")
HEART = rgb("#e05b57")
HEART_DIM = rgb("#3a3d48")
COLORS = (
    rgb("#ff4d3a"),
    rgb("#ffb000"),
    rgb("#1ec86a"),
    rgb("#3b8cff"),
    rgb("#c45bff"),
    rgb("#ff5c9a"),
    rgb("#2ad4c8"),
)
HINTS = ("Lone square", "One line", "Rule out")
ARROWS = {
    Gdk.KEY_Left: (0, -1),
    Gdk.KEY_KP_Left: (0, -1),
    Gdk.KEY_a: (0, -1),
    Gdk.KEY_A: (0, -1),
    Gdk.KEY_Right: (0, 1),
    Gdk.KEY_KP_Right: (0, 1),
    Gdk.KEY_d: (0, 1),
    Gdk.KEY_D: (0, 1),
    Gdk.KEY_Up: (-1, 0),
    Gdk.KEY_KP_Up: (-1, 0),
    Gdk.KEY_w: (-1, 0),
    Gdk.KEY_W: (-1, 0),
    Gdk.KEY_Down: (1, 0),
    Gdk.KEY_KP_Down: (1, 0),
    Gdk.KEY_s: (1, 0),
    Gdk.KEY_S: (1, 0),
}
CYCLE = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}


def touches(cell, other, size):
    row, col = divmod(cell, size)
    rr, cc = divmod(other, size)
    return max(abs(row - rr), abs(col - cc)) <= 1


def placement_ok(pets, size):
    rows, cols = set(), set()
    for cell in pets:
        row, col = divmod(cell, size)
        if row in rows or col in cols:
            return False
        if any(touches(cell, other, size) for other in pets if other != cell):
            return False
        rows.add(row)
        cols.add(col)
    return len(pets) == size


def solution_of(regions, size):
    found = []

    def search(row, pets, used_cols, used_regions):
        if found or row == size:
            if row == size and not found:
                found.extend(pets)
            return
        for col in range(size):
            if col in used_cols:
                continue
            cell = row * size + col
            region = regions[cell]
            if region in used_regions:
                continue
            if any(touches(cell, other, size) for other in pets):
                continue
            pets.append(cell)
            used_cols.add(col)
            used_regions.add(region)
            search(row + 1, pets, used_cols, used_regions)
            pets.pop()
            used_cols.remove(col)
            used_regions.remove(region)
            if found:
                return

    search(0, [], set(), set())
    return found


def conflicts(regions, marks, size):
    pets = [index for index, mark in enumerate(marks) if mark == 2]
    bad = set()
    for index, cell in enumerate(pets):
        row, col = divmod(cell, size)
        for other in pets[index + 1 :]:
            rr, cc = divmod(other, size)
            same = row == rr or col == cc or regions[cell] == regions[other] or touches(cell, other, size)
            if same:
                bad.add(cell)
                bad.add(other)
    return bad


def solved(regions, marks, size):
    pets = [index for index, mark in enumerate(marks) if mark == 2]
    return len(pets) == size and not conflicts(regions, marks, size) and placement_ok(pets, size)


class PetdokuGame(Game):
    game_id = "petdoku"
    title = "Petdoku"
    accent = COLORS[3]

    def begin(self):
        super().begin()
        self.cursor = 0
        self.phase = "play"
        self._deal()

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.started = True
        return False

    def _deal(self):
        total = len(LEVELS)
        number = int(self.record.get("level", 1))
        number = min(total, max(1, number))
        self.record["level"] = number
        self._load(number)

    def _load(self, number):
        size, lesson, text = LEVELS[number - 1]
        self.level_no = number
        self.lesson = lesson
        self.size = size
        self.regions = [int(ch) for ch in text]
        self.marks = [0] * (size * size)
        self.solution = set(solution_of(self.regions, size))
        self.hearts = 3
        self.dragging = False
        self.drag_erase = False
        self.drag_cell = None
        self.phase = "play"
        self.cursor = 0

    def _retry(self):
        self.marks = [0] * (self.size * self.size)
        self.hearts = 3
        self.dragging = False
        self.drag_erase = False
        self.drag_cell = None
        self.phase = "play"
        self.cursor = 0

    def _cross_cell(self, index):
        if self.phase != "play" or index is None or self.marks[index] != 0:
            return False
        self.marks[index] = 1
        return True

    def _span(self, start, end):
        size = self.size
        row, col = divmod(start, size)
        end_row, end_col = divmod(end, size)
        steps = max(abs(end_row - row), abs(end_col - col))
        cells = []
        for step in range(1, steps + 1):
            next_row = int(round(row + (end_row - row) * step / steps))
            next_col = int(round(col + (end_col - col) * step / steps))
            cells.append(next_row * size + next_col)
        return cells

    def _place_pet(self, index):
        if self.phase != "play" or index is None:
            return
        if self.marks[index] == 2:
            self.marks[index] = 0
            return
        if index not in self.solution:
            self.hearts -= 1
            if self.hearts <= 0:
                self.hearts = 0
                self.phase = "lost"
                self.dragging = False
            return
        self.marks[index] = 2
        if solved(self.regions, self.marks, self.size):
            self.phase = "won"
            cleared = max(int(self.record.get("cleared", 0)), self.level_no)
            self.record["cleared"] = cleared
            if self.level_no < len(LEVELS):
                self.record["level"] = self.level_no + 1
            self._mark()

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase == "won" and keyval in CYCLE:
            self._deal()
            return
        if self.phase == "lost" and keyval in CYCLE:
            self._retry()
            return
        step = ARROWS.get(keyval)
        if step is not None:
            row, col = divmod(self.cursor, self.size)
            row = (row + step[0]) % self.size
            col = (col + step[1]) % self.size
            self.cursor = row * self.size + col
            return
        if keyval in CYCLE:
            if self.marks[self.cursor] == 1:
                self.marks[self.cursor] = 0
            else:
                self._cross_cell(self.cursor)
        elif keyval in (Gdk.KEY_p, Gdk.KEY_P):
            self._place_pet(self.cursor)

    def on_press(self, x, y, width, height, button=1):
        if not self.started:
            return
        if self.phase == "won":
            self._deal()
            return
        if self.phase == "lost":
            self._retry()
            return
        index = self._cell_at(x, y, width, height)
        if index is None:
            return
        self.cursor = index
        if button == 3:
            self._place_pet(index)
            return
        if button != 1:
            return
        if self.marks[index] == 2:
            return
        self.dragging = True
        self.drag_cell = index
        self.drag_erase = self.marks[index] == 1
        if self.drag_erase:
            self.marks[index] = 0
        else:
            self._cross_cell(index)

    def on_motion(self, x, y, width, height):
        if not self.dragging or self.phase != "play":
            return False
        index = self._cell_at(x, y, width, height)
        if index is None or index == self.drag_cell:
            return False
        changed = False
        for cell in self._span(self.drag_cell, index):
            if self.drag_erase:
                if self.marks[cell] == 1:
                    self.marks[cell] = 0
                    changed = True
            elif self._cross_cell(cell):
                changed = True
        self.drag_cell = index
        self.cursor = index
        return changed

    def on_button_release(self, x, y, width, height, button=1):
        if button == 1:
            self.dragging = False

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "won":
            if self.level_no >= len(LEVELS):
                return "Done"
            return "Next"
        if self.phase == "lost":
            return "Retry"
        return f"{self.level_no}/{len(LEVELS)}"

    def menu_line(self):
        current = int(self.record.get("level", 1))
        current = min(len(LEVELS), max(1, current))
        return f"{current}/{len(LEVELS)}"

    def _metrics(self, width, height):
        size = self.size
        cell = min((width - 8) / size, (height - 18) / size)
        origin_x = (width - cell * size) / 2
        origin_y = 14
        return cell, origin_x, origin_y

    def _cell_at(self, x, y, width, height):
        cell, origin_x, origin_y = self._metrics(width, height)
        col = int((x - origin_x) / cell)
        row = int((y - origin_y) / cell)
        if 0 <= row < self.size and 0 <= col < self.size:
            return row * self.size + col
        return None

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started and not getattr(self, "regions", None):
            return
        self._draw_hearts(cr, width)
        text(cr, HINTS[self.lesson], 2, 0, width - 36, 12, 8, INK, align="left")
        cell, origin_x, origin_y = self._metrics(width, height)
        gap = max(1.0, cell * 0.07)
        radius = max(1.2, min(3.0, cell * 0.16))
        bad = conflicts(self.regions, self.marks, self.size)
        total = self.size * self.size
        for index in range(total):
            row, col = divmod(index, self.size)
            x = origin_x + col * cell + gap / 2
            y = origin_y + row * cell + gap / 2
            side = cell - gap
            fill_round(cr, x, y, side, side, radius, COLORS[self.regions[index]])
            if self.marks[index] == 1:
                self._cross(cr, x, y, side)
            elif self.marks[index] == 2:
                self._pet(cr, x, y, side, index in bad)
            if index == self.cursor and self.phase == "play":
                cr.set_source_rgb(*GOLD)
                cr.set_line_width(max(1.0, min(1.6, side * 0.12)))
                cr.rectangle(x + 0.8, y + 0.8, side - 1.6, side - 1.6)
                cr.stroke()
        if self.phase == "won":
            label = "Done" if self.level_no >= len(LEVELS) else "Next"
            self._banner(cr, label, width, height)
        elif self.phase == "lost":
            self._banner(cr, "Retry", width, height)

    def _banner(self, cr, label, width, height):
        box_w = 58
        box_h = 16
        x = (width - box_w) / 2
        y = height / 2 - 9
        fill_round(cr, x, y, box_w, box_h, 4, (0.07, 0.08, 0.1, 0.88))
        text(cr, label, x, y, box_w, box_h, 11, INK, weight="bold")

    def _draw_hearts(self, cr, width):
        for index in range(3):
            color = HEART if index < self.hearts else HEART_DIM
            draw_suit(cr, 2, width - 28 + index * 10, 7, 3.4, color)

    def _cross(self, cr, x, y, side):
        pad = side * 0.18
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for color, width in (
            ((0.08, 0.08, 0.1, 1), max(1.5, side * 0.22)),
            ((1, 1, 1, 1), max(0.9, side * 0.11)),
        ):
            cr.set_source_rgba(*color)
            cr.set_line_width(width)
            cr.move_to(x + pad, y + pad)
            cr.line_to(x + side - pad, y + side - pad)
            cr.move_to(x + side - pad, y + pad)
            cr.line_to(x + pad, y + side - pad)
            cr.stroke()
        cr.restore()

    def _pet(self, cr, x, y, side, bad):
        color = BAD if bad else PAPER
        fill_round(cr, x + side * 0.22, y + side * 0.16, side * 0.2, side * 0.24, side * 0.1, color)
        fill_round(cr, x + side * 0.58, y + side * 0.16, side * 0.2, side * 0.24, side * 0.1, color)
        fill_round(cr, x + side * 0.2, y + side * 0.34, side * 0.6, side * 0.48, side * 0.24, color)
        cr.set_source_rgb(*MARK)
        dot = max(0.8, side * 0.07)
        for px in (0.40, 0.60):
            cr.arc(x + side * px, y + side * 0.52, dot, 0, 6.3)
            cr.fill()


def self_check():
    assert len(LEVELS) >= 100
    previous_lesson = 0
    previous_size = 0
    for size, lesson, text in LEVELS:
        assert len(text) == size * size
        assert set(text) == set(str(digit) for digit in range(size))
        assert lesson >= previous_lesson
        if lesson != previous_lesson:
            assert size == 4
            previous_size = 0
        assert size >= previous_size
        previous_lesson = lesson
        previous_size = size
    assert any(LEVELS[0][2].count(str(digit)) == 1 for digit in range(4))
    assert LEVELS[36][0] == 4 and LEVELS[36][1] == 1
    assert LEVELS[76][0] == 4 and LEVELS[76][1] == 2

    game = PetdokuGame({"cleared": 0, "level": 1})
    game.begin()
    game.ensure(200, 104)
    assert game.size == 4 and game.level_no == 1 and game.lesson == 0
    assert len(game.solution) == 4
    assert game._cross_cell(0)
    assert game.marks[0] == 1
    cell, origin_x, origin_y = game._metrics(200, 104)
    x0 = origin_x + cell * 0.5
    y0 = origin_y + cell * 0.5
    x2 = origin_x + cell * 2.5
    game.on_press(x0, y0, 200, 104, 1)
    assert game.marks[0] == 0 and game.drag_erase
    game.marks[0] = game.marks[1] = game.marks[2] = 1
    game.on_press(x0, y0, 200, 104, 1)
    game.on_motion(x2, y0, 200, 104)
    assert game.marks[0] == game.marks[1] == game.marks[2] == 0
    game.marks = [0] * 16
    game.marks[1] = 1
    game.on_press(x0, y0, 200, 104, 1)
    game.on_motion(x2, y0, 200, 104)
    assert game.marks[0] == 1 and game.marks[1] == 1 and game.marks[2] == 1
    game.on_button_release(x2, y0, 200, 104, 1)
    assert not game.dragging
    wrong = next(index for index in range(16) if index not in game.solution and game.marks[index] == 0)
    same = list(game.regions)
    game._place_pet(wrong)
    assert game.hearts == 2 and game.level_no == 1
    game.hearts = 1
    game._place_pet(wrong)
    assert game.phase == "lost" and game.regions == same
    game._retry()
    assert game.phase == "play" and game.hearts == 3 and game.regions == same and game.level_no == 1
    fresh = [0] * 16
    game.marks = fresh
    for pet in game.solution:
        game._place_pet(pet)
    assert game.phase == "won" and game.record["level"] == 2 and game.record["cleared"] == 1
    game.on_key(Gdk.KEY_space)
    assert game.level_no == 2 and game.phase == "play"
    later = PetdokuGame({"cleared": 36, "level": 37})
    later.begin()
    assert later.level_no == 37 and later.size == 4 and later.lesson == 1
    print("petdoku ok")
