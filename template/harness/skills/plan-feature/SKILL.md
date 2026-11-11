---
name: plan-feature
description: Turns an approved spec into a plan with small ordered tasks, a test plan mapped to acceptance criteria, and ADRs for significant decisions. Use after a spec is approved and before any implementation.
---

# Plan a feature

## Preconditions

The spec at `specs/<id>/spec.md` has `status: Approved`. If not, stop and tell the human (R-CORE-001).

## Steps

1. **Explore.** For any area of the codebase you have not read, send a focused question to the `explorer` agent. Keep its findings; do not re-read what it already mapped.
2. **Create the plan:** `uv run python harness/scripts/new.py plan <id>` writes `specs/<id>/plan.md` from the template.
3. **Write the approach** in one short paragraph and list the files affected.
4. **Break the work into tasks.** Each task:
   - is small enough to verify and commit on its own
   - lists the AC IDs it delivers
   - names the tasks it depends on
   - is marked `Independent: Yes` only when it shares no files or state with other open tasks
5. **Write the test plan.** Every AC ID appears at least once, with its test type (unit, integration) and location.
6. **Record decisions.** For each decision, check the ADR triggers in the `record-decision` skill. Significant decisions get an ADR; minor ones go in the plan's Decisions table.
7. **List risks** that could change scope, cost or approach.
8. **Present the plan.**
   - T2: stop. The human approves the plan (gate G2) and any Proposed ADRs before the test-first phase.
   - T1: proceed to build unless an ADR is waiting for approval.

## After approval (T2)

Send the `test-author` agent the spec, the plan and the public interfaces. Take any criteria it flags to the human before building.
