"""Shared helpers for the harness scripts and hooks.

The harness uses the Python standard library only (Python 3.11+), so it runs in
any environment without extra packages needing approval.
"""

from __future__ import annotations

import functools
import os
import re
import subprocess  # nosec B404 - fixed git invocations only
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Feature and acceptance-criterion identifiers, e.g. FEAT-012 and FEAT-012-AC03.
FEATURE_ID_RE = re.compile(r"\bFEAT-\d{3,}\b")
AC_ID_RE = re.compile(r"\bFEAT-\d{3,}-AC\d{2,}\b")
TIER_ORDER = {"T0": 0, "T1": 1, "T2": 2}
# The file each agent tool reads its rules from.
RULES_FILES = {"claude": "CLAUDE.md", "codex": "AGENTS.md"}

FrontMatter = dict[str, str | list[str]]


def repo_root() -> Path:
    """Return the repository root.

    HARNESS_ROOT overrides the default so the harness tests can run the scripts
    against a temporary copy of the repository.
    """
    override = os.environ.get("HARNESS_ROOT")
    if override:
        return Path(override).resolve()
    # This file lives at <root>/harness/scripts/_common.py.
    return Path(__file__).resolve().parents[2]


# --- Project settings -------------------------------------------------------


@dataclass(frozen=True)
class Project:
    """Settings from harness/project.toml, with safe defaults when it is absent."""

    name: str = "project"
    agent: str = ""
    profiles: list[str] = field(default_factory=list)
    mode: str = "greenfield"
    base_branch: str = "main"
    test_dirs: list[str] = field(default_factory=lambda: ["tests"])
    protected: list[str] = field(default_factory=lambda: ["AGENTS.md", "CLAUDE.md", "harness/**"])
    evidence: list[str] = field(default_factory=lambda: ["specs/*/evidence/**", "evidence/**"])
    approvals: list[str] = field(default_factory=lambda: ["specs/*/spec.md", "specs/*/plan.md", "docs/adr/*.md"])
    dependency_commands: list[str] = field(default_factory=list)
    database_clients: list[str] = field(default_factory=list)

    @property
    def rules_file(self) -> str:
        """The agent rules file for this repository's agent tool.

        Derived from 'agent' rather than stored, so the two cannot disagree.
        AGENTS.md is the fallback: it is the name most agent tools read.
        """
        return RULES_FILES.get(self.agent, "AGENTS.md")


def _str_list(value: object, default: list[str]) -> list[str]:
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    return default


def load_project(root: Path) -> Project:
    path = root / "harness" / "project.toml"
    if not path.is_file():
        return Project()
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    protected = data.get("protected", {})
    stops = data.get("hard_stops", {})
    base = Project()
    return Project(
        name=str(project.get("name", base.name)),
        agent=str(project.get("agent", base.agent)),
        profiles=_str_list(project.get("profiles"), base.profiles),
        mode=str(project.get("mode", base.mode)),
        base_branch=str(project.get("base_branch", base.base_branch)),
        test_dirs=_str_list(project.get("test_dirs"), base.test_dirs),
        protected=_str_list(protected.get("paths"), base.protected),
        evidence=_str_list(protected.get("evidence"), base.evidence),
        approvals=_str_list(protected.get("approvals"), base.approvals),
        dependency_commands=_str_list(stops.get("dependency_commands"), base.dependency_commands),
        database_clients=_str_list(stops.get("database_clients"), base.database_clients),
    )


@functools.cache
def _glob_regex(pattern: str) -> re.Pattern[str]:
    """Compile a glob where '**' crosses directories and '*' and '?' do not."""
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            parts.append("(?:.*/)?")  # zero or more leading directories
            index += 3
        elif pattern.startswith("**", index):
            parts.append(".*")
            index += 2
        elif pattern[index] == "*":
            parts.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            parts.append("[^/]")
            index += 1
        else:
            parts.append(re.escape(pattern[index]))
            index += 1
    return re.compile("".join(parts) + r"\Z")


def matches(path: str, patterns: list[str]) -> bool:
    """True when a root-relative POSIX path matches any glob pattern."""
    return any(_glob_regex(pattern).match(path) for pattern in patterns)


