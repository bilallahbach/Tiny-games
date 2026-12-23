"""Soccer. Top-down football with clubs, nations, a cup and a league.

Move with the mouse or the arrows. Click or press space to kick. Pick a club or
a nation and play in their kit. Exhibition, a Cup, or a League season.
"""

import random
import time
from math import atan2, cos, hypot, pi, sin

import cairo
import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text
from .pool import CLUBS, GROUP_NAMES, NATION_START

DT = 1 / 60
PITCH = rgb("#1f7a3e")
PITCH_DARK = rgb("#186534")
LINE = (1, 1, 1, 0.55)
INK = rgb("#f4f4f6")
MUTED = (1, 1, 1, 0.7)
CARD = (0.04, 0.1, 0.07, 0.86)
GOLD = rgb("#f6c945")
KEEPER = rgb("#7ec8ff")
BALL_DARK = rgb("#2a2a30")
POST = rgb("#f2f2f6")
DARK = rgb("#102018")

ARROWS = {
    Gdk.KEY_Left: (-1, 0), Gdk.KEY_KP_Left: (-1, 0), Gdk.KEY_a: (-1, 0), Gdk.KEY_A: (-1, 0),
    Gdk.KEY_Right: (1, 0), Gdk.KEY_KP_Right: (1, 0), Gdk.KEY_d: (1, 0), Gdk.KEY_D: (1, 0),
    Gdk.KEY_Up: (0, -1), Gdk.KEY_KP_Up: (0, -1), Gdk.KEY_w: (0, -1), Gdk.KEY_W: (0, -1),
    Gdk.KEY_Down: (0, 1), Gdk.KEY_KP_Down: (0, 1), Gdk.KEY_s: (0, 1), Gdk.KEY_S: (0, 1),
}
KICK_KEYS = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter}
LEVELS = (
    ("Easy", 0.42, 0.28, 15, 1.85, 18, 0.38),
    ("Medium", 0.55, 0.15, 9, 2.10, 12, 0.56),
    ("Hard", 0.59, 0.11, 7, 2.20, 12, 0.53),
)
CUP = (("QF", 0), ("SF", 1), ("Final", 2))
SKINS = (
    ("Classic", "#f7f4ec", "#2a2a30"),
    ("Gold", "#f6c945", "#8a6a12"),
    ("Blue", "#7ec8ff", "#1c3f6e"),
    ("Fire", "#ff7a3a", "#6a1c10"),
    ("Night", "#2a2a32", "#f4f4f6"),
)
LIMIT = 3
MATCH = 75 * 60
PLAYER_R = 4.4
KEEPER_R = 4.2
BALL_R = 2.6
KICK_RANGE = 11.0
GOAL_H = 40.0
RUN = 0.64  # your running speed
SHOT = 2.15  # your kick
STALE = 200  # frames a ball may sit in one spot before it is dropped back into play
LEAGUE_KEYS = ("lg_t", "lg_p", "lg_f", "lg_a")  # team, points, goals for, goals against
PAGE = 8
LEAGUE_N = 6


def _clamp(value, low, high):
    return max(low, min(high, value))


