# Delivery harness

This repository is built with AI coding agents under a delivery harness. People decide what is built and approve it; agents do the work inside rules, hooks and gates; every change leaves evidence. Agent rules are in [__rules_file__](../__rules_file__). This file sets out the policies those rules cite and how people work with the harness. Each rule's source points to a section here.

## Contents

| Path | Purpose |
| --- | --- |
| `__rules_file__` | Agent rules |
| `harness/rules/` | Rules scoped to file types, loaded for the files being changed |
| `harness/agents/`, `harness/skills/` | Canonical subagent and skill definitions |
| __agent_dirs__ | Agent-tool configuration and generated copies of agents and skills |
| `harness/hooks/` | Guard and session event-log hooks |
| `harness/gates.toml`, `harness/scripts/` | Deterministic gates and the scripts that run them |
| `harness/templates/` | Spec, plan, ADR and review record templates |
| `harness/profiles/` | Stack profiles, added with `add.py` |
| `harness/ci/` | CI pipeline templates |
| `harness/scenarios/` | Behavioural checks for agents after model or tool upgrades |
| `harness/corrections.md` | Knowledge log of human corrections |
| `harness/project.toml` | Harness settings: agent tools, profiles, mode, protected paths |
| `specs/`, `docs/adr/`, `evidence/` | Specs and plans, architecture decisions, evidence |

## Lifecycle

Every change runs through seven phases. People approve at three gates; the risk tier decides which apply.

| Phase | Who | Output | Gate |
| --- | --- | --- | --- |
| 1. Frame | Person | The work item and its risk tier | |
| 2. Specify | Builder, `specify` skill | `specs/<id>/spec.md` after clarifying questions | G1: a person approves the spec (T1, T2) |
| 3. Plan | Builder and explorer, `plan-feature` and `record-decision` skills | `plan.md`, task list, test plan, ADRs | G2: a person approves the plan (T2) |
| 4. Test first | Test author (T2) | Failing tests tagged with AC IDs | |
| 5. Build | Builder, `verify` skill | One verified commit per task | |
| 6. Review | Reviewer, `launch-review` skill | Review record per round | G3: a person merges the pull request |
| 7. Learn | Builder, `log-correction` skill | Entry in the knowledge log | |

A person approves a spec, plan or ADR by setting its `status` (and `approved_by`, `approved_on`) in the file. Agents cannot set these fields. The builder commits after each task once `verify` passes, so every commit on a branch is a known-good state.

## Risk tiers

The tier triggers are listed in `__rules_file__`. The tier sets the controls:

| Control | T0 | T1 | T2 |
| --- | --- | --- | --- |
| Spec | None | One page, approved | Up to three pages with clarifications, approved |
| Plan | Optional | Written, no gate | Approved before build |
| Tests | Optional | Builder writes; AC coverage gate | Test author writes from ACs before build |
| Agent review | None | Reviewer, once | Reviewer with the data-handling checklist, up to two rounds |
| Human review | Never merged to main | Pull request | Pull request; a second reviewer where the team has one |
| Gates | T0 set | Full set | Full set, strict in CI |

## Document hierarchy

| Layer | Artefacts | Approved by | Agent access |
| --- | --- | --- | --- |
| L0 Governing | Product requirements, architecture, standards, accepted ADRs | People | Read only |
| L1 Harness | `__rules_file__`, rules, agents, skills, hooks, gates | People, by pull request | Read only |
| L2 Specification | `specs/<id>/spec.md` | People (G1) | Drafts; read only once approved |
| L3 Plan | `specs/<id>/plan.md` | People at T2 (G2) | Read and write |
| L4 Evidence | Gate results, review records, session logs | Not approved; kept | Append only |

## Traceability

Each spec has an ID (`FEAT-012`) and each acceptance criterion a child ID (`FEAT-012-AC03`). Tests carry the AC IDs they prove; the AC coverage gate fails when an approved criterion has no test or a test names an unknown criterion. Commit messages start with the feature ID, and CI uses those IDs to decide which specs and tier to check.

