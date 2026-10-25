"""Delete large downloaded media from the cache once a note is done; keep transcripts, metadata and contact sheets."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from . import common
from .common import MediaNoteError, log

MEDIA_DIRS = ("video", "audio", "frames/thumbs", "asr")
MEDIA_SUFFIXES = (".mp4", ".mkv", ".webm", ".mov", ".m4a", ".mp3", ".aac", ".opus", ".ogg", ".wav", ".flac", ".part", ".ytdl")


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _newest_mtime(path: Path) -> float:
    if path.is_file():
        return path.stat().st_mtime
    times = [p.stat().st_mtime for p in path.rglob("*") if p.is_file()]
    return max(times) if times else path.stat().st_mtime


def _open_files(paths: list[Path]) -> set[Path]:
    """Files some process still has open (a download or ASR in progress); best effort via lsof."""
    lsof = shutil.which("lsof")
    files = [p for path in paths for p in ([path] if path.is_file() else path.rglob("*"))
             if p.is_file() and p.suffix.lower() in MEDIA_SUFFIXES]
    if not lsof or not files:
        return set()
    proc = subprocess.run([lsof, "-Fn", "--", *map(str, files)], capture_output=True, text=True, check=False)
    return {Path(line[1:]).resolve() for line in proc.stdout.splitlines() if line.startswith("n")}


def _targets(work: Path) -> list[Path]:
    found = [work / name for name in MEDIA_DIRS if (work / name).exists()]
    found += [p for p in work.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_SUFFIXES]
    return found


def _inside_cache(path: Path) -> Path:
    root = common.CACHE_ROOT.expanduser().resolve()
    resolved = path.expanduser().resolve()
    if resolved == root or root not in resolved.parents:
        raise MediaNoteError(f"Refusing to clean {resolved}: only work directories inside {root} can be cleaned.")
    if resolved.parent != root:
        raise MediaNoteError(f"Refusing to clean {resolved}: pass a work_dir directly under {root}.")
    return resolved


def clean(works: list[Path], min_age_hours: float = 0.0, dry_run: bool = False) -> dict[str, Any]:
    """Remove downloaded video/audio, 1 fps thumbnails and ASR scratch audio from the given work directories."""
    cutoff = time.time() - min_age_hours * 3600
    removed, skipped, freed = [], [], 0
    for work in works:
        work = _inside_cache(work)
        if not work.is_dir():
            skipped.append({"path": str(work), "reason": "not a directory"})
            continue
        targets = _targets(work)
        busy = _open_files(targets)
        for target in targets:
            files = [target] if target.is_file() else [p for p in target.rglob("*") if p.is_file()]
            if any(f.resolve() in busy for f in files):
                skipped.append({"path": str(target), "reason": "open by another process"})
                continue
            if min_age_hours and _newest_mtime(target) > cutoff:
                skipped.append({"path": str(target), "reason": f"modified within {min_age_hours:g} h"})
                continue
            size = _size(target)
            if not dry_run:
                shutil.rmtree(target) if target.is_dir() else target.unlink()
            removed.append({"path": str(target), "bytes": size})
            freed += size
    if removed:
        log(f"{'would free' if dry_run else 'freed'} {freed / 1024 ** 2:.0f} MiB from {len(removed)} item(s)")
    return {"dry_run": dry_run, "removed": removed, "skipped": skipped, "freed_bytes": freed,
            "freed_mib": round(freed / 1024 ** 2, 1),
            "kept": "transcript.md/json, subs, info.json, frames/candidates.json and contact sheets"}


def all_work_dirs() -> list[Path]:
    root = common.CACHE_ROOT.expanduser()
    return sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
