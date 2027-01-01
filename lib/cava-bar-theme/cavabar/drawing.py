"""Draws the bars with cairo."""
import math
from dataclasses import dataclass

from .config import parse_hex, to_bool, to_float

try:
    import cairo
except ImportError:  # if pycairo is missing, disable the gradient
    cairo = None

LINE_CAP_ROUND = 1


@dataclass(frozen=True)
class BarStyle:
    style: str
    color: tuple[float, float, float]
    color2: tuple[float, float, float]
    gradient: bool
    opacity: float
    sensitivity: float
    gap: float

    @classmethod
    def from_settings(cls, settings):
        color = parse_hex(settings["color"], (1.0, 0.0, 0.0))
        return cls(
            style=settings["style"],
            color=color,
            color2=parse_hex(settings["color2"], color),
            gradient=to_bool(settings["gradient"]),
            opacity=to_float(settings["opacity"], 0.85, 0, 1),
            sensitivity=to_float(settings["sensitivity"], 100, 25, 300) / 100,
            gap=to_float(settings["gap"], 4, 0, 100),
        )


def _set_paint(cr, height, style, alpha=1.0):
    """Solid colour, or a vertical gradient from color (bottom) to color2 (top)."""
    alpha *= style.opacity
    if cairo is not None and style.gradient:
        gradient = cairo.LinearGradient(0, height, 0, 0)
        gradient.add_color_stop_rgba(0, *style.color, alpha)
        gradient.add_color_stop_rgba(1, *style.color2, alpha)
        cr.set_source(gradient)
    else:
        cr.set_source_rgba(*style.color, alpha)


def _rounded_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _curve_through(cr, points):
    """Catmull-Rom curve as beziers; the current point must be points[0]."""
    last = len(points) - 1
    for i in range(last):
        x0, y0 = points[max(i - 1, 0)]
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        x3, y3 = points[min(i + 2, last)]
        cr.curve_to(x1 + (x2 - x0) / 6, y1 + (y2 - y0) / 6,
                    x2 - (x3 - x1) / 6, y2 - (y3 - y1) / 6, x2, y2)


def _draw_bars(cr, w, h, levels, style):
    slot = w / len(levels)
    for i, level in enumerate(levels):
        bar = max(2, level * h)
        cr.rectangle(i * slot + style.gap / 2, h - bar, max(1, slot - style.gap), bar)
    _set_paint(cr, h, style)
    cr.fill()


def _draw_rounded(cr, w, h, levels, style):
    slot = w / len(levels)
    width = max(2, slot - style.gap)
    for i, level in enumerate(levels):
        bar = max(width, level * h)
        _rounded_rect(cr, i * slot + style.gap / 2, h - bar, width, bar, width / 2)
    _set_paint(cr, h, style)
    cr.fill()


def _draw_line(cr, w, h, levels, style):
    if len(levels) < 2:
        return
    slot = w / len(levels)
    points = [((i + 0.5) * slot, h - max(2, level * h * 0.95))
              for i, level in enumerate(levels)]
    if style.style == "wave":
        cr.move_to(0, h)
        cr.line_to(*points[0])
        _curve_through(cr, points)
        cr.line_to(w, h)
        cr.close_path()
        _set_paint(cr, h, style, 0.35)
        cr.fill()
    cr.move_to(*points[0])
    _curve_through(cr, points)
    _set_paint(cr, h, style)
    cr.set_line_width(3)
    cr.set_line_cap(LINE_CAP_ROUND)
    cr.stroke()


def _draw_dots(cr, w, h, levels, style):
    slot = w / len(levels)
    size = max(4, slot - style.gap)
    step = size + style.gap
    for i, level in enumerate(levels):
        for j in range(max(1, int(level * h / step))):
            cr.new_sub_path()
            cr.arc((i + 0.5) * slot, h - size / 2 - j * step, size / 2, 0, 2 * math.pi)
    _set_paint(cr, h, style)
    cr.fill()


_STYLES = {"bars": _draw_bars, "rounded": _draw_rounded, "wave": _draw_line,
           "line": _draw_line, "dots": _draw_dots}


def draw(cr, width, height, values, style):
    """Draw cava values (0-100) with the given BarStyle."""
    draw_style = _STYLES.get(style.style)
    if values and draw_style:
        levels = [max(0, min(100, value * style.sensitivity)) / 100 for value in values]
        draw_style(cr, width, height, levels, style)
