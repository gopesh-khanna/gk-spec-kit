"""Gate: every direct dependency in pyproject.toml is on the approved allowlist.

Checks [project.dependencies], [project.optional-dependencies] and
[dependency-groups]. Transitive dependencies are governed through uv.lock
review, not by this gate.

Usage:
    python3 harness/scripts/check_dependencies.py
"""

from __future__ import annotations

import re
import sys
import tomllib
from collections.abc import Iterable
from pathlib import Path

from _common import repo_root

ALLOWLIST = Path("harness/dependency-allowlist.txt")
NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalise(name: str) -> str:
    """PEP 503 normalisation: lower case, runs of -_. become a single hyphen."""
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_name(requirement: str) -> str | None:
    """Extract the package name from a requirement string such as 'ruff>=0.15'."""
    match = NAME_RE.match(requirement)
    return normalise(match.group(1)) if match else None


def declared(pyproject: dict[str, object]) -> dict[str, str]:
    """Map each declared package to the table that declares it."""
    found: dict[str, str] = {}

    def add(requirements: Iterable[object], where: str) -> None:
        for item in requirements:
            # Dependency groups may include other groups as {"include-group": ...}.
            if isinstance(item, str) and (name := requirement_name(item)):
                found.setdefault(name, where)

    project = pyproject.get("project", {})
    if isinstance(project, dict):
        add(project.get("dependencies", []), "project.dependencies")
        optional = project.get("optional-dependencies", {})
        if isinstance(optional, dict):
            for extra, reqs in optional.items():
                add(reqs, f"project.optional-dependencies.{extra}")
    groups = pyproject.get("dependency-groups", {})
    if isinstance(groups, dict):
        for group, reqs in groups.items():
            add(reqs, f"dependency-groups.{group}")
    return found


def load_allowlist(path: Path) -> set[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return {normalise(line.strip()) for line in lines if line.strip() and not line.lstrip().startswith("#")}


def main() -> int:
    root = repo_root()
    pyproject_path = root / "pyproject.toml"
    allowlist_path = root / ALLOWLIST
    if not pyproject_path.is_file():
        print("PASS: no pyproject.toml yet, so no declared dependencies")
        return 0
    if not allowlist_path.is_file():
        print(f"FAIL: {ALLOWLIST} not found")
        return 1

    packages = declared(tomllib.loads(pyproject_path.read_text(encoding="utf-8")))
    allowed = load_allowlist(allowlist_path)
    unapproved = {name: where for name, where in packages.items() if name not in allowed}

    if unapproved:
        print("FAIL: dependencies not on the allowlist (hard stop R-CORE-007: get approval first)")
        for name, where in sorted(unapproved.items()):
            print(f"  - {name} ({where})")
        return 1
    print(f"PASS: {len(packages)} declared dependencies are all on the allowlist")
    return 0


if __name__ == "__main__":
    sys.exit(main())
