"""Narration-driven scene base (bible §6): animation time follows the voice track.

    with self.beat("3-5"):
        self.play(...)                 # starts BEAT_PRE before the beat's audio
        self.cue("內積")               # wait until that phrase is about to be spoken
        self.play(...)
    # on exit: waits for the audio to finish, records timing and QA

Cue times come from `audio/align.json` (tools/align.py: Whisper word timestamps
matched to the script); without it they fall back to character position.

QA recorded per scene (written next to the timings, summarised by tools/qa_report.py):
- cue_lag: a cue reached later than its phrase is spoken (visual lags the voice)
- overrun: animations kept going after the beat's audio ended
- overlap: text overlapping text or a graphic from a different group, after a play()
- layout: text outside the safe area
"""
import inspect
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from manim import *  # noqa: F401,F403

from .style import BG, CONTENT_BOTTOM, NEUTRAL, SAFE_X, SUB_Y, TOP_Y, MathTex, Text, txt
from .subtitles import SUB_LEAD, cue_times

from .workspace import WS as ROOT  # noqa: E402
BEAT_PRE = SUB_LEAD  # audio starts this long into the beat, so its first subtitle line can lead it
BEAT_TAIL = 0.25   # breathing room after each beat's audio (gap between beats = PRE + TAIL)
CUE_LEAD = 0.35    # visuals start this much before the cued phrase
LAG_TOLERANCE = 0.4


