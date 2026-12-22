"""Series bible (series/bible.md §5) as code: the only place sizes and colours live.

Scenes must take every font size and colour from here. `txt()` refuses to
auto-shrink: text that does not fit raises LayoutError, so the fix is to
rewrite the text, not to make it smaller.
"""
from manim import *  # noqa: F401,F403

# ---- colour semantics (bible §5.3): one colour, one meaning ----
BG = "#0F1117"
PANEL = "#1A1F2B"
NEUTRAL = "#D5D8DE"
MUTED = "#7D828C"
FOCUS = "#FFD866"
ALERT = "#FC6255"
POSITION = "#A78BFA"
# episode-bound (001 attention): Query / Key / Value
Q_COL = "#58C4DD"
K_COL = "#E879A6"
V_COL = "#83C167"
# categorical: instances of one kind (e.g. heads). Never on screen with Q/K/V colours.
CATEGORICAL = ["#F2A65A", "#6CB4EE", "#9AD86E", "#E06C9F", "#B189F5", "#5FD3C4", "#E8C25A", "#F07C6C"]

# ---- type scale (bible §5.2), Manim font_size at 1080p ----
SIZES = {"T1": 64, "T2": 44, "T3": 36, "T4": 28, "T5": 22, "SUB": 34}
MATH_SCALE = 1.2
FONT = "PingFang TC"
MONO = "Menlo"

# ---- grid (bible §5.1), in scene units of a 14.22 x 8 frame ----
FRAME_W, FRAME_H = 14.222, 8.0
SAFE_X = FRAME_W / 2 - FRAME_W * 0.05      # 6.40
TOP_Y = FRAME_H / 2 - FRAME_H * 0.05       # 3.60  (title zone 3.04 .. 3.60)
CONTENT_TOP = FRAME_H / 2 - FRAME_H * 0.12  # 3.04
CONTENT_BOTTOM = -FRAME_H / 2 + FRAME_H * 0.14  # -2.88 (below: subtitle band)
SUB_Y = -3.22  # centre of the single subtitle line, inside the band and the safe area


class LayoutError(ValueError):
    pass


def txt(s, level="T3", color=NEUTRAL, max_width=None, weight=NORMAL, font=FONT, **kw):
    t = Text(s, font=font, font_size=SIZES[level], color=color, weight=weight, **kw)
    if max_width is not None and t.width > max_width + 1e-6:
        raise LayoutError(f"text too wide ({t.width:.2f} > {max_width:.2f}) at {level}: {s!r}")
    return t


def mono(s, level="T4", color=NEUTRAL, **kw):
    return txt(s, level, color, font=MONO, **kw)


QKV_TEMPLATE = TexTemplate()
QKV_TEMPLATE.add_to_preamble(r"\newcommand{\wq}{W^Q}\newcommand{\wk}{W^K}\newcommand{\wv}{W^V}")


def math(s, level="T3", color=NEUTRAL, qkv=False, isolate=(), **kw):
    """MathTex at the bible size. qkv=True colours Q/K/V (write W^Q as \\wq).

    `isolate` adds substrings reachable later with get_part_by_tex().
    """
    size = SIZES[level] * MATH_SCALE
    if qkv:
        m = MathTex(s, font_size=size, color=color, tex_template=QKV_TEMPLATE,
                    substrings_to_isolate=["Q", "K", "V", *isolate], **kw)
        m.set_color_by_tex("Q", Q_COL)
        m.set_color_by_tex("K", K_COL)
        m.set_color_by_tex("V", V_COL)
        return m
    return MathTex(s, font_size=size, color=color, tex_template=QKV_TEMPLATE,
                   substrings_to_isolate=list(isolate) or None, **kw)


def ramp(v, color, lo=PANEL):
    """Value in [0, 1] -> colour between panel and `color`."""
    v = max(0.0, min(1.0, float(v)))
    return interpolate_color(ManimColor(lo), ManimColor(color), v)
