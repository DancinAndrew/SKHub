"""Sentence-level Qwen3-TTS with automatic take selection and levelling (runs in .venv-tts).

    .venv-tts/bin/python <skill>/scripts/tools/tts_qwen.py jobs.json  (called by narrate.py)
jobs.json: {"voice": {...series/voice.json...},
            "jobs": [{"spoken": text for TTS, "display": script text, "out": "/abs/beat.wav"}, ...]}

Per beat:
1. Split into sentences (。？！；).
2. For each sentence, synthesise up to N takes at lower temperature; transcribe each take with
   local Whisper and keep the one that best matches the script (ties: closest to target rate).
3. Trim edge silence, time-stretch toward the target speaking rate (pitch-preserving atempo,
   clamped), and gain-match every sentence to the same loudness.
4. Join with fixed pauses, then level the whole beat to the delivery loudness.
Writes the beat WAV (48 kHz mono) and `<beat>.takes.json` (scores per sentence).
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import mlx_whisper
import numpy as np
import opencc
import soundfile as sf
from mlx_audio.tts.utils import load_model

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import WS  # noqa: E402

WHISPER = "mlx-community/whisper-large-v3-turbo"
S2T = opencc.OpenCC("s2t")
KEEP = re.compile(r"\w", re.UNICODE)
SENT_END = "。？！；"
PAUSE = {"。": 0.34, "？": 0.38, "！": 0.34, "；": 0.24}


DIGITS = str.maketrans("0123456789〇", "零一二三四五六七八九零")


def norm(s: str) -> str:
    """Compare in one script: Traditional, lowercase, digits as Chinese numerals, no punctuation."""
    s = S2T.convert(s).translate(DIGITS).replace("兩", "二")
    return "".join(ch.lower() for ch in s if KEEP.match(ch) and ch != "_")


def syllables(s: str) -> float:
    n = sum(1 for ch in s if "\u4e00" <= ch <= "\u9fff")
    for w in re.findall(r"[A-Za-z]+", s):
        n += max(1, len(re.findall(r"[aeiouyAEIOUY]+", w)))
    return n + len(re.findall(r"\d", s)) * 0.8


def split_sentences(spoken: str, display: str) -> list[tuple[str, str]]:
    """Split both versions in step (they differ only by lexicon substitutions)."""
    def cut(s):
        out, start = [], 0
        for i, ch in enumerate(s):
            if ch in SENT_END:
                out.append(s[start:i + 1])
                start = i + 1
        if s[start:].strip():
            out.append(s[start:])
        return out
    a, b = cut(spoken), cut(display)
    if len(a) != len(b):
        return [(spoken, display)]
    return list(zip(a, b))


def ff(*args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def measure_lufs(path: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else -23.0


def trim(src: Path, dst: Path) -> float:
    ff("-i", str(src), "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,"
       "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse", "-ar", "48000", "-ac", "1",
       str(dst))
    return sf.info(str(dst)).duration


def score_take(path: Path, display: str, target_rate: float) -> tuple[float, float, float]:
    heard = mlx_whisper.transcribe(str(path), path_or_hf_repo=WHISPER, language="zh",
                                   initial_prompt="以下是繁體中文的普通話旁白，中間夾雜英文術語。",
                                   condition_on_previous_text=False)["text"]
    match = difflib.SequenceMatcher(None, norm(display), norm(heard), autojunk=False).ratio()
    rate = syllables(display) / max(sf.info(str(path)).duration, 0.1)
    return match, rate, match - 0.15 * abs(rate / target_rate - 1)


def synth(model, v: dict, s: dict, text: str):
    """One take. engine "qwen3" = CustomVoice preset speaker; "qwen3-clone" = Base model cloning
    the voice in v["ref_audio"] (its exact transcript in v["ref_text"])."""
    common = dict(temperature=s.get("temperature"), top_p=s.get("top_p"), top_k=s.get("top_k"),
                  repetition_penalty=s.get("repetition_penalty"))
    if v["engine"] == "qwen3-clone":
        ref = Path(v["ref_audio"])
        ref = ref if ref.is_absolute() else WS / ref
        return list(model.generate(text=text, ref_audio=str(ref), ref_text=v["ref_text"], lang_code="chinese",
                                   **common))
    return list(model.generate_custom_voice(text=text, speaker=v["speaker"], language=v["language"],
                                            instruct=v["instruct"], **common))


def main() -> None:
    spec = json.loads(open(sys.argv[1], encoding="utf-8").read())
    v = spec["voice"]
    s = v.get("sampling", {})
    target_rate = v.get("target_rate", 4.3)
    takes_max = v.get("takes", 3)
    loud_sentence, loud_beat = v.get("sentence_lufs", -20.0), v.get("beat_lufs", -16.0)
    model = load_model(v["model"])
    tmp = Path(tempfile.mkdtemp(prefix="tts_"))
    for job in spec["jobs"]:
        out = Path(job["out"])
        report, pieces = [], []
        for k, (spoken, display) in enumerate(split_sentences(job["spoken"], job["display"])):
            best = None
            for t in range(takes_max):
                res = synth(model, v, s, spoken)
                audio = np.concatenate([np.asarray(r.audio, dtype=np.float32).reshape(-1) for r in res])
                sr = getattr(res[0], "sample_rate", None) or model.sample_rate
                raw = tmp / f"{out.stem}_{k}_{t}_raw.wav"
                sf.write(raw, audio, sr)
                clip = tmp / f"{out.stem}_{k}_{t}.wav"
                trim(raw, clip)
                match, rate, sc = score_take(clip, display, target_rate)
                if best is None or sc > best[0]:
                    best = (sc, match, rate, clip)
                if match >= 0.93 and abs(rate / target_rate - 1) < 0.15:
                    break
            _, match, rate, clip = best
            # speed toward target (pitch preserved), then gain-match loudness
            tempo = float(np.clip(rate and target_rate / rate, 0.88, 1.15))
            tempo = 1.0 if abs(tempo - 1) < 0.03 else tempo
            shaped = tmp / f"{out.stem}_{k}_shaped.wav"
            ff("-i", str(clip), "-af", f"atempo={tempo:.4f}", "-ar", "48000", str(shaped))
            gain = loud_sentence - measure_lufs(shaped)
            level = tmp / f"{out.stem}_{k}_level.wav"
            ff("-i", str(shaped), "-af", f"volume={gain:.2f}dB", "-ar", "48000", str(level))
            pieces.append((level, PAUSE.get(display.strip()[-1:], 0.3)))
            report.append({"k": k, "takes": t + 1, "match": round(match, 3), "rate": round(rate, 2),
                           "tempo": round(tempo, 3), "text": display[:24]})
        # join with fixed pauses, light compression, then deliver at beat loudness
        joined = np.concatenate([np.concatenate([sf.read(str(p))[0].astype(np.float32),
                                                 np.zeros(int(48000 * pause), np.float32)])
                                 for p, pause in pieces[:-1]] + [sf.read(str(pieces[-1][0]))[0].astype(np.float32)])
        pre = tmp / f"{out.stem}_joined.wav"
        sf.write(pre, joined, 48000)
        comp = tmp / f"{out.stem}_comp.wav"
        post = v.get("post_filter")  # narration mastering EQ (series/voice.json), applied before levelling
        chain = (post + ",") if post else ""
        ff("-i", str(pre), "-af", chain + "acompressor=threshold=-24dB:ratio=2.5:attack=8:release=180:makeup=1", str(comp))
        gain = loud_beat - measure_lufs(comp)
        ff("-i", str(comp), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89", "-ar", "48000", "-ac", "1", str(out))
        out.with_suffix(".takes.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        worst = min(r["match"] for r in report)
        print(f"{out.stem}: {len(report)} sentences, {sum(r['takes'] for r in report)} takes, worst match {worst:.2f}",
              flush=True)


if __name__ == "__main__":
    main()