def relative_path(root: Path, path: str) -> str | None:
    """Root-relative POSIX path for an absolute or relative path, or None if outside."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        return candidate.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


# --- Front matter and specs --------------------------------------------------


def parse_front_matter(text: str) -> tuple[FrontMatter, str]:
    """Split a markdown document into its front matter and body.

    Supports the small subset the harness writes: ``key: value`` lines and
    inline lists ``key: [a, b]``. Anything richer is out of scope by design.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: FrontMatter = {}
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            body = "\n".join(lines[index + 1 :])
            return meta, body
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, _, raw = line.partition(":")
        value = raw.strip()
        if value.startswith("[") and value.endswith("]"):
            items = [item.strip().strip("\"'") for item in value[1:-1].split(",")]
            meta[key.strip()] = [item for item in items if item]
        else:
            meta[key.strip()] = value.strip("\"'")
    # No closing delimiter: treat the whole document as body.
    return {}, text


def meta_str(meta: FrontMatter, key: str) -> str:
    """Return a front matter value as a string ('' when missing or a list)."""
    value = meta.get(key, "")
    return value if isinstance(value, str) else ""


@dataclass(frozen=True)
class Spec:
    """A feature spec found under specs/."""

    feature_id: str
    directory: Path
    meta: FrontMatter
    body: str

    @property
    def tier(self) -> str:
        return meta_str(self.meta, "tier").upper()

    @property
    def status(self) -> str:
        return meta_str(self.meta, "status")

    def acceptance_criteria(self) -> set[str]:
        """AC IDs defined in the spec's 'Acceptance criteria' section."""
        section = _section(self.body, "Acceptance criteria")
        return {ac for ac in AC_ID_RE.findall(section) if ac.startswith(self.feature_id + "-")}


def _section(body: str, heading: str) -> str:
    """Return the text under a level-2 heading, up to the next level-2 heading."""
    pattern = re.compile(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", re.M | re.S)
    match = pattern.search(body)
    return match.group(1) if match else ""


def load_specs(root: Path) -> list[Spec]:
    """Load every spec at specs/<FEAT-id>-<slug>/spec.md, sorted by ID."""
    specs: list[Spec] = []
    specs_dir = root / "specs"
    if not specs_dir.is_dir():
        return specs
    for spec_file in sorted(specs_dir.glob("FEAT-*/spec.md")):
        meta, body = parse_front_matter(spec_file.read_text(encoding="utf-8"))
        match = FEATURE_ID_RE.match(spec_file.parent.name)
        if match is None:
            continue
        specs.append(Spec(match.group(0), spec_file.parent, meta, body))
    return specs


def find_spec(root: Path, feature_id: str) -> Spec | None:
    """Return the spec with the given feature ID, or None."""
    for spec in load_specs(root):
        if spec.feature_id == feature_id:
            return spec
    return None


# --- Git ---------------------------------------------------------------------


def git(root: Path, *args: str) -> str | None:
    """Run a git command; return stdout, or None when git or the repository is unavailable."""
    try:
        completed = subprocess.run(  # nosec B603 B607 - fixed git arguments
            ["git", *args], cwd=root, capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return None
    return completed.stdout if completed.returncode == 0 else None


def changed_files(root: Path, base: str) -> list[str] | None:
    """Files added, copied, modified or renamed against base, plus uncommitted and untracked files.

    Returns None when git cannot compare against base (no repository, or base unknown).
    """
    merge_base = git(root, "merge-base", base, "HEAD")
    if merge_base is None:
        # Base branch unknown (e.g. a new local repository): compare with HEAD only.
        merge_base = git(root, "rev-parse", "HEAD")
    if merge_base is None:
        return None
    names: set[str] = set()
    for output in (
        git(root, "diff", "--name-only", "--diff-filter=ACMR", merge_base.strip()),
        git(root, "ls-files", "--others", "--exclude-standard"),
    ):
        names.update(line for line in (output or "").splitlines() if line)
    return sorted(name for name in names if (root / name).is_file())


# --- Corrections log ----------------------------------------------------------


def correction_entries(text: str) -> str:
    """Return the part of corrections.md after '## Entries'.

    The format example above that heading must not be read as a real entry.
    """
    marker = re.search(r"^## Entries\s*$", text, re.M)
    return text[marker.end() :] if marker else ""


def slugify(title: str) -> str:
    """Lower-case, hyphen-separated slug for file and directory names."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:60].rstrip("-") or "untitled"
