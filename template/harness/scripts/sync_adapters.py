"""Generate agent-tool copies of the canonical harness files.

harness/agents/*.md and harness/skills/*/SKILL.md are the single source. This
script writes the copies for the agent tool set in harness/project.toml, and
fills the scoped-rules table in the rules file from the front matter of
harness/rules/*.md.

Usage:
    python3 harness/scripts/sync_adapters.py            # write
    python3 harness/scripts/sync_adapters.py --check    # report drift, exit 1 if any
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _common import load_project, meta_str, parse_front_matter, repo_root

RULES_START = "<!-- harness:rules:start -->"
RULES_END = "<!-- harness:rules:end -->"
GENERATED_NOTE = "Generated from harness/{source} by harness/scripts/sync_adapters.py. Edit the source, not this file."

# Canonical access levels mapped to Claude Code tool lists. The guard hook
# enforces the write limits; the tool list keeps the agent's options narrow.
CLAUDE_TOOLS = {
    "read-only": "Read, Grep, Glob, Bash",
    "write-tests-only": "Read, Grep, Glob, Bash, Write, Edit",
}


def _toml_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _toml_multiline(value: str) -> str:
    # Literal multi-line strings take the text as is; only ''' must not appear.
    if "'''" in value:
        return '"""\n' + value.replace("\\", "\\\\").replace('"""', '\\"\\"\\"') + '\n"""'
    return "'''\n" + value + "\n'''"


def expected_files(root: Path) -> dict[Path, str]:
    """Every generated file and its expected content."""
    project = load_project(root)
    files: dict[Path, str] = {}
    agents_dir = root / "harness" / "agents"
    for source in sorted(agents_dir.glob("*.md")):
        meta, body = parse_front_matter(source.read_text(encoding="utf-8"))
        name = meta_str(meta, "name") or source.stem
        description = meta_str(meta, "description")
        access = meta_str(meta, "access")
        note = GENERATED_NOTE.format(source=f"agents/{source.name}")
        if project.agent == "claude":
            tools = CLAUDE_TOOLS.get(access, CLAUDE_TOOLS["read-only"])
            front = f"---\nname: {name}\ndescription: {description}\ntools: {tools}\n---\n"
            files[root / ".claude" / "agents" / f"{name}.md"] = f"{front}\n<!-- {note} -->\n{body.rstrip()}\n"
        if project.agent == "codex":
            files[root / ".codex" / "agents" / f"{name}.toml"] = (
                f"# {note}\n"
                f"name = {_toml_string(name)}\n"
                f"description = {_toml_string(description)}\n"
                f"developer_instructions = {_toml_multiline(body.strip())}\n"
            )
    skills_dir = root / "harness" / "skills"
    targets = []
    if project.agent == "claude":
        targets.append(root / ".claude" / "skills")
    if project.agent == "codex":
        targets.append(root / ".agents" / "skills")
    for source in sorted(skills_dir.rglob("*")):
        if not source.is_file():
            continue
        relative = source.relative_to(skills_dir)
        content = source.read_text(encoding="utf-8")
        for target in targets:
            files[target / relative] = content
    return files


def rules_table(root: Path) -> str:
    rows = ["| File | Applies to |", "| --- | --- |"]
    for path in sorted((root / "harness" / "rules").glob("*.md")):
        meta, _ = parse_front_matter(path.read_text(encoding="utf-8"))
        applies = meta.get("applies_to", [])
        patterns = ", ".join(f"`{p}`" for p in applies) if isinstance(applies, list) else ""
        rows.append(f"| [harness/rules/{path.name}](harness/rules/{path.name}) | {patterns} |")
    return "\n".join(rows)


def expected_rules_file(root: Path) -> str | None:
    """The rules file with an up-to-date scoped-rules table, or None if it has no table."""
    path = root / load_project(root).rules_file
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    start, end = text.find(RULES_START), text.find(RULES_END)
    if start == -1 or end == -1 or end < start:
        return None
    return text[: start + len(RULES_START)] + "\n" + rules_table(root) + "\n" + text[end:]


def generated_dirs(root: Path) -> list[Path]:
    return [
        root / ".claude" / "agents",
        root / ".claude" / "skills",
        root / ".codex" / "agents",
        root / ".agents" / "skills",
    ]


def check(root: Path) -> list[str]:
    """Differences between the generated copies and their sources."""
    problems: list[str] = []
    expected = expected_files(root)
    for path, content in expected.items():
        if not path.is_file():
            problems.append(f"{path.relative_to(root)} is missing")
        elif path.read_text(encoding="utf-8") != content:
            problems.append(f"{path.relative_to(root)} differs from its source")
    for directory in generated_dirs(root):
        if directory.is_dir():
            for path in directory.rglob("*"):
                if path.is_file() and path not in expected:
                    problems.append(f"{path.relative_to(root)} has no source in harness/")
    rules_file = load_project(root).rules_file
    rules_text = expected_rules_file(root)
    if rules_text is not None and (root / rules_file).read_text(encoding="utf-8") != rules_text:
        problems.append(f"{rules_file} scoped-rules table is out of date")
    return problems


def write(root: Path) -> list[str]:
    written: list[str] = []
    expected = expected_files(root)
    for directory in generated_dirs(root):
        if directory.is_dir():
            for path in sorted(directory.rglob("*"), reverse=True):
                if path.is_file() and path not in expected:
                    path.unlink()
                    written.append(f"removed {path.relative_to(root)}")
    for path, content in expected.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            written.append(f"wrote {path.relative_to(root)}")
    rules_file = load_project(root).rules_file
    rules_text = expected_rules_file(root)
    if rules_text is not None and (root / rules_file).read_text(encoding="utf-8") != rules_text:
        (root / rules_file).write_text(rules_text, encoding="utf-8")
        written.append(f"updated {rules_file} scoped-rules table")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate agent-tool copies of harness files")
    parser.add_argument("--check", action="store_true", help="report drift without writing")
    args = parser.parse_args(argv)
    root = repo_root()
    if args.check:
        problems = check(root)
        for problem in problems:
            print(f"DRIFT: {problem}")
        print(f"{'FAIL' if problems else 'PASS'}: adapter sync, {len(problems)} differences")
        return 1 if problems else 0
    for line in write(root) or ["already in sync"]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
