"""Four-player Hearts on the tiny table.

Pass three cards left, right, across, then hold. The two of clubs leads.
Follow suit. Hearts and the queen of spades score. First to 100 loses
the match; the lowest score wins. Click a card, or use the arrow keys
and Enter.
"""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import draw_suit, fill_round, rgb, round_rect, text

TARGET = 100
TWO_CLUBS = (0, 0)
QUEEN_HEARTS = (2, 10)
QUEEN_SPADES = (3, 10)
RANK_NAMES = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
PASS_OFFSET = (1, 3, 2)
PASS_NAME = ("left", "right", "across", "hold")
FULL = ("You", "West", "North", "East")
SHORT = ("You", "W", "N", "E")

FELT = rgb("#16352c")
FELT_DEEP = rgb("#102820")
INK = rgb("#f4f4f6")
MUTED = rgb("#c5d5cc")
PAPER = rgb("#f7f4ec")
PAPER_DIM = rgb("#c9c3b6")
RED = rgb("#c83333")
BLACK = rgb("#1a1a1e")
GOLD = rgb("#e6c15a")
SLOT = (1, 1, 1, 0.07)
SLOT_HOT = (0.90, 0.78, 0.42, 0.16)

LEFT_KEYS = {Gdk.KEY_Left, Gdk.KEY_KP_Left, Gdk.KEY_a, Gdk.KEY_A}
RIGHT_KEYS = {Gdk.KEY_Right, Gdk.KEY_KP_Right, Gdk.KEY_d, Gdk.KEY_D}
PLAY_KEYS = {Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space}


def sort_hand(hand):
    order = {0: 0, 1: 1, 3: 2, 2: 3}
    hand.sort(key=lambda card: (order[card[0]], card[1]))


def fresh_deck():
    deck = [(suit, rank) for suit in range(4) for rank in range(13)]
    random.shuffle(deck)
    hands = [deck[index * 13 : (index + 1) * 13] for index in range(4)]
    for hand in hands:
        sort_hand(hand)
    return hands


def is_heart(card):
    return card[0] == 2


def is_penalty(card):
    return is_heart(card) or card == QUEEN_SPADES


def trick_points(trick):
    return sum(13 if card == QUEEN_SPADES else 1 if is_heart(card) else 0 for _player, card in trick)


def trick_loot(trick):
    hearts = 0
    queen_hearts = False
    queen_spades = False
    for _player, card in trick:
        if is_heart(card):
            hearts += 1
        if card == QUEEN_HEARTS:
            queen_hearts = True
        if card == QUEEN_SPADES:
            queen_spades = True
    return hearts, queen_hearts, queen_spades


def trick_winner(trick):
    lead = trick[0][1][0]
    winner = trick[0]
    for item in trick[1:]:
        card = item[1]
        if card[0] == lead and card[1] > winner[1][1]:
            winner = item
    return winner[0]


def legal_cards(hand, trick, hearts_broken, first_trick):
    cards = list(hand)
    if not cards:
        return []
    if not trick:
        if TWO_CLUBS in cards:
            return [TWO_CLUBS]
        if not hearts_broken and any(not is_heart(card) for card in cards):
            return [card for card in cards if not is_heart(card)]
        return cards
    lead = trick[0][1][0]
    follow = [card for card in cards if card[0] == lead]
    choices = follow if follow else cards
    if first_trick:
        safe = [card for card in choices if not is_penalty(card)]
        if safe:
            return safe
    return choices


def ai_choose(hand, trick, hearts_broken, first_trick, level="medium", seen=None, taken=None, player=1):
    choices = legal_cards(hand, trick, hearts_broken, first_trick)
    if not choices:
        return None
    if level == "easy":
        return _easy_choose(choices, trick)
    if level == "hard":
        return _hard_choose(hand, choices, trick, hearts_broken, seen or set(), taken, player)
    return _medium_choose(choices, trick)


def _easy_choose(choices, trick):
    if not trick:
        return max(choices, key=lambda card: card[1])
    lead = trick[0][1][0]
    follow = [card for card in choices if card[0] == lead]
    if follow:
        return max(follow, key=lambda card: card[1])
    return min(choices, key=lambda card: (is_penalty(card), card[1]))


