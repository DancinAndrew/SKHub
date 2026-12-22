#!/usr/bin/env python3
"""Install the reviewed manifest; never copy skill bodies or overwrite user files.

All three tools get the same skills. Links that point into SKHub but are no longer in the plan
(deleted, disabled or renamed skills) are removed; nothing else in the skill folders is touched.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = {"codex": ".agents/skills", "claude": ".claude/skills", "antigravity": ".gemini/config/skills"}
# SKHub installation roots and the legacy Codex directory.
SKILL_DIRS = [".codex/skills", *PLATFORMS.values()]
# Entries the platforms keep beside personal skills; SKHub never reports or touches them.
PLATFORM_MANAGED = {".claude/skills": {"synced"}}


class Conflict(ValueError):
    pass


def inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def moved_checkout_link(path: Path, root: Path, source: Path) -> bool:
    """Is path a dangling link to source's place in an earlier location of this checkout?

    Moving the repository leaves absolute links aimed at the old path. Their targets are gone,
    so they hold no personal content, and they name the same repository-relative file, so
    repointing them is safe. Live links and links to any other path remain conflicts.
    """
    if not path.is_symlink() or path.exists():
        return False
    try:
        tail = source.relative_to(root).parts
    except ValueError:
        return False
    target = Path(os.readlink(path)).parts
    return len(target) > len(tail) and target[-len(tail):] == tail


def read_manifest(root: Path) -> dict:
    data = json.loads((root / "manifest.json").read_text())
    if data.get("schema") != 1:
        raise Conflict("Unsupported manifest schema")
    seen = set()
    for item in data["skills"] + data.get("local_skills", []) + data.get("external_skills", []):
        name = item["name"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or name in seen:
            raise Conflict(f"Invalid or duplicate skill name: {name}")
        seen.add(name)
        if name in data["retired"]:
            raise Conflict(f"Retired skill cannot be installed: {name}")
        if item in data.get("external_skills", []):
            if not item["platforms"] or not set(item["platforms"]) <= PLATFORMS.keys():
                raise Conflict(f"Invalid external platforms: {name}")
        elif sorted(item["platforms"]) != sorted(PLATFORMS):
            raise Conflict(f"Skill must install to Codex, Claude and Antigravity: {name}")
        if not isinstance(item.get("enabled", True), bool):
            raise Conflict(f"enabled must be true or false: {name}")
        if "source" in item:
            source = root / item["source"]
            if not inside(source, root) or Path(item["source"]).is_absolute():
                raise Conflict(f"Source escapes SKHub: {name}")
    actual = {p.name for p in (root / "skills").iterdir() if p.is_dir()}
    expected = {item["name"] for item in data["skills"]}
    if actual != expected:
        raise Conflict(f"Unregistered/missing public skill folders: {sorted(actual ^ expected)}")
    for name in data["retired"]:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise Conflict(f"Invalid retirement name: {name}")
    return data


def build_plan(root: Path, home: Path, skills: tuple[str, ...] = ()):
    data = read_manifest(root)
    links, generated, notices, removals = {}, {}, [], {}
    items = data["skills"] + data.get("local_skills", [])
    if skills:
        unknown = set(skills) - {item["name"] for item in items if item.get("enabled", True)}
        if unknown:
            raise Conflict(f"Skills are not enabled for installation: {sorted(unknown)}")
        items = [item for item in items if item["name"] in skills]
    for item in items:
        if not item.get("enabled", True):
            continue
        source = root / item["source"]
        entry = source / "SKILL.md"
        if not entry.is_file():
            if item in data.get("local_skills", []) and not source.exists():
                notices.append(f"Local-only skill not present on this machine: {item['name']}")
                continue
            raise Conflict(f"Missing SKILL.md: {source}")
        frontmatter = entry.read_text().split("---", 2)
        if len(frontmatter) != 3 or frontmatter[0].strip():
            raise Conflict(f"Invalid frontmatter: {entry}")
        name_match = re.search(r'^name:\s*[\"\']?([^\"\'\n]+)', frontmatter[1], re.M)
        if not name_match or name_match.group(1).strip() != item["name"]:
            raise Conflict(f"Name does not match manifest: {entry}")
        if not re.search(r"^description:\s*\S", frontmatter[1], re.M):
            raise Conflict(f"Missing description: {entry}")
        for platform in item["platforms"]:
            links[home / PLATFORMS[platform] / item["name"]] = source
    if not skills:
        for item in data.get("external_skills", []):
            if not item.get("enabled", True):
                continue
            paths = [home / PLATFORMS[p] / item["name"] for p in item["platforms"]]
            sources = {p.resolve() for p in paths if p.is_symlink() and (p / "SKILL.md").is_file()}
            if len(sources) > 1:
                raise Conflict(f"External skill has divergent sources: {item['name']}")
            if sources:
                source = sources.pop()
                for path in paths:
                    links[path] = source
            else:
                notices.append(f"External owner must install {item['name']}: {item['owner']}")
        common = (root / "profiles/common.md").read_text().rstrip()
        # A test install must not change the profiles linked by the real tools.
        live = home.resolve() == Path.home().resolve()
        generated_dir = root / ".local/generated" if live else home / ".skhub/generated"
        # profiles/claude.md would be read as a CLAUDE.md on case-insensitive file systems.
        for platform, destination, name in [
            ("codex", ".codex/AGENTS.md", "codex.md"),
            ("claude", ".claude/CLAUDE.md", "claude-code.md"),
            ("antigravity", ".gemini/GEMINI.md", "antigravity.md"),
        ]:
            supplement = root / "profiles" / name
            body = common + ("\n\n" + supplement.read_text().strip() if supplement.exists() else "") + "\n"
            body = body.replace("{{SKHUB}}", str(root))
            source = generated_dir / (platform + "-instructions.md")
            generated[source] = body
            links[home / destination] = source
        for source in sorted((root / "platforms/codex/agents").glob("*.toml")):
            links[home / ".codex/agents" / source.name] = source
        for base in (home / rel for rel in SKILL_DIRS):
            if not inside(base, home):
                raise Conflict(f"Skill directory escapes the requested home: {base}")
            for name in data["retired"]:
                path = base / name
                if not (path.exists() or path.is_symlink()):
                    continue
                if path.is_symlink() and (inside(path, root) or moved_checkout_link(path, root, root / "skills" / name)):
                    removals[path] = "remove-retired-link"
                else:
                    raise Conflict(f"Retired unmanaged install remains; review migration ownership: {path}")
        for path in generated:
            if path.is_symlink() or not inside(path, root if live else home):
                raise Conflict(f"Invalid generated profile path: {path}")
            temp = path.with_name(path.name + ".tmp")
            if temp.exists() or temp.is_symlink():
                raise Conflict(f"Temporary profile path already exists: {temp}")
    for path, source in links.items():
        if not inside(path.parent, home):
            raise Conflict(f"Destination parent escapes the requested home: {path}")
        if path.is_symlink():
            if path.resolve() != source.resolve() and not inside(path, root) and not moved_checkout_link(path, root, source):
                raise Conflict(f"Unmanaged link conflict: {path}")
        elif path.exists():
            raise Conflict(f"Existing real file/directory requires one-time migration: {path}")
        temp = path.with_name(path.name + ".skhub-link-tmp")
        if temp.exists() or temp.is_symlink():
            raise Conflict(f"Temporary link path already exists: {temp}")
    # A CLI-specific skill can take priority over the shared Antigravity directory.
    for rel in (".gemini/antigravity-cli/skills", ".gemini/skills"):
        for item in items:
            canonical = home / PLATFORMS["antigravity"] / item["name"]
            alternate = home / rel / item["name"]
            if canonical in links and (alternate.exists() or alternate.is_symlink()):
                if alternate.resolve() != links[canonical].resolve():
                    raise Conflict(f"Antigravity CLI skill shadows shared skill: {alternate}")
    if skills:
        return links, generated, removals, notices
    for rel in SKILL_DIRS + [".codex/agents"]:
        base = home / rel
        if not base.is_dir() or not inside(base, home):
            continue
        for path in sorted(base.iterdir()):
            if path in links or path in removals:
                continue
            if path.name.startswith(".") or path.name in PLATFORM_MANAGED.get(rel, ()):
                continue
            owned_dirs = ("platforms/codex/agents",) if rel == ".codex/agents" else ("skills", ".local/skills")
            if path.is_symlink() and any(path.resolve() == root.resolve() / folder / path.name for folder in owned_dirs):
                removals[path] = "remove-stale-link"
            elif rel in SKILL_DIRS:
                kind = "Broken link" if path.is_symlink() and not path.exists() else "Unmanaged skill"
                notices.append(f"{kind} outside SKHub: {path}")
    return links, generated, removals, notices


def install(root: Path, home: Path, mode: str, skills: tuple[str, ...] = ()) -> dict:
    links, generated, removals, notices = build_plan(root, home, skills)
    changes = []
    for path, body in generated.items():
        if not path.is_file() or path.read_text() != body:
            changes.append({"action": "render", "path": str(path)})
    for path, source in links.items():
        if not path.is_symlink() or path.resolve() != source.resolve():
            changes.append({"action": "link", "path": str(path), "source": str(source)})
    changes += [{"action": action, "path": str(p)} for p, action in removals.items()]
    if mode == "apply":
        for path, body in generated.items():
            if path.is_file() and path.read_text() == body:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + ".tmp")
            with temp.open("x") as output:
                output.write(body)
            os.replace(temp, path)
        for path in removals:
            path.unlink()
        for path, source in links.items():
            if path.is_symlink() and path.resolve() == source.resolve():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + ".skhub-link-tmp")
            if temp.exists() or temp.is_symlink():
                raise Conflict(f"Temporary link path already exists: {temp}")
            temp.symlink_to(source, target_is_directory=source.is_dir())
            os.replace(temp, path)
    return {"mode": mode, "links": len(links), "changes": changes, "notices": notices, "clean": not changes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--home", type=Path, default=Path.home(), help="Installation home; useful for isolated tests")
    parser.add_argument("--skill", action="append", help="Only process this enabled skill (repeatable)")
    args = parser.parse_args()
    try:
        mode = "check" if args.check else "dry-run" if args.dry_run else "apply"
        result = install(ROOT, args.home.expanduser().absolute(), mode, tuple(args.skill or ()))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if args.check and not result["clean"] else 0
    except (Conflict, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"SKHub: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
