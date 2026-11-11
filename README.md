# GK Spec Kit

GK Spec Kit installs a delivery harness into a software repository so that AI coding agents work from approved specifications, inside enforced rules, and leave evidence of every change. It supports Claude Code and Codex CLI; each project is set up for one of them.

Spec-driven toolkits such as [GitHub Spec Kit](https://github.com/github/spec-kit) give agents a structured workflow of specify, plan and implement. GK Spec Kit keeps that workflow and adds the controls a team needs when the code matters:

| Capability | What it does |
| --- | --- |
| Risk tiers | T0, T1 and T2 set how much process a change needs, so a UI tweak and a change to financial calculations are handled differently |
| Human approval gates | People approve the spec, the plan (at T2) and the merge. Agents cannot set approval status |
| Deterministic gates | Lint, type checks, tests, security scans, secret scanning, a dependency allowlist and acceptance-criteria coverage run before each commit and in CI, and write evidence per feature |
| Hooks | A guard blocks edits to protected harness files, existing evidence and approval status. An event log records governance events for each session, as metadata only |
| Isolated review | Three subagents (explorer, test author, reviewer) work in separate contexts, so the agent that builds never approves its own work |
| Traceability | Every acceptance criterion has an ID that tests carry, and commits name the feature they deliver |
| Knowledge loop | Human corrections are logged; recurring ones become rules, and rules a script can check become gates |

The harness is stack-neutral when installed. The technology stack is chosen in an architecture decision record during the first plan, and the matching stack profile (Python and SQL Server are included) is added afterwards.

## Requirements

- Python 3.11 or later, for the installer, gates and hooks. The harness uses the standard library only.
- Git.
- [gitleaks](https://github.com/gitleaks/gitleaks) 8.19 or later and [pre-commit](https://pre-commit.com).
- Claude Code or Codex CLI.

## Quick start

Clone this repository once, then install the harness into a project.

New project:

```
git clone https://github.com/gopesh-khanna/gk-spec-kit.git
python3 gk-spec-kit/gksk.py init ~/code/orders-service --agent claude
```

Existing codebase:

```
python3 gk-spec-kit/gksk.py init ~/code/legacy-billing --agent codex --brownfield
```

`--agent` is required: `claude` for Claude Code or `codex` for Codex CLI. The installer writes the harness for that tool only, asks no questions, never overwrites an existing file, and prints the next steps. Read the [user guide](docs/user-guide.md) before the first feature.

## What gets installed

| Path | Contents |
| --- | --- |
| `CLAUDE.md` (Claude Code) or `AGENTS.md` (Codex) | Agent rules: lifecycle, risk tiers, core rules, commands |
| `harness/` | Scoped rules, subagents, skills, templates, gate runner, hooks, stack profiles, CI templates, knowledge log, settings, and `harness/README.md` (the project's reference for the harness) |
| `.claude/` (Claude Code) or `.codex/` and `.agents/` (Codex) | Agent-tool configuration: hooks, permissions or execution policy, and generated copies of the subagents and skills |
| `docs/adr/` | ADR-0001, recording the decision to govern delivery with the harness |
| `specs/`, `evidence/` | Specifications and plans; evidence from gates and sessions |
| `.pre-commit-config.yaml`, `.gitleaks.toml`, `.gitignore` | Local gates |

Nothing in the installed harness refers to GK Spec Kit: it belongs to the project.

## Documentation

- [User guide](docs/user-guide.md): concepts, installation, the delivery lifecycle step by step, profiles, CI, customisation, brownfield adoption and troubleshooting.
- `harness/README.md` in an installed project: the policies the rules cite, and commands.

## Repository layout

| Path | Contents |
| --- | --- |
| `gksk.py` | Installer |
| `template/` | The harness as installed into a project |
| `docs/user-guide.md` | User guide |
| `docs/live-hook-check.md` | Manual check that a live agent session runs the hooks |
| `tests/` | Tests for the installer and the installed harness |

## Development

Run the kit tests, with pytest from uv or from a throwaway virtual environment:

```
uv run --with pytest python -m pytest tests -q
```

The kit tests install a project for each agent tool and run the harness's own tests inside it. Before a release, also run the [live hook check](docs/live-hook-check.md). Record changes in [CHANGELOG.md](CHANGELOG.md) and raise `HARNESS_VERSION` in `gksk.py` with each release.

## Verified against

| Tool | Version | What was checked |
| --- | --- | --- |
| Codex CLI | 0.167 | Project configuration, execution policy rules, custom agents and skills load (`codex doctor`, `codex execpolicy check`, `codex debug prompt-input`) |
| Claude Code | 2.1.322 | Settings and hook formats. Live session: the guard's deny of a protected-file edit is obeyed; the remaining [live checks](docs/live-hook-check.md) are pending |
| Python | 3.11, 3.13, 3.14 | Installer, gates, hooks and tests |

## Licence

[MIT](LICENSE).
