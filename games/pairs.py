"""Flip cards and match the shapes. Each cleared level is saved."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, symbol, text

BG = rgb("#121214")
BACK = rgb("#243044")
BACK_MARK = rgb("#3d5270")
FACE = rgb("#1a222c")
INK = rgb("#f4f4f6")
MUTED = rgb("#c8c8d0")

LEVELS = ((3, 2), (4, 2), (4, 3), (4, 4))
COLORS = (
    (0.38, 0.78, 0.96),
    (0.96, 0.52, 0.42),
    (0.55, 0.86, 0.46),
    (0.96, 0.78, 0.34),
    (0.74, 0.56, 0.96),
    (0.42, 0.86, 0.78),
    (0.96, 0.46, 0.66),
    (0.90, 0.72, 0.48),
)
ADVANCE = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}
RESTART = {Gdk.KEY_r, Gdk.KEY_R}


class PairsGame(Game):
    game_id = "pairs"
    title = "Pairs"
    accent = (0.45, 0.70, 0.96)

    def begin(self):
        super().begin()
        cleared = int(self.record.get("best_level", 0))
        self.level_i = min(max(cleared, 0), len(LEVELS) - 1)
        self.phase = "playing"
        self.wait = False
        self.lock = False
        self.cards = []
        self.open = []

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.board_w = width
        self.board_h = height
        self._deal()
        self.started = True
        return True

    def _deal(self):
        cols, rows = LEVELS[self.level_i]
        pair_count = (cols * rows) // 2
        deck = list(range(pair_count)) * 2
        random.shuffle(deck)
        self.cards = [{"id": card_id, "up": False, "matched": False} for card_id in deck]
        self.open = []
        self.wait = False
        self.lock = False
        self.phase = "playing"

    def _advance(self):
        level_no = self.level_i + 1
        if level_no > int(self.record.get("best_level", 0)):
            self.record["best_level"] = level_no
            self._mark()
        self.level_i = (self.level_i + 1) % len(LEVELS)
        self._deal()

    def _metrics(self, width, height):
        cols, rows = LEVELS[self.level_i]
        pad = 4
        gap = 3
        card_w = (width - pad * 2 - gap * (cols - 1)) / cols
        card_h = (height - pad * 2 - gap * (rows - 1)) / rows
        return cols, rows, pad, gap, card_w, card_h

    def _cell_at(self, x, y, width, height):
        cols, rows, pad, gap, card_w, card_h = self._metrics(width, height)
        if x < pad or y < pad:
            return None
        col = int((x - pad) / (card_w + gap))
        row = int((y - pad) / (card_h + gap))
        if col < 0 or row < 0 or col >= cols or row >= rows:
            return None
        local_x = (x - pad) - col * (card_w + gap)
        local_y = (y - pad) - row * (card_h + gap)
        if local_x > card_w or local_y > card_h:
            return None
        return row * cols + col

    def timer_delay(self):
        if self.wait:
            return 650
        return None

    def on_key(self, keyval):
        if not self.started:
            return
        if keyval in RESTART:
            self._deal()
            self._act("stop")
            return
        if self.phase == "cleared" and keyval in ADVANCE:
            self._advance()
            self._act("stop")

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase == "cleared":
            self._advance()
            self._act("stop")
            return
        if self.phase != "playing" or self.lock:
            return
        index = self._cell_at(x, y, width, height)
        if index is None:
            return
        card = self.cards[index]
        if card["up"] or card["matched"]:
            return
        card["up"] = True
        self.open.append(index)
        if len(self.open) < 2:
            return
        first, second = self.open
        if self.cards[first]["id"] == self.cards[second]["id"]:
            self.cards[first]["matched"] = True
            self.cards[second]["matched"] = True
            self.open = []
            if all(item["matched"] for item in self.cards):
                self.phase = "cleared"
                level_no = self.level_i + 1
                if level_no > int(self.record.get("best_level", 0)):
                    self.record["best_level"] = level_no
                    self._mark()
            return
        self.lock = True
        self.wait = True
        self._act("arm")

    def on_timeout(self):
        if not self.wait:
            return
        for index in self.open:
            self.cards[index]["up"] = False
        self.open = []
        self.wait = False
        self.lock = False

    def hud(self):
        return f"Lv {self.level_i + 1}"

    def menu_line(self):
        return f"Cleared {int(self.record.get('best_level', 0))}"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        cols, _rows, pad, gap, card_w, card_h = self._metrics(width, height)
        for index, card in enumerate(self.cards):
            col = index % cols
            row = index // cols
            x = pad + col * (card_w + gap)
            y = pad + row * (card_h + gap)
            if card["up"] or card["matched"]:
                fill_round(cr, x, y, card_w, card_h, 6, FACE)
                color = COLORS[card["id"] % len(COLORS)]
                symbol(
                    cr,
                    card["id"] % 8,
                    x + card_w / 2,
                    y + card_h / 2,
                    min(card_w, card_h) * 0.26,
                    color,
                )
                if card["matched"]:
                    fill_round(cr, x, y, card_w, card_h, 6, (0.05, 0.06, 0.08, 0.28))
            else:
                fill_round(cr, x, y, card_w, card_h, 6, BACK)
                symbol(cr, 3, x + card_w / 2, y + card_h / 2, min(card_w, card_h) * 0.12, BACK_MARK)
        if self.phase != "cleared":
            return
        scrim(cr, width, height)
        last = self.level_i == len(LEVELS) - 1
        text(cr, "All clear" if last else "Level clear", 4, height / 2 - 16, width - 8, 14, 11, INK, weight="bold")
        text(cr, "Click for next", 4, height / 2, width - 8, 14, 9, MUTED)
