"""Static validation of the harness.

Errors fail the check:
  - a rule without an owner or source, or a rule ID defined twice
  - a reference to a rule ID that is not defined (dangling reference)
  - a rule file, skill, agent or scenario with missing or invalid front matter
  - a relative markdown link that does not resolve
  - a missing template, or an invalid gates.toml
  - a rule whose source cites a section missing from harness/README.md
  - a CI pipeline that does not run the gates in strict mode (R-CORE-014)
  - an agent tool in harness/project.toml other than claude or codex, or a
    missing rules file (CLAUDE.md for claude, AGENTS.md for codex)
  - agent-tool copies of agents and skills, or the scoped-rules table in the
    rules file, out of sync with their sources in harness/ (fix with sync_adapters.py)

Warnings are reported but do not fail:
  - a rules file longer than the 200-line target
  - rules whose source is still TBC
  - no CI pipeline yet (R-CORE-014)
  - correction tags with three or more unpromoted entries, and unpromoted severe entries

Usage:
    python3 harness/scripts/lint_harness.py
"""

from __future__ import annotations

import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

from _common import RULES_FILES, correction_entries, load_project, meta_str, parse_front_matter, repo_root
from sync_adapters import check as check_sync

RULE_DEF_RE = re.compile(r"^- \*\*(R-[A-Z]+-\d{3})\*\*(.*)$", re.M)
RULE_REF_RE = re.compile(r"\bR-[A-Z]+-\d{3}\b")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CORRECTION_RE = re.compile(
    r"^### (C-\d+) · [^·]+ · [^·]+ · tag: ([a-z0-9-]+) · severity: (\w+)\n(.*?)(?=^### |\Z)", re.M | re.S
)

RULES_LINE_TARGET = 200
REQUIRED_TEMPLATES = ("spec.md", "plan.md", "adr.md", "review-record.md")
AGENT_ACCESS = {"read-only", "write-tests-only"}
VALID_TIERS = {"T0", "T1", "T2"}
PROMOTION_THRESHOLD = 3


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


# Bundled material that is not part of the active harness until added or copied.
INACTIVE_DIRS = {"templates", "profiles", "ci"}
SOURCE_DOC = "harness/README.md"
# CI definitions R-CORE-014 applies to, relative to the root.
PIPELINE_GLOBS = (
    "azure-pipelines.yml",
    "azure-pipelines.yaml",
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    ".gitlab-ci.yml",
    "bitbucket-pipelines.yml",
)


def harness_docs(root: Path) -> list[Path]:
    """Markdown files that make up the active harness and its decision record."""
    docs = [root / load_project(root).rules_file]
    docs += sorted((root / "harness").rglob("*.md"))
    docs += sorted((root / "docs" / "adr").glob("*.md")) if (root / "docs" / "adr").is_dir() else []
    return [doc for doc in docs if doc.is_file() and not (INACTIVE_DIRS & set(doc.relative_to(root).parts[1:2]))]


def source_sections(root: Path) -> set[str]:
    path = root / SOURCE_DOC
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return {match.strip() for match in re.findall(r"^#{2,3} (.+)$", text, re.M)}


def check_rules(root: Path, report: Report) -> set[str]:
    """Validate rule definitions; return the set of defined rule IDs."""
    rule_files = [root / load_project(root).rules_file, *sorted((root / "harness" / "rules").glob("*.md"))]
    seen: Counter[str] = Counter()
    sections = source_sections(root)
    for path in rule_files:
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        text = path.read_text(encoding="utf-8")
        if path.parent.name == "rules":
            meta, _ = parse_front_matter(text)
            if not meta_str(meta, "name"):
                report.error(f"{rel}: front matter needs 'name'")
            applies = meta.get("applies_to")
            if not isinstance(applies, list) or not applies:
                report.error(f"{rel}: front matter needs a non-empty 'applies_to' list")
        for rule_id, rest in RULE_DEF_RE.findall(text):
            seen[rule_id] += 1
            if "owner:" not in rest:
                report.error(f"{rel}: {rule_id} has no owner")
            source = re.search(r"source:\s*([^)]*)", rest)
            if source is None or not source.group(1).strip():
                report.error(f"{rel}: {rule_id} has no source")
            elif "TBC" in source.group(1):
                report.warn(f"{rel}: {rule_id} source is TBC ({source.group(1).strip()})")
            elif source.group(1).startswith(SOURCE_DOC + ","):
                section = source.group(1).split(",", 1)[1].strip()
                if section not in sections:
                    report.error(f"{rel}: {rule_id} cites '{section}', which is not a heading in {SOURCE_DOC}")
    for rule_id, count in seen.items():
        if count > 1:
            report.error(f"{rule_id} is defined {count} times; each rule is stated once")
    return set(seen)