class SoccerGame(Game):
    game_id = "soccer"
    title = "Soccer"
    accent = (0.45, 0.82, 0.55)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.level = 1
        self.mode = "show"
        self.group = 0
        self.page = 0
        self.pointer = None
        self.held = set()
        self.wish = (0, 0)
        self.kick_queued = False
        self.last = None
        self.acc = 0.0
        self.fx = []
        self.banner = None
        self.you_score = 0
        self.cpu_score = 0
        self.clock = MATCH
        self.pause = 0
        self.shake = 0
        self.note = ""
        self.foe = 1
        self.table = []
        self.fixture = 0
        self.golden = False
        self.done_wait = 0
        self.kick_buffer = 0

    def ensure(self, width, height):
        if width < 80 or height < 60:
            return False
        self.width = width
        self.height = height
        if self.started:
            return False
        self.started = True
        self._layout()
        self._reset_positions()
        return False

    def _layout(self):
        self.top = 14.0
        self.bottom = self.height - 4.0
        self.left = 16.0
        self.right = self.width - 16.0
        mid = (self.top + self.bottom) * 0.5
        self.mouth_top = mid - GOAL_H * 0.5
        self.mouth_bottom = mid + GOAL_H * 0.5
        self.mid_y = mid

    def _n(self, key):
        try:
            return int(self.record.get(key, 0))
        except (TypeError, ValueError):
            return 0

    def _put(self, key, value):
        self.record[key] = int(value)
        self._mark()

    def _team(self):
        return max(0, min(len(CLUBS) - 1, self._n("team")))

    def _kit(self, index):
        name, fill, stripe = CLUBS[index]
        return name, rgb(fill), rgb(stripe)

    def _ball_skin(self):
        skin = SKINS[max(0, min(len(SKINS) - 1, self._n("skin")))]
        return rgb(skin[1]), rgb(skin[2])

    # ----- screens -----

    def _home_rect(self, index):
        return (10, 20 + index * 16, self.width - 20, 14)

    def _pick_rect(self, slot):
        col, row = slot % 4, slot // 4
        return (6 + col * 48, 28 + row * 28, 46, 24)

    def _start_match(self, level, foe):
        self.level = level
        self.foe = foe
        self.you_score = 0
        self.cpu_score = 0
        self.clock = MATCH
        self.phase = "play"
        self.golden = False
        self.done_wait = 0
        self.kick_buffer = 0
        self.kick_queued = False
        self.note = ""
        self.fx = []
        label = "Kick off"
        if self.mode == "cup":
            label = ("Quarter-final", "Semi-final", "The Final")[min(self._n("cup_round"), 2)]
        elif self.mode == "league":
            label = f"Match {self.fixture + 1} of {LEAGUE_N - 1}"
        self.banner = (label, 60)
        self.pause = 40
        self._reset_positions()
        self._act("arm")

    def _reset_positions(self):
        self.you = [self.width * 0.32, self.mid_y]
        self.you_v = [0.0, 0.0]
        self.cpu = [self.width * 0.68, self.mid_y]
        self.cpu_v = [0.0, 0.0]
        self.you_gk = [self.left + 7, self.mid_y]
        self.cpu_gk = [self.right - 7, self.mid_y]
        self.ball = [self.width * 0.5, self.mid_y]
        self.ball_v = [0.0, 0.0]
        self.you_face = 0.0
        self.cpu_face = pi
        self.kick_cd = {"you": 0, "cpu": 0, "ygk": 0, "cgk": 0}
        self.gk_seen = {"ygk": 0, "cgk": 0}
        self.cpu_think = 0
        self.cpu_goal_y = self.mid_y
        self.cpu_aim = (self.width * 0.5, self.mid_y)
        self.cpu_plan = 0
        self.anchor = list(self.ball)
        self.stale = 0

    def timer_delay(self):
        if self.phase == "play" or self.fx or self.banner or self.done_wait:
            return 16
        return None

    def on_motion(self, x, y, width, height):
        if self.phase == "play":
            self.pointer = (x, y)
        return False

    def on_leave(self):
        self.pointer = None

    def on_blur(self):
        self.held.clear()
        self.wish = (0, 0)
        self.pointer = None

    def on_key(self, keyval):
        if self.phase == "home" and keyval in KICK_KEYS:
            self.phase = "pick"
            self.mode = "show"
            return
        if self.phase == "done" and keyval in KICK_KEYS:
            if not self.done_wait:
                self._after_match()
            return
        if self.phase != "play":
            return
        if keyval in ARROWS:
            self.pointer = None  # keys take over until the mouse moves again
            self.held.add(keyval)
            self._steer()
        elif keyval in KICK_KEYS:
            self.kick_queued = True

    def on_release(self, keyval):
        self.held.discard(keyval)
        self._steer()

    def _steer(self):
        x = y = 0
        for key in self.held:
            step = ARROWS.get(key)
            if step:
                x += step[0]
                y += step[1]
        self.wish = (_clamp(x, -1, 1), _clamp(y, -1, 1))

    def on_press(self, x, y, width, height, button=1):
        if button == 3 and self.phase not in ("play",):
            self.phase = "home"
            return
        if self.phase == "home":
            self._home_press(x, y)
        elif self.phase == "pick":
            self._pick_press(x, y)
        elif self.phase == "skins":
            self._skin_press(x, y)
        elif self.phase == "table":
            self.phase = "home"
        elif self.phase == "done":
            if not self.done_wait:
                self._after_match()
        elif self.phase == "play" and button == 1:
            self.pointer = (x, y)
            self.kick_queued = True

    def _home_press(self, x, y):
        labels = ("exhibition", "cup", "league", "team", "skins")
        for index, kind in enumerate(labels):
            rx, ry, rw, rh = self._home_rect(index)
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                if kind == "team":
                    self.phase = "pick"
                    self.mode = "team"
                elif kind == "skins":
                    self.phase = "skins"
                elif kind == "cup":
                    if self._n("cup_on"):
                        self.mode = "cup"
                        self._cup_kickoff()
                    else:
                        self._begin_cup()
                elif kind == "league":
                    if self._league_saved():
                        self._resume_league()
                    else:
                        self._begin_league()
                else:
                    self.mode = "show"
                    self.phase = "pick"
                    self.note = "Pick who you play as"
                return

    def _group_ids(self):
        if self.group == 0:
            return list(range(NATION_START))
        return list(range(NATION_START, len(CLUBS)))

    def _pick_press(self, x, y):
        if y < 22:
            self.group = 1 - self.group
            self.page = 0
            return
        if y > self.height - 16:
            pages = max(1, (len(self._group_ids()) + PAGE - 1) // PAGE)
            self.page = (self.page + 1) % pages
            return
        ids = self._group_ids()
        start = self.page * PAGE
        for slot in range(PAGE):
            index = start + slot
            if index >= len(ids):
                break
            rx, ry, rw, rh = self._pick_rect(slot)
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                self._put("team", ids[index])
                if self.mode == "team":
                    self.phase = "home"
                elif self.mode == "cup":
                    self._put("cup_on", 1)
                    self._put("cup_round", 0)
                    self._put("cup_foe", self._other_team())
                    self._cup_kickoff()
                elif self.mode == "league":
                    self.table = []
                    self.fixture = 0
                    self._league_kickoff()
                else:
                    foe = self._other_team()
                    self._start_match(0, foe)
                return

    def _skin_press(self, x, y):
        for index in range(len(SKINS)):
            rx, ry, rw, rh = self._home_rect(index)
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                self._put("skin", index)
                self.phase = "home"
                return
        self.phase = "home"

    def _other_team(self):
        ids = [i for i in range(len(CLUBS)) if i != self._team()]
        return random.choice(ids)

    def _begin_cup(self):
        self.mode = "cup"
        self.phase = "pick"
        self.note = "Pick your team for the cup"

    def _cup_kickoff(self):
        rnd = self._n("cup_round")
        foe = self._n("cup_foe")
        if not (0 <= foe < len(CLUBS)) or foe == self._team():
            foe = self._other_team()
            self._put("cup_foe", foe)
        self._start_match(CUP[min(rnd, 2)][1], foe)

    def _begin_league(self):
        self.mode = "league"
        self.table = []
        self.fixture = 0
        self.phase = "pick"
        self.note = "Pick your team for the league"

    def _league_kickoff(self):
        if not self.table:
            pool = [i for i in range(len(CLUBS)) if i != self._team()]
            random.shuffle(pool)
            sides = [self._team()] + pool[: LEAGUE_N - 1]
            self.table = [{"id": side, "pts": 0, "gf": 0, "ga": 0} for side in sides]
            self.fixture = 0
            self._save_league()
        foe = self.table[self.fixture + 1]["id"]
        level = min(2, self.fixture // 2)
        self._start_match(level, foe)

    def _league_saved(self):
        return bool(self._n("league_on")) and self._n("lg_t0") != self._n("lg_t1")

    def _save_league(self):
        self._put("league_on", 1)
        self._put("lg_fix", self.fixture)
        for i, row in enumerate(self.table):
            for key, field in zip(LEAGUE_KEYS, ("id", "pts", "gf", "ga")):
                self._put(f"{key}{i}", row[field])

    def _resume_league(self):
        self.mode = "league"
        self.table = [
            {field: self._n(f"{key}{i}") for key, field in zip(LEAGUE_KEYS, ("id", "pts", "gf", "ga"))}
            for i in range(LEAGUE_N)
        ]
        self.fixture = max(0, min(LEAGUE_N - 2, self._n("lg_fix")))
        self._put("team", self.table[0]["id"])
        self._league_kickoff()

    def _after_match(self):
        won = self.you_score > self.cpu_score
        drew = self.you_score == self.cpu_score
        if self.mode == "cup":
            if won:
                rnd = self._n("cup_round") + 1
                if rnd >= len(CUP):
                    self._put("cups", self._n("cups") + 1)
                    self._put("cup_on", 0)
                    self.note = "Cup winners!"
                    self.phase = "home"
                else:
                    self._put("cup_round", rnd)
                    self._put("cup_foe", self._other_team())
                    self._cup_kickoff()
            else:
                self._put("cup_on", 0)
                self.note = "Out of the cup"
                self.phase = "home"
            return
        if self.mode == "league" and self.table:
            self._league_result(won, drew)
            return
        self.phase = "home"

    def _league_result(self, won, drew):
        you, foe = self.table[0], self.table[self.fixture + 1]
        you["gf"] += self.you_score
        you["ga"] += self.cpu_score
        foe["gf"] += self.cpu_score
        foe["ga"] += self.you_score
        if won:
            you["pts"] += 3
        elif drew:
            you["pts"] += 1
            foe["pts"] += 1
        else:
            foe["pts"] += 3
        # the other sides play each other in the background
        others = self.table[1:]
        random.shuffle(others)
        for i in range(0, len(others) - 1, 2):
            a, b = others[i], others[i + 1]
            roll = random.random()
            if roll < 0.4:
                a["pts"] += 3
            elif roll < 0.8:
                b["pts"] += 3
            else:
                a["pts"] += 1
                b["pts"] += 1
        self.fixture += 1
        if self.fixture >= LEAGUE_N - 1:
            self._put("league_on", 0)
            ranked = sorted(self.table, key=lambda row: (row["pts"], row["gf"] - row["ga"]), reverse=True)
            if ranked[0]["id"] == self._team():
                self._put("titles", self._n("titles") + 1)
                self.note = "League champions!"
            else:
                self.note = "Season over"
            self.phase = "table"
        else:
            self._save_league()
            self._league_kickoff()

    def on_timeout(self):
        now = time.monotonic()
        gap = DT if self.last is None else now - self.last
        self.last = now
        self.acc = min(self.acc + gap, 0.1)
        steps = 0
        while self.acc >= DT and steps < 4:
            self.acc -= DT
            self._step()
            steps += 1

    def _step(self):
        self._tick_fx()
        if self.banner:
            label, life = self.banner
            self.banner = (label, life - 1) if life > 1 else None
        if self.done_wait:
            self.done_wait -= 1
        if self.phase != "play":
            return
        if self.pause > 0:
            self.pause -= 1
            if self.pause == 0:
                self._reset_positions()
            return
        if not self.golden:
            self.clock -= 1
        self._move_you()
        self._move_cpu()
        self._move_keeper(self.you_gk, "ygk", self.left + 7, True)
        self._move_keeper(self.cpu_gk, "cgk", self.right - 7, False)
        self._separate(self.you, self.cpu)
        self._ball_step()
        self._unstick()
        for key in self.kick_cd:
            if self.kick_cd[key]:
                self.kick_cd[key] -= 1
        if self.golden:
            if self.you_score != self.cpu_score:
                self._finish()
        elif self.you_score >= LIMIT or self.cpu_score >= LIMIT:
            self._finish()
        elif self.clock <= 0:
            if self.mode == "cup" and self.you_score == self.cpu_score:
                self.golden = True
                self.banner = ("Golden goal", 90)
            else:
                self._finish()

    def _unstick(self):
        """A ball wedged in a corner or between two players gets dropped back into play."""
        if hypot(self.ball[0] - self.anchor[0], self.ball[1] - self.anchor[1]) > 9:
            self.anchor = list(self.ball)
            self.stale = 0
            return
        self.stale += 1
        if self.stale < STALE or self.pause:
            return
        self.ball = [
            _clamp(self.ball[0], self.left + 34, self.right - 34),
            _clamp(self.ball[1], self.top + 20, self.bottom - 20),
        ]
        self.ball_v = [0.0, 0.0]
        self.anchor = list(self.ball)
        self.stale = 0
        self.banner = ("Drop ball", 40)

    def _finish(self):
        self.phase = "done"
        self.done_wait = 40
        self.banner = None
        self.held.clear()
        self.wish = (0, 0)
        self._put("played", self._n("played") + 1)
        self._put("goals", self._n("goals") + self.you_score)
        if self.you_score > self.cpu_score:
            self._put("wins", self._n("wins") + 1)
            if self.you_score > self._n("best"):
                self._put("best", self.you_score)

    def _move_you(self):
        tx = ty = None
        if self.wish != (0, 0):
            tx = self.you[0] + self.wish[0] * 16
            ty = self.you[1] + self.wish[1] * 16
        elif self.pointer is not None:
            tx, ty = self.pointer
        self._drive(self.you, self.you_v, tx, ty, RUN, self.left + PLAYER_R, self.right - PLAYER_R)
        if hypot(*self.you_v) > 0.15:
            self.you_face = atan2(self.you_v[1], self.you_v[0])
        if self.kick_queued:
            self.kick_queued = False
            self.kick_buffer = 12  # a click a moment early still counts
        if self.kick_buffer:
            self.kick_buffer -= 1
            if self._try_kick("you", self.you, self._aim_angle(), SHOT):
                self.kick_buffer = 0

    def _aim_angle(self):
        if self.pointer is not None:
            dx, dy = self.pointer[0] - self.you[0], self.pointer[1] - self.you[1]
            if hypot(dx, dy) > 4:
                return atan2(dy, dx)
        elif self.wish != (0, 0):
            return atan2(self.wish[1], self.wish[0])
        return self.you_face

    def _move_cpu(self):
        """Get behind the ball, carry it forward, then shoot at a side of your goal."""
        _name, speed, error, lag, power = LEVELS[self.level][:5]
        bx, by = self.ball
        self.cpu_plan -= 1
        if self.cpu_plan <= 0:
            self.cpu_plan = random.randint(50, 100)
            self.cpu_goal_y = self.mid_y + random.choice((-1, 1)) * random.uniform(4, GOAL_H * 0.42)
        gx, gy = self.left - 4, self.cpu_goal_y
        length = hypot(gx - bx, gy - by) or 1
        ux, uy = (gx - bx) / length, (gy - by) / length
        rx, ry = self.cpu[0] - bx, self.cpu[1] - by
        behind = rx * ux + ry * uy < -3
        self.cpu_think -= 1
        if self.cpu_think <= 0:
            self.cpu_think = lag
            lead = min(14.0, hypot(rx, ry) * 0.3)
            px, py = bx + self.ball_v[0] * lead, by + self.ball_v[1] * lead
            if behind:
                self.cpu_aim = (px + ux * 4, py + uy * 4)
            else:
                side = 1 if rx * -uy + ry * ux >= 0 else -1
                self.cpu_aim = (px - ux * 9 - uy * side * 10, py - uy * 9 + ux * side * 10)
        self._drive(self.cpu, self.cpu_v, self.cpu_aim[0], self.cpu_aim[1], speed,
                    self.left + PLAYER_R, self.right - PLAYER_R)
        if hypot(*self.cpu_v) > 0.15:
            self.cpu_face = atan2(self.cpu_v[1], self.cpu_v[0])
        if behind and hypot(bx - self.cpu[0], by - self.cpu[1]) < KICK_RANGE - 1:
            face = atan2(gy - by, gx - bx) + random.uniform(-error, error)
            if bx < self.width * 0.56:
                self._try_kick("cpu", self.cpu, face, power)
            else:
                self._try_kick("cpu", self.cpu, face, 1.15)

    def _move_keeper(self, body, key, line_x, defend_left):
        """Keepers shade toward the ball, react late to a shot, and collect loose balls."""
        inward = 1 if defend_left else -1
        bx, by = self.ball
        vx, vy = self.ball_v
        speed = hypot(vx, vy)
        delay, pace = (12, 0.52) if defend_left else LEVELS[self.level][5:7]
        incoming = -vx * inward > 0.5 and speed > 0.85 and (bx - line_x) * inward > -3
        self.gk_seen[key] = self.gk_seen[key] + 1 if incoming else 0
        out = (bx - line_x) * inward  # how far the ball is in front of the keeper's line
        near_mouth = self.mouth_top - 8 <= by <= self.mouth_bottom + 8
        loose = speed < 0.55 and out < 18 and near_mouth
        tx = line_x
        low, high = self.mouth_top + 2, self.mouth_bottom - 2
        if incoming:
            target_y = body[1]
            if self.gk_seen[key] > delay:
                target_y = by + vy * _clamp((line_x - bx) / vx, 0, 60)
        elif loose:
            tx = _clamp(bx, min(line_x - 7 * inward, line_x + 11 * inward),
                        max(line_x - 7 * inward, line_x + 11 * inward))
            target_y = by
            low, high = self.mouth_top - 8, self.mouth_bottom + 8
        else:
            target_y = self.mid_y + (by - self.mid_y) * 0.4
        body[1] = _clamp(body[1] + _clamp(target_y - body[1], -pace, pace), low, high)
        body[0] += _clamp(tx - body[0], -0.8, 0.8)
        if hypot(bx - body[0], by - body[1]) < KEEPER_R + BALL_R + (1.5 if loose else 0.3):
            wing = 22 if by >= self.mid_y else -22
            self._try_kick(key, body, atan2(wing, 34 * inward), 1.7)

    def _drive(self, body, vel, tx, ty, speed, left, right):
        if tx is None:
            vel[0] *= 0.78
            vel[1] *= 0.78
        else:
            dx, dy = tx - body[0], ty - body[1]
            dist = hypot(dx, dy)
            if dist < 1.2:
                vel[0] *= 0.65
                vel[1] *= 0.65
            else:
                vel[0] = vel[0] * 0.62 + dx / dist * speed
                vel[1] = vel[1] * 0.62 + dy / dist * speed
        mag = hypot(*vel)
        cap = speed * 1.1
        if mag > cap:
            vel[0] *= cap / mag
            vel[1] *= cap / mag
        body[0] = _clamp(body[0] + vel[0], left, right)
        body[1] = _clamp(body[1] + vel[1], self.top + PLAYER_R, self.bottom - PLAYER_R)

    def _separate(self, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        dist = hypot(dx, dy)
        need = PLAYER_R * 2 + 0.6
        if dist >= need or dist < 0.01:
            return
        push = (need - dist) * 0.5
        nx, ny = dx / dist, dy / dist
        a[0] -= nx * push
        a[1] -= ny * push
        b[0] += nx * push
        b[1] += ny * push

    def _try_kick(self, who, body, face, power):
        if self.kick_cd[who] > 0:
            return False
        dx, dy = self.ball[0] - body[0], self.ball[1] - body[1]
        dist = hypot(dx, dy)
        if dist > KICK_RANGE:
            return False
        nx, ny = cos(face), sin(face)
        if dist > 0.2:
            nx = nx * 0.72 + dx / dist * 0.28
            ny = ny * 0.72 + dy / dist * 0.28
            mag = hypot(nx, ny) or 1
            nx, ny = nx / mag, ny / mag
        self.ball_v[0] = nx * power
        self.ball_v[1] = ny * power
        self.kick_cd[who] = 16
        self._burst(self.ball[0], self.ball[1])
        return True

    def _ball_step(self):
        self.ball[0] += self.ball_v[0]
        self.ball[1] += self.ball_v[1]
        self.ball_v[0] *= 0.978
        self.ball_v[1] *= 0.978
        speed = hypot(*self.ball_v)
        if speed > 2.35:
            self.ball_v[0] *= 2.35 / speed
            self.ball_v[1] *= 2.35 / speed
        self._bump(self.you, PLAYER_R, self.you_v)
        self._bump(self.cpu, PLAYER_R, self.cpu_v)
        self._bump(self.you_gk, KEEPER_R)
        self._bump(self.cpu_gk, KEEPER_R)
        self._walls()

    def _bump(self, body, radius=PLAYER_R, carry=None):
        dx = self.ball[0] - body[0]
        dy = self.ball[1] - body[1]
        dist = hypot(dx, dy)
        need = radius + BALL_R
        if dist >= need or dist < 0.01:
            return
        nx, ny = dx / dist, dy / dist
        self.ball[0] = body[0] + nx * need
        self.ball[1] = body[1] + ny * need
        closing = self.ball_v[0] * nx + self.ball_v[1] * ny
        if closing < 0:
            self.ball_v[0] -= 1.45 * closing * nx
            self.ball_v[1] -= 1.45 * closing * ny
        if carry is not None:
            push = (carry[0] * nx + carry[1] * ny) * 1.2
            along = self.ball_v[0] * nx + self.ball_v[1] * ny
            if push > along:
                self.ball_v[0] += (push - along) * nx
                self.ball_v[1] += (push - along) * ny

    def _walls(self):
        if self.ball[1] < self.top + BALL_R:
            self.ball[1] = self.top + BALL_R
            self.ball_v[1] = abs(self.ball_v[1]) * 0.7
        elif self.ball[1] > self.bottom - BALL_R:
            self.ball[1] = self.bottom - BALL_R
            self.ball_v[1] = -abs(self.ball_v[1]) * 0.7
        in_mouth = self.mouth_top <= self.ball[1] <= self.mouth_bottom
        if self.ball[0] < self.left + BALL_R:
            if in_mouth and self.ball[0] < self.left - 1:
                self._goal("cpu")
            elif in_mouth:
                self.ball[0] = max(self.ball[0], 3)
            else:
                self.ball[0] = self.left + BALL_R
                self.ball_v[0] = abs(self.ball_v[0]) * 0.68
        elif self.ball[0] > self.right - BALL_R:
            if in_mouth and self.ball[0] > self.right + 1:
                self._goal("you")
            elif in_mouth:
                self.ball[0] = min(self.ball[0], self.width - 3)
            else:
                self.ball[0] = self.right - BALL_R
                self.ball_v[0] = -abs(self.ball_v[0]) * 0.68

    def _goal(self, side):
        if side == "you":
            self.you_score += 1
            self.banner = ("GOAL!", 70)
        else:
            self.cpu_score += 1
            self.banner = ("They score", 70)
        self.pause = 55
        self.ball_v = [0.0, 0.0]
        fill, _mark = self._ball_skin()
        for _ in range(12):
            self.fx.append({
                "x": self.ball[0], "y": self.ball[1],
                "vx": random.uniform(-1.2, 1.2), "vy": random.uniform(-1.4, 0.3),
                "life": random.randint(16, 28), "color": fill,
            })

    def _burst(self, x, y):
        for _ in range(4):
            self.fx.append({
                "x": x, "y": y, "vx": random.uniform(-0.5, 0.5), "vy": random.uniform(-0.5, 0.5),
                "life": 8, "color": (1, 1, 1),
            })

    def _tick_fx(self):
        alive = []
        for p in self.fx:
            p["life"] -= 1
            if p["life"] <= 0:
                continue
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            alive.append(p)
        self.fx = alive

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "play":
            return f"{self.you_score}-{self.cpu_score}  {max(0, self.clock // 60)}s"
        if self.phase == "done":
            return f"{self.you_score}-{self.cpu_score}"
        return self._kit(self._team())[0]

    def menu_line(self):
        cups = self._n("cups")
        return f"Cups {cups}" if cups else f"Won {self._n('wins')}"

    def draw(self, cr, width, height):
        if not self.started:
            cr.set_source_rgb(*PITCH)
            cr.rectangle(0, 0, width, height)
            cr.fill()
            return
        if self.phase == "home":
            self._draw_home(cr, width, height)
        elif self.phase == "pick":
            self._draw_pick(cr, width, height)
        elif self.phase == "skins":
            self._draw_skins(cr, width, height)
        elif self.phase == "table":
            self._draw_table(cr, width, height)
        else:
            self._draw_pitch(cr, width, height)
            if self.phase == "done":
                scrim(cr, width, height)
                title = "You win" if self.you_score > self.cpu_score else "CPU wins" if self.cpu_score > self.you_score else "Draw"
                text(cr, title, 8, height / 2 - 16, width - 16, 16, 13, INK, weight="bold")
                text(cr, f"{self.you_score} - {self.cpu_score}", 8, height / 2 + 2, width - 16, 14, 11, GOLD, weight="bold")
                text(cr, "Tap to continue", 8, height - 18, width - 16, 12, 8, MUTED)

    def _draw_home(self, cr, width, height):
        cr.set_source_rgb(*PITCH)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        name = self._kit(self._team())[0]
        text(cr, f"Soccer · {name}", 8, 2, width - 16, 14, 10, INK, weight="bold")
        rows = (
            ("Exhibition", "One match"),
            ("Cup", "Continue " + CUP[min(self._n("cup_round"), 2)][0] if self._n("cup_on") else f"Cups {self._n('cups')}"),
            ("League", f"Continue {self._n('lg_fix') + 1}/{LEAGUE_N - 1}" if self._league_saved() else f"Titles {self._n('titles')}"),
            ("Team", name),
            ("Skins", SKINS[max(0, min(len(SKINS) - 1, self._n("skin")))][0]),
        )
        for index, (title, sub) in enumerate(rows):
            x, y, w, h = self._home_rect(index)
            fill_round(cr, x, y, w, h, 4, CARD)
            text(cr, title, x + 6, y, w * 0.55, h, 8, INK, weight="bold", align="left")
            text(cr, sub, x + w * 0.45, y, w * 0.5, h, 7, MUTED, align="right")
        if self.note:
            text(cr, self.note, 6, height - 12, width - 12, 10, 7, GOLD)

    def _draw_pick(self, cr, width, height):
        cr.set_source_rgb(*PITCH)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        text(cr, GROUP_NAMES[self.group], 6, 2, 80, 16, 9, INK, weight="bold", align="left")
        text(cr, "Tap to switch", 90, 2, width - 96, 16, 7.5, MUTED, align="right")
        ids = self._group_ids()
        start = self.page * PAGE
        for slot in range(PAGE):
            index = start + slot
            if index >= len(ids):
                break
            name, fill, stripe = self._kit(ids[index])
            x, y, w, h = self._pick_rect(slot)
            fill_round(cr, x, y, w, h, 4, CARD)
            cr.new_path()
            cr.arc(x + 8, y + h / 2, 4.2, 0, 2 * pi)
            cr.set_source_rgb(*fill)
            cr.fill()
            cr.set_source_rgb(*stripe)
            cr.rectangle(x + 6.2, y + h / 2 - 4.2, 1.6, 8.4)
            cr.fill()
            text(cr, name, x + 14, y, w - 16, h, 6.5, INK, align="left")
        text(cr, "Tap the bottom for more", 6, height - 13, width - 12, 10, 7, MUTED)

    def _draw_skins(self, cr, width, height):
        cr.set_source_rgb(*PITCH)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        text(cr, "Ball skins", 8, 2, width - 16, 14, 10, INK, weight="bold")
        for index, (name, fill, mark) in enumerate(SKINS):
            x, y, w, h = self._home_rect(index)
            fill_round(cr, x, y, w, h, 4, CARD)
            cr.new_path()
            cr.arc(x + 10, y + h / 2, 4, 0, 2 * pi)
            cr.set_source_rgb(*rgb(fill))
            cr.fill()
            text(cr, name, x + 18, y, w - 24, h, 8, INK, align="left")
            if index == self._n("skin"):
                text(cr, "On", x, y, w - 6, h, 7.5, GOLD, align="right")

    def _draw_table(self, cr, width, height):
        cr.set_source_rgb(*PITCH)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        text(cr, self.note or "League", 6, 2, width - 12, 12, 9, INK, weight="bold")
        ranked = sorted(self.table, key=lambda row: (row["pts"], row["gf"] - row["ga"]), reverse=True)
        for i, row in enumerate(ranked):
            name = self._kit(row["id"])[0]
            y = 16 + i * 13
            color = GOLD if row["id"] == self._team() else INK
            text(cr, f"{i + 1}  {name}", 8, y, 120, 12, 7.5, color, align="left")
            text(cr, str(row["pts"]), width - 28, y, 20, 12, 7.5, color, align="right")
        text(cr, "Tap for home", 6, height - 12, width - 12, 10, 7, MUTED)

    def _draw_pitch(self, cr, width, height):
        cr.set_source_rgb(*PITCH)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        stripe = (self.right - self.left) / 8
        cr.set_source_rgb(*PITCH_DARK)
        for i in range(0, 8, 2):
            cr.rectangle(self.left + i * stripe, self.top, stripe, self.bottom - self.top)
            cr.fill()
        cr.set_source_rgba(*LINE)
        cr.set_line_width(1)
        cr.rectangle(self.left, self.top, self.right - self.left, self.bottom - self.top)
        cr.stroke()
        cr.move_to(width / 2, self.top)
        cr.line_to(width / 2, self.bottom)
        cr.stroke()
        cr.new_path()
        cr.arc(width / 2, self.mid_y, 12, 0, 2 * pi)
        cr.stroke()
        cr.rectangle(self.left, self.mid_y - 26, 18, 52)
        cr.stroke()
        cr.rectangle(self.right - 18, self.mid_y - 26, 18, 52)
        cr.stroke()
        self._goal_net(cr, self.left, True)
        self._goal_net(cr, self.right, False)
        you_fill, you_stripe = self._kit(self._team())[1:]
        foe_fill, foe_stripe = self._kit(self.foe)[1:]
        self._player(cr, self.you_gk, KEEPER, you_stripe, 0.0)
        self._player(cr, self.cpu_gk, KEEPER, foe_stripe, pi)
        self._player(cr, self.cpu, foe_fill, foe_stripe, self.cpu_face)
        self._player(cr, self.you, you_fill, you_stripe, self.you_face)
        self._ball(cr)
        self._draw_aim(cr)
        for p in self.fx:
            cr.rectangle(p["x"], p["y"], 1.4, 1.4)
            cr.set_source_rgba(*p["color"], min(1, p["life"] / 10))
            cr.fill()
        text(cr, f"{self.you_score}  -  {self.cpu_score}", 0, 1, width, 12, 9, INK, weight="bold")
        text(cr, "GOLD" if self.golden else f"{max(0, self.clock // 60)}s", width - 36, 1, 30, 12, 8, MUTED, align="right")
        label = CUP[min(self._n("cup_round"), 2)][0] if self.mode == "cup" else LEVELS[self.level][0]
        if self.mode == "league":
            label = f"L{self.fixture + 1}"
        text(cr, label, 6, 1, 36, 12, 7.5, MUTED, align="left")
        if self.banner:
            text(cr, self.banner[0], 0, self.mid_y - 16, width, 14, 12, GOLD, weight="bold")

    def _draw_aim(self, cr):
        """A short guide showing where a kick would send the ball."""
        dx, dy = self.ball[0] - self.you[0], self.ball[1] - self.you[1]
        dist = hypot(dx, dy)
        if self.phase != "play" or self.pause or dist > KICK_RANGE or dist < 0.2:
            return
        face = self._aim_angle()
        nx = cos(face) * 0.72 + dx / dist * 0.28
        ny = sin(face) * 0.72 + dy / dist * 0.28
        mag = hypot(nx, ny) or 1
        cr.set_source_rgba(*GOLD, 0.9)
        for step in (6, 10, 14, 18):
            cr.new_path()
            cr.arc(self.ball[0] + nx / mag * step, self.ball[1] + ny / mag * step, 0.9, 0, 2 * pi)
            cr.fill()

    def _goal_net(self, cr, line, left):
        cr.set_source_rgb(*POST)
        cr.set_line_width(1.6)
        depth = 10 if left else -10
        cr.move_to(line, self.mouth_top)
        cr.line_to(line + depth, self.mouth_top)
        cr.line_to(line + depth, self.mouth_bottom)
        cr.line_to(line, self.mouth_bottom)
        cr.stroke()

    def _player(self, cr, body, fill, stripe, face):
        x, y = body
        cr.new_path()
        cr.arc(x, y, PLAYER_R, 0, 2 * pi)
        cr.set_source_rgb(*fill)
        cr.fill()
        cr.set_source_rgb(*stripe)
        cr.rectangle(x - 1.1, y - PLAYER_R + 0.6, 2.2, PLAYER_R * 2 - 1.2)
        cr.fill()
        cr.new_path()
        cr.arc(x + cos(face) * 2.0, y + sin(face) * 2.0, 1.2, 0, 2 * pi)
        cr.set_source_rgb(0.12, 0.1, 0.08)
        cr.fill()

    def _ball(self, cr):
        fill, mark = self._ball_skin()
        x, y = self.ball
        cr.new_path()
        cr.arc(x, y, BALL_R, 0, 2 * pi)
        cr.set_source_rgb(*fill)
        cr.fill()
        cr.new_path()
        cr.arc(x, y, 1.0, 0, 2 * pi)
        cr.set_source_rgb(*mark)
        cr.fill()


def self_check():
    game = SoccerGame({"wins": 0, "team": 16})
    game.begin()
    game.ensure(200, 104)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    game.draw(cairo.Context(surface), 200, 104)
    game.phase = "pick"
    game.draw(cairo.Context(surface), 200, 104)
    game._start_match(1, 1)
    game.pause = 0
    game.ball = [game.right + 3, game.mid_y]
    game.ball_v = [1.2, 0.0]
    game._walls()
    assert game.you_score == 1
    game.pause = 0
    game.you = [80.0, game.mid_y]
    game.ball = [88.0, game.mid_y]
    game.ball_v = [0.0, 0.0]
    game.kick_cd["you"] = 0
    game._try_kick("you", game.you, 0.0, 2.05)
    assert 0.7 < game.ball_v[0] < 2.4
    game.pointer = (150, game.mid_y)
    game.you = [40.0, game.mid_y]
    game.you_v = [0.0, 0.0]
    before = game.you[0]
    game._move_you()
    assert before < game.you[0] < before + 0.8
    game._begin_cup()
    game.group = 1
    game._pick_press(12, 36)
    assert game._n("cup_on") == 1 and game.phase == "play"
    game.clock, game.pause = 1, 0
    game._step()
    assert game.golden and game.phase == "play"
    game._begin_league()
    game._league_kickoff()
    assert len(game.table) == LEAGUE_N
    assert game.table[0]["id"] == game._team()
    game.you_score, game.cpu_score = 2, 0
    game._league_result(True, False)
    game.begin()
    game.ensure(200, 104)
    assert game._league_saved()
    game._resume_league()
    assert game.fixture == 1 and game.table[0]["pts"] == 3
    game.phase = "home"
    game.draw(cairo.Context(surface), 200, 104)
    assert game.hud() and game.menu_line()
    print("soccer ok")


if __name__ == "__main__":
    self_check()
