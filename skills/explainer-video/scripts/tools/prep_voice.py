"""Turn a reading of voice/錄音稿.md into clean reference clips for voice cloning.

Usage (main venv, outside the sandbox for the GPU):
    ev prep-voice voice/<recording>.m4a

1. Cleans the recording: mono 24 kHz, high-pass, loudness -18 LUFS. No denoising: on a quiet
   recording it only dulls the voice (afftdn cost 7-10 dB above 1 kHz, and the clone inherits that).
2. Transcribes it with local Whisper (sentence timestamps).
3. Finds each of the four script paragraphs in the transcript; cuts each one out with small
   margins as `voice/ref_<n>.wav`, with the script text (what was meant to be read) as the
   transcript, if the reading matched it closely.
Writes `voice/refs.json`: [{"file", "text", "seconds", "match"}], best match first.
"""
from __future__ import annotations

import difflib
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
DIGITS = str.maketrans("0123456789〇", "零一二三四五六七八九零")


def norm(s: str) -> str:
    s = S2T.convert(s).translate(DIGITS).replace("兩", "二")
    return "".join(ch.lower() for ch in s if re.match(r"\w", ch) and ch != "_")


def paragraphs() -> list[str]:
    text = (ROOT / "voice/錄音稿.md").read_text(encoding="utf-8")
    return [m.strip() for m in re.findall(r"\*\*第.段\*\*\n(.+)", text)]


def main() -> None:
    src = ROOT / sys.argv[1]
    clean = ROOT / "voice/_clean.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af",
                    "highpass=f=70,loudnorm=I=-18:TP=-2:LRA=7", "-ar", "24000", "-ac", "1", str(clean)],
                   check=True)
    res = mlx_whisper.transcribe(str(clean), path_or_hf_repo=MODEL, language="zh", word_timestamps=True,
                                 initial_prompt="以下是繁體中文的普通話朗讀，中間夾雜英文術語。")
    words = [(w["start"], w["end"], w["word"]) for seg in res["segments"] for w in seg.get("words", [])]
    heard = "".join(norm(w) for _, _, w in words)
    # char index in `heard` -> word index
    owner = [i for i, (_, _, w) in enumerate(words) for _ in norm(w)]
    refs = []
    for n, para in enumerate(paragraphs(), 1):
        target = norm(para)
        # best window of the same length (allow ±20%) by similarity — takes the last good reading if repeated
        best = None
        for L in (len(target), int(len(target) * 0.9), int(len(target) * 1.1)):
            for i in range(0, max(1, len(heard) - L + 1), 2):
                r = difflib.SequenceMatcher(None, target, heard[i:i + L], autojunk=False).ratio()
                if best is None or r >= best[0]:
                    best = (r, i, L)
        if best is None or best[0] < 0.6:
            print(f"paragraph {n}: not found")
            continue
        r, i, L = best
        w0, w1 = owner[i], owner[min(i + L, len(owner)) - 1]
        t0, t1 = max(0.0, words[w0][0] - 0.15), words[w1][1] + 0.25
        out = ROOT / f"voice/ref_{n}.wav"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t0:.2f}", "-to", f"{t1:.2f}",
                        "-i", str(clean), "-af", "afade=t=in:d=0.05,areverse,afade=t=in:d=0.08,areverse", str(out)],
                       check=True)
        refs.append({"file": str(out.relative_to(ROOT)), "text": para, "seconds": round(t1 - t0, 1),
                     "match": round(r, 3)})
        print(f"paragraph {n}: {t1 - t0:4.1f}s  match {r:.2f}")
    refs.sort(key=lambda x: -x["match"])
    (ROOT / "voice/refs.json").write_text(json.dumps(refs, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
