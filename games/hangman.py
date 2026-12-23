"""Guess the word before the figure is complete."""

import random

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, text

WORDS = (
    "apple", "river", "tiger", "cloud", "piano", "grape", "stone", "light", "beach", "maple",
    "orbit", "flame", "quiet", "crown", "garden", "silver", "bridge", "castle", "forest", "market",
    "orange", "planet", "rocket", "summer", "window", "yellow", "anchor", "basket", "candle",
    "dragon", "engine", "falcon", "hammer", "island", "jacket", "kitten", "ladder", "mirror",
    "needle", "pepper", "rabbit", "saddle", "tunnel", "violet", "walnut", "zipper", "butter",
    "circle", "donkey", "friend", "bread", "chair", "clock", "dance", "eagle", "fence", "glove",
    "horse", "jelly", "knife", "lemon", "mouse", "night", "ocean", "paint", "queen", "radio",
    "snake", "table", "uncle", "vivid", "water", "zebra", "amber", "blaze", "brave", "candy",
    "delta", "ember", "frost", "giant", "honey", "ivory", "joker", "karma", "lunar", "mango",
    "noble", "olive", "pearl", "quilt", "robin", "sugar", "trail", "unity", "vapor", "wheat",
    "young", "acorn", "badge", "cabin", "daisy", "elbow", "ferry", "grain", "hatch", "inbox",
    "jewel", "koala", "lilac", "medal", "nutty", "oasis", "plumb", "quart", "ridge", "scarf",
    "thumb", "umbra", "valve", "whale", "xenon", "yacht", "zesty", "bamboo", "beaver", "bishop",
    "bottle", "branch", "breeze", "bronze", "bucket", "button", "cactus", "camera", "carpet",
    "cheese", "cherry", "cinema", "clover", "cobweb", "coffee", "copper", "cotton", "cradle",
    "desert", "dinner", "doctor", "dollar", "dolphin", "eleven", "empire", "fabric", "fiddle",
    "finger", "flavor", "fridge", "galaxy", "garlic", "gentle", "glider", "golden", "guitar",
    "helmet", "hockey", "insect", "jungle", "kettle", "laptop", "lantern", "legend", "lizard",
    "magnet", "marble", "meadow", "melody", "mitten", "monkey", "muffin", "nickel", "noodle",
    "oyster", "palace", "parrot", "pencil", "pillow", "pirate", "pocket", "potato", "puzzle",
    "pumpkin", "ribbon", "sailor", "salmon", "school", "shadow", "shovel", "signal", "spider",
    "spring", "statue", "stream", "sunset", "tablet", "temple", "thread", "ticket", "tomato",
    "toucan", "turtle", "velvet", "walrus", "winter", "wizard", "wonder", "zombie", "balloon",
    "blanket", "cabinet", "captain", "caramel", "chimney", "compass", "cricket", "diamond",
    "factory", "feather", "fiction", "freedom", "giraffe", "harvest", "history", "journey",
    "kitchen", "machine", "mystery", "network", "octopus", "orchard", "package", "pelican",
    "penguin", "picture", "pretzel", "rainbow", "scooter", "shelter", "silence", "skeleton",
    "sparrow", "station", "teacher", "thunder", "tornado", "trumpet", "village", "whisper",
    "volcano", "adventure", "backpack", "birthday", "blizzard", "calendar", "campfire", "chestnut",
    "cinnamon", "dinosaur", "elephant", "firefly", "football", "fountain", "gladiator", "hamster",
    "internet", "jellyfish", "keyboard", "mountain", "notebook", "painting", "pineapple",
    "pyramid", "sandwich", "snowman", "sunshine", "umbrella", "universe", "waterfall",
)
MISSES = 6
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

BG = rgb("#121214")
INK = rgb("#f4f4f6")
MUTED = rgb("#b7b7c2")
WOOD = rgb("#d7b48a")
BAD = rgb("#e06a5c")
GOOD = rgb("#7dcea0")
KEY = rgb("#1c1c22")
NEXT = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}


