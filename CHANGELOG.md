# Changelog

## 0.4.1: 2026-11-11

- The installed `.gitignore` excludes `.DS_Store` and `Thumbs.db`. A live session found that a committed `harness/.DS_Store` was reported as protected-file drift.
- Live hook check on Claude Code 2.1.322: the guard denied an edit to `harness/gates.toml` (R-CORE-006), and Claude Code obeyed the deny. Checks 2 to 6 of `docs/live-hook-check.md` left no events, so they are not yet confirmed live. Codex not yet checked.

## 0.4.0: 2026-11-11

- One agent tool per project. `--agent claude` or `--agent codex` is required; there is no default and no dual install. Claude Code projects get `CLAUDE.md` and `.claude/`; Codex projects get `AGENTS.md`, `.codex/` and `.agents/`. Both rules files render from `template/AGENTS.md`.
- The installed documentation and configuration describe the chosen tool only. `harness/project.toml` records a single `agent` instead of an `agents` list.
- Skills renamed: `plan` is now `plan-feature` and `review` is now `launch-review`, because Claude Code's built-in `/plan` and `/review` took precedence over them.
- The CI templates check the gitleaks archive against a pinned sha256 before extracting it.
- Kit CI runs the harness's own tests inside a project installed for each agent tool.
- Added `docs/live-hook-check.md`, a manual check that a live session runs the hooks.
- Licensed under MIT.

## 0.3.0: 2026-11-10

- The repository is now the kit: an installer (`gksk.py`), a user guide, and the harness in `template/`. The installed harness does not name the kit.
- The installer asks no questions: both agent tools by default, `--brownfield` for existing code, nothing overwritten.
- The harness starts stack-neutral. The stack is chosen in an ADR and its profile added with `harness/scripts/add.py` (R-CORE-015). Profiles use standalone tool configuration (`ruff.toml`, `mypy.ini`, `pytest.ini`, `.sqlfluff`) and never touch `pyproject.toml`.
- CI is no longer installed. R-CORE-014 requires a pipeline that runs the gates in strict mode; `harness/ci/` holds templates, and the harness lint checks pipelines for the gate step.
- Skills renamed: `specify`, `plan`, `verify`, `review`, `log-correction`, `record-decision`.
- Rule owners default to `maintainers`; rule sources cite sections of the project's `harness/README.md`, and the harness lint checks that each section exists.
- The guard blocks agents from running `add.py`; the Codex execution policy forbids it.

## 0.2.0: 2026-11-10

- Guard hook, session event log, clarifications table, brownfield mode with changed-file scoping and baseline, CI mode for gates.

## 0.1.0: 2026-11-09

- Harness core: agent rules, scoped rules, subagents, skills, templates, gate runner, acceptance-criteria coverage, dependency allowlist, harness lint, scaffolding script.
