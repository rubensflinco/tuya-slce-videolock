---
name: repository-workflow
description: >-
  Prepare the isolated repository worktree before editing. Use at the start of
  any task that changes repository files.
---

# Repository worktree preflight

Before editing files for a task:

1. Work in the task's isolated worktree, not the main checkout.
2. Update the base with `git pull --ff-only origin main`.
3. Inspect `git status --short` before editing.
4. If the pull cannot fast-forward safely or the worktree contains unexpected changes, stop before editing and report the blocker. Never discard changes or force the update.
