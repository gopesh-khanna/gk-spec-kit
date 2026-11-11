#!/usr/bin/env python3
"""GK Spec Kit installer: add the delivery harness to a repository.

    python3 gksk.py init <target>                 new project (empty folder or new repository)
    python3 gksk.py init <target> --brownfield    existing codebase; nothing is overwritten
    python3 gksk.py init <target> --agents codex  install for one agent tool only

The harness is stack-neutral. Stack profiles and CI are added later, inside the
project, once those decisions are made (see docs/user-guide.md).
Requires Python 3.11 or later and nothing else.
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):  # noqa: UP036 - checked before modules that need 3.11 load
    raise SystemExit("GK Spec Kit needs Python 3.11 or later")

import argparse
import subprocess  # nosec B404 - runs git and the harness's own scripts
from datetime import date
from pathlib import Path

HARNESS_VERSION = "0.3.0"
KIT = Path(__file__).resolve().parent
TEMPLATE = KIT / "template"
AGENT_TOOLS = ("claude", "codex")
# Paths installed only for the matching agent tool.
AGENT_PATHS = {"claude": ("CLAUDE.md", ".claude/"), "codex": (".codex/",)}
# Files that may already exist in a new repository without making it brownfield.
NEW_REPO_FILES = {
    ".git",
    ".gitignore",
    ".gitattributes",
    "README.md",
    "README",
    "LICENSE",
    "LICENSE.md",
    ".DS_Store",
}
TEXT_SUFFIXES = {
    ".md",
    ".py",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".rules",
    ".txt",
    ".ini",
    "",
}


def parse_agents(value: str) -> list[str]:
    agents = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [item for item in agents if item not in AGENT_TOOLS]
    if unknown or not agents:
        raise SystemExit(f"--agents takes one or both of: {', '.join(AGENT_TOOLS)}")
    return list(dict.fromkeys(agents))


def wanted(rel: str, agents: list[str]) -> bool:
    for agent, prefixes in AGENT_PATHS.items():
        if agent not in agents and any(rel == p or rel.startswith(p) for p in prefixes):
            return False
    return True


def render(content: bytes, rel: str, values: dict[str, str]) -> bytes:
    if Path(rel).suffix not in TEXT_SUFFIXES:
        return content
    text = content.decode("utf-8")
    for key, value in values.items():
        text = text.replace(key, value)
    return text.encode("utf-8")


def install(
    target: Path, values: dict[str, str], agents: list[str]
) -> tuple[list[str], list[str]]:
    written: list[str] = []
    merges: list[str] = []
    for path in sorted(TEMPLATE.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(TEMPLATE).as_posix()
        if not wanted(rel, agents):
            continue
        content = render(path.read_bytes(), rel, values)
        destination = target / rel
        if destination.exists():
            if destination.read_bytes() != content:
                destination.with_name(destination.name + ".new").write_bytes(content)
                merges.append(rel)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        written.append(rel)
    return written, merges


def run(target: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=target, capture_output=True, text=True, check=False
    )  # nosec B603


def init(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    agents = parse_agents(args.agents)
    if target == KIT or KIT in target.parents:
        raise SystemExit("Install into a project folder outside the kit.")
    existing = (
        {p.name for p in target.iterdir()} - NEW_REPO_FILES
        if target.is_dir()
        else set()
    )
    if existing and not args.brownfield:
        raise SystemExit(
            f"{target} already contains {', '.join(sorted(existing)[:5])}. "
            "For an existing codebase, run again with --brownfield."
        )
    if (target / "harness" / "project.toml").exists():
        raise SystemExit(f"{target} already has the harness (harness/project.toml).")

    target.mkdir(parents=True, exist_ok=True)
    values = {
        "__project_name__": args.name or target.name,
        "__harness_version__": HARNESS_VERSION,
        "__agents__": "[" + ", ".join(f'"{a}"' for a in agents) + "]",
        "__mode__": "brownfield" if args.brownfield else "greenfield",
        "__python__": args.python_cmd,
        "__date__": date.today().isoformat(),
    }
    written, merges = install(target, values, agents)

    sync = run(target, sys.executable, "harness/scripts/sync_adapters.py")
    if sync.returncode != 0:
        print(sync.stdout + sync.stderr)
        return 1
    notes: list[str] = []
    if not (target / ".git").exists():
        run(target, "git", "init", "-q", "-b", "main")
        notes.append("initialised a git repository on branch main")

    mode = "brownfield" if args.brownfield else "greenfield"
    print(
        f"Installed the delivery harness {HARNESS_VERSION} into {target} ({mode}; agent tools: {', '.join(agents)})"
    )
    print(f"  {len(written)} files written" + "".join(f"; {note}" for note in notes))
    if merges:
        print(
            "\nThese files already existed. The harness version is beside each as <file>.new; merge by hand:"
        )
        for rel in merges:
            print(f"  - {rel}")

    steps = []
    if merges:
        steps.append(
            "Merge each <file>.new into the existing file, then delete the .new copy."
        )
    steps += [
        "Install gitleaks and pre-commit, then run: pre-commit install",
        "Set rule owners in AGENTS.md and harness/rules/ (they read 'maintainers').",
        "Review docs/adr/ADR-0001-govern-ai-assisted-delivery.md and set its status.",
    ]
    if "codex" in agents:
        steps.append(
            "Codex: start it from the repository root, trust the project, and trust the hooks with /hooks."
        )
    if "claude" in agents:
        steps.append("Claude Code: approve the project hooks when it asks.")
    if args.brownfield:
        steps += [
            "Add the stack profile for the existing code: python3 harness/scripts/add.py profile --list",
            "Install the profile's tools, then record the baseline: python3 harness/scripts/run_gates.py --baseline",
            'Record the existing architecture as Accepted ADRs: python3 harness/scripts/new.py adr "..."',
        ]
    else:
        steps += [
            "Ask the agent to specify the first feature; choose the stack in an ADR during its plan.",
            "When the stack ADR is accepted: python3 harness/scripts/add.py profile <name>",
        ]
    steps.append(
        "Before the first merge, add a CI pipeline from harness/ci/ (R-CORE-014)."
    )
    print("\nNext steps:")
    for number, step in enumerate(steps, start=1):
        print(f"  {number}. {step}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gksk", description="GK Spec Kit installer")
    parser.add_argument(
        "--version", action="version", version=f"GK Spec Kit {HARNESS_VERSION}"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    init_parser = sub.add_parser("init", help="install the harness into a repository")
    init_parser.add_argument("target", help="project folder; created if missing")
    init_parser.add_argument(
        "--brownfield",
        action="store_true",
        help="existing codebase: gate changed files only",
    )
    init_parser.add_argument(
        "--agents", default="claude,codex", help="claude, codex or both (default: both)"
    )
    init_parser.add_argument("--name", help="project name (default: folder name)")
    init_parser.add_argument(
        "--python-cmd",
        default="python3",
        help="interpreter command for hooks (default: python3)",
    )
    args = parser.parse_args(argv)
    return init(args)


if __name__ == "__main__":
    sys.exit(main())
