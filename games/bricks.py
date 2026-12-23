"""Break the bricks. The mouse moves the paddle, and a click sends the ball."""

from .base import Game
from .paint import fill_round, rgb, text

BG = rgb("#14161f")
PADDLE = rgb("#f4f4f6")
BALL = rgb("#fff6d8")
INK = rgb("#f4f4f6")
MUTED = rgb("#b7b7c2")
BRICKS = (
    rgb("#e06a5c"),
    rgb("#e0b15a"),
    rgb("#7dcea0"),
    rgb("#6cb6ff"),
    rgb("#b9a0e8"),
    rgb("#7ec8c8"),
)
ARMOR = rgb("#f4f4f6")

COLS = 8
RADIUS = 3.2
# "#" is one hit, "2" takes two hits, "." is empty. Eight columns each.
LAYOUTS = (
    ("########", "########", "########", "########"),
    ("#.#.#.#.", ".#.#.#.#", "#.#.#.#.", ".#.#.#.#"),
    (".######.", "..####..", "...##...", "........", "########"),
    ("22222222", "########", "########", "########"),
    ("########", "#......#", "#.####.#", "#......#", "########"),
    ("#.#.#.#.", "#.#.#.#.", "#.#.#.#.", "#.#.#.#.", "22222222"),
    ("...##...", "..####..", ".######.", "########", "22222222"),
    ("22222222", "22222222", "########", "########", "########", "########"),
)


def _clamp(value, low, high):
    return max(low, min(high, value))


def layout_for(level):
    rows = LAYOUTS[(level - 1) % len(LAYOUTS)]
    if level > len(LAYOUTS):
        rows = tuple(rows[0].replace("#", "2") if index == 0 else row for index, row in enumerate(rows))
    return rows


class BricksGame(Game):
    game_id = "bricks"
    title = "Bricks"
    accent = (0.88, 0.55, 0.42)

    def begin(self):
        super().begin()
        self.phase = "ready"
        self.pointer = None
        self.lives = 3
        self.score = 0
        self.level = 1
        self.bricks = []

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self._setup(width, height)
        self.started = True
        return True

    def _setup(self, width, height):
        self.width = width
        self.height = height
        self.lives = 3
        self.score = 0
        self.level = 1
        self.paddle = width / 2
        self._build()
        self._stick()

    def _speed(self):
        return min(1.6, 1 + 0.06 * (self.level - 1))

    def _build(self):
        rows = layout_for(self.level)
        gap = 2
        brick_w = (self.width - 10 - gap * (COLS - 1)) / COLS
        brick_h = 7
        self.bricks = []
        for row, line in enumerate(rows):
            for col, mark in enumerate(line):
                if mark == ".":
                    continue
                self.bricks.append(
                    {
                        "x": 5 + col * (brick_w + gap),
                        "y": 4 + row * (brick_h + gap),
                        "w": brick_w,
                        "h": brick_h,
                        "color": BRICKS[row % len(BRICKS)],
                        "hits": 2 if mark == "2" else 1,
                        "live": True,
                    }
                )

    def _alive(self):
        return any(brick["live"] for brick in self.bricks)

    def _stick(self):
        self.ball = [self.paddle, self.height - 16]
        self.ball_v = [0.0, 0.0]
        self.phase = "ready"

    def timer_delay(self):
        if self.phase == "play":
            return 30
        return None

    def on_motion(self, x, y, width, height):
        self.pointer = x
        if self.phase in ("ready", "play"):
            self.paddle = _clamp(x, 20, width - 20)
            if self.phase == "ready":
                self.ball[0] = self.paddle

    def on_press(self, x, y, width, height):
        if not self.started:
            return
        self.paddle = _clamp(x, 20, width - 20)
        if self.phase == "ready":
            offset = _clamp((x - self.paddle) / 18, -1, 1)
            speed = self._speed()
            self.ball_v = [offset * 1.4 * speed, -3.1 * speed]
            self.phase = "play"
            self._act("arm")
            return
        if self.phase == "next":
            self.level += 1
            if self.level % 3 == 1 and self.lives < 4:
                self.lives += 1
            self._build()
            self._stick()
            return
        if self.phase == "done":
            self._setup(width, height)
            self._act("stop")

    def on_timeout(self):
        if self.phase != "play":
            return
        self._step()

    def _record_best(self):
        changed = False
        if self.score > int(self.record.get("best_score", 0)):
            self.record["best_score"] = self.score
            changed = True
        if self.level > int(self.record.get("best_level", 0)):
            self.record["best_level"] = self.level
            changed = True
        if changed:
            self._mark()

    def _step(self):
        self.ball[0] += self.ball_v[0]
        self.ball[1] += self.ball_v[1]
        if self.ball[0] < RADIUS:
            self.ball[0] = RADIUS
            self.ball_v[0] = abs(self.ball_v[0])
        elif self.ball[0] > self.width - RADIUS:
            self.ball[0] = self.width - RADIUS
            self.ball_v[0] = -abs(self.ball_v[0])
        if self.ball[1] < RADIUS:
            self.ball[1] = RADIUS
            self.ball_v[1] = abs(self.ball_v[1])
        self._hit_bricks(RADIUS)
        paddle_top = self.height - 12
        if self.ball_v[1] > 0 and paddle_top - 4 <= self.ball[1] <= paddle_top + 2:
            if abs(self.ball[0] - self.paddle) <= 20:
                speed = self._speed()
                offset = _clamp((self.ball[0] - self.paddle) / 18, -1, 1)
                self.ball_v[0] = offset * 2.4 * speed
                self.ball_v[1] = -3.1 * speed
                self.ball[1] = paddle_top - 4
        if self.ball[1] > self.height + 4:
            self.lives -= 1
            if self.lives <= 0:
                self.phase = "done"
                self._record_best()
                self._act("stop")
                return
            self._stick()
            return
        if self.bricks and not self._alive():
            self.record["wins"] = int(self.record.get("wins", 0)) + 1
            self.phase = "next"
            self._record_best()
            self._mark()
            self._act("stop")

    def _hit_bricks(self, radius):
        bx, by = self.ball
        for brick in self.bricks:
            if not brick["live"]:
                continue
            if not (
                brick["x"] - radius <= bx <= brick["x"] + brick["w"] + radius
                and brick["y"] - radius <= by <= brick["y"] + brick["h"] + radius
            ):
                continue
            side = min(bx + radius - brick["x"], brick["x"] + brick["w"] - (bx - radius))
            vert = min(by + radius - brick["y"], brick["y"] + brick["h"] - (by - radius))
            if side < vert:
                self.ball_v[0] *= -1
            else:
                self.ball_v[1] *= -1
            brick["hits"] -= 1
            if brick["hits"] <= 0:
                brick["live"] = False
                self.score += 1
            return

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "done":
            return f"L{self.level}  {self.score}"
        if self.phase == "next":
            return "Clear"
        if self.phase == "ready" and self.level == 1 and self.score == 0:
            return "Click"
        return f"L{self.level}  {self.score}  {self.lives}"

    def menu_line(self):
        level = int(self.record.get("best_level", 0))
        best = int(self.record.get("best_score", 0))
        if level > 1:
            return f"L{level}  ·  {best}"
        return f"Best {best}"

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started and not self.bricks:
            return
        for brick in self.bricks:
            if not brick["live"]:
                continue
            fill_round(cr, brick["x"], brick["y"], brick["w"], brick["h"], 2, brick["color"])
            if brick["hits"] > 1:
                fill_round(cr, brick["x"] + 1.5, brick["y"] + 1.5, brick["w"] - 3, brick["h"] - 3, 1.5, ARMOR)
                fill_round(cr, brick["x"] + 3, brick["y"] + 3, brick["w"] - 6, brick["h"] - 6, 1, brick["color"])
        fill_round(cr, self.paddle - 18, height - 12, 36, 5, 2, PADDLE)
        fill_round(cr, self.ball[0] - RADIUS, self.ball[1] - RADIUS, RADIUS * 2, RADIUS * 2, RADIUS, BALL)
        if self.phase == "next":
            text(cr, "Clear", 8, height / 2 - 14, width - 16, 16, 12, INK, weight="bold")
            text(cr, f"Level {self.level + 1} next", 8, height / 2 + 2, width - 16, 12, 8, MUTED)
        elif self.phase == "done":
            text(cr, "Done", 8, height / 2 - 14, width - 16, 16, 12, INK, weight="bold")
            text(cr, f"Level {self.level}  ·  {self.score}", 8, height / 2 + 2, width - 16, 12, 8, MUTED)


