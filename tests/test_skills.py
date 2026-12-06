"""Verify canonical Agents Skills are valid and no legacy configuration remains."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

REPOSITORY_PATH = Path(__file__).resolve().parents[1]
AGENT_SKILLS_PATH = REPOSITORY_PATH / ".agents" / "skills"


class TestSkills(unittest.TestCase):
    def test_cursor_legacy_tree_is_removed(self) -> None:
        self.assertFalse((REPOSITORY_PATH / ".cursor").exists())

    def test_agent_skill_frontmatter_names_match_directories(self) -> None:
        skill_paths = sorted(AGENT_SKILLS_PATH.iterdir())
        self.assertTrue(skill_paths)
        for skill_path in skill_paths:
            if not skill_path.is_dir():
                continue
            with self.subTest(skill=skill_path.name):
                content = (skill_path / "SKILL.md").read_text(encoding="utf-8")
                self.assertTrue(content.startswith("---\n"))
                match = re.search(r"^name:\s*(\S+)\s*$", content, re.MULTILINE)
                self.assertIsNotNone(match)
                self.assertEqual(match.group(1), skill_path.name)


if __name__ == "__main__":
    unittest.main()