def _medium_choose(choices, trick):
    if not trick:
        pool = [card for card in choices if card != QUEEN_SPADES] or choices
        return min(pool, key=lambda card: (card[1], card[0]))
    lead = trick[0][1][0]
    winning = max((card for _player, card in trick if card[0] == lead), key=lambda card: card[1])
    follow = [card for card in choices if card[0] == lead]
    if follow:
        under = [card for card in follow if card[1] < winning[1]]
        if under:
            return max(under, key=lambda card: card[1])
        if trick_points(trick):
            return max(follow, key=lambda card: card[1])
        return min(follow, key=lambda card: card[1])
    if QUEEN_SPADES in choices:
        return QUEEN_SPADES
    hearts = [card for card in choices if is_heart(card)]
    if hearts:
        return max(hearts, key=lambda card: card[1])
    return max(choices, key=lambda card: card[1])


def _hard_choose(hand, choices, trick, hearts_broken, seen, taken, player):
    shooting = bool(taken) and taken[player] >= 18
    if not trick:
        return _hard_lead(hand, choices, hearts_broken, seen, shooting)
    lead = trick[0][1][0]
    winning = max((card for _seat, card in trick if card[0] == lead), key=lambda card: card[1])
    follow = [card for card in choices if card[0] == lead]
    last = len(trick) == 3
    pointed = trick_points(trick) > 0
    leader = trick_winner(trick)
    if follow:
        if shooting:
            return max(follow, key=lambda card: card[1])
        under = [card for card in follow if card[1] < winning[1]]
        if last and not pointed:
            over = [card for card in follow if card[1] > winning[1]]
            if over:
                return max(over, key=lambda card: card[1])
            return max(follow, key=lambda card: card[1])
        if under:
            return max(under, key=lambda card: card[1]) if last else min(under, key=lambda card: card[1])
        return max(follow, key=lambda card: card[1])
    if shooting:
        if QUEEN_SPADES in choices:
            return QUEEN_SPADES
        hearts = [card for card in choices if is_heart(card)]
        if hearts:
            return max(hearts, key=lambda card: card[1])
    feeding = bool(taken) and leader != player and taken[leader] >= 15
    if feeding:
        safe = [card for card in choices if not is_penalty(card)]
        if safe:
            return max(safe, key=lambda card: card[1])
    if QUEEN_SPADES in choices:
        return QUEEN_SPADES
    hearts = [card for card in choices if is_heart(card)]
    if hearts:
        return max(hearts, key=lambda card: card[1])
    return max(choices, key=lambda card: (card[1], card[0] == 3))


def _hard_lead(hand, choices, hearts_broken, seen, shooting):
    pool = list(choices)
    if shooting:
        return max(pool, key=lambda card: (is_penalty(card), card[1]))
    if not hearts_broken and any(not is_heart(card) for card in pool):
        pool = [card for card in pool if not is_heart(card)]
    if any(card != QUEEN_SPADES for card in pool):
        pool = [card for card in pool if card != QUEEN_SPADES]
    higher_out = any((3, rank) not in seen and (3, rank) not in hand for rank in (11, 12))
    if QUEEN_SPADES in hand and higher_out and any(card[0] != 3 for card in pool):
        pool = [card for card in pool if card[0] != 3]
    counts = {}
    for card in pool:
        counts[card[0]] = counts.get(card[0], 0) + 1
    return min(pool, key=lambda card: (-counts[card[0]], 0 if card[0] in (0, 1) else 1, card[1]))


def ai_pass(hand, level="medium"):
    if level == "easy":
        ranked = sorted(hand, key=lambda card: (card[1], card[0]))
    elif level == "hard":
        def danger(card):
            suit_count = sum(1 for other in hand if other[0] == card[0])
            if card == QUEEN_SPADES:
                return 200
            if card[0] == 3 and card[1] >= 11:
                return 90 + card[1]
            if is_heart(card):
                return 60 + card[1]
            if card[1] >= 11 and suit_count <= 3:
                return 40 + card[1]
            if card[1] >= 11:
                return 25 + card[1]
            return card[1]

        ranked = sorted(hand, key=danger, reverse=True)
    else:
        def danger(card):
            if card == QUEEN_SPADES:
                return 100
            if is_heart(card):
                return 50 + card[1]
            if card[0] == 3:
                return 30 + card[1]
            return card[1]

        ranked = sorted(hand, key=danger, reverse=True)
    picked = []
    for card in ranked:
        if card == TWO_CLUBS:
            continue
        picked.append(card)
        if len(picked) == 3:
            break
    return picked


