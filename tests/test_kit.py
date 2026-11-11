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
    r"GK Spec Kit|gksk|__(project_name|harness_version|agents?|agent_dirs|rules_file|mode|python|date|profiles|kit_version)__|<!-- /?agent|# agent:\w|# /agent\b",
    re.I,
)
# Mentions of the agent tool that is not installed.
OTHER_TOOL = {
    "claude": re.compile(r"codex|\.agents/|AGENTS\.md", re.I),
    "codex": re.compile(r"claude|CLAUDE\.md", re.I),
}
PROTECTED_GLOB = re.compile(r'^\s*"[^"]+",\s*(#.*)?$')


def init(
    target: Path, *args: str, agent: str | None = "claude"
) -> subprocess.CompletedProcess[str]:
    """Run the installer; agent=None leaves out --agent to test that it is required."""
    agent_args = ["--agent", agent] if agent else []
    return subprocess.run(
        [sys.executable, str(KIT / "gksk.py"), "init", str(target), *agent_args, *args],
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


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_greenfield_install_is_complete_and_neutral(
    tmp_path: Path, agent: str
) -> None:
    project = tmp_path / "orders-service"
    result = init(project, agent=agent)
    assert result.returncode == 0, result.stdout + result.stderr

    lint = script(project, "lint_harness.py")
    assert lint.returncode == 0, lint.stdout
    assert "no CI pipeline runs the gates yet" in lint.stdout
    assert script(project, "sync_adapters.py", "--check").returncode == 0

    claude = agent == "claude"
    # Exactly one rules file, named for the tool, rendered from template/AGENTS.md.
    assert (project / "CLAUDE.md").exists() == claude
    assert (project / "AGENTS.md").exists() == (not claude)
    rules = (project / ("CLAUDE.md" if claude else "AGENTS.md")).read_text()
    assert rules.startswith("# CLAUDE.md\n" if claude else "# AGENTS.md\n")
    # Only this tool's agent block survives rendering.
    own, other = (".claude/", ".codex/") if claude else (".codex/", ".claude/")
    assert own in rules and other not in rules
    assert (project / ".claude" / "skills" / "specify" / "SKILL.md").exists() == claude
    assert (project / ".codex" / "agents" / "reviewer.toml").exists() == (not claude)
    assert (project / ".agents" / "skills" / "launch-review" / "SKILL.md").exists() == (
        not claude
    )

    settings = tomllib.loads((project / "harness" / "project.toml").read_text())[
        "project"
    ]
    assert settings["name"] == "orders-service" and settings["agent"] == agent
    assert settings["profiles"] == [] and settings["mode"] == "greenfield"
    # Finder and Explorer files must never be committed: under harness/ they
    # would set off the protected-file drift check (found in a live session).
    for name in ("harness/.DS_Store", "Thumbs.db"):
        ignored = subprocess.run(["git", "check-ignore", "-q", name], cwd=project, check=False)
        assert ignored.returncode == 0, name
    assert not (project / "pyproject.toml").exists() and not list(
        project.glob("azure-pipelines.yml")
    )

    offenders = [
        str(p.relative_to(project))
        for p in text_files(project)
        if FORBIDDEN.search(p.read_text(errors="ignore"))
    ]
    assert not offenders, offenders

    # The installed docs and configuration are written for this tool alone.
    # Exempt: Python code (the hooks and scripts serve both tools by design) and
    # the protected-path globs in project.toml, which list every tool's files on
    # purpose so an agent cannot add the other tool's configuration.
    other_tool = OTHER_TOOL[agent]
    mentions = [
        f"{p.relative_to(project)}: {line.strip()}"
        for p in text_files(project)
        if p.suffix != ".py"
        for line in p.read_text(errors="ignore").splitlines()
        if other_tool.search(line)
        and not (p.name == "project.toml" and PROTECTED_GLOB.match(line))
    ]
    assert not mentions, "\n".join(mentions)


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


def test_agent_is_required_and_single(tmp_path: Path) -> None:
    for agent in (None, "claude,codex", "cursor"):
        refused = init(tmp_path / "p", agent=agent)
        assert refused.returncode != 0 and "--agent" in refused.stderr, agent
        assert not (tmp_path / "p").exists()


def test_codex_files_parse(tmp_path: Path) -> None:
    project = tmp_path / "p"
    assert init(project, agent="codex").returncode == 0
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
    result = init(existing, "--brownfield", agent="codex")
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


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_installed_harness_passes_its_own_tests(tmp_path: Path, agent: str) -> None:
    # The harness tests cannot run inside template/: project.toml there still
    # holds placeholders. Run them where they really live, in an installed project.
    project = tmp_path / "p"
    assert init(project, agent=agent).returncode == 0
    env = {k: v for k, v in os.environ.items() if k != "HARNESS_ROOT"}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "harness/tests", "-q", "-p", "no:cacheprovider"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-1000:]
