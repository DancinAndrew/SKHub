"""Subtitle cues from narration text + aligned char times (bible §6).

One line per cue, at most MAX_W display width (CJK char = 1, ASCII = 0.5), broken at
punctuation first and never inside an English word. Cue times come from align.json, so a
line appears just before its first character is spoken.
"""
from __future__ import annotations

import re

MAX_W = 18
SUB_LEAD = 0.2   # a line shows this long before its first word: at or after the word it reads as late
BREAK_AFTER = "，。；：？！、"
STRIP = "，。；：、"


def width(s: str) -> float:
    return sum(0.5 if ord(ch) < 128 else 1 for ch in s)


def _clauses(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for i, ch in enumerate(text):
        if ch in BREAK_AFTER:
            spans.append((start, i + 1))
            start = i + 1
    if start < len(text):
        spans.append((start, len(text)))
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _split_long(text: str, a: int, b: int) -> list[tuple[int, int]]:
    if width(text[a:b]) <= MAX_W:
        return [(a, b)]
    best, best_score = None, None
    for i in range(a + 1, b):
        x, y = text[i - 1], text[i]
        if x.isascii() and y.isascii() and x != " " and y != " ":
            continue
        left = width(text[a:i])
        if left > MAX_W:
            break
        score = abs(left - width(text[i:b]))
        if best_score is None or score < best_score:
            best, best_score = i, score
    if best is None:
        return [(a, b)]
    return [(a, best)] + _split_long(text, best, b)


def cue_spans(text: str) -> list[tuple[int, int, str]]:
    """[(start_char, end_char, display_line)] covering the narration.

    Lines never cross a sentence end; tiny fragments (e.g. a lone "Key") join a neighbour.
    """
    sentences, start = [], 0
    for i, ch in enumerate(text):
        if ch in "。？！；":
            sentences.append((start, i + 1))
            start = i + 1
    if start < len(text) and text[start:].strip():
        sentences.append((start, len(text)))
    lines = []
    for sa, sb in sentences:
        pieces = []
        for a, b in _clauses(text[sa:sb]):
            pieces += _split_long(text, sa + a, sa + b)
        cur = None
        sent_lines = []
        for a, b in pieces:
            if cur and width(text[cur[0]:b].strip()) <= MAX_W:
                cur = (cur[0], b)
            else:
                if cur:
                    sent_lines.append(cur)
                cur = (a, b)
        if cur:
            sent_lines.append(cur)
        # absorb tiny fragments
        k = 0
        while k < len(sent_lines):
            a, b = sent_lines[k]
            if width(text[a:b].strip()) < 4 and len(sent_lines) > 1:
                if k + 1 < len(sent_lines):
                    sent_lines[k + 1] = (a, sent_lines[k + 1][1])
                else:
                    sent_lines[k - 1] = (sent_lines[k - 1][0], b)
                del sent_lines[k]
                continue
            k += 1
        lines += sent_lines
    out = []
    for a, b in lines:
        shown = text[a:b].strip().rstrip(STRIP)
        shown = re.sub(r"^[，。；：、]+", "", shown)
        if shown:
            out.append((a, b, shown))
    return out


def cue_times(text: str, times: list[float] | None, duration: float) -> list[tuple[float, float, str]]:
    """[(start, end, line)] relative to the beat's audio start. A line appears SUB_LEAD before its
    first character is spoken (so the first one starts at -SUB_LEAD) and ends when the next appears."""
    spans = cue_spans(text)
    if not times or len(times) != len(text):
        times = [duration * i / max(len(text), 1) for i in range(len(text))]
    first = lambda a: next((times[i] for i in range(a, len(text)) if not text[i].isspace()), times[a])  # noqa: E731
    starts = [first(a) - SUB_LEAD for a, _, _ in spans]
    return [(starts[k], starts[k + 1] if k + 1 < len(spans) else duration, shown)
            for k, (a, b, shown) in enumerate(spans)]
