---
name: log-correction
description: Records a correction the human made to agent output in the knowledge log, and drafts a rule proposal when a pattern recurs. Use whenever the human corrects, rejects or rewrites what an agent produced.
---

# Log a correction

## Steps

1. **Record it**, in neutral terms and without customer data:

   `uv run python harness/scripts/new.py correction --feature <id> --tag <tag> --wrong "<what was done>" --correct "<what should have been done>" [--severe]`

   Use an existing tag from `harness/corrections.md` where one fits, so recurrences are counted together. Mark `--severe` for data exposure, a wrong financial figure or a broken control.
2. **Check for a pattern:** `uv run python harness/scripts/lint_harness.py`. Its warnings list tags with three or more unpromoted entries and any unpromoted severe entry.
3. **When a pattern is reported**, draft a rule for the human. The proposal includes:
   - the file it belongs in (`__rules_file__` or a file in `harness/rules/`)
   - a new rule ID, its MUST or SHOULD wording, owner and source
   - the correction entries it comes from
   - whether a script could check it, in which case propose the gate as well

   Present the proposal as a diff. Do not apply it (R-CORE-006).
4. Once the human applies a rule, they set `Promoted:` on the source entries to the new rule ID.
