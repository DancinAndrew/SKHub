"""Fixed symbols of the series (bible §5.4) and the classroom-world props."""
import numpy as np
from manim import *  # noqa: F401,F403

from .style import (ALERT, BG, CONTENT_TOP, FOCUS, K_COL, MUTED, NEUTRAL, PANEL, POSITION, Q_COL, SAFE_X,
                    TOP_Y, V_COL, math, ramp, txt)


# ---------- words / students ----------
def word_card(word, color=NEUTRAL, level="T4", pad=0.12, height=0.6):
    label = txt(word, level, color)
    rect = RoundedRectangle(corner_radius=0.1, width=label.width + 2 * pad, height=height)
    rect.set_stroke(color, 2).set_fill(PANEL, 1)
    label.move_to(rect)
    g = VGroup(rect, label)
    g.rect, g.label, g.word = rect, label, word
    return g


def chair(width=0.5, color=MUTED):
    seat = Line(LEFT * width / 2, RIGHT * width / 2).set_stroke(color, 3)
    legs = VGroup(Line(seat.get_left(), seat.get_left() + DOWN * 0.22),
                  Line(seat.get_right(), seat.get_right() + DOWN * 0.22)).set_stroke(color, 3)
    back = Line(seat.get_left(), seat.get_left() + UP * 0.0)  # flat seat; kept minimal
    return VGroup(seat, legs, back)


def sentence_row(words, y=0.0, gap=0.08, color=NEUTRAL):
    cards = VGroup(*[word_card(w, color) for w in words]).arrange(RIGHT, buff=gap)
    cards.move_to(UP * y)
    if cards.width > 2 * SAFE_X:
        raise ValueError(f"sentence row too wide: {cards.width:.2f}")
    return cards


def add_chairs(cards):
    return VGroup(*[chair(min(0.5, c.width * 0.6)).next_to(c, DOWN, buff=0.06) for c in cards])


# ---------- vectors ----------
def feature_card(values, color=NEUTRAL, cell=0.2, stroke=None):
    cells = VGroup(*[Square(side_length=cell).set_stroke(stroke or color, 1, opacity=0.6)
                     .set_fill(ramp(v, color), 1) for v in values]).arrange(DOWN, buff=0)
    return cells


def number_vector(values, color, cell=0.42, level="T5", fmt="{:g}"):
    labels = [txt(fmt.format(v), level, NEUTRAL) for v in values]
    w = max(cell, max(l.width for l in labels) + 0.16)
    g = VGroup()
    for n in labels:
        box = Rectangle(width=w, height=cell).set_stroke(color, 2).set_fill(PANEL, 1)
        g.add(VGroup(box, n.move_to(box)))
    return g.arrange(RIGHT, buff=0)


# ---------- Q / K / V props ----------
def q_card(scale=1.0):
    r = RoundedRectangle(corner_radius=0.06, width=0.5, height=0.36).set_fill(Q_COL, 0.9).set_stroke(Q_COL, 2)
    mark = txt("?", "T5", BG, weight=BOLD).move_to(r)
    return VGroup(r, mark).scale(scale)


def k_badge(scale=1.0):
    r = RoundedRectangle(corner_radius=0.06, width=0.5, height=0.32).set_fill(K_COL, 0.9).set_stroke(K_COL, 2)
    hole = Circle(radius=0.045).set_fill(BG, 1).set_stroke(width=0).move_to(r.get_left() + RIGHT * 0.1)
    bar = Line(LEFT * 0.12, RIGHT * 0.12).set_stroke(BG, 3).move_to(r.get_center() + RIGHT * 0.06)
    return VGroup(r, hole, bar).scale(scale)


