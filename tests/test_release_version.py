import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.prepare_release import (
    find_prepared_release,
    increment_patch,
    release_summary,
    update_release_files,
)


class ReleaseVersionTests(unittest.TestCase):
    def test_increment_patch_requires_stable_semver(self):
        self.assertEqual(increment_patch("0.9.5"), "0.9.6")
        for invalid in ("v0.9.5", "0.9", "1.0.0-rc.1"):
            with self.subTest(version=invalid), self.assertRaises(ValueError):
                increment_patch(invalid)

    def test_update_release_files_writes_idempotent_changelog(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            manifest = root / "manifest.json"
            readme = root / "README.md"
            changelog = root / "CHANGELOG.md"
            manifest.write_text('{"version": "0.9.5"}\n', encoding="utf-8")
            readme.write_text(
                "Versão atual: **0.9.5**. Domain: `slce_videolock`.\n\n"
                "**0.9.5:** release anterior.\n\n"
                "Releases SemVer e o ZIP para HACS são publicados automaticamente "
                "após cada push validado em `main`.\n",
                encoding="utf-8",
            )
            changelog.write_text(
                "# Changelog\n\n"
                "Release summaries use relevant non-merge commit subjects.\n\n"
                "## [0.9.5] - 2026-01-01\n\n- Previous release.\n",
                encoding="utf-8",
            )

            with (
                patch("scripts.prepare_release.MANIFEST", manifest),
                patch("scripts.prepare_release.README", readme),
                patch("scripts.prepare_release.CHANGELOG", changelog),
            ):
                update_release_files("0.9.6", "Fix camera retries", "2026-01-02")
                update_release_files("0.9.6", "Fix camera retries", "2026-01-02")

            self.assertEqual(json.loads(manifest.read_text(encoding="utf-8"))["version"], "0.9.6")
            updated_readme = readme.read_text(encoding="utf-8")
            self.assertIn("Versão atual: **0.9.6**", updated_readme)
            self.assertIn("[CHANGELOG.md](CHANGELOG.md)", updated_readme)
            self.assertNotIn("**0.9.5:**", updated_readme)
            self.assertNotIn("release automático após merge", updated_readme)
            updated_changelog = changelog.read_text(encoding="utf-8")
            self.assertEqual(updated_changelog.count("## [0.9.6]"), 1)
            self.assertIn(
                "## [0.9.6] - 2026-01-02\n\n- Fix camera retries",
                updated_changelog,
            )
            self.assertIn("## [0.9.5] - 2026-01-01", updated_changelog)

    def test_release_summary_uses_non_merge_commit_subjects(self):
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
            (root / "source.txt").write_text("base\n", encoding="utf-8")
            git("add", "source.txt")
            git("commit", "-q", "-m", "Initial commit")
            git("branch", "-M", "main")
            git("checkout", "-q", "-b", "feature")
            (root / "source.txt").write_text("feature\n", encoding="utf-8")
            git("commit", "-q", "-am", "Fix Brazilian Portuguese labels")
            git("checkout", "-q", "main")
            git(
                "merge",
                "--no-ff",
                "feature",
                "-m",
                "Merge pull request #42 from example/feature",
            )
            merge_commit = git("rev-parse", "HEAD")

            with patch("scripts.prepare_release.ROOT", root):
                self.assertEqual(
                    release_summary(merge_commit),
                    "Fix Brazilian Portuguese labels",
                )
            git("checkout", "-q", "-b", "release-only")
            (root / "source.txt").write_text("release-only\n", encoding="utf-8")
            git("commit", "-q", "-am", "chore(release): 0.9.8 [skip ci]")
            git("checkout", "-q", "main")
            git(
                "merge",
                "--no-ff",
                "release-only",
                "-m",
                "Merge pull request #43 from example/release-only",
            )
            empty_summary_merge = git("rev-parse", "HEAD")

            with (
                patch("scripts.prepare_release.ROOT", root),
                self.assertRaisesRegex(ValueError, "No useful release summary"),
            ):
                release_summary(empty_summary_merge)

    def test_conflicting_changelog_entry_fails_without_partial_writes(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            manifest = root / "manifest.json"
            readme = root / "README.md"
            changelog = root / "CHANGELOG.md"
            manifest.write_text('{"version": "0.9.5"}\n', encoding="utf-8")
            readme.write_text(
                "Versão atual: **0.9.5**. Domain: `slce_videolock`.\n"
                "Releases SemVer e o ZIP para HACS são publicados automaticamente "
                "após cada push validado em `main`.\n",
                encoding="utf-8",
            )
            original_changelog = (
                "# Changelog\n\n## [0.9.6] - 2026-01-02\n\n- Existing summary.\n"
            )
            changelog.write_text(original_changelog, encoding="utf-8")

            with (
                patch("scripts.prepare_release.MANIFEST", manifest),
                patch("scripts.prepare_release.README", readme),
                patch("scripts.prepare_release.CHANGELOG", changelog),
                self.assertRaisesRegex(ValueError, "different entry"),
            ):
                update_release_files(
                    "0.9.6", "Conflicting summary", "2026-01-02"
                )

            self.assertEqual(
                json.loads(manifest.read_text(encoding="utf-8"))["version"],
                "0.9.5",
            )
            self.assertEqual(changelog.read_text(encoding="utf-8"), original_changelog)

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
