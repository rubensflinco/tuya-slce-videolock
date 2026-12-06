#!/usr/bin/env python3
"""Prepare an idempotent patch release from a validated main-branch push."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "custom_components" / "slce_videolock" / "manifest.json"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
CURRENT_VERSION = re.compile(
    r"(?m)^Versão atual: \*\*(?P<version>[^*]+)\*\*\. Domain:"
)
RELEASE_HISTORY_LINE = re.compile(r"(?m)^\*\*\d+\.\d+\.\d+:\*\*[^\n]*(?:\n|$)")
RELEASE_OVERVIEW_LINE = re.compile(
    r"(?m)^Releases SemVer e o ZIP para HACS são publicados automaticamente "
    r"após cada push validado em `main`\.[^\n]*$"
)
RELEASE_SUBJECT = re.compile(r"^chore\(release\): (?P<version>\d+\.\d+\.\d+)$")
MERGE_SUBJECT = re.compile(
    r"^Merge (?:pull request\b|branch\b|remote-tracking branch\b)", re.IGNORECASE
)
RELEASE_OVERVIEW = (
    "Releases SemVer e o ZIP para HACS são publicados automaticamente após cada "
    "push validado em `main`. Consulte o [CHANGELOG.md](CHANGELOG.md) para o "
    "histórico de alterações."
)
CHANGELOG_HEADER = (
    "# Changelog\n\n"
    "Release summaries use relevant non-merge commit subjects from the source "
    "push; dates use that commit's committer date. If no useful summary exists, "
    "release preparation fails instead of publishing a generic entry.\n\n"
)


def increment_patch(version: str) -> str:
    match = SEMVER.fullmatch(version)
    if not match:
        raise ValueError(f"Expected a stable SemVer version without a v prefix: {version}")
    major, minor, patch = (int(part) for part in match.groups())
    return f"{major}.{minor}.{patch + 1}"


def release_summary(source_commit: str) -> str:
    subject = subprocess.run(
        ["git", "show", "-s", "--format=%s", source_commit],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    if MERGE_SUBJECT.match(subject):
        parents = subprocess.run(
            ["git", "show", "-s", "--format=%P", source_commit],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.split()
        if len(parents) < 2:
            raise ValueError(
                f"Cannot derive release summary from merge commit {source_commit}"
            )
        subjects = subprocess.run(
            [
                "git",
                "log",
                "--no-merges",
                "--format=%s",
                f"{source_commit}^1..{source_commit}",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.splitlines()
    else:
        subjects = [subject]

    useful_subjects: list[str] = []
    for candidate in subjects:
        clean_candidate = " ".join(candidate.split()).strip()
        release_candidate = clean_candidate.removesuffix(" [skip ci]")
        if (
            not clean_candidate
            or MERGE_SUBJECT.match(clean_candidate)
            or RELEASE_SUBJECT.fullmatch(release_candidate)
        ):
            continue
        if clean_candidate not in useful_subjects:
            useful_subjects.append(clean_candidate)

    if not useful_subjects:
        raise ValueError(
            f"No useful release summary for {source_commit}; add a descriptive "
            "non-merge commit message before publishing"
        )
    remaining = len(useful_subjects) - 5
    summary = "; ".join(useful_subjects[:5])
    return f"{summary}; and {remaining} more change(s)" if remaining > 0 else summary


def release_date(source_commit: str) -> str:
    source_date = subprocess.run(
        ["git", "show", "-s", "--format=%cs", source_commit],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    date.fromisoformat(source_date)
    return source_date


def _updated_readme(version: str) -> str:
    readme = README.read_text(encoding="utf-8")
    matches = list(CURRENT_VERSION.finditer(readme))
    if len(matches) != 1:
        raise ValueError("README.md must contain exactly one current-version line")

    match = matches[0]
    current_version = match.group("version")
    line = match.group(0).replace(f"**{current_version}**", f"**{version}**", 1)
    next_line = readme.find("\n", match.start())
    if next_line < 0:
        raise ValueError("README.md current-version line must end with a newline")
    updated = readme[: match.start()] + line + readme[next_line:]
    updated = RELEASE_HISTORY_LINE.sub("", updated)

    overview_matches = list(RELEASE_OVERVIEW_LINE.finditer(updated))
    if len(overview_matches) != 1:
        raise ValueError("README.md must contain exactly one release overview line")
    overview = overview_matches[0]
    updated = (
        updated[: overview.start()]
        + RELEASE_OVERVIEW
        + updated[overview.end() :]
    )
    return re.sub(r"\n{3,}", "\n\n", updated)


def _updated_changelog(version: str, summary: str, source_date: str) -> str:
    clean_summary = " ".join(summary.split()).strip()
    if not clean_summary or MERGE_SUBJECT.match(clean_summary):
        raise ValueError("Release summary must describe a change, not a merge")
    date.fromisoformat(source_date)

    if CHANGELOG.exists():
        changelog = CHANGELOG.read_text(encoding="utf-8")
    else:
        changelog = CHANGELOG_HEADER
    if not changelog.startswith("# Changelog\n"):
        raise ValueError("CHANGELOG.md must start with '# Changelog'")

    version_section = re.compile(
        rf"(?ms)^## \[{re.escape(version)}\](?: - (?P<date>[^\n]+))?\n"
        rf"(?P<body>.*?)(?=^## \[|\Z)"
    )
    existing_sections = list(version_section.finditer(changelog))
    if len(existing_sections) > 1:
        raise ValueError(f"CHANGELOG.md has duplicate entries for {version}")
    expected_body = f"- {clean_summary}"
    if existing_sections:
        existing = existing_sections[0]
        if (
            existing.group("date") == source_date
            and existing.group("body").strip() == expected_body
        ):
            return changelog
        raise ValueError(
            f"CHANGELOG.md already has a different entry for version {version}"
        )

    entry = f"## [{version}] - {source_date}\n\n{expected_body}\n\n"
    first_entry = re.search(r"(?m)^## \[", changelog)
    if first_entry:
        return changelog[: first_entry.start()] + entry + changelog[first_entry.start() :]
    return changelog.rstrip() + "\n\n" + entry


def find_prepared_release(source_commit: str) -> tuple[str, str] | None:
    result = subprocess.run(
        [
            "git",
            "log",
            "--all",
            "--fixed-strings",
            f"--grep=Release-Source: {source_commit}",
            "--format=%H%x09%s",
            "-1",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    if not result.stdout.strip():
        return None

    commit, subject = result.stdout.rstrip("\n").split("\t", 1)
    details = subprocess.run(
        ["git", "show", "-s", "--format=%B", commit],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    if f"Release-Source: {source_commit}" not in details:
        return None

    match = RELEASE_SUBJECT.fullmatch(subject.removesuffix(" [skip ci]"))
    if not match:
        raise ValueError(f"Invalid release commit subject: {subject}")
    return match.group("version"), commit


def update_release_files(version: str, summary: str, source_date: str) -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not SEMVER.fullmatch(version):
        raise ValueError(f"Expected a stable SemVer version without a v prefix: {version}")
    manifest["version"] = version
    updated_readme = _updated_readme(version)
    updated_changelog = _updated_changelog(version, summary, source_date)

    MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    README.write_text(updated_readme, encoding="utf-8")
    CHANGELOG.write_text(updated_changelog, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--release-exists", action="store_true")
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9a-f]{40,64}", args.source_commit):
        parser.error("--source-commit must be a full Git commit SHA")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    current_version = str(manifest.get("version", ""))
    if not SEMVER.fullmatch(current_version):
        raise ValueError(f"Invalid manifest version: {current_version}")

    prepared = find_prepared_release(args.source_commit)
    if prepared:
        version, release_commit = prepared
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print(f"version={version}", file=output)
            print(f"prepared_commit={release_commit}", file=output)
        return 0

    version = increment_patch(current_version) if args.release_exists else current_version
    summary = release_summary(args.source_commit)
    source_date = release_date(args.source_commit)
    update_release_files(version, summary, source_date)

    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"version={version}", file=output)
        print("prepared_commit=", file=output)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError) as err:
        print(f"FAIL: {err}", file=sys.stderr)
        sys.exit(1)
