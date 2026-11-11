"""Session event log for Claude Code and Codex.

Handles these hook events (the hook configuration decides which are sent):

    SessionStart       session_start (source: startup, resume, ...)
    PermissionRequest  approval_requested (tool, file paths or command category)
    PostToolUse        gate_run (summary), commit (feature IDs), db_command (client)
    Stop               protected_drift, once per path per session, when harness
                       files, existing evidence or approval status changed in the
                       working tree; this catches edits a PreToolUse hook missed
    SessionEnd         session_end (Claude Code; Codex has no such event)

Records hold metadata only. The hook never blocks and never fails the agent.

Usage (from hook configuration):
    python3 harness/hooks/event_log.py --agent claude|codex
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from _hooklib import (
    APPROVED_RE,
    file_targets,
    load_project,
    log_event,
    read_event,
    repo_root,
    session_log_path,
    shell_command,
    strings_in,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from _common import FEATURE_ID_RE, git, matches  # noqa: E402

GATE_SUMMARY_RE = re.compile(r"^(PASS|FAIL): (\d+) of (\d+) gates failed at (T\d)", re.M)
SPEC_ARG_RE = re.compile(r"--spec\s+(FEAT-\d{3,})")
GIT_COMMIT_RE = re.compile(r"\bgit\b[^;&|]*\bcommit\b")


def command_category(command: str, database_clients: list[str]) -> str:
    if "run_gates.py" in command:
        return "gate_run"
    if GIT_COMMIT_RE.search(command):
        return "git_commit"
    if re.search(r"\bgit\s+push\b", command):
        return "git_push"
    if any(re.search(rf"(^|[\s;&|]){re.escape(client)}\b", command) for client in database_clients):
        return "database"
    return "shell"


def on_permission_request(root: Path, event: dict[str, Any], agent: str) -> None:
    project = load_project(root)
    command = shell_command(event)
    paths = [rel for rel, _ in file_targets(event, root)]
    category = command_category(command, project.database_clients) if command else None
    log_event(root, event, agent, "approval_requested", category=category, paths=paths)


def on_post_tool(root: Path, event: dict[str, Any], agent: str) -> None:
    command = shell_command(event)
    if not command:
        return
    project = load_project(root)
    category = command_category(command, project.database_clients)
    if category == "gate_run":
        summary = None
        for text in strings_in(event.get("tool_response")):
            found = GATE_SUMMARY_RE.findall(text)
            if found:
                summary = found[-1]
        spec = SPEC_ARG_RE.search(command)
        fields: dict[str, Any] = {"spec": spec.group(1) if spec else None}
        if summary:
            fields.update(result=summary[0].lower(), failed=int(summary[1]), gates=int(summary[2]), tier=summary[3])
        else:
            fields["result"] = "unknown"
        log_event(root, event, agent, "gate_run", **fields)
    elif category == "git_commit":
        log_event(root, event, agent, "commit", features=sorted(set(FEATURE_ID_RE.findall(command))))
    elif category == "database":
        client = next(c for c in project.database_clients if re.search(rf"(^|[\s;&|]){re.escape(c)}\b", command))
        log_event(root, event, agent, "db_command", client=client)


def _reported_drift(root: Path, event: dict[str, Any]) -> set[str]:
    path = session_log_path(root, str(event.get("session_id", "")))
    reported: set[str] = set()
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("event") == "protected_drift":
                reported.add(f"{record.get('kind')}:{record.get('path')}")
    return reported


def on_stop(root: Path, event: dict[str, Any], agent: str) -> None:
    status = git(root, "status", "--porcelain", "--untracked-files=no")
    if not status:
        return
    project = load_project(root)
    already = _reported_drift(root, event)
    own_log = session_log_path(root, str(event.get("session_id", ""))).relative_to(root).as_posix()
    # The hook appends to this session's log, and new.py appends to the corrections log (R-CORE-006 exception).
    allowed = {own_log, "harness/corrections.md"}
    for line in status.splitlines():
        code, name = line[:2], line[3:].split(" -> ")[-1].strip('"')
        if name in allowed:
            continue
        kind = None
        if matches(name, project.protected) and not name.startswith("evidence/"):
            kind = "protected_file"
        elif matches(name, project.evidence) and ("M" in code or "D" in code):
            kind = "evidence_changed"
        elif matches(name, project.approvals):
            diff = git(root, "diff", "HEAD", "-U0", "--", name) or ""
            added = "\n".join(row[1:] for row in diff.splitlines() if row.startswith("+") and not row.startswith("+++"))
            if APPROVED_RE.search(added):
                kind = "approval_status"
        if kind and f"{kind}:{name}" not in already:
            log_event(root, event, agent, "protected_drift", kind=kind, path=name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harness session event log")
    parser.add_argument("--agent", choices=["claude", "codex"], required=True)
    args = parser.parse_args(argv)
    try:
        event = read_event()
        root = repo_root()
        name = event.get("hook_event_name")
        if name == "SessionStart":
            log_event(root, event, args.agent, "session_start", source=event.get("source"), model=event.get("model"))
        elif name == "PermissionRequest":
            on_permission_request(root, event, args.agent)
        elif name == "PostToolUse":
            on_post_tool(root, event, args.agent)
        elif name == "Stop":
            on_stop(root, event, args.agent)
        elif name == "SessionEnd":
            log_event(root, event, args.agent, "session_end", reason=event.get("reason"))
    except Exception as exc:  # noqa: BLE001 - logging must never stop the agent
        print(f"harness event log error: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
