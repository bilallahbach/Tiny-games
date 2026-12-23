"""Muted mini-games in a fixed 320x200 window."""

import io
import os
import subprocess
import sys

os.environ.setdefault("GDK_BACKEND", "x11")

DESK_LABEL = os.environ.get("DESK_LABEL", "").strip()
DESK_ID = os.environ.get("DESK_ID", "").strip()

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from games import GAMES
from games.paint import fill_round, rgb, scrim, text
from save import SAVE_PATH, Store

WIDTH = 200
HEIGHT = 120
MARGIN = 8

CSS = b"""
window {
  background-color: #121214;
  box-shadow: inset 0 0 0 1px #3a3a44;
}
#topbar {
  background-color: #1b1b20;
  box-shadow: inset 0 -1px 0 #2c2c34;
}
button {
  background: transparent;
  background-image: none;
  border: none;
  box-shadow: none;
  color: #e6e6ee;
  padding: 0;
  margin: 0;
  min-height: 0;
  min-width: 0;
  font-size: 12px;
  border-radius: 4px;
}
button:hover {
  background: #2e2e36;
}
button:disabled {
  color: #4a4a52;
}
#close:hover {
  background: #8f2d38;
  color: white;
}
#title {
  color: #f2f2f6;
  font-size: 9px;
  font-weight: 700;
}
#hud {
  color: #b7b7c2;
  font-size: 8px;
}
"""

MENU_ROW = 20
MENU_GAP = 3
MENU_PAD = 3
MENU_BG = rgb("#121214")
MENU_CARD = rgb("#1c1c22")
MENU_HOT = rgb("#26262e")
MENU_INK = rgb("#f4f4f6")
MENU_MUTED = rgb("#b7b7c2")


