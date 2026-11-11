@AGENTS.md

## Claude Code

- Subagents in `.claude/agents/` and skills in `.claude/skills/` are generated from `harness/agents/` and `harness/skills/`. They are protected files (R-CORE-006).
- Hooks in `.claude/settings.json` run `harness/hooks/guard.py` before file edits and shell commands, and `harness/hooks/event_log.py` for the session event log.
- A dependency command makes the guard ask the human first (R-CORE-007). Wait for the answer.
