"""Per-sentence voice QC: loudness, speaking rate, and how the first sentence compares.

Usage: ev voice-qc episodes/001-attention [--beats 0-1:5-5]

Uses `audio/align.json` (char start times) to cut each beat into sentences, then reports
per-sentence loudness (LUFS, ffmpeg ebur128) and rate (syllables/s; CJK char = 1, each
English word ≈ its vowel groups). Prints spread across the episode and flags outliers.
"""
from __future__ import annotations

import json
import re
import statistics as st
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import SCRIPTS, WS as ROOT  # noqa: E402,F401
SENT_END = "。？！；"


def syllables(s: str) -> float:
    n = sum(1 for ch in s if "\u4e00" <= ch <= "\u9fff")
    for w in re.findall(r"[A-Za-z]+", s):
        n += max(1, len(re.findall(r"[aeiouyAEIOUY]+", w)))
    n += len(re.findall(r"\d", s)) * 0.8
    return n


def sentences(text: str) -> list[tuple[int, int]]:
    out, start = [], 0
    for i, ch in enumerate(text):
        if ch in SENT_END:
            out.append((start, i + 1))
            start = i + 1
    if start < len(text) and text[start:].strip():
        out.append((start, len(text)))
    return out


def lufs(wav: Path, t0: float, t1: float) -> float | None:
    if t1 - t0 < 0.4:
        return None
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(wav),
                        "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def main() -> None:
    ep = ROOT / sys.argv[1]
    man = json.loads((ep / "audio/manifest.json").read_text(encoding="utf-8"))
    al = json.loads((ep / "audio/align.json").read_text(encoding="utf-8"))
    rows = []
    for bid, info in man.items():
        times = al[bid]["times"]
        text = info["text"]
        for k, (a, b) in enumerate(sentences(text)):
            t0 = times[a]
            t1 = times[b] if b < len(text) else info["duration"]
            if t1 - t0 < 0.3:
                continue
            rate = syllables(text[a:b]) / (t1 - t0)
            rows.append({"beat": bid, "k": k, "rate": rate, "lufs": lufs(ROOT / info["file"], t0, t1),
                         "text": text[a:b][:18]})
    rates = [r["rate"] for r in rows]
    louds = [r["lufs"] for r in rows if r["lufs"] is not None]
    first = [r["rate"] for r in rows if r["k"] == 0]
    rest = [r["rate"] for r in rows if r["k"] > 0]
    print(f"sentences {len(rows)}")
    print(f"rate  syl/s   mean {st.mean(rates):.2f}  sd {st.pstdev(rates):.2f}  min {min(rates):.2f}  max {max(rates):.2f}")
    print(f"      first sentence of beat {st.mean(first):.2f}  vs others {st.mean(rest):.2f}")
    print(f"loud  LUFS    mean {st.mean(louds):.1f}  sd {st.pstdev(louds):.1f}  min {min(louds):.1f}  max {max(louds):.1f}")
    mr, ml = st.mean(rates), st.mean(louds)
    out = [r for r in rows if abs(r["rate"] - mr) > 0.18 * mr or (r["lufs"] is not None and abs(r["lufs"] - ml) > 3)]
    print(f"outliers ({len(out)}):")
    for r in out[:25]:
        print(f"  {r['beat']:>5}#{r['k']}  rate {r['rate']:.2f}  lufs {r['lufs'] if r['lufs'] is None else round(r['lufs'], 1)}  {r['text']}")


if __name__ == "__main__":
    main()
