"""Shared code for the harness hooks (Claude Code and Codex).

Both tools send a JSON object on stdin with at least ``hook_event_name`` and
``session_id``; tool events add ``tool_name`` and ``tool_input``. The session
event log holds metadata only: never command text, tool output or file content,
which can carry secrets or customer data (R-DATA-001, R-DATA-004).
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from _common import Project, load_project, relative_path, repo_root  # noqa: E402

__all__ = ["Project", "load_project", "relative_path", "repo_root"]

SESSION_DIR = Path("evidence") / "sessions"
SAFE_SESSION_RE = re.compile(r"[^A-Za-z0-9_-]")

# File-writing tools. Claude Code: Write, Edit, MultiEdit, NotebookEdit.
# Codex: apply_patch (and Edit/Write where present).
FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch"}
SHELL_TOOLS = {"Bash", "shell", "local_shell", "exec_command"}

PATCH_FILE_RE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)
APPROVED_RE = re.compile(r"^\s*status:\s*(Approved|Accepted)\s*$", re.M | re.I)


def read_event() -> dict[str, Any]:
    raw = sys.stdin.read()
    data = json.loads(raw) if raw.strip() else {}
    return data if isinstance(data, dict) else {}


def strings_in(value: Any) -> Iterator[str]:
    """Every string inside a JSON value, depth first."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings_in(item)


def shell_command(event: dict[str, Any]) -> str:
    """The shell command of a Bash-like tool call ('' for other tools)."""
    if event.get("tool_name") not in SHELL_TOOLS:
        return ""
    command = (event.get("tool_input") or {}).get("command", "")
    if isinstance(command, list):
        return " ".join(str(part) for part in command)
    return str(command)


def file_targets(event: dict[str, Any], root: Path) -> list[tuple[str, str | None]]:
    """(root-relative path, new text or None) for each file a tool call writes.

    New text is what the call adds: Write content, Edit new_string, MultiEdit
    new strings, or the '+' lines of an apply_patch section. It is used only to
    detect approval-status changes and is never logged.
    """
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    targets: list[tuple[str, str | None]] = []
    if tool in {"Write", "Edit", "MultiEdit", "NotebookEdit"}:
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if isinstance(path, str) and (rel := relative_path(root, path)) is not None:
            if tool == "Write":
                text = tool_input.get("content")
            elif tool == "Edit":
                text = tool_input.get("new_string")
            elif tool == "MultiEdit":
                text = "\n".join(
                    str(e.get("new_string", "")) for e in tool_input.get("edits", []) if isinstance(e, dict)
                )
            else:
                text = tool_input.get("new_source")
            targets.append((rel, text if isinstance(text, str) else None))
    elif tool == "apply_patch":
        # The patch text's field name is not documented, so scan every string.
        for text in strings_in(tool_input):
            sections = re.split(r"(?=^\*\*\* (?:Add|Update|Delete) File: )", text, flags=re.M)
            for section in sections:
                match = PATCH_FILE_RE.search(section)
                if not match:
                    continue
                for name in (match.group(1), match.group(2)):
                    if name and (rel := relative_path(root, name.strip())) is not None:
                        added = "\n".join(line[1:] for line in section.splitlines() if line.startswith("+"))
                        targets.append((rel, added))
                move = re.search(r"^\*\*\* Move to: (.+?)\s*$", section, re.M)
                if move and (rel := relative_path(root, move.group(1).strip())) is not None:
                    targets.append((rel, None))
    return targets


def adds_approval(text: str | None) -> bool:
    return bool(text and APPROVED_RE.search(text))


def session_log_path(root: Path, session_id: str) -> Path:
    """One log file per session: evidence/sessions/<date>_<session>.jsonl."""
    safe = SAFE_SESSION_RE.sub("", session_id)[:40] or "unknown"
    directory = root / SESSION_DIR
    existing = sorted(directory.glob(f"*_{safe}.jsonl")) if directory.is_dir() else []
    if existing:
        return existing[0]
    return directory / f"{datetime.now(UTC).date().isoformat()}_{safe}.jsonl"


def log_event(root: Path, event: dict[str, Any], agent: str, event_type: str, **fields: Any) -> None:
    """Append one metadata-only record to the session log. Never raises."""
    try:
        record: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "event": event_type,
            "agent_tool": agent,
        }
        if event.get("agent_type"):
            record["subagent"] = str(event["agent_type"])
        if event.get("tool_name"):
            record["tool"] = str(event["tool_name"])
        record.update({key: value for key, value in fields.items() if value not in (None, "", [])})
        path = session_log_path(root, str(event.get("session_id", "")))
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    except Exception as exc:  # noqa: BLE001 - a logging failure must never stop the agent
        print(f"harness: session log write failed: {exc}", file=sys.stderr)
