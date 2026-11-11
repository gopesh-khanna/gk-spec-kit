"""Run the deterministic gates and write evidence.

Modes:
    --spec FEAT-012     tier from the spec; evidence written to specs/<id>/evidence/
    --tier T1           run a tier's gates; no evidence
    --since origin/main CI mode: tier and specs from the feature IDs in commit
                        messages since the ref (T1 when none); use with --strict
    --baseline          brownfield: run every gate on the whole codebase once and
                        record the findings count per gate in docs/baseline-<date>.md

In brownfield mode (harness/project.toml), gates with a 'files' pattern check
only files changed against the base branch. Evidence records each gate's status,
reason, commands and timing; output is kept only for gates marked record_output,
because tool output can repeat a secret or customer value from the code it checks.

Usage:
    python3 harness/scripts/run_gates.py --spec FEAT-012
    python3 harness/scripts/run_gates.py --since origin/main --strict
    python3 harness/scripts/run_gates.py --tier T1 --only lint tests
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess  # nosec B404 - runs the fixed commands in harness/gates.toml
import sys
import time
import tomllib
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from _common import (
    FEATURE_ID_RE,
    TIER_ORDER,
    Project,
    changed_files,
    find_spec,
    git,
    load_project,
    matches,
    repo_root,
)

GATES_FILE = Path("harness/gates.toml")
TIMEOUT_SECONDS = 900
OUTPUT_TAIL_CHARS = 4000
# Directories never searched when deciding whether a requires_glob gate applies.
IGNORED_DIRS = {".venv", ".git", "node_modules", "__pycache__"}


@dataclass
class GateResult:
    gate: str
    name: str
    status: str  # pass | fail | skipped
    reason: str = ""
    seconds: float = 0.0
    commands: list[list[str]] = field(default_factory=list)
    findings: int | None = None
    output: str = ""
    output_recorded: bool = False

    def evidence(self) -> dict[str, object]:
        """The record written to the evidence file; output only when allowed."""
        record = asdict(self)
        if not self.output_recorded:
            record["output"] = ""
        return record


@dataclass
class RunContext:
    project: Project
    path: Path
    spec_args: list[str]
    strict: bool
    scoped: bool  # brownfield: limit file-level gates to changed files
    changed: list[str] | None


def _has_match(root: Path, pattern: str) -> bool:
    return any(not (set(path.relative_to(root).parts) & IGNORED_DIRS) for path in root.glob(pattern))


def _strings(value: object) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _gate_files(gate: dict[str, object], ctx: RunContext) -> tuple[list[str] | None, str]:
    """Files substituted for {files}: the default set, or changed files in brownfield mode."""
    default = _strings(gate.get("default_files"))
    patterns = _strings(gate.get("files"))
    if not ctx.scoped or not patterns or ctx.changed is None:
        return default, ""
    exclude = _strings(gate.get("exclude"))
    selected = [name for name in ctx.changed if matches(name, patterns) and not matches(name, exclude)]
    if not selected:
        return None, "no changed files for this gate"
    return selected, f"{len(selected)} changed files"


def _expand(command: list[str], spec_args: list[str], files: list[str]) -> list[str]:
    expanded: list[str] = []
    for part in command:
        if part == "{spec_args}":
            expanded.extend(spec_args)
        elif part == "{files}":
            expanded.extend(files)
        else:
            expanded.append(part.replace("{python}", sys.executable))
    return expanded


def _count(pattern: object, output: str) -> int | None:
    """Findings count from output: the last captured number, or the number of matches."""
    if not isinstance(pattern, str):
        return None
    found = re.findall(pattern, output, re.M)
    if not found:
        return 0
    last = found[-1]
    if isinstance(last, tuple):
        last = last[0]
    return int(last) if isinstance(last, str) and last.isdigit() else len(found)


def run_gate(gate_id: str, gate: dict[str, object], ctx: RunContext) -> GateResult:
    name = str(gate.get("name", gate_id))
    result = GateResult(gate=gate_id, name=name, status="pass", output_recorded=gate.get("record_output") is True)

    glob = gate.get("requires_glob")
    if isinstance(glob, str) and not _has_match(ctx.path, glob):
        result.status, result.reason = "skipped", f"no files match {glob}"
        return result
    env_var = gate.get("requires_env")
    if isinstance(env_var, str) and not os.environ.get(env_var):
        result.status = "fail" if ctx.strict else "skipped"
        result.reason = f"{env_var} is not set"
        return result
    files, scope_note = _gate_files(gate, ctx)
    if files is None:
        result.status, result.reason = "skipped", scope_note
        return result

    raw_commands = gate.get("commands")
    if not isinstance(raw_commands, list):
        result.status, result.reason = "fail", "gate has no 'commands' list"
        return result
    commands = [_expand([str(t) for t in cmd], ctx.spec_args, files) for cmd in raw_commands if isinstance(cmd, list)]
    result.commands = commands
    raw_ok = gate.get("ok_exit_codes")
    ok_codes = [code for code in raw_ok if isinstance(code, int)] if isinstance(raw_ok, list) else [0]
    outputs: list[str] = []
    started = time.monotonic()
    for command in commands:
        try:
            completed = subprocess.run(  # nosec B603 - no shell; arguments come from gates.toml
                command,
                cwd=ctx.path,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except FileNotFoundError:
            result.status, result.reason = "fail", f"'{command[0]}' is not installed"
            break
        except subprocess.TimeoutExpired:
            result.status, result.reason = "fail", f"timed out after {TIMEOUT_SECONDS}s"
            break
        outputs.append(f"$ {' '.join(command)}\n{completed.stdout}{completed.stderr}")
        if completed.returncode not in ok_codes:
            result.status, result.reason = "fail", f"exit code {completed.returncode}"
            break
    full_output = "\n".join(outputs)
    result.seconds = round(time.monotonic() - started, 2)
    result.findings = _count(gate.get("count"), full_output)
    result.output = full_output[-OUTPUT_TAIL_CHARS:]
    if scope_note and not result.reason:
        result.reason = scope_note
    return result


def git_state(root: Path) -> dict[str, str | bool]:
    """Commit, branch and dirty flag, when the repository is under git."""
    commit = git(root, "rev-parse", "HEAD")
    if not commit:
        return {}
    return {
        "commit": commit.strip(),
        "branch": (git(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip(),
        "dirty": bool((git(root, "status", "--porcelain") or "").strip()),
    }


def write_new(path: Path, content: str) -> Path:
    """Create a file without overwriting; add a numeric suffix when the name exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate, suffix = path, 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{suffix}{path.suffix}")
        suffix += 1
    with candidate.open("x", encoding="utf-8") as handle:
        handle.write(content)
    return candidate