def apply_scores(scores, taken):
    moon = next((index for index, points in enumerate(taken) if points == 26), None)
    if moon is None:
        delta = list(taken)
    else:
        delta = [0 if index == moon else 26 for index in range(4)]
    return [scores[index] + delta[index] for index in range(4)], delta, moon


def _contains(rect, x, y):
    if rect is None:
        return False
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


class HeartsGame(Game):
    game_id = "hearts"
    title = "Hearts"
    accent = (0.86, 0.32, 0.38)

    def begin(self):
        super().begin()
        self.view = (200, 104)
        self.phase = "pick"
        self.level = "medium"
        self.pick = 1
        self.hands = [[], [], [], []]
        self.scores = [0, 0, 0, 0]
        self.played = set()

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        self.view = (width, height)
        if self.started:
            return False
        self.started = True
        return self.phase == "play" and self.turn != 0

    def _new_match(self):
        self.scores = [0, 0, 0, 0]
        self.pass_dir = 0
        self._new_hand()

    def _new_hand(self):
        self.hands = fresh_deck()
        self.selected = set()
        self.trick = []
        self.taken = [0, 0, 0, 0]
        self.got_hearts = [0, 0, 0, 0]
        self.got_qh = [False, False, False, False]
        self.got_qs = [False, False, False, False]
        self.hand_delta = [0, 0, 0, 0]
        self.moon = None
        self.tricks_done = 0
        self.hearts_broken = False
        self.turn = 0
        self.cursor = 0
        self.played = set()
        if self.pass_dir == 3:
            self._start_play()
        else:
            self.phase = "pass"
            self._place_cursor()

    def _start_play(self):
        self.phase = "play"
        self.trick = []
        self.tricks_done = 0
        self.hearts_broken = False
        self.taken = [0, 0, 0, 0]
        self.turn = next(index for index, hand in enumerate(self.hands) if TWO_CLUBS in hand)
        self._place_cursor()

    def _place_cursor(self):
        hand = self.hands[0]
        if not hand:
            self.cursor = 0
            return
        self.cursor = max(0, min(self.cursor, len(hand) - 1))
        if self.phase == "play" and self.turn == 0:
            legal = set(self._legal(0))
            if hand[self.cursor] in legal:
                return
            for index, card in enumerate(hand):
                if card in legal:
                    self.cursor = index
                    return

    def _legal(self, player):
        return legal_cards(
            self.hands[player],
            self.trick,
            self.hearts_broken,
            self.tricks_done == 0,
        )

    def _exchange(self):
        if len(self.selected) != 3 or self.pass_dir == 3:
            return
        offset = PASS_OFFSET[self.pass_dir]
        bundles = [ai_pass(hand, self.level) for hand in self.hands]
        bundles[0] = [self.hands[0][index] for index in sorted(self.selected)]
        kept = []
        for index, hand in enumerate(self.hands):
            drop = set(bundles[index])
            kept.append([card for card in hand if card not in drop])
        for index, bundle in enumerate(bundles):
            kept[(index + offset) % 4].extend(bundle)
        self.hands = kept
        for hand in self.hands:
            sort_hand(hand)
        self.selected = set()
        self._start_play()

    def _play_card(self, player, card):
        legal = self._legal(player)
        if card not in legal:
            return False
        self.hands[player].remove(card)
        self.trick.append((player, card))
        self.played.add(card)
        if is_heart(card):
            self.hearts_broken = True
        if len(self.trick) == 4:
            self.phase = "pause"
        else:
            self.turn = (player + 1) % 4
            self.phase = "play"
        if player == 0:
            self._place_cursor()
        return True

    def _your_loot(self):
        hearts = self.got_hearts[0]
        queen_hearts = self.got_qh[0]
        queen_spades = self.got_qs[0]
        if self.phase == "pause" and len(self.trick) == 4 and trick_winner(self.trick) == 0:
            extra_hearts, extra_qh, extra_qs = trick_loot(self.trick)
            hearts += extra_hearts
            queen_hearts = queen_hearts or extra_qh
            queen_spades = queen_spades or extra_qs
        return hearts, queen_hearts, queen_spades

    def _standings(self):
        order = sorted(range(4), key=lambda player: (self.scores[player], player != 0, player))
        rows = []
        place = 0
        previous = None
        for index, player in enumerate(order):
            score = self.scores[player]
            if score != previous:
                place = index + 1
                previous = score
            rows.append((place, player, score, self.hand_delta[player]))
        return rows

    def _resolve(self):
        winner = trick_winner(self.trick)
        hearts, queen_hearts, queen_spades = trick_loot(self.trick)
        self.taken[winner] += trick_points(self.trick)
        self.got_hearts[winner] += hearts
        self.got_qh[winner] = self.got_qh[winner] or queen_hearts
        self.got_qs[winner] = self.got_qs[winner] or queen_spades
        self.trick = []
        self.tricks_done += 1
        if self.tricks_done >= 13:
            self._finish_hand()
            return
        self.turn = winner
        self.phase = "play"
        self._place_cursor()

    def _finish_hand(self):
        self.scores, self.hand_delta, self.moon = apply_scores(self.scores, self.taken)
        self.pass_dir = (self.pass_dir + 1) % 4
        if any(score >= TARGET for score in self.scores):
            self.phase = "game_over"
            self._record()
        else:
            self.phase = "hand_over"

    def _record(self):
        mine = self.scores[0]
        best = int(self.record.get("best_score", -1))
        if best < 0 or mine < best:
            self.record["best_score"] = mine
            self._mark()
        lowest = min(self.scores)
        if mine == lowest and self.scores.count(lowest) == 1:
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self._mark()

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase == "pause":
            return 1100
        if self.phase == "play" and self.turn != 0:
            if not self.trick:
                return 950
            return 780
        return None

    def on_timeout(self):
        if self.phase == "pause":
            self._resolve()
            return
        if self.phase == "play" and self.turn != 0:
            card = ai_choose(
                self.hands[self.turn],
                self.trick,
                self.hearts_broken,
                self.tricks_done == 0,
                self.level,
                self.played,
                self.taken,
                self.turn,
            )
            self._play_card(self.turn, card)

    def _levels(self, width, height):
        labels = ("easy", "medium", "hard")
        bw, bh = 58, 22
        gap = 4
        total = bw * 3 + gap * 2
        x = (width - total) / 2
        y = height / 2 - 2
        return [(label, (x + index * (bw + gap), y, bw, bh)) for index, label in enumerate(labels)]

    def _choose_level(self, level):
        self.level = level
        self.pick = ("easy", "medium", "hard").index(level)
        self._new_match()
        self._act("arm")

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase == "pick":
            if keyval in LEFT_KEYS:
                self.pick = (self.pick - 1) % 3
            elif keyval in RIGHT_KEYS:
                self.pick = (self.pick + 1) % 3
            elif Gdk.KEY_1 <= keyval <= Gdk.KEY_3:
                self._choose_level(("easy", "medium", "hard")[keyval - Gdk.KEY_1])
            elif Gdk.KEY_KP_1 <= keyval <= Gdk.KEY_KP_3:
                self._choose_level(("easy", "medium", "hard")[keyval - Gdk.KEY_KP_1])
            elif keyval in PLAY_KEYS:
                self._choose_level(("easy", "medium", "hard")[self.pick])
            return
        if self.phase in ("hand_over", "game_over"):
            if keyval in PLAY_KEYS:
                self._continue()
            return
        if keyval in LEFT_KEYS:
            self._move_cursor(-1)
            return
        if keyval in RIGHT_KEYS:
            self._move_cursor(1)
            return
        if self.phase == "pass":
            if keyval == Gdk.KEY_space:
                self._toggle(self.cursor)
                return
            if keyval in PLAY_KEYS and len(self.selected) == 3:
                self._exchange()
                self._act("arm")
            return
        if keyval in PLAY_KEYS and self.phase == "play" and self.turn == 0:
            self._try_human(self.cursor)

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase == "pick":
            for level, rect in self._levels(width, height):
                if _contains(rect, x, y):
                    self._choose_level(level)
                    return
            return
        if self.phase in ("hand_over", "game_over"):
            self._continue()
            return
        layout = self._layout(width, height)
        if self.phase == "pass" and len(self.selected) == 3 and _contains(layout["button"], x, y):
            self._exchange()
            self._act("arm")
            return
        index = self._hit_hand(x, y, layout["hand"])
        if index is None:
            return
        self.cursor = index
        if self.phase == "pass":
            self._toggle(index)
            return
        if self.phase == "play" and self.turn == 0:
            self._try_human(index)

    def _continue(self):
        if self.phase == "game_over":
            self._new_match()
        else:
            self._new_hand()
        self.started = False
        self._act("stop")

    def _move_cursor(self, step):
        count = len(self.hands[0])
        if count <= 0:
            return
        self.cursor = (self.cursor + step) % count

    def _toggle(self, index):
        if index in self.selected:
            self.selected.remove(index)
            return
        if len(self.selected) >= 3:
            return
        self.selected.add(index)

    def _try_human(self, index):
        hand = self.hands[0]
        if index < 0 or index >= len(hand):
            return
        if self._play_card(0, hand[index]):
            self._act("arm")

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "pick":
            return "Choose level"
        if self.phase == "pass":
            return f"{len(self.selected)}/3 {PASS_NAME[self.pass_dir]}"
        if self.phase == "pause" and len(self.trick) == 4:
            winner = trick_winner(self.trick)
            points = trick_points(self.trick)
            if points:
                return f"{FULL[winner]} +{points}"
            return FULL[winner]
        if self.phase == "play":
            if self.turn == 0:
                got = self.taken[0]
                return f"You +{got}" if got else "Your play"
            if not self.trick:
                return f"{FULL[self.turn]} leads"
            return FULL[self.turn]
        if self.phase == "hand_over":
            return "Next hand"
        if self.phase == "game_over":
            return "New game"
        return ""

    def menu_line(self):
        wins = int(self.record.get("wins", 0))
        best = int(self.record.get("best_score", -1))
        if wins > 0:
            return f"Won {wins}"
        if best >= 0:
            return f"Best {best}"
        return "To 100"

    def _layout(self, width, height):
        score_h = 12
        count = len(self.hands[0])
        slots_n = max(1, count)
        card_h = min(32, max(26, height * 0.30))
        gap = 1
        side = 2
        card_w = min(24, (width - side * 2 - gap * (slots_n - 1)) / slots_n)
        used = card_w * slots_n + gap * (slots_n - 1)
        x0 = (width - used) / 2
        hand_y = height - card_h - 1
        lift = 6
        hand = []
        for index in range(count):
            y = hand_y - (lift if index in self.selected else 0)
            hand.append((x0 + index * (card_w + gap), y, card_w, card_h))
        table_top = score_h + 1
        table_bottom = hand_y - 2
        trick_h = max(16, (table_bottom - table_top - 3) / 2)
        trick_w = min(20, trick_h * 0.78)
        north_y = table_top
        south_y = table_bottom - trick_h
        mid_y = (north_y + trick_h + south_y) / 2 - trick_h / 2
        cx = width / 2
        slots = {
            2: (cx - trick_w / 2, north_y, trick_w, trick_h),
            1: (3, mid_y, trick_w, trick_h),
            3: (width - trick_w - 3, mid_y, trick_w, trick_h),
            0: (cx - trick_w / 2, south_y, trick_w, trick_h),
        }
        button = None
        if self.phase == "pass":
            bw, bh = 76, 15
            button = ((width - bw) / 2, (table_top + table_bottom - bh) / 2, bw, bh)
        return {
            "hand": hand,
            "slots": slots,
            "button": button,
            "score_h": score_h,
            "hand_y": hand_y,
        }

    def _hit_hand(self, x, y, rects):
        order = sorted(range(len(rects)), key=lambda index: (index in self.selected, index), reverse=True)
        for index in order:
            if _contains(rects[index], x, y):
                return index
        return None

    def draw(self, cr, width, height):
        cr.set_source_rgb(*FELT)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if self.phase == "pick":
            text(cr, "Level", 8, 12, width - 16, 16, 12, INK, weight="bold")
            for index, (level, rect) in enumerate(self._levels(width, height)):
                hot = index == self.pick
                fill_round(cr, *rect, 6, GOLD if hot else (1, 1, 1, 0.12))
                text(cr, level.capitalize(), rect[0], rect[1], rect[2], rect[3], 9, FELT_DEEP if hot else INK, weight="bold")
            return
        if not self.started and not self.hands:
            return
        layout = self._layout(width, height)
        cr.set_source_rgb(*FELT_DEEP)
        cr.rectangle(0, layout["hand_y"] - 2, width, height)
        cr.fill()
        self._draw_scores(cr, width, layout["score_h"])
        self._draw_table(cr, layout)
        self._draw_hand(cr, layout["hand"])
        if self.phase in ("hand_over", "game_over"):
            self._draw_summary(cr, width, height)

    def _badge_width(self):
        hearts, queen_hearts, queen_spades = self._your_loot()
        if not hearts and not queen_hearts and not queen_spades:
            return 0
        width = 4
        if hearts:
            width += 18
        if queen_hearts:
            width += 16
        if queen_spades:
            width += 16
        return width + 2

    def _draw_badge(self, cr, width, score_h):
        badge_w = self._badge_width()
        if not badge_w:
            return 0
        hearts, queen_hearts, queen_spades = self._your_loot()
        x = width - badge_w - 1
        fill_round(cr, x, 1, badge_w, score_h - 2, 4, PAPER)
        icon = min(3.6, score_h * 0.30)
        cursor = x + 3
        cy = score_h / 2
        if hearts:
            draw_suit(cr, 2, cursor + icon, cy + 0.4, icon, RED)
            text(cr, str(hearts), cursor + icon * 2, 0, 9, score_h, 7, RED, weight="bold", align="left")
            cursor += 18
        if queen_hearts:
            text(cr, "Q", cursor, 0, 7, score_h, 7, RED, weight="bold", align="left")
            draw_suit(cr, 2, cursor + 8, cy + 0.4, icon * 0.9, RED)
            cursor += 16
        if queen_spades:
            text(cr, "Q", cursor, 0, 7, score_h, 7, BLACK, weight="bold", align="left")
            draw_suit(cr, 3, cursor + 8, cy + 0.4, icon * 0.9, BLACK)
        return badge_w

    def _draw_scores(self, cr, width, score_h):
        cr.set_source_rgb(*FELT_DEEP)
        cr.rectangle(0, 0, width, score_h)
        cr.fill()
        badge_w = self._draw_badge(cr, width, score_h)
        hot = self.turn if self.phase in ("play", "pause") else None
        cell = (width - badge_w) / 4
        for index, label in enumerate(SHORT):
            color = GOLD if index == hot else INK if index == 0 else MUTED
            text(cr, f"{label} {self.scores[index]}", index * cell, 0, cell, score_h, 8, color, weight="bold")

    def _draw_table(self, cr, layout):
        played = {player: card for player, card in self.trick}
        active = self.turn if self.phase == "play" else None
        for player, rect in layout["slots"].items():
            x, y, w, h = rect
            fill_round(cr, x, y, w, h, 3, SLOT_HOT if player == active else SLOT)
            card = played.get(player)
            if card is not None:
                self._draw_card(cr, x, y, w, h, card)
            elif self.phase == "play" and player != 0:
                text(cr, SHORT[player], x, y, w, h, 8, MUTED)
        if self.phase == "pass" and layout["button"] is not None:
            x, y, w, h = layout["button"]
            ready = len(self.selected) == 3
            fill_round(cr, x, y, w, h, 8, self.accent if ready else (1, 1, 1, 0.08))
            label = f"Pass {PASS_NAME[self.pass_dir]}" if ready else "Choose 3"
            text(cr, label, x, y, w, h, 9, INK if ready else MUTED, weight="bold")

    def _draw_hand(self, cr, rects):
        legal = set()
        show_legal = self.phase == "play" and self.turn == 0
        if show_legal:
            legal = set(self._legal(0))
        order = [index for index in range(len(rects)) if index not in self.selected]
        order += [index for index in range(len(rects)) if index in self.selected]
        hand = self.hands[0]
        for index in order:
            card = hand[index]
            dim = show_legal and card not in legal
            yours = self.phase == "pass" or (self.phase == "play" and self.turn == 0)
            self._draw_card(
                cr,
                *rects[index],
                card,
                dim=dim,
                hot=index == self.cursor and yours,
                picked=index in self.selected,
            )

    def _draw_card(self, cr, x, y, w, h, card, dim=False, hot=False, picked=False):
        fill_round(cr, x, y, w, h, 2.5, PAPER_DIM if dim else PAPER)
        suit, rank = card
        color = RED if suit in (1, 2) else BLACK
        rank_h = min(13, h * 0.46)
        label = RANK_NAMES[rank]
        size = min(9, rank_h * 0.72)
        if len(label) > 1:
            size = min(size, 7.5)
        text(cr, label, x + 0.5, y + 0.5, w - 1, rank_h, size, color, weight="bold")
        suit_size = min((w - 2) * 0.46, (h - rank_h - 2) * 0.46)
        draw_suit(cr, suit, x + w / 2, y + rank_h + (h - rank_h) * 0.50, suit_size, color)
        if dim:
            fill_round(cr, x, y, w, h, 3, (0.05, 0.08, 0.07, 0.38))
        cr.set_line_width(1.6 if hot or picked else 1)
        if hot:
            cr.set_source_rgb(*GOLD)
        elif picked:
            cr.set_source_rgb(*self.accent)
        else:
            cr.set_source_rgb(0.62, 0.58, 0.50)
        round_rect(cr, x + 0.5, y + 0.5, max(1, w - 1), max(1, h - 1), 3)
        cr.stroke()

    def _draw_summary(self, cr, width, height):
        cr.set_source_rgb(0.07, 0.13, 0.11)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if self.phase == "game_over":
            lowest = min(self.scores)
            winners = [index for index, score in enumerate(self.scores) if score == lowest]
            if winners == [0]:
                title = "You win"
            elif 0 in winners:
                title = "Tie"
            elif len(winners) == 1:
                title = f"{FULL[winners[0]]} wins"
            else:
                title = "Tie"
            foot = "Click for a new game"
        elif self.moon is not None:
            title = "Shot the moon"
            foot = "Click for the next hand"
        else:
            title = "Best on top"
            foot = "Click for the next hand"
        text(cr, title, 4, 2, width - 8, 13, 11, INK, weight="bold")
        rows = self._standings()
        top = 16
        foot_h = 12
        line = (height - top - foot_h - 2) / max(1, len(rows))
        for index, (place, player, score, delta) in enumerate(rows):
            y = top + index * line
            color = GOLD if player == 0 else INK
            name = "You" if player == 0 else FULL[player]
            text(cr, str(place), 16, y, 14, line, 9, color, weight="bold", align="left")
            text(cr, name, 30, y, 58, line, 9, color, weight="bold", align="left")
            text(cr, str(score), 88, y, 42, line, 9, color, weight="bold", align="right")
            text(cr, f"+{delta}", 132, y, 50, line, 8, MUTED, align="right")
        text(cr, foot, 4, height - foot_h - 1, width - 8, foot_h, 8, MUTED)


