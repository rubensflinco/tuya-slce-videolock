"""Verify canonical Agents Skills and Cursor compatibility copies stay aligned."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

REPOSITORY_PATH = Path(__file__).resolve().parents[1]
AGENT_SKILLS_PATH = REPOSITORY_PATH / ".agents" / "skills"
CURSOR_SKILLS_PATH = REPOSITORY_PATH / ".cursor" / "skills"


class TestSkills(unittest.TestCase):
    def test_agent_skills_match_cursor_compatibility_copies(self) -> None:
        agent_skill_names = {
            path.name for path in AGENT_SKILLS_PATH.iterdir() if path.is_dir()
        }
        cursor_skill_names = {
            path.name for path in CURSOR_SKILLS_PATH.iterdir() if path.is_dir()
        }
        self.assertEqual(agent_skill_names, cursor_skill_names)

        for skill_name in sorted(agent_skill_names):
            with self.subTest(skill=skill_name):
                agent_skill = AGENT_SKILLS_PATH / skill_name / "SKILL.md"
                cursor_skill = CURSOR_SKILLS_PATH / skill_name / "SKILL.md"
                self.assertTrue(agent_skill.is_file())
                self.assertTrue(cursor_skill.is_file())
                self.assertEqual(
                    agent_skill.read_bytes(),
                    cursor_skill.read_bytes(),
                    f"Cursor compatibility copy is out of sync: {skill_name}",
                )

    def test_agent_skill_frontmatter_names_match_directories(self) -> None:
        for skill_path in sorted(AGENT_SKILLS_PATH.iterdir()):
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
