"""Measure when burned-in subtitles actually change versus when speech resumes, in the final video.

Usage:
    ev sync "output/Attention Is All You Need/Attention Is All You Need - Part 1.mp4"

Finds subtitle changes (frame differences in the subtitle band) and speech onsets (end of each
pause in the audio), pairs every onset with the nearest change, and prints the lead per scene.
Target (bible §6): each line appears ~0.2 s before its speech, i.e. a median near -0.20.
A median at or above 0 means subtitles read as late; also check that it is the same in every
scene (a drift across scenes means the audio and video went out of step at the joins).
Onsets in the middle of a line (short pauses) have no matching change; they show up as
outliers around -0.5 and can be ignored.
"""
from __future__ import annotations

import re
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import WS as ROOT  # noqa: E402


def ff(args: list[str]) -> str:
    return subprocess.run(["ffmpeg", "-hide_banner", *args, "-f", "null", "-"], capture_output=True, text=True).stderr


def main() -> None:
    video = ROOT / sys.argv[1]
    changes = [float(x) for x in re.findall(r"pts_time:([\d.]+)", ff(
        ["-i", str(video), "-an", "-vf", r"crop=iw:ih*0.13:0:ih*0.86,select='gt(scene\,0.004)',showinfo"]))]
    onsets = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", ff(
        ["-i", str(video), "-vn", "-af", "silencedetect=n=-38dB:d=0.12"]))]
    concat = video.parent / "_work" / (video.stem.rsplit(" - ", 1)[-1] + ".concat.txt")
    bounds = [0.0]
    if concat.exists():
        for line in concat.read_text().splitlines():
            p = line.split("'")[1]
            d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                               capture_output=True, text=True).stdout
            bounds.append(bounds[-1] + float(d))
    else:
        bounds.append(float("inf"))
    per: dict[int, list[float]] = {}
    for t in onsets:
        near = [x for x in changes if -0.8 < x - t < 0.5]
        if near:
            x = min(near, key=lambda c: abs(c - t))
            s = next((i for i in range(len(bounds) - 1) if bounds[i] <= t < bounds[i + 1]), len(bounds) - 2)
            per.setdefault(s, []).append(x - t)
    allv = sorted(v for vs in per.values() for v in vs)
    if not allv:
        sys.exit("no subtitle changes matched to speech onsets")
    for s, vs in sorted(per.items()):
        print(f"scene {s}: n={len(vs):3d}  median {statistics.median(vs):+.2f} s")
    print(f"all: n={len(allv)}  median {statistics.median(allv):+.2f}  p10 {allv[len(allv) // 10]:+.2f}  "
          f"p90 {allv[9 * len(allv) // 10]:+.2f}  late(>+0.02) {sum(v > 0.02 for v in allv)}")


if __name__ == "__main__":
    main()