## Change direction

Changes flow downward. When the build shows a spec is wrong, the agent stops and raises it; a person amends and re-approves the spec before work resumes. When a spec shows a governing document is wrong, the governing document is updated first.

## Agent roster

| Agent | Purpose | Access |
| --- | --- | --- |
| Builder (main session) | Specifies, plans, implements, fixes gate failures | Repository, within the guard's limits |
| Explorer | Maps unfamiliar code before planning | Read only |
| Test author | Writes failing tests from acceptance criteria; flags untestable criteria | Test folders only |
| Reviewer | Checks the diff against the spec, rules and ADRs | Read only |

A subagent exists only where it needs a separate context: for independence (test author, reviewer) or to keep bulk out of the builder's context (explorer). The builder works tasks in sequence by default; parallel builders run only on tasks the plan marks independent.

## Hard stops

The agent stops and asks before it adds or upgrades a dependency, changes a database schema, deletes files or data, changes anything outside the approved scope, edits a protected file, or makes an architecturally significant decision without an accepted ADR. A decision needs an ADR when it adds a dependency, service or data store; introduces a new pattern, layer or integration approach; departs from the governing architecture; sets a security or data-handling approach; or would be costly to reverse.

## Deterministic gates

Anything a script can check is a gate rather than an instruction. Gates are defined in `harness/gates.toml` and run by `harness/scripts/run_gates.py` before every commit (`verify` skill), in pre-commit, and in CI. Each run for a feature writes `specs/<id>/evidence/gates-<time>.json` with the status of every gate. Gate output is kept in evidence only for gates that never echo source code or data.

## Data boundary

Agents work against the local development environment and approved test or masked datasets only. Credentials for anything else are not available in the agent's environment. Test data is synthetic. Database client commands are recorded in the session log.

## Rule-writing conventions

Rules use RFC 2119 keywords and have an ID, an owner and a source. A rule is stated once and referenced by ID elsewhere. Rules are scoped by file pattern so the agent loads only what applies. When a requirement is ambiguous, the agent asks instead of assuming. `__rules_file__` stays under 200 lines; detail belongs in scoped rules and skills.

## Secure coding defaults

No secrets, connection strings or credentials in code, configuration, commits or evidence. Configuration comes from the environment. Database access is parameterised. Errors are handled explicitly. Logs carry identifiers and counts, never data values. Replace or extend these defaults with the organisation's secure coding standard by editing the rule sources.

## Data handling defaults

Customer data, masked or not, is never committed, logged, printed or written to evidence. Transformations of customer data are tested for preserved row counts and totals. Replace or extend with the organisation's data handling standard.

## Database defaults

Object references are schema-qualified. Schema changes go through versioned, reversible migration scripts. Data changes run in explicit transactions. Dynamic SQL is parameterised. Set-based operations are preferred. Replace or extend with the organisation's database standard.

## Stack profiles

The harness starts stack-neutral. The technology stack is chosen in an ADR during the first plan. Once the ADR is accepted, a person adds the matching profile:

```
python3 harness/scripts/add.py profile --list
python3 harness/scripts/add.py profile python
```

A profile adds rules, gates, pre-commit hooks, tool configuration and dependency allowlist entries, then prints the remaining steps, such as installing the gate tools. Agents cannot run `add.py`.

## Continuous integration

CI is where the gates cannot be skipped. The repository needs a pipeline that runs `python3 harness/scripts/run_gates.py --since <target branch> --strict` as a required check before merge. `harness/ci/` holds templates for Azure Pipelines and GitHub Actions. Build and deployment design is a separate decision, recorded in an ADR. The agent drafts pipeline changes as a diff for a person to apply, because pipeline files are protected. The harness lint fails if a pipeline exists without the strict gate step, and warns while there is none.

