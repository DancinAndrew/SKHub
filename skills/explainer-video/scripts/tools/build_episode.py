"""Render an episode part at 1080p30, join the scenes, and write CC subtitles.

Usage:
    ev build episodes/001-attention part1 [--only p1_s3]

Scene order comes from `<episode>/scenes/<part>.txt` (one "file.py SceneClass" per line).
Outputs `output/<Title>/<Title> - Part N.mp4`, and `Part N.srt` + `Part N.concat.txt` in
`output/<Title>/_work/` (see kit/workspace.py output_paths). The title comes from `<episode>/episode.json`.
Subtitle cues use the beat timings each scene records at render time.
"""
from __future__ import annotations

import argparse
import sys
import json
import os
import re
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import SCRIPTS, WS as ROOT, output_paths  # noqa: E402,F401
from kit.subtitles import cue_times  # noqa: E402
MAX_LINE = 16


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
              capture_output=True, text=True).stdout
    return float(out)


def width(s: str) -> float:
    """Display width: CJK counts 1, ASCII 0.5."""
    return sum(0.5 if ord(ch) < 128 else 1 for ch in s)


def split_long(clause: str) -> list[str]:
    """Split a clause wider than MAX_LINE at the most balanced allowed point (never inside an English word)."""
    if width(clause) <= MAX_LINE:
        return [clause]
    best, best_score = None, None
    for i in range(1, len(clause)):
        a, b = clause[i - 1], clause[i]
        if a.isascii() and b.isascii() and a != " " and b != " ":
            continue  # inside an English word
        left = clause[:i].rstrip()
        if width(left) > MAX_LINE:
            break
        score = abs(width(left) - width(clause[i:].lstrip())) - (2 if a in "「」 " or b in "「 " else 0)
        if best_score is None or score < best_score:
            best, best_score = i, score
    if best is None:
        return [clause]
    return [clause[:best].rstrip()] + split_long(clause[best:].lstrip())


def chunks(text: str) -> list[str]:
    """Narration -> subtitle cues: lines ≤ MAX_LINE wide, broken at punctuation first; 2 lines per cue."""
    clauses = [c for c in re.split(r"(?<=[，。；：？！、])", text) if c.strip()]
    lines, cur = [], ""
    for c in clauses:
        for piece in split_long(c.strip()):
            if cur and width(cur) + width(piece) <= MAX_LINE:
                cur += piece
            else:
                if cur:
                    lines.append(cur)
                cur = piece
    if cur:
        lines.append(cur)
    lines = [ln.rstrip("，、") for ln in lines]
    return ["\n".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]


def ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("part")
    ap.add_argument("--only", nargs="*", default=None, help="re-render only these scene files (stems)")
    args = ap.parse_args()
    ep = ROOT / args.episode
    media = ROOT / "media" / ep.name   # per episode: scene file names repeat across episodes
    order = [line.split() for line in (ep / "scenes" / f"{args.part}.txt").read_text().splitlines() if line.strip()]
    env = {**os.environ, "PATH": "/Library/TeX/texbin:" + os.environ["PATH"],
           "PYTHONPATH": os.pathsep.join(filter(None, [str(SCRIPTS), os.environ.get("PYTHONPATH")])),
           "EXPLAINER_HOME": str(ROOT)}
    manifest = json.loads((ep / "audio/manifest.json").read_text(encoding="utf-8"))
    align_path = ep / "audio/align.json"
    align = json.loads(align_path.read_text(encoding="utf-8")) if align_path.exists() else {}

    for fname, scene in order:
        if args.only is not None and Path(fname).stem not in args.only:
            continue
        print(f"== rendering {scene}", flush=True)
        run([str(ROOT / ".venv/bin/manim"), "-qh", "--frame_rate", "30", "--disable_caching", "--media_dir", str(media),
             str(ep / "scenes" / fname), scene], cwd=ROOT, env=env, stdout=subprocess.DEVNULL)

    paths = output_paths(ep, args.part)
    paths["work"].mkdir(parents=True, exist_ok=True)
    concat = paths["concat"]
    srt, offset, n = [], 0.0, 1
    lines = []
    for fname, scene in order:
        mp4 = media / "videos" / Path(fname).stem / "1080p30" / f"{scene}.mp4"
        lines.append(f"file '{mp4}'")
        timing = json.loads((ep / "build/timings" / f"{scene}.json").read_text(encoding="utf-8"))
        for b in timing["timings"]:
            info = manifest[b["beat"]]
            times = align.get(b["beat"], {}).get("times")
            for s, e, line in cue_times(info["text"], times, info["audio"] if "audio" in info else info["duration"]):
                srt.append(f"{n}\n{ts(offset + b['start'] + s)} --> {ts(offset + b['start'] + e)}\n{line}\n")
                n += 1
        offset += duration(mp4)
    concat.write_text("\n".join(lines) + "\n")
    final = paths["mp4"]
    # each scene's audio ends at its last beat, ~1 s before its video does; copying would leave
    # timestamp gaps that some players close up (audio then runs ahead), so fill them with silence
    run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c:v", "copy",
         "-af", "aresample=async=1:first_pts=0", "-c:a", "aac", "-b:a", "192k", str(final)])
    paths["srt"].write_text("\n".join(srt), encoding="utf-8")
    d = duration(final)
    print(f"{final.relative_to(ROOT)}  {int(d // 60)}:{int(d % 60):02d}  ({n - 1} subtitle cues)")


if __name__ == "__main__":
    main()
