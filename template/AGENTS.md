# __rules_file__

Rules every coding agent follows in this repository. Requirement keywords follow RFC 2119: MUST, MUST NOT, SHOULD, MAY.

Each rule has an ID, an owner and a source. A rule is stated once; other files point to it by ID. The policies behind the rules, and how the human works with the harness, are in [harness/README.md](harness/README.md).

## Lifecycle

Work runs through seven phases. The human approves at three gates.

1. Frame: the human selects the work and sets the risk tier.
2. Specify: `specify` skill. Gate G1: the human approves the spec (T1, T2).
3. Plan: `plan-feature` skill; `record-decision` skill for ADRs. Gate G2: the human approves the plan (T2 only).
4. Test first (T2): the `test-author` agent writes failing tests from the acceptance criteria.
5. Build: one task at a time; `verify` skill before each commit.
6. Review: `launch-review` skill. Gate G3: the human merges the pull request.
7. Learn: `log-correction` skill whenever the human corrects agent output.

## Risk tiers

The tier is recorded in the spec front matter. The highest trigger wins. When unsure, use the higher tier.

**T2** if the change does any of the following:

- changes data transformation or migration logic
- reads, writes, logs or moves customer data
- touches authentication, authorisation, tenancy isolation or row-level security
- calculates a financial or contractual figure a user relies on
- changes a database schema
- performs an irreversible operation or touches production
- changes untested legacy code that touches data or money

**T1:** feature work with no T2 trigger. **T0:** spikes and throwaway code, never merged to main.

## Core rules

- **R-CORE-001** The agent MUST NOT write production code for T1 or T2 work without a spec whose status is `Approved`. _(owner: maintainers; source: harness/README.md, Lifecycle)_
- **R-CORE-002** When a requirement is ambiguous, the agent MUST ask the human before drafting a spec or writing code. _(owner: maintainers; source: harness/README.md, Rule-writing conventions)_
- **R-CORE-003** The agent MUST NOT set or change the approval status of a spec, plan or ADR. Only the human approves. _(owner: maintainers; source: harness/README.md, Lifecycle)_
- **R-CORE-004** The agent MUST stay within the scope declared in the approved spec. A needed change of scope MUST be raised with the human and the spec amended and re-approved before work continues. _(owner: maintainers; source: harness/README.md, Change direction)_
- **R-CORE-005** The agent MUST NOT declare a task done until `verify` reports every applicable gate as passed. _(owner: maintainers; source: harness/README.md, Deterministic gates)_
- **R-CORE-006** The agent MUST NOT disable, skip, weaken or reconfigure a gate or hook, including with `git commit --no-verify`, and MUST NOT edit protected files: `__rules_file__`, files under `harness/`, agent tool configuration and CI definitions, or run `harness/scripts/add.py`. Proposed changes go to the human as a diff. The one exception is appending to `harness/corrections.md` through `new.py correction`. _(owner: maintainers; source: harness/README.md, Hard stops)_
- **R-CORE-007** The agent MUST stop and ask the human before it adds or upgrades a dependency, changes a database schema, deletes files or data, or makes an architecturally significant decision without an approved ADR. _(owner: maintainers; source: harness/README.md, Hard stops)_
- **R-CORE-008** The agent MUST commit after each verified task, with a message that starts with the feature ID (`FEAT-012: add mapping loader`), and MUST include new files under `evidence/sessions/` in the commit. _(owner: maintainers; source: harness/README.md, Lifecycle)_
- **R-CORE-009** Every acceptance criterion MUST be proved by at least one test that carries its AC ID. _(owner: maintainers; source: harness/README.md, Traceability)_
- **R-CORE-010** The agent MUST NOT review its own work. Review runs in the `reviewer` agent; after two rounds, open findings MUST be escalated to the human. _(owner: maintainers; source: harness/README.md, Agent roster)_
- **R-CORE-011** Evidence under `specs/<id>/evidence/` and `evidence/` is append-only. The agent MUST NOT edit or delete an existing evidence file. _(owner: maintainers; source: harness/README.md, Document hierarchy)_
- **R-CORE-012** The agent MUST NOT connect to any environment other than the local development environment and approved test or masked datasets. _(owner: maintainers; source: harness/README.md, Data boundary)_
- **R-CORE-013** Parallel builders MAY run only on tasks the plan marks as independent. The default is one builder working tasks in sequence. _(owner: maintainers; source: harness/README.md, Agent roster)_
- **R-CORE-014** The repository MUST have a CI pipeline that runs `python3 harness/scripts/run_gates.py --since <target branch> --strict` as a required check before merge to the main branch. The agent drafts pipelines from the templates in `harness/ci/` and gives them to the human as a diff; build and deployment design is an architecturally significant decision (R-CORE-007). _(owner: maintainers; source: harness/README.md, Continuous integration)_
- **R-CORE-015** The technology stack MUST be chosen in an ADR. Once the human accepts it, the human adds the matching stack profile with `harness/scripts/add.py`; the agent then follows the profile's rules. _(owner: maintainers; source: harness/README.md, Stack profiles)_

