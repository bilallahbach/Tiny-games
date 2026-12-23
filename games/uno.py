"""Uno against three bots. Match the color or the number. Uno is called for you."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, text

COLORS = (
    rgb("#e05b57"),
    rgb("#e0b15a"),
    rgb("#3dae6a"),
    rgb("#4aa3e0"),
)
WILD = rgb("#1a1a1e")
PAPER = rgb("#f7f4ec")
BG = rgb("#143028")
INK = rgb("#f4f4f6")
MUTED = rgb("#c5d5cc")
NAMES = ("You", "West", "North", "East")
WEST, NORTH, EAST = 1, 2, 3
LABELS = {
    10: "Skip",
    11: "Rev",
    12: "+2",
    13: "Wild",
    14: "+4",
}
YOU = 0
NEXT = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}


def fresh_deck():
    cards = []
    for color in range(4):
        cards.append((color, 0))
        for rank in range(1, 13):
            cards.append((color, rank))
            cards.append((color, rank))
    for _ in range(4):
        cards.append((4, 13))
        cards.append((4, 14))
    random.shuffle(cards)
    return cards


def card_label(card):
    _color, rank = card
    if rank in LABELS:
        return LABELS[rank]
    return str(rank)


class UnoGame(Game):
    game_id = "uno"
    title = "Uno"
    accent = COLORS[0]

    def begin(self):
        super().begin()
        self.deck = []
        self.hands = [[], [], [], []]
        self.discard = (0, 0)
        self.color = 0
        self.turn = 0
        self.direction = 1
        self.pending = 0
        self.phase = "play"
        self.winner = None
        self.wild_card = None
        self.cursor = 0
        self.anim = None
        self.pile = []
        self._deal()

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.started = True
        return self.turn != YOU and self.phase == "play"

    def _deal(self):
        self.deck = fresh_deck()
        self.hands = [[self.deck.pop() for _ in range(7)] for _ in range(4)]
        while True:
            card = self.deck.pop()
            if card[1] <= 9:
                self.discard = card
                self.color = card[0]
                break
            self.deck.insert(0, card)
        self.turn = YOU
        self.direction = 1
        self.pending = 0
        self.phase = "play"
        self.winner = None
        self.wild_card = None
        self.cursor = 0
        self.anim = None
        self.pile = [self.discard]

    def _replenish(self):
        if self.deck:
            return
        used = [self.discard]
        for hand in self.hands:
            used.extend(hand)
        pile = fresh_deck()
        for card in used:
            if card in pile:
                pile.remove(card)
        random.shuffle(pile)
        self.deck = pile

    def _playable(self, card, hand):
        if self.pending:
            return False
        color, rank = card
        if rank == 14:
            return not any(item[0] == self.color for item in hand)
        if rank == 13:
            return True
        return color == self.color or rank == self.discard[1]

    def _legals(self, player):
        hand = self.hands[player]
        return [card for card in hand if self._playable(card, hand)]

    def _advance(self):
        self.turn = (self.turn + self.direction) % 4

    def _finish_if_empty(self, player):
        if self.hands[player]:
            return False
        self.winner = player
        self.phase = "over"
        if player == YOU:
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self._mark()
        return True

    def _after_play(self, rank):
        if rank == 10:
            self._advance()
            self._advance()
        elif rank == 11:
            self.direction *= -1
            self._advance()
        elif rank == 12:
            self.pending = 2
            self._advance()
        elif rank == 14:
            self.pending = 4
            self._advance()
        else:
            self._advance()
        self.phase = "play"
        self.wild_card = None

    def _lay(self, player, card, chosen=None):
        self.hands[player].remove(card)
        self.discard = card
        self.pile.append(card)
        self.pile = self.pile[-4:]
        self.anim = {"kind": "play", "player": player, "t": 0, "steps": 7}
        if card[1] >= 13:
            self.color = chosen if chosen is not None else self._favorite(player)
        else:
            self.color = card[0]
        if self._finish_if_empty(player):
            return
        self._after_play(card[1])

    def _favorite(self, player):
        counts = [0, 0, 0, 0]
        for color, rank in self.hands[player]:
            if rank < 13:
                counts[color] += 1
        return max(range(4), key=lambda color: counts[color])

    def _draw_cards(self, player, count):
        for _ in range(count):
            self._replenish()
            if not self.deck:
                break
            self.hands[player].append(self.deck.pop())
        self.pending = 0
        if self.hands[player]:
            self.anim = {"kind": "draw", "player": player, "t": 0, "steps": 6}

    def _human_click(self, card):
        if self.phase != "play" or self.turn != YOU or self.pending:
            return
        if not self._playable(card, self.hands[YOU]):
            return
        if card[1] >= 13:
            self.wild_card = card
            self.phase = "color"
            return
        self._lay(YOU, card)
        self._act("arm")

    def _choose_color(self, color):
        if self.phase != "color" or self.wild_card is None:
            return
        card = self.wild_card
        self._lay(YOU, card, color)
        self._act("arm")

    def _human_draw(self):
        if self.phase != "play" or self.turn != YOU:
            return
        if self.pending:
            self._draw_cards(YOU, self.pending)
            self._advance()
            self._act("arm")
            return
        if self._legals(YOU):
            return
        self._draw_cards(YOU, 1)
        drawn = self.hands[YOU][-1]
        if self._playable(drawn, self.hands[YOU]):
            self.cursor = len(self.hands[YOU]) - 1
            self._act("arm")
            return
        self._advance()
        self._act("arm")

    def _bot(self):
        player = self.turn
        if self.pending:
            self._draw_cards(player, self.pending)
            self._advance()
            return
        options = self._legals(player)
        if not options:
            self._draw_cards(player, 1)
            drawn = self.hands[player][-1]
            if self._playable(drawn, self.hands[player]):
                options = [drawn]
            else:
                self._advance()
                return
        wilds = [card for card in options if card[1] >= 13]
        plain = [card for card in options if card[1] < 13]
        card = plain[0] if plain else wilds[0]
        self._lay(player, card, self._favorite(player) if card[1] >= 13 else None)

    def timer_delay(self):
        if not self.started:
            return None
        if self.anim:
            return 55
        if self.phase != "play" or self.turn == YOU or self.winner is not None:
            return None
        return 900

    def on_timeout(self):
        if self.anim:
            self.anim["t"] += 1
            if self.anim["t"] >= self.anim["steps"]:
                self.anim = None
            return
        if self.phase == "play" and self.turn != YOU and self.winner is None:
            self._bot()

    def on_key(self, keyval):
        if not self.started:
            return
        if self.anim:
            return
        if self.phase == "over" and keyval in NEXT:
            self._deal()
            self.started = False
            self._act("stop")
            return
        if self.phase == "color" and Gdk.KEY_1 <= keyval <= Gdk.KEY_4:
            self._choose_color(keyval - Gdk.KEY_1)
            return
        hand = self.hands[YOU]
        if not hand:
            return
        if keyval in (Gdk.KEY_Left, Gdk.KEY_KP_Left, Gdk.KEY_a, Gdk.KEY_A):
            self.cursor = (self.cursor - 1) % len(hand)
        elif keyval in (Gdk.KEY_Right, Gdk.KEY_KP_Right, Gdk.KEY_d, Gdk.KEY_D):
            self.cursor = (self.cursor + 1) % len(hand)
        elif keyval in NEXT and self.turn == YOU and self.phase == "play":
            self._human_click(hand[self.cursor])

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.anim:
            return
        if self.phase == "over":
            self._deal()
            self.started = False
            self._act("stop")
            return
        layout = self._layout(width, height)
        if self.phase == "color":
            for color, rect in enumerate(layout["colors"]):
                if _contains(rect, x, y):
                    self._choose_color(color)
                    return
            return
        if _contains(layout["draw"], x, y):
            self._human_draw()
            return
        index = self._hit_hand(x, y, layout["hand"])
        if index is None:
            return
        self.cursor = index
        self._human_click(self.hands[YOU][index])

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "over":
            return "You win" if self.winner == YOU else f"{NAMES[self.winner]} wins"
        if self.phase == "color":
            return "Color"
        arrow = ">" if self.direction == 1 else "<"
        if len(self.hands[YOU]) == 1 and self.phase != "over":
            return f"UNO {arrow}"
        if self.pending and self.turn == YOU:
            return f"Draw {self.pending}"
        if self.turn == YOU:
            return f"Your play {arrow}"
        return f"{NAMES[self.turn]} {arrow}"

    def menu_line(self):
        return f"Won {int(self.record.get('wins', 0))}"

    def _layout(self, width, height):
        hand_h = min(30, height * 0.30)
        hand_w = hand_h * 0.72
        hand = self.hands[YOU]
        count = max(1, len(hand))
        span = width - 8 - hand_w
        step = hand_w if len(hand) <= 1 else min(hand_w + 1, span / max(1, len(hand) - 1))
        used = hand_w + step * (count - 1)
        left = (width - used) / 2
        south_y = height - hand_h - 1
        rects = [(left + index * step, south_y, hand_w, hand_h) for index in range(len(hand))]
        discard_h = min(36, max(28, south_y - 24))
        discard_w = discard_h * 0.70
        discard = ((width - discard_w) / 2, 20, discard_w, discard_h)
        draw_h = max(16, discard_h * 0.56)
        draw_w = draw_h * 0.72
        pile = (width - draw_w - 3, 24, draw_w, draw_h)
        colors = []
        bw = (width - 18) / 4
        for index in range(4):
            colors.append((6 + index * (bw + 2), height / 2 - 10, bw - 2, 20))
        seats = {
            WEST: (3, 20, 12, 16),
            NORTH: (width / 2 - 24, 1, 12, 15),
            EAST: (width - 72, 24, 12, 16),
        }
        return {"hand": rects, "draw": pile, "discard": discard, "colors": colors, "seats": seats}

    def _hit_hand(self, x, y, rects):
        for index in range(len(rects) - 1, -1, -1):
            if _contains(rects[index], x, y):
                return index
        return None

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.hands[YOU] and self.phase != "over":
            return
        layout = self._layout(width, height)
        self._draw_seats(cr, layout)
        self._draw_pile(cr, *layout["draw"])
        self._draw_center(cr, layout)
        if len(self.hands[YOU]) == 1 and self.phase != "over":
            text(cr, "UNO", width / 2 - 16, layout["discard"][1] - 11, 32, 10, 8, rgb("#f0d36a"), weight="bold")
        if self.phase == "color":
            for color, rect in enumerate(layout["colors"]):
                fill_round(cr, *rect, 5, COLORS[color])
            return
        hand = self.hands[YOU]
        legal = set(self._legals(YOU)) if self.turn == YOU and self.phase == "play" else set()
        for index, rect in enumerate(layout["hand"]):
            card = hand[index]
            self._draw_card(
                cr,
                *rect,
                card,
                dim=self.turn == YOU and self.phase == "play" and not self.pending and card not in legal and not self.anim,
                hot=index == self.cursor and self.turn == YOU,
            )

    def _draw_seats(self, cr, layout):
        labels = {WEST: "W", NORTH: "N", EAST: "E"}
        for player, rect in layout["seats"].items():
            count = len(self.hands[player])
            active = player == self.turn and self.phase == "play"
            show = min(count, 5)
            x, y, w, h = rect
            gap = 5
            for index in range(show):
                self._draw_back(cr, x + index * gap, y, w, h, active and index == show - 1)
            text(cr, labels[player], x - 1, y + h - 1, w, 9, 7, INK if active else MUTED, weight="bold")
            text(cr, str(count), x + max(0, show - 1) * gap + w + 1, y, 12, h, 8, INK if active else MUTED, weight="bold")

    def _draw_back(self, cr, x, y, w, h, hot):
        fill_round(cr, x, y, w, h, 2, PAPER if hot else rgb("#2f6fbe"))
        fill_round(cr, x + 1.5, y + 2, w - 3, h - 4, 2, rgb("#1d4e86") if hot else rgb("#163e78"))

    def _draw_center(self, cr, layout):
        x, y, w, h = layout["discard"]
        flying = bool(self.anim and self.anim["kind"] == "play")
        shown = self.pile[:-1] if flying else self.pile
        if not shown and not flying:
            shown = [self.discard]
        for index, card in enumerate(shown[-3:]):
            self._draw_card(cr, x + index * 2, y + index, w, h, card, accent=self.color, big=True)
        if not self.anim:
            return
        t = self.anim["t"] / max(1, self.anim["steps"])
        ease = t * t * (3 - 2 * t)
        if self.anim["kind"] == "play":
            start = self._seat_point(self.anim["player"], layout)
            card = self.discard
        else:
            start = (layout["draw"][0], layout["draw"][1])
            card = None
        end = (x, y) if self.anim["kind"] == "play" else self._seat_point(self.anim["player"], layout)
        fx = start[0] + (end[0] - start[0]) * ease
        fy = start[1] + (end[1] - start[1]) * ease
        if card is None:
            self._draw_back(cr, fx, fy, layout["draw"][2], layout["draw"][3], False)
        else:
            self._draw_card(cr, fx, fy, w, h, card, accent=self.color, big=True)

    def _seat_point(self, player, layout):
        if player == YOU:
            hand = layout["hand"]
            if not hand:
                return (layout["discard"][0], layout["discard"][1] + 30)
            rect = hand[len(hand) // 2]
            return rect[0], rect[1]
        rect = layout["seats"][player]
        return rect[0], rect[1]

    def _draw_pile(self, cr, x, y, w, h):
        self._draw_back(cr, x - 4, y + 2, w, h, False)
        self._draw_back(cr, x - 2, y + 1, w, h, False)
        self._draw_back(cr, x, y, w, h, False)

    def _draw_card(self, cr, x, y, w, h, card, dim=False, hot=False, accent=None, big=False):
        color, rank = card
        if rank >= 13:
            fill_round(cr, x, y, w, h, 4, PAPER)
            fill_round(cr, x + 1.5, y + 1.5, w / 2 - 1.5, h / 2 - 1.5, 2, COLORS[0])
            fill_round(cr, x + w / 2, y + 1.5, w / 2 - 1.5, h / 2 - 1.5, 2, COLORS[3])
            fill_round(cr, x + 1.5, y + h / 2, w / 2 - 1.5, h / 2 - 1.5, 2, COLORS[2])
            fill_round(cr, x + w / 2, y + h / 2, w / 2 - 1.5, h / 2 - 1.5, 2, COLORS[1])
            ink = rgb("#1a1a1e")
        else:
            fill_round(cr, x, y, w, h, 4, COLORS[color])
            fill_round(cr, x + 2, y + 2, w - 4, h - 4, 3, PAPER)
            ink = COLORS[color]
        label = "+4" if rank == 14 else "+2" if rank == 12 else "" if rank in (10, 11, 13) else str(rank)
        if label:
            text(cr, label, x, y, w, h, min(16 if big else 11, h * 0.46), ink, weight="bold")
        else:
            self._draw_symbol(cr, x, y, w, h, rank, ink)
        if accent is not None and rank >= 13:
            fill_round(cr, x + w / 2 - 5, y + h - 8, 10, 5, 2, COLORS[accent])
        if dim:
            fill_round(cr, x, y, w, h, 4, (0.05, 0.08, 0.07, 0.55))
        if hot:
            cr.set_source_rgb(0.96, 0.9, 0.55)
            cr.set_line_width(1.8)
            cr.rectangle(x + 0.6, y + 0.6, w - 1.2, h - 1.2)
            cr.stroke()

    def _draw_symbol(self, cr, x, y, w, h, rank, ink):
        cx = x + w / 2
        cy = y + h / 2
        radius = min(w, h) * 0.22
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, min(w, h) * 0.08))
        if rank == 10:
            cr.arc(cx, cy, radius, 0, 6.3)
            cr.stroke()
            cr.move_to(cx - radius * 0.75, cy + radius * 0.75)
            cr.line_to(cx + radius * 0.75, cy - radius * 0.75)
            cr.stroke()
            return
        if rank == 11:
            cr.move_to(cx - radius, cy - radius * 0.15)
            cr.line_to(cx + radius * 0.2, cy - radius * 0.15)
            cr.line_to(cx, cy - radius * 0.85)
            cr.line_to(cx + radius, cy - radius * 0.15)
            cr.move_to(cx + radius, cy + radius * 0.15)
            cr.line_to(cx - radius * 0.2, cy + radius * 0.15)
            cr.line_to(cx, cy + radius * 0.85)
            cr.line_to(cx - radius, cy + radius * 0.15)
            cr.stroke()
            return
        text(cr, "W", x, y, w, h, min(14, h * 0.4), ink, weight="bold")


def _contains(rect, x, y):
    if not rect:
        return False
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


def self_check():
    deck = fresh_deck()
    assert len(deck) == 108
    game = UnoGame({"wins": 0})
    game.begin()
    game.discard = (0, 5)
    game.color = 0
    game.pending = 0
    game.hands[0] = [(0, 3), (1, 5), (4, 13), (2, 9)]
    assert (0, 3) in game._legals(0)
    assert (1, 5) in game._legals(0)
    assert (2, 9) not in game._legals(0)
    game.hands[0] = [(1, 2), (4, 14)]
    assert game._legals(0) == [(4, 14)]
    layout = game._layout(200, 104)
    assert layout["draw"][0] > layout["discard"][0] + layout["discard"][2]
    assert layout["seats"][WEST][0] < layout["discard"][0]
    assert layout["seats"][EAST][0] > layout["discard"][0]
    assert layout["seats"][NORTH][1] < layout["discard"][1]
    print("uno ok")
