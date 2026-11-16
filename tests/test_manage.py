import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("manage", Path(__file__).parents[1] / "scripts/manage.py")
manage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manage)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repository"
        self.home = Path(self.temp.name) / "home"
        (self.root / "skills/example").mkdir(parents=True)
        (self.root / "skills/example/SKILL.md").write_text("---\nname: example\ndescription: A useful example.\n---\nbody\n")
        (self.root / "profiles").mkdir()
        (self.root / "profiles/common.md").write_text("Common profile\n")
        (self.root / "profiles/codex.md").write_text("Codex supplement\n")
        self.data = {"schema": 1, "skills": [{"name": "example", "source": "skills/example", "platforms": ["codex", "claude"]}], "retired": {"old-skill": "example"}}
        self.save()

    def save(self):
        (self.root / "manifest.json").write_text(json.dumps(self.data))

    def test_same_source_two_hosts_and_idempotence(self):
        self.assertTrue(manage.install(self.root, self.home, "apply")["changes"])
        self.assertEqual((self.home / ".agents/skills/example").resolve(), (self.home / ".claude/skills/example").resolve())
        self.assertIn("Codex supplement", (self.home / ".codex/AGENTS.md").read_text())
        self.assertNotIn("Codex supplement", (self.home / ".claude/CLAUDE.md").read_text())
        self.assertTrue(manage.install(self.root, self.home, "apply")["clean"])

    def test_dry_run_has_no_writes(self):
        manage.install(self.root, self.home, "dry-run")
        self.assertFalse(self.home.exists())
        self.assertFalse((self.root / ".local").exists())

    def test_conflict_before_any_writes(self):
        conflict = self.home / ".claude/skills/example"
        conflict.mkdir(parents=True)
        marker = conflict / "keep.txt"
        marker.write_text("personal changes")
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")
        self.assertEqual(marker.read_text(), "personal changes")
        self.assertFalse((self.home / ".agents").exists())
        self.assertFalse((self.root / ".local").exists())

    def test_retired_source_cannot_return(self):
        self.data["retired"]["example"] = "retired"
        self.save()
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")

    def test_retired_unmanaged_directory_preserved(self):
        old = self.home / ".claude/skills/old-skill"
        old.mkdir(parents=True)
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")
        self.assertTrue(old.is_dir())

    def test_retired_owned_link_removed_only(self):
        old = self.home / ".claude/skills/old-skill"
        old.parent.mkdir(parents=True)
        old.symlink_to(self.root / "skills/old-skill")
        unrelated = old.parent / "unrelated.txt"
        unrelated.write_text("keep")
        manage.install(self.root, self.home, "apply")
        self.assertFalse(old.is_symlink())
        self.assertEqual(unrelated.read_text(), "keep")

    def test_source_escape_rejected(self):
        self.data["skills"][0]["source"] = "../outside"
        self.save()
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")

    def test_destination_parent_escape_rejected(self):
        external = Path(self.temp.name) / "outside"
        external.mkdir()
        self.home.mkdir()
        (self.home / ".claude").symlink_to(external)
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")
        self.assertEqual(list(external.iterdir()), [])

    def test_optional_local_skill_missing_reported(self):
        self.data["local_skills"] = [{"name": "private-skill", "source": ".local/skills/private-skill", "platforms": ["codex", "claude"]}]
        self.save()
        self.assertEqual(len(manage.install(self.root, self.home, "apply")["notices"]), 1)

    def test_links_from_moved_checkout_are_repointed(self):
        manage.install(self.root, self.home, "apply")
        moved = Path(self.temp.name) / "Project/repository"
        moved.parent.mkdir()
        self.root.rename(moved)
        self.assertFalse((self.home / ".claude/skills/example").exists())
        self.assertTrue(manage.install(moved, self.home, "apply")["changes"])
        self.assertEqual((self.home / ".claude/skills/example").resolve(), (moved / "skills/example").resolve())
        self.assertEqual((self.home / ".codex/AGENTS.md").resolve(), (moved / ".local/generated/codex-instructions.md").resolve())
        self.assertTrue(manage.install(moved, self.home, "check")["clean"])

    def test_dangling_link_to_other_path_still_conflicts(self):
        link = self.home / ".claude/skills/example"
        link.parent.mkdir(parents=True)
        target = Path(self.temp.name) / "other-tool/example"
        link.symlink_to(target)
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")
        self.assertEqual(os.readlink(link), str(target))

    def test_live_link_to_other_checkout_still_conflicts(self):
        other = Path(self.temp.name) / "second-clone/skills/example"
        other.mkdir(parents=True)
        link = self.home / ".claude/skills/example"
        link.parent.mkdir(parents=True)
        link.symlink_to(other)
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")
        self.assertEqual(link.resolve(), other.resolve())

    def test_retired_link_from_moved_checkout_removed(self):
        old = self.home / ".claude/skills/old-skill"
        old.parent.mkdir(parents=True)
        old.symlink_to(Path(self.temp.name) / "previous-location/skills/old-skill")
        manage.install(self.root, self.home, "apply")
        self.assertFalse(old.is_symlink())

    def add_skill(self, name, **fields):
        (self.root / "skills" / name).mkdir()
        (self.root / "skills" / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Another skill.\n---\nbody\n")
        self.data["skills"].append({"name": name, "source": f"skills/{name}", "platforms": ["codex", "claude"], **fields})
        self.save()

    def links_for(self, name):
        return [self.home / ".agents/skills" / name, self.home / ".claude/skills" / name]

    def test_single_platform_skill_rejected(self):
        self.data["skills"][0]["platforms"] = ["codex"]
        self.save()
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")
        self.assertFalse(self.home.exists())

    def test_disabled_skill_unlinked_from_both_and_kept(self):
        self.add_skill("other")
        manage.install(self.root, self.home, "apply")
        self.data["skills"][1]["enabled"] = False
        self.save()
        self.assertIn({"action": "remove-stale-link", "path": str(self.links_for("other")[0])}, manage.install(self.root, self.home, "check")["changes"])
        manage.install(self.root, self.home, "apply")
        self.assertFalse(any(p.is_symlink() for p in self.links_for("other")))
        self.assertTrue((self.root / "skills/other/SKILL.md").is_file())
        self.assertTrue(manage.install(self.root, self.home, "check")["clean"])
        self.data["skills"][1]["enabled"] = True
        self.save()
        manage.install(self.root, self.home, "apply")
        self.assertTrue(all(p.resolve() == (self.root / "skills/other").resolve() for p in self.links_for("other")))

    def test_invalid_enabled_value_rejected(self):
        self.data["skills"][0]["enabled"] = "no"
        self.save()
        with self.assertRaises(manage.Conflict):
            manage.install(self.root, self.home, "apply")

    def test_deleted_skill_links_removed_from_both(self):
        self.add_skill("other")
        manage.install(self.root, self.home, "apply")
        (self.root / "skills/other/SKILL.md").unlink()
        (self.root / "skills/other").rmdir()
        del self.data["skills"][1]
        self.save()
        manage.install(self.root, self.home, "apply")
        self.assertFalse(any(p.is_symlink() for p in self.links_for("other")))
        self.assertTrue(all(p.is_symlink() for p in self.links_for("example")))

    def test_renamed_skill_moves_in_both_tools(self):
        self.add_skill("old-name")
        manage.install(self.root, self.home, "apply")
        (self.root / "skills/old-name").rename(self.root / "skills/new-name")
        (self.root / "skills/new-name/SKILL.md").write_text("---\nname: new-name\ndescription: Renamed.\n---\nbody\n")
        self.data["skills"][1] = {"name": "new-name", "source": "skills/new-name", "platforms": ["codex", "claude"]}
        self.data["retired"]["old-name"] = "new-name"
        self.save()
        manage.install(self.root, self.home, "apply")
        self.assertFalse(any(p.is_symlink() for p in self.links_for("old-name")))
        self.assertTrue(all(p.resolve() == (self.root / "skills/new-name").resolve() for p in self.links_for("new-name")))

    def test_unmanaged_entries_reported_but_untouched(self):
        manual = self.home / ".claude/skills/manual-skill"
        manual.mkdir(parents=True)
        (self.home / ".claude/skills/synced").mkdir()
        (self.home / ".codex/skills/.system").mkdir(parents=True)
        elsewhere = self.home / ".agents/skills/elsewhere"
        elsewhere.parent.mkdir(parents=True)
        elsewhere.symlink_to(Path(self.temp.name) / "gone")
        result = manage.install(self.root, self.home, "apply")
        self.assertEqual(sorted(result["notices"]), [f"Broken link outside SKHub: {elsewhere}", f"Unmanaged skill outside SKHub: {manual}"])
        self.assertTrue(manual.is_dir())
        self.assertTrue(elsewhere.is_symlink())

    def test_stale_codex_agent_link_removed(self):
        agents = self.root / "platforms/codex/agents"
        agents.mkdir(parents=True)
        (agents / "reviewer.toml").write_text("name = 'reviewer'\n")
        manage.install(self.root, self.home, "apply")
        (agents / "reviewer.toml").unlink()
        manage.install(self.root, self.home, "apply")
        self.assertFalse((self.home / ".codex/agents/reviewer.toml").is_symlink())

    def test_claude_supplement_is_not_named_like_an_instruction_file(self):
        (self.root / "profiles/claude-code.md").write_text("Claude supplement\n")
        manage.install(self.root, self.home, "apply")
        self.assertIn("Claude supplement", (self.home / ".claude/CLAUDE.md").read_text())
        self.assertNotIn("Claude supplement", (self.home / ".codex/AGENTS.md").read_text())
        names = {p.name.lower() for p in (Path(__file__).parents[1] / "profiles").iterdir()}
        self.assertFalse(names & {"claude.md", "claude.local.md", "agents.md"})

    def test_profile_names_current_checkout(self):
        (self.root / "profiles/codex.md").write_text("Skills live in {{SKHUB}}\n")
        manage.install(self.root, self.home, "apply")
        self.assertIn(f"Skills live in {self.root}", (self.home / ".codex/AGENTS.md").read_text())


if __name__ == "__main__":
    unittest.main()
