"""Overview figure: render a small JSON spec (lanes of boxes plus arrows) into a readable SVG reading map.

Hand-placed SVG coordinates overflow and Mermaid renders cramped, so the agent only decides content and
relationships; this module does the layout, CJK-aware wrapping, arrow routing through the gaps between
lanes, and the legend.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from .common import MediaNoteError, log

FONT = "-apple-system, 'PingFang TC', 'Noto Sans TC', 'Microsoft JhengHei', sans-serif"
WIDTH = 960
MARGIN = 28                 # outer margin; also the routing channel left of the first lane / right of the last
LANE_GAP = 56               # routing channel between lanes
LANE_PAD = 16
LANE_TITLE_SIZE, LANE_TITLE_LH = 17, 23
BOX_PAD = 12
BOX_TITLE_SIZE, BOX_TITLE_LH = 15, 21
BOX_TEXT_SIZE, BOX_TEXT_LH = 14, 20
ITEM_GAP, LABELLED_ITEM_GAP = 14, 30
EDGE_LABEL_SIZE = 12
BUS_STEP = 30
CHANNEL_STEP = 7
LEGEND_SIZE = 13
MAX_LANES = 5
DENSE_TEXT_CHARS = 260
MAX_BOX_LINES = 5
BG, FRAME = "#fbfaf6", "#d9d5c7"
INK, ARROW = "#2c3e50", "#34495e"
CONDITION = ("#fff7e0", "#d6a93a", "#6b4e00", "#4a3a00")
THEMES = {
    "blue": ("#eaf1f8", "#7fa3c7", "#1d3a57"),
    "green": ("#eaf5ee", "#7fb896", "#1d4a2e"),
    "red": ("#f8ecec", "#c98b8b", "#6b1d1d"),
    "purple": ("#f1ecf8", "#a291c7", "#3b2a5e"),
    "amber": ("#fbf3e0", "#d6a93a", "#5c4300"),
    "gray": ("#f1f1ee", "#a6a39a", "#33332f"),
}
THEME_CYCLE = ("blue", "green", "red", "purple", "amber", "gray")
NO_LINE_START = set("，。、：；！？）」』】〉》,.;:!?)]}%")
NO_LINE_END = set("（「『【〈《([{")
LANE_TIME_SIZE, LANE_TIME_LH = 13, 19
LEGEND_TEXT = {
    "solid": "實線：講者明說的順序或作用",
    "dashed": "虛線：條件、回頭更新或待驗證，不是因果證明",
    "condition": "黃色虛框：條件或限制，不是步驟",
}


def char_width(ch: str, size: float) -> float:
    if ord(ch) >= 0x2E80 or ch in "—…“”‘’":
        return size
    if ch == " ":
        return size * 0.3
    if ch in "mwMW@":
        return size * 0.82
    if ch.isupper() or ch.isdigit():
        return size * 0.64
    return size * 0.54


def text_width(text: str, size: float) -> float:
    return sum(char_width(ch, size) for ch in text)


def wrap(text: str, size: float, width: float) -> list[str]:
    """Greedy wrap that breaks anywhere between CJK characters but keeps Latin words and numbers together."""
    tokens: list[str] = []
    for ch in text:
        if tokens and ord(ch) < 0x2E80 and not ch.isspace() and ord(tokens[-1][-1]) < 0x2E80 and not tokens[-1][-1].isspace():
            tokens[-1] += ch
        else:
            tokens.append(ch)
    lines, current = [], ""
    for token in tokens:
        if current and text_width(current + token, size) > width and token not in NO_LINE_START and token.strip():
            carry = ""
            while current and current[-1] in NO_LINE_END:
                carry, current = current[-1] + carry, current[:-1]
            lines.append(current.rstrip())
            current = carry + token.lstrip()
        else:
            current += token
    if current.strip():
        lines.append(current.rstrip())
    # Avoid a lone CJK character on the last line: pull two characters down from the line above.
    if len(lines) >= 2 and len(lines[-1]) <= 2 and len(lines[-2]) > 4 and all(ord(c) >= 0x2E80 for c in lines[-2][-2:]) \
            and lines[-2][-2] not in NO_LINE_START:
        lines[-2], lines[-1] = lines[-2][:-2], lines[-2][-2:] + lines[-1]
    return lines or [""]


@dataclass
class Item:
    id: str
    lane: int
    index: int
    title: list[str]
    text: list[str]
    kind: str
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class Lane:
    title: list[str]
    time: str
    theme: tuple[str, str, str]
    items: list[Item] = field(default_factory=list)
    x: float = 0
    w: float = 0


def _lines(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return value
    raise MediaNoteError(f"Overview text must be a string or a list of strings, got {value!r}")


def _validate(spec: dict[str, Any]) -> list[str]:
    lanes = spec.get("lanes")
    if not isinstance(lanes, list) or not 1 <= len(lanes) <= MAX_LANES:
        raise MediaNoteError(f"Overview spec needs 1–{MAX_LANES} lanes.")
    for key in ("title", "desc"):
        if not str(spec.get(key, "")).strip():
            raise MediaNoteError(f"Overview spec needs `{key}` (used as the SVG title and accessible description).")
    ids: set[str] = set()
    for lane in lanes:
        if not str(lane.get("title", "")).strip() or not lane.get("items"):
            raise MediaNoteError("Every lane needs a `title` and at least one item.")
        if lane.get("color") and lane["color"] not in THEMES:
            raise MediaNoteError(f"Unknown lane color {lane['color']!r}; use one of {sorted(THEMES)}.")
        for item in lane["items"]:
            ident = str(item.get("id", "")).strip()
            if not ident or ident in ids:
                raise MediaNoteError(f"Overview items need unique ids (problem: {ident!r}).")
            if item.get("kind", "box") not in ("box", "condition"):
                raise MediaNoteError(f"Item {ident}: kind must be `box` or `condition`.")
            if not _lines(item.get("title")) and not _lines(item.get("text")):
                raise MediaNoteError(f"Item {ident} has no title or text.")
            ids.add(ident)
    for edge in spec.get("edges", []):
        if edge.get("from") not in ids or edge.get("to") not in ids or edge["from"] == edge["to"]:
            raise MediaNoteError(f"Edge {edge!r} must connect two different existing item ids.")
        if edge.get("style", "solid") not in ("solid", "dashed"):
            raise MediaNoteError(f"Edge {edge!r}: style must be `solid` or `dashed`.")
    warnings = []
    chars = sum(len("".join(_lines(i.get("title")) + _lines(i.get("text")))) for lane in lanes for i in lane["items"])
    if chars > DENSE_TEXT_CHARS:
        warnings.append(f"{chars} characters of box text; an overview over ~{DENSE_TEXT_CHARS} is hard to read, move detail into the note")
    return warnings


def _layout(spec: dict[str, Any], width: float) -> tuple[list[Lane], dict[str, Item], float, list[str]]:
    lanes_spec = spec["lanes"]
    count = len(lanes_spec)
    lane_w = (width - 2 * MARGIN - (count - 1) * LANE_GAP) / count
    inner = lane_w - 2 * LANE_PAD - 2 * BOX_PAD
    labelled_next = {(e["from"], e["to"]) for e in spec.get("edges", []) if e.get("label")}
    lanes, items, warnings = [], {}, []
    for li, lane_spec in enumerate(lanes_spec):
        theme = THEMES[lane_spec.get("color") or THEME_CYCLE[li % len(THEME_CYCLE)]]
        lane = Lane(wrap(lane_spec["title"].strip(), LANE_TITLE_SIZE, lane_w - 2 * LANE_PAD), str(lane_spec.get("time", "")).strip(),
                    theme, x=MARGIN + li * (lane_w + LANE_GAP), w=lane_w)
        for ii, raw in enumerate(lane_spec["items"]):
            box_title = [l for t in _lines(raw.get("title")) for l in wrap(t, BOX_TITLE_SIZE, inner)]
            box_text = [l for t in _lines(raw.get("text")) for l in wrap(t, BOX_TEXT_SIZE, inner)]
            if len(box_title) + len(box_text) > MAX_BOX_LINES:
                warnings.append(f"item {raw['id']} wraps to {len(box_title) + len(box_text)} lines; shorten it")
            item = Item(str(raw["id"]), li, ii, box_title, box_text, raw.get("kind", "box"))
            lane.items.append(item)
            items[item.id] = item
        lanes.append(lane)
    header = max(len(lane.title) * LANE_TITLE_LH + (LANE_TIME_LH if lane.time else 0) for lane in lanes) + 22
    content_bottom = 0.0
    for lane in lanes:
        y = MARGIN + header
        for position, item in enumerate(lane.items):
            item.x, item.w = lane.x + LANE_PAD, lane.w - 2 * LANE_PAD
            item.h = 2 * BOX_PAD + len(item.title) * BOX_TITLE_LH + len(item.text) * BOX_TEXT_LH + (4 if item.title and item.text else 0)
            item.y = y
            following = lane.items[position + 1] if position + 1 < len(lane.items) else None
            gap = LABELLED_ITEM_GAP if following and (item.id, following.id) in labelled_next else ITEM_GAP
            y += item.h + gap
        content_bottom = max(content_bottom, y - ITEM_GAP + LANE_PAD)
    return lanes, items, content_bottom, warnings


def _channel(lanes: list[Lane], lane: int, side: str) -> float:
    if side == "left":
        return lanes[lane].x - (MARGIN / 2 if lane == 0 else LANE_GAP / 2)
    return lanes[lane].x + lanes[lane].w + (MARGIN / 2 if lane == len(lanes) - 1 else LANE_GAP / 2)


def _route(edge: dict[str, Any], items: dict[str, Item], lanes: list[Lane], bus_y: float,
           channel_use: dict[float, int]) -> tuple[list[tuple[float, float]], tuple[float, float, str] | None, bool]:
    """Points of the polyline, label placement (x, y, mode) and whether it used the bottom bus."""
    a, b = items[edge["from"]], items[edge["to"]]

    def channel(lane: int, side: str) -> float:
        base = _channel(lanes, lane, side)
        uses = channel_use.get(base, 0)
        channel_use[base] = uses + 1
        offset = ((uses + 1) // 2) * CHANNEL_STEP * (1 if uses % 2 else -1)
        return base + offset

    if a.lane == b.lane and b.index == a.index + 1:
        points = [(a.cx, a.y + a.h), (b.cx, b.y)]
        return points, ((a.cx + 10, (a.y + a.h + b.y) / 2, "right")), False
    if abs(a.lane - b.lane) == 1:
        side_a, side_b = ("right", "left") if b.lane > a.lane else ("left", "right")
        gx = channel(a.lane, side_a)
        sx = a.x + a.w if side_a == "right" else a.x
        tx = b.x if side_b == "left" else b.x + b.w
        points = [(sx, a.cy), (gx, a.cy), (gx, b.cy), (tx, b.cy)]
        return points, (gx, (a.cy + b.cy) / 2, "vertical"), False
    side_a = "left" if b.lane < a.lane else "right"
    side_b = "right" if b.lane < a.lane else ("right" if b.lane == a.lane else "left")
    ax_ch, bx_ch = channel(a.lane, side_a), channel(b.lane, side_b)
    sx = a.x + a.w if side_a == "right" else a.x
    tx = b.x + b.w if side_b == "right" else b.x
    points = [(sx, a.cy), (ax_ch, a.cy), (ax_ch, bus_y), (bx_ch, bus_y), (bx_ch, b.cy), (tx, b.cy)]
    return points, ((ax_ch + bx_ch) / 2, bus_y + 16, "below"), True


def _text(x: float, y: float, value: str, size: float, fill: str, weight: str = "400", anchor: str = "start") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}">{escape(value)}</text>')


def _label(x: float, y: float, mode: str, value: str) -> list[str]:
    out = []
    if mode == "vertical":
        chars = list(value)
        top = y - len(chars) * (EDGE_LABEL_SIZE + 2) / 2
        lx = x - 12
        out.append(f'<rect x="{lx - 8:.1f}" y="{top - 2:.1f}" width="16" height="{len(chars) * (EDGE_LABEL_SIZE + 2) + 4:.1f}" fill="{BG}"/>')
        for n, ch in enumerate(chars):
            out.append(_text(lx, top + (n + 1) * (EDGE_LABEL_SIZE + 2) - 2, ch, EDGE_LABEL_SIZE, ARROW, anchor="middle"))
        return out
    anchor = "middle" if mode == "below" else "start"
    width = text_width(value, EDGE_LABEL_SIZE)
    left = x - width / 2 if anchor == "middle" else x
    out.append(f'<rect x="{left - 3:.1f}" y="{y - EDGE_LABEL_SIZE:.1f}" width="{width + 6:.1f}" height="{EDGE_LABEL_SIZE + 5}" fill="{BG}"/>')
    out.append(_text(x, y, value, EDGE_LABEL_SIZE, ARROW, anchor=anchor))
    return out


def render(spec: dict[str, Any], width: int = WIDTH) -> tuple[str, list[str]]:
    warnings = _validate(spec)
    lanes, items, content_bottom, layout_warnings = _layout(spec, width)
    warnings += layout_warnings
    edges = spec.get("edges", [])
    bus_needed = []
    for edge in edges:
        a, b = items[edge["from"]], items[edge["to"]]
        if not ((a.lane == b.lane and b.index == a.index + 1) or abs(a.lane - b.lane) == 1):
            bus_needed.append(edge)
    bus_top = content_bottom + 22
    channel_use: dict[float, int] = {}
    routed = []
    bus_count = 0
    for edge in edges:
        uses_bus = edge in bus_needed
        bus_y = bus_top + bus_count * BUS_STEP
        points, label_at, on_bus = _route(edge, items, lanes, bus_y, channel_use)
        bus_count += on_bus
        routed.append((edge, points, label_at))
        if uses_bus and not on_bus:
            raise MediaNoteError("internal routing mismatch")
    styles = {e.get("style", "solid") for e in edges}
    has_condition = any(item.kind == "condition" for item in items.values())
    legend_keys = [k for k in ("solid", "dashed") if k in styles] + (["condition"] if has_condition else [])
    legend_top = bus_top + bus_count * BUS_STEP + (6 if bus_count else -4)
    legend_rows: list[list[str]] = [[]]
    row_width = 0.0
    for key in legend_keys:
        need = 52 + text_width(LEGEND_TEXT[key], LEGEND_SIZE) + 36
        if legend_rows[-1] and row_width + need > width - 2 * MARGIN:
            legend_rows.append([])
            row_width = 0
        legend_rows[-1].append(key)
        row_width += need
    legend_h = len([r for r in legend_rows if r]) * 26
    height = legend_top + legend_h + (18 if legend_keys else 4)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height:.0f}" role="img" '
           f'aria-labelledby="t d" font-family="{escape(FONT)}">',
           f'  <title id="t">{escape(spec["title"])}</title>',
           f'  <desc id="d">{escape(spec["desc"])}</desc>',
           '  <defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
           f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{ARROW}"/></marker></defs>',
           f'  <rect x="0" y="0" width="{width}" height="{height:.0f}" rx="12" fill="{BG}" stroke="{FRAME}"/>']
    lane_top = MARGIN
    for lane in lanes:
        fill, stroke, ink = lane.theme
        out.append(f'  <rect x="{lane.x:.1f}" y="{lane_top}" width="{lane.w:.1f}" height="{content_bottom - lane_top:.1f}" '
                   f'rx="10" fill="{fill}" stroke="{stroke}"/>')
        for n, line in enumerate(lane.title):
            out.append("  " + _text(lane.x + LANE_PAD, lane_top + 28 + n * LANE_TITLE_LH, line, LANE_TITLE_SIZE, ink, "700"))
        if lane.time:
            out.append("  " + _text(lane.x + LANE_PAD, lane_top + 26 + len(lane.title) * LANE_TITLE_LH, lane.time, LANE_TIME_SIZE, ink))
        for item in lane.items:
            if item.kind == "condition":
                box_fill, box_stroke, title_ink, text_ink = CONDITION
                dash = ' stroke-dasharray="6 4"'
            else:
                box_fill, box_stroke, title_ink, text_ink = "#ffffff", stroke, ink, INK
                dash = ""
            out.append(f'  <rect x="{item.x:.1f}" y="{item.y:.1f}" width="{item.w:.1f}" height="{item.h:.1f}" rx="8" '
                       f'fill="{box_fill}" stroke="{box_stroke}"{dash}/>')
            y = item.y + BOX_PAD + 16
            for line in item.title:
                out.append("  " + _text(item.x + BOX_PAD, y, line, BOX_TITLE_SIZE, title_ink, "700"))
                y += BOX_TITLE_LH
            y += 4 if item.title and item.text else 0
            for line in item.text:
                out.append("  " + _text(item.x + BOX_PAD, y - (2 if item.title else 0), line, BOX_TEXT_SIZE, text_ink))
                y += BOX_TEXT_LH
    for edge, points, label_at in routed:
        dash = ' stroke-dasharray="6 4"' if edge.get("style") == "dashed" else ""
        path = " ".join(f"{'M' if n == 0 else 'L'}{x:.1f} {y:.1f}" for n, (x, y) in enumerate(points))
        out.append(f'  <path d="{path}" fill="none" stroke="{ARROW}" stroke-width="2"{dash} marker-end="url(#a)"/>')
        if edge.get("label") and label_at:
            out += ["  " + part for part in _label(*label_at, str(edge["label"]))]
    y = legend_top
    for row in legend_rows:
        if not row:
            continue
        x = MARGIN + 6
        for key in row:
            cy = y + 9
            if key == "condition":
                out.append(f'  <rect x="{x:.1f}" y="{cy - 8:.1f}" width="34" height="16" rx="4" fill="{CONDITION[0]}" '
                           f'stroke="{CONDITION[1]}" stroke-dasharray="4 3"/>')
            else:
                dash = ' stroke-dasharray="6 4"' if key == "dashed" else ""
                out.append(f'  <path d="M{x:.1f} {cy:.1f} L{x + 34:.1f} {cy:.1f}" stroke="{ARROW}" stroke-width="2"{dash} '
                           'marker-end="url(#a)"/>')
            out.append("  " + _text(x + 46, cy + 5, LEGEND_TEXT[key], LEGEND_SIZE, INK))
            x += 52 + text_width(LEGEND_TEXT[key], LEGEND_SIZE) + 36
        y += 26
    out.append("</svg>")
    return "\n".join(out) + "\n", warnings


def preview_png(svg: Path, target: Path) -> Path | None:
    """Raster preview for checking legibility (macOS Quick Look); None when no renderer is available."""
    qlmanage = shutil.which("qlmanage")
    if not qlmanage:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run([qlmanage, "-t", "-s", "1600", "-o", tmp, str(svg)], capture_output=True, text=True, timeout=60)
        produced = Path(tmp) / (svg.name + ".png")
        if proc.returncode != 0 or not produced.is_file():
            log("Quick Look could not render the SVG preview")
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        magick = shutil.which("magick")
        if magick:
            subprocess.run([magick, str(produced), "-trim", "+repage", "-bordercolor", "white", "-border", "12", str(target)],
                           capture_output=True, timeout=60, check=False)
        if not target.is_file():
            shutil.copyfile(produced, target)
    return target
