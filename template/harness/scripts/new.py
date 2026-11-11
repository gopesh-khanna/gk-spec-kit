"""Scaffold harness artefacts (specs, plans, ADRs, corrections) with the next free ID.

Usage:
    python harness/scripts/new.py spec "Load customer accounts" [--tier T2]
    python harness/scripts/new.py plan FEAT-012
    python harness/scripts/new.py adr "Use pyodbc for SQL Server access"
    python harness/scripts/new.py correction --feature FEAT-012 --tag logging \
        --wrong "Logged account names" --correct "Log account IDs only" [--severe]
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from _common import correction_entries, find_spec, meta_str, repo_root, slugify

TEMPLATES = Path("harness/templates")
CORRECTIONS = Path("harness/corrections.md")
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FEATURE_DIR_PATTERN = r"FEAT-(\d+)"
ADR_FILE_PATTERN = r"ADR-(\d+)"
CORRECTION_PATTERN = r"C-(\d+)"
CORRECTION_HEADING_RE = re.compile(r"^### (C-\d+)", re.M)


def _next_number(names: list[str], pattern: str) -> int:
    numbers = [int(m.group(1)) for name in names if (m := re.match(pattern, name))]
    return max(numbers, default=0) + 1


def _render(template: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)
    return template


def _write_new(path: Path, content: str) -> None:
    """Create a file, refusing to overwrite one that exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(content)


def new_spec(root: Path, title: str, tier: str) -> Path:
    specs_dir = root / "specs"
    existing = [p.name for p in specs_dir.iterdir()] if specs_dir.is_dir() else []
    feature_id = f"FEAT-{_next_number(existing, FEATURE_DIR_PATTERN):03d}"
    directory = specs_dir / f"{feature_id}-{slugify(title)}"
    template = (root / TEMPLATES / "spec.md").read_text(encoding="utf-8")
    content = _render(template, {"id": feature_id, "title": title, "date": date.today().isoformat()})
    content = content.replace("tier: T1", f"tier: {tier}", 1)
    _write_new(directory / "spec.md", content)
    (directory / "evidence").mkdir(exist_ok=True)
    (directory / "evidence" / ".gitkeep").touch()
    return directory / "spec.md"


def new_plan(root: Path, feature_id: str) -> Path:
    spec = find_spec(root, feature_id)
    if spec is None:
        raise SystemExit(f"No spec found for {feature_id}")
    if spec.status != "Approved":
        raise SystemExit(f"{feature_id} has status '{spec.status}'; plan only an Approved spec (R-CORE-001)")
    template = (root / TEMPLATES / "plan.md").read_text(encoding="utf-8")
    title = meta_str(spec.meta, "title")
    path = spec.directory / "plan.md"
    _write_new(path, _render(template, {"id": feature_id, "title": title}))
    return path


def new_adr(root: Path, title: str) -> Path:
    adr_dir = root / "docs" / "adr"
    existing = [p.name for p in adr_dir.iterdir()] if adr_dir.is_dir() else []
    adr_id = f"ADR-{_next_number(existing, ADR_FILE_PATTERN):04d}"
    template = (root / TEMPLATES / "adr.md").read_text(encoding="utf-8")
    path = adr_dir / f"{adr_id}-{slugify(title)}.md"
    _write_new(path, _render(template, {"id": adr_id, "title": title, "date": date.today().isoformat()}))
    return path


def new_correction(root: Path, feature: str, tag: str, wrong: str, correct: str, severe: bool) -> str:
    if not TAG_RE.match(tag):
        raise SystemExit("Tag must be lower case letters, digits and hyphens, e.g. 'logging'")
    path = root / CORRECTIONS
    text = path.read_text(encoding="utf-8")
    existing = CORRECTION_HEADING_RE.findall(correction_entries(text))
    entry_id = f"C-{_next_number(existing, CORRECTION_PATTERN):04d}"
    severity = "severe" if severe else "normal"
    entry = (
        f"\n### {entry_id} · {date.today().isoformat()} · {feature} · tag: {tag} · severity: {severity}\n"
        f"- Wrong: {wrong.strip()}\n"
        f"- Correct: {correct.strip()}\n"
        f"- Promoted: no\n"
    )
    # Append only: existing entries are never rewritten.
    with path.open("a", encoding="utf-8") as handle:
        handle.write(entry)
    return entry_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold harness artefacts")
    sub = parser.add_subparsers(dest="kind", required=True)

    spec = sub.add_parser("spec", help="new feature spec")
    spec.add_argument("title")
    spec.add_argument("--tier", choices=["T0", "T1", "T2"], default="T1")

    plan = sub.add_parser("plan", help="new plan for an approved spec")
    plan.add_argument("feature_id")

    adr = sub.add_parser("adr", help="new architecture decision record")
    adr.add_argument("title")

    corr = sub.add_parser("correction", help="append a correction to the knowledge log")
    corr.add_argument("--feature", required=True)
    corr.add_argument("--tag", required=True)
    corr.add_argument("--wrong", required=True)
    corr.add_argument("--correct", required=True)
    corr.add_argument("--severe", action="store_true")

    args = parser.parse_args(argv)
    root = repo_root()
    if args.kind == "spec":
        print(new_spec(root, args.title, args.tier).relative_to(root))
    elif args.kind == "plan":
        print(new_plan(root, args.feature_id).relative_to(root))
    elif args.kind == "adr":
        print(new_adr(root, args.title).relative_to(root))
    else:
        print(new_correction(root, args.feature, args.tag, args.wrong, args.correct, args.severe))
    return 0


if __name__ == "__main__":
    sys.exit(main())
