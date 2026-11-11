"""Tests for the guard and session event-log hooks, using synthetic hook input."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    shutil.copytree(REPO / "harness", tmp_path / "harness", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    (tmp_path / "AGENTS.md").write_text("# AGENTS.md\n")
    spec_dir = tmp_path / "specs" / "FEAT-001-x"
    (spec_dir / "evidence").mkdir(parents=True)
    (spec_dir / "spec.md").write_text("---\nid: FEAT-001\ntier: T1\nstatus: Draft\n---\n")
    (spec_dir / "evidence" / "gates-1.json").write_text("{}\n")
    (tmp_path / "tests").mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
    return tmp_path


def hook(repo: Path, script: str, agent: str, event: Mapping[str, object]) -> subprocess.CompletedProcess[str]:
    payload = {"session_id": "sess-1", "cwd": str(repo), **event}
    return subprocess.run(
        [sys.executable, str(repo / "harness" / "hooks" / script), "--agent", agent],
        input=json.dumps(payload),
        cwd=repo,
        env={**os.environ, "HARNESS_ROOT": str(repo)},
        capture_output=True,
        text=True,
        check=False,
    )


def pre(
    repo: Path, agent: str, tool: str, tool_input: Mapping[str, object], **extra: object
) -> subprocess.CompletedProcess[str]:
    return hook(
        repo, "guard.py", agent, {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, **extra}
    )


def decision(result: subprocess.CompletedProcess[str]) -> str:
    if not result.stdout.strip():
        return "allow"
    return str(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"])


def session_log(repo: Path) -> list[dict[str, object]]:
    files = list((repo / "evidence" / "sessions").glob("*_sess-1.jsonl"))
    if not files:
        return []
    return [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]


# --- guard: file tools -------------------------------------------------------


def test_ordinary_edit_is_allowed(repo: Path) -> None:
    result = pre(repo, "claude", "Write", {"file_path": str(repo / "src" / "a.py"), "content": "x = 1\n"})
    assert result.returncode == 0 and decision(result) == "allow"


def test_protected_file_edit_is_denied_and_logged(repo: Path) -> None:
    result = pre(repo, "claude", "Edit", {"file_path": str(repo / "AGENTS.md"), "old_string": "a", "new_string": "b"})
    assert result.returncode == 2 and decision(result) == "deny" and "R-CORE-006" in result.stderr
    records = session_log(repo)
    assert records[-1]["event"] == "guard_deny" and records[-1]["rule"] == "R-CORE-006"
    assert "new_string" not in json.dumps(records)


def test_existing_evidence_is_append_only(repo: Path) -> None:
    existing = repo / "specs" / "FEAT-001-x" / "evidence" / "gates-1.json"
    assert decision(pre(repo, "claude", "Write", {"file_path": str(existing), "content": "{}"})) == "deny"
    new = repo / "specs" / "FEAT-001-x" / "evidence" / "review-1.md"
    assert decision(pre(repo, "claude", "Write", {"file_path": str(new), "content": "ok"})) == "allow"


def test_agent_cannot_approve_a_spec(repo: Path) -> None:
    spec = str(repo / "specs" / "FEAT-001-x" / "spec.md")
    result = pre(
        repo, "claude", "Edit", {"file_path": spec, "old_string": "status: Draft", "new_string": "status: Approved"}
    )
    assert decision(result) == "deny" and "R-CORE-003" in result.stderr
    other = pre(repo, "claude", "Edit", {"file_path": spec, "old_string": "tier: T1", "new_string": "tier: T2"})
    assert decision(other) == "allow"


def test_codex_apply_patch_paths_are_checked(repo: Path) -> None:
    patch = "*** Begin Patch\n*** Update File: harness/gates.toml\n@@\n-a\n+b\n*** End Patch\n"
    assert decision(pre(repo, "codex", "apply_patch", {"input": patch})) == "deny"
    approval = (
        "*** Begin Patch\n*** Update File: specs/FEAT-001-x/spec.md\n"
        "@@\n-status: Draft\n+status: Approved\n*** End Patch\n"
    )
    assert decision(pre(repo, "codex", "apply_patch", {"input": approval})) == "deny"
    ordinary = "*** Begin Patch\n*** Add File: src/b.py\n+y = 2\n*** End Patch\n"
    assert decision(pre(repo, "codex", "apply_patch", {"input": ordinary})) == "allow"


def test_subagent_limits(repo: Path) -> None:
    src = {"file_path": str(repo / "src" / "a.py"), "content": "x"}
    test = {"file_path": str(repo / "tests" / "test_a.py"), "content": "x"}
    assert decision(pre(repo, "claude", "Write", src, agent_type="reviewer")) == "deny"
    assert decision(pre(repo, "claude", "Write", src, agent_type="test-author")) == "deny"
    assert decision(pre(repo, "claude", "Write", test, agent_type="test-author")) == "allow"


# --- guard: shell commands ----------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "echo x > AGENTS.md",
        "sed -i 's/a/b/' harness/gates.toml",
        "rm -f harness/rules/testing.md",
        "cat notes.txt | tee -a harness/project.toml",
        "git commit -m 'FEAT-001: x' --no-verify",
        "python3 harness/scripts/add.py profile python",
    ],
)
def test_shell_writes_to_protected_files_are_denied(repo: Path, command: str) -> None:
    assert decision(pre(repo, "claude", "Bash", {"command": command})) == "deny"


@pytest.mark.parametrize(
    "command",
    [
        "python3 harness/scripts/run_gates.py --spec FEAT-001 > /tmp/out.txt",
        "cat harness/rules/testing.md",
        "python3 harness/scripts/new.py correction --feature FEAT-001 --tag x --wrong a --correct b",
        "git commit -m 'FEAT-001: add loader'",
    ],
)
def test_ordinary_shell_commands_are_allowed(repo: Path, command: str) -> None:
    assert decision(pre(repo, "claude", "Bash", {"command": command})) == "allow"


def test_dependency_command_asks_in_claude_only(repo: Path) -> None:
    result = pre(repo, "claude", "Bash", {"command": "uv add requests"})
    assert result.returncode == 0 and decision(result) == "ask" and session_log(repo)[-1]["event"] == "guard_ask"
    # Codex prompts through its execution policy rules instead.
    assert decision(pre(repo, "codex", "Bash", {"command": "uv add requests"})) == "allow"


def test_guard_fails_open_on_bad_input(repo: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(repo / "harness" / "hooks" / "guard.py"), "--agent", "claude"],
        input="not json",
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0 and "guard error" in result.stderr


# --- event log ---------------------------------------------------------------


def test_session_events_are_metadata_only(repo: Path) -> None:
    hook(repo, "event_log.py", "claude", {"hook_event_name": "SessionStart", "source": "startup"})
    hook(
        repo,
        "event_log.py",
        "claude",
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "python3 harness/scripts/run_gates.py --spec FEAT-001"},
            "tool_response": {"stdout": "secret-ish output\nFAIL: 1 of 9 gates failed at T2\n", "stderr": ""},
        },
    )
    hook(
        repo,
        "event_log.py",
        "codex",
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "git commit -m 'FEAT-001: add loader'"},
            "tool_response": "ok",
        },
    )
    hook(
        repo,
        "event_log.py",
        "claude",
        {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "sqlcmd -S db -P hunter2"}},
    )
    records = session_log(repo)
    events = [r["event"] for r in records]
    assert events == ["session_start", "gate_run", "commit", "db_command"]
    gate = records[1]
    assert (gate["result"], gate["failed"], gate["gates"], gate["tier"], gate["spec"]) == (
        "fail",
        1,
        9,
        "T2",
        "FEAT-001",
    )
    assert records[2]["features"] == ["FEAT-001"] and records[3]["client"] == "sqlcmd"
    text = json.dumps(records)
    assert "secret-ish" not in text and "hunter2" not in text and "add loader" not in text


def test_stop_reports_drift_once(repo: Path) -> None:
    (repo / "harness" / "gates.toml").write_text("# changed\n")
    spec = repo / "specs" / "FEAT-001-x" / "spec.md"
    spec.write_text(spec.read_text().replace("status: Draft", "status: Approved"))
    (repo / "specs" / "FEAT-001-x" / "evidence" / "gates-1.json").write_text('{"x": 1}\n')
    stop = {"hook_event_name": "Stop"}
    hook(repo, "event_log.py", "codex", stop)
    hook(repo, "event_log.py", "codex", stop)
    drift = sorted((r["kind"], r["path"]) for r in session_log(repo) if r["event"] == "protected_drift")
    assert drift == [
        ("approval_status", "specs/FEAT-001-x/spec.md"),
        ("evidence_changed", "specs/FEAT-001-x/evidence/gates-1.json"),
        ("protected_file", "harness/gates.toml"),
    ]
