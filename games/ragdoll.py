"""Ragdoll. A stick man you grab and throw, with guns, cars, glass, water and fire."""

import random
import time
from math import ceil, cos, hypot, pi, sin

import cairo

from .base import Game
from .paint import fill_round, rgb, scrim, text
from .pool import CARD, DARK_INK, GOLD, INK, MUTED, _coin

DT = 1 / 60
GRAVITY = 0.27
DAMP = 0.997
ITER = 10
VMAX = 12.0          # nothing moves faster than this per step
HP_MAX = 100.0
FALL_SHOCK = 7.0     # a hit this hard knocks a standing man down
PASS_HP = 28.0       # below this he is too weak to stay on his feet
GETUP_HP = 22.0      # he only climbs back up while he still has this much
SMASH_STEPS = 1800   # thirty seconds
LAUNCH_TRIES = 3
LAUNCH_WIDTH = 2600
METER = 4.0          # pixels in a metre
RAMP_W, RAMP_H = 34.0, 14.0
BLOCK_W, BLOCK_H = 10.0, 18.0
PAD_W = 9.0          # half widths
SPIKE_H, PAD_H = 5.0, 3.0
PAD_V = 8.5
MAX_PROPS = 10
CAR_W, CAR_H = 28.0, 9.0
GLASS_W, GLASS_H = 3.2, 22.0
POOL_W = 22.0
WATER_D = 13.0
SAW_R = 7.0
FIRE_W = 10.0
BULLET_V = 9.5

HEAD, NECK, WAIST, HIP, ELBL, HANDL, ELBR, HANDR, KNEEL, FOOTL, KNEER, FOOTR = range(12)
RADII = (4.2, 1.8, 1.6, 2.0, 1.5, 1.9, 1.5, 1.9, 1.6, 2.2, 1.6, 2.2)
STICKS = (
    (HEAD, NECK, 5.5), (NECK, WAIST, 6.5), (WAIST, HIP, 5.5),
    (NECK, ELBL, 6.5), (ELBL, HANDL, 6.5), (NECK, ELBR, 6.5), (ELBR, HANDR, 6.5),
    (HIP, KNEEL, 8.0), (KNEEL, FOOTL, 8.0), (HIP, KNEER, 8.0), (KNEER, FOOTR, 8.0),
)
# keeps the spine and the limbs from folding into nothing
RANGES = (
    (NECK, HIP, 9.4, 12.0), (HEAD, WAIST, 8.6, 12.0),
    (HIP, FOOTL, 3.0, 15.8), (HIP, FOOTR, 3.0, 15.8),
    (NECK, HANDL, 2.5, 13.0), (NECK, HANDR, 2.5, 13.0),
)
# joints that only bend one way: knees back, elbows forward
LIMITS = (
    (HIP, KNEEL, FOOTL, 1), (HIP, KNEER, FOOTR, -1),
    (NECK, ELBL, HANDL, -1), (NECK, ELBR, HANDR, 1),
)
BACK_LIMBS = {ELBL, HANDL, KNEEL, FOOTL}

WALL_TOP = rgb("#1b2131")
WALL_BOT = rgb("#2c3652")
FLOOR = rgb("#3b4052")
FLOOR_EDGE = rgb("#6b7390")
SHOUTS = ("POW!", "BAM!", "WHAM!", "OOF!", "OUCH!", "BONK!", "SMASH!")

SKINS = (
    ("White", "#f2f2f6", 0),
    ("Red", "#ff5a4d", 40),
    ("Cyan", "#4dd2ff", 40),
    ("Lime", "#9dff4d", 60),
    ("Gold", "#ffd23f", 120),
)
PROPS = (
    ("Ball", 0), ("Ramp", 60), ("Block", 80), ("Spikes", 120), ("Pad", 100),
    ("Gun", 90), ("Car", 110), ("Glass", 70), ("Water", 80), ("Fire", 100),
    ("Saw", 0), ("Freeze", 0),
)
TOOL_N = 13  # twelve tools plus the clear button
BLOOD = (0.72, 0.03, 0.06)
STAND = (
    (0.0, -17.5), (0.0, -12.0), (0.0, -5.5), (0.0, 0.0),
    (-3.0, -6.2), (-3.5, 0.3), (3.0, -6.2), (3.5, 0.3),
    (-1.0, 8.0), (-2.5, 16.0), (1.0, 8.0), (2.5, 16.0),
)
POWER_PRICES = (60, 120, 220)
SIZE_PRICES = (80, 160)
NEW_KEYS = {"coins": 0, "best_smash": 0, "best_launch": 0, "kos": 0, "dmg": 0, "up_power": 0, "up_size": 0,
            "skin": 0, "skins": 1, "props": 1, "m_day": 0, "m_0": 0, "m_1": 0, "m_2": 0, "m_claim": 0}
MISSIONS = (
    ("dmg", "Deal 300 damage", 300, 40),
    ("ko", "Knock him out twice", 2, 50),
    ("combo", "Chain 8 hits", 8, 50),
    ("launch", "Launch him 60m", 60, 50),
    ("smash", "Score 700 in Smash", 700, 60),
    ("play", "Play 3 rounds", 3, 30),
)


def _mix(color, other, amount):
    return tuple(color[i] + (other[i] - color[i]) * amount for i in range(3))


def _clamp(value, low, high):
    return max(low, min(high, value))


def _star(cr, cx, cy, outer, inner, rot):
    cr.new_path()
    for k in range(10):
        ang = rot - pi / 2 + k * pi / 5
        radius = outer if k % 2 == 0 else inner
        px, py = cx + cos(ang) * radius, cy + sin(ang) * radius
        if k == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.close_path()


