"""Tests for GK Spec Kit itself: the installer and the harness it installs.

python3 -m pytest tests -q
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1]
# Words that must never appear in an installed project: the kit's name and placeholders.
FORBIDDEN = re.compile(
    r"GK Spec Kit|gksk|__(project_name|harness_version|agents|mode|python|date|profiles|kit_version)__",
    re.I,
)


def init(target: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(KIT / "gksk.py"), "init", str(target), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def script(project: Path, name: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "HARNESS_ROOT"}
    return subprocess.run(
        [sys.executable, f"harness/scripts/{name}", *args],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def text_files(project: Path) -> list[Path]:
    return [
        p
        for p in project.rglob("*")
        if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts
    ]


@pytest.mark.parametrize("agents", ["claude", "codex", "claude,codex"])
def test_greenfield_install_is_complete_and_neutral(
    tmp_path: Path, agents: str
) -> None:
    project = tmp_path / "orders-service"
    result = init(project, "--agents", agents)
    assert result.returncode == 0, result.stdout + result.stderr

    lint = script(project, "lint_harness.py")
    assert lint.returncode == 0, lint.stdout
    assert "no CI pipeline runs the gates yet" in lint.stdout
    assert script(project, "sync_adapters.py", "--check").returncode == 0

    chosen = agents.split(",")
    assert (project / "CLAUDE.md").exists() == ("claude" in chosen)
    assert (project / ".claude" / "skills" / "specify" / "SKILL.md").exists() == (
        "claude" in chosen
    )
    assert (project / ".codex" / "agents" / "reviewer.toml").exists() == (
        "codex" in chosen
    )
    assert (project / ".agents" / "skills" / "review" / "SKILL.md").exists() == (
        "codex" in chosen
    )

    settings = tomllib.loads((project / "harness" / "project.toml").read_text())[
        "project"
    ]
    assert settings["name"] == "orders-service" and settings["agents"] == chosen
    assert settings["profiles"] == [] and settings["mode"] == "greenfield"
    assert not (project / "pyproject.toml").exists() and not list(
        project.glob("azure-pipelines.yml")
    )

    offenders = [
        str(p.relative_to(project))
        for p in text_files(project)
        if FORBIDDEN.search(p.read_text(errors="ignore"))
    ]
    assert not offenders, offenders


def test_installed_harness_has_no_personal_references(tmp_path: Path) -> None:
    project = tmp_path / "p"
    assert init(project).returncode == 0
    for path in text_files(project):
        text = path.read_text(errors="ignore")
        owners = (
            set(re.findall(r"owner: ([^;)]+)", text)) if path.suffix == ".md" else set()
        )
        assert owners <= {"maintainers"}, (path, owners)
        assert not re.search(
            r"claude\.ai/artifact|@(?!example\.com)[a-z0-9.-]+\.(com|org)", text
        ), path


def test_codex_files_parse(tmp_path: Path) -> None:
    project = tmp_path / "p"
    assert init(project, "--agents", "codex").returncode == 0
    for path in (project / ".codex" / "agents").glob("*.toml"):
        data = tomllib.loads(path.read_text())
        assert (
            data["name"] == path.stem
            and data["description"]
            and "You are the" in data["developer_instructions"]
        )
    tomllib.loads((project / ".codex" / "config.toml").read_text())


def test_non_empty_folder_needs_brownfield(tmp_path: Path) -> None:
    existing = tmp_path / "legacy"
    (existing / "src").mkdir(parents=True)
    (existing / "src" / "app.py").write_text("x = 1\n")
    refused = init(existing)
    assert refused.returncode != 0 and "--brownfield" in (
        refused.stdout + refused.stderr
    )


def test_brownfield_keeps_existing_files(tmp_path: Path) -> None:
    existing = tmp_path / "legacy"
    existing.mkdir()
    (existing / "app.py").write_text("x = 1\n")
    (existing / ".pre-commit-config.yaml").write_text("repos: []\n")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=existing, check=True)
    result = init(existing, "--brownfield", "--agents", "codex")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (existing / ".pre-commit-config.yaml").read_text() == "repos: []\n"
    assert (
        existing / ".pre-commit-config.yaml.new"
    ).is_file() and ".pre-commit-config.yaml" in result.stdout
    assert 'mode = "brownfield"' in (existing / "harness" / "project.toml").read_text()
    assert "--baseline" in result.stdout
    assert script(existing, "lint_harness.py").returncode == 0


def test_second_install_is_refused(tmp_path: Path) -> None:
    project = tmp_path / "p"
    assert init(project).returncode == 0
    again = init(project, "--brownfield")
    assert again.returncode != 0 and "already has the harness" in (
        again.stdout + again.stderr
    )


def test_profile_and_ci_after_install(tmp_path: Path) -> None:
    project = tmp_path / "p"
    assert init(project).returncode == 0
    added = script(project, "add.py", "profile", "sql-server")
    assert added.returncode == 0, added.stdout + added.stderr
    settings = tomllib.loads((project / "harness" / "project.toml").read_text())[
        "project"
    ]
    assert settings["profiles"] == ["python", "sql-server"]
    (project / "azure-pipelines.yml").write_text(
        (project / "harness" / "ci" / "azure-pipelines.yml").read_text()
    )
    lint = script(project, "lint_harness.py")
    assert lint.returncode == 0 and "no CI pipeline" not in lint.stdout, lint.stdout
