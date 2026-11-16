"""Align each narration beat's text to its audio, so cues land when words are actually spoken.

Usage:
    ev align episodes/001-attention

Runs local Whisper (mlx, cached large-v3-turbo) with word timestamps on every beat in
`audio/manifest.json`, matches the transcript to the script text character by character
(after Simplified→Traditional conversion and dropping punctuation), and writes
`audio/align.json`: {beat: [start_time_of_char_i for i in range(len(text))]}.
Must run outside a sandbox (needs the Apple GPU).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import mlx_whisper
import opencc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import SCRIPTS, WS as ROOT  # noqa: E402,F401
MODEL = "mlx-community/whisper-large-v3-turbo"
S2T = opencc.OpenCC("s2t")
KEEP = re.compile(r"[\w]", re.UNICODE)


def norm_chars(s: str) -> list[tuple[int, str]]:
    """(index in s, normalised char) for every letter/digit/CJK char in s."""
    return [(i, ch.lower()) for i, ch in enumerate(s) if KEEP.match(ch) and ch != "_"]


def transcribe_chars(wav: Path, prompt: str) -> list[tuple[str, float]]:
    res = mlx_whisper.transcribe(str(wav), path_or_hf_repo=MODEL, language="zh", word_timestamps=True,
                                 initial_prompt=prompt, condition_on_previous_text=False)
    out = []
    for seg in res["segments"]:
        for w in seg.get("words", []):
            word = S2T.convert(w["word"])
            chars = [c.lower() for c in word if KEEP.match(c) and c != "_"]
            if not chars:
                continue
            span = (w["end"] - w["start"]) / len(chars)
            out += [(c, w["start"] + k * span) for k, c in enumerate(chars)]
    return out


def align(text: str, heard: list[tuple[str, float]], duration: float) -> list[float]:
    src = norm_chars(text)
    a = [c for _, c in src]
    b = [c for c, _ in heard]
    times: list[float | None] = [None] * len(text)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            times[src[blk.a + k][0]] = heard[blk.b + k][1]
    # fill gaps by linear interpolation between known anchors (0 at start, duration at end)
    known = [(-1, 0.0)] + [(i, t) for i, t in enumerate(times) if t is not None] + [(len(text), duration)]
    filled = []
    j = 0
    for i in range(len(text)):
        while known[j + 1][0] < i:
            j += 1
        (i0, t0), (i1, t1) = known[j], known[j + 1]
        filled.append(times[i] if times[i] is not None else t0 + (t1 - t0) * (i - i0) / max(i1 - i0, 1))
    # keep monotone
    for i in range(1, len(filled)):
        filled[i] = max(filled[i], filled[i - 1])
    return [round(t, 3) for t in filled]


def speech_onsets(wav: Path) -> list[tuple[float, float]]:
    """(time sound resumes, length of the pause before it); the file start counts as a long pause."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", "silencedetect=n=-38dB:d=0.1",
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    out = [(float(e), float(d)) for e, d in re.findall(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", r.stderr)]
    return out if out and out[0][0] - out[0][1] < 0.01 else [(0.0, 9.0)] + out


SNAP_VERSION = 2


def snap_clause_starts(text: str, times: list[float], onsets: list[tuple[float, float]]) -> list[float]:
    """Whisper's word starts can sit up to ~0.5 s off; where a clause begins right after a pause,
    the pause's end is the exact moment speech resumes. Move the clause's first char there.
    A sentence starts after the sentence pause (the longest one nearby, synthesis puts ≥0.24 s
    there); a comma clause after the nearest pause."""
    times = list(times)
    used = set()
    prev = ""
    for i, ch in enumerate(text):
        if ch.isspace():
            continue
        if KEEP.match(ch) and (prev == "" or prev in "，。；：？！、"):
            sentence = prev == "" or prev in "。；？！"
            lo, hi = (-0.7, 0.6) if sentence else (-0.45, 0.3)
            cand = [(o, d) for o, d in onsets if o not in used and lo <= o - times[i] <= hi]
            if cand:
                o = max(cand, key=lambda c: c[1])[0] if sentence else min(cand, key=lambda c: abs(c[0] - times[i]))[0]
                used.add(o)
                times = [min(t, o) for t in times[:i]] + [o] + [max(t, o) for t in times[i + 1:]]
        prev = ch
    return [round(t, 3) for t in times]


def main() -> None:
    ep = ROOT / sys.argv[1]
    manifest = json.loads((ep / "audio/manifest.json").read_text(encoding="utf-8"))
    out_path = ep / "audio/align.json"
    cache = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    for bid, info in manifest.items():
        wav = ROOT / info["file"]
        key = hashlib.sha1(wav.read_bytes()).hexdigest()[:12]
        if cache.get(bid, {}).get("key") == key and cache[bid]["match"] >= 0.8:
            if cache[bid].get("snapped") != SNAP_VERSION:   # re-snap from Whisper's own times
                raw = cache[bid].get("whisper_times", cache[bid]["times"])
                cache[bid]["whisper_times"] = raw
                cache[bid]["times"] = snap_clause_starts(info["text"], raw, speech_onsets(wav))
                cache[bid]["snapped"] = SNAP_VERSION
                out_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            continue
        best = None
        for prompt in (info["text"], "以下是繁體中文的普通話旁白，中間夾雜英文術語。", None):
            heard = transcribe_chars(wav, prompt)
            ratio = difflib.SequenceMatcher(None, [c for _, c in norm_chars(info["text"])],
                                            [c for c, _ in heard], autojunk=False).ratio() if heard else 0.0
            if best is None or ratio > best[0]:
                best = (ratio, heard)
            if ratio >= 0.9:
                break
        ratio, heard = best
        raw = align(info["text"], heard, info["duration"])
        cache[bid] = {"key": key, "times": snap_clause_starts(info["text"], raw, speech_onsets(wav)),
                      "whisper_times": raw, "match": round(float(ratio), 3), "snapped": SNAP_VERSION}
        print(f"{bid:>5}  match {cache[bid]['match']:.2f}", flush=True)
        out_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    low = [b for b, v in cache.items() if v["match"] < 0.8]
    print("low-confidence beats:", low or "none")


if __name__ == "__main__":
    main()