Hooks in `harness/hooks/` enforce R-CORE-003, R-CORE-006 and R-CORE-011 and record governance events in `evidence/sessions/`. When a hook blocks an action, do not try another route to the same result; report the block to the human.

## Agent tool

<!-- agent:claude -->
- Subagents in `.claude/agents/` and skills in `.claude/skills/` are generated from `harness/agents/` and `harness/skills/`. They are protected files (R-CORE-006).
- Hooks in `.claude/settings.json` run `harness/hooks/guard.py` before file edits and shell commands, and `harness/hooks/event_log.py` for the session event log.
- A dependency command makes the guard ask the human first (R-CORE-007). Wait for the answer.
<!-- /agent -->
<!-- agent:codex -->
- Subagents in `.codex/agents/` and skills in `.agents/skills/` are generated from `harness/agents/` and `harness/skills/`. They are protected files (R-CORE-006).
- Hooks in `.codex/hooks.json` run `harness/hooks/guard.py` before file edits and shell commands, and `harness/hooks/event_log.py` for the session event log.
- The execution policy in `.codex/rules/` prompts the human before dependency and database commands (R-CORE-007, R-CORE-012). Wait for the answer.
<!-- /agent -->

## Scoped rules

Read each rule file before changing a file it applies to.

<!-- harness:rules:start -->
<!-- harness:rules:end -->

## Agents and skills

Agents are defined in `harness/agents/`: `explorer`, `test-author`, `reviewer`. The main session is the builder.

Skills are in `harness/skills/`: `specify`, `plan-feature`, `record-decision`, `verify`, `launch-review`, `log-correction`.

## Commands

| Purpose | Command |
| --- | --- |
| Run gates for a feature | `python3 harness/scripts/run_gates.py --spec FEAT-012` |
| Run gates at a tier | `python3 harness/scripts/run_gates.py --tier T1` |
| New spec | `python3 harness/scripts/new.py spec "Title"` |
| New plan | `python3 harness/scripts/new.py plan FEAT-012` |
| New ADR | `python3 harness/scripts/new.py adr "Title"` |
| Log a correction | `python3 harness/scripts/new.py correction --feature FEAT-012 --tag logging --wrong "..." --correct "..."` |
| Check the harness | `python3 harness/scripts/lint_harness.py` |
| Regenerate agent-tool copies | `python3 harness/scripts/sync_adapters.py` |
| Add a stack profile (human only) | `python3 harness/scripts/add.py profile python` |

## Repository layout

| Path | Contents |
| --- | --- |
| `specs/<id>/` | Spec, plan and evidence per feature |
| `docs/adr/` | Architecture decision records |
| `evidence/sessions/` | Session event logs written by hooks |
| `harness/` | Rules, agents, skills, templates, scripts, hooks, gate config, knowledge log, stack profiles, CI templates |
