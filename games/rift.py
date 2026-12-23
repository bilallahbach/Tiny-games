"""A rift run. The mouse moves you, holding fires, and each room offers a power."""

import random
from math import atan2, cos, hypot, pi, sin

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

from .base import Game
from .paint import fill_round, rgb, scrim, text

BG = rgb("#101218")
YOU = rgb("#fff6d0")
CORE = rgb("#ffb703")
INK = rgb("#f4f4f6")
MUTED = rgb("#9aa3b5")
CARD = rgb("#1a1e2a")
BAR_BG = rgb("#2a2e3a")
BAR = rgb("#ff5d6c")
SHOT = rgb("#fff1b8")
ENEMY_SHOT = rgb("#ff7a66")
PAPER = rgb("#f7f4ee")
STAR = (1, 1, 1, 0.2)

POWERS = (
    ("bolt", "Bolt", "+ shot", "#ffd56a"),
    ("haste", "Haste", "faster", "#7ec8ff"),
    ("pierce", "Pierce", "through", "#f4f4f6"),
    ("orbit", "Orbit", "blades", "#e0b15a"),
    ("nova", "Nova", "blast", "#ff8b7a"),
    ("leech", "Leech", "heal", "#7dcea0"),
    ("aegis", "Aegis", "+ life", "#f0d36a"),
    ("fork", "Fork", "split", "#c9a0ff"),
    ("surge", "Surge", "speed", "#6cb6ff"),
    ("heavy", "Heavy", "harder", "#e06a5c"),
    ("chain", "Chain", "jumps", "#9ad0ff"),
    ("guard", "Guard", "shield", "#d7dde8"),
)
INFO = {key: (title, blurb, rgb(color)) for key, title, blurb, color in POWERS}
INFO["mend"] = ("Mend", "heal", rgb("#8dcea0"))
POWER_MAX = {
    "bolt": 4,
    "haste": 3,
    "pierce": 2,
    "orbit": 3,
    "nova": 3,
    "leech": 2,
    "aegis": 2,
    "fork": 2,
    "surge": 3,
    "heavy": 2,
    "chain": 2,
    "guard": 1,
}
EARLY = {"bolt", "haste", "aegis", "surge"}
KIND_COLOR = {
    "drone": rgb("#e06a5c"),
    "dart": rgb("#7ec8ff"),
    "brute": rgb("#b48cff"),
    "spit": rgb("#7dcea0"),
    "boss": rgb("#ff4d6a"),
}
BASE_HP = {"drone": 2, "dart": 1, "brute": 5, "spit": 2}
BASE_R = {"drone": 5.1, "dart": 3.5, "brute": 7.0, "spit": 4.5, "boss": 9.2}
SPEED = {"drone": 0.72, "dart": 1.45, "brute": 0.42, "spit": 0.55, "boss": 0.62}
PLAYER_R = 4.3
RESTART = {Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_r, Gdk.KEY_R}


def _clamp(value, low, high):
    return max(low, min(high, value))


def _dot(cr, x, y, radius, color):
    fill_round(cr, x - radius, y - radius, radius * 2, radius * 2, radius, color)


