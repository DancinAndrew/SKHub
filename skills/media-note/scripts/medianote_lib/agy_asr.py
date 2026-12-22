"""Transcribe audio by letting a Gemini model listen to it through the Antigravity CLI (`agy`).

This is the first-choice ASR backend; `asr.py` (local mlx-whisper) is the fallback.
Audio is cut into chunks so timestamps stay accurate and no answer is truncated.
agy prints the transcript to stdout; nothing is written by the model itself.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .common import MediaNoteError, file_fingerprint, fmt_ts, log, probe_duration, read_json, run, short_hash, write_json

AGY_MODEL = os.environ.get("MEDIANOTE_AGY_MODEL", "gemini-4-carbon-high")
CHUNK_S = float(os.environ.get("MEDIANOTE_AGY_CHUNK_S", "600"))
PARALLEL = max(1, int(os.environ.get("MEDIANOTE_AGY_PARALLEL", "3")))
CHUNK_TIMEOUT_S = float(os.environ.get("MEDIANOTE_AGY_TIMEOUT_S", "900"))
MIN_COVERAGE = 0.6   # last timestamp must reach this share of the chunk, or the chunk is treated as truncated
TS_LINE = re.compile(r"^\s*\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\]\s*(.*)$")

PROMPT = """請直接聽 ./{name} 這個音檔，輸出完整逐字稿。
規則：
- 逐字照說，不摘要、不省略、不潤飾；中文用台灣繁體，英文照原文，數字照講者唸法寫成阿拉伯數字。
- 每約 20–30 秒或換句時另起一行，每行開頭標這個音檔內的時間 [mm:ss]，時間從 [00:00] 起算。
- 聽不清楚的地方寫（聽不清），不要猜。
- 不要呼叫 Whisper 或任何轉錄程式、不要寫檔、不要加標題或說明，只印逐字稿本身。
{context}"""


def available() -> bool:
    return shutil.which("agy") is not None


def _context(title: str, terms: list[str]) -> str:
    lines = []
    if title:
        lines.append(f"背景：這段音訊出自「{title}」。")
    if terms:
        lines.append("可能出現的專有名詞（拼寫以此為準）：" + "、".join(terms[:60]))
    return "\n".join(lines)


def parse_transcript(text: str, chunk_start: float, chunk_end: float) -> list[dict[str, Any]]:
    """Turn `[mm:ss] text` lines into segments; untimed lines join the previous segment."""
    rows: list[list[Any]] = []
    for line in text.splitlines():
        match = TS_LINE.match(line)
        if match:
            h, m, s, body = match.groups()
            start = int(h or 0) * 3600 + int(m) * 60 + int(s)
            if body.strip():
                rows.append([start, body.strip()])
        elif rows and line.strip():
            rows[-1][1] += " " + line.strip()
    rows.sort(key=lambda r: r[0])
    segments = []
    for i, (start, body) in enumerate(rows):
        abs_start = chunk_start + start
        if abs_start >= chunk_end:
            continue
        nxt = chunk_start + rows[i + 1][0] if i + 1 < len(rows) else chunk_end
        segments.append({"start": float(abs_start), "end": float(max(min(nxt, chunk_end), abs_start + 0.5)),
                         "text": body, "backend": "agy"})
    return segments


def _call_agy(audio: Path, model: str, title: str, terms: list[str]) -> str:
    prompt = PROMPT.format(name=audio.name, context=_context(title, terms))
    try:
        proc = subprocess.run(["agy", "-p", prompt, "--model", model, "--output-format", "text",
                               "--print-timeout", f"{int(CHUNK_TIMEOUT_S)}s"],
                              cwd=audio.parent, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=CHUNK_TIMEOUT_S + 60, check=False)
    except subprocess.TimeoutExpired as exc:
        raise MediaNoteError(f"agy timed out on {audio.name}") from exc
    if proc.returncode != 0:
        raise MediaNoteError(f"agy failed on {audio.name}: {(proc.stderr or proc.stdout).strip()[-300:]}")
    return proc.stdout


def transcribe_file(src: Path, work: Path, *, title: str, terms: list[str], max_seconds: float | None,
                    model: str = AGY_MODEL) -> dict[str, Any]:
    """Same result shape as asr.transcribe_file; raises MediaNoteError so the caller can fall back."""
    if not available():
        raise MediaNoteError("agy is not on PATH")
    fingerprint = file_fingerprint(src)
    key = short_hash(fingerprint, "agy", model, title, "|".join(terms), str(max_seconds), str(CHUNK_S))
    cache = work / "asr" / f"{fingerprint}-{key}.json"
    if cache.exists():
        log(f"agy ASR cache hit: {src.name}")
        return read_json(cache)
    tmp = work / "asr" / f"agy-{fingerprint}"
    tmp.mkdir(parents=True, exist_ok=True)
    duration = probe_duration(src)
    if max_seconds:
        duration = min(duration, max_seconds)
    started = time.monotonic()
    bounds = []
    chunk_start = 0.0
    while chunk_start < duration - 0.5:
        bounds.append((chunk_start, min(duration, chunk_start + CHUNK_S)))
        chunk_start = bounds[-1][1]

    def one(index: int) -> list[dict[str, Any]]:
        start, end = bounds[index]
        audio = tmp / f"chunk{index:03d}.m4a"
        run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", str(src), "-t", str(end - start),
             "-vn", "-ac", "1", "-c:a", "aac", "-b:a", "64k", str(audio)], timeout=1800)
        log(f"agy ASR {src.name} {fmt_ts(start)}–{fmt_ts(end)} ({model})")
        part = parse_transcript(_call_agy(audio, model, title, terms), start, end)
        span = end - start
        reached = (part[-1]["start"] - start) if part else -1
        if not part or (span > 60 and reached < span * MIN_COVERAGE):
            raise MediaNoteError(f"agy transcript for {src.name} chunk {index} looks truncated "
                                 f"(last timestamp {fmt_ts(max(reached, 0))} of {fmt_ts(span)})")
        return part

    segments: list[dict[str, Any]] = []
    try:
        with ThreadPoolExecutor(max_workers=min(PARALLEL, len(bounds))) as pool:
            for part in pool.map(one, range(len(bounds))):
                segments += part
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    elapsed = time.monotonic() - started
    log(f"agy ASR done in {elapsed / 60:.1f} min ({duration / max(elapsed, 1):.1f}x realtime)")
    result = {"file": str(src), "duration": duration, "model": f"agy:{model}", "elapsed_s": round(elapsed, 1),
              "language_runs": [{"language": "auto", "start": 0.0, "end": None}], "segments": segments}
    return read_json(write_json(cache, result))
