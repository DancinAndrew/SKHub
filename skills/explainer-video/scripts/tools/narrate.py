"""Generate per-beat narration audio from an episode script.

Usage:
    ev narrate episodes/001-attention --beats 0-1:5-5 [--redo 3-3 3-6]

Reads `03_script.md`, applies `series/pronunciation.md`, synthesises each beat with the
voice in `series/voice.json`, and writes `audio/<beat>.wav` plus `audio/manifest.json`
({beat: {"file", "duration", "text"}}). Audio is cached by text + voice settings;
`--redo` forces fresh takes (TTS is not deterministic, so a redo can fix a bad take).

Engines:
- "qwen3-clone" / "qwen3": Qwen3-TTS (Base voice cloning / CustomVoice) via mlx-audio in the
  workspace's `.venv-tts` (tools/tts_qwen.py). Needs the Apple GPU, so run outside a sandbox.
- "macos": the built-in `say` command (fallback).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import SCRIPTS, WS as ROOT  # noqa: E402,F401
VOICE = json.loads((ROOT / "series/voice.json").read_text(encoding="utf-8"))


def parse_beats(script: Path) -> dict[str, str]:
    text = script.read_text(encoding="utf-8")
    beats: dict[str, str] = {}
    for m in re.finditer(r"^### (\d+-\d+)[^\n]*\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M):
        narr = re.search(r"\*\*旁白\*\*：(.+)", m.group(2))
        if narr:
            beats[m.group(1)] = narr.group(1).strip()
    return beats


def load_lexicon() -> list[tuple[str, str]]:
    """(text, what to send to TTS) pairs from series/pronunciation.md, in file order.

    Reads every table whose header has 原文 plus 念法 (the English-term table) or 替換成 (the
    user's correction log: | 日期 | 集數 | 原文 | … | 替換成 |). Other tables are ignored.
    """
    rows, header = [], None
    for line in (ROOT / "series/pronunciation.md").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if set("".join(cells)) <= set("-: "):
            continue
        if header is None:
            header = cells
            continue
        target = "念法" if "念法" in header else "替換成" if "替換成" in header else None
        if "原文" in header and target and len(cells) == len(header) and cells[header.index("原文")]:
            rows.append((cells[header.index("原文")], cells[header.index(target)]))
    return rows


def beat_key(b: str) -> tuple[int, int]:
    s, n = b.split("-")
    return int(s), int(n)


def digest(text: str) -> str:
    """Cache key: text + voice settings + the reference recording's content (if cloning)."""
    ref = VOICE.get("ref_audio")
    ref_hash = hashlib.sha1((ROOT / ref).read_bytes()).hexdigest() if ref else ""
    return hashlib.sha1((json.dumps(VOICE, sort_keys=True) + "|" + ref_hash + "|" + text).encode()).hexdigest()[:12]


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def synth_macos(jobs: list[tuple[str, str, Path]]) -> None:
    for text, _, out in jobs:
        aiff = out.with_suffix(".aiff")
        subprocess.run(["say", "-v", VOICE.get("speaker", "Meijia"), "-r", str(VOICE.get("rate", 140)), "-o", str(aiff),
                        text], check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(aiff), "-ar", "48000", "-ac", "1", str(out)],
                       check=True)
        aiff.unlink()


def synth_qwen(jobs: list[tuple[str, str, Path]]) -> None:
    """Sentence-level synthesis with take selection and levelling (see tools/tts_qwen.py)."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"voice": VOICE, "jobs": [{"spoken": sp, "display": d, "out": str(o)} for sp, d, o in jobs]},
                  f, ensure_ascii=False)
    subprocess.run([str(ROOT / ".venv-tts/bin/python"), str(SCRIPTS / "tools/tts_qwen.py"), f.name], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--beats", default=None, help="inclusive range like 0-1:5-5")
    ap.add_argument("--redo", nargs="*", default=[], help="beats to re-synthesise even if cached")
    args = ap.parse_args()
    ep = ROOT / args.episode
    beats = parse_beats(ep / "03_script.md")
    if args.beats:
        lo, hi = (beat_key(x) for x in args.beats.split(":"))
        beats = {k: v for k, v in beats.items() if lo <= beat_key(k) <= hi}
    lexicon = load_lexicon()
    audio = ep / "audio"
    audio.mkdir(exist_ok=True)
    manifest_path = audio / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    jobs, spoken_of = [], {}
    for bid, text in sorted(beats.items(), key=lambda kv: beat_key(kv[0])):
        spoken = text
        for src, dst in lexicon:
            spoken = spoken.replace(src, dst)
        out = audio / f"{bid}.wav"
        stamp = out.with_suffix(".sha")
        spoken_of[bid] = (spoken, out, stamp)
        if bid in args.redo or not (out.exists() and stamp.exists() and stamp.read_text() == digest(spoken)):
            jobs.append((spoken, text, out))
    if jobs:
        print(f"synthesising {len(jobs)} beats with {VOICE['engine']} / {VOICE.get('speaker')}", flush=True)
        (synth_qwen if VOICE["engine"].startswith("qwen3") else synth_macos)(jobs)
    for bid, text in sorted(beats.items(), key=lambda kv: beat_key(kv[0])):
        spoken, out, stamp = spoken_of[bid]
        stamp.write_text(digest(spoken))
        dur = duration(out)
        manifest[bid] = {"file": str(out.relative_to(ROOT)), "duration": round(dur, 3), "text": text}
        print(f"{bid:>5}  {dur:6.1f}s  {len(text):4d} 字")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    total = sum(v["duration"] for k, v in manifest.items() if k in beats)
    print(f"total {total / 60:.1f} min")


if __name__ == "__main__":
    main()