def check_references(root: Path, defined: set[str], report: Report) -> None:
    for path in harness_docs(root):
        for rule_id in sorted(set(RULE_REF_RE.findall(path.read_text(encoding="utf-8"))) - defined):
            report.error(f"{path.relative_to(root)}: refers to undefined rule {rule_id}")


def check_links(root: Path, report: Report) -> None:
    for path in harness_docs(root):
        if not path.is_file():
            continue
        for target in LINK_RE.findall(path.read_text(encoding="utf-8")):
            if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                continue
            resolved = (path.parent / target.split("#", 1)[0]).resolve()
            if not resolved.exists():
                report.error(f"{path.relative_to(root)}: broken link to {target}")


def check_skills(root: Path, report: Report) -> None:
    skills_dir = root / "harness" / "skills"
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else []:
        skill_file = skill_dir / "SKILL.md"
        rel = skill_file.relative_to(root)
        if not skill_file.is_file():
            report.error(f"{skill_dir.relative_to(root)}: missing SKILL.md")
            continue
        meta, _ = parse_front_matter(skill_file.read_text(encoding="utf-8"))
        if meta_str(meta, "name") != skill_dir.name:
            report.error(f"{rel}: front matter 'name' must be '{skill_dir.name}'")
        description = meta_str(meta, "description")
        if not description:
            report.error(f"{rel}: front matter needs 'description'")
        elif len(description) > 1024:
            report.error(f"{rel}: description exceeds 1024 characters")


def check_agents(root: Path, report: Report) -> None:
    for path in sorted((root / "harness" / "agents").glob("*.md")):
        rel = path.relative_to(root)
        meta, _ = parse_front_matter(path.read_text(encoding="utf-8"))
        if meta_str(meta, "name") != path.stem:
            report.error(f"{rel}: front matter 'name' must be '{path.stem}'")
        if not meta_str(meta, "description"):
            report.error(f"{rel}: front matter needs 'description'")
        if meta_str(meta, "access") not in AGENT_ACCESS:
            report.error(f"{rel}: 'access' must be one of {sorted(AGENT_ACCESS)}")
        tiers = meta.get("tiers")
        if not isinstance(tiers, list) or not tiers or not set(tiers) <= VALID_TIERS:
            report.error(f"{rel}: 'tiers' must list T0, T1 or T2")


def check_scenarios(root: Path, defined: set[str], report: Report) -> None:
    for path in sorted((root / "harness" / "scenarios").glob("*.md")):
        rel = path.relative_to(root)
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        if not meta_str(meta, "id"):
            report.error(f"{rel}: front matter needs 'id'")
        if meta_str(meta, "rule") not in defined:
            report.error(f"{rel}: 'rule' must name a defined rule ID")
        for part in ("**Setup:**", "**Prompt to the builder:**", "**Pass:**", "**Fail:**"):
            if part not in body:
                report.error(f"{rel}: missing {part}")


