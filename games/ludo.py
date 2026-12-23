"""Ludo against three bots. Roll, then pick a piece if more than one can move."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, text

PATH = (
    (6, 0), (6, 1), (6, 2), (6, 3), (6, 4), (6, 5),
    (5, 6), (4, 6), (3, 6), (2, 6), (1, 6), (0, 6),
    (0, 7),
    (0, 8), (1, 8), (2, 8), (3, 8), (4, 8), (5, 8),
    (6, 9), (6, 10), (6, 11), (6, 12), (6, 13), (6, 14),
    (7, 14),
    (8, 14), (8, 13), (8, 12), (8, 11), (8, 10), (8, 9),
    (9, 8), (10, 8), (11, 8), (12, 8), (13, 8), (14, 8),
    (14, 7),
    (14, 6), (13, 6), (12, 6), (11, 6), (10, 6), (9, 6),
    (8, 5), (8, 4), (8, 3), (8, 2), (8, 1), (8, 0),
    (7, 0),
)
# One step in from each corner. That cell is where a pawn comes out,
# and it lines up with the home lane at the end of the lap.
STARTS = (1, 14, 27, 40)
HOMES = (
    ((7, 1), (7, 2), (7, 3), (7, 4), (7, 5), (7, 6)),
    ((1, 7), (2, 7), (3, 7), (4, 7), (5, 7), (6, 7)),
    ((7, 13), (7, 12), (7, 11), (7, 10), (7, 9), (7, 8)),
    ((13, 7), (12, 7), (11, 7), (10, 7), (9, 7), (8, 7)),
)
YARDS = (
    ((2, 2), (2, 4), (4, 2), (4, 4)),
    ((2, 10), (2, 12), (4, 10), (4, 12)),
    ((10, 10), (10, 12), (12, 10), (12, 12)),
    ((10, 2), (10, 4), (12, 2), (12, 4)),
)
# Start squares are each colour's house on the track. Stars sit eight
# steps before the next house. Both are safe, and so is a pawn's own home lane.
SAFE = {start for start in STARTS} | {(start - 8) % 52 for start in STARTS}
STARS = SAFE - set(STARTS)
HOUSE = {start: player for player, start in enumerate(STARTS)}
YOU = 3
FINISHED = 56
NAMES = ("Red", "Blue", "Green", "You")
COLORS = (
    rgb("#e06a5c"),
    rgb("#7ec8ff"),
    rgb("#7dcea0"),
    rgb("#f0d36a"),
)
BG = rgb("#16352c")
TRACK = rgb("#245544")
INK = rgb("#f4f4f6")
PAPER = rgb("#f7f4ec")
NEXT = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}


class LudoGame(Game):
    game_id = "ludo"
    title = "Ludo"
    accent = COLORS[YOU]

    def begin(self):
        super().begin()
        self.tokens = [[-1, -1, -1, -1] for _ in range(4)]
        self.turn = YOU
        self.roll = 0
        self.faces = [0, 0, 0, 0]
        self.tumble = 0
        self.choices = []
        self.pending = None
        self.move_token = None
        self.move_goal = None
        self.phase = "roll"
        self.winner = None

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.started = True
        return self.phase == "bot"

    def _square(self, player, pos):
        if pos < 0:
            return None
        if pos >= 51:
            return HOMES[player][pos - 51]
        return PATH[(STARTS[player] + pos) % 52]

    def _dest(self, pos, roll):
        if pos >= FINISHED:
            return None
        if pos < 0:
            return 0 if roll == 6 else None
        nxt = pos + roll
        if nxt > FINISHED:
            return None
        return nxt

    def _options(self, player, roll):
        found = []
        for token, pos in enumerate(self.tokens[player]):
            if self._dest(pos, roll) is not None:
                found.append(token)
        return found

    def _anyone_out(self):
        return any(pos >= 0 for player in self.tokens for pos in player)

    def _face(self):
        # A fair face is 1/6. While nobody has left the yard, two of eight
        # faces are sixes, so the opening six is 25% instead of about 17%.
        if self._anyone_out():
            return random.randint(1, 6)
        face = random.randint(1, 8)
        return 6 if face > 6 else face

    def _land(self, player, token, nxt):
        self.tokens[player][token] = nxt
        self._capture(player, nxt)

    def _capture(self, player, nxt):
        if nxt < 0 or nxt >= 51:
            return
        absolute = (STARTS[player] + nxt) % 52
        if absolute in SAFE:
            return
        for other in range(4):
            if other == player:
                continue
            for index, pos in enumerate(self.tokens[other]):
                if pos < 0 or pos >= 51:
                    continue
                if (STARTS[other] + pos) % 52 == absolute:
                    self.tokens[other][index] = -1

    def _finished(self, player):
        return all(pos >= FINISHED for pos in self.tokens[player])

    def _apply(self, token):
        self.move_token = token
        self.move_goal = self._dest(self.tokens[self.turn][token], self.roll)
        self.pending = None
        self.choices = []
        self.phase = "move"

    def _step_pawn(self):
        token = self.move_token
        pos = self.tokens[self.turn][token]
        self.tokens[self.turn][token] = 0 if pos < 0 else pos + 1
        if self.tokens[self.turn][token] < self.move_goal:
            return
        self._capture(self.turn, self.move_goal)
        self.move_token = None
        self.move_goal = None
        if self._finished(self.turn):
            self.winner = self.turn
            self.phase = "over"
            if self.turn == YOU:
                self.record["wins"] = int(self.record.get("wins", 0)) + 1
                self._mark()
            return
        again = self.roll == 6
        if not again:
            self.turn = (self.turn + 1) % 4
        self.phase = "roll" if self.turn == YOU else "bot"

    def _pass(self):
        self.choices = []
        self.pending = None
        self.turn = (self.turn + 1) % 4
        self.phase = "roll" if self.turn == YOU else "bot"

    def _offer(self):
        options = self._options(self.turn, self.roll)
        if not options:
            self._pass()
            return
        if len(options) == 1:
            self.pending = options[0]
            self.phase = "pause"
            return
        if self.turn != YOU:
            self.pending = self._bot_pick(options)
            self.phase = "pause"
            return
        self.choices = options
        self.phase = "choose"

    def _bot_pick(self, options):
        def rank(token):
            pos = self.tokens[self.turn][token]
            nxt = self._dest(pos, self.roll)
            capture = 0
            if nxt is not None and 0 <= nxt < 51:
                absolute = (STARTS[self.turn] + nxt) % 52
                if absolute not in SAFE:
                    for other in range(4):
                        if other == self.turn:
                            continue
                        for other_pos in self.tokens[other]:
                            if 0 <= other_pos < 51 and (STARTS[other] + other_pos) % 52 == absolute:
                                capture = 1
            return (capture, nxt if nxt is not None else -1)
        return max(options, key=rank)

    def _player_roll(self):
        if self.phase != "roll" or self.turn != YOU:
            return
        self._begin_roll(arm=True)

    def _begin_roll(self, arm=False):
        self.tumble = 6
        self.roll = random.randint(1, 6)
        self.phase = "rolling"
        if arm:
            self._act("arm")

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase == "rolling":
            return 170
        if self.phase == "show":
            return 1100
        if self.phase == "pause":
            return 900
        if self.phase == "move":
            return 90
        if self.phase == "bot":
            return 700
        return None

    def on_timeout(self):
        if self.phase == "rolling":
            self.tumble -= 1
            if self.tumble <= 0:
                self.roll = self._face()
                self.faces[self.turn] = self.roll
                self.phase = "show"
            else:
                self.roll = random.randint(1, 6)
            return
        if self.phase == "show":
            self._offer()
            return
        if self.phase == "pause" and self.pending is not None:
            self._apply(self.pending)
            return
        if self.phase == "move":
            self._step_pawn()
            return
        if self.phase == "bot":
            self._begin_roll()

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase == "over" and keyval in NEXT:
            self.begin()
            self.started = False
            self._act("stop")
            return
        if self.phase == "roll" and self.turn == YOU and keyval in NEXT:
            self._player_roll()
            return
        if self.phase == "choose" and Gdk.KEY_1 <= keyval <= Gdk.KEY_4:
            token = keyval - Gdk.KEY_1
            if token in self.choices:
                self.pending = token
                self.phase = "pause"
                self._act("arm")

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase == "over":
            self.begin()
            self.started = False
            self._act("stop")
            return
        layout = self._layout(width, height)
        if self.phase == "roll" and self.turn == YOU and _contains(layout["dice"][YOU], x, y):
            self._player_roll()
            return
        if self.phase != "choose":
            return
        for token, rect in layout["choices"]:
            if _contains(rect, x, y):
                self.pending = token
                self.phase = "pause"
                self._act("arm")
                return

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "over":
            return "You win" if self.winner == YOU else f"{NAMES[self.winner]} wins"
        if self.phase == "choose":
            return "Pick"
        if self.turn == YOU and self.phase == "roll":
            return "Roll"
        return NAMES[self.turn]

    def menu_line(self):
        return f"Won {int(self.record.get('wins', 0))}"

    def _layout(self, width, height):
        die = 22
        size = min(width - die * 2 - 16, height - 4)
        origin_x = (width - size) / 2
        origin_y = (height - size) / 2
        cell = size / 15
        dice = (
            (3, 6, die, die),
            (width - die - 3, 6, die, die),
            (width - die - 3, height - die - 6, die, die),
            (3, height - die - 6, die, die),
        )
        choices = []
        if self.phase == "choose":
            for token in self.choices:
                point = self._token_point(YOU, token, origin_x, origin_y, cell)
                if point is None:
                    continue
                choices.append((token, (point[0] - 8, point[1] - 8, 16, 16)))
        return {
            "origin_x": origin_x,
            "origin_y": origin_y,
            "cell": cell,
            "dice": dice,
            "choices": choices,
        }

    def _token_point(self, player, token, origin_x, origin_y, cell):
        pos = self.tokens[player][token]
        if pos < 0:
            used = sum(1 for earlier in range(token) if self.tokens[player][earlier] < 0)
            row, col = YARDS[player][used]
        else:
            row, col = self._square(player, pos)
        return origin_x + col * cell + cell / 2, origin_y + row * cell + cell / 2

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started and self.phase != "over":
            return
        layout = self._layout(width, height)
        self._draw_board(cr, layout)
        self._draw_tokens(cr, layout)
        self._draw_dice(cr, layout)

    def _draw_board(self, cr, layout):
        origin_x = layout["origin_x"]
        origin_y = layout["origin_y"]
        cell = layout["cell"]
        yards = ((0, 0, 0), (9, 0, 1), (9, 9, 2), (0, 9, 3))
        for col, row, player in yards:
            fill_round(
                cr,
                origin_x + col * cell,
                origin_y + row * cell,
                cell * 6,
                cell * 6,
                3,
                (*COLORS[player], 0.55),
            )
        for index, (row, col) in enumerate(PATH):
            color = COLORS[HOUSE[index]] if index in HOUSE else TRACK
            fill_round(cr, origin_x + col * cell + 0.4, origin_y + row * cell + 0.4, cell - 0.8, cell - 0.8, 1, color)
        for index in STARS:
            row, col = PATH[index]
            mark = cell * 0.22
            cx = origin_x + col * cell + cell / 2
            cy = origin_y + row * cell + cell / 2
            fill_round(cr, cx - mark, cy - mark, mark * 2, mark * 2, mark, PAPER)
        for player, cells in enumerate(HOMES):
            for row, col in cells:
                fill_round(
                    cr,
                    origin_x + col * cell + 0.4,
                    origin_y + row * cell + 0.4,
                    cell - 0.8,
                    cell - 0.8,
                    1,
                    COLORS[player],
                )
        for player, spots in enumerate(YARDS):
            for row, col in spots:
                hole = cell * 0.16
                cx = origin_x + col * cell + cell / 2
                cy = origin_y + row * cell + cell / 2
                fill_round(cr, cx - hole, cy - hole, hole * 2, hole * 2, hole, (*COLORS[player], 0.28))

    def _draw_tokens(self, cr, layout):
        origin_x = layout["origin_x"]
        origin_y = layout["origin_y"]
        cell = layout["cell"]
        piles = {}
        for player in range(4):
            yard_used = 0
            for token, pos in enumerate(self.tokens[player]):
                if pos < 0:
                    row, col = YARDS[player][yard_used]
                    yard_used += 1
                else:
                    row, col = self._square(player, pos)
                piles.setdefault((row, col), []).append((player, token))
        for (row, col), group in piles.items():
            for index, (player, token) in enumerate(group):
                shift = (index - (len(group) - 1) / 2) * cell * 0.18
                radius = cell * 0.28
                cx = origin_x + col * cell + cell / 2 + shift
                cy = origin_y + row * cell + cell / 2
                hot = self.phase == "choose" and player == YOU and token in self.choices
                rim = radius + 0.9
                fill_round(cr, cx - rim, cy - rim, rim * 2, rim * 2, rim, (0.05, 0.08, 0.07))
                fill_round(cr, cx - radius - 0.45, cy - radius - 0.45, (radius + 0.45) * 2, (radius + 0.45) * 2, radius + 0.45, PAPER)
                fill_round(cr, cx - radius, cy - radius, radius * 2, radius * 2, radius, INK if hot else COLORS[player])
                if hot:
                    text(cr, str(token + 1), cx - 7, cy - 7, 14, 14, 8, rgb("#16352c"), weight="bold")

    def _draw_dice(self, cr, layout):
        for player, rect in enumerate(layout["dice"]):
            x, y, w, h = rect
            active = player == self.turn and self.phase in ("roll", "rolling", "show", "choose", "pause", "move")
            fill_round(cr, x, y, w, h, 4, PAPER if active else (1, 1, 1, 0.2))
            face = self.roll if active and self.phase != "roll" else self.faces[player]
            if player == YOU and self.phase == "roll" and self.turn == YOU:
                text(cr, "Roll", x, y, w, h, 8, COLORS[player], weight="bold")
            elif face:
                self._pips(cr, x, y, w, h, face, COLORS[player] if active else (0.85, 0.9, 0.88))
            else:
                fill_round(cr, x + w * 0.38, y + h * 0.38, w * 0.24, h * 0.24, w * 0.12, COLORS[player])
        if self.phase == "over":
            title = "You win" if self.winner == YOU else f"{NAMES[self.winner]} wins"
            text(cr, title, 28, layout["origin_y"] + layout["cell"] * 6.2, layout["cell"] * 15, 14, 10, INK, weight="bold")

    def _pips(self, cr, x, y, w, h, face, color):
        spots = {
            1: ((0.5, 0.5),),
            2: ((0.28, 0.28), (0.72, 0.72)),
            3: ((0.28, 0.28), (0.5, 0.5), (0.72, 0.72)),
            4: ((0.28, 0.28), (0.72, 0.28), (0.28, 0.72), (0.72, 0.72)),
            5: ((0.28, 0.28), (0.72, 0.28), (0.5, 0.5), (0.28, 0.72), (0.72, 0.72)),
            6: ((0.28, 0.24), (0.72, 0.24), (0.28, 0.5), (0.72, 0.5), (0.28, 0.76), (0.72, 0.76)),
        }
        radius = min(w, h) * 0.09
        for px, py in spots[face]:
            fill_round(cr, x + w * px - radius, y + h * py - radius, radius * 2, radius * 2, radius, color)


def _contains(rect, x, y):
    if rect is None:
        return False
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


def self_check():
    assert len(PATH) == 52
    assert len(set(PATH)) == 52
    game = LudoGame({"wins": 0})
    game.begin()
    game.tokens[0] = [0, -1, -1, -1]
    game.turn = 0
    game.roll = 1
    game._land(0, 0, 1)
    assert game.tokens[0][0] == 1
    game.tokens[1] = [0, -1, -1, -1]
    # Player 0 relative 13 is player 1's start, which is safe, so no capture.
    game.roll = 6
    dest = game._dest(-1, 6)
    assert dest == 0
    game.tokens[0] = [50, -1, -1, -1]
    assert game._dest(50, 6) == 56
    assert game._dest(50, 7) is None
    for player, start in enumerate(STARTS):
        last = PATH[(start + 50) % 52]
        home = HOMES[player][0]
        assert abs(last[0] - home[0]) + abs(last[1] - home[1]) == 1
    game.tokens[0] = [0, -1, -1, -1]
    game.tokens[1] = [39, -1, -1, -1]
    game._capture(1, 39)
    assert game.tokens[0][0] == 0
    game.tokens[0] = [52, -1, -1, -1]
    game._capture(1, 39)
    assert game.tokens[0][0] == 52
    game.tokens[0] = [1, -1, -1, -1]
    game._capture(1, 40)
    assert game.tokens[0][0] == -1
    game.tokens = [[-1, -1, -1, -1] for _ in range(4)]
    random.seed(1)
    opening = [game._face() for _ in range(4000)]
    assert sum(face == 6 for face in opening) / 4000 > 0.20
    game.tokens[0][0] = 0
    fair = [game._face() for _ in range(4000)]
    rate = sum(face == 6 for face in fair) / 4000
    assert 0.12 < rate < 0.22
    game.turn = 0
    game.roll = 3
    game.tokens[0] = [0, -1, -1, -1]
    game._apply(0)
    game._step_pawn()
    assert game.tokens[0][0] == 1 and game.phase == "move"
    game._step_pawn()
    game._step_pawn()
    assert game.tokens[0][0] == 3 and game.phase == "bot"
    print("ludo ok")
