"""Shared game hooks. Drawing and input stay in each game."""


class Game:
    game_id = ""
    title = ""
    accent = (0.7, 0.7, 0.75)

    def __init__(self, record):
        self.record = record
        self.dirty = False
        self.started = False
        self._input_action = "keep"

    def begin(self):
        self.started = False
        self._input_action = "keep"

    def ensure(self, width, height):
        return False

    def on_key(self, keyval):
        pass

    def on_press(self, x, y, width, height):
        pass

    def after_input(self):
        action = self._input_action
        self._input_action = "keep"
        return action

    def on_timeout(self):
        pass

    def on_blur(self):
        pass

    def timer_delay(self):
        return None

    def draw(self, cr, width, height):
        pass

    def hud(self):
        return ""

    def menu_line(self):
        return ""

    def _act(self, action):
        self._input_action = action

    def _mark(self):
        self.dirty = True