def v_notebook(scale=1.0):
    r = RoundedRectangle(corner_radius=0.04, width=0.4, height=0.5).set_fill(V_COL, 0.9).set_stroke(V_COL, 2)
    spine = Line(r.get_corner(UL) + RIGHT * 0.07, r.get_corner(DL) + RIGHT * 0.07).set_stroke(BG, 2)
    lines = VGroup(*[Line(LEFT * 0.1, RIGHT * 0.1).set_stroke(BG, 2).move_to(r.get_center() + RIGHT * 0.04 + UP * dy)
                     for dy in (0.12, 0.0, -0.12)])
    return VGroup(r, spine, lines).scale(scale)


def note_paper(n_lines=1, scale=1.0):
    w, h = 0.6, 0.46
    body = Polygon([-w / 2, h / 2, 0], [w / 2 - 0.12, h / 2, 0], [w / 2, h / 2 - 0.12, 0],
                   [w / 2, -h / 2, 0], [-w / 2, -h / 2, 0])
    body.set_fill("#EDE8DC", 1).set_stroke("#EDE8DC", 1)
    lines = VGroup(*[Line(LEFT * 0.2, RIGHT * 0.18).set_stroke(MUTED, 2)
                     .move_to(UP * (0.12 - 0.08 * i)) for i in range(min(n_lines, 4))])
    return VGroup(body, lines).scale(scale)


def sticker(r=0.07):
    return Circle(radius=r).set_fill(FOCUS, 1).set_stroke(BG, 1)


def attention_arc(a, b, weight, color=FOCUS, height=0.55, base_width=1.5, max_width=12):
    """Arc above two points; thickness and opacity proportional to weight (bible §5.4)."""
    p, q = (a, b) if a[0] <= b[0] else (b, a)
    angle = -PI * min(0.9, 0.35 + 0.1 * abs(q[0] - p[0]) ** 0.5) * height / 0.55
    arc = ArcBetweenPoints(p, q, angle=angle)
    arc.set_stroke(color, base_width + (max_width - base_width) * weight, opacity=0.2 + 0.8 * weight)
    return arc


# ---------- framing ----------
def tag(text="示意"):
    t = txt(text, "T5", MUTED)
    box = SurroundingRectangle(t, buff=0.08, corner_radius=0.06, color=MUTED, stroke_width=1)
    g = VGroup(box, t)
    g.move_to([SAFE_X - g.width / 2 - 0.03, TOP_Y - g.height / 2 - 0.03, 0])
    return g


def segment_label(text):
    t = txt(text, "T4", MUTED)
    t.move_to([-SAFE_X + t.width / 2 + 0.03, TOP_Y - t.height / 2 - 0.05, 0])
    return t


def term(zh, en=None, level="T3", color=NEUTRAL):
    """A term label: Chinese first, English in muted, e.g. 自注意力（self-attention）."""
    if en is None:
        return txt(zh, level, color)
    a = txt(zh, level, color)
    b = txt(f"（{en}）", "T4", MUTED)
    return VGroup(a, b).arrange(RIGHT, buff=0.05, aligned_edge=DOWN)


# ---------- other props ----------
def clock(angles, radius=0.42, colors=None):
    """A clock with several hands; angles in radians measured clockwise from 12 o'clock."""
    face = Circle(radius=radius).set_stroke(MUTED, 2).set_fill(PANEL, 1)
    hands = VGroup()
    n = len(angles)
    for i, a in enumerate(angles):
        length = radius * (0.9 - 0.18 * i)
        col = colors[i] if colors else interpolate_color(ManimColor(POSITION), ManimColor(NEUTRAL), i / max(n, 2))
        end = length * np.array([np.sin(a), np.cos(a), 0])
        hands.add(Line(ORIGIN, end).set_stroke(col, 4 - 0.6 * i))
    pin = Dot(radius=0.04, color=NEUTRAL)
    g = VGroup(face, hands, pin)
    g.face, g.hands = face, hands
    return g


def knob(angle=0.0, r=0.18, color=NEUTRAL):
    c = Circle(radius=r).set_stroke(color, 2).set_fill(PANEL, 1)
    p = Line(ORIGIN, r * 0.8 * np.array([np.sin(angle), np.cos(angle), 0])).set_stroke(color, 3)
    return VGroup(c, p)