def self_check():
    def assert_legal_cases():
        mixed = [(0, 0), (2, 12), (1, 3)]
        assert legal_cards(mixed, [], False, True) == [TWO_CLUBS]
        no_club = [(2, 5), (1, 2), (3, 10)]
        assert legal_cards(no_club, [], False, False) == [(1, 2), (3, 10)]
        only_hearts = [(2, 0), (2, 9)]
        assert legal_cards(only_hearts, [], False, False) == only_hearts
        hand = [(0, 4), (0, 11), (2, 3), (3, 10)]
        trick = [(1, (0, 2))]
        assert legal_cards(hand, trick, False, True) == [(0, 4), (0, 11)]
        void = [(2, 3), (3, 10), (1, 4)]
        assert legal_cards(void, trick, False, True) == [(1, 4)]
        assert set(legal_cards(void, trick, True, False)) == set(void)

    assert_legal_cases()
    scores, delta, moon = apply_scores([10, 10, 10, 10], [26, 0, 0, 0])
    assert moon == 0 and scores == [10, 36, 36, 36] and delta[0] == 0
    scores, _delta, moon = apply_scores([0, 0, 0, 0], [4, 13, 9, 0])
    assert moon is None and scores == [4, 13, 9, 0]

    queen_hand = [(3, 10), (2, 12), (2, 11), (0, 0), (1, 0), (1, 1), (0, 2), (0, 3), (1, 2), (1, 3), (0, 4), (1, 4), (0, 5)]
    assert QUEEN_SPADES not in ai_pass(queen_hand, "easy")
    assert QUEEN_SPADES in ai_pass(queen_hand, "hard")
    void = [(3, 10), (1, 0), (2, 3)]
    lead = [(0, (0, 5))]
    assert ai_choose(void, lead, True, False, "hard") == QUEEN_SPADES
    assert ai_choose(void, lead, True, False, "easy") == (1, 0)
    follow = [(0, 3), (0, 10), (1, 1)]
    high = [(1, (0, 12))]
    assert ai_choose(follow, high, False, False, "hard") == (0, 3)
    assert ai_choose(follow, high, False, False, "medium") == (0, 10)
    assert ai_choose(follow, high, False, False, "easy") == (0, 10)

    random.seed(7)
    game = HeartsGame({"wins": 0, "best_score": -1})
    game._choose_level("medium")
    finished = 0
    for _match in range(12):
        game.begin()
        game._choose_level("medium")
        game.ensure(200, 104)
        guard = 0
        while game.phase != "game_over" and guard < 4000:
            guard += 1
            if game.phase == "pass":
                wanted = set(ai_pass(game.hands[0]))
                game.selected = {index for index, card in enumerate(game.hands[0]) if card in wanted}
                assert len(game.selected) == 3
                before = [tuple(sorted(hand)) for hand in game.hands]
                game._exchange()
                flat = [card for hand in game.hands for card in hand]
                assert len(flat) == 52 and len(set(flat)) == 52
                assert all(len(hand) == 13 for hand in game.hands)
                assert any(hands != hands_before for hands, hands_before in zip(
                    [tuple(sorted(hand)) for hand in game.hands], before
                ))
            elif game.phase == "play":
                player = game.turn
                before = len(game.trick)
                card = ai_choose(
                    game.hands[player],
                    game.trick,
                    game.hearts_broken,
                    game.tricks_done == 0,
                )
                assert card in game._legal(player)
                if game.tricks_done == 0 and before == 0:
                    assert card == TWO_CLUBS
                if before == 0 and not game.hearts_broken and any(not is_heart(item) for item in game.hands[player]):
                    assert not is_heart(card)
                assert game._play_card(player, card)
                if before > 0 and len(game.trick) == before + 1:
                    lead = game.trick[0][1][0]
                    played = game.trick[-1][1]
                    if played[0] != lead:
                        assert all(item[0] != lead for item in game.hands[player])
            elif game.phase == "pause":
                points_before = sum(game.taken)
                game._resolve()
                if game.phase in ("hand_over", "game_over"):
                    assert sum(game.taken) == 26
                    if game.moon is None:
                        assert sum(game.hand_delta) == 26
                    else:
                        assert sum(game.hand_delta) == 78
                else:
                    assert sum(game.taken) >= points_before
            elif game.phase == "hand_over":
                game._new_hand()
            else:
                raise AssertionError(game.phase)
        assert game.phase == "game_over"
        assert max(game.scores) >= TARGET
        assert guard < 4000
        finished += 1
    assert finished == 12
    print("hearts ok", finished)
