"""Tests for the harness scripts.

Each test runs the scripts against a temporary copy of the repository's harness
(HARNESS_ROOT points the scripts at it), so the real repository is never changed.
The copy is reset to a known state: no specs, one ADR, an empty corrections log.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "harness" / "scripts"
COPY = ["AGENTS.md", "CLAUDE.md", ".pre-commit-config.yaml", "harness", ".claude", ".codex", ".agents"]

MINIMAL_ADR = """---
id: ADR-0001
title: Fixture decision
status: Accepted
---

# ADR-0001: Fixture decision
"""

GATES = """
[gate.harness]
name = "Harness lint"
tiers = ["T0", "T1", "T2"]
record_output = true
commands = [["{python}", "harness/scripts/lint_harness.py"]]

[gate.ac-coverage]
name = "Acceptance-criteria coverage"
tiers = ["T1", "T2"]
record_output = true
commands = [["{python}", "harness/scripts/check_ac_coverage.py", "{spec_args}"]]

[gate.pyfiles]
name = "Lists Python files"
tiers = ["T1", "T2"]
files = ["**/*.py"]
exclude = ["tests/**"]
default_files = ["ALL"]
count = 'item'
commands = [["{python}", "-c", "import sys; print('\\\\n'.join('item ' + a for a in sys.argv[1:]))", "{files}"]]
"""


def _ignore_own_tests(directory: str, names: list[str]) -> set[str]:
    """Skip caches, and the harness's own tests (they are not test input)."""
    skip = {"__pycache__"}
    if Path(directory) == REPO / "harness":
        skip.add("tests")
    return skip & set(names)


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return completed.stdout


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    for name in COPY:
        source = REPO / name
        if source.is_dir():
            shutil.copytree(source, tmp_path / name, ignore=_ignore_own_tests)
        elif source.is_file():
            shutil.copy2(source, tmp_path / name)
    (tmp_path / "specs").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "harness" / "gates.toml").write_text(GATES, encoding="utf-8")
    # Start from a stack-neutral harness, whatever profiles this repository has added.
    project = tmp_path / "harness" / "project.toml"
    project.write_text(re.sub(r"^profiles = \[[^\]]*\]", "profiles = []", project.read_text(), flags=re.M))
    # A fixture ADR only: the project's own ADRs and baselines are not test input.
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "ADR-0001-fixture-decision.md").write_text(MINIMAL_ADR, encoding="utf-8")
    corrections = tmp_path / "harness" / "corrections.md"
    text = corrections.read_text(encoding="utf-8")
    corrections.write_text(text[: text.index("## Entries") + len("## Entries\n")], encoding="utf-8")
    return tmp_path


def set_mode(repo: Path, mode: str) -> None:
    project = repo / "harness" / "project.toml"
    text = project.read_text(encoding="utf-8")
    for current in ("greenfield", "brownfield"):
        text = text.replace(f'mode = "{current}"', f'mode = "{mode}"')
    project.write_text(text, encoding="utf-8")