class TinyGames(Gtk.Window):
    def __init__(self):
        super().__init__(title=DESK_LABEL or "TinyGames")
        self._silence()
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_position(Gtk.WindowPosition.NONE)
        self.set_default_size(WIDTH, HEIGHT)
        self.set_size_request(WIDTH, HEIGHT)
        self.set_can_focus(True)
        self._lock_size()

        self.store = Store()
        self.games = [cls(self.store.section(cls.game_id)) for cls in GAMES]
        self.mode = "menu"
        self.current = None
        last = int(self.store.section("app").get("last", 0))
        self.menu_index = last if 0 <= last < len(self.games) else 0
        self.menu_scroll = 0.0
        self._reveal_pending = True
        self._paused = False
        self._seen_active = False
        self._timer = None
        self._fix_tries = 0
        self._reported = False
        self._painting = False
        self._seen_size = (0, 0)
        self._want_x = None
        self._want_y = None
        self._cursor_hidden = None

        self._build_ui()
        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key)
        self.connect("key-release-event", self._on_release)
        self.connect("map-event", self._on_map)
        self.connect("notify::is-active", self._on_active)

    def _on_active(self, *_args):
        if self.is_active():
            self._seen_active = True
            if self._paused:
                self._paused = False
                if self.mode == "play" and self.current is not None:
                    self._schedule()
                self._paint()
            return
        if not self._seen_active or self.mode != "play" or self.current is None:
            return
        running = self._timer is not None
        self._cancel_timer()
        blur = getattr(self.current, "on_blur", None)
        if callable(blur):
            blur()
        if running:
            self._paused = True
        self._paint()

    def _silence(self):
        settings = Gtk.Settings.get_default()
        if settings is None:
            return
        settings.set_property("gtk-error-bell", False)
        settings.set_property("gtk-enable-event-sounds", False)
        settings.set_property("gtk-enable-input-feedback-sounds", False)

    def _lock_size(self):
        geometry = Gdk.Geometry()
        geometry.min_width = WIDTH
        geometry.min_height = HEIGHT
        geometry.max_width = WIDTH
        geometry.max_height = HEIGHT
        self.set_geometry_hints(
            self,
            geometry,
            Gdk.WindowHints.MIN_SIZE | Gdk.WindowHints.MAX_SIZE,
        )

    def _build_ui(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_USER,
        )

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.header = Gtk.EventBox()
        self.header.set_name("topbar")
        self.header.set_size_request(WIDTH, 16)
        self.header.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.header.connect("button-press-event", self._on_drag)
        self.header.connect("realize", self._grip_cursor)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.back = Gtk.Button.new_with_label("‹")
        self.back.set_relief(Gtk.ReliefStyle.NONE)
        self.back.set_can_focus(False)
        self.back.set_size_request(16, 14)
        self.back.set_sensitive(False)
        self.back.connect("clicked", self._on_back)

        center = Gtk.EventBox()
        center.set_hexpand(True)
        center.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        center.connect("button-press-event", self._on_drag)
        center.connect("realize", self._grip_cursor)
        labels = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.title_label = Gtk.Label(label=DESK_LABEL or "Games")
        self.title_label.set_name("title")
        self.title_label.set_halign(Gtk.Align.START)
        self.hud = Gtk.Label(label="")
        self.hud.set_name("hud")
        self.hud.set_hexpand(True)
        self.hud.set_xalign(1)
        labels.pack_start(self.title_label, False, False, 0)
        labels.pack_start(self.hud, True, True, 0)
        center.add(labels)

        close = Gtk.Button.new_with_label("×")
        close.set_name("close")
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_can_focus(False)
        close.set_size_request(16, 14)
        close.connect("clicked", lambda *_args: self._quit())

        bar.pack_start(self.back, False, False, 0)
        bar.pack_start(center, True, True, 4)
        bar.pack_end(close, False, False, 0)
        self.header.add(bar)

        self.canvas = Gtk.EventBox()
        self.canvas.set_hexpand(True)
        self.canvas.set_vexpand(True)
        self.canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.BUTTON_MOTION_MASK
            | Gdk.EventMask.SCROLL_MASK
            | Gdk.EventMask.SMOOTH_SCROLL_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.image = Gtk.Image()
        self.image.set_halign(Gtk.Align.START)
        self.image.set_valign(Gtk.Align.START)
        self.canvas.add(self.image)
        self.canvas.connect("button-press-event", self._on_press)
        self.canvas.connect("button-release-event", self._on_button_release)
        self.canvas.connect("motion-notify-event", self._on_motion)
        self.canvas.connect("leave-notify-event", self._on_leave)
        self.canvas.connect("realize", self._sync_cursor)
        self.canvas.connect("scroll-event", self._on_scroll)
        self.canvas.connect("size-allocate", self._on_canvas_size)

        root.pack_start(self.header, False, False, 0)
        root.pack_start(self.canvas, True, True, 0)
        self.add(root)

    def _grip_cursor(self, widget):
        window = widget.get_window()
        if window is None:
            return
        display = widget.get_display()
        cursor = Gdk.Cursor.new_from_name(display, "grab")
        if cursor is None:
            cursor = Gdk.Cursor.new_for_display(display, Gdk.CursorType.FLEUR)
        if cursor is not None:
            window.set_cursor(cursor)

    def _on_drag(self, _widget, event):
        if event.button != 1:
            return False
        self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return True

    def _workarea(self):
        display = Gdk.Display.get_default()
        if display is None or display.get_n_monitors() < 1:
            return None
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor is None:
            return None
        return monitor.get_workarea()

    def _place(self):
        area = self._workarea()
        if area is None:
            return
        self._want_x = area.x + area.width - WIDTH - MARGIN
        self._want_y = area.y + area.height - HEIGHT - MARGIN
        self.move(self._want_x, self._want_y)
        gdk_window = self.get_window()
        if gdk_window is not None:
            gdk_window.move(self._want_x, self._want_y)
            self._nudge_wm(gdk_window)

    def _nudge_wm(self, gdk_window):
        if self._want_x is None:
            return
        try:
            gi.require_version("GdkX11", "3.0")
            from gi.repository import GdkX11

            xid = GdkX11.X11Window.get_xid(gdk_window)
        except (ValueError, ImportError, AttributeError):
            return
        subprocess.run(
            [
                "wmctrl",
                "-ir",
                hex(xid),
                "-e",
                f"0,{self._want_x},{self._want_y},{WIDTH},{HEIGHT}",
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _origin(self):
        gdk_window = self.get_window()
        if gdk_window is None:
            return self.get_position()
        origin = gdk_window.get_origin()
        if len(origin) == 3:
            return origin[1], origin[2]
        return origin[0], origin[1]

    def _on_map(self, *_args):
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self._place()
        self.grab_focus()
        GLib.timeout_add(250, self._enforce_and_report)
        return False

    def _enforce_and_report(self):
        alloc = self.get_allocation()
        self._place()
        x, y = self._origin()
        size_ok = alloc.width == WIDTH and alloc.height == HEIGHT
        place_ok = True
        if self._want_x is not None:
            place_ok = abs(x - self._want_x) <= 8 and abs(y - self._want_y) <= 8
        if not (size_ok and place_ok) and self._fix_tries < 8:
            self._fix_tries += 1
            if not size_ok:
                self.resize(WIDTH, HEIGHT)
            GLib.timeout_add(70, self._enforce_and_report)
            return False
        if self._reported:
            return False
        self._reported = True
        line = f"TinyGames {alloc.width}x{alloc.height} at {x},{y}"
        if not size_ok:
            line += f" wanted {WIDTH}x{HEIGHT}"
        if self._want_x is not None and not place_ok:
            line += f" wanted {self._want_x},{self._want_y}"
        print(line, flush=True)
        return False

    def _menu_limit(self, height):
        count = len(self.games)
        content = MENU_PAD * 2 + count * MENU_ROW + max(0, count - 1) * MENU_GAP
        return max(0, content - height)

    def _clamp_menu_scroll(self, height):
        self.menu_scroll = max(0.0, min(float(self.menu_scroll), float(self._menu_limit(height))))

    def _reveal_menu_index(self, height):
        stride = MENU_ROW + MENU_GAP
        top = MENU_PAD + self.menu_index * stride
        bottom = top + MENU_ROW
        if top - self.menu_scroll < MENU_PAD:
            self.menu_scroll = top - MENU_PAD
        elif bottom - self.menu_scroll > height - MENU_PAD:
            self.menu_scroll = bottom - (height - MENU_PAD)
        self._clamp_menu_scroll(height)

    def _menu_rects(self, width, height):
        stride = MENU_ROW + MENU_GAP
        return [
            (MENU_PAD, MENU_PAD + index * stride - self.menu_scroll, width - MENU_PAD * 2, MENU_ROW)
            for index in range(len(self.games))
        ]

    def _hit_menu(self, x, y, width, height):
        if y < 0 or y > height:
            return None
        for index, (rx, ry, rw, rh) in enumerate(self._menu_rects(width, height)):
            if ry + rh < 0 or ry > height:
                continue
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return index
        return None

    def _on_canvas_size(self, _widget, rect):
        size = (rect.width, rect.height)
        if size[0] < 2 or size[1] < 2 or size == self._seen_size:
            return
        self._seen_size = size
        self._paint()

    def _paint(self):
        if self._painting:
            return False
        width = self.canvas.get_allocated_width()
        height = self.canvas.get_allocated_height()
        if width < 2 or height < 2:
            return False
        self._painting = True
        try:
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            cr = cairo.Context(surface)
            if self.mode == "menu" or self.current is None:
                self._draw_menu(cr, width, height)
            else:
                if self.current.ensure(width, height):
                    GLib.idle_add(self._schedule)
                self.current.draw(cr, width, height)
                if self._paused:
                    scrim(cr, width, height)
                    text(cr, "Paused", 0, height / 2 - 10, width, 20, 12, MENU_INK, weight="bold")
            surface.flush()
            blob = io.BytesIO()
            surface.write_to_png(blob)
            loader = GdkPixbuf.PixbufLoader.new_with_type("png")
            try:
                loader.write(blob.getvalue())
                loader.close()
                self.image.set_from_pixbuf(loader.get_pixbuf())
            except GLib.Error:
                loader.close()
        finally:
            self._painting = False
        return False

    def _draw_menu(self, cr, width, height):
        if self._reveal_pending:
            self._reveal_pending = False
            self._reveal_menu_index(height)
        self._clamp_menu_scroll(height)
        cr.set_source_rgb(*MENU_BG)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        cr.save()
        cr.rectangle(0, 0, width, height)
        cr.clip()
        for index, (game, rect) in enumerate(zip(self.games, self._menu_rects(width, height))):
            x, y, w, h = rect
            if y + h < 0 or y > height:
                continue
            fill_round(cr, x, y, w, h, 6, MENU_HOT if index == self.menu_index else MENU_CARD)
            fill_round(cr, x, y + 5, 4, max(4, h - 10), 2, game.accent)
            text(cr, game.title, x + 8, y, w * 0.52, h, 10, MENU_INK, weight="bold", align="left")
            text(cr, game.menu_line(), x + w * 0.46, y, w * 0.52, h, 8, MENU_MUTED, align="right")
        cr.restore()

    def _on_motion(self, _widget, event):
        width = self.canvas.get_allocated_width()
        height = self.canvas.get_allocated_height()
        if self.mode == "play" and self.current is not None:
            motion = getattr(self.current, "on_motion", None)
            if motion is not None and motion(event.x, event.y, width, height):
                self._paint()
            return False
        if self.mode != "menu":
            return False
        index = self._hit_menu(event.x, event.y, width, height)
        if index is not None and index != self.menu_index:
            self.menu_index = index
            self._paint()
        return False

    def _on_leave(self, *_args):
        if self.mode != "play" or self.current is None:
            return False
        leave = getattr(self.current, "on_leave", None)
        if leave is None:
            return False
        leave()
        self._after_input()
        return False

    def _sync_cursor(self, *_args):
        window = self.canvas.get_window()
        if window is None:
            return False
        hidden = False
        if self.mode == "play" and self.current is not None:
            hide = getattr(self.current, "hide_cursor", None)
            hidden = bool(hide()) if callable(hide) else False
        if hidden == self._cursor_hidden:
            return False
        self._cursor_hidden = hidden
        if not hidden:
            window.set_cursor(None)
            return False
        cursor = Gdk.Cursor.new_for_display(window.get_display(), Gdk.CursorType.BLANK_CURSOR)
        window.set_cursor(cursor)
        return False

    def _on_scroll(self, _widget, event):
        if self.mode == "play" and self.current is not None:
            handler = getattr(self.current, "on_scroll", None)
            if handler is not None:
                delta = 0.0
                if event.direction == Gdk.ScrollDirection.UP:
                    delta = -1.0
                elif event.direction == Gdk.ScrollDirection.DOWN:
                    delta = 1.0
                elif event.direction == Gdk.ScrollDirection.SMOOTH:
                    delta = event.delta_y
                if delta and handler(delta):
                    self._after_input()
                    return True
        if self.mode != "menu":
            return False
        height = self.canvas.get_allocated_height()
        delta = 0.0
        if event.direction == Gdk.ScrollDirection.UP:
            delta = -(MENU_ROW + MENU_GAP)
        elif event.direction == Gdk.ScrollDirection.DOWN:
            delta = MENU_ROW + MENU_GAP
        elif event.direction == Gdk.ScrollDirection.SMOOTH:
            delta = event.delta_y * (MENU_ROW + MENU_GAP)
        if not delta:
            return False
        self.menu_scroll += delta
        self._clamp_menu_scroll(height)
        self._paint()
        return True

    def _on_press(self, _widget, event):
        width = self.canvas.get_allocated_width()
        height = self.canvas.get_allocated_height()
        if self.mode == "menu":
            index = self._hit_menu(event.x, event.y, width, height)
            if index is not None:
                self._open(index)
            return True
        if self.current is None:
            return True
        press = self.current.on_press
        if press.__code__.co_argcount >= 6:
            press(event.x, event.y, width, height, int(event.button))
        else:
            press(event.x, event.y, width, height)
        self._after_input()
        return True

    def _on_button_release(self, _widget, event):
        if self.mode != "play" or self.current is None:
            return False
        release = getattr(self.current, "on_button_release", None)
        if release is None:
            return False
        width = self.canvas.get_allocated_width()
        height = self.canvas.get_allocated_height()
        release(event.x, event.y, width, height, int(event.button))
        self._after_input()
        return True

    def _on_key(self, _widget, event):
        key = event.keyval
        if self.mode == "menu":
            if key in (Gdk.KEY_Up, Gdk.KEY_KP_Up, Gdk.KEY_w, Gdk.KEY_W):
                self.menu_index = (self.menu_index - 1) % len(self.games)
                self._reveal_menu_index(self.canvas.get_allocated_height())
                self._paint()
            elif key in (Gdk.KEY_Down, Gdk.KEY_KP_Down, Gdk.KEY_s, Gdk.KEY_S):
                self.menu_index = (self.menu_index + 1) % len(self.games)
                self._reveal_menu_index(self.canvas.get_allocated_height())
                self._paint()
            elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
                self._open(self.menu_index)
            else:
                index = None
                if Gdk.KEY_1 <= key <= Gdk.KEY_9:
                    index = key - Gdk.KEY_1
                elif Gdk.KEY_KP_1 <= key <= Gdk.KEY_KP_9:
                    index = key - Gdk.KEY_KP_1
                if index is not None and index < len(self.games):
                    self._open(index)
            return True
        if key == Gdk.KEY_Escape:
            self._show_menu()
            return True
        if self.current is None:
            return True
        self.current.on_key(key)
        self._after_input()
        return True

    def _on_release(self, _widget, event):
        if self.mode != "play" or self.current is None:
            return False
        release = getattr(self.current, "on_release", None)
        if release is None:
            return False
        release(event.keyval)
        self._after_input()
        return True

    def _open(self, index):
        self._cancel_timer()
        self._paused = False
        self.menu_index = index
        self.store.section("app")["last"] = index
        self.current = self.games[index]
        self.mode = "play"
        self.current.begin()
        self.back.set_sensitive(True)
        self.title_label.set_text(self.current.title)
        self.hud.set_text("")
        self.grab_focus()
        self._paint()
        self._sync_cursor()

    def _show_menu(self):
        self._cancel_timer()
        self._paused = False
        self._flush()
        self.store.write()
        self.mode = "menu"
        self.current = None
        self.title_label.set_text(DESK_LABEL or "Games")
        self.hud.set_text("")
        self.back.set_sensitive(False)
        self._paint()
        self._sync_cursor()

    def _on_back(self, *_args):
        if self.mode == "play":
            self._show_menu()

    def _after_input(self):
        self._refresh()
        action = self.current.after_input() if self.current else "keep"
        if action == "arm":
            self._schedule()
        elif action == "stop":
            self._cancel_timer()

    def _refresh(self):
        if self.mode == "play" and self.current is not None:
            self.hud.set_text(self.current.hud())
            self._flush()
            self._sync_cursor()
        self._paint()

    def _flush(self):
        if self.current is not None and self.current.dirty:
            self.current.dirty = False
            self.store.write()

    def _schedule(self):
        self._cancel_timer()
        if self._paused or self.mode != "play" or self.current is None or not self.current.started:
            return False
        delay = self.current.timer_delay()
        if not delay:
            return False
        self._timer = GLib.timeout_add(int(delay), self._on_timeout)
        return False

    def _on_timeout(self):
        self._timer = None
        if self.mode != "play" or self.current is None:
            return False
        self.current.on_timeout()
        self._refresh()
        delay = self.current.timer_delay()
        if delay:
            self._timer = GLib.timeout_add(int(delay), self._on_timeout)
        return False

    def _cancel_timer(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def _on_delete(self, *_args):
        self._quit()
        return True

    def _quit(self):
        self._cancel_timer()
        self._flush()
        self.store.write()
        Gtk.main_quit()


def _single_instance():
    import fcntl

    path = SAVE_PATH.parent / "lock"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, "w")
    except OSError:
        return True
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return handle


def main():
    GLib.set_prgname(DESK_ID or "tiny-games")
    GLib.set_application_name(DESK_LABEL or "TinyGames")
    if Gdk.Display.get_default() is None:
        sys.exit("TinyGames could not open a display. Start it with ./run.sh from your desktop.")
    lock = _single_instance()
    if lock is None:
        subprocess.run(
            ["wmctrl", "-a", DESK_LABEL or "TinyGames"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return
    app = TinyGames()
    app.show_all()
    app._place()
    try:
        Gtk.main()
    except KeyboardInterrupt:
        app._quit()


if __name__ == "__main__":
    main()