class NarratedScene(MovingCameraScene):
    EPISODE = None   # default: the episode folder holding the scene file (episodes/<ep>/scenes/x.py)

    def setup(self):
        self.camera.background_color = BG
        ep = ROOT / self.EPISODE if self.EPISODE else Path(inspect.getfile(type(self))).resolve().parents[1]
        self.episode_dir = ep
        self.manifest = json.loads((ep / "audio/manifest.json").read_text(encoding="utf-8"))
        align_path = ep / "audio/align.json"
        self.align = json.loads(align_path.read_text(encoding="utf-8")) if align_path.exists() else {}
        self.timings = []
        self.qa = {"cue_lag": [], "overrun": [], "overlap": [], "layout": []}
        self._beat = None
        self._seen_overlaps = set()
        # burned-in subtitles: one line at a time, switched by an updater as narration plays
        self.subs = VGroup()
        self.subs.is_subtitle = True
        self.subs.set_z_index(100)
        self._sub_cues = []
        self._sub_shown = None
        self.subs.add_updater(self._update_subs)
        self.add(self.subs)

    def _update_subs(self, m, dt):
        # Lines stay in the group and are shown by opacity: swapping children mid-play would leave
        # the old line in the renderer's per-play list of moving mobjects (drawn twice).
        t = self.renderer.time
        cue = next((c for c in self._sub_cues if c[0] <= t < c[1]), None)
        if cue is not self._sub_shown:
            if self._sub_shown is not None:
                self._sub_shown[2].set_opacity(0)
            if cue is not None:
                cue[2].set_opacity(1)
            self._sub_shown = cue

    def everything(self, *keep):
        """All on-screen mobjects except subtitles (and `keep`), e.g. for a full fade-out."""
        return Group(*[x for x in self.mobjects if x is not self.subs and x not in keep])

    # ---- narration sync ----
    @contextmanager
    def beat(self, bid):
        info = self.manifest[bid]
        t0 = self.renderer.time + BEAT_PRE   # audio start; phrase and subtitle times count from here
        self.add_sound(str(ROOT / info["file"]), time_offset=BEAT_PRE)
        self._beat = (bid, t0, info)
        for s, e, line in cue_times(info["text"], self.align.get(bid, {}).get("times"), info["duration"]):
            t = txt(line, "SUB", NEUTRAL)
            t.set_stroke(BG, 6, background=True).move_to([0, SUB_Y, 0])
            # same z as the holder: otherwise z-sorting puts the line before its (moving) parent and
            # Cairo bakes it into the static background, leaving the old line on screen.
            t.set_z_index(100).set_opacity(0)
            self.subs.add(t)
            self._sub_cues.append((t0 + s, t0 + e, t))
        if self.subs not in self.mobjects:
            self.add(self.subs)
        try:
            yield info["duration"]
        finally:
            elapsed = self.renderer.time - t0
            rest = info["duration"] + BEAT_TAIL - elapsed
            if rest > 0.02:
                self.wait(rest)
            elif -rest > LAG_TOLERANCE:
                self.qa["overrun"].append({"beat": bid, "seconds": round(-rest, 2)})
            self.timings.append({"beat": bid, "start": round(t0, 3), "audio": info["duration"],
                                 "end": round(self.renderer.time, 3)})
            self._check_layout(bid)
            self._beat = None

    def phrase_time(self, phrase):
        bid, t0, info = self._beat
        idx = info["text"].find(phrase)
        if idx < 0:
            raise KeyError(f"cue {phrase!r} not in beat {bid}")
        times = self.align.get(bid, {}).get("times")
        if times and len(times) == len(info["text"]):
            return t0 + times[idx]
        return t0 + info["duration"] * idx / max(len(info["text"]), 1)

    def cue(self, phrase, lead=CUE_LEAD):
        """Wait until `phrase` is about to be spoken in the current beat."""
        target = self.phrase_time(phrase) - lead
        rest = target - self.renderer.time
        if rest > 0.02:
            self.wait(rest)
        elif -rest > LAG_TOLERANCE:
            self.qa["cue_lag"].append({"beat": self._beat[0], "phrase": phrase, "seconds": round(-rest, 2),
                                       "at": round(self.renderer.time, 2)})

    def remaining(self):
        bid, t0, info = self._beat
        return max(0.0, t0 + info["duration"] - self.renderer.time)

    def play(self, *args, **kwargs):
        super().play(*args, **kwargs)
        self._check_overlap()

    # ---- checks (bible §9) ----
    @staticmethod
    def _texts_and_graphics(mobjects):
        texts, graphics = [], []
        for gi, top in enumerate(mobjects):
            text_ids = set()
            for sub in top.get_family():
                if isinstance(sub, (Text, MathTex)) and sub.get_fill_opacity() > 0.15:
                    texts.append((gi, sub))
                    text_ids.update(id(x) for x in sub.get_family())
            for sub in top.get_family():
                if id(sub) in text_ids or sub.submobjects or not isinstance(sub, VMobject) \
                        or getattr(sub, "backdrop", False):
                    continue
                if len(sub.points) == 0:
                    continue
                visible_fill = sub.get_fill_opacity() > 0.15
                visible_stroke = sub.get_stroke_opacity() > 0.15 and sub.get_stroke_width() > 0.5
                if visible_fill or visible_stroke:
                    graphics.append((gi, sub, visible_fill))
        return texts, graphics

    def _check_overlap(self):
        if self._beat is None:
            return
        texts, graphics = self._texts_and_graphics(self.mobjects)
        # a backdrop (e.g. an opaque panel) hides everything drawn before it
        backdrops = [(gi, sub) for gi, top in enumerate(self.mobjects) for sub in top.get_family()
                     if getattr(sub, "backdrop", False) and sub.get_fill_opacity() > 0.9]

        def hidden(gi_text, t, gi_other):
            for gb, bd in backdrops:
                if gi_other < gb <= gi_text and bd.get_left()[0] <= t.get_left()[0] and t.get_right()[0] <= bd.get_right()[0] \
                        and bd.get_bottom()[1] <= t.get_bottom()[1] and t.get_top()[1] <= bd.get_top()[1]:
                    return True
            return False

        def box(m, pad=-0.03):
            return (m.get_left()[0] - pad, m.get_right()[0] + pad, m.get_bottom()[1] - pad, m.get_top()[1] + pad)

        def label(m):
            return str(getattr(m, "text", None) or getattr(m, "tex_string", "?"))[:24]

        boxes = [(gi, t, box(t)) for gi, t in texts]
        hits = []
        for i, (gi, t, (l, r, b, tp)) in enumerate(boxes):
            if r <= l or tp <= b:
                continue
            for gj, u, (l2, r2, b2, t2) in boxes[i + 1:]:
                if gi == gj or hidden(gi, t, gj) or hidden(gj, u, gi):
                    continue
                w, h = min(r, r2) - max(l, l2), min(tp, t2) - max(b, b2)
                if w > 0 and h > 0 and w * h > 0.1 * min((r - l) * (tp - b), (r2 - l2) * (t2 - b2)):
                    hits.append(f"text {label(t)!r} × text {label(u)!r}")
            for gj, g, filled in graphics:
                if gj == gi or hidden(gi, t, gj):
                    continue
                pts = g.points[::3, :2]
                inside = (pts[:, 0] > l) & (pts[:, 0] < r) & (pts[:, 1] > b) & (pts[:, 1] < tp)
                if filled:
                    gl, gr, gb, gt = box(g, pad=0)
                    w, h = min(r, gr) - max(l, gl), min(tp, gt) - max(b, gb)
                    over = w > 0 and h > 0 and w * h > 0.2 * (r - l) * (tp - b)
                else:
                    over = bool(inside.any())
                if over:
                    hits.append(f"text {label(t)!r} × {type(g).__name__}")
                    break
        # text spilling out of the closed shape it sits on (same group)
        for gi, t, (l, r, b, tp) in boxes:
            c = t.get_center()
            for gj, g, filled in graphics:
                if gj != gi or not g.is_closed() or g.width > 4 or g.height > 2.5:
                    continue
                if g.get_left()[0] < c[0] < g.get_right()[0] and g.get_bottom()[1] < c[1] < g.get_top()[1]:
                    if l < g.get_left()[0] - 0.01 or r > g.get_right()[0] + 0.01:
                        hits.append(f"text {label(t)!r} spills out of its {type(g).__name__}")
                    break
        for h in hits:
            key = (self._beat[0], h)
            if key not in self._seen_overlaps:
                self._seen_overlaps.add(key)
                self.qa["overlap"].append({"beat": self._beat[0], "what": h, "at": round(self.renderer.time, 2)})

    def _check_layout(self, bid):
        sub_ids = {id(x) for x in self.subs.get_family()}
        frame = self.camera.frame
        cx, cy = frame.get_center()[:2]
        sx, sy = frame.width / 14.222, frame.height / 8.0
        x_lim, y_top, y_bot = SAFE_X * sx + 1e-3, TOP_Y * sy + 1e-3, CONTENT_BOTTOM * sy - 1e-3
        for m in self.mobjects:
            for sub in m.get_family():
                if not isinstance(sub, (Text, MathTex)) or sub.get_fill_opacity() < 0.05 or id(sub) in sub_ids:
                    continue
                l, r = sub.get_left()[0] - cx, sub.get_right()[0] - cx
                t, b = sub.get_top()[1] - cy, sub.get_bottom()[1] - cy
                if l < -x_lim or r > x_lim or t > y_top or b < y_bot:
                    label = getattr(sub, "text", None) or getattr(sub, "tex_string", "?")
                    self.qa["layout"].append({"beat": bid, "what": str(label)[:30]})

    def tear_down(self):
        out = self.episode_dir / "build/timings"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{type(self).__name__}.json").write_text(json.dumps(
            {"timings": self.timings, "qa": self.qa}, ensure_ascii=False, indent=1))
        n = {k: len(v) for k, v in self.qa.items()}
        print("QA", type(self).__name__, n)


_ = np