class RagdollGame(Game):
    game_id = "ragdoll"
    title = "Ragdoll"
    accent = (1.0, 0.42, 0.38)

    def begin(self):
        super().begin()
        self.phase = "home"
        self.mode = ""
        self.note = ""
        self.pointer = None
        self.last = None
        self.acc = 0.0
        self.fx = []
        self.props = []
        self.man = None
        self.ball = None
        self.hold = None
        self.bullets = []
        self.stains = []
        self.cam = 0.0
        self.pcam = 0.0   # camera offset when the mouse last moved
        self.tick = 0
        self.shake = 0
        self.freeze = 0
        self.tool = -1
        self.grab = None
        self.grab_v = (0.0, 0.0)
        self.pointer_v = (0.0, 0.0)
        self.score = 0
        self.combo = 0
        self.combo_t = 0
        self.clock = 0
        self.tries = 0
        self.lstate = "ready"
        self.dist = 0.0
        self.best_try = 0.0
        self.pause = 0
        self.popup = None
        self.result = None
        self.dmg_acc = 0.0
        self.carry = 0
        self.fly_t = 0
        self._last_pointer = None
        self.ptr_hist = []
        self.grab_off = (0.0, 0.0)
        self.hold_off = (0.0, 0.0)
        self.peak_combo = 0
        self.shop_prop = 1
        self.shop_skin = 0
        self.hint = True

    def ensure(self, width, height):
        if width < 80 or height < 60:
            return False
        if self.started:
            return False
        self.width = width
        self.height = height
        self.ground = height - 14
        self.world_w = width
        self.started = True
        self._reset_man()
        return False

    # ----- save -----

    def _n(self, key):
        if key == "props":
            return (1 << len(PROPS)) - 1
        if key == "skins":
            return (1 << len(SKINS)) - 1
        if key == "up_power":
            return len(POWER_PRICES)
        if key == "up_size":
            return len(SIZE_PRICES)
        try:
            return int(self.record.get(key, NEW_KEYS.get(key, 0)))
        except (TypeError, ValueError):
            return NEW_KEYS.get(key, 0)

    def _put(self, key, value):
        self.record[key] = int(value)
        self._mark()

    def _earn(self, amount):
        self._put("coins", self._n("coins") + int(amount))

    def _day(self):
        return int(time.strftime("%Y%m%d"))

    def _missions(self):
        today = self._day()
        if self._n("m_day") != today:
            self.record["m_day"] = today
            for slot in range(3):
                self.record[f"m_{slot}"] = 0
            self.record["m_claim"] = 0
            self._mark()
        picks = random.Random(today).sample(range(len(MISSIONS)), 3)
        claimed = self._n("m_claim")
        out = []
        for slot, index in enumerate(picks):
            kind, label, target, prize = MISSIONS[index]
            out.append({
                "kind": kind, "text": label, "target": target, "prize": prize,
                "progress": min(target, self._n(f"m_{slot}")), "claimed": bool(claimed >> slot & 1),
            })
        return out

    def _credit(self, kind, amount=1, peak=False):
        for slot, mission in enumerate(self._missions()):
            if mission["kind"] != kind or mission["claimed"]:
                continue
            now = self._n(f"m_{slot}")
            self._put(f"m_{slot}", max(now, amount) if peak else now + amount)

    def _claimable(self):
        return sum(1 for m in self._missions() if m["progress"] >= m["target"] and not m["claimed"])

    def _claim(self, slot):
        mission = self._missions()[slot]
        if mission["claimed"]:
            self.note = "Already claimed"
        elif mission["progress"] < mission["target"]:
            self.note = f"{mission['progress']} of {mission['target']} so far"
        else:
            self._earn(mission["prize"])
            self._put("m_claim", self._n("m_claim") | (1 << slot))
            self.note = f"+{mission['prize']} coins"
            self._coin_burst(self.width * 0.8, 16)

    def _bank(self):
        """Turn the damage dealt so far into mission progress and a few coins."""
        whole = int(self.dmg_acc)
        if whole <= 0:
            return
        self.dmg_acc -= whole
        self._put("dmg", self._n("dmg") + whole)
        self._credit("dmg", whole)
        if self.mode == "sandbox":
            self.carry += whole
            if self.carry >= 25:
                self._earn(self.carry // 25)
                self.carry %= 25

    def _coin_burst(self, x, count):
        self._act("arm")
        for _ in range(min(count, 22)):
            self._spawn("coin", x + random.uniform(-10, 10), self.height * 0.5 + random.uniform(-6, 6),
                        random.uniform(-1.2, 1.2), random.uniform(-3.2, -1.4), random.randint(30, 52), GOLD, random.uniform(0.8, 1.1))

    def _throw_gain(self):
        return 0.95 + 0.17 * self._n("up_power")

    def _gun_damage(self):
        return 14.0 + 4.0 * self._n("up_size")

    def _skin_color(self):
        return rgb(SKINS[max(0, min(len(SKINS) - 1, self._n("skin")))][1])

    # ----- the man -----

    def _reset_man(self, x=None):
        gy = self.ground
        x0 = x if x is not None else (36.0 if self.mode == "launch" else self.width * 0.5)
        layout = (
            (x0, gy - 35.5), (x0, gy - 30.0), (x0, gy - 23.5), (x0, gy - 18.0),
            (x0 - 3.0, gy - 24.2), (x0 - 3.5, gy - 17.7), (x0 + 3.0, gy - 24.2), (x0 + 3.5, gy - 17.7),
            (x0 - 1.0, gy - 10.0), (x0 - 2.5, gy - 2.0), (x0 + 1.0, gy - 10.0), (x0 + 2.5, gy - 2.0),
        )
        pts = [{"x": px, "y": py, "ox": px, "oy": py, "r": RADII[i], "cd": 0} for i, (px, py) in enumerate(layout)]
        self.man = {"pts": pts, "stance": "stand", "hp": HP_MAX, "ko": False, "face": 0, "flash": 0,
                    "settled": 0, "start_x": x0, "ko_t": 0, "shock": 0.0, "burn": 0, "recover": 0,
                    "anchor": x0, "slam": 0, "wounds": [], "ice": 0, "ice_off": [], "ice_v": [0.0, 0.0], "air": 100}
        self.grab = None
        self.hold = None
        self.combo = 0
        self.combo_t = 0
        self.lstate = "ready"
        self.dist = 0.0

    def _wake(self):
        """First real action starts the smash clock or a launch try."""
        self.hint = False
        if self.mode == "launch" and self.lstate == "ready":
            self.lstate = "fly"
        elif self.mode == "smash" and self.clock <= 0:
            self.clock = SMASH_STEPS

    def _fall(self):
        man = self.man
        if man["stance"] == "limp":
            return
        man["stance"] = "limp"
        man["recover"] = 0
        self._wake()

    def _stand_up(self):
        man = self.man
        if man["ko"] or man["hp"] < GETUP_HP:
            return
        hip_x = man["pts"][HIP]["x"]
        hp, face, flash, burn = man["hp"], man["face"], man["flash"], man["burn"]
        start = man["start_x"]
        wounds = man["wounds"]
        self._reset_man(hip_x)
        self.man["wounds"] = wounds
        self.man["hp"] = hp
        self.man["face"] = face
        self.man["flash"] = flash
        self.man["burn"] = burn
        self.man["start_x"] = start
        self.man["stance"] = "stand"

    # ----- modes -----

    def _start(self, mode):
        self.mode = mode
        self.world_w = LAUNCH_WIDTH if mode == "launch" else self.width
        self.phase = "play"
        self.score = 0
        self.clock = 0
        self.tries = LAUNCH_TRIES
        self.best_try = 0.0
        self.pause = 0
        self.popup = None
        self.result = None
        self.peak_combo = 0
        self.cam = 0.0
        self.fx = []
        self.props = [] if mode != "sandbox" else self.props
        self.ball = None
        self.bullets = []
        self.stains = []
        self.hold = None
        self.tool = -1
        self.hint = True
        self.last = None
        self.acc = 0.0
        self.freeze = 0
        self._reset_man()
        self._act("arm")

    def _finish(self):
        self._bank()
        old_smash = self._n("best_smash")
        old_launch = self._n("best_launch")
        lines = []
        new_best = False
        if self.mode == "smash":
            big = f"{self.score}"
            coins = 5 + self.score // 10
            lines.append(("Score", self.score))
            if self.score > old_smash:
                self._put("best_smash", self.score)
                new_best = True
            self._credit("smash", self.score, peak=True)
            title = "Smash"
        else:
            meters = int(self.best_try)
            big = f"{meters}m"
            coins = 4 + meters // 4
            lines.append(("Best", meters))
            if meters > old_launch:
                self._put("best_launch", meters)
                new_best = True
            self._credit("launch", meters, peak=True)
            title = "Launch"
        self._credit("play")
        self._earn(coins)
        self.result = {"title": title, "big": big, "coins": coins, "best": new_best}
        self.phase = "result"
        self.pointer = None
        self._coin_burst(self.width / 2, 20)

    # ----- input -----

    def timer_delay(self):
        if not self.started:
            return None
        if self.phase == "play" or self.fx:
            return 16
        return None

    def hide_cursor(self):
        return False

    def on_blur(self):
        self.pointer = None
        self.grab = None
        self.hold = None
        self.last = None

    def on_leave(self):
        self.pointer = None

    def on_motion(self, x, y, width, height):
        if self.phase == "play":
            self.pointer = (x, y)
            self.pcam = self.cam
        return False

    def on_key(self, keyval):
        if not self.started or self.phase != "play":
            return
        if keyval in (114, 82, 32):  # r, R, space
            self._new_man()
        elif self.mode == "sandbox" and 49 <= keyval <= 57:
            self._pick_tool(keyval - 49)
        elif self.mode == "sandbox" and keyval == 48:
            self._pick_tool(9)

    def _new_man(self):
        self._bank()
        if self.mode == "launch":
            return
        self._reset_man()

    def _inside(self, x, y, rect):
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def _home_rect(self, kind):
        half = (self.width - 16 - 4) / 2
        if kind == "sandbox":
            return (6, 5, half + 2, 27)
        if kind == "smash":
            return (6 + half + 6, 5, half + 2, 27)
        if kind == "launch":
            return (6, 35, half + 2, 27)
        if kind == "missions":
            return (6 + half + 6, 35, half + 2, 27)
        return (6, 65, self.width - 12, 21)

    def _footer_rect(self, kind):
        return (6, self.height - 15, 46, 13)

    def _mission_rect(self, slot):
        return (6, 17 + slot * 24, self.width - 12, 22)

    def _shop_rect(self, row):
        return (6, 17 + row * 18, self.width - 12, 16)

    def _shop_buy_rect(self, row):
        x, y, w, h = self._shop_rect(row)
        return (x + w - 54, y + 1.5, 51, h - 3)

    def _tool_rect(self, k):
        return (2 + k * 15.2, self.height - 12.5, 14, 11)

    def _over_tools(self):
        if self.mode != "sandbox" or self.pointer is None:
            return False
        return self.pointer[1] > self.height - 14

    def _pick_tool(self, k):
        if k == TOOL_N - 1:
            self.props = []
            self.ball = None
            self.bullets = []
            self.stains = []
            self.man["wounds"] = []
            self.note = ""
            return
        if not self._n("props") >> k & 1:
            self.popup = (f"{PROPS[k][0]} is locked: Shop", 90)
            return
        self.tool = -1 if self.tool == k else k

    def on_press(self, x, y, width, height, button=1):
        if not self.started:
            return
        if self.phase == "play":
            self._play_press(x, y, button)
            return
        if button == 3:
            self.phase = "home"
            self.note = ""
            return
        if button != 1:
            return
        if self.phase == "home":
            self._home_press(x, y)
        elif self.phase == "missions":
            self._missions_press(x, y)
        elif self.phase == "shop":
            self._shop_press(x, y)
        elif self.phase == "result":
            self._start(self.mode)

    def on_button_release(self, x, y, width, height, button=1):
        if button != 1:
            return
        gain = self._throw_gain()
        vx = _clamp(self.pointer_v[0] * gain, -VMAX, VMAX)
        vy = _clamp(self.pointer_v[1] * gain, -VMAX, VMAX)
        if self.grab is not None and self.man["ice"]:
            self.man["ice_v"] = [vx, vy]
            self.grab = None
        elif self.grab is not None:
            p = self.man["pts"][self.grab]
            p["ox"] = p["x"] - vx
            p["oy"] = p["y"] - vy
            speed = hypot(vx, vy)
            self.grab = None
            if speed > 3.2 or self.man["hp"] < PASS_HP:
                self._fall()
            elif self.mode == "launch":
                self._wake()
        if self.hold is not None:
            kind, ref = self.hold
            if kind == "ball" and self.ball is not None:
                self.ball["vx"], self.ball["vy"] = vx, vy
            elif kind == "car":
                ref["vx"], ref["vy"] = vx, vy
            self.hold = None

    def _play_press(self, x, y, button):
        self.pointer = (x, y)
        self.pcam = self.cam
        if button == 3:
            self._new_man()
            return
        if button != 1:
            return
        if self.mode == "sandbox" and y > self.height - 14:
            for k in range(TOOL_N):
                if self._inside(x, y, self._tool_rect(k)):
                    self._pick_tool(k)
                    return
            return
        wx = x + self.cam
        if self.mode == "sandbox" and self.tool in (5, 11):
            self._shoot(wx, y, ice=self.tool == 11)
            return
        held = self._pick_hold(wx, y)
        best, best_d = None, 1e9
        for i, p in enumerate(self.man["pts"]):
            d = hypot(p["x"] - wx, p["y"] - y) - p["r"]
            if d < best_d:
                best, best_d = i, d
        # a prop under the cursor wins over a limb that is only close
        if held is not None and (best is None or best_d > 0.5):
            self.hold = held
            self.hold_off = (held[1]["x"] - wx, held[1]["y"] - y) if held[0] != "glass" else (0.0, 0.0)
            self.ptr_hist = []
            return
        if best is not None and best_d < 5.0:
            p = self.man["pts"][best]
            self.grab = best
            self.grab_off = (p["x"] - wx, p["y"] - y)
            self.ptr_hist = []
            self._wake()
            return
        if self.mode == "sandbox" and self.tool >= 0:
            self._place(self.tool, wx, y)

    def _pick_hold(self, wx, y):
        ball = self.ball
        if ball is not None and hypot(ball["x"] - wx, ball["y"] - y) < ball["r"] + 3:
            return ("ball", ball)
        for pr in self.props:
            if pr["kind"] == "car" and abs(wx - pr["x"]) < CAR_W / 2 + 3 and abs(y - pr["y"]) < CAR_H + 4:
                return ("car", pr)
            if pr["kind"] == "glass" and not pr.get("broken") and abs(wx - pr["x"]) < 6 and self.ground - GLASS_H - 4 < y < self.ground:
                return ("glass", pr)
        return None

    def _place(self, k, wx, wy):
        wx = _clamp(wx, 14, self.world_w - 14)
        if k == 0:
            self.ball = {"x": wx, "y": min(wy, self.ground - 8), "vx": 0.0, "vy": 0.0, "spin": 0.0, "r": 5.5}
            return
        if k in (5, 11):
            return
        if len(self.props) >= MAX_PROPS:
            self.props.pop(0)
        kind = ("ramp", "block", "spikes", "pad", "gun", "car", "glass", "water", "fire", "saw")[k - 1]
        prop = {"kind": kind, "x": wx}
        if kind == "car":
            prop.update({"y": self.ground - CAR_H, "vx": 0.0, "vy": 0.0})
        elif kind == "glass":
            prop.update({"hp": 3, "broken": False})
        self.props.append(prop)

    def _home_press(self, x, y):
        for kind in ("sandbox", "smash", "launch"):
            if self._inside(x, y, self._home_rect(kind)):
                self._start(kind)
                return
        if self._inside(x, y, self._home_rect("missions")):
            self.note = "Tap a finished mission to claim it"
            self.phase = "missions"
        elif self._inside(x, y, self._home_rect("shop")):
            self.note = "Everything is unlocked. Pick a colour"
            self.phase = "shop"

    def _missions_press(self, x, y):
        if self._inside(x, y, self._footer_rect("back")):
            self.phase = "home"
            return
        for slot in range(3):
            if self._inside(x, y, self._mission_rect(slot)):
                self._claim(slot)
                return

    def _shop_press(self, x, y):
        if self._inside(x, y, self._footer_rect("back")):
            self.phase = "home"
            return
        for row in range(4):
            if not self._inside(x, y, self._shop_rect(row)):
                continue
            buy = self._inside(x, y, self._shop_buy_rect(row))
            if row == 0:
                self._buy_level("power", POWER_PRICES, "Throw", "throws harder")
            elif row == 1:
                self._buy_level("size", SIZE_PRICES, "Gun", "shots hurt more")
            elif row == 2:
                if buy:
                    self._buy_prop()
                else:
                    self.shop_prop = self.shop_prop % (len(PROPS) - 1) + 1
                    self._prop_note()
            else:
                if buy:
                    self._buy_skin()
                else:
                    self.shop_skin = (self.shop_skin + 1) % len(SKINS)
                    self._skin_note()
            return

    def _buy_level(self, key, prices, label, effect):
        level = self._n(f"up_{key}")
        if level >= len(prices):
            self.note = f"{label} is maxed out"
            return
        price = prices[level]
        if self._n("coins") < price:
            self.note = f"{price - self._n('coins')} more coins for {label}"
            return
        self._put("coins", self._n("coins") - price)
        self._put(f"up_{key}", level + 1)
        self.note = f"{label} {level + 1}: {effect}"
        self._coin_burst(self.width * 0.5, 30)

    def _prop_note(self):
        name, price = PROPS[self.shop_prop]
        owned = self._n("props") >> self.shop_prop & 1
        self.note = f"{name} · " + ("yours" if owned else f"{price} coins")

    def _skin_note(self):
        name, _color, price = SKINS[self.shop_skin]
        owned = self._n("skins") >> self.shop_skin & 1
        self.note = f"{name} · " + ("yours" if owned else f"{price} coins")

    def _buy_prop(self):
        name, price = PROPS[self.shop_prop]
        if self._n("props") >> self.shop_prop & 1:
            self.note = f"{name} is yours: use it in Sandbox"
            return
        if self._n("coins") < price:
            self.note = f"{price - self._n('coins')} more coins for {name}"
            return
        self._put("coins", self._n("coins") - price)
        self._put("props", self._n("props") | (1 << self.shop_prop))
        self.note = f"{name} unlocked"
        self._coin_burst(self.width * 0.5, 40)

    def _buy_skin(self):
        name, _color, price = SKINS[self.shop_skin]
        if self._n("skins") >> self.shop_skin & 1:
            self._put("skin", self.shop_skin)
            self.note = f"{name} on"
            return
        if self._n("coins") < price:
            self.note = f"{price - self._n('coins')} more coins for {name}"
            return
        self._put("coins", self._n("coins") - price)
        self._put("skins", self._n("skins") | (1 << self.shop_skin))
        self._put("skin", self.shop_skin)
        self.note = f"{name} unlocked"
        self._coin_burst(self.width * 0.5, 50)

    # ----- the clock -----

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
        self.tick += 1
        self._tick_fx()
        if self.shake:
            self.shake -= 1
        if self.phase != "play":
            return
        if self.freeze > 0:
            self.freeze -= 1
            return
        self._pointer_speed()
        self._step_play()
        self._camera()
        if self.popup:
            text_, life = self.popup
            self.popup = (text_, life - 1) if life > 1 else None
        if self.tick % 90 == 0:
            self._bank()

    def _pointer_speed(self):
        if self.pointer is None:
            self.pointer_v = (0.0, 0.0)
            self.ptr_hist = []
            self._last_pointer = None
            return
        self.ptr_hist.append((self.pointer[0] + self.pcam, self.pointer[1]))
        del self.ptr_hist[:-6]
        if len(self.ptr_hist) >= 2:
            n = len(self.ptr_hist) - 1
            self.pointer_v = ((self.ptr_hist[-1][0] - self.ptr_hist[0][0]) / n,
                              (self.ptr_hist[-1][1] - self.ptr_hist[0][1]) / n)
        self._last_pointer = self.pointer

    def _camera(self):
        if self.world_w <= self.width:
            self.cam = 0.0
            return
        hip = self.man["pts"][HIP]["x"]
        target = _clamp(hip - self.width * 0.35, 0, self.world_w - self.width)
        self.cam += (target - self.cam) * 0.12

    def _step_play(self):
        man = self.man
        pts = man["pts"]
        self._hold_step()
        if man["ice"]:
            self._ice_step()
        else:
            self._integrate()
            if man["stance"] == "stand":
                self._balance()
            for _ in range(ITER):
                self._constrain()
            for _ in range(3):   # settle pass: no stretch survives into the frame that is drawn
                for i, j, length in STICKS:
                    self._pull(pts[i], pts[j], length)
            for p in pts:
                p["y"] = min(p["y"], self.ground - p["r"])
            self._plant()
        if man["slam"]:
            man["slam"] -= 1
        self._hazards()
        self._ball_step()
        self._car_step()
        self._bullet_step()
        self._glass_step()
        for p in pts:
            if p["cd"]:
                p["cd"] -= 1
        if man["face"]:
            man["face"] -= 1
        if man["flash"]:
            man["flash"] -= 1
        if self.combo_t:
            self.combo_t -= 1
            if not self.combo_t:
                self.combo = 0
        man["shock"] *= 0.9
        if man["burn"]:
            if not self._in_pool(pts[HIP]["x"], "fire"):
                man["burn"] -= 1
            if self.tick % 14 == 0:
                self._hurt(HIP, 3.0, pts[HIP]["x"], pts[HIP]["y"], "fire")
                man["shock"] += 3.0
        self._bleed_step()
        if man["stance"] == "limp" and not man["ko"] and not man["ice"] and man["hp"] >= GETUP_HP and self.grab is None:
            speed = max(hypot(p["x"] - p["ox"], p["y"] - p["oy"]) for p in pts)
            man["recover"] = man["recover"] + 1 if speed < 0.45 else 0
            if man["recover"] > 55:
                self._stand_up()
        if man["ko"] and not man["ice"]:
            man["ko_t"] += 1
            if self.mode == "smash" and man["ko_t"] > 80:
                self._reset_man()
            elif self.mode == "sandbox" and man["ko_t"] > 330:
                self._wake_up()
        elif not man["ko"] and not man["ice"] and not man["burn"] and self.mode == "sandbox" and man["hp"] < HP_MAX:
            man["hp"] = min(HP_MAX, man["hp"] + 0.03)
        self._mode_rules()

    def _mode_rules(self):
        man = self.man
        if self.mode == "smash":
            if self.clock > 0:
                self.clock -= 1
                if self.clock <= 0:
                    self._finish()
            return
        if self.mode != "launch":
            return
        hip = man["pts"][HIP]
        if self.lstate == "fly":
            self.dist = max(self.dist, (hip["x"] - man["start_x"]) / METER)
            speed = max(hypot(p["x"] - p["ox"], p["y"] - p["oy"]) for p in man["pts"])
            man["settled"] = man["settled"] + 1 if speed < 0.4 else 0
            self.fly_t += 1
            if man["settled"] > 50 or self.fly_t > 700:
                self.lstate = "done"
                self.fly_t = 0
                self.best_try = max(self.best_try, self.dist)
                self.pause = 110
                self.popup = (f"{int(self.dist)}m!", 100)
        elif self.lstate == "done":
            self.pause -= 1
            if self.pause <= 0:
                self.tries -= 1
                if self.tries <= 0:
                    self._finish()
                else:
                    self.cam = 0.0
                    self._reset_man()

    # ----- physics -----

    def _balance(self):
        """Keep a conscious man on his feet. A hard hit or low health lets him drop."""
        man = self.man
        pts = man["pts"]
        if man["ko"] or man["hp"] < PASS_HP or man["shock"] > FALL_SHOCK:
            self._fall()
            return
        hip = pts[HIP]
        strength = 0.16 + 0.2 * (man["hp"] / HP_MAX)
        if self.grab is not None:
            strength *= 0.08
        if man["burn"]:
            strength *= 0.55
        feet = (pts[FOOTL]["y"] + pts[FOOTR]["y"]) * 0.5
        if feet < self.ground - 8 and self.grab is None:
            self._fall()
            return
        target_y = self.ground - 18.0
        hip["y"] += (target_y - hip["y"]) * strength
        for i, (ox, oy) in enumerate(STAND):
            if i == self.grab or i == HIP:
                continue
            p = pts[i]
            p["x"] += (hip["x"] + ox - p["x"]) * strength
            p["y"] += (hip["y"] + oy - p["y"]) * strength
            p["ox"] = p["x"] - (p["x"] - p["ox"]) * 0.35
            p["oy"] = p["y"] - (p["y"] - p["oy"]) * 0.35
        if abs(pts[HEAD]["x"] - hip["x"]) > 11 and self.grab is None:
            self._fall()
            return
        if self.grab is None:
            for foot in (FOOTL, FOOTR):
                pts[foot]["y"] = self.ground - pts[foot]["r"]
                pts[foot]["oy"] = pts[foot]["y"]
            hip["ox"] = hip["x"] - (hip["x"] - hip["ox"]) * 0.25

    def _integrate(self):
        for i, p in enumerate(self.man["pts"]):
            if i == self.grab:
                continue
            vx = (p["x"] - p["ox"]) * DAMP
            vy = (p["y"] - p["oy"]) * DAMP + GRAVITY
            speed = hypot(vx, vy)
            if speed > VMAX:
                vx, vy = vx * VMAX / speed, vy * VMAX / speed
            p["ox"], p["oy"] = p["x"], p["y"]
            p["x"] += vx
            p["y"] += vy
            p["vx"], p["vy"] = vx, vy

    def _pull(self, a, b, length, lo=None, hi=None):
        dx = b["x"] - a["x"]
        dy = b["y"] - a["y"]
        d = hypot(dx, dy) or 1e-6
        if lo is None:
            target = length
        elif d < lo:
            target = lo
        elif d > hi:
            target = hi
        else:
            return
        diff = (d - target) / d
        wa = 0.0 if a.get("held") else 0.5
        wb = 0.0 if b.get("held") else 0.5
        total = wa + wb
        if not total:
            return
        wa, wb = wa / total, wb / total
        a["x"] += dx * diff * wa
        a["y"] += dy * diff * wa
        b["x"] -= dx * diff * wb
        b["y"] -= dy * diff * wb

    def _constrain(self):
        man = self.man
        pts = man["pts"]
        for p in pts:
            p["held"] = False
        if self.grab is not None and self.pointer is not None:
            g = pts[self.grab]
            tx = self.pointer[0] + self.pcam + self.grab_off[0]
            ty = self.pointer[1] + self.grab_off[1]
            dx, dy = tx - g["x"], ty - g["y"]
            d = hypot(dx, dy)
            if d > 14.0:
                dx, dy = dx * 14.0 / d, dy * 14.0 / d
            g["x"] += dx
            g["y"] += dy
            g["held"] = True
        for i, j, length in STICKS:
            self._pull(pts[i], pts[j], length)
        for i, j, lo, hi in RANGES:
            self._pull(pts[i], pts[j], 0.0, lo, hi)
        for a, b, c, sign in LIMITS:
            self._limit(pts[a], pts[b], pts[c], sign)
        for i, p in enumerate(pts):
            if not p["held"]:
                self._collide_world(i, p)

    def _limit(self, a, b, c, sign):
        abx, aby = b["x"] - a["x"], b["y"] - a["y"]
        bcx, bcy = c["x"] - b["x"], c["y"] - b["y"]
        if (abx * bcy - aby * bcx) * sign >= -0.5:
            return
        la = hypot(abx, aby) or 1e-6
        length = hypot(bcx, bcy)
        tx = b["x"] + abx / la * length
        ty = b["y"] + aby / la * length
        if not c.get("held"):
            c["x"] += (tx - c["x"]) * 0.7
            c["y"] += (ty - c["y"]) * 0.7

    def _floor_at(self, x):
        for pr in self.props:
            if pr["kind"] == "spikes" and abs(x - pr["x"]) <= PAD_W:
                return self.ground - SPIKE_H, "spikes"
            if pr["kind"] == "pad" and abs(x - pr["x"]) <= PAD_W:
                return self.ground - PAD_H, "pad"
        return self.ground, None

    def _collide_world(self, i, p):
        r = p["r"]
        for pr in self.props:
            kind = pr["kind"]
            if kind == "block":
                self._hit_box(i, p, pr["x"] - BLOCK_W / 2, pr["x"] + BLOCK_W / 2, self.ground - BLOCK_H)
            elif kind == "ramp":
                self._hit_ramp(i, p, pr["x"])
            elif kind == "saw":
                self._hit_saw(i, p, pr)
            elif kind == "glass" and not pr.get("broken"):
                self._hit_glass(i, p, pr)
            elif kind == "car":
                self._hit_box(i, p, pr["x"] - CAR_W / 2, pr["x"] + CAR_W / 2, pr["y"])
        level, kind = self._floor_at(p["x"])
        if p["y"] > level - r:
            vx = p["x"] - p["ox"]
            vy = p["y"] - p["oy"]
            p["y"] = level - r
            if kind == "pad" and vy > 0.6:
                p["oy"] = p["y"] + PAD_V
                p["ox"] = p["x"] - vx * 0.9
                if self.tick % 3 == 0:
                    self._spawn("ring", p["x"], level, 0, 0, 10, (0.5, 1.0, 0.6), 1.0)
            else:
                if vy > 0:
                    p["oy"] = p["y"] + vy * 0.22
                p["ox"] = p["x"] - vx * 0.55
            impact = p.get("vy", vy)
            if impact > 4.2:
                self._slam(i, (impact - 4.2) * 1.3, p["x"], level, "floor")
            elif vy > 2.0:
                self._puff(p["x"], level, 2)
            if kind == "spikes":
                self._hurt(i, 2.2, p["x"], level, "spike")
        left, right = 3 + r, self.world_w - 3 - r
        if p["x"] < left or p["x"] > right:
            vx = p["x"] - p["ox"]
            p["x"] = _clamp(p["x"], left, right)
            p["ox"] = p["x"] + vx * 0.3
            impact = abs(p.get("vx", vx))
            if impact > 3.4:
                self._slam(i, (impact - 3.4) * 1.4, p["x"], p["y"], "wall")
        if p["y"] < r + 2:
            vy = p["y"] - p["oy"]
            p["y"] = r + 2
            p["oy"] = p["y"] + vy * 0.3

    def _bounce_axis(self, i, p, axis, amount):
        """Push a point out along one axis and keep a little of its speed, bounced."""
        pos, old = ("x", "ox") if axis == "x" else ("y", "oy")
        v = p[pos] - p[old]
        p[pos] += amount
        if v * amount < 0:
            p[old] = p[pos] + v * 0.3
            if abs(v) > 3.4:
                self._hurt(i, (abs(v) - 3.4) * 1.6, p["x"], p["y"], "prop")
        other = ("y", "oy") if axis == "x" else ("x", "ox")
        p[other[1]] = p[other[0]] - (p[other[0]] - p[other[1]]) * 0.8

    def _hit_box(self, i, p, x0, x1, top):
        r = p["r"]
        if p["y"] + r <= top or p["x"] + r <= x0 or p["x"] - r >= x1:
            return
        push_left = p["x"] + r - x0
        push_right = x1 - (p["x"] - r)
        push_up = p["y"] + r - top
        low = min(push_left, push_right, push_up)
        if low == push_up:
            self._bounce_axis(i, p, "y", -push_up)
        elif low == push_left:
            self._bounce_axis(i, p, "x", -push_left)
        else:
            self._bounce_axis(i, p, "x", push_right)

    def _hit_ramp(self, i, p, x0):
        r = p["r"]
        x1 = x0 + RAMP_W
        if p["x"] < x0 or p["x"] > x1 + r:
            return
        surface = self.ground - RAMP_H * _clamp((p["x"] - x0) / RAMP_W, 0.0, 1.0)
        if p["y"] + r <= surface:
            return
        up = p["y"] + r - surface
        right = x1 + r - p["x"]
        if p["x"] <= x1 and up <= right + 1.5:
            self._bounce_axis(i, p, "y", -up)
        elif p["y"] + r > self.ground - RAMP_H:
            self._bounce_axis(i, p, "x", right)

    def _hit_glass(self, i, p, pr):
        if abs(p["x"] - pr["x"]) > p["r"] + GLASS_W:
            return
        if p["y"] < self.ground - GLASS_H - p["r"] or p["y"] > self.ground:
            return
        vx = p["x"] - p["ox"]
        side = 1 if p["x"] >= pr["x"] else -1
        p["x"] = pr["x"] + side * (p["r"] + GLASS_W)
        p["ox"] = p["x"] + vx * 0.2
        if abs(vx) > 1.6:
            self._break_glass(pr, abs(vx))

    def _break_glass(self, pr, force):
        if pr.get("broken"):
            return
        pr["hp"] = pr.get("hp", 3) - (3 if force > 2.2 else 1)
        self._impact(pr["x"], self.ground - GLASS_H * 0.5, 2)
        if pr["hp"] > 0:
            return
        pr["broken"] = True
        for _ in range(10):
            self._spawn("shard", pr["x"], self.ground - random.uniform(2, GLASS_H),
                        random.uniform(-2.2, 2.2), random.uniform(-2.4, -0.2), random.randint(22, 40),
                        (0.75, 0.9, 1.0), random.uniform(0.7, 1.3), random.uniform(-0.4, 0.4))
        self.shake = max(self.shake, 4)

    # ----- mouse holds, guns, hazards -----

    def _hold_step(self):
        if self.hold is None or self.pointer is None:
            return
        kind, ref = self.hold
        wx = self.pointer[0] + self.pcam
        wy = self.pointer[1]
        wx += self.hold_off[0]
        wy += self.hold_off[1]
        if kind == "ball" and self.ball is not None:
            ball = self.ball
            r = ball["r"]
            nx = _clamp(wx, 3 + r, self.world_w - 3 - r)
            ny = _clamp(wy, r + 2, self.ground - r)
            ball["vx"] = nx - ball["x"]
            ball["vy"] = ny - ball["y"]
            ball["x"], ball["y"] = nx, ny
        elif kind == "car":
            ref["vx"] = wx - ref["x"]
            ref["x"] = _clamp(wx, CAR_W / 2 + 3, self.world_w - CAR_W / 2 - 3)
            ref["y"] = self.ground - CAR_H
        elif kind == "glass" and not ref.get("broken"):
            ref["x"] = _clamp(wx, 8, self.world_w - 8)

    def _shoot(self, wx, wy, ice=False):
        man = self.man
        hip = man["pts"][HIP]
        dx, dy = hip["x"] - wx, hip["y"] - wy
        dist = hypot(dx, dy) or 1.0
        self.bullets.append({
            "x": wx, "y": wy, "vx": dx / dist * BULLET_V, "vy": dy / dist * BULLET_V, "life": 40, "ice": ice,
        })
        self._spawn("spark", wx, wy, 0, 0, 6, (0.7, 0.9, 1.0) if ice else (1, 0.9, 0.4))
        self._wake()

    def _bullet_step(self):
        alive = []
        for b in self.bullets:
            b["life"] -= 1
            b["x"] += b["vx"]
            b["y"] += b["vy"]
            hit = False
            for i, p in enumerate(self.man["pts"]):
                if hypot(p["x"] - b["x"], p["y"] - b["y"]) < p["r"] + 1.4:
                    if b.get("ice"):
                        self._freeze()
                        hit = True
                        break
                    dmg = self._gun_damage()
                    p["ox"] -= b["vx"] * 0.55
                    p["oy"] -= b["vy"] * 0.55
                    self._hurt(i, dmg, p["x"], p["y"], "gun")
                    self._fall()
                    hit = True
                    break
            if not hit:
                for pr in self.props:
                    if b.get("ice"):
                        break
                    if pr["kind"] == "glass" and not pr.get("broken") and abs(b["x"] - pr["x"]) < 3 and b["y"] > self.ground - GLASS_H:
                        self._break_glass(pr, 6)
                        hit = True
                        break
                    if pr["kind"] == "car" and abs(b["x"] - pr["x"]) < CAR_W / 2 and abs(b["y"] - (pr["y"] + CAR_H / 2)) < CAR_H:
                        pr["vx"] += 1.4 if b["vx"] > 0 else -1.4
                        self._impact(b["x"], b["y"], 2)
                        hit = True
                        break
            if not hit and b["life"] > 0 and 0 < b["x"] < self.world_w and 0 < b["y"] < self.ground:
                alive.append(b)
        self.bullets = alive

    def _in_pool(self, x, kind):
        for pr in self.props:
            if pr["kind"] == kind and abs(x - pr["x"]) <= (POOL_W if kind == "water" else FIRE_W):
                return pr
        return None

    def _hazards(self):
        man = self.man
        wet = False
        surface = self.ground - WATER_D
        for i, p in enumerate(man["pts"]):
            if self._in_pool(p["x"], "water") and p["y"] > surface:
                wet = True
                p["oy"] += 0.2
                p["ox"] = p["x"] - (p["x"] - p["ox"]) * 0.88
                p["oy"] = p["y"] - (p["y"] - p["oy"]) * 0.9
                if self.tick % 9 == 0 and hypot(p["x"] - p["ox"], p["y"] - p["oy"]) > 0.8:
                    self._spawn("splash", p["x"], surface, random.uniform(-0.6, 0.6), random.uniform(-1.6, -0.5), 12, (0.45, 0.75, 1.0))
            if self._in_pool(p["x"], "fire") and p["y"] > self.ground - 12:
                if man["ice"]:
                    self._thaw()
                else:
                    man["burn"] = max(man["burn"], 70)
                if self.tick % 6 == 0:
                    self._spawn("flame", p["x"], p["y"], random.uniform(-0.3, 0.3), random.uniform(-1.4, -0.4), 10, (1.0, 0.55, 0.15))
        if wet and man["burn"]:
            man["burn"] = 0
            self._spawn("smoke", man["pts"][HEAD]["x"], man["pts"][HEAD]["y"], 0, -0.4, 16, (0.8, 0.85, 0.9))
        head = man["pts"][HEAD]
        under = self._in_pool(head["x"], "water") and head["y"] > surface + 1.0 and not man["ice"]
        if under:
            man["air"] = max(0, man["air"] - 1)
            if self.tick % 14 == 0:
                self._spawn("splash", head["x"] + random.uniform(-2, 2), head["y"] - 3, 0, -0.7, 20, (0.8, 0.92, 1.0))
            if man["air"] <= 0 and self.tick % 24 == 0:
                self._hurt(HEAD, 4.0, head["x"], head["y"], "water")
                man["stance"] = "limp"
        elif man["air"] < 100:
            man["air"] = min(100, man["air"] + 4)

    def _car_step(self):
        for pr in self.props:
            if pr["kind"] != "car":
                continue
            if self.hold and self.hold[0] == "car" and self.hold[1] is pr:
                continue
            pr["vy"] = pr.get("vy", 0.0) + GRAVITY
            pr["x"] += pr.get("vx", 0.0)
            pr["y"] += pr["vy"]
            pr["vx"] *= 0.96
            if pr["y"] > self.ground - CAR_H:
                pr["y"] = self.ground - CAR_H
                pr["vy"] = 0.0
            pr["x"] = _clamp(pr["x"], CAR_W / 2 + 3, self.world_w - CAR_W / 2 - 3)
            speed = abs(pr["vx"])
            if speed < 1.2:
                continue
            for i, p in enumerate(self.man["pts"]):
                if abs(p["x"] - pr["x"]) < CAR_W / 2 + p["r"] and pr["y"] - p["r"] < p["y"] < pr["y"] + CAR_H + p["r"]:
                    p["ox"] -= pr["vx"] * 0.8
                    self._hurt(i, min(18.0, speed * 2.2), p["x"], p["y"], "car")
                    self._fall()
                    pr["vx"] *= 0.4
                    break

    def _glass_step(self):
        ball = self.ball
        for pr in self.props:
            if pr["kind"] != "glass" or pr.get("broken"):
                continue
            if ball is not None and abs(ball["x"] - pr["x"]) < ball["r"] + 2 and ball["y"] > self.ground - GLASS_H:
                if abs(ball["vx"]) > 1.4:
                    self._break_glass(pr, abs(ball["vx"]))
                    ball["vx"] *= -0.3
            for other in self.props:
                if other["kind"] == "car" and abs(other["x"] - pr["x"]) < CAR_W / 2 + 2 and abs(other.get("vx", 0)) > 1.5:
                    self._break_glass(pr, abs(other["vx"]))

    # ----- the ball -----

    def _ball_step(self):
        ball = self.ball
        if ball is None:
            return
        r = ball["r"]
        if self.hold is not None and self.hold[0] == "ball":
            ball["spin"] += ball["vx"] * 0.15
            return
        ball["vy"] += GRAVITY * 0.9
        ball["x"] += ball["vx"]
        ball["y"] += ball["vy"]
        ball["vx"] *= 0.998
        ball["spin"] += ball["vx"] * 0.15
        speed = hypot(ball["vx"], ball["vy"])
        if speed > VMAX + 3:
            ball["vx"] *= (VMAX + 3) / speed
            ball["vy"] *= (VMAX + 3) / speed
        if ball["y"] > self.ground - r:
            ball["y"] = self.ground - r
            if ball["vy"] > 0.8:
                if ball["vy"] > 2.5:
                    self._puff(ball["x"], self.ground, 2)
                ball["vy"] = -ball["vy"] * 0.74
            else:
                ball["vy"] = 0.0
            ball["vx"] *= 0.985
        if ball["x"] < 3 + r:
            ball["x"], ball["vx"] = 3 + r, abs(ball["vx"]) * 0.7
        elif ball["x"] > self.world_w - 3 - r:
            ball["x"], ball["vx"] = self.world_w - 3 - r, -abs(ball["vx"]) * 0.7
        for i, p in enumerate(self.man["pts"]):
            dx = ball["x"] - p["x"]
            dy = ball["y"] - p["y"]
            reach = r + p["r"]
            d2 = dx * dx + dy * dy
            if d2 >= reach * reach:
                continue
            d = d2 ** 0.5 or 0.01
            nx, ny = dx / d, dy / d
            over = reach - d
            ball["x"] += nx * over * 0.65
            ball["y"] += ny * over * 0.65
            p["x"] -= nx * over * 0.35
            p["y"] -= ny * over * 0.35
            pvx, pvy = p["x"] - p["ox"], p["y"] - p["oy"]
            rel = (ball["vx"] - pvx) * nx + (ball["vy"] - pvy) * ny
            if rel < 0:
                j = -1.6 * rel
                ball["vx"] += nx * j * 0.7
                ball["vy"] += ny * j * 0.7
                p["ox"] += nx * j * 0.3
                p["oy"] += ny * j * 0.3
                if j > 3:
                    self._hurt(i, (j - 3) * 1.4, p["x"], p["y"], "ball")

    # ----- hurt -----

    # ----- blood, waking, ice -----

    def _stain(self, x, size):
        self.stains.append([x, size])
        del self.stains[:-90]

    def _bleed_spray(self, index, x, y, amount):
        man = self.man
        for _ in range(min(9, int(amount / 2.5) + 1)):
            self._spawn("blood", x, y, random.uniform(-1, 1) * (1.0 + amount / 12), -random.uniform(0.3, 2.4),
                        random.randint(40, 70), BLOOD, random.uniform(0.7, 1.3))
        if amount >= 4.0 and len(man["wounds"]) < 10:
            man["wounds"].append([index, min(2.2, 0.8 + amount / 14)])

    def _bleed_step(self):
        man = self.man
        if not man["wounds"] or man["ice"]:
            return
        if self.tick % 16 == 0 and man["hp"] < 90:
            index, size = random.choice(man["wounds"])
            p = man["pts"][index]
            self._spawn("blood", p["x"], p["y"], random.uniform(-0.2, 0.2), 0.0, 60, BLOOD, 0.8)
            if man["hp"] > 6:
                man["hp"] -= 0.12

    def _wake_up(self):
        man = self.man
        man["ko"] = False
        man["ko_t"] = 0
        man["hp"] = 28.0
        man["recover"] = 0
        man["air"] = 100
        self.popup = ("He wakes up...", 100)
        for k in range(3):
            self._spawn("ring", man["pts"][HEAD]["x"], man["pts"][HEAD]["y"], 0, 0, 12 + k * 3, (1, 1, 1), 0.8)

    def _freeze(self):
        man = self.man
        if man["ice"]:
            man["ice"] = max(man["ice"], 60 * 6)
            return
        pts = man["pts"]
        hip = pts[HIP]
        man["ice"] = 60 * 7
        man["ice_off"] = [(p["x"] - hip["x"], p["y"] - hip["y"]) for p in pts]
        man["ice_v"] = [_clamp(hip["x"] - hip["ox"], -6, 6) * 0.6, _clamp(hip["y"] - hip["oy"], -6, 6) * 0.6]
        man["burn"] = 0
        man["stance"] = "limp"
        man["recover"] = 0
        self._wake()
        for _ in range(10):
            self._spawn("shard", hip["x"], hip["y"] - 8, random.uniform(-1.6, 1.6), random.uniform(-1.8, 0.2), 26,
                        (0.8, 0.95, 1.0), random.uniform(0.6, 1.0), random.uniform(-0.3, 0.3))
        self.popup = ("Frozen!", 70)

    def _thaw(self, steam=True):
        man = self.man
        if not man["ice"]:
            return
        man["ice"] = 0
        vx, vy = man["ice_v"]
        for p in man["pts"]:
            p["ox"] = p["x"] - vx
            p["oy"] = p["y"] - vy
        if steam:
            for _ in range(6):
                hip = man["pts"][HIP]
                self._spawn("splash", hip["x"] + random.uniform(-4, 4), hip["y"] + random.uniform(-10, 8), 0, 0.2, 16, (0.6, 0.85, 1.0))

    def _shatter(self, x, y):
        man = self.man
        pts = man["pts"]
        self._thaw(False)
        for p in pts:
            p["ox"] = p["x"] - random.uniform(-2.6, 2.6)
            p["oy"] = p["y"] - random.uniform(-3.0, 0.5)
        for _ in range(22):
            self._spawn("shard", x + random.uniform(-6, 6), y + random.uniform(-10, 8), random.uniform(-2.8, 2.8),
                        random.uniform(-3.2, 0.2), random.randint(26, 46), (0.8, 0.95, 1.0), random.uniform(0.8, 1.5), random.uniform(-0.5, 0.5))
        self.shake = 8
        self.freeze = 3
        self.popup = ("SHATTERED!", 70)
        self._hurt(HEAD, 22.0, pts[HEAD]["x"], pts[HEAD]["y"], "shatter")
        self._hurt(HIP, 22.0, pts[HIP]["x"], pts[HIP]["y"], "shatter")
        man["flash"] = 0

    def _ice_step(self):
        """A frozen man is one rigid block: it falls, slides, and breaks if it lands too hard."""
        man = self.man
        pts = man["pts"]
        off = man["ice_off"]
        hip = pts[HIP]
        vx, vy = man["ice_v"]
        if self.grab is not None and self.pointer is not None:
            gx, gy = off[self.grab]
            tx = self.pointer[0] + self.pcam + self.grab_off[0] - gx
            ty = self.pointer[1] + self.grab_off[1] - gy
            vx = _clamp((tx - hip["x"]) * 0.35, -12, 12)
            vy = _clamp((ty - hip["y"]) * 0.35, -12, 12)
        else:
            vy += GRAVITY
        hip["x"] += vx
        hip["y"] += vy
        low = max(hip["y"] + oy + pts[i]["r"] for i, (ox, oy) in enumerate(off))
        left = min(hip["x"] + ox - pts[i]["r"] for i, (ox, oy) in enumerate(off))
        right = max(hip["x"] + ox + pts[i]["r"] for i, (ox, oy) in enumerate(off))
        if low > self.ground:
            hip["y"] -= low - self.ground
            if vy > 5.2:
                man["ice_v"] = [vx, vy]
                self._shatter(hip["x"], self.ground - 4)
                return
            vy = -vy * 0.18 if vy > 1.0 else 0.0
            vx *= 0.86
            if vy < -0.2:
                self._puff(hip["x"], self.ground, 2)
        if left < 3:
            hip["x"] += 3 - left
            if abs(vx) > 5.2:
                man["ice_v"] = [vx, vy]
                self._shatter(hip["x"], hip["y"])
                return
            vx = abs(vx) * 0.3
        elif right > self.world_w - 3:
            hip["x"] -= right - (self.world_w - 3)
            if abs(vx) > 5.2:
                man["ice_v"] = [vx, vy]
                self._shatter(hip["x"], hip["y"])
                return
            vx = -abs(vx) * 0.3
        man["ice_v"] = [vx, vy]
        for i, p in enumerate(pts):
            p["x"] = hip["x"] + off[i][0]
            p["y"] = hip["y"] + off[i][1]
            p["ox"], p["oy"] = p["x"], p["y"]
        if self._in_pool(hip["x"], "fire"):
            self._thaw()
            return
        man["ice"] -= 1
        if man["ice"] <= 0:
            self._thaw()
        elif self.tick % 20 == 0:
            self._spawn("spark", hip["x"] + random.uniform(-5, 5), hip["y"] + random.uniform(-14, 10), 0, 0, 8, (0.8, 0.95, 1.0))

    def _hit_saw(self, i, p, pr):
        cx, cy = pr["x"], self.ground
        dx, dy = p["x"] - cx, p["y"] - cy
        reach = SAW_R + p["r"]
        d2 = dx * dx + dy * dy
        if d2 >= reach * reach or p["y"] > cy:
            return
        d = d2 ** 0.5 or 0.01
        p["x"] += dx / d * (reach - d)
        p["y"] += dy / d * (reach - d)
        p["oy"] = p["y"] + 1.0
        p["ox"] = p["x"] - dx / d * 1.2
        self._hurt(i, 5.5, p["x"], p["y"], "saw")
        if self.tick % 3 == 0:
            self._spawn("spark", p["x"], p["y"], random.uniform(-1.5, 1.5), random.uniform(-1.8, -0.3), 8, (1, 0.9, 0.6))

    def _slam(self, index, amount, x, y, kind):
        """One body slam per moment, so a landing is one hit and not twelve."""
        man = self.man
        if man["slam"]:
            return
        man["slam"] = 8
        self._hurt(index, amount, x, y, kind)

    def _plant(self):
        man = self.man
        if man["stance"] != "stand" or self.grab is not None:
            if man["stance"] == "stand":
                man["anchor"] = man["pts"][HIP]["x"]
            return
        hip = man["pts"][HIP]
        dx = man["anchor"] - hip["x"]
        if abs(dx) < 0.01:
            return
        for p in man["pts"]:
            p["x"] += dx
            p["ox"] += dx

    def _hurt(self, index, amount, x, y, kind):
        man = self.man
        p = man["pts"][index]
        if man["ice"]:
            if kind in ("gun", "car", "saw", "ball", "spike", "shatter_all") and amount >= 3.0:
                self._shatter(x, y)
            return
        if amount < 0.6 or p["cd"] > 0:
            return
        p["cd"] = 6
        amount = min(amount, 22.0)
        self.dmg_acc += amount
        was_ko = man["ko"]
        man["hp"] = max(0.0, man["hp"] - amount)
        man["face"] = 26
        man["flash"] = 8
        man["shock"] = man.get("shock", 0.0) + amount
        if kind not in ("fire", "water", "shatter") and amount >= 2.5:
            self._bleed_spray(index, x, y, amount)
        self.hint = False
        if man["stance"] == "stand" and (amount >= 6.0 or man["shock"] > FALL_SHOCK or man["hp"] < PASS_HP):
            self._fall()
        if amount >= 1.5:
            self.combo += 1
            self.combo_t = 55
            self.peak_combo = max(self.peak_combo, self.combo)
            if self.combo >= 3:
                self._credit("combo", self.combo, peak=True)
        mult = 1 + min(4, self.combo // 3)
        gained = int(round(amount * mult * (0.3 if was_ko else 1.0)))
        if self.mode == "smash" and gained:
            self.score += gained
        self._impact(x, y, amount / 3 + 1)
        if amount > 8:
            self._spawn("text", x, y - 4, random.uniform(-0.25, 0.25), -0.5, 28, (1, 0.95, 0.6), 1.0)
            self.fx[-1]["label"] = random.choice(SHOUTS) if amount < 30 else "CRUNCH!"
        if amount > 14:
            self.freeze = 2
        if amount > 20:
            self.shake = 6
        if man["hp"] <= 0 and not was_ko:
            self._knock_out(x, y)

    def _knock_out(self, x, y):
        man = self.man
        man["ko"] = True
        man["stance"] = "limp"
        man["ko_t"] = 0
        self._put("kos", self._n("kos") + 1)
        self._credit("ko")
        if self.mode == "smash":
            self.score += 50
        self.shake = 10
        self.freeze = 4
        self._spawn("text", x, y - 8, 0, -0.4, 60, (1, 0.45, 0.35), 1.6)
        self.fx[-1]["label"] = "K.O.!"
        for _ in range(12):
            self._spawn("star", x, y, random.uniform(-2.5, 2.5), random.uniform(-3, -0.5), random.randint(30, 50), GOLD, random.uniform(0.8, 1.3), random.uniform(-0.3, 0.3))
        self._bank()

    # ----- effects -----

    def _spawn(self, kind, x, y, vx, vy, life, color, size=1.0, vr=0.0):
        if len(self.fx) >= 240:
            return
        self.fx.append({
            "kind": kind, "x": x, "y": y, "vx": vx, "vy": vy, "life": life, "max": life,
            "color": color, "size": size, "rot": random.uniform(0, 6.3), "vr": vr, "label": "",
        })

    def _puff(self, x, y, count):
        for _ in range(count):
            self._spawn("dust", x + random.uniform(-3, 3), y - 1, random.uniform(-0.5, 0.5), random.uniform(-0.4, 0.0), random.randint(9, 14), (0.85, 0.88, 0.95), 1.3)

    def _impact(self, x, y, strength):
        if strength < 1.2:
            return
        for _ in range(2 + int(min(5, strength))):
            angle = random.uniform(0, 2 * pi)
            speed = random.uniform(0.7, 2.2)
            self._spawn("spark", x, y, cos(angle) * speed, sin(angle) * speed, random.randint(7, 13), (1, 0.95, 0.7))
        self._spawn("ring", x, y, 0, 0, 9, (1, 1, 1), 1.0)

    def _tick_fx(self):
        alive = []
        for p in self.fx:
            p["life"] -= 1
            if p["life"] <= 0:
                continue
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            kind = p["kind"]
            if kind in ("star", "coin"):
                p["vy"] += 0.09
                p["vx"] *= 0.985
                p["rot"] += p["vr"]
            elif kind == "spark":
                p["vx"] *= 0.9
                p["vy"] *= 0.9
            elif kind == "blood":
                p["vy"] += 0.14
                if p["y"] >= self.ground:
                    self._stain(p["x"], 0.8 + p["size"] * 0.9)
                    continue
            elif kind in ("shard", "splash"):
                p["vy"] += 0.12
                p["rot"] += p["vr"]
            elif kind in ("flame", "smoke"):
                p["vy"] -= 0.02
            alive.append(p)
        self.fx = alive

    # ----- menus -----

    def hud(self):
        if not self.started:
            return ""
        if self.phase == "home":
            return f"{self._n('coins')}c"
        if self.phase in ("missions", "shop"):
            return f"{self._n('coins')}c"
        if self.phase == "result":
            return self.result["big"] if self.result else ""
        if self.mode == "smash":
            if self.clock <= 0:
                return "Grab him"
            return f"{self.score} · {max(0, ceil(self.clock * DT))}s"
        if self.mode == "launch":
            return f"{int(self.dist)}m · {self.tries}/{LAUNCH_TRIES}" if self.lstate != "ready" else f"Try {LAUNCH_TRIES - self.tries + 1}/{LAUNCH_TRIES}"
        return f"HP {int(self.man['hp'])}"

    def menu_line(self):
        best = self._n("best_smash")
        return f"Best {best}" if best else f"{self._n('coins')}c"

    # ----- drawing -----

    def _chip(self, cr, right, y, amount, size=8.5):
        label = str(amount)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(size)
        wide = cr.text_extents(label).x_advance
        text(cr, label, right - wide - 1, y, wide + 2, 12, size, GOLD, weight="bold", align="right")
        _coin(cr, right - wide - 7, y + 6, 4.1)

    def _draw_room(self, cr, width, height, cam=0.0):
        gy = self.ground
        sky = cairo.LinearGradient(0, 0, 0, gy)
        sky.add_color_stop_rgb(0, *WALL_TOP)
        sky.add_color_stop_rgb(1, *WALL_BOT)
        cr.rectangle(0, 0, width, gy)
        cr.set_source(sky)
        cr.fill()
        # panels and lights on the back wall, sliding a little slower than the floor
        cr.set_source_rgba(1, 1, 1, 0.045)
        offset = -(cam * 0.6) % 50
        k = -50 + offset
        while k < width + 50:
            cr.rectangle(k, 8, 46, gy - 20)
            k += 50
        cr.fill()
        cr.set_source_rgba(1, 0.95, 0.7, 0.16)
        k = 25 - (cam * 0.6) % 100
        while k < width + 50:
            cr.rectangle(k - 9, 3, 18, 2.2)
            k += 100
        cr.fill()
        cr.set_source_rgb(*FLOOR)
        cr.rectangle(0, gy, width, height - gy)
        cr.fill()
        cr.set_source_rgb(*FLOOR_EDGE)
        cr.rectangle(0, gy, width, 1.2)
        cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.22)
        k = -(cam % 20)
        while k < width:
            cr.rectangle(k, gy + 1.2, 1, height - gy)
            k += 20
        cr.fill()
        if self.mode == "launch":
            self._draw_markers(cr, width, cam)

    def _draw_markers(self, cr, width, cam):
        start = self.man["start_x"] if self.man else 36.0
        first = int(cam // 100)
        for k in range(first, first + width // 100 + 3):
            x = start + k * 100
            if x < cam - 10 or x > cam + width + 10 or k < 0:
                continue
            sx = x - cam
            cr.set_source_rgba(1, 0.85, 0.3, 0.85)
            cr.rectangle(sx - 0.6, self.ground - 9, 1.2, 9)
            cr.fill()
            text(cr, f"{int(k * 100 / METER)}m", sx - 14, self.ground + 1.5, 28, 9, 6.5, (1, 0.9, 0.5, 0.9))

    def _draw_prop(self, cr, pr):
        gy = self.ground
        x = pr["x"]
        kind = pr["kind"]
        if kind == "block":
            cr.rectangle(x - BLOCK_W / 2, gy - BLOCK_H, BLOCK_W, BLOCK_H)
            cr.set_source_rgb(0.5, 0.55, 0.68)
            cr.fill()
            cr.rectangle(x - BLOCK_W / 2, gy - BLOCK_H, BLOCK_W, 2)
            cr.set_source_rgb(0.7, 0.75, 0.88)
            cr.fill()
        elif kind == "ramp":
            cr.move_to(x, gy)
            cr.line_to(x + RAMP_W, gy - RAMP_H)
            cr.line_to(x + RAMP_W, gy)
            cr.close_path()
            cr.set_source_rgb(0.62, 0.45, 0.28)
            cr.fill()
            cr.move_to(x, gy)
            cr.line_to(x + RAMP_W, gy - RAMP_H)
            cr.set_source_rgb(0.85, 0.7, 0.45)
            cr.set_line_width(1.2)
            cr.stroke()
        elif kind == "spikes":
            cr.set_source_rgb(0.82, 0.84, 0.9)
            for k in range(3):
                sx = x - PAD_W + k * 6
                cr.move_to(sx, gy)
                cr.line_to(sx + 3, gy - SPIKE_H)
                cr.line_to(sx + 6, gy)
            cr.fill()
        elif kind == "pad":
            fill_round(cr, x - PAD_W, gy - PAD_H, PAD_W * 2, PAD_H, 1.2, (0.3, 0.85, 0.5))
            cr.set_source_rgba(1, 1, 1, 0.6)
            cr.rectangle(x - PAD_W + 1, gy - PAD_H, PAD_W * 2 - 2, 0.8)
            cr.fill()
        elif kind == "car":
            y = pr.get("y", gy - CAR_H)
            fill_round(cr, x - CAR_W / 2, y + 2, CAR_W, CAR_H - 2, 2, (0.85, 0.22, 0.2))
            fill_round(cr, x - 7, y - 1, 14, 5, 1.5, (0.55, 0.78, 0.95))
            for wx in (x - 8, x + 8):
                cr.new_path()
                cr.arc(wx, gy - 1.2, 2.4, 0, 2 * pi)
                cr.set_source_rgb(0.08, 0.08, 0.1)
                cr.fill()
        elif kind == "glass":
            if pr.get("broken"):
                cr.set_source_rgba(0.7, 0.85, 1, 0.35)
                cr.rectangle(x - 5, gy - 1.5, 10, 1.5)
                cr.fill()
            else:
                cr.rectangle(x - GLASS_W / 2, gy - GLASS_H, GLASS_W, GLASS_H)
                cr.set_source_rgba(0.65, 0.85, 1.0, 0.45)
                cr.fill()
                cr.set_source_rgba(1, 1, 1, 0.7)
                cr.set_line_width(0.7)
                cr.move_to(x - 0.4, gy - GLASS_H + 2)
                cr.line_to(x - 0.4, gy - 3)
                cr.stroke()
        elif kind == "water":
            cr.rectangle(x - POOL_W, gy - WATER_D, POOL_W * 2, WATER_D)
            cr.set_source_rgba(0.2, 0.5, 0.9, 0.5)
            cr.fill()
            cr.set_source_rgba(0.7, 0.9, 1, 0.55)
            wave = sin(self.tick * 0.15) * 0.8
            cr.rectangle(x - POOL_W, gy - WATER_D + wave, POOL_W * 2, 1.2)
            cr.fill()
        elif kind == "saw":
            cr.save()
            cr.rectangle(x - 12, gy - 12, 24, 12)
            cr.clip()
            cr.translate(x, gy)
            cr.rotate(self.tick * 0.55)
            cr.new_path()
            for k in range(16):
                ang = k * pi / 8
                rad = SAW_R + (1.6 if k % 2 == 0 else 0.0)
                cr.line_to(cos(ang) * rad, sin(ang) * rad)
            cr.close_path()
            cr.set_source_rgb(0.78, 0.8, 0.86)
            cr.fill()
            cr.new_path()
            cr.arc(0, 0, 2.0, 0, 2 * pi)
            cr.set_source_rgb(0.3, 0.32, 0.4)
            cr.fill()
            cr.restore()
        elif kind == "fire":
            for k in range(4):
                fx = x - 6 + k * 4
                h = 7 + sin(self.tick * 0.3 + k) * 2.5
                cr.move_to(fx - 2, gy)
                cr.line_to(fx, gy - h)
                cr.line_to(fx + 2, gy)
                cr.set_source_rgba(1.0, 0.45 + 0.1 * k, 0.1, 0.85)
                cr.fill()

    def _draw_ball(self, cr):
        ball = self.ball
        if ball is None:
            return
        x, y, r = ball["x"], ball["y"], ball["r"]
        cr.save()
        cr.translate(x, y)
        cr.rotate(ball["spin"])
        cr.new_path()
        cr.arc(0, 0, r + 0.6, 0, 2 * pi)
        cr.set_source_rgb(0.1, 0.1, 0.14)
        cr.fill()
        for k, color in enumerate(((1, 0.35, 0.3), (1, 0.85, 0.3), (0.3, 0.7, 1), (0.95, 0.95, 1))):
            cr.new_path()
            cr.move_to(0, 0)
            cr.arc(0, 0, r, k * pi / 2, (k + 1) * pi / 2)
            cr.close_path()
            cr.set_source_rgb(*color)
            cr.fill()
        cr.restore()

    def _draw_man(self, cr):
        man = self.man
        pts = man["pts"]
        base = self._skin_color()
        flash = man["flash"] / 8
        col = _mix(base, (1.0, 0.2, 0.15), min(1.0, flash * 0.8)) if flash else base
        if man["ko"]:
            col = _mix(col, (0.55, 0.55, 0.6), 0.45)
        elif man["burn"]:
            col = _mix(col, (1.0, 0.45, 0.1), 0.35)
        if man["ice"]:
            col = _mix(col, (0.55, 0.85, 1.0), 0.75)
        back = _mix(col, (0.0, 0.0, 0.0), 0.28)
        # shadow
        hip = pts[HIP]
        cr.save()
        cr.translate(hip["x"], self.ground + 0.8)
        cr.scale(1.0, 0.22)
        cr.new_path()
        cr.arc(0, 0, 9, 0, 2 * pi)
        cr.set_source_rgba(0, 0, 0, 0.3 * (1 if hip["y"] > self.ground - 30 else 0.4))
        cr.fill()
        cr.restore()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        def limb(chain, width, color):
            cr.new_path()
            cr.move_to(pts[chain[0]]["x"], pts[chain[0]]["y"])
            for k in chain[1:]:
                cr.line_to(pts[k]["x"], pts[k]["y"])
            cr.set_line_width(width + 1.8)
            cr.set_source_rgb(0.04, 0.05, 0.08)
            cr.stroke_preserve()
            cr.set_line_width(width)
            cr.set_source_rgb(*color)
            cr.stroke()

        limb((NECK, ELBL, HANDL), 2.0, back)
        limb((HIP, KNEEL, FOOTL), 2.2, back)
        limb((HEAD, NECK, WAIST, HIP), 2.8, col)
        limb((NECK, ELBR, HANDR), 2.0, col)
        limb((HIP, KNEER, FOOTR), 2.2, col)
        for index, size in man["wounds"]:
            wp = pts[index]
            cr.new_path()
            cr.arc(wp["x"], wp["y"], size, 0, 2 * pi)
            cr.set_source_rgb(*BLOOD)
            cr.fill()
            cr.new_path()
            cr.arc(wp["x"] - size * 0.25, wp["y"] - size * 0.25, size * 0.35, 0, 2 * pi)
            cr.set_source_rgba(1, 0.5, 0.5, 0.5)
            cr.fill()
        self._draw_face(cr, man, col)
        if man["ice"]:
            hip = pts[HIP]
            xs = [q["x"] for q in pts]
            ys = [q["y"] for q in pts]
            fill_round(cr, min(xs) - 3, min(ys) - 4, max(xs) - min(xs) + 6, max(ys) - min(ys) + 8, 3, (0.7, 0.92, 1.0, 0.28))
            cr.set_source_rgba(1, 1, 1, 0.55)
            cr.set_line_width(0.7)
            cr.move_to(min(xs) - 1, min(ys) + 2)
            cr.line_to(min(xs) + 3, min(ys) - 2)
            cr.stroke()

    def _draw_face(self, cr, man, col):
        pts = man["pts"]
        head, neck = pts[HEAD], pts[NECK]
        ux, uy = head["x"] - neck["x"], head["y"] - neck["y"]
        size = hypot(ux, uy) or 1.0
        ux, uy = ux / size, uy / size
        rx, ry = -uy, ux  # the way he is facing
        hx, hy = head["x"], head["y"]
        r = RADII[HEAD]
        cr.new_path()
        cr.arc(hx, hy, r + 0.9, 0, 2 * pi)
        cr.set_source_rgb(0.04, 0.05, 0.08)
        cr.fill()
        cr.new_path()
        cr.arc(hx, hy, r, 0, 2 * pi)
        cr.set_source_rgb(*_mix(col, (1, 1, 1), 0.2))
        cr.fill()

        def spot(forward, up):
            return hx + rx * forward + ux * up, hy + ry * forward + uy * up

        ink = (0.06, 0.07, 0.1)
        cr.set_source_rgb(*ink)
        cr.set_line_width(0.9)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        hurt = man["face"] > 0
        dizzy = man["hp"] < 30 and not man["ko"]
        for fwd in (1.0, 3.3):
            ex, ey = spot(fwd, 0.7)
            if man["ko"]:
                for sx, sy in ((-0.9, -0.9), (0.9, 0.9)):
                    cr.move_to(ex + sx, ey + sy)
                    cr.line_to(ex - sx, ey - sy)
                cr.stroke()
                cr.move_to(ex - 0.9, ey + 0.9)
                cr.line_to(ex + 0.9, ey - 0.9)
                cr.stroke()
            elif hurt:
                ax, ay = spot(fwd - 0.5, 1.5)
                bx, by = spot(fwd + 0.5, 0.7)
                cx_, cy_ = spot(fwd - 0.5, -0.1)
                cr.move_to(ax, ay)
                cr.line_to(bx, by)
                cr.line_to(cx_, cy_)
                cr.stroke()
            elif dizzy:
                cr.new_path()
                cr.arc(ex, ey, 1.05, 0, 2 * pi)
                cr.stroke()
                cr.new_path()
                cr.arc(ex, ey, 0.35, 0, 2 * pi)
                cr.fill()
            else:
                cr.new_path()
                cr.arc(ex, ey, 0.75, 0, 2 * pi)
                cr.fill()
        mx, my = spot(2.2, -1.9)
        if man["ko"] or hurt:
            cr.new_path()
            cr.arc(mx, my, 0.9 if hurt else 0.6, 0, 2 * pi)
            cr.fill()
        elif dizzy:
            ax, ay = spot(0.7, -1.9)
            bx, by = spot(3.7, -1.5)
            cr.move_to(ax, ay)
            cr.line_to(bx, by)
            cr.stroke()
        else:
            ax, ay = spot(0.9, -1.4)
            bx, by = spot(2.2, -2.2)
            cx_, cy_ = spot(3.5, -1.4)
            cr.move_to(ax, ay)
            cr.line_to(bx, by)
            cr.line_to(cx_, cy_)
            cr.stroke()
        if man["ko"]:
            for k in range(3):
                ang = self.tick * 0.12 + k * 2 * pi / 3
                _star(cr, hx + cos(ang) * 7.5, hy - 7 + sin(ang) * 2.2, 2.2, 0.9, ang)
                cr.set_source_rgb(*GOLD)
                cr.fill()

    def _draw_shots(self, cr):
        for b in self.bullets:
            cr.set_source_rgb(*((0.6, 0.9, 1.0) if b.get("ice") else (1.0, 0.9, 0.35)))
            cr.set_line_width(1.3)
            cr.move_to(b["x"], b["y"])
            cr.line_to(b["x"] - b["vx"] * 0.6, b["y"] - b["vy"] * 0.6)
            cr.stroke()
        if self.grab is not None and self.pointer is not None:
            cr.new_path()
            cr.arc(self.pointer[0] + self.pcam, self.pointer[1], 3.2, 0, 2 * pi)
            cr.set_source_rgba(1, 1, 1, 0.85)
            cr.set_line_width(1.0)
            cr.stroke()

    def _draw_fx(self, cr, cam=0.0):
        for p in self.fx:
            fade = min(1.0, p["life"] / 12)
            r, g, b = p["color"]
            x = p["x"] - cam if p["kind"] != "coin" else p["x"]
            y = p["y"]
            kind = p["kind"]
            if kind == "spark":
                cr.rectangle(x - 0.6, y - 0.6, 1.3, 1.3)
                cr.set_source_rgba(r, g, b, fade)
                cr.fill()
            elif kind == "dust":
                grow = 1 - p["life"] / p["max"]
                cr.new_path()
                cr.arc(x, y, p["size"] * (1 + grow * 1.8), 0, 2 * pi)
                cr.set_source_rgba(r, g, b, 0.32 * (1 - grow))
                cr.fill()
            elif kind == "ring":
                grow = 1 - p["life"] / p["max"]
                cr.new_path()
                cr.arc(x, y, p["size"] * (1.5 + grow * 7), 0, 2 * pi)
                cr.set_source_rgba(r, g, b, 0.85 * (1 - grow))
                cr.set_line_width(1.1)
                cr.stroke()
            elif kind == "star":
                _star(cr, x, y, 2.6 * p["size"], 1.1 * p["size"], p["rot"])
                cr.set_source_rgba(r, g, b, fade)
                cr.fill()
            elif kind == "coin":
                cr.push_group()
                _coin(cr, x, y, 2.2 * p["size"])
                cr.pop_group_to_source()
                cr.paint_with_alpha(fade)
            elif kind == "text":
                self._shout(cr, p["label"], x, y, 7.5 * p["size"], p["color"], fade)
            elif kind == "shard":
                cr.save()
                cr.translate(x, y)
                cr.rotate(p["rot"])
                cr.move_to(0, -2 * p["size"])
                cr.line_to(1.4 * p["size"], 1.6 * p["size"])
                cr.line_to(-1.4 * p["size"], 1.2 * p["size"])
                cr.close_path()
                cr.set_source_rgba(r, g, b, fade)
                cr.fill()
                cr.restore()
            elif kind == "blood":
                cr.new_path()
                cr.arc(x, y, 0.75 * p["size"], 0, 2 * pi)
                cr.set_source_rgba(r, g, b, 0.95)
                cr.fill()
            elif kind in ("splash", "flame", "smoke"):
                cr.new_path()
                cr.arc(x, y, p["size"] * (1.2 if kind != "flame" else 1.6), 0, 2 * pi)
                cr.set_source_rgba(r, g, b, 0.55 * fade)
                cr.fill()

    def _shout(self, cr, label, cx, cy, size, fill, alpha=1.0):
        cr.save()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(size)
        ext = cr.text_extents(label)
        cr.translate(cx, cy)
        cr.move_to(-ext.x_advance / 2, -ext.y_bearing - ext.height / 2)
        cr.text_path(label)
        cr.set_source_rgba(0.04, 0.04, 0.08, 0.9 * alpha)
        cr.set_line_width(2.4)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
        cr.set_source_rgba(*fill, alpha)
        cr.fill()
        cr.restore()

    def _draw_tools(self, cr):
        for k in range(TOOL_N):
            x, y, w, h = self._tool_rect(k)
            owned = True
            on = k == self.tool
            fill_round(cr, x, y, w, h, 3, (0.96, 0.79, 0.27, 0.95) if on else (0, 0, 0, 0.35))
            cx, cy = x + w / 2, y + h / 2
            ink = DARK_INK if on else ((1, 1, 1, 0.9) if owned else (1, 1, 1, 0.28))
            cr.set_source_rgba(*ink) if len(ink) == 4 else cr.set_source_rgb(*ink)
            cr.set_line_width(1.1)
            if k == 0:
                cr.new_path()
                cr.arc(cx, cy, 3.4, 0, 2 * pi)
                cr.stroke()
            elif k == 1:
                cr.move_to(cx - 4, cy + 3)
                cr.line_to(cx + 4, cy - 2)
                cr.line_to(cx + 4, cy + 3)
                cr.close_path()
                cr.fill()
            elif k == 2:
                cr.rectangle(cx - 2.2, cy - 3.5, 4.4, 7)
                cr.fill()
            elif k == 3:
                for s in range(3):
                    cr.move_to(cx - 4 + s * 2.7, cy + 3)
                    cr.line_to(cx - 2.65 + s * 2.7, cy - 3)
                    cr.line_to(cx - 1.3 + s * 2.7, cy + 3)
                cr.fill()
            elif k == 4:
                cr.rectangle(cx - 4, cy + 1.2, 8, 2)
                cr.fill()
                cr.move_to(cx, cy - 3)
                cr.line_to(cx - 2, cy)
                cr.line_to(cx + 2, cy)
                cr.close_path()
                cr.fill()
            elif k == 5:
                cr.rectangle(cx - 4, cy - 1, 7, 2.2)
                cr.fill()
                cr.rectangle(cx + 1, cy + 1, 2, 3)
                cr.fill()
            elif k == 6:
                cr.rectangle(cx - 5, cy - 1, 10, 3.5)
                cr.fill()
                cr.rectangle(cx - 2.5, cy - 3.2, 5, 2.4)
                cr.fill()
            elif k == 7:
                cr.rectangle(cx - 1.4, cy - 4, 2.8, 8)
                cr.stroke()
            elif k == 8:
                cr.rectangle(cx - 4.5, cy - 1, 9, 3.5)
                cr.fill()
            elif k == 9:
                cr.move_to(cx - 3, cy + 3)
                cr.line_to(cx, cy - 3.5)
                cr.line_to(cx + 3, cy + 3)
                cr.close_path()
                cr.fill()
            elif k == 10:
                cr.new_path()
                for t in range(12):
                    ang = t * pi / 6
                    rad = 4.2 if t % 2 == 0 else 2.8
                    cr.line_to(cx + cos(ang) * rad, cy + sin(ang) * rad)
                cr.close_path()
                cr.fill()
            elif k == 11:
                for t in range(3):
                    ang = t * pi / 3
                    cr.move_to(cx - cos(ang) * 4, cy - sin(ang) * 4)
                    cr.line_to(cx + cos(ang) * 4, cy + sin(ang) * 4)
                cr.stroke()
            else:
                cr.move_to(cx - 3, cy - 3)
                cr.line_to(cx + 3, cy + 3)
                cr.move_to(cx + 3, cy - 3)
                cr.line_to(cx - 3, cy + 3)
                cr.stroke()

    def _draw_play(self, cr, width, height):
        shift_x = shift_y = 0.0
        if self.shake:
            shift_x = random.uniform(-1.4, 1.4) * min(1.0, self.shake / 6)
            shift_y = random.uniform(-1.0, 1.0) * min(1.0, self.shake / 6)
        cr.save()
        cr.translate(shift_x, shift_y)
        self._draw_room(cr, width, height, self.cam)
        cr.save()
        cr.translate(-self.cam, 0)
        for sx, size in self.stains:
            cr.new_path()
            cr.save()
            cr.translate(sx, self.ground + 1.6)
            cr.scale(size * 1.8, 0.8)
            cr.arc(0, 0, 1.0, 0, 2 * pi)
            cr.restore()
            cr.set_source_rgba(*BLOOD, 0.8)
            cr.fill()
        for pr in self.props:
            self._draw_prop(cr, pr)
        self._draw_ball(cr)
        self._draw_man(cr)
        self._draw_shots(cr)
        cr.restore()
        self._draw_fx(cr, self.cam)
        cr.restore()
        man = self.man
        # health
        fill_round(cr, 4, 4, 54, 5, 2.5, (0, 0, 0, 0.5))
        frac = man["hp"] / HP_MAX
        if frac > 0:
            fill_round(cr, 4.5, 4.5, max(2.5, 53 * frac), 4, 2, _mix((0.95, 0.25, 0.2), (0.4, 0.95, 0.4), frac))
        if self.mode == "smash" and self.clock > 0:
            text(cr, f"{self.score}", width / 2 - 30, 2, 60, 13, 11, GOLD, weight="bold")
            text(cr, f"{max(0, ceil(self.clock * DT))}s", width - 34, 2, 30, 10, 8, INK, weight="bold", align="right")
        elif self.mode == "launch":
            text(cr, f"{int(self.dist)}m", width / 2 - 30, 2, 60, 13, 11, GOLD, weight="bold")
            text(cr, f"Try {LAUNCH_TRIES - self.tries + 1}/{LAUNCH_TRIES}", width - 50, 2, 46, 10, 7.5, MUTED, align="right")
        if self.combo >= 2:
            mult = 1 + min(4, self.combo // 3)
            self._shout(cr, f"{self.combo} HITS" + (f"  x{mult}" if mult > 1 else ""), width / 2, 24, 7.5, GOLD)
        if self.mode == "sandbox":
            self._draw_tools(cr)
        if self.hint and man["stance"] == "stand":
            self._shout(cr, {"sandbox": "Grab him and throw", "smash": "Grab him to start", "launch": "Grab and throw him far"}[self.mode], width / 2, 30, 7.5, INK)
        if man["ko"] and self.mode == "sandbox":
            text(cr, "Right click: new man", 0, height - 26, width, 10, 7, MUTED)
        elif man["stance"] == "stand" and self.mode == "sandbox" and self.tool in (5, 11):
            text(cr, "Click to shoot" if self.tool == 5 else "Click to freeze him", 0, 16, width, 10, 7, MUTED)
        if man["air"] < 100 and not man["ko"]:
            fill_round(cr, 4, 11, 54, 3, 1.5, (0, 0, 0, 0.5))
            fill_round(cr, 4.4, 11.4, max(1.5, 53 * man["air"] / 100), 2.2, 1.1, (0.45, 0.8, 1.0))
        if self.popup:
            self._shout(cr, self.popup[0], width / 2, height / 2 - 8, 13 if "m!" in self.popup[0] else 8, GOLD)

    def _draw_home(self, cr, width, height):
        self._draw_room(cr, width, height)
        scrim(cr, width, height)
        missions = self._missions()
        done = sum(1 for m in missions if m["claimed"])
        ready = self._claimable()
        best_launch = self._n("best_launch")
        tiles = (
            ("sandbox", "Sandbox", "Free play"),
            ("smash", "Smash", f"30s · best {self._n('best_smash')}" if self._n("best_smash") else "30 seconds of pain"),
            ("launch", "Launch", f"Best {best_launch}m" if best_launch else "How far can he fly"),
            ("missions", "Missions", "Claim your coins!" if ready else f"{done}/3 done today"),
        )
        for kind, title, sub in tiles:
            x, y, w, h = self._home_rect(kind)
            fill_round(cr, x, y, w, h, 6, CARD)
            if kind == "missions" and ready:
                fill_round(cr, x, y, w, h, 6, (0.95, 0.78, 0.28, 0.22))
            text(cr, title, x + 7, y + 2, w - 22, 13, 9.5, INK, weight="bold", align="left")
            text(cr, sub, x + 7, y + 15, w - 12, 10, 7, GOLD if (kind == "missions" and ready) else MUTED, align="left")
            if kind == "missions" and ready:
                cr.new_path()
                cr.arc(x + w - 8, y + 8, 3.4, 0, 2 * pi)
                cr.set_source_rgb(1.0, 0.36, 0.3)
                cr.fill()
        x, y, w, h = self._home_rect("shop")
        fill_round(cr, x, y, w, h, 6, CARD)
        text(cr, "Shop", x + 7, y + 1, 40, h - 2, 9.5, INK, weight="bold", align="left")
        text(cr, f"All unlocked · {SKINS[min(self._n('skin'), len(SKINS) - 1)][0]} man", x + 44, y + 1, w - 50, h - 2, 7, MUTED, align="right")
        self._chip(cr, 58, height - 14, self._n("coins"))
        text(cr, f"KOs {self._n('kos')}", width - 70, height - 14, 62, 12, 8, MUTED, align="right")
        self._draw_fx(cr)

    def _draw_footer(self, cr, width, height):
        bx, by, bw, bh = self._footer_rect("back")
        fill_round(cr, bx, by, bw, bh, 4, CARD)
        text(cr, "Back", bx, by, bw, bh, 8, INK)
        if self.note:
            text(cr, self.note, bx + bw + 6, by, width - bw - 18, bh, 7.5, MUTED, align="left")

    def _draw_missions(self, cr, width, height):
        self._draw_room(cr, width, height)
        scrim(cr, width, height)
        text(cr, "Missions", 8, 1, 90, 15, 10.5, INK, weight="bold", align="left")
        self._chip(cr, width - 8, 2, self._n("coins"))
        for slot, mission in enumerate(self._missions()):
            x, y, w, h = self._mission_rect(slot)
            complete = mission["progress"] >= mission["target"]
            fill_round(cr, x, y, w, h, 5, CARD)
            if complete and not mission["claimed"]:
                fill_round(cr, x, y, w, h, 5, (0.95, 0.78, 0.28, 0.25))
            text(cr, mission["text"], x + 7, y + 1.5, w - 70, 11, 8, INK, align="left")
            bar_w = w - 78
            fill_round(cr, x + 7, y + h - 7.5, bar_w, 3.6, 1.8, (1, 1, 1, 0.16))
            fill_round(cr, x + 7, y + h - 7.5, max(0.0, bar_w * mission["progress"] / mission["target"]), 3.6, 1.8,
                       GOLD if not mission["claimed"] else (0.5, 0.8, 0.5))
            text(cr, f"{mission['progress']}/{mission['target']}", x + 7 + bar_w + 3, y + h - 11, 26, 10, 6.5, MUTED, align="left")
            bx, by, bw, bh = x + w - 46, y + 3, 41, h - 6
            if mission["claimed"]:
                fill_round(cr, bx, by, bw, bh, 4, (1, 1, 1, 0.1))
                text(cr, "Done", bx, by, bw, bh, 7.5, MUTED)
            elif complete:
                fill_round(cr, bx, by, bw, bh, 4, (0.96, 0.79, 0.27, 0.96))
                text(cr, f"Claim {mission['prize']}", bx, by, bw, bh, 7.5, DARK_INK, weight="bold")
            else:
                fill_round(cr, bx, by, bw, bh, 4, (1, 1, 1, 0.08))
                _coin(cr, bx + 9, by + bh / 2, 3.4)
                text(cr, str(mission["prize"]), bx + 14, by, bw - 16, bh, 8, GOLD, weight="bold", align="left")
        self._draw_footer(cr, width, height)
        self._draw_fx(cr)

    def _buy_button(self, cr, rect, price):
        x, y, w, h = rect
        if price is None:
            fill_round(cr, x, y, w, h, 4, (1, 1, 1, 0.08))
            text(cr, "MAX", x, y, w, h, 7.5, MUTED, weight="bold")
            return
        ok = self._n("coins") >= price
        fill_round(cr, x, y, w, h, 4, (0.96, 0.79, 0.27, 0.96) if ok else (1, 1, 1, 0.1))
        _coin(cr, x + 9, y + h / 2, 3.5)
        text(cr, str(price), x + 14, y, w - 16, h, 8, DARK_INK if ok else MUTED, weight="bold", align="left")

    def _draw_shop(self, cr, width, height):
        self._draw_room(cr, width, height)
        scrim(cr, width, height)
        text(cr, "Shop", 8, 1, 60, 15, 10.5, INK, weight="bold", align="left")
        self._chip(cr, width - 8, 2, self._n("coins"))
        for row, (label, key, prices) in enumerate((("Throw", "power", POWER_PRICES), ("Gun", "size", SIZE_PRICES))):
            x, y, w, h = self._shop_rect(row)
            fill_round(cr, x, y, w, h, 5, CARD)
            text(cr, label, x + 7, y, 46, h, 8.5, INK, weight="bold", align="left")
            level = self._n(f"up_{key}")
            for k in range(len(prices)):
                fill_round(cr, x + 54 + k * 8, y + h / 2 - 3, 6, 6, 1.6, GOLD if k < level else (1, 1, 1, 0.18))
            self._buy_button(cr, self._shop_buy_rect(row), prices[level] if level < len(prices) else None)
        x, y, w, h = self._shop_rect(2)
        fill_round(cr, x, y, w, h, 5, CARD)
        text(cr, "Prop", x + 7, y, 46, h, 8.5, INK, weight="bold", align="left")
        name, price = PROPS[self.shop_prop]
        text(cr, name, x + 54, y, 60, h, 8, INK, align="left")
        rect = self._shop_buy_rect(2)
        if self._n("props") >> self.shop_prop & 1:
            fill_round(cr, *rect, 4, (1, 1, 1, 0.08))
            text(cr, "Owned", *rect, 7.5, MUTED)
        else:
            self._buy_button(cr, rect, price)
        x, y, w, h = self._shop_rect(3)
        fill_round(cr, x, y, w, h, 5, CARD)
        text(cr, "Man", x + 7, y, 46, h, 8.5, INK, weight="bold", align="left")
        sname, scolor, sprice = SKINS[self.shop_skin]
        cr.new_path()
        cr.arc(x + 60, y + h / 2, 4.4, 0, 2 * pi)
        cr.set_source_rgb(*rgb(scolor))
        cr.fill()
        text(cr, sname, x + 70, y, 52, h, 8, INK, align="left")
        rect = self._shop_buy_rect(3)
        if self.shop_skin == self._n("skin"):
            fill_round(cr, *rect, 4, (1, 1, 1, 0.08))
            text(cr, "On", *rect, 7.5, MUTED)
        elif self._n("skins") >> self.shop_skin & 1:
            fill_round(cr, *rect, 4, (0.96, 0.79, 0.27, 0.96))
            text(cr, "Use", *rect, 8, DARK_INK, weight="bold")
        else:
            self._buy_button(cr, rect, sprice)
        self._draw_footer(cr, width, height)
        self._draw_fx(cr)

    def _draw_result(self, cr, width, height):
        self._draw_room(cr, width, height)
        scrim(cr, width, height)
        res = self.result
        text(cr, res["title"], 8, 6, width - 16, 14, 10, MUTED)
        text(cr, res["big"], 8, 20, width - 16, 28, 24, GOLD, weight="bold")
        if res["best"]:
            self._shout(cr, "NEW BEST!", width / 2, 56, 9, INK)
        label = f"+{res['coins']}"
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11)
        wide = cr.text_extents(label).x_advance
        left = (width - wide - 14) / 2
        _coin(cr, left + 5, 74, 5)
        text(cr, label, left + 13, 66, wide + 4, 16, 11, GOLD, weight="bold", align="left")
        text(cr, "Tap to go again · right click for home", 4, height - 15, width - 8, 12, 7, MUTED)
        self._draw_fx(cr)

    def draw(self, cr, width, height):
        if not self.started:
            cr.set_source_rgb(*WALL_TOP)
            cr.rectangle(0, 0, width, height)
            cr.fill()
            return
        if self.phase == "home":
            self._draw_home(cr, width, height)
        elif self.phase == "missions":
            self._draw_missions(cr, width, height)
        elif self.phase == "shop":
            self._draw_shop(cr, width, height)
        elif self.phase == "result":
            self._draw_result(cr, width, height)
        else:
            self._draw_play(cr, width, height)


def self_check():
    import cairo
    game = RagdollGame({"coins": 500})
    game.begin()
    game.ensure(200, 104)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 104)
    for phase in ("home", "missions", "shop"):
        game.phase = phase
        game.draw(cairo.Context(surface), 200, 104)
    game.phase = "home"
    for mode in ("sandbox", "smash", "launch"):
        game._start(mode)
        assert game.man["stance"] == "stand"
        for _ in range(60):
            game._step()
        assert game.man["stance"] == "stand" and game.man["hp"] == HP_MAX
        gy = game.ground
        hip = game.man["pts"][HIP]
        game.on_press(hip["x"], hip["y"], 200, 104, 1)
        for k in range(10):
            game.pointer = (hip["x"] + k * 4, hip["y"] - k)
            game.on_motion(game.pointer[0], game.pointer[1], 200, 104)
            game._step()
        game.on_button_release(0, 0, 200, 104, 1)
        for _ in range(300):
            game._step()
        game.draw(cairo.Context(surface), 200, 104)
        for i, j, length in STICKS:
            a, b = game.man["pts"][i], game.man["pts"][j]
            assert abs(hypot(a["x"] - b["x"], a["y"] - b["y"]) - length) < length * 0.3
        game.phase = "home"
    game._start("smash")
    game.score = 90
    game._finish()
    assert game.phase == "result" and game._n("coins") > 500
    game.draw(cairo.Context(surface), 200, 104)
    assert game.hud() is not None and game.menu_line()
    print("ragdoll ok")


if __name__ == "__main__":
    self_check()