def machine(tex, color=NEUTRAL, w=0.9, h=0.6):
    r = RoundedRectangle(corner_radius=0.08, width=w, height=h).set_stroke(color, 2).set_fill(PANEL, 1)
    lab = math(tex, "T5", color).move_to(r)
    return VGroup(r, lab)


def step_slots(n, width=0.36, height=0.3, gap=0.06):
    return VGroup(*[RoundedRectangle(corner_radius=0.04, width=width, height=height)
                    .set_stroke(MUTED, 1.5).set_fill(PANEL, 1) for _ in range(n)]).arrange(RIGHT, buff=gap)


def fit_right(m, x=SAFE_X - 0.1):
    """Shift m left just enough that its right edge stays inside the safe area."""
    over = m.get_right()[0] - x
    if over > 0:
        m.shift(LEFT * over)
    return m


def bubble(text, level="T4", color=NEUTRAL):
    """Speech/label bubble. The panel is a backdrop, so its text may be added on its own."""
    t = txt(text, level, color)
    box = RoundedRectangle(corner_radius=0.15, width=t.width + 0.4, height=t.height + 0.3)
    box.set_fill(PANEL, 1).set_stroke(color, 1.5)
    box.backdrop = True
    t.move_to(box)
    return VGroup(box, t)


def hbar_chart(items, max_value, length, bar_h=0.34, gap=0.14, label_level="T5", value_fmt="{:g}", colors=None):
    """Horizontal bars from 0 (bible: charts start at 0). items = [(label, value)].
    Labels are right-aligned against the axis at x = 0. Returns a VGroup with .labels .bars .vals."""
    labels, bars, vals = VGroup(), VGroup(), VGroup()
    for i, (lbl, v) in enumerate(items):
        y = -i * (bar_h + gap)
        col = (colors or {}).get(i, NEUTRAL)
        l = txt(lbl, label_level, NEUTRAL)
        l.move_to([-0.15 - l.width / 2, y, 0])
        b = Rectangle(width=max(0.02, length * v / max_value), height=bar_h).set_fill(col, 0.85).set_stroke(width=0)
        b.move_to([b.width / 2, y, 0])
        labels.add(l)
        bars.add(b)
        vals.add(txt(value_fmt.format(v), "T5", col).next_to(b, RIGHT, buff=0.1))
    g = VGroup(labels, bars, vals)
    g.labels, g.bars, g.vals = labels, bars, vals
    return g


def vbar_chart(items, max_value, height, bar_w=0.5, gap=0.3, label_level="T5", value_fmt="{:g}", colors=None):
    """Vertical bars from 0; labels under the axis at y = 0. Returns a VGroup with .labels .bars .vals."""
    labels, bars, vals = VGroup(), VGroup(), VGroup()
    for i, (lbl, v) in enumerate(items):
        x = i * (bar_w + gap)
        col = (colors or {}).get(i, NEUTRAL)
        b = Rectangle(width=bar_w, height=max(0.02, height * v / max_value)).set_fill(col, 0.85).set_stroke(width=0)
        b.move_to([x, b.height / 2, 0])
        l = txt(lbl, label_level, NEUTRAL).move_to([x, -0.25, 0])
        bars.add(b)
        labels.add(l)
        vals.add(txt(value_fmt.format(v), "T5", col).next_to(b, UP, buff=0.08))
    g = VGroup(labels, bars, vals)
    g.labels, g.bars, g.vals = labels, bars, vals
    return g


def cross_mark(size=0.3, color=ALERT):
    return VGroup(Line(UL * size / 2, DR * size / 2), Line(UR * size / 2, DL * size / 2)).set_stroke(color, 5)


def check_mark(size=0.3, color=FOCUS):
    return VMobject().set_points_as_corners([LEFT * size / 2, DOWN * size / 3, UR * size / 2]).set_stroke(color, 5)


__all__ = [n for n in dir() if not n.startswith("_")]
_ = CONTENT_TOP
