"""Tests for the dependency allowlist gate (Python profile)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "harness" / "scripts" / "check_dependencies.py"
PYPROJECT = (
    '[project]\nname = "x"\nversion = "0"\ndependencies = []\n\n[dependency-groups]\ndev = ["pytest>=8", "ruff"]\n'
)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    shutil.copytree(REPO / "harness", tmp_path / "harness", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    return tmp_path


def run(repo: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HARNESS_ROOT": str(repo)}
    return subprocess.run([sys.executable, str(SCRIPT)], cwd=repo, env=env, capture_output=True, text=True, check=False)


def test_dependencies_pass_for_template(repo: Path) -> None:
    result = run(repo)
    assert result.returncode == 0, result.stdout


def test_dependencies_fail_for_unlisted_package(repo: Path) -> None:
    pyproject = repo / "pyproject.toml"
    unlisted = 'dependencies = ["harness-unlisted-package>=1"]'
    pyproject.write_text(pyproject.read_text().replace("dependencies = []", unlisted))
    result = run(repo)
    assert result.returncode == 1 and "harness-unlisted-package" in result.stdout


def test_no_pyproject_passes(repo: Path) -> None:
    (repo / "pyproject.toml").unlink()
    result = run(repo)
    assert result.returncode == 0 and "no pyproject.toml" in result.stdout
