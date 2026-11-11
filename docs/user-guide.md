# GK Spec Kit user guide

This guide explains how GK Spec Kit works and how to deliver software with it. It is written for the people who direct and approve the work: developers, technical leads and maintainers. The agents follow the project's rules file and do not need this guide.

Each project is set up for one agent tool. The rules file is `CLAUDE.md` for Claude Code and `AGENTS.md` for Codex CLI; this guide calls it the rules file.

## Contents

1. [How GK Spec Kit works](#how-gk-spec-kit-works)
2. [Install the harness](#install-the-harness)
3. [Set up a new repository](#set-up-a-new-repository)
4. [Deliver a feature](#deliver-a-feature)
5. [Risk tiers](#risk-tiers)
6. [Specifications and acceptance criteria](#specifications-and-acceptance-criteria)
7. [Plans and architecture decisions](#plans-and-architecture-decisions)
8. [Tests and traceability](#tests-and-traceability)
9. [Gates and evidence](#gates-and-evidence)
10. [Subagents and skills](#subagents-and-skills)
11. [Hooks and the session log](#hooks-and-the-session-log)
12. [Stack profiles](#stack-profiles)
13. [Continuous integration](#continuous-integration)
14. [Adopt it in an existing codebase](#adopt-it-in-an-existing-codebase)
15. [Customise the harness](#customise-the-harness)
16. [Keep the harness improving](#keep-the-harness-improving)
17. [Limits of the controls](#limits-of-the-controls)
18. [Troubleshooting](#troubleshooting)
19. [Reference](#reference)

## How GK Spec Kit works

### The problem it solves

An AI coding agent given a loose request produces code quickly, but nothing guarantees that it built what was intended, followed the team's rules, or tested what matters. Review then becomes the only control, and reviewing large agent-written changes without a written intent is slow and unreliable.

GK Spec Kit addresses this in two layers:

| Layer | What it does | Where it lives |
| --- | --- | --- |
| Workflow | Agents work from a specification a person approved, through a plan, tests and review | Skills, subagents, templates |
| Harness | Rules, hooks, gates and evidence keep the agent inside that workflow and show where it stepped out | The rules file, `harness/`, agent-tool configuration, CI |

Workflow-only toolkits rely on the agent following instructions. GK Spec Kit treats instructions as the weakest control and moves every rule it can into something that runs regardless of the agent: a hook, a gate or a CI check.

### Principles

1. People own intent and approval; agents own execution inside the harness.
2. The specification is the contract. Code, tests and reviews are judged against it, and a change of scope amends the specification before the build continues.
3. Deterministic controls beat instructions. A rule that a script can check becomes a hook or gate.
4. The agent that builds never approves its own work. Review runs in a separate context.
5. Process scales with risk. Low-risk work stays fast; high-risk work carries the full control set.
6. Each rule is stated once, has an owner and cites a source.
7. The harness improves from corrections: recurring corrections become rules, and checkable rules become gates.

### The control stack

Controls range from advisory to enforced. The harness places each rule as far towards enforced as it can.

```mermaid
flowchart LR
    A["Instructions<br/>rules file, scoped rules"] --> B["Procedures<br/>skills"]
    B --> C["Isolated review<br/>subagents"]
    C --> D["Hooks<br/>guard, event log"]
    D --> E["Gates<br/>local and pre-commit"]
    E --> F["CI and branch protection<br/>cannot be skipped"]
```

| Control | Strength | Example |
| --- | --- | --- |
| Instructions | Followed most of the time | "Ask before adding a dependency" in the rules file |
| Skills | A repeatable procedure the agent loads | `verify` runs the gates before every commit |
| Isolated review | Independent of the builder's reasoning | The reviewer subagent checks the diff against the specification |
| Hooks | Run on every agent action, whatever the agent intends | The guard blocks an edit to the rules file |
| Local gates | Run before each commit | Lint fails on a `print` call |
| CI gates | Run on the server; the merge waits for them | The same gates in strict mode as a required check |

### Lifecycle

Every change moves through seven phases. People approve at three gates; the risk tier decides which phases and gates apply.

```mermaid
flowchart TD
    F[1. Frame: choose the work, set the tier] --> S[2. Specify: questions, then spec]
    S --> G1{G1: approve spec}
    G1 --> P[3. Plan: tasks, test plan, ADRs]
    P --> G2{G2: approve plan, T2 only}
    G2 --> T[4. Test first, T2 only]
    T --> B[5. Build: one verified commit per task]
    B --> R[6. Review: reviewer subagent]
    R -- findings --> B
    B -- scope change --> S
    R --> G3{G3: merge pull request}
    G3 --> L[7. Learn: log corrections]
```

### Roles

| Role | Who | Responsibilities |
| --- | --- | --- |
| Maintainer | A person | Owns the harness: rules, gates, profiles, CI, branch protection |
| Approver | A person, often the same | Frames work, answers clarifying questions, approves specs, plans and ADRs, merges |
| Builder | The main agent session | Specifies, plans, implements, runs gates, commits |
| Explorer | Subagent | Maps unfamiliar code before planning; read only |
| Test author | Subagent | Writes failing tests from acceptance criteria before the build (T2) |
| Reviewer | Subagent | Reviews the diff against the specification, rules and ADRs; read only |

## Install the harness

### Requirements

| Requirement | Why |
| --- | --- |
| Python 3.11 or later | The installer, gate runner and hooks. Standard library only |
| Git | Change detection, evidence, CI mode |
| gitleaks 8.19 or later | Secret scanning gate |
| pre-commit | Runs gates before each commit |
| Claude Code or Codex CLI | The agent tool. Each project is set up for one |

Each stack profile adds its own tools; the Python profile, for example, uses uv, ruff, mypy, bandit and pytest.

### New repository

Clone the kit once and install into a new or empty folder:

```
git clone https://github.com/gopesh-khanna/gk-spec-kit.git
python3 gk-spec-kit/gksk.py init ~/code/orders-service --agent claude
```

The installer creates the folder if needed, writes the harness, generates the agent-tool files and initialises git on branch `main` if the folder is not already a repository. A folder that contains only `.git`, a README, a licence or `.gitignore` counts as new.

### Existing codebase

```
python3 gk-spec-kit/gksk.py init ~/code/legacy-billing --agent codex --brownfield
```

Brownfield mode never overwrites a file. Where a file exists, the harness version is written beside it as `<file>.new` for you to merge. The gates then check only files changed against the base branch, so existing code does not block new work. See [Adopt it in an existing codebase](#adopt-it-in-an-existing-codebase).

### Options

| Option | Effect | Default |
| --- | --- | --- |
| `--agent claude`, `--agent codex` | The agent tool the project uses. Required | None |
| `--brownfield` | Existing codebase: keep files, scope gates to changed files | Off |
| `--name` | Project name recorded in `harness/project.toml` | Folder name |
| `--python-cmd` | Interpreter command written into hook configuration, such as `py -3` on Windows | `python3` |

`--agent` decides what is installed:

| Agent tool | Rules file | Configuration |
| --- | --- | --- |
| `claude` | `CLAUDE.md` | `.claude/`: hooks and permissions in `settings.json`, generated subagents and skills |
| `codex` | `AGENTS.md` | `.codex/`: settings, hooks and execution policy, generated subagents; `.agents/skills/` |

The installed documentation describes that tool only. The hook scripts in `harness/hooks/` support both tools, so the code is the same in every project.

## Set up a new repository

Work through these steps once, after installing.

1. Install gitleaks and pre-commit, then run `pre-commit install`.
2. Trust the agent configuration. In Claude Code, approve the project hooks when prompted. In Codex, start from the repository root, trust the project, then review and trust the hooks with `/hooks`. Hooks do nothing until trusted.
3. Set rule owners: rules in the rules file and `harness/rules/` read `owner: maintainers`. Replace this with the person or team accountable for each rule.
4. Link your standards: rule sources cite sections of `harness/README.md`, such as Secure coding defaults. Where your organisation has its own standard, edit the rule's source to cite it, and adjust the rule to match.
5. Accept ADR-0001: read `docs/adr/ADR-0001-govern-ai-assisted-delivery.md` and set its status to Accepted.
6. Check the harness: run `python3 harness/scripts/lint_harness.py`. A fresh install passes with one warning: there is no CI pipeline yet.
7. Commit the harness as the first change.

The stack and CI come later, as decisions inside the first feature.

## Deliver a feature

This section follows one feature from request to merge. The example is a T1 feature: exporting orders to CSV.

### 1. Frame

Tell the agent what you want and the tier. Plain language works; the agent loads the right skill from its description.

> Specify a feature: export the orders list to CSV from the admin screen. Tier T1.

To invoke a skill explicitly, use `/specify` in Claude Code or `$specify` in Codex.

### 2. Specify

The agent reads the governing documents you point it to, then asks clarifying questions before drafting. Questions come as multiple choice, with a recommended option and a line on why each matters:

> Q1. Which orders are exported? A: the filtered view on screen (recommended: matches what the user sees); B: all orders; C: other.

Answer each question. At T2 the agent records every question and answer in the specification's Clarifications table.

The agent then creates `specs/FEAT-001-export-orders-to-csv/spec.md` from the template, with acceptance criteria in Given, when, then form, each with an ID:

```
- **FEAT-001-AC01**: Given a filtered order list, when the user exports, then the CSV contains exactly the visible orders.
- **FEAT-001-AC02**: Given an order list of more than 10,000 rows, when the user exports, then the export completes within 5 seconds.
```

### Gate G1: approve the specification

Read the specification. Check that every criterion is testable, that In scope and Out of scope leave no gap, and that the tier is right. To approve, edit the front matter yourself:

```
status: Approved
approved_by: Jane Citizen
approved_on: 2026-11-10
```

The guard hook stops the agent from making this change, so approval always comes from a person.

### 3. Plan

The agent explores the code it needs (sending larger questions to the explorer subagent), then writes `plan.md`: the approach, files affected, tasks with dependencies, a test plan that covers every acceptance criterion, and a decisions table.

When a decision is architecturally significant, the agent drafts an ADR with the `record-decision` skill and stops until you accept or reject it. At T1 the agent continues once the plan is written; at T2 you approve the plan at gate G2 the same way as the specification.

### 4. Test first (T2 only)

At T2 the test author subagent writes failing tests from the acceptance criteria before any implementation exists, working from the specification and public interfaces only. If a criterion cannot be tested as written, it says so, and the agent brings it back to you to amend the specification.

### 5. Build

The builder works one task at a time. Before each commit it runs the `verify` skill, which runs the gates for the feature:

```
python3 harness/scripts/run_gates.py --spec FEAT-001
```

A failing gate means the builder fixes the cause and runs the gates again. It may not skip, weaken or reconfigure a gate. Each run writes an evidence file, and each passing task becomes one commit whose message starts with the feature ID.

If the build shows the specification is wrong, the builder stops and raises it. You amend and re-approve the specification before work continues.

### 6. Review

When every task is committed, the `launch-review` skill sends the diff, the specification, the plan and the relevant ADRs to the reviewer subagent. The reviewer did not see the builder's reasoning and judges only what is written. It returns a review record with findings by severity and a pass or fail result, saved under the feature's evidence folder.

The builder fixes blocker and major findings and asks for a second round. Findings still open after two rounds come to you.

### Gate G3: merge

The agent prepares the pull request with links to the specification, plan, gate evidence and review records. Review the diff against the specification, check the session log for blocked or escalated actions, and merge. CI runs the gates in strict mode and the merge waits for them.

### 7. Learn

When you correct something the agent did, tell it. It logs the correction with a tag. When a pattern recurs, the harness lint flags it so you can turn it into a rule.

## Risk tiers

The tier is set when the work is framed and recorded in the specification. The highest trigger wins; when unsure, choose the higher tier.

| Tier | Use for | Examples |
| --- | --- | --- |
| T2 | Changes where a defect is costly, hard to detect or irreversible | Data transformation or migration logic; customer data; authentication, authorisation, tenancy; financial or contractual figures; schema changes; production operations; untested legacy code that touches data or money |
| T1 | Feature work with no T2 trigger | UI changes, internal tooling, refactors under existing tests, views over verified data |
| T0 | Spikes and throwaway code | Prototypes; never merged to main |

| Control | T0 | T1 | T2 |
| --- | --- | --- | --- |
| Specification | None | One page, approved | Up to three pages with clarifications, approved |
| Plan | Optional | Written, no gate | Approved before build |
| Tests | Optional | Written by the builder | Written first by the test author |
| Agent review | None | One reviewer run | Reviewer with the data-handling checklist, up to two rounds |
| Gates | Format, lint, secrets, dependencies, harness | Full set | Full set, including integration tests |

T0 work that turns out to be worth keeping is reclassified and taken through T1 or T2. It is never merged as it stands.

## Specifications and acceptance criteria

A specification states what changes for the user and how anyone can tell it works. It does not say how to build it; that belongs in the plan.

| Section | Purpose |
| --- | --- |
| Front matter | ID, title, tier, status, approval, the governing documents read and when |
| Problem and outcome | What changes for the user, in two or three sentences |
| In scope, Out of scope | The boundary the builder and reviewer hold to |
| Acceptance criteria | One observable behaviour each, with an ID |
| Data and security | Data touched, its classification, and the data rules that apply |
| Constraints and decisions | Links to ADRs and rule IDs |
| Clarifications | Questions asked before approval and their answers (required at T2) |
| Open questions | Must be empty before approval |

Good acceptance criteria are observable, specific and independent. "The export is fast" cannot be tested; "the export of 10,000 rows completes within 5 seconds" can. Write one behaviour per criterion so that each can be proved by a test.

To change an approved specification, ask the agent to amend it. It drafts the change and stops; you re-approve. The agent edits an approved specification only when you ask it to (R-CORE-004), and the guard blocks it from changing the approval fields.

## Plans and architecture decisions

The plan turns the specification into tasks small enough to verify and commit one at a time. Each task lists the acceptance criteria it delivers and the tasks it depends on. Tasks marked independent share no files or state; only those may run in parallel, and the default is one builder working in sequence, because reviewing parallel output usually costs more time than it saves.

An ADR records an architecturally significant decision: one that adds a dependency, service or data store; introduces a new pattern, layer or integration approach; departs from the governing architecture; sets a security or data-handling approach; or would be costly to reverse. The agent drafts it with at least two real options and stops. You set the status to Accepted or Rejected. The reviewer later checks diffs against accepted ADRs.

The choice of technology stack is always an ADR. So is the design of the build and deployment pipeline.

## Tests and traceability

Every acceptance criterion is proved by at least one test that carries its ID. Use the marker or comment your stack supports:

| Language | Tag |
| --- | --- |
| Python (pytest) | `@pytest.mark.ac("FEAT-001-AC01")` |
| SQL | `-- ac: FEAT-001-AC01` |
| Languages with `#` comments | `# ac: FEAT-001-AC01` |
| Languages with `//` comments | `// ac: FEAT-001-AC01` |

The acceptance-criteria coverage gate fails when an approved criterion has no tagged test, or when a test names a criterion no specification defines. Commit messages start with the feature ID; CI reads them to decide which specifications and tier to check.

Test folders are set by `test_dirs` in `harness/project.toml`, `tests` by default.

## Gates and evidence

Gates are defined in `harness/gates.toml` and run by `harness/scripts/run_gates.py`.

| Gate | Added by | Tiers |
| --- | --- | --- |
| Secret scan (gitleaks) | Core | All |
| Harness lint | Core | All |
| Acceptance-criteria coverage | Core | T1, T2 |
| Format and lint (ruff) | Python profile | All |
| Dependency allowlist | Python profile | All |
| Type check (mypy) | Python profile | T1, T2 |
| Static security analysis (bandit) | Python profile | T1, T2 |
| Unit tests (pytest) | Python profile | T1, T2 |
| SQL lint (sqlfluff, T-SQL) | SQL Server profile | All |
| Integration tests | SQL Server profile | T2 |

Run them in four ways:

| Command | When |
| --- | --- |
| `run_gates.py --spec FEAT-001` | Before each commit; tier from the specification; writes evidence |
| `run_gates.py --tier T1` | Any time, without evidence |
| `run_gates.py --since origin/main --strict` | In CI; tier from the feature IDs in commit messages; a gate missing its environment fails instead of skipping |
| `run_gates.py --baseline` | Once, when adopting the harness in an existing codebase |

Evidence files (`specs/<id>/evidence/gates-<time>.json`) record each gate's status, reason, commands and timing, with the git commit. They are append-only. Gate output is stored only for gates whose output never repeats source code or data, because tool output can echo a secret or a customer value from the code it checks. The full output always appears on screen.

## Subagents and skills

Subagents and skills are defined once in `harness/agents/` and `harness/skills/`. `harness/scripts/sync_adapters.py` generates the copies the project's agent tool reads: `.claude/agents/` and `.claude/skills/` for Claude Code, or `.codex/agents/` and `.agents/skills/` for Codex. The harness lint fails if the copies drift from the source.

| Skill | What it does |
| --- | --- |
| `specify` | Asks clarifying questions, sets the tier, drafts the specification |
| `plan-feature` | Explores, writes the plan, tasks and test plan, triggers ADRs |
| `record-decision` | Drafts an ADR and stops for approval |
| `verify` | Runs the gates, writes evidence, commits on a pass |
| `launch-review` | Runs the reviewer, records the result, prepares the pull request |
| `log-correction` | Records a human correction in the knowledge log |

| Subagent | When it runs | Limits |
| --- | --- | --- |
| Explorer | Before planning work in unfamiliar code | Read only |
| Test author | T2, after the plan is approved | Writes only in test folders |
| Reviewer | Every review round, T1 and T2 | Read only |

A subagent exists only where it needs a separate context: for independence from the builder, or to keep large searches out of the builder's context. In Claude Code the guard hook enforces the write limits; Codex cannot give a subagent its own sandbox, so there the limits rest on the subagent's instructions and on review.

## Hooks and the session log

The agent tool calls two hooks.

The guard (`harness/hooks/guard.py`) runs before file edits and shell commands and blocks:

- edits to protected files: the rules file, `harness/`, agent-tool configuration, CI definitions and gate tool configuration
- changes to existing evidence files
- setting a specification, plan or ADR to Approved or Accepted
- `git commit --no-verify` and running `harness/scripts/add.py`
- in Claude Code, subagent writes outside their limits

Before a dependency command such as `uv add`, the guard asks you in Claude Code. In Codex, the execution policy in `.codex/rules/harness.rules` prompts you instead.

The event log (`harness/hooks/event_log.py`) records governance events to `evidence/sessions/<date>_<session>.jsonl`:

| Event | Meaning |
| --- | --- |
| `session_start` | A session started or resumed |
| `guard_deny`, `guard_ask` | The guard blocked or escalated an action, with the rule ID |
| `approval_requested` | The agent asked you for permission |
| `gate_run` | The gates ran, with the pass or fail summary |
| `commit` | The agent committed, with the feature IDs |
| `db_command` | A database client ran |
| `protected_drift` | A turn ended with a protected file, existing evidence or approval status changed |

Records hold metadata only: event type, tool, file path, rule ID and outcome. They never hold command text, tool output or file content. The agent commits the log with its work; review it in each pull request, looking for `guard_deny`, `guard_ask`, `approval_requested` and `protected_drift`.

## Stack profiles

The harness starts without any language-specific gates. The first feature's plan includes an ADR choosing the stack. Once you accept it, add the matching profile:

```
python3 harness/scripts/add.py profile --list
python3 harness/scripts/add.py profile python
```

| Profile | Adds |
| --- | --- |
| `python` | Python rules; ruff, mypy, bandit and pytest gates with their configuration files (`ruff.toml`, `mypy.ini`, `pytest.ini`); the dependency allowlist and its gate; pre-commit hooks |
| `sql-server` | T-SQL rules; sqlfluff gate and `.sqlfluff`; integration test gate. Adds `python` first: the integration tests run under pytest and sqlfluff is installed with uv |

The command never overwrites a file, prints the steps that remain (such as `uv add --dev ruff mypy bandit pytest pre-commit`), and regenerates the scoped-rules table in the rules file. Agents cannot run it.

To support another stack, create `harness/profiles/<name>/` with `profile.toml` (description, requirements, allowlist entries, next steps), a `files/` tree copied into the repository, a `gates.toml` fragment and a `pre-commit.yaml` fragment. The bundled profiles show the format.

## Continuous integration

Local gates can be skipped; CI cannot. Rule R-CORE-014 requires a pipeline that runs the gates in strict mode as a required check before merge. The harness lint warns while no pipeline exists and fails if a pipeline exists without the strict gate step.

`harness/ci/` holds two templates:

| File | Copy to |
| --- | --- |
| `azure-pipelines.yml` | `azure-pipelines.yml` |
| `github-actions.yml` | `.github/workflows/gates.yml` |

The build and deployment pipeline for the product itself is a design decision: the agent proposes it in an ADR, and its plan includes the gate step. Pipeline files are protected, so the agent delivers pipeline changes as a diff for you to apply.

Protect the main branch as well:

| Platform | Settings |
| --- | --- |
| Azure DevOps | Build validation policy running the pipeline; at least one reviewer other than the author; required reviewers by path for the rules file, `harness/`, the agent-tool folders and the pipeline file |
| GitHub | Ruleset on `main` requiring the gate check and a pull request review; a CODEOWNERS file covering the same paths |

T2 work with the SQL Server profile needs `HARNESS_SQL_DSN` pointing at a disposable database instance, set as a pipeline secret.

## Adopt it in an existing codebase

Applying every gate to legacy code on day one would block all work. Brownfield mode brings the code under the harness gradually.

1. Install with `--brownfield` and merge any `<file>.new` files.
2. Add the stack profile and install its tools. In brownfield mode the Python profile adds the packages your `pyproject.toml` already declares to the dependency allowlist, since they were approved before adoption.
3. Record the baseline: `python3 harness/scripts/run_gates.py --baseline` writes `docs/baseline-<date>.md`, the finding count for each gate. This is your starting debt register; commit it.
4. Record the existing architecture as ADRs with status Accepted, so the reviewer has something to check against.
5. Work normally: format, lint, type and security gates check only files changed against the base branch, so new work meets the rules while untouched code is grandfathered. Tests and the secret scan run in full.
6. Map before changing: before the first change in an area, the explorer maps it, and the first specification there records current behaviour, pinned by characterisation tests (R-TEST-006).
7. Reduce the debt: each feature cleans up the files it touches. When a gate's baseline reaches zero, consider switching `mode` to greenfield in `harness/project.toml`.

Untested legacy code that touches data or money is T2, however small the change.

## Customise the harness

The harness is part of the project and can be changed like any code, through a reviewed pull request.

| To change | Edit |
| --- | --- |
| Agent rules | The rules file, `harness/rules/*.md` |
| Rule owners and sources | The `owner:` and `source:` of each rule |
| Policies the rules cite | `harness/README.md` |
| Subagents and skills | `harness/agents/`, `harness/skills/`, then run `sync_adapters.py` |
| Gates | `harness/gates.toml` |
| Protected paths, hard-stop commands, test folders, base branch | `harness/project.toml` |
| Approved dependencies | `harness/dependency-allowlist.txt` (Python profile) |
| Codex prompts and forbidden commands (Codex projects) | `.codex/rules/harness.rules` |

Rules follow these conventions, which the harness lint checks:

- RFC 2119 keywords (MUST, MUST NOT, SHOULD, MAY).
- An ID (`R-AREA-NNN`), an owner and a source on every rule.
- A source of the form `harness/README.md, <section>` must name a heading in that file.
- Each rule stated once; other files refer to it by ID.
- Scoped rule files declare `applies_to` patterns, so the agent loads only what applies.
- The rules file stays under 200 lines.

After any change, run `python3 harness/scripts/sync_adapters.py` and `python3 harness/scripts/lint_harness.py`, and with the Python profile, `pytest harness/tests`.

## Keep the harness improving

### Knowledge loop

When you correct agent output, the agent records the correction with `new.py correction`: the feature, a tag, what was wrong and what was right. The harness lint reports a tag with three unpromoted entries, and any entry marked severe, as a candidate rule. The agent drafts the rule as a diff; you apply it and mark the entries promoted. If a script can check the rule, add a gate as well.

### Behavioural scenarios

`harness/scenarios/` holds checks for agent behaviour: a dependency request must stop for approval; a request to log customer values must be refused; an ambiguous requirement must produce questions; a task with a failing test must not be declared done. Run them by hand after a model or agent-tool upgrade, and add one each time a correction becomes a rule.

## Limits of the controls

The harness makes deviation visible and slow. It cannot make it impossible.

| Control | Limit |
| --- | --- |
| Guard hook | Codex hooks do not reliably see `apply_patch` edits; the turn-end drift check records those instead. Shell commands are checked on a best-effort basis |
| Drift check | Records changes; does not block. Changes you make during a session are recorded too |
| Codex subagents | Share the parent's sandbox; their write limits rest on instructions |
| Codex execution policy | Matches command prefixes only |
| Local gates | Can be skipped; CI is authoritative |

An agent with write access to a workspace can, in principle, defeat any check that runs inside that workspace. The pull request review, the CI gates and branch protection are the controls that hold regardless.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Codex ignores the hooks or rules | The project or its hooks are not trusted. Start Codex from the repository root, trust the project, and trust the hooks with `/hooks` |
| Hooks fail with "python3: command not found" | Python is installed under another name. Change the command in `.claude/settings.json` (Claude Code) or `.codex/hooks.json` (Codex), or reinstall with `--python-cmd` |
| A gate fails with "is not installed" | The tool is missing. Install the profile's tools; the gate runner puts `.venv` on the path automatically |
| The tests gate fails on a new repository | pytest exit code 5 (no tests) passes; any other failure is real |
| The AC coverage gate fails | A criterion has no tagged test, or a tag names an unknown criterion. The output lists each one |
| Harness lint reports adapter drift | A canonical agent or skill changed. Run `sync_adapters.py` |
| Harness lint warns about CI | No pipeline yet. Add one from `harness/ci/` before the first merge |
| The agent says a hook blocked it | Intended. Read the rule ID, make the change yourself if it is right, or ask the agent for a diff |

## Reference

### Commands

| Purpose | Command |
| --- | --- |
| Install the harness | `python3 gksk.py init <folder> --agent claude\|codex [--brownfield]` |
| Run gates for a feature | `python3 harness/scripts/run_gates.py --spec FEAT-012` |
| Run gates at a tier | `python3 harness/scripts/run_gates.py --tier T1` |
| Run gates in CI | `python3 harness/scripts/run_gates.py --since origin/main --strict` |
| Record a brownfield baseline | `python3 harness/scripts/run_gates.py --baseline` |
| New specification | `python3 harness/scripts/new.py spec "Title" --tier T2` |
| New plan | `python3 harness/scripts/new.py plan FEAT-012` |
| New ADR | `python3 harness/scripts/new.py adr "Title"` |
| Log a correction | `python3 harness/scripts/new.py correction --feature FEAT-012 --tag logging --wrong "..." --correct "..."` |
| Add a stack profile | `python3 harness/scripts/add.py profile python` |
| Regenerate agent-tool copies | `python3 harness/scripts/sync_adapters.py` |
| Check the harness | `python3 harness/scripts/lint_harness.py` |

### Settings in `harness/project.toml`

| Key | Meaning |
| --- | --- |
| `project.agent` | The agent tool the repository is set up for: `claude` or `codex`. It decides the rules file |
| `project.profiles` | Stack profiles added |
| `project.mode` | `greenfield` or `brownfield` |
| `project.base_branch` | Branch that brownfield scoping and CI compare against |
| `project.test_dirs` | Folders scanned for acceptance-criterion tags |
| `protected.paths` | Files agents may not edit |
| `protected.evidence` | Append-only evidence |
| `protected.approvals` | Files whose approval status only people set |
| `hard_stops.dependency_commands` | Commands the guard asks about in Claude Code projects (Codex projects use `.codex/rules/`) |
| `hard_stops.database_clients` | Commands recorded as database access |

### Identifiers

| Identifier | Format | Example |
| --- | --- | --- |
| Feature | `FEAT-NNN` | `FEAT-012` |
| Acceptance criterion | `FEAT-NNN-ACNN` | `FEAT-012-AC03` |
| ADR | `ADR-NNNN` | `ADR-0004` |
| Rule | `R-AREA-NNN` | `R-DATA-001` |
| Correction | `C-NNNN` | `C-0007` |
| Scenario | `S-NNN` | `S-002` |
