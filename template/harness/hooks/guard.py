"""PreToolUse guard for Claude Code and Codex.

Blocks (deny):
  - writes to protected files: AGENTS.md, CLAUDE.md, harness/, agent tool config, CI (R-CORE-006)
  - changes to an existing evidence file (R-CORE-011)
  - setting a spec, plan or ADR status to Approved or Accepted (R-CORE-003)
  - bypassing git hooks with --no-verify (R-CORE-006)
  - running harness/scripts/add.py, which changes the harness (R-CORE-006)
  - Claude Code subagents acting outside their access: explorer and reviewer may
    not write; test-author may write only in the test folders

Escalates (ask, Claude Code only):
  - dependency commands such as 'uv add' (R-CORE-007). In Codex the execution
    policy rules in .codex/rules/ prompt for these instead.

Every block and escalation is recorded in the session log. Shell commands are
checked on a best-effort basis: redirection targets and the file arguments of
rm, mv, cp, tee, truncate, sed -i and similar. The pull request review is the
final control.

Usage (from hook configuration):
    python3 harness/hooks/guard.py --agent claude|codex
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any

from _hooklib import (
    FILE_TOOLS,
    adds_approval,
    file_targets,
    load_project,
    log_event,
    read_event,
    relative_path,
    repo_root,
    shell_command,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from _common import Project, matches  # noqa: E402

READ_ONLY_AGENTS = {"explorer", "reviewer"}
TEST_ONLY_AGENTS = {"test-author"}
WRITE_COMMANDS = {"rm", "mv", "cp", "tee", "truncate", "touch", "chmod", "ln", "install", "dd"}
REDIRECT_RE = re.compile(r"(?<![0-9&])>{1,2}\s*([^\s;|&<>]+)")
SEGMENT_SPLIT_RE = re.compile(r"\|\||&&|[;|\n]")
ADD_SCRIPT_RE = re.compile(r"harness/scripts/add\.py\b")
NO_VERIFY_RE = re.compile(r"\bgit\b[^;&|]*\b(commit|push|merge)\b[^;&|]*(--no-verify|\s-n\b)")


class Decision:
    def __init__(self, action: str, rule: str, reason: str, paths: list[str] | None = None) -> None:
        self.action = action  # deny | ask
        self.rule = rule
        self.reason = reason
        self.paths = paths or []


def check_file_write(
    project: Project, root: Path, rel: str, text: str | None, event: dict[str, Any]
) -> Decision | None:
    subagent = str(event.get("agent_type") or "")
    if subagent in READ_ONLY_AGENTS:
        return Decision("deny", "R-CORE-010", f"the {subagent} agent is read-only", [rel])
    if subagent in TEST_ONLY_AGENTS and not any(rel.startswith(d.rstrip("/") + "/") for d in project.test_dirs):
        return Decision(
            "deny", "R-CORE-010", f"the {subagent} agent may write only in {', '.join(project.test_dirs)}", [rel]
        )
    if matches(rel, project.protected):
        return Decision(
            "deny", "R-CORE-006", f"{rel} is a protected harness file; propose the change to the human as a diff", [rel]
        )
    if matches(rel, project.evidence) and (root / rel).exists():
        return Decision(
            "deny", "R-CORE-011", f"{rel} is existing evidence and is append-only; write a new file instead", [rel]
        )
    if matches(rel, project.approvals) and adds_approval(text) and not adds_approval(_current(root / rel)):
        return Decision("deny", "R-CORE-003", f"only the human sets the approval status of {rel}", [rel])
    return None


def _current(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def shell_write_targets(command: str) -> list[str]:
    """Paths a shell command is likely to write: redirect targets and write-command operands."""
    targets = [match.group(1) for match in REDIRECT_RE.finditer(command)]
    for segment in SEGMENT_SPLIT_RE.split(command):
        try:
            tokens = shlex.split(segment)
        except ValueError:
            tokens = segment.split()
        if not tokens:
            continue
        name = Path(tokens[0]).name
        in_place = name in {"sed", "perl"} and any(t.startswith("-i") or t.startswith("-pi") for t in tokens[1:])
        git_restore = name == "git" and len(tokens) > 1 and tokens[1] in {"checkout", "restore", "rm", "mv"}
        if name in WRITE_COMMANDS or in_place or git_restore:
            targets.extend(t for t in tokens[1:] if not t.startswith("-"))
    return targets


def check_shell(project: Project, root: Path, command: str, agent: str, event: dict[str, Any]) -> Decision | None:
    if NO_VERIFY_RE.search(command):
        return Decision("deny", "R-CORE-006", "bypassing git hooks with --no-verify is not allowed")
    if ADD_SCRIPT_RE.search(command):
        return Decision(
            "deny", "R-CORE-006", "stack profiles are added by the human; ask them to run harness/scripts/add.py"
        )
    for target in shell_write_targets(command):
        rel = relative_path(root, target)
        if rel is None:
            continue
        decision = check_file_write(project, root, rel, None, event)
        if decision is not None:
            return decision
    if agent == "claude":
        lowered = " " + " ".join(command.split()) + " "
        for prefix in project.dependency_commands:
            if f" {prefix.strip()} " in lowered or lowered.startswith(f" {prefix.strip()} "):
                return Decision(
                    "ask", "R-CORE-007", f"'{prefix.strip()}' changes dependencies and needs the human's approval"
                )
    return None


def evaluate(event: dict[str, Any], agent: str, root: Path) -> Decision | None:
    project = load_project(root)
    tool = event.get("tool_name")
    if tool in FILE_TOOLS:
        for rel, text in file_targets(event, root):
            decision = check_file_write(project, root, rel, text, event)
            if decision is not None:
                return decision
        return None
    command = shell_command(event)
    if command:
        return check_shell(project, root, command, agent, event)
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harness PreToolUse guard")
    parser.add_argument("--agent", choices=["claude", "codex"], required=True)
    args = parser.parse_args(argv)
    try:
        event = read_event()
        root = repo_root()
        decision = evaluate(event, args.agent, root)
    except Exception as exc:  # noqa: BLE001 - fail open: a guard bug must not stop all work
        print(f"harness guard error (action allowed): {exc}", file=sys.stderr)
        return 0
    if decision is None:
        return 0

    prefix = "Blocked by harness rule" if decision.action == "deny" else "Harness rule"
    reason = f"{prefix} {decision.rule}: {decision.reason}."
    log_event(root, event, args.agent, f"guard_{decision.action}", rule=decision.rule, paths=decision.paths)
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision.action,
            "permissionDecisionReason": reason,
        }
    }
    print(json.dumps(output))
    if decision.action == "deny":
        # Exit 2 blocks in both tools even where the JSON form is not honoured.
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
