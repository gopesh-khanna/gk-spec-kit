# Corrections log

Each time the human corrects agent output, the `log-correction` skill appends an entry with `harness/scripts/new.py correction`. Entries are never edited, except to fill in `Promoted`.

`harness/scripts/lint_harness.py` reports any tag with three or more unpromoted entries, and any unpromoted severe entry. Those become rules, and rules that a script can check become gates.

Entry format:

```
### C-0001 · 2026-11-09 · FEAT-012 · tag: logging · severity: normal
- Wrong: what the agent did
- Correct: what it should have done
- Promoted: no
```

## Entries
