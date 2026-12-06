#!/usr/bin/env python3
"""Prepare an idempotent patch release from a validated main-branch push."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "custom_components" / "slce_videolock" / "manifest.json"
README = ROOT / "README.md"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
CURRENT_VERSION = re.compile(
    r"(?m)^Versão atual: \*\*(?P<version>[^*]+)\*\*\. Domain:"
)
RELEASE_SUBJECT = re.compile(r"^chore\(release\): (?P<version>\d+\.\d+\.\d+)$")


def increment_patch(version: str) -> str:
    match = SEMVER.fullmatch(version)
    if not match:
        raise ValueError(f"Expected a stable SemVer version without a v prefix: {version}")
    major, minor, patch = (int(part) for part in match.groups())
    return f"{major}.{minor}.{patch + 1}"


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


def update_release_files(version: str, summary: str) -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not SEMVER.fullmatch(version):
        raise ValueError(f"Expected a stable SemVer version without a v prefix: {version}")
    manifest["version"] = version
    MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    readme = README.read_text(encoding="utf-8")
    matches = list(CURRENT_VERSION.finditer(readme))
    if len(matches) != 1:
        raise ValueError("README.md must contain exactly one current-version line")

    match = matches[0]
    current_version = match.group("version")
    line = match.group(0).replace(
        f"**{current_version}**", f"**{version}**", 1
    )
    clean_summary = " ".join(summary.split()).strip()
    clean_summary = clean_summary.replace("`", "'") or "atualização da integração"
    release_note = (
        f"**{version}:** release automático após merge em `main` — "
        f"`{clean_summary}`."
    )
    next_line = readme.find("\n", match.start())
    if next_line < 0:
        raise ValueError("README.md current-version line must end with a newline")
    updated = readme[: match.start()] + line + "\n\n" + release_note + readme[next_line:]
    README.write_text(updated, encoding="utf-8")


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
    summary = subprocess.run(
        ["git", "log", "-1", "--format=%s", args.source_commit],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    update_release_files(version, summary)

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