def run(repo: Path, script: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HARNESS_ROOT": str(repo)}
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


def approve(spec_path: Path) -> None:
    text = spec_path.read_text(encoding="utf-8")
    spec_path.write_text(text.replace("status: Draft", "status: Approved", 1), encoding="utf-8")


def add_spec(repo: Path, title: str = "Load accounts", tier: str = "T1") -> Path:
    result = run(repo, "new.py", "spec", title, "--tier", tier)
    assert result.returncode == 0, result.stderr
    return repo / result.stdout.strip()


def tag_test(repo: Path, ac_id: str, name: str = "test_ac.py") -> None:
    (repo / "tests" / name).write_text(f'import pytest\n\n@pytest.mark.ac("{ac_id}")\ndef test_x():\n    pass\n')


# --- new.py ---------------------------------------------------------------


def test_new_spec_numbers_sequentially_and_sets_tier(repo: Path) -> None:
    first = add_spec(repo, "Load accounts", "T2")
    second = add_spec(repo, "Reject duplicates")
    assert first.parent.name == "FEAT-001-load-accounts"
    assert second.parent.name == "FEAT-002-reject-duplicates"
    text = first.read_text(encoding="utf-8")
    assert "tier: T2" in text and "FEAT-001-AC01" in text and "## Clarifications" in text and "{id}" not in text


def test_new_plan_requires_approved_spec(repo: Path) -> None:
    spec = add_spec(repo)
    refused = run(repo, "new.py", "plan", "FEAT-001")
    assert refused.returncode != 0 and "Approved" in refused.stderr
    approve(spec)
    assert run(repo, "new.py", "plan", "FEAT-001").returncode == 0
    assert (spec.parent / "plan.md").read_text(encoding="utf-8").startswith("---\nspec: FEAT-001")


def test_new_adr_follows_existing_numbers(repo: Path) -> None:
    result = run(repo, "new.py", "adr", "Use pyodbc for SQL Server")
    assert result.stdout.strip() == "docs/adr/ADR-0002-use-pyodbc-for-sql-server.md"


def test_correction_appends_entry(repo: Path) -> None:
    args = ["correction", "--feature", "FEAT-001", "--tag", "logging", "--wrong", "x", "--correct", "y"]
    assert run(repo, "new.py", *args).stdout.strip() == "C-0001"
    assert "### C-0001" in (repo / "harness" / "corrections.md").read_text(encoding="utf-8")


# --- check_ac_coverage.py -------------------------------------------------


def test_ac_coverage_fails_for_draft_spec(repo: Path) -> None:
    add_spec(repo)
    result = run(repo, "check_ac_coverage.py", "--spec", "FEAT-001")
    assert result.returncode == 1 and "needs an Approved spec" in result.stdout


def test_ac_coverage_fails_when_criterion_untested(repo: Path) -> None:
    approve(add_spec(repo))
    result = run(repo, "check_ac_coverage.py", "--spec", "FEAT-001")
    assert result.returncode == 1 and "FEAT-001-AC01 has no test" in result.stdout


def test_ac_coverage_accepts_marker_and_comment_tags(repo: Path) -> None:
    spec = add_spec(repo)
    text = spec.read_text(encoding="utf-8").replace(
        "- **FEAT-001-AC01**",
        "- **FEAT-001-AC02**: Given x, when y, then z.\n- **FEAT-001-AC03**: z.\n- **FEAT-001-AC01**",
    )
    spec.write_text(text, encoding="utf-8")
    approve(spec)
    tag_test(repo, "FEAT-001-AC01")
    (repo / "tests" / "load_test.sql").write_text("-- ac: FEAT-001-AC02\nSELECT 1;\n", encoding="utf-8")
    (repo / "tests" / "load.test.ts").write_text("// ac: FEAT-001-AC03\n", encoding="utf-8")
    result = run(repo, "check_ac_coverage.py", "--spec", "FEAT-001")
    assert result.returncode == 0, result.stdout


def test_ac_coverage_flags_unknown_tag(repo: Path) -> None:
    tag_test(repo, "FEAT-009-AC01")
    result = run(repo, "check_ac_coverage.py")
    assert result.returncode == 1 and "no spec defines it" in result.stdout


# --- lint_harness.py and sync_adapters.py ---------------------------------


def test_harness_lint_passes_for_template(repo: Path) -> None:
    result = run(repo, "lint_harness.py")
    assert result.returncode == 0, result.stdout


def test_harness_lint_catches_duplicate_and_ownerless_rules(repo: Path) -> None:
    rules = repo / "harness" / "rules" / "testing.md"
    rules.write_text(rules.read_text(encoding="utf-8") + "- **R-CORE-001** Duplicate rule.\n", encoding="utf-8")
    result = run(repo, "lint_harness.py")
    assert result.returncode == 1
    assert "R-CORE-001 is defined 2 times" in result.stdout and "R-CORE-001 has no owner" in result.stdout


def test_harness_lint_catches_dangling_reference_and_broken_link(repo: Path) -> None:
    skill = repo / "harness" / "skills" / "verify" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nSee R-CORE-999 and [missing](nowhere.md).\n")
    result = run(repo, "lint_harness.py")
    assert "undefined rule R-CORE-999" in result.stdout and "broken link to nowhere.md" in result.stdout


def test_harness_lint_reports_recurring_corrections(repo: Path) -> None:
    for _ in range(3):
        run(repo, "new.py", "correction", "--feature", "FEAT-001", "--tag", "logging", "--wrong", "a", "--correct", "b")
    result = run(repo, "lint_harness.py")
    assert result.returncode == 0 and "tag 'logging' has 3 unpromoted entries" in result.stdout


def test_adapter_drift_is_detected_and_repaired(repo: Path) -> None:
    skill = repo / "harness" / "skills" / "verify" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nOne more line.\n", encoding="utf-8")
    drift = run(repo, "lint_harness.py")
    if not (repo / ".claude").exists() and not (repo / ".agents").exists():
        pytest.skip("no agent adapters installed in this repository")
    assert drift.returncode == 1 and "adapter sync" in drift.stdout
    assert run(repo, "sync_adapters.py").returncode == 0
    assert run(repo, "lint_harness.py").returncode == 0


# --- run_gates.py ---------------------------------------------------------


def test_run_gates_writes_evidence_and_skips_by_tier(repo: Path) -> None:
    approve(add_spec(repo, tier="T0"))
    result = run(repo, "run_gates.py", "--spec", "FEAT-001")
    assert result.returncode == 0, result.stdout
    evidence = list((repo / "specs" / "FEAT-001-load-accounts" / "evidence").glob("gates-*.json"))
    record = json.loads(evidence[0].read_text(encoding="utf-8"))
    statuses = {gate["gate"]: gate["status"] for gate in record["gates"]}
    assert statuses == {"harness": "pass", "ac-coverage": "skipped", "pyfiles": "skipped"}
    assert record["tier"] == "T0" and record["result"] == "pass"


def test_evidence_omits_output_unless_gate_opts_in(repo: Path) -> None:
    """Tool output can echo secrets or data from code; evidence must not keep it by default."""
    spec = add_spec(repo)
    approve(spec)
    tag_test(repo, "FEAT-001-AC01")
    gates = repo / "harness" / "gates.toml"
    gates.write_text(
        gates.read_text(encoding="utf-8") + '\n[gate.echo]\nname = "Echo"\ntiers = ["T1"]\n'
        # Assembled at runtime so the value appears in the output but not in the command.
        'commands = [["{python}", "-c", "print(\'AKIA-PLANTED\' + \'-VALUE\'); raise SystemExit(1)"]]\n',
        encoding="utf-8",
    )
    result = run(repo, "run_gates.py", "--spec", "FEAT-001", "--only", "echo", "harness")
    assert result.returncode == 1 and "AKIA-PLANTED-VALUE" in result.stdout
    text = next((spec.parent / "evidence").glob("gates-*.json")).read_text(encoding="utf-8")
    assert "AKIA-PLANTED-VALUE" not in text
    by_id = {g["gate"]: g for g in json.loads(text)["gates"]}
    assert by_id["echo"]["output"] == "" and by_id["harness"]["output"]


def test_run_gates_fails_when_tool_missing(repo: Path) -> None:
    gates = repo / "harness" / "gates.toml"
    gates.write_text(
        gates.read_text(encoding="utf-8")
        + '\n[gate.missing]\nname = "M"\ntiers = ["T1"]\ncommands = [["harness-no-such-tool"]]\n'
    )
    result = run(repo, "run_gates.py", "--tier", "T1", "--only", "missing")
    assert result.returncode == 1 and "is not installed" in result.stdout


def test_run_gates_strict_fails_missing_environment(repo: Path) -> None:
    gates = repo / "harness" / "gates.toml"
    gates.write_text(
        gates.read_text(encoding="utf-8")
        + '\n[gate.db]\nname = "DB"\ntiers = ["T2"]\nrequires_env = "HARNESS_TEST_UNSET"\ncommands = [["true"]]\n'
    )
    assert run(repo, "run_gates.py", "--tier", "T2", "--only", "db").returncode == 0
    assert run(repo, "run_gates.py", "--tier", "T2", "--only", "db", "--strict").returncode == 1


def _git_repo_with_legacy(repo: Path) -> None:
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    (repo / "legacy.py").write_text("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "legacy")
    git(repo, "checkout", "-qb", "feature")


def test_greenfield_gate_checks_default_files(repo: Path) -> None:
    result = run(repo, "run_gates.py", "--tier", "T1", "--only", "pyfiles")
    assert "PASS" in result.stdout and "changed files" not in result.stdout


def test_brownfield_gate_checks_only_changed_files(repo: Path) -> None:
    set_mode(repo, "brownfield")
    _git_repo_with_legacy(repo)
    quiet = run(repo, "run_gates.py", "--tier", "T1", "--only", "pyfiles")
    assert "no changed files for this gate" in quiet.stdout
    (repo / "new_module.py").write_text("y = 2\n")
    (repo / "tests" / "test_new.py").write_text("z = 3\n")  # excluded by the gate
    active = run(repo, "run_gates.py", "--tier", "T1", "--only", "pyfiles")
    assert "PASS" in active.stdout and "1 changed files" in active.stdout


def test_since_mode_takes_tier_and_specs_from_commits(repo: Path) -> None:
    _git_repo_with_legacy(repo)
    spec = add_spec(repo, tier="T2")
    approve(spec)
    tag_test(repo, "FEAT-001-AC01")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "FEAT-001: load accounts")
    result = run(repo, "run_gates.py", "--since", "main", "--only", "ac-coverage")
    assert result.returncode == 0, result.stdout
    assert "checking FEAT-001" in result.stdout and "at T2" in result.stdout


def test_baseline_records_counts_only(repo: Path) -> None:
    set_mode(repo, "brownfield")
    _git_repo_with_legacy(repo)
    result = run(repo, "run_gates.py", "--baseline")
    assert result.returncode == 0, result.stdout
    written = result.stdout.split("Baseline: ")[-1].strip()
    report = (repo / written).read_text(encoding="utf-8")
    assert "| Lists Python files | pass |" in report and "legacy.py" not in report


# --- source sections and CI (R-CORE-014) ----------------------------------


def test_rule_source_must_name_a_readme_section(repo: Path) -> None:
    rules = repo / "harness" / "rules" / "testing.md"
    text = rules.read_text(encoding="utf-8").replace("harness/README.md, Traceability", "harness/README.md, Nowhere")
    rules.write_text(text, encoding="utf-8")
    result = run(repo, "lint_harness.py")
    assert result.returncode == 1 and "cites 'Nowhere'" in result.stdout


def test_ci_pipeline_must_run_strict_gates(repo: Path) -> None:
    assert "no CI pipeline runs the gates yet" in run(repo, "lint_harness.py").stdout
    workflow = repo / ".github" / "workflows" / "deploy.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text("name: deploy\non: push\n")
    assert run(repo, "lint_harness.py").returncode == 1
    shutil.copy2(repo / "harness" / "ci" / "github-actions.yml", workflow.parent / "gates.yml")
    result = run(repo, "lint_harness.py")
    assert result.returncode == 0 and "no CI pipeline" not in result.stdout


# --- add.py ------------------------------------------------------------------


def _project_toml(repo: Path) -> str:
    return (repo / "harness" / "project.toml").read_text(encoding="utf-8")


def test_add_profile_installs_and_is_idempotent(repo: Path) -> None:
    result = run(repo, "add.py", "profile", "sql-server")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "sql-server needs python" in result.stdout and "uv add --dev" in result.stdout
    assert 'profiles = ["python", "sql-server"]' in _project_toml(repo)
    for path in ("ruff.toml", "mypy.ini", "pytest.ini", ".sqlfluff", "harness/rules/python.md"):
        assert (repo / path).is_file(), path
    gates = (repo / "harness" / "gates.toml").read_text(encoding="utf-8")
    assert "[gate.lint]" in gates and "[gate.sql-lint]" in gates
    assert "sqlfluff" in (repo / "harness" / "dependency-allowlist.txt").read_text(encoding="utf-8")
    assert "id: ruff-check" in (repo / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert run(repo, "lint_harness.py").returncode == 0
    again = run(repo, "add.py", "profile", "python")
    assert "already added" in again.stdout and gates == (repo / "harness" / "gates.toml").read_text(encoding="utf-8")


def test_add_profile_keeps_existing_files(repo: Path) -> None:
    (repo / "ruff.toml").write_text("line-length = 88\n")
    result = run(repo, "add.py", "profile", "python")
    assert "merge by hand: ruff.toml" in result.stdout
    assert (repo / "ruff.toml").read_text() == "line-length = 88\n" and (repo / "ruff.toml.new").is_file()


def test_add_profile_seeds_allowlist_in_brownfield(repo: Path) -> None:
    set_mode(repo, "brownfield")
    (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "1"\ndependencies = ["Requests>=2"]\n')
    run(repo, "add.py", "profile", "python")
    assert "requests" in (repo / "harness" / "dependency-allowlist.txt").read_text(encoding="utf-8").split()
