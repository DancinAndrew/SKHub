"""Render one narration beat with several local TTS voices for side-by-side listening.

Usage (TTS venv, outside the sandbox: needs network for first download and the Apple GPU):
    ev samples episodes/001-attention 3-3 [qwen|kokoro|all]

Writes `samples/<beat>/<engine>-<voice>.wav` and a combined `samples/<beat>/all.m4a`
(each voice preceded by a short beep, in the order listed in `samples/<beat>/order.txt`).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import SCRIPTS, WS as ROOT  # noqa: E402,F401
QWEN_REPO = "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16"
QWEN_SPEAKERS = ["Vivian", "Serena", "Uncle_Fu"]
QWEN_INSTRUCT = "用平穩、清楚、親切的語氣，像在錄製知識型影片的旁白。"
KOKORO_REPO = "mlx-community/Kokoro-82M-bf16"
KOKORO_VOICES = ["zf_xiaobei", "zf_xiaoxiao", "zm_yunjian", "zm_yunxi"]


def save(path: Path, audio, sr: int) -> float:
    a = np.asarray(audio, dtype=np.float32).reshape(-1)
    sf.write(path, a, sr)
    return len(a) / sr


def run_qwen(text: str, out: Path) -> list[str]:
    from mlx_audio.tts.utils import load_model
    model = load_model(QWEN_REPO)
    made = []
    for spk in QWEN_SPEAKERS:
        t = time.time()
        res = list(model.generate_custom_voice(text=text, speaker=spk, language="Chinese", instruct=QWEN_INSTRUCT))
        audio = np.concatenate([np.asarray(r.audio) for r in res])
        sr = getattr(res[0], "sample_rate", None) or model.sample_rate
        dur = save(out / f"qwen3-{spk}.wav", audio, sr)
        print(f"qwen3 {spk:10s} {dur:5.1f}s audio, {time.time() - t:5.1f}s to generate", flush=True)
        made.append(f"qwen3-{spk}")
    return made


def run_kokoro(text: str, out: Path) -> list[str]:
    from mlx_audio.tts.utils import load_model
    model = load_model(KOKORO_REPO)
    made = []
    for v in KOKORO_VOICES:
        t = time.time()
        res = list(model.generate(text=text, voice=v, lang_code="z", speed=1.0))
        audio = np.concatenate([np.asarray(r.audio) for r in res])
        sr = getattr(res[0], "sample_rate", None) or 24000
        dur = save(out / f"kokoro-{v}.wav", audio, sr)
        print(f"kokoro {v:12s} {dur:5.1f}s audio, {time.time() - t:5.1f}s to generate", flush=True)
        made.append(f"kokoro-{v}")
    return made


def combine(out: Path, names: list[str]) -> None:
    beep = out / "_beep.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=880:duration=0.25",
                    "-af", "apad=pad_dur=0.6", "-ar", "24000", "-ac", "1", str(beep)], check=True)
    parts = []
    for n in names:
        parts += [beep, out / f"{n}.wav"]
    inputs = sum([["-i", str(p)] for p in parts], [])
    filt = "".join(f"[{i}:a]aresample=24000,aformat=channel_layouts=mono[a{i}];" for i in range(len(parts)))
    filt += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", filt, "-map", "[out]",
                    "-c:a", "aac", "-b:a", "128k", str(out / "all.m4a")], check=True)
    (out / "order.txt").write_text("\n".join(f"{i + 1}. {n}" for i, n in enumerate(names)) + "\n")
    beep.unlink()


def main() -> None:
    ep, beat = ROOT / sys.argv[1], sys.argv[2]
    which = sys.argv[3] if len(sys.argv) > 3 else "all"
    text = json.loads((ep / "audio/manifest.json").read_text(encoding="utf-8"))[beat]["text"]
    out = ROOT / "samples" / beat
    out.mkdir(parents=True, exist_ok=True)
    # current voice for reference
    cur = ep / "audio" / f"{beat}.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(cur), "-ar", "24000", str(out / "macos-Meijia.wav")],
                   check=True)
    names = ["macos-Meijia"]
    if which in ("qwen", "all"):
        names += run_qwen(text, out)
    if which in ("kokoro", "all"):
        names += run_kokoro(text, out)
    if which != "all":
        names = sorted(p.stem for p in out.glob("*.wav") if not p.stem.startswith("_"))
    combine(out, names)
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