Protect the main branch: require the gate check and a pull request review, and route changes to `__rules_file__`, `harness/`, __agent_dirs__ and pipeline files to a maintainer (Azure DevOps required reviewers by path, or a GitHub CODEOWNERS file).

## Hooks and session log

| Hook | Behaviour |
| --- | --- |
<!-- agent:claude -->
| Guard (`harness/hooks/guard.py`, before file edits and shell commands) | Blocks edits to protected files, existing evidence and approval status; `--no-verify`; `add.py`; subagent writes outside their access. Asks the human before dependency commands |
<!-- /agent -->
<!-- agent:codex -->
| Guard (`harness/hooks/guard.py`, before file edits and shell commands) | Blocks edits to protected files, existing evidence and approval status; `--no-verify`; `add.py` |
| Execution policy (`.codex/rules/harness.rules`) | Prompts the human before dependency and database commands; forbids force-push and `add.py` |
<!-- /agent -->
| Event log (`harness/hooks/event_log.py`) | Records session start, guard decisions, approval requests, gate runs, commits, database commands, and protected-file drift at the end of each turn |

Each session writes `evidence/sessions/<date>_<session>.jsonl`, committed with the work. Records hold metadata only: event type, tool, file path, rule ID and outcome, never command text, tool output or file content. Review `guard_deny`, `guard_ask`, `approval_requested` and `protected_drift` events in each pull request.

## Knowledge loop

When a person corrects agent output, the agent logs it with `new.py correction`. The harness lint reports any tag with three unpromoted entries, and any severe entry, as a candidate rule. A rule that a script can check becomes a gate. After a model or agent-tool upgrade, run the scenarios in `harness/scenarios/` and add one whenever a correction becomes a rule.

## Brownfield adoption

In brownfield mode (`mode` in `harness/project.toml`), file-level gates check only files changed against the base branch, so new work meets the rules while existing code is grandfathered. Tests and the secret scan run in full.

1. Add the stack profile and install its tools.
2. Record the baseline once: `python3 harness/scripts/run_gates.py --baseline` writes `docs/baseline-<date>.md`, the starting debt register.
3. Record the existing architecture as ADRs with status Accepted.
4. Before the first change in an area, the explorer maps it; the first spec there records current behaviour, pinned by characterisation tests.
5. Each feature cleans up the files it touches. When a gate's baseline reaches zero, consider switching to greenfield mode.

## Changing the harness

1. Edit the canonical files: `__rules_file__`, `harness/rules/`, `harness/agents/`, `harness/skills/`, `harness/gates.toml`.
2. Run `python3 harness/scripts/sync_adapters.py` to regenerate the agent-tool copies and the rules table in `__rules_file__`.
3. Run `python3 harness/scripts/lint_harness.py` and, with the Python profile, `pytest harness/tests`.
4. Merge through a pull request reviewed by a maintainer.

<!-- agent:claude -->
Hook commands call `python3`. Where Python is installed as `python` or `py -3`, change the command in `.claude/settings.json`.
<!-- /agent -->
<!-- agent:codex -->
Hook commands call `python3`. Where Python is installed as `python` or `py -3`, change the command in `.codex/hooks.json`.
<!-- /agent -->

## Limits of the controls

| Control | Limit |
| --- | --- |
<!-- agent:claude -->
| Guard hook | Shell commands are checked on a best-effort basis |
<!-- /agent -->
<!-- agent:codex -->
| Guard hook | Hooks do not reliably see `apply_patch` edits; shell commands are checked on a best-effort basis |
<!-- /agent -->
| Turn-end drift check | Records changes; does not block. Changes a person makes during a session are recorded too |
<!-- agent:codex -->
| Execution policy | Matches command prefixes only |
<!-- /agent -->
| Local gates and pre-commit | Can be skipped locally; CI is authoritative |

An agent with write access can defeat any check inside its own workspace. The controls make deviation visible and slow; the pull request review and branch protection are the final control.