class RiftGame(Game):
    game_id = "rift"
    title = "Rift"
    accent = (0.98, 0.75, 0.28)

    def begin(self):
        super().begin()
        self.phase = "fight"
        self.pointer = None
        self.firing = False

    def ensure(self, width, height):
        if width < 40 or height < 40:
            return False
        if self.started:
            return False
        self.width = width
        self.height = height
        self._boot()
        self.started = True
        return True

    def _boot(self):
        self.phase = "fight"
        self.room = 1
        self.hp = 5
        self.max_hp = 5
        self.x = self.width / 2
        self.y = self.height / 2
        self.pointer = None
        self.firing = False
        self.kills = 0
        self.leech_n = 0
        self.taught = False
        self.guard = 0
        self.guard_t = 0
        self.spin = 0.0
        self.powers = {key: 0 for key, _title, _blurb, _color in POWERS}
        self.offers = []
        self.trail = []
        self.orbit_cd = {}
        self._start_room()

    def _start_room(self):
        self.phase = "fight"
        self.firing = False
        self.shots = []
        self.enemy_shots = []
        self.boss_volleys = 2
        self.cooldown = 8
        self.iframes = 14 if self.room < 6 else 8
        self.nova_t = 0
        self.nova_r = 0
        self.stars = self._make_stars()
        self.orbit_cd = {}
        self._spawn()
        self._opening_lanes()

    def _make_stars(self):
        rng = random.Random(self.room * 97 + 13)
        return [
            (rng.uniform(4, max(5, self.width - 4)), rng.uniform(4, max(5, self.height - 4)), rng.choice((0.7, 1.0, 1.4)))
            for _ in range(16)
        ]

    def _roster(self):
        if self.room % 5 == 0:
            adds = ["dart"]
            if self.room >= 10:
                adds.append("spit")
            if self.room >= 20:
                adds.append("dart")
            return ["boss", *adds]
        count = min(7, 2 + (self.room + 1) // 2)
        kinds = []
        for index in range(count):
            if self.room >= 6 and index == 0:
                kinds.append("brute")
            elif self.room >= 4 and index % 3 == 1:
                kinds.append("spit")
            elif self.room >= 2 and index % 2 == 0:
                kinds.append("dart")
            else:
                kinds.append("drone")
        return kinds

    def _edge_point(self):
        for _ in range(24):
            side = random.randrange(4)
            if side == 0:
                x, y = random.uniform(8, self.width - 8), 8
            elif side == 1:
                x, y = random.uniform(8, self.width - 8), self.height - 8
            elif side == 2:
                x, y = 8, random.uniform(8, self.height - 8)
            else:
                x, y = self.width - 8, random.uniform(8, self.height - 8)
            if hypot(x - self.x, y - self.y) >= 42:
                return x, y
        return 8.0, 8.0

    def _make(self, kind, x, y):
        if kind == "boss":
            hp = 10 + self.room
        elif kind == "dart":
            hp = BASE_HP[kind] + max(0, (self.room - 4) // 6)
        else:
            hp = BASE_HP[kind] + max(0, (self.room - 1) // 2)
        return {
            "kind": kind,
            "x": x,
            "y": y,
            "hp": hp,
            "max": hp,
            "r": BASE_R[kind],
            "shot": 12 if kind == "boss" else 46 if kind == "spit" else 0,
            "flash": 0,
            "elite": "",
        }

    def _spawn(self):
        self.enemies = []
        for kind in self._roster():
            x, y = self._edge_point()
            self.enemies.append(self._make(kind, x, y))
        if self.room >= 3 and self.room % 5 != 0 and self.enemies:
            pick = self.enemies[-1]
            if pick["kind"] != "boss":
                if random.randrange(2) == 0:
                    pick["elite"] = "quick"
                else:
                    pick["elite"] = "tough"
                    pick["hp"] += 3
                    pick["max"] += 3
                    pick["r"] += 1.1
        for enemy in self.enemies:
            if enemy["kind"] == "boss":
                self._boss_volley(enemy)

    def _bullet_scale(self):
        return 1 + max(0, self.room - 4) * 0.06

    def _opening_lanes(self):
        if self.room < 8:
            return
        lanes = min(6, 1 + (self.room - 8) // 3)
        home = self.room >= 14
        speed = 1.2 + max(0, self.room - 8) * 0.06
        for index in range(lanes):
            side = index % 4
            if side == 0:
                x, y = 8 + index * 12, -6
            elif side == 1:
                x, y = self.width - 8 - index * 8, self.height + 6
            elif side == 2:
                x, y = -6, 10 + index * 10
            else:
                x, y = self.width + 6, self.height - 10 - index * 8
            dx = self.x - x
            dy = self.y - y
            ang = atan2(dy, dx) + (index - (lanes - 1) / 2) * 0.22
            self._push_enemy_shot(x, y, cos(ang) * speed, sin(ang) * speed, home)

    def _player_speed(self):
        return 2.45 * (1 + 0.18 * self.powers["surge"])

    def _enemy_speed(self, enemy):
        scale = 1 + max(0, self.room - 4) * 0.055
        if enemy["elite"] == "quick":
            scale += 0.45
        return SPEED[enemy["kind"]] * scale

    def _nearest(self, ignore=(), x=None, y=None, limit=None):
        origin_x = self.x if x is None else x
        origin_y = self.y if y is None else y
        best = None
        best_dist = None
        for enemy in self.enemies:
            if enemy["hp"] <= 0 or id(enemy) in ignore:
                continue
            dist = hypot(enemy["x"] - origin_x, enemy["y"] - origin_y)
            if limit is not None and dist > limit:
                continue
            if best_dist is None or dist < best_dist:
                best = enemy
                best_dist = dist
        return best

    def _move_player(self):
        self.trail.append((self.x, self.y))
        if len(self.trail) > 4:
            del self.trail[0]
        if not self.pointer:
            return
        dx = self.pointer[0] - self.x
        dy = self.pointer[1] - self.y
        dist = hypot(dx, dy)
        if dist < 0.8:
            return
        step = min(self._player_speed(), dist)
        self.x = _clamp(self.x + dx / dist * step, 6, self.width - 6)
        self.y = _clamp(self.y + dy / dist * step, 6, self.height - 6)

    def _fire(self):
        target = self._nearest()
        if target is None:
            return 0
        self.taught = True
        base = atan2(target["y"] - self.y, target["x"] - self.x)
        count = 1 + self.powers["bolt"]
        spread = 0.2 if count > 1 else 0.0
        heavy = self.powers["heavy"]
        damage = 1 + 2 * heavy
        speed = 4.3 * (0.72 if heavy else 1)
        radius = 2.0 + heavy * 0.7
        left = 1 + self.powers["pierce"]
        for index in range(count):
            ang = base + (index - (count - 1) / 2) * spread
            self.shots.append(
                {
                    "x": self.x,
                    "y": self.y,
                    "vx": cos(ang) * speed,
                    "vy": sin(ang) * speed,
                    "dmg": damage,
                    "left": left,
                    "r": radius,
                    "life": 28,
                    "seen": set(),
                    "gen": 0,
                }
            )
        self.cooldown = max(5, int(14 * (0.8 ** self.powers["haste"])))
        return count

    def _damage(self, enemy, amount, nova=True):
        if enemy["hp"] <= 0:
            return
        enemy["hp"] -= amount
        enemy["flash"] = 5
        if enemy["hp"] <= 0:
            enemy["hp"] = 0
            self._on_death(enemy, nova)

    def _on_death(self, enemy, nova):
        self.kills += 1
        if self.powers["leech"]:
            self.leech_n += 1
            need = 4 if self.powers["leech"] == 1 else 2
            if self.leech_n >= need:
                self.leech_n = 0
                self.hp = min(self.max_hp, self.hp + 1)
        if nova and self.powers["nova"]:
            self._nova(enemy["x"], enemy["y"])

    def _nova(self, x, y):
        reach = 18 + 8 * self.powers["nova"]
        self.nova_x = x
        self.nova_y = y
        self.nova_r = reach
        self.nova_t = 7
        for enemy in self.enemies:
            if enemy["hp"] <= 0:
                continue
            if hypot(enemy["x"] - x, enemy["y"] - y) <= reach + enemy["r"]:
                self._damage(enemy, 1, nova=False)

    def _chain_from(self, enemy, damage):
        jumps = self.powers["chain"]
        jump_damage = max(1, damage // 2)
        ignore = {id(enemy)}
        current = enemy
        for _ in range(jumps):
            nxt = self._nearest(ignore, current["x"], current["y"], 48)
            if nxt is None:
                return
            ignore.add(id(nxt))
            self._damage(nxt, jump_damage, nova=False)
            current = nxt

    def _fork_from(self, enemy, shot, pending):
        if shot["gen"] >= self.powers["fork"]:
            return
        nxt = self._nearest({id(enemy)}, enemy["x"], enemy["y"], 70)
        if nxt is None:
            return
        dx = nxt["x"] - enemy["x"]
        dy = nxt["y"] - enemy["y"]
        dist = hypot(dx, dy) or 1
        speed = hypot(shot["vx"], shot["vy"]) or 4
        pending.append(
            {
                "x": enemy["x"],
                "y": enemy["y"],
                "vx": dx / dist * speed,
                "vy": dy / dist * speed,
                "dmg": shot["dmg"],
                "left": 1,
                "r": shot["r"],
                "life": 18,
                "seen": {id(enemy)},
                "gen": shot["gen"] + 1,
            }
        )

    def _resolve_shots(self):
        pending = []
        kept = []
        for shot in self.shots:
            shot["x"] += shot["vx"]
            shot["y"] += shot["vy"]
            shot["life"] -= 1
            if shot["life"] <= 0 or not self._on_field(shot["x"], shot["y"]):
                continue
            hit = False
            for enemy in self.enemies:
                if enemy["hp"] <= 0 or id(enemy) in shot["seen"]:
                    continue
                if hypot(enemy["x"] - shot["x"], enemy["y"] - shot["y"]) <= enemy["r"] + shot["r"]:
                    shot["seen"].add(id(enemy))
                    self._damage(enemy, shot["dmg"])
                    self._chain_from(enemy, shot["dmg"])
                    self._fork_from(enemy, shot, pending)
                    shot["left"] -= 1
                    hit = True
                    break
            if hit and shot["left"] <= 0:
                continue
            kept.append(shot)
        self.shots = kept + pending

    def _on_field(self, x, y):
        return -14 <= x <= self.width + 14 and -14 <= y <= self.height + 14

    def _steer(self, enemy):
        dx = self.x - enemy["x"]
        dy = self.y - enemy["y"]
        dist = hypot(dx, dy)
        if dist < 0.01:
            return
        ux = dx / dist
        uy = dy / dist
        if enemy["kind"] == "spit":
            if dist < 36:
                ux, uy = -ux, -uy
            elif dist < 58:
                ux, uy = -uy, ux
        speed = self._enemy_speed(enemy)
        enemy["x"] = _clamp(enemy["x"] + ux * speed, enemy["r"], self.width - enemy["r"])
        enemy["y"] = _clamp(enemy["y"] + uy * speed, enemy["r"], self.height - enemy["r"])

    def _push_enemy_shot(self, x, y, vx, vy, home):
        self.enemy_shots.append({"x": x, "y": y, "vx": vx, "vy": vy, "r": 2.0, "life": 74, "home": home})
        if len(self.enemy_shots) > 20:
            del self.enemy_shots[0]

    def _aimed_shot(self, enemy, speed, home, spread):
        ang = atan2(self.y - enemy["y"], self.x - enemy["x"]) + spread
        scaled = speed * self._bullet_scale()
        self._push_enemy_shot(enemy["x"], enemy["y"], cos(ang) * scaled, sin(ang) * scaled, home)

    def _boss_volley(self, enemy):
        self.boss_volleys += 1
        if self.boss_volleys % 3 == 0:
            speed = 1.45 * self._bullet_scale()
            for index in range(6):
                ang = self.spin + index * pi / 3
                self._push_enemy_shot(enemy["x"], enemy["y"], cos(ang) * speed, sin(ang) * speed, False)
            return
        self._aimed_shot(enemy, 1.7, False, -0.32)
        self._aimed_shot(enemy, 1.55, True, 0)
        self._aimed_shot(enemy, 1.7, False, 0.32)

    def _maybe_shoot(self, enemy):
        if enemy["kind"] not in ("spit", "boss") or enemy["hp"] <= 0:
            return
        enemy["shot"] -= 1
        if enemy["shot"] > 0:
            return
        if enemy["kind"] == "boss":
            self._boss_volley(enemy)
            enemy["shot"] = max(18, 42 - self.room // 2)
        else:
            self._aimed_shot(enemy, 1.65, False, 0)
            if self.room >= 12:
                self._aimed_shot(enemy, 1.45, False, 0.45)
            enemy["shot"] = 54

    def _move_enemies(self):
        for enemy in self.enemies:
            if enemy["hp"] <= 0:
                continue
            self._steer(enemy)
            self._maybe_shoot(enemy)
        for enemy in self.enemies:
            if enemy["hp"] <= 0 or self.phase != "fight":
                continue
            if hypot(enemy["x"] - self.x, enemy["y"] - self.y) <= enemy["r"] + PLAYER_R:
                self._hurt(enemy)
                if self.phase != "fight":
                    return
        self._separate()

    def _separate(self):
        for index, one in enumerate(self.enemies):
            for other in self.enemies[index + 1 :]:
                dx = other["x"] - one["x"]
                dy = other["y"] - one["y"]
                dist = hypot(dx, dy)
                need = one["r"] + other["r"] + 1
                if dist >= need:
                    continue
                if dist < 0.01:
                    dx, dy, dist = 1.0, 0.0, 1.0
                push = (need - dist) / 2
                one["x"] -= dx / dist * push
                one["y"] -= dy / dist * push
                other["x"] += dx / dist * push
                other["y"] += dy / dist * push
            one["x"] = _clamp(one["x"], one["r"], self.width - one["r"])
            one["y"] = _clamp(one["y"], one["r"], self.height - one["r"])

    def _blade_points(self):
        count = self.powers["orbit"]
        if not count:
            return []
        points = []
        for index in range(count):
            ang = self.spin + index * 2 * pi / count
            points.append((self.x + cos(ang) * 15, self.y + sin(ang) * 15))
        return points

    def _orbit(self):
        if not self.powers["orbit"]:
            return
        for bx, by in self._blade_points():
            for enemy in self.enemies:
                if enemy["hp"] <= 0:
                    continue
                ident = id(enemy)
                if ident in self.orbit_cd:
                    continue
                if hypot(enemy["x"] - bx, enemy["y"] - by) <= enemy["r"] + 2.4:
                    self.orbit_cd[ident] = 12
                    self._damage(enemy, 1)

    def _resolve_enemy_shots(self):
        kept = []
        for shot in self.enemy_shots:
            if shot["home"]:
                dx = self.x - shot["x"]
                dy = self.y - shot["y"]
                dist = hypot(dx, dy) or 1
                speed = hypot(shot["vx"], shot["vy"]) or 1.5
                pull = 0.1 + max(0, self.room - 10) * 0.015
                shot["vx"] = shot["vx"] * (1 - pull) + (dx / dist) * speed * pull
                shot["vy"] = shot["vy"] * (1 - pull) + (dy / dist) * speed * pull
                mag = hypot(shot["vx"], shot["vy"]) or 1
                shot["vx"] *= speed / mag
                shot["vy"] *= speed / mag
            shot["x"] += shot["vx"]
            shot["y"] += shot["vy"]
            shot["life"] -= 1
            if shot["life"] <= 0 or not self._on_field(shot["x"], shot["y"]):
                continue
            if hypot(shot["x"] - self.x, shot["y"] - self.y) <= PLAYER_R + shot["r"]:
                self._hurt(shot)
                if self.phase != "fight":
                    break
                continue
            kept.append(shot)
        self.enemy_shots = kept

    def _hurt(self, source=None):
        if self.phase != "fight" or self.iframes > 0:
            return
        if source is not None:
            dx = self.x - source["x"]
            dy = self.y - source["y"]
            dist = hypot(dx, dy) or 1
            self.x = _clamp(self.x + dx / dist * 11, 6, self.width - 6)
            self.y = _clamp(self.y + dy / dist * 11, 6, self.height - 6)
        if self.guard:
            self.guard = 0
            self.guard_t = 180
            self.iframes = 16
            return
        self.hp -= 1
        self.iframes = 26
        if self.hp <= 0:
            self.hp = 0
            self._die()

    def _die(self):
        self.phase = "down"
        self.firing = False
        self._note_depth()
        self.record["runs"] = int(self.record.get("runs", 0)) + 1
        self._mark()

    def _note_depth(self):
        if self.room > int(self.record.get("best_room", 0)):
            self.record["best_room"] = self.room
            self._mark()

    def _sweep(self):
        self.enemies = [enemy for enemy in self.enemies if enemy["hp"] > 0]

    def _tick_timers(self):
        self.spin += 0.12
        if self.iframes > 0:
            self.iframes -= 1
        if self.nova_t > 0:
            self.nova_t -= 1
        if self.guard_t > 0:
            self.guard_t -= 1
            if self.guard_t == 0 and self.powers["guard"]:
                self.guard = 1
        for key in list(self.orbit_cd):
            self.orbit_cd[key] -= 1
            if self.orbit_cd[key] <= 0:
                del self.orbit_cd[key]
        for enemy in self.enemies:
            if enemy["flash"] > 0:
                enemy["flash"] -= 1

    def _step(self):
        if self.phase != "fight":
            return
        self._move_player()
        self._tick_timers()
        if self.firing and self.cooldown <= 0:
            self._fire()
        elif self.cooldown > 0:
            self.cooldown -= 1
        self._resolve_shots()
        self._sweep()
        if not self.enemies:
            self._enter_gift()
            return
        self._move_enemies()
        if self.phase != "fight":
            return
        self._orbit()
        if self.phase != "fight":
            return
        self._sweep()
        if not self.enemies:
            self._enter_gift()
            return
        self._resolve_enemy_shots()

    def _enter_gift(self):
        self.phase = "gift"
        self.firing = False
        self.shots = []
        self.enemy_shots = []
        if self.room < 6:
            self.hp = min(self.max_hp, self.hp + 1)
        self._note_depth()
        self.offers = self._offers()

    def _offers(self):
        bag = []
        for key, _title, _blurb, _color in POWERS:
            if self.powers[key] >= POWER_MAX[key]:
                continue
            bag.append(key)
            if self.room <= 2 and key in EARLY:
                bag.append(key)
        random.shuffle(bag)
        picks = []
        for key in bag:
            if key not in picks:
                picks.append(key)
            if len(picks) == 3:
                break
        while len(picks) < 3:
            picks.append("mend")
        return picks

    def _take(self, index):
        if self.phase != "gift" or index < 0 or index >= len(self.offers):
            return
        key = self.offers[index]
        if key == "mend":
            self.hp = min(self.max_hp, self.hp + 2)
        else:
            self.powers[key] += 1
            if key == "aegis":
                self.max_hp += 2
                self.hp = min(self.max_hp, self.hp + 2)
            elif key == "guard":
                self.guard = 1
                self.guard_t = 0
        self.room += 1
        self._start_room()
        self._act("arm")

    def _card_box(self, index, width, height):
        gap = 4
        margin = 5
        card_w = (width - margin * 2 - gap * 2) / 3
        return margin + index * (card_w + gap), 8, card_w, height - 16

    def timer_delay(self):
        if self.started and self.phase == "fight":
            return 32
        return None

    def on_timeout(self):
        self._step()

    def on_motion(self, x, y, width, height):
        self.pointer = (x, y)

    def on_press(self, x, y, width, height, button=1):
        self.pointer = (x, y)
        if not self.started or button != 1:
            return
        if self.phase == "down":
            self._boot()
            self._act("arm")
            return
        if self.phase == "gift":
            for index in range(len(self.offers)):
                left, top, card_w, card_h = self._card_box(index, width, height)
                if left <= x <= left + card_w and top <= y <= top + card_h:
                    self._take(index)
                    return
            return
        self.firing = True

    def on_button_release(self, x, y, width, height, button=1):
        if button == 1:
            self.firing = False

    def on_leave(self):
        self.firing = False

    def on_blur(self):
        self.firing = False

    def on_key(self, keyval):
        if self.started and self.phase == "down" and keyval in RESTART:
            self._boot()
            self._act("arm")

    def hide_cursor(self):
        return self.started and self.phase == "fight"

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "down":
            return "Down"
        if self.phase == "gift":
            return f"Pick {self.hp}/{self.max_hp}"
        if not self.taught:
            return "Hold"
        if any(enemy["kind"] == "boss" for enemy in self.enemies):
            return f"Boss {self.hp}/{self.max_hp}"
        return f"R{self.room} {self.hp}/{self.max_hp}"

    def menu_line(self):
        best = int(self.record.get("best_room", 0))
        return f"Best {best}" if best else "New"

    def _draw_hp(self, cr):
        width = 44
        fill_round(cr, 6, 5, width, 3, 1.5, BAR_BG)
        if self.max_hp <= 0 or self.hp <= 0:
            return
        fill_round(cr, 6, 5, max(3, width * self.hp / self.max_hp), 3, 1.5, BAR)

    def _draw_build(self, cr):
        x = 54
        for key, _title, _blurb, _color in POWERS:
            rank = self.powers[key]
            for _ in range(rank):
                fill_round(cr, x, 5, 3, 3, 1, INFO[key][2])
                x += 4
                if x > self.width - 6:
                    return

    def _draw_cards(self, cr, width, height):
        for index, key in enumerate(self.offers):
            left, top, card_w, card_h = self._card_box(index, width, height)
            title, blurb, color = INFO[key]
            rank = self.powers.get(key, 0)
            if rank:
                title = f"{title} {rank + 1}"
            fill_round(cr, left, top, card_w, card_h, 4, CARD)
            fill_round(cr, left + 4, top, card_w - 8, 3, 1.5, color)
            text(cr, title, left + 2, top + card_h * 0.34, card_w - 4, 16, 8, INK, weight="bold")
            text(cr, blurb, left + 2, top + card_h * 0.54, card_w - 4, 14, 7, MUTED)

    def draw(self, cr, width, height):
        cr.set_source_rgb(*BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.started:
            return
        for sx, sy, size in self.stars:
            fill_round(cr, sx, sy, size, size, size, STAR)
        if self.nova_t > 0:
            cr.set_source_rgba(1, 0.62, 0.35, 0.45)
            cr.set_line_width(1.6)
            cr.arc(self.nova_x, self.nova_y, max(4, self.nova_r * (1.2 - self.nova_t / 10)), 0, 2 * pi)
            cr.stroke()
        for shot in self.enemy_shots:
            _dot(cr, shot["x"], shot["y"], shot["r"], ENEMY_SHOT)
        for shot in self.shots:
            cr.set_source_rgba(1, 0.93, 0.7, 0.45)
            cr.set_line_width(max(1, shot["r"] * 0.7))
            cr.move_to(shot["x"], shot["y"])
            cr.line_to(shot["x"] - shot["vx"] * 1.5, shot["y"] - shot["vy"] * 1.5)
            cr.stroke()
            _dot(cr, shot["x"], shot["y"], shot["r"], SHOT)
        for enemy in self.enemies:
            color = PAPER if enemy["flash"] else KIND_COLOR[enemy["kind"]]
            if enemy["elite"]:
                _dot(cr, enemy["x"], enemy["y"], enemy["r"] + 1.5, (*PAPER, 0.28))
            _dot(cr, enemy["x"], enemy["y"], enemy["r"], color)
            if enemy["kind"] == "boss":
                _dot(cr, enemy["x"], enemy["y"], enemy["r"] * 0.38, BG)
                ratio = enemy["hp"] / enemy["max"] if enemy["max"] else 0
                fill_round(cr, enemy["x"] - 8, enemy["y"] - enemy["r"] - 4, 16, 2, 1, BAR_BG)
                if ratio > 0:
                    fill_round(cr, enemy["x"] - 8, enemy["y"] - enemy["r"] - 4, max(2, 16 * ratio), 2, 1, BAR)
        if self.phase != "gift":
            for index, (tx, ty) in enumerate(self.trail):
                _dot(cr, tx, ty, 2.0, (*CORE, 0.08 + index * 0.05))
            if self.guard:
                cr.set_source_rgba(0.9, 0.94, 1, 0.9)
                cr.set_line_width(1.2)
                cr.arc(self.x, self.y, PLAYER_R + 3.2, 0, 2 * pi)
                cr.stroke()
            for bx, by in self._blade_points():
                _dot(cr, bx, by, 2.3, CORE)
            body = (*YOU, 0.4) if self.iframes and self.iframes % 2 == 0 else YOU
            _dot(cr, self.x, self.y, PLAYER_R, body)
            _dot(cr, self.x, self.y, 1.7, CORE)
        if self.phase != "down":
            self._draw_hp(cr)
            self._draw_build(cr)
        if self.phase == "fight" and not self.taught:
            text(cr, "Hold to fire", 8, height - 18, width - 16, 14, 8, MUTED)
        if self.phase == "gift":
            self._draw_cards(cr, width, height)
        if self.phase == "down":
            scrim(cr, width, height)
            text(cr, "Down", 8, height / 2 - 18, width - 16, 16, 13, INK, weight="bold")
            text(cr, f"Room {self.room}", 8, height / 2, width - 16, 14, 8, MUTED)


def self_check():
    game = RiftGame({"best_room": 0, "runs": 0})
    game.begin()
    assert game.ensure(200, 104)
    assert game.phase == "fight" and game.room == 1 and game.hp == 5
    assert game._roster() == ["drone", "drone", "drone"]
    assert len(game.enemies) == 3
    game.room = 5
    assert game._roster()[0] == "boss"
    game.room = 1
    game.pointer = (150, 40)
    game.x, game.y = 40, 40
    game.on_timeout()
    assert game.x > 40
    game.enemies = [
        {"kind": "drone", "x": 80, "y": 40, "hp": 2, "max": 2, "r": 5, "shot": 0, "flash": 0, "elite": ""}
    ]
    game.shots = [
        {"x": 80, "y": 40, "vx": 0, "vy": 0, "dmg": 1, "left": 1, "r": 2, "life": 4, "seen": set(), "gen": 0}
    ]
    game._resolve_shots()
    assert game.enemies[0]["hp"] == 1
    game.powers["bolt"] = 1
    game.x, game.y = 20, 20
    game.shots = []
    assert game._fire() == 2
    game.powers["bolt"] = 0
    game.guard = 1
    game.hp = 4
    game.iframes = 0
    game._hurt()
    assert game.hp == 4 and game.guard == 0
    game.enemies = []
    game.phase = "fight"
    game._step()
    assert game.phase == "gift" and len(game.offers) == 3
    assert game.record["best_room"] == 1
    chosen = game.offers[0]
    game._take(0)
    assert game.room == 2 and game.phase == "fight" and game.enemies
    if chosen != "mend":
        assert game.powers[chosen] == 1
    game.hp = 1
    game.iframes = 0
    game.guard = 0
    game.pointer = (game.x, game.y)
    game.enemies = [
        {"kind": "drone", "x": game.x, "y": game.y, "hp": 5, "max": 5, "r": 6, "shot": 0, "flash": 0, "elite": ""}
    ]
    game._step()
    assert game.phase == "down"
    assert game.record["best_room"] == 2 and game.record["runs"] == 1
    game._boot()
    assert game.room == 1 and game.phase == "fight" and game.record["runs"] == 1
    assert all(rank == 0 for rank in game.powers.values())
    print("rift ok")
