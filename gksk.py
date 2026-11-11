#!/usr/bin/env python3
"""GK Spec Kit installer: add the delivery harness to a repository.

    python3 gksk.py init <target> --agent claude               new project, Claude Code
    python3 gksk.py init <target> --agent codex                new project, Codex CLI
    python3 gksk.py init <target> --agent claude --brownfield  existing codebase; nothing is overwritten

Each project is set up for exactly one agent tool. The harness is stack-neutral. Stack profiles and CI are added later, inside the
project, once those decisions are made (see docs/user-guide.md).
Requires Python 3.11 or later and nothing else.
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):  # noqa: UP036 - checked before modules that need 3.11 load
    raise SystemExit("GK Spec Kit needs Python 3.11 or later")

import argparse
import re
import subprocess  # nosec B404 - runs git and the harness's own scripts
from datetime import date
from pathlib import Path

HARNESS_VERSION = "0.4.0"
KIT = Path(__file__).resolve().parent
TEMPLATE = KIT / "template"
AGENT_TOOLS = ("claude", "codex")
# Template paths installed only for the matching agent tool. (.agents/ for Codex
# is generated inside the project by sync_adapters.py, so it is not listed.)
AGENT_PATHS = {"claude": (".claude/",), "codex": (".codex/",)}
# Each tool's configuration folders, as named in the installed docs.
AGENT_DIRS = {"claude": "`.claude/`", "codex": "`.codex/`, `.agents/`"}
# The file each tool reads its rules from. Claude Code reads CLAUDE.md and Codex
# reads AGENTS.md; both are rendered from the one source, template/AGENTS.md, so
# the rules are written once. Keep in step with RULES_FILES in _common.py.
RULES_FILES = {"claude": "CLAUDE.md", "codex": "AGENTS.md"}
RULES_SOURCE = "AGENTS.md"
# Blocks kept only for one agent tool, in markdown or in '#' comment files
# (TOML, YAML, Codex rules):
#   <!-- agent:claude -->              # agent:codex
#   text for Claude Code installs      lines for Codex installs
#   <!-- /agent -->                    # /agent
# Markers sit on their own lines (indentation allowed) and are removed with the
# block, so the installed file reads as if it were written for that tool alone.
# Blocks cannot nest; none of the template needs that.
AGENT_BLOCK_RE = re.compile(
    r"^[ \t]*(?:<!-- agent:(\w+) -->|# agent:(\w+))[ \t]*\n(.*?)^[ \t]*(?:<!-- /agent -->|# /agent)[ \t]*\n",
    re.M | re.S,
)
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


def wanted(rel: str, agent: str) -> bool:
    """True when a template path belongs in an install for this agent tool."""
    for other, prefixes in AGENT_PATHS.items():
        if other != agent and any(rel.startswith(p) for p in prefixes):
            return False
    return True


def destination_of(rel: str, agent: str) -> str:
    """Installed path for a template path: the rules source takes the tool's file name."""
    return RULES_FILES[agent] if rel == RULES_SOURCE else rel


def select_agent_blocks(text: str, agent: str) -> str:
    """Keep the agent blocks for this tool (without their markers) and drop the rest."""
    return AGENT_BLOCK_RE.sub(lambda m: m.group(3) if agent in (m.group(1), m.group(2)) else "", text)


def render(content: bytes, rel: str, values: dict[str, str], agent: str) -> bytes:
    if Path(rel).suffix not in TEXT_SUFFIXES:
        return content
    text = content.decode("utf-8")
    text = select_agent_blocks(text, agent)
    for key, value in values.items():
        text = text.replace(key, value)
    return text.encode("utf-8")


def install(
    target: Path, values: dict[str, str], agent: str
) -> tuple[list[str], list[str]]:
    written: list[str] = []
    merges: list[str] = []
    for path in sorted(TEMPLATE.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(TEMPLATE).as_posix()
        if not wanted(rel, agent):
            continue
        content = render(path.read_bytes(), rel, values, agent)
        installed = destination_of(rel, agent)
        destination = target / installed
        if destination.exists():
            if destination.read_bytes() != content:
                destination.with_name(destination.name + ".new").write_bytes(content)
                merges.append(installed)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        written.append(installed)
    return written, merges


def run(target: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=target, capture_output=True, text=True, check=False
    )  # nosec B603


def init(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    agent: str = args.agent
    rules_file = RULES_FILES[agent]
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
        "__agent__": agent,
        "__rules_file__": rules_file,
        "__agent_dirs__": AGENT_DIRS[agent],
        "__mode__": "brownfield" if args.brownfield else "greenfield",
        "__python__": args.python_cmd,
        "__date__": date.today().isoformat(),
    }
    written, merges = install(target, values, agent)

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
        f"Installed the delivery harness {HARNESS_VERSION} into {target} ({mode}; agent tool: {agent})"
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
        f"Set rule owners in {rules_file} and harness/rules/ (they read 'maintainers').",
        "Review docs/adr/ADR-0001-govern-ai-assisted-delivery.md and set its status.",
    ]
    if agent == "codex":
        steps.append(
            "Codex: start it from the repository root, trust the project, and trust the hooks with /hooks."
        )
    else:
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
    # Required, with no default: the harness is written for one tool, so the
    # choice is made deliberately rather than inherited from a default.
    init_parser.add_argument(
        "--agent",
        required=True,
        choices=AGENT_TOOLS,
        help="the agent tool this project uses: claude (Claude Code) or codex (Codex CLI)",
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