class HangmanGame(Game):
    game_id = "hangman"
    title = "Hangman"
    accent = (0.84, 0.62, 0.42)

    def begin(self):
        super().begin()
        self.streak = 0
        self.bag = []
        self._fresh()

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.started = True
        return False

    def _next_word(self):
        if not self.bag:
            self.bag = list(WORDS)
            random.shuffle(self.bag)
            if self.bag[-1] == getattr(self, "word", ""):
                self.bag.insert(0, self.bag.pop())
        return self.bag.pop()

    def _fresh(self):
        self.word = self._next_word()
        self.guessed = set()
        self.misses = 0
        self.phase = "play"

    def _wrong(self):
        return sum(1 for letter in self.guessed if letter not in self.word)

    def _won(self):
        return all(letter in self.guessed for letter in self.word)

    def _guess(self, letter):
        if self.phase != "play":
            return
        letter = letter.lower()
        if letter not in "abcdefghijklmnopqrstuvwxyz" or letter in self.guessed:
            return
        self.guessed.add(letter)
        if letter not in self.word:
            self.misses += 1
            if self.misses >= MISSES:
                self.phase = "lost"
                self.streak = 0
                return
        if self._won():
            self.phase = "won"
            self.streak += 1
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            if self.streak > int(self.record.get("best_streak", 0)):
                self.record["best_streak"] = self.streak
            self._mark()

    def on_key(self, keyval):
        if not self.started:
            return
        if self.phase != "play" and keyval in NEXT:
            self._fresh()
            return
        name = Gdk.keyval_name(keyval) or ""
        if len(name) == 1 and name.isalpha():
            self._guess(name)

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        if self.phase != "play":
            self._fresh()
            return
        for letter, rect in self._keys(width, height).items():
            rx, ry, rw, rh = rect
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                self._guess(letter)
                return

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "won":
            return "Got it"
        if self.phase == "lost":
            return self.word
        left = f"{MISSES - self.misses} left"
        return f"{left}  x{self.streak}" if self.streak >= 2 else left

    def menu_line(self):
        wins = int(self.record.get("wins", 0))
        best = int(self.record.get("best_streak", 0))
        return f"Won {wins}  ·  Best {best}" if best >= 2 else f"Won {wins}"

    def _keys(self, width, height):
        cols = 13
        key_h = 13
        top = height - key_h * 2 - 2
        key_w = width / cols
        rects = {}
        for index, letter in enumerate(LETTERS):
            row, col = divmod(index, cols)
            rects[letter] = (col * key_w + 1, top + row * key_h, key_w - 2, key_h - 2)
        return rects

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started and not getattr(self, "word", ""):
            return
        self._draw_figure(cr, 4, 2, 58, height - 32)
        shown = " ".join(letter.upper() if letter in self.guessed or self.phase == "lost" else "_" for letter in self.word)
        color = GOOD if self.phase == "won" else INK if self.phase != "lost" else BAD
        text(cr, shown, 64, 8, width - 70, 22, 13, color, weight="bold")
        if self.phase == "won":
            text(cr, f"Nice  x{self.streak}" if self.streak >= 2 else "Nice", 64, 30, width - 70, 14, 9, MUTED)
        elif self.phase == "lost":
            text(cr, "Click for a new word", 64, 30, width - 70, 14, 8, MUTED)
        for letter, (x, y, w, h) in self._keys(width, height).items():
            low = letter.lower()
            used = low in self.guessed
            if used and low in self.word:
                fill = GOOD
                ink = rgb("#102018")
            elif used:
                fill = (0.28, 0.16, 0.16)
                ink = BAD
            else:
                fill = KEY
                ink = INK
            fill_round(cr, x, y, w, h, 2, fill)
            text(cr, letter, x, y, w, h, 8, ink, weight="bold")

    def _draw_figure(self, cr, x, y, w, h):
        cr.set_source_rgb(*WOOD)
        cr.set_line_width(2)
        cr.move_to(x + 8, y + h - 4)
        cr.line_to(x + w - 10, y + h - 4)
        cr.move_to(x + 18, y + h - 4)
        cr.line_to(x + 18, y + 6)
        cr.line_to(x + w * 0.62, y + 6)
        cr.line_to(x + w * 0.62, y + 16)
        cr.stroke()
        if self.misses < 1:
            return
        cx = x + w * 0.62
        cy = y + 26
        cr.set_source_rgb(*INK)
        cr.arc(cx, cy, 7, 0, 6.3)
        cr.stroke()
        if self.misses < 2:
            return
        cr.move_to(cx, cy + 7)
        cr.line_to(cx, cy + 26)
        cr.stroke()
        if self.misses < 3:
            return
        cr.move_to(cx, cy + 12)
        cr.line_to(cx - 10, cy + 20)
        cr.stroke()
        if self.misses < 4:
            return
        cr.move_to(cx, cy + 12)
        cr.line_to(cx + 10, cy + 20)
        cr.stroke()
        if self.misses < 5:
            return
        cr.move_to(cx, cy + 26)
        cr.line_to(cx - 9, cy + 38)
        cr.stroke()
        if self.misses < 6:
            return
        cr.move_to(cx, cy + 26)
        cr.line_to(cx + 9, cy + 38)
        cr.stroke()


def self_check():
    assert len(set(WORDS)) == len(WORDS) >= 200
    assert all(word.isalpha() and word == word.lower() for word in WORDS)
    game = HangmanGame({"wins": 0, "best_streak": 0})
    game.begin()
    drawn = {game.word}
    for _ in range(len(WORDS) - 1):
        drawn.add(game._next_word())
    assert len(drawn) == len(WORDS), "every word comes up once before any repeats"
    game.word = "tree"
    game.guessed = set()
    game.misses = 0
    game.phase = "play"
    game._guess("t")
    game._guess("z")
    assert game.misses == 1
    for letter in "re":
        game._guess(letter)
    assert game.phase == "won"
    assert game.record["wins"] == 1 and game.streak == 1
    game.word = "ab"
    game.guessed = set()
    game.misses = 0
    game.phase = "play"
    for letter in "ab":
        game._guess(letter)
    assert game.streak == 2 and game.record["best_streak"] == 2
    game.word = "xyz"
    game.guessed = set()
    game.misses = 0
    game.phase = "play"
    for letter in "cdefgh":
        game._guess(letter)
    assert game.phase == "lost" and game.streak == 0 and game.record["best_streak"] == 2
    print("hangman ok")
