import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.prepare_release import (
    find_prepared_release,
    increment_patch,
    update_release_files,
)


class ReleaseVersionTests(unittest.TestCase):
    def test_increment_patch_requires_stable_semver(self):
        self.assertEqual(increment_patch("0.9.5"), "0.9.6")
        for invalid in ("v0.9.5", "0.9", "1.0.0-rc.1"):
            with self.subTest(version=invalid), self.assertRaises(ValueError):
                increment_patch(invalid)

    def test_update_release_files_changes_current_version_only(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            manifest = root / "manifest.json"
            readme = root / "README.md"
            manifest.write_text('{"version": "0.9.5"}\n', encoding="utf-8")
            readme.write_text(
                "Versão atual: **0.9.5**. Domain: `slce_videolock`.\n\n"
                "**0.9.5:** release anterior.\n",
                encoding="utf-8",
            )

            with (
                patch("scripts.prepare_release.MANIFEST", manifest),
                patch("scripts.prepare_release.README", readme),
            ):
                update_release_files("0.9.6", "fix: camera retries")

            self.assertEqual(json.loads(manifest.read_text(encoding="utf-8"))["version"], "0.9.6")
            updated_readme = readme.read_text(encoding="utf-8")
            self.assertIn("Versão atual: **0.9.6**", updated_readme)
            self.assertIn("**0.9.6:** release automático", updated_readme)
            self.assertIn("**0.9.5:** release anterior.", updated_readme)

    def test_find_prepared_release_matches_source_commit(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)

            def git(*args):
                return subprocess.run(
                    ["git", *args],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()

            git("init", "-q")
            git("config", "user.name", "Release Test")
            git("config", "user.email", "release-test@example.com")
            (root / "source.txt").write_text("source\n", encoding="utf-8")
            git("add", "source.txt")
            git("commit", "-q", "-m", "source change")
            source_commit = git("rev-parse", "HEAD")
            git(
                "commit",
                "--allow-empty",
                "-q",
                "-m",
                "chore(release): 0.9.6 [skip ci]",
                "-m",
                f"Release-Source: {source_commit}",
            )
            release_commit = git("rev-parse", "HEAD")

            with patch("scripts.prepare_release.ROOT", root):
                self.assertEqual(
                    find_prepared_release(source_commit),
                    ("0.9.6", release_commit),
                )


if __name__ == "__main__":
    unittest.main()