def features_since(root: Path, ref: str) -> list[str] | None:
    """Feature IDs named in commit messages between ref and HEAD."""
    log = git(root, "log", "--format=%s%n%b", f"{ref}..HEAD")
    if log is None:
        return None
    return sorted(set(FEATURE_ID_RE.findall(log)))


def prepare_environment(root: Path) -> None:
    """Put the project's virtual environment first on PATH so gate tools resolve to it."""
    for scripts in (root / ".venv" / "bin", root / ".venv" / "Scripts"):
        if scripts.is_dir():
            os.environ["PATH"] = f"{scripts}{os.pathsep}{os.environ.get('PATH', '')}"
            os.environ.setdefault("VIRTUAL_ENV", str(scripts.parent))
            return


def baseline_report(project: Project, results: list[GateResult]) -> str:
    lines = [
        f"# Baseline: {date.today().isoformat()}",
        "",
        f"Findings in {project.name} when the harness was adopted. This is the starting debt register.",
        "In brownfield mode, file-level gates check only changed files, so these findings do not block work;",
        "each feature reduces them in the files it touches. Counts only; run the gate to see detail.",
        "",
        "| Gate | Status | Findings |",
        "| --- | --- | --- |",
    ]
    for r in results:
        count = "" if r.findings is None else str(r.findings)
        status = r.status + (f" ({r.reason})" if r.reason else "")
        lines.append(f"| {r.name} | {status} | {count} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the harness gates")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--spec", help="feature ID; tier comes from the spec")
    target.add_argument("--tier", choices=["T0", "T1", "T2"])
    target.add_argument("--since", metavar="REF", help="CI: features from commit messages since REF")
    target.add_argument("--baseline", action="store_true", help="record brownfield findings per gate")
    parser.add_argument("--only", nargs="+", metavar="GATE", help="run only these gate IDs")
    parser.add_argument("--strict", action="store_true", help="fail gates whose required environment is missing")
    parser.add_argument("--no-evidence", action="store_true", help="do not write an evidence file")
    args = parser.parse_args(argv)

    root = repo_root()
    project = load_project(root)
    prepare_environment(root)
    spec_args: list[str] = []
    evidence_dir: Path | None = None
    label = ""

    if args.spec:
        spec = find_spec(root, args.spec)
        if spec is None:
            print(f"FAIL: no spec found for {args.spec}")
            return 1
        tier = spec.tier
        if tier not in TIER_ORDER:
            print(f"FAIL: {args.spec} has no valid tier in its front matter")
            return 1
        spec_args = ["--spec", spec.feature_id]
        evidence_dir = spec.directory / "evidence"
        label = spec.feature_id
    elif args.since:
        features = features_since(root, args.since)
        if features is None:
            print(f"FAIL: cannot read commits since {args.since}")
            return 1
        tiers = []
        for feature_id in features:
            spec = find_spec(root, feature_id)
            tiers.append(spec.tier if spec and spec.tier in TIER_ORDER else "T2")
        tier = max(tiers, key=TIER_ORDER.__getitem__) if tiers else "T1"
        spec_args = ["--spec", *features] if features else []
        label = ", ".join(features) or "no feature IDs in commits"
    elif args.baseline:
        tier = "T2"
        label = "baseline"
    else:
        tier = args.tier

    scoped = project.mode == "brownfield" and not args.baseline
    base = args.since or project.base_branch
    ctx = RunContext(project, root, spec_args, args.strict, scoped, changed_files(root, base) if scoped else None)

    gates = tomllib.loads((root / GATES_FILE).read_text(encoding="utf-8")).get("gate", {})
    started = datetime.now(UTC)
    results: list[GateResult] = []
    for gate_id, gate in gates.items():
        if args.only and gate_id not in args.only:
            continue
        if args.baseline and gate_id == "ac-coverage":
            continue  # nothing is specified yet at adoption
        if tier not in gate.get("tiers", []):
            results.append(GateResult(gate_id, str(gate.get("name", gate_id)), "skipped", f"not a {tier} gate"))
            continue
        print(f"... {gate_id}", flush=True)
        results.append(run_gate(gate_id, gate, ctx))

    failed = [r for r in results if r.status == "fail"]
    overall = "fail" if failed else "pass"

    print(f"\n{project.mode} mode" + (f", checking {label}" if label else ""))
    for r in results:
        detail = f" ({r.reason})" if r.reason else ""
        print(f"{r.status.upper():8} {r.gate:14} {r.name}{detail}")

    if args.baseline:
        path = write_new(root / "docs" / f"baseline-{date.today().isoformat()}.md", baseline_report(project, results))
        print(f"\nBaseline: {path.relative_to(root)}")
        return 0

    for r in failed:
        print(f"\n--- {r.gate} output ---\n{r.output.strip() or r.reason}")

    if evidence_dir is not None and not args.no_evidence:
        record: dict[str, object] = {
            "spec": args.spec,
            "tier": tier,
            "mode": project.mode,
            "strict": args.strict,
            "started": started.isoformat(),
            "finished": datetime.now(UTC).isoformat(),
            "git": git_state(root),
            "result": overall,
            "gates": [r.evidence() for r in results],
        }
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = write_new(evidence_dir / f"gates-{stamp}.json", json.dumps(record, indent=2) + "\n")
        print(f"\nEvidence: {path.relative_to(root)}")

    print(f"\n{overall.upper()}: {len(failed)} of {len(results)} gates failed at {tier}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
