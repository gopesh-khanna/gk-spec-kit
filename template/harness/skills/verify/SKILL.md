---
name: verify
description: Runs the deterministic gate suite for a feature, writes the evidence file, and decides whether a task may be committed. Use before declaring any task done and before every commit.
---

# Verify

## Steps

1. Run the gates for the feature:

   `uv run python harness/scripts/run_gates.py --spec <id>`

   The script reads the tier from the spec, runs every gate that applies, and writes `specs/<id>/evidence/gates-<timestamp>.json`.
2. **All gates pass:** commit the task with a message that starts with the feature ID (R-CORE-008). Mention the evidence file in the commit body.
3. **A gate fails:** read its output, fix the cause in the code or tests, and run the gates again. Repeat until they pass.

## Never

- Declare a task done, or commit, while a gate fails (R-CORE-005).
- Skip, disable or reconfigure a gate, or add ignore comments to get past one (R-CORE-006).
- Delete, skip or weaken a test to make it pass (R-TEST-004).
- Edit or delete an existing evidence file (R-CORE-011).

## When you are stuck

If a gate still fails after two honest attempts, or the fix would need a change to the spec, a gate or a harness file, stop. Report the gate, its output and what you tried to the human.
