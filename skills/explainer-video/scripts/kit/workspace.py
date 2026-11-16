"""Where things live.

SCRIPTS: this skill's `scripts/` folder (code only).
WS: the workspace — series settings, episodes, voice recordings, venvs, renders. It is
`EXPLAINER_HOME` if set, else the nearest folder at or above the current directory holding
`series/bible.md`, else `~/Documents/Video`.
"""
import os
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]


def find_workspace() -> Path:
    env = os.environ.get("EXPLAINER_HOME")
    if env:
        return Path(env).expanduser().resolve()
    here = Path.cwd().resolve()
    for d in (here, *here.parents):
        if (d / "series/bible.md").exists():
            return d
    default = Path.home() / "Documents/Video"
    if (default / "series/bible.md").exists():
        return default
    raise SystemExit("找不到工作區：請在含 series/bible.md 的資料夾執行，或設定 EXPLAINER_HOME")


WS = find_workspace()


def episode_title(ep: Path) -> str:
    """Display title of an episode: `episode.json` {"title"}, else the slug without its number."""
    import json
    meta = ep / "episode.json"
    if meta.exists():
        title = json.loads(meta.read_text(encoding="utf-8")).get("title")
        if title:
            return title
    return ep.name.split("-", 1)[-1].replace("-", " ").title()


def part_label(part: str) -> str:
    """part1 -> "Part 1"; anything else is kept as is."""
    import re
    m = re.fullmatch(r"part\s*(\d+)", part, re.I)
    return f"Part {m.group(1)}" if m else part


def output_paths(ep: Path, part: str) -> dict:
    """The output layout (one folder per paper; the videos on top, everything else in `_work`):

        output/<Title>/<Title> - Part 1.mp4
        output/<Title>/_work/Part 1.srt, Part 1.concat.txt, logs, ...
    """
    import re
    title = re.sub(r"[/:\\]", "-", episode_title(ep)).strip()
    label = part_label(part)
    folder = WS / "output" / title
    work = folder / "_work"
    return {"folder": folder, "work": work, "mp4": folder / f"{title} - {label}.mp4",
            "srt": work / f"{label}.srt", "concat": work / f"{label}.concat.txt"}