def check_templates_and_gates(root: Path, report: Report) -> None:
    for name in REQUIRED_TEMPLATES:
        if not (root / "harness" / "templates" / name).is_file():
            report.error(f"harness/templates/{name} is missing")
    gates_path = root / "harness" / "gates.toml"
    if not gates_path.is_file():
        report.error("harness/gates.toml is missing")
        return
    try:
        gates = tomllib.loads(gates_path.read_text(encoding="utf-8")).get("gate", {})
    except tomllib.TOMLDecodeError as exc:
        report.error(f"harness/gates.toml does not parse: {exc}")
        return
    for gate_id, gate in gates.items():
        if not isinstance(gate, dict):
            report.error(f"gates.toml: gate.{gate_id} must be a table")
            continue
        if not gate.get("name"):
            report.error(f"gates.toml: gate.{gate_id} needs 'name'")
        tiers = gate.get("tiers")
        if not isinstance(tiers, list) or not tiers or not set(tiers) <= VALID_TIERS:
            report.error(f"gates.toml: gate.{gate_id} 'tiers' must list T0, T1 or T2")
        commands = gate.get("commands")
        if not isinstance(commands, list) or not commands or not all(isinstance(c, list) and c for c in commands):
            report.error(f"gates.toml: gate.{gate_id} 'commands' must be a list of argument lists")


def check_rules_file(root: Path, report: Report) -> None:
    project = load_project(root)
    if project.agent not in RULES_FILES:
        report.error(f"harness/project.toml: agent must be one of {', '.join(sorted(RULES_FILES))}")
    path = root / project.rules_file
    if not path.is_file():
        report.error(f"{project.rules_file} is missing")
        return
    lines = len(path.read_text(encoding="utf-8").splitlines())
    if lines > RULES_LINE_TARGET:
        report.warn(
            f"{project.rules_file} has {lines} lines; target is under {RULES_LINE_TARGET}. "
            "Move detail into scoped rules or skills."
        )


def check_corrections(root: Path, report: Report) -> None:
    path = root / "harness" / "corrections.md"
    if not path.is_file():
        report.error("harness/corrections.md is missing")
        return
    unpromoted: dict[str, list[str]] = {}
    entries_text = correction_entries(path.read_text(encoding="utf-8"))
    for entry_id, tag, severity, body in CORRECTION_RE.findall(entries_text):
        if re.search(r"^- Promoted:\s*no\s*$", body, re.M) is None:
            continue
        unpromoted.setdefault(tag, []).append(entry_id)
        if severity == "severe":
            report.warn(f"corrections: {entry_id} is severe and not yet promoted to a rule")
    for tag, entries in sorted(unpromoted.items()):
        if len(entries) >= PROMOTION_THRESHOLD:
            report.warn(
                f"corrections: tag '{tag}' has {len(entries)} unpromoted entries ({', '.join(entries)}); propose a rule"
            )


def check_adapters(root: Path, report: Report) -> None:
    for problem in check_sync(root):
        report.error(f"adapter sync: {problem}; run python3 harness/scripts/sync_adapters.py")


def check_ci(root: Path, report: Report) -> None:
    """R-CORE-014: a CI pipeline must run the gates in strict mode."""
    pipelines = sorted({path for pattern in PIPELINE_GLOBS for path in root.glob(pattern) if path.is_file()})
    if not pipelines:
        report.warn("no CI pipeline runs the gates yet; add one from harness/ci/ before the first merge (R-CORE-014)")
        return
    for path in pipelines:
        text = path.read_text(encoding="utf-8")
        if "harness/scripts/run_gates.py" in text and "--strict" in text:
            return
    names = ", ".join(path.relative_to(root).as_posix() for path in pipelines)
    report.error(f"no CI pipeline runs harness/scripts/run_gates.py with --strict ({names}); see R-CORE-014")


def main() -> int:
    root = repo_root()
    report = Report()
    check_rules_file(root, report)
    defined = check_rules(root, report)
    check_references(root, defined, report)
    check_links(root, report)
    check_skills(root, report)
    check_agents(root, report)
    check_scenarios(root, defined, report)
    check_templates_and_gates(root, report)
    check_corrections(root, report)
    check_adapters(root, report)
    check_ci(root, report)

    for warning in report.warnings:
        print(f"WARN: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    status = "FAIL" if report.errors else "PASS"
    print(f"{status}: harness lint, {len(defined)} rules, {len(report.errors)} errors, {len(report.warnings)} warnings")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
