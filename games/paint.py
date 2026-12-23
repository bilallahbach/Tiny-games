"""Small Cairo helpers. No audio, and no GTK Cairo bridge."""

from math import cos, pi, sin

import cairo


def rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))


def round_rect(cr, x, y, width, height, radius):
    radius = max(0, min(radius, width / 2, height / 2))
    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -pi / 2, 0)
    cr.arc(x + width - radius, y + height - radius, radius, 0, pi / 2)
    cr.arc(x + radius, y + height - radius, radius, pi / 2, pi)
    cr.arc(x + radius, y + radius, radius, pi, 3 * pi / 2)
    cr.close_path()


def fill_round(cr, x, y, width, height, radius, color):
    cr.new_path()
    round_rect(cr, x, y, width, height, radius)
    if len(color) == 4:
        cr.set_source_rgba(*color)
    else:
        cr.set_source_rgb(*color)
    cr.fill()


def text(cr, value, x, y, width, height, size, color, weight="normal", align="center"):
    value = str(value)
    if width <= 1 or height <= 1 or not value:
        return
    weight_flag = cairo.FONT_WEIGHT_BOLD if weight == "bold" else cairo.FONT_WEIGHT_NORMAL
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, weight_flag)
    cr.set_font_size(size)
    shown = value
    while len(shown) > 1 and cr.text_extents(shown).x_advance > width:
        shown = shown[:-2] + "…"
    extents = cr.text_extents(shown)
    if align == "right":
        tx = x + width - extents.x_advance
    elif align == "left":
        tx = x
    else:
        tx = x + (width - extents.x_advance) / 2
    ty = y + (height - extents.height) / 2 - extents.y_bearing
    cr.save()
    cr.rectangle(x, y, width, height)
    cr.clip()
    if len(color) == 4:
        cr.set_source_rgba(*color)
    else:
        cr.set_source_rgb(*color)
    cr.move_to(tx, ty)
    cr.show_text(shown)
    cr.restore()


def scrim(cr, width, height):
    cr.set_source_rgba(0.03, 0.03, 0.04, 0.64)
    cr.rectangle(0, 0, width, height)
    cr.fill()


def draw_suit(cr, suit, cx, cy, size, color):
    cr.set_source_rgb(*color)
    if suit == 1:
        cr.move_to(cx, cy - size)
        cr.line_to(cx + size * 0.78, cy)
        cr.line_to(cx, cy + size)
        cr.line_to(cx - size * 0.78, cy)
        cr.close_path()
        cr.fill()
        return
    if suit == 2:
        cr.new_path()
        cr.move_to(cx, cy + size * 0.92)
        cr.curve_to(cx - size * 1.55, cy + 0.05 * size, cx - size * 0.85, cy - size, cx, cy - size * 0.28)
        cr.curve_to(cx + size * 0.85, cy - size, cx + size * 1.55, cy + 0.05 * size, cx, cy + size * 0.92)
        cr.close_path()
        cr.fill()
        return
    if suit == 0:
        radius = size * 0.38
        for dx, dy in ((0, -0.38), (-0.40, 0.16), (0.40, 0.16)):
            cr.new_path()
            cr.arc(cx + dx * size, cy + dy * size, radius, 0, 2 * pi)
            cr.fill()
        cr.new_path()
        cr.arc(cx, cy + size * 0.02, radius * 0.72, 0, 2 * pi)
        cr.fill()
        cr.new_path()
        cr.move_to(cx - size * 0.13, cy + size * 0.22)
        cr.line_to(cx + size * 0.13, cy + size * 0.22)
        cr.line_to(cx + size * 0.36, cy + size * 0.95)
        cr.line_to(cx - size * 0.36, cy + size * 0.95)
        cr.close_path()
        cr.fill()
        return
    cr.move_to(cx, cy - size)
    cr.curve_to(cx + size * 0.2, cy - size * 0.35, cx + size * 1.05, cy - size * 0.05, cx + size * 0.62, cy + size * 0.28)
    cr.curve_to(cx + size * 0.28, cy + size * 0.48, cx + size * 0.16, cy + size * 0.16, cx, cy)
    cr.curve_to(cx - size * 0.16, cy + size * 0.16, cx - size * 0.28, cy + size * 0.48, cx - size * 0.62, cy + size * 0.28)
    cr.curve_to(cx - size * 1.05, cy - size * 0.05, cx - size * 0.2, cy - size * 0.35, cx, cy - size)
    cr.close_path()
    cr.fill()
    cr.move_to(cx - size * 0.14, cy + size * 0.02)
    cr.line_to(cx + size * 0.14, cy + size * 0.02)
    cr.line_to(cx + size * 0.32, cy + size * 0.78)
    cr.line_to(cx - size * 0.32, cy + size * 0.78)
    cr.close_path()
    cr.fill()


def symbol(cr, kind, cx, cy, size, color):
    cr.set_source_rgb(*color)
    cr.new_path()
    if kind == 0:
        cr.arc(cx, cy, size, 0, 2 * pi)
        cr.fill()
    elif kind == 1:
        cr.rectangle(cx - size, cy - size, size * 2, size * 2)
        cr.fill()
    elif kind == 2:
        cr.move_to(cx, cy - size)
        cr.line_to(cx + size, cy + size * 0.85)
        cr.line_to(cx - size, cy + size * 0.85)
        cr.close_path()
        cr.fill()
    elif kind == 3:
        cr.move_to(cx, cy - size)
        cr.line_to(cx + size, cy)
        cr.line_to(cx, cy + size)
        cr.line_to(cx - size, cy)
        cr.close_path()
        cr.fill()
    elif kind == 4:
        cr.set_line_width(max(2, size * 0.38))
        cr.arc(cx, cy, size * 0.72, 0, 2 * pi)
        cr.stroke()
    elif kind == 5:
        arm = size * 0.34
        cr.rectangle(cx - arm, cy - size, arm * 2, size * 2)
        cr.rectangle(cx - size, cy - arm, size * 2, arm * 2)
        cr.fill()
    elif kind == 6:
        cr.set_line_width(max(2, size * 0.42))
        cr.move_to(cx - size, cy - size)
        cr.line_to(cx + size, cy + size)
        cr.move_to(cx + size, cy - size)
        cr.line_to(cx - size, cy + size)
        cr.stroke()
    else:
        cr.set_line_width(max(2, size * 0.28))
        for step in range(5):
            angle = -pi / 2 + step * 2 * pi / 5
            cr.move_to(cx, cy)
            cr.line_to(cx + cos(angle) * size, cy + sin(angle) * size)
        cr.stroke()
