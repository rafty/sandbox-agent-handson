# AGENTS.md

You are working in a tiny calculator repo.

## Commands

- Run tests: `python -m pytest -q`

## Rules

- Reproduce a failing test before editing.
- Make the smallest code change that fixes the failure.
- Let the SDK Memory capability preserve project conventions after the fix.
- Do not edit memory files with absolute paths or `../` paths; memory paths are
  workspace-root-relative, for example `memories/MEMORY.md`.
