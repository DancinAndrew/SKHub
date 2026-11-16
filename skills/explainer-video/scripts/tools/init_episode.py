"""Create an episode folder, or add a part to one, from the skill's templates.

Usage:
    ev init 002-bert "BERT"                                  # new episode; the title names output/<title>/
    ev init 001-attention --part part2                    # new part of an existing episode

New episode: episodes/<slug>/{episode.json, 01_brief.md, 03_script.md, scenes/}. `title` in episode.json
names the output folder (output/<title>/), so use the paper's title.
New part: episodes/<slug>/04_storyboard_<part>.md and scenes/<part>.txt (scene list, empty).
Never overwrites an existing file.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/: the kit package
from kit.workspace import WS as ROOT  # noqa: E402

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"


def write_new(path: Path, text: str) -> None:
    if path.exists():
        print(f"exists, kept: {path.relative_to(ROOT)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"created: {path.relative_to(ROOT)}")


def fill(name: str, **values: str) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", help="NNN-short-name, e.g. 002-bert")
    ap.add_argument("title", nargs="?", default=None)
    ap.add_argument("--part", default=None, help="add a part (e.g. part2) to an existing episode")
    args = ap.parse_args()
    if not re.fullmatch(r"\d{3}-[a-z0-9-]+", args.slug):
        sys.exit("slug 要像 002-bert：三位數集數、連字號、小寫英數")
    ep = ROOT / "episodes" / args.slug
    num = args.slug[:3]
    if args.part:
        if not ep.exists():
            sys.exit(f"沒有這一集：{ep.relative_to(ROOT)}")
        write_new(ep / f"04_storyboard_{args.part}.md", fill("storyboard.md", num=num, part=args.part))
        write_new(ep / "scenes" / f"{args.part}.txt", "")
        return
    if ep.exists():
        sys.exit(f"已經存在：{ep.relative_to(ROOT)}（要加分集請用 --part）")
    title = args.title or args.slug[4:]
    write_new(ep / "episode.json", json.dumps({"title": title}, ensure_ascii=False, indent=1) + "\n")
    write_new(ep / "01_brief.md", fill("brief.md", num=num, title=title))
    write_new(ep / "03_script.md", fill("script.md", num=num, title=title))
    (ep / "scenes").mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    main()