def self_check():
    for level in range(1, 20):
        rows = layout_for(level)
        assert all(len(row) == COLS for row in rows) and len(rows) <= 6
    game = BricksGame({"best_score": 0, "wins": 0, "best_level": 0})
    game.begin()
    assert game.ensure(200, 104)
    assert len([brick for brick in game.bricks if brick["live"]]) == 32
    game.on_motion(40, 80, 200, 104)
    assert game.paddle == 40 and game.ball[0] == 40
    game.on_press(40, 90, 200, 104)
    assert game.phase == "play" and game.ball_v[1] < 0
    game.ball = [game.bricks[0]["x"] + 2, game.bricks[0]["y"] + 2]
    game.ball_v = [0, -1]
    game._hit_bricks(RADIUS)
    assert game.bricks[0]["live"] is False and game.score == 1 and game.ball_v[1] > 0
    brick = game.bricks[10]
    game.ball = [brick["x"] - 2.5, brick["y"] + brick["h"] / 2]
    game.ball_v = [1.5, 0.2]
    game._hit_bricks(RADIUS)
    assert game.ball_v[0] < 0 and game.ball_v[1] > 0
    game.ball = [100, 200]
    game.ball_v = [0, 2]
    game.lives = 1
    game._step()
    assert game.phase == "done" and game.record["best_score"] == 2

    clear = BricksGame({"best_score": 0, "wins": 0, "best_level": 0})
    clear.begin()
    assert clear.ensure(200, 104)
    for brick in clear.bricks:
        brick["live"] = False
    last = clear.bricks[0]
    last["live"], last["hits"] = True, 1
    clear.phase = "play"
    clear.ball = [last["x"] + 2, last["y"] + 2]
    clear.ball_v = [0, -1]
    clear._step()
    assert clear.phase == "next" and clear.record["wins"] == 1
    clear.on_press(100, 90, 200, 104)
    assert clear.level == 2 and clear.phase == "ready" and clear.score == 1
    clear.level = 4
    clear._build()
    assert any(brick["hits"] == 2 for brick in clear.bricks)
    target = next(brick for brick in clear.bricks if brick["hits"] == 2)
    clear.ball = [target["x"] + 2, target["y"] + 2]
    clear.ball_v = [0, -1]
    clear._hit_bricks(RADIUS)
    assert target["live"] and target["hits"] == 1
    import cairo

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    clear.draw(cairo.Context(surface), 200, 104)
    assert clear._speed() > 1
    print("bricks ok")
