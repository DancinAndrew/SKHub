"""Summarise per-scene QA (cue lag, overrun, overlap, layout) recorded at render time.

Usage: ev qa episodes/001-attention part1
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import SCRIPTS, WS as ROOT  # noqa: E402,F401
ep = ROOT / sys.argv[1]
order = [l.split() for l in (ep / "scenes" / f"{sys.argv[2]}.txt").read_text().splitlines() if l.strip()]
for fname, scene in order:
    p = ep / "build/timings" / f"{scene}.json"
    if not p.exists():
        print(f"## {scene}: not rendered")
        continue
    qa = json.loads(p.read_text(encoding="utf-8")).get("qa", {})
    print(f"## {scene}  " + "  ".join(f"{k}={len(v)}" for k, v in qa.items()))
    for kind, items in qa.items():
        for it in items:
            print(f"  [{kind}] " + ", ".join(f"{k}={v}" for k, v in it.items()))
