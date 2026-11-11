"""Gate: every acceptance criterion in an approved spec is proved by a tagged test.

A test is tagged by a line in a test file that either applies a test marker
(``@pytest.mark.ac("FEAT-012-AC03")``) or is a comment of the form
``# ac: FEAT-012-AC03``, ``// ac: ...`` or ``-- ac: ...``. Test folders come
from test_dirs in harness/project.toml. A tag naming an AC that no spec defines
also fails the gate, since it is usually a typo.

Usage:
    python3 harness/scripts/check_ac_coverage.py                     # all approved specs
    python3 harness/scripts/check_ac_coverage.py --spec FEAT-012 FEAT-013
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from _common import AC_ID_RE, find_spec, load_project, load_specs, repo_root

# A line that applies an 'ac' test marker, in any framework that spells it mark.ac(...).
MARKER_RE = re.compile(r"mark\.ac\s*\(")
# A comment line: "# ac: FEAT-012-AC01, FEAT-012-AC02" (also // and --).
COMMENT_TAG_RE = re.compile(r"^\s*(?:#|//|--)\s*ac\s*:", re.I)
# Text files worth scanning; binary and generated files are skipped.
SKIP_SUFFIXES = {".pyc", ".png", ".jpg", ".gif", ".zip", ".gz", ".parquet", ".db"}


def tagged_acs(root: Path, test_dirs: list[str]) -> dict[str, list[str]]:
    """Map each AC ID tagged in the test folders to the files that tag it."""
    found: dict[str, list[str]] = {}
    for test_dir in test_dirs:
        base = root / test_dir
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix in SKIP_SUFFIXES or "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for line in text.splitlines():
                if MARKER_RE.search(line) or COMMENT_TAG_RE.match(line):
                    for ac_id in AC_ID_RE.findall(line):
                        found.setdefault(ac_id, []).append(path.relative_to(root).as_posix())
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--spec", nargs="+", metavar="FEAT-ID", help="feature IDs to check")
    args = parser.parse_args(argv)

    root = repo_root()
    project = load_project(root)
    all_specs = load_specs(root)
    defined = {ac for spec in all_specs for ac in spec.acceptance_criteria()}
    tags = tagged_acs(root, project.test_dirs)
    problems: list[str] = []

    if args.spec:
        to_check = []
        for feature_id in args.spec:
            spec = find_spec(root, feature_id)
            if spec is None:
                problems.append(f"no spec found for {feature_id}")
                continue
            if spec.status != "Approved":
                # R-CORE-001: no T1/T2 code without an approved spec.
                problems.append(f"{spec.feature_id} has status '{spec.status}'; code needs an Approved spec")
            to_check.append(spec)
    else:
        to_check = [spec for spec in all_specs if spec.status == "Approved"]

    for spec in to_check:
        criteria = spec.acceptance_criteria()
        if not criteria:
            problems.append(f"{spec.feature_id} defines no acceptance criteria")
            continue
        for ac_id in sorted(criteria - tags.keys()):
            problems.append(f"{ac_id} has no test tagged with its ID")

    for ac_id in sorted(tags.keys() - defined):
        problems.append(f"{ac_id} is tagged in {', '.join(sorted(set(tags[ac_id])))} but no spec defines it")

    checked = ", ".join(spec.feature_id for spec in to_check) or "no approved specs"
    if problems:
        print(f"FAIL: acceptance-criteria coverage ({checked})")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"PASS: acceptance-criteria coverage ({checked})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
