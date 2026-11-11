# AGENTS.md: developing GK Spec Kit

Context for coding agents working on this repository (the kit itself). These instructions do not apply to projects the kit installs into; those get the rules file rendered from `template/AGENTS.md` (`CLAUDE.md` or `AGENTS.md`, by agent tool).

## What this repository is

GK Spec Kit installs a delivery harness into a software repository so that AI coding agents (Claude Code or Codex CLI) work from approved specifications, inside enforced rules, and leave evidence. It extends the spec-driven workflow of tools such as GitHub Spec Kit with governance: risk tiers, human approval gates, deterministic gates, hooks, isolated review, traceability and a knowledge loop.

| Path | Contents |
| --- | --- |
| `gksk.py` | Installer: `python3 gksk.py init <folder> --agent claude|codex [--brownfield]` |
| `template/` | The harness exactly as installed into a project (placeholders `__project_name__`, `__harness_version__`, `__agent__`, `__rules_file__`, `__mode__`, `__python__`, `__date__` are filled by the installer) |
| `template/harness/` | Rules, agents, skills, templates, scripts, hooks, gates, stack profiles, CI templates, `README.md` (the project's policy reference) |
| `docs/user-guide.md` | User guide for people adopting the kit |
| `docs/live-hook-check.md` | Manual check that a live Claude Code or Codex session runs the hooks; run before each release |
| `tests/test_kit.py` | Kit tests: installer behaviour and neutrality of the installed harness |
| `CHANGELOG.md` | Release notes; raise `HARNESS_VERSION` in `gksk.py` with each release |
| `LICENSE` | MIT. Kit only: the installer copies `template/`, so projects choose their own licence |

## Design decisions (keep unless deliberately revisited)

1. **Installer model, like Spec Kit.** The kit repo holds docs, tests and the installer; `template/` is copied into projects. The installer asks no questions and never overwrites a file (an existing different file gets `<file>.new`).
2. **One agent tool per project.** `--agent claude` or `--agent codex` is required; there is no default and no dual install. Claude installs get `CLAUDE.md` and `.claude/`; Codex installs get `AGENTS.md`, `.codex/` and `.agents/`. Both rules files render from the single source `template/AGENTS.md`; markdown blocks `<!-- agent:claude -->...<!-- /agent -->` are kept or removed at install. The hook scripts stay dual-capable (code, not docs); `tests/test_kit.py` checks that installed docs never mention the other tool.
3. **The installed harness is project-owned and neutral.** Nothing under `template/` may mention GK Spec Kit, `gksk`, or any person or organisation. Rule owners read `maintainers`. Rule sources cite `harness/README.md, <section>`, and the harness lint checks that each section heading exists. `tests/test_kit.py` enforces this.
4. **Stack-neutral at install.** Choosing the stack is an architectural decision: an ADR in the first plan, then a human runs `harness/scripts/add.py profile <name>` (rule R-CORE-015). Agents cannot run `add.py` (guard hook and Codex execution policy). Profiles use standalone tool configs (`ruff.toml`, `mypy.ini`, `pytest.ini`, `.sqlfluff`) and never edit `pyproject.toml`. The SQL Server profile requires the Python profile: its integration tests run under pytest and sqlfluff is installed with uv.
5. **CI is not installed.** R-CORE-014 requires a pipeline running `run_gates.py --since <target> --strict` as a required check. `template/harness/ci/` holds Azure Pipelines and GitHub Actions templates. The harness lint warns when no pipeline exists and fails when one exists without the strict gate step. Product build and deploy pipelines are an ADR.
6. **Deterministic over instructional.** Anything a script can check is a gate or hook. Linting is never an agent. One deliberate exception: feature IDs in commit messages (R-CORE-008) are not gated, because a maintainer's own harness change has no feature.
7. **Subagents only where a separate context earns it:** explorer (context protection), test author and reviewer (independence). Role-based agents for their own sake were rejected, including a spec critic, a data-handling reviewer as a separate agent, and reviewer "modes". Data handling is a checklist the reviewer loads at T2.
8. **Skills:** `specify`, `plan-feature`, `verify`, `launch-review`, `log-correction`, `record-decision`. `plan` and `review` were renamed because they clashed with Claude Code's built-in `/plan` and `/review`. Canonical in `template/harness/agents/` and `template/harness/skills/`; `sync_adapters.py` generates, for the installed agent tool only, `.claude/agents` and `.claude/skills`, or `.codex/agents/*.toml` and `.agents/skills`, and the scoped-rules table in the rules file. The lint fails on drift.
9. **Hooks are Python 3.11 standard library only**, fail open on internal errors, and log metadata only (never command text, tool output or file content). Evidence files store gate output only for gates marked `record_output`, because tool output can echo secrets or data.
10. **Brownfield mode** scopes file-level gates to files changed against the base branch; `run_gates.py --baseline` records finding counts only; the Python profile seeds the allowlist from an existing `pyproject.toml`.
11. **Deferred:** a fresh builder subagent per task in its own worktree, until a pilot shows long sessions degrade.

## Verified facts about the agent tools

- Codex CLI 0.167: project `.codex/config.toml`, `.codex/hooks.json`, `.codex/rules/*.rules`, `.codex/agents/*.toml` and `.agents/skills/` load once the project is trusted (checked with `codex doctor`, `codex execpolicy check`, `codex debug prompt-input`). Codex PreToolUse hooks do not reliably fire for `apply_patch`, and subagents cannot get their own sandbox; the turn-end git drift check in `event_log.py` is the backstop.
- Claude Code 2.1.322: hook and settings formats follow the published hooks reference; hooks receive `agent_type` inside subagents, which the guard uses for write limits. In a live session the guard denied an Edit to `harness/gates.toml` and Claude Code obeyed it. SessionStart and SessionEnd can carry `agent_type: "claude"` for the main session; the guard ignores it.
- Claude Code has built-in `/plan` and `/review` commands that reportedly take precedence over custom skills of the same name; hence the `plan-feature` and `launch-review` skill names.

## Conventions

- Python 3.11+, standard library only in `gksk.py` and `template/harness/scripts` and `hooks`.
- Documentation follows these writing rules: Australian spelling; no em dashes; plain verbs; no promotional language, filler, closing summaries or "it's not X, it's Y" constructions; sentence-case headings; tables over bullet lists with bold lead-ins; each fact stated once.
- Work in steps with a review point after each; ask before decisions that are hard to reverse.

## How to test

```
python3 -m pytest tests -q                                   # kit tests
python3 gksk.py init /tmp/demo --agent claude && cd /tmp/demo
python3 harness/scripts/add.py profile sql-server
uv init --bare && uv add --dev ruff mypy bandit pytest pre-commit sqlfluff
python3 harness/scripts/run_gates.py --tier T2                # expect 0 failed
.venv/bin/pytest harness/tests                                # harness tests
git add -A && .venv/bin/pre-commit run --all-files
```

Without uv, use a throwaway virtual environment outside the repository for pytest (never the system interpreter): `python3 -m venv /tmp/kit-venv && /tmp/kit-venv/bin/pip install pytest`, then `/tmp/kit-venv/bin/python -m pytest tests -q`, and in an installed project `env -u HARNESS_ROOT /tmp/kit-venv/bin/python -m pytest harness/tests -q`. Gate tools (gitleaks, ruff, mypy, bandit, sqlfluff) are still needed for a full `run_gates.py` run.

When a harness file is fixed inside a test project, copy the fix back into `template/` (profile files live under `template/harness/profiles/<name>/files/`).

## Open items

- Live hook checks still to confirm: Claude Code checks 2 to 6 of `docs/live-hook-check.md` (the agent refused them itself, so the hooks were not exercised), and all Codex checks. Record results in `CHANGELOG.md`.
- Possible later: package the installer as a uv tool (`uvx --from git+... gksk init`), an `upgrade` command for installed projects, a way to switch an installed project to the other agent tool, more stack profiles.
