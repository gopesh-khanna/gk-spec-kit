"""Add a stack profile to this repository (run by the human; R-CORE-006, R-CORE-015).

A profile adds the rules, gates, pre-commit hooks, tool configuration and
dependency allowlist entries for one technology. Choose the stack in an ADR
first; add the profile once the ADR is accepted.

Usage:
    python3 harness/scripts/add.py profile --list
    python3 harness/scripts/add.py profile python

Existing files are never overwritten: a different existing file gets the
profile's version beside it as <file>.new for a manual merge.
"""

from __future__ import annotations

import argparse
import re
import subprocess  # nosec B404 - runs the harness's own sync script
import sys
import tomllib
from pathlib import Path

from _common import load_project, repo_root

PROFILES = Path("harness/profiles")
CORE_HOOK_MARKER = "id: harness-lint"


def profile_meta(root: Path, name: str) -> dict[str, object]:
    path = root / PROFILES / name / "profile.toml"
    if not path.is_file():
        available = ", ".join(sorted(p.name for p in (root / PROFILES).iterdir() if p.is_dir()))
        raise SystemExit(f"No profile '{name}'. Available: {available}")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _strings(value: object) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def copy_files(root: Path, name: str, report: list[str]) -> None:
    source = root / PROFILES / name / "files"
    for path in sorted(source.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(source)
        target = root / rel
        content = path.read_bytes()
        if target.exists():
            if target.read_bytes() != content:
                target.with_name(target.name + ".new").write_bytes(content)
                report.append(f"merge by hand: {rel} (profile version written to {rel}.new)")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        report.append(f"added {rel}")


def append_gates(root: Path, name: str, report: list[str]) -> None:
    gates_path = root / "harness" / "gates.toml"
    fragment = (root / PROFILES / name / "gates.toml").read_text(encoding="utf-8")
    existing = tomllib.loads(gates_path.read_text(encoding="utf-8")).get("gate", {})
    new_ids = tomllib.loads(fragment).get("gate", {}).keys()
    if set(new_ids) <= set(existing):
        return
    gates_path.write_text(gates_path.read_text(encoding="utf-8").rstrip("\n") + "\n" + fragment, encoding="utf-8")
    report.append(f"gates added: {', '.join(new_ids)}")


def append_hooks(root: Path, name: str, report: list[str]) -> None:
    config = root / ".pre-commit-config.yaml"
    fragment_path = root / PROFILES / name / "pre-commit.yaml"
    fragment = fragment_path.read_text(encoding="utf-8")
    first_id = re.search(r"id: (\S+)", fragment)
    text = config.read_text(encoding="utf-8") if config.is_file() else ""
    if first_id and f"id: {first_id.group(1)}" in text:
        return
    if CORE_HOOK_MARKER in text:
        config.write_text(text.rstrip("\n") + "\n" + fragment, encoding="utf-8")
        report.append("pre-commit hooks added")
    else:
        report.append(f"merge by hand: add the hooks in {fragment_path.relative_to(root)} to .pre-commit-config.yaml")


def pyproject_dependencies(root: Path) -> list[str]:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return []
    sys.path.insert(0, str(root / "harness" / "scripts"))
    from check_dependencies import declared  # type: ignore[import-not-found,unused-ignore]

    names: list[str] = sorted(declared(tomllib.loads(pyproject.read_text(encoding="utf-8"))))
    return names


def extend_allowlist(root: Path, names: list[str], report: list[str]) -> None:
    path = root / "harness" / "dependency-allowlist.txt"
    if not names or not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    listed = {line.strip() for line in text.splitlines()}
    extra = [name for name in dict.fromkeys(names) if name not in listed]
    if extra:
        path.write_text(text.rstrip("\n") + "\n" + "".join(f"{name}\n" for name in extra), encoding="utf-8")
        report.append(f"allowlist: added {', '.join(extra)}")


def record_profile(root: Path, name: str) -> None:
    path = root / "harness" / "project.toml"
    text = path.read_text(encoding="utf-8")
    profiles = [*load_project(root).profiles, name]
    listed = "[" + ", ".join(f'"{p}"' for p in dict.fromkeys(profiles)) + "]"
    updated = re.sub(r"^profiles = \[[^\]]*\]", f"profiles = {listed}", text, count=1, flags=re.M)
    path.write_text(updated, encoding="utf-8")


def add_profile(root: Path, name: str, report: list[str], steps: list[str]) -> None:
    if name in load_project(root).profiles:
        report.append(f"{name}: already added")
        return
    meta = profile_meta(root, name)
    for required in _strings(meta.get("requires")):
        if required not in load_project(root).profiles:
            report.append(f"{name} needs {required}: adding it first")
            add_profile(root, required, report, steps)
    copy_files(root, name, report)
    append_gates(root, name, report)
    append_hooks(root, name, report)
    allow = _strings(meta.get("allowlist"))
    if meta.get("seed_allowlist_from_pyproject") is True and load_project(root).mode == "brownfield":
        allow += pyproject_dependencies(root)
    extend_allowlist(root, allow, report)
    record_profile(root, name)
    report.append(f"{name}: added")
    steps.extend(_strings(meta.get("next_steps")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add a stack profile")
    sub = parser.add_subparsers(dest="kind", required=True)
    profile = sub.add_parser("profile", help="add a stack profile")
    profile.add_argument("name", nargs="?")
    profile.add_argument("--list", action="store_true", help="list available profiles")
    args = parser.parse_args(argv)
    root = repo_root()

    if args.list or not args.name:
        installed = load_project(root).profiles
        for path in sorted(p for p in (root / PROFILES).iterdir() if p.is_dir()):
            meta = profile_meta(root, path.name)
            mark = " (added)" if path.name in installed else ""
            print(f"{path.name:12} {meta.get('description', '')}{mark}")
        return 0

    report: list[str] = []
    steps: list[str] = []
    add_profile(root, args.name, report, steps)
    sync = subprocess.run(  # nosec B603 - fixed harness script
        [sys.executable, str(root / "harness" / "scripts" / "sync_adapters.py")], capture_output=True, text=True
    )
    for line in report:
        print(line)
    if sync.returncode != 0:
        print(sync.stdout + sync.stderr)
        return 1
    if steps:
        print("\nNext steps:")
        for number, step in enumerate(dict.fromkeys(steps), start=1):
            print(f"  {number}. {step}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
