#!/usr/bin/env python3
"""Validate ``references/*.md`` links from skills.

Python counterpart of the framework's ``validate-reference-links.js`` (registered
as the named gate ``skill-reference-links`` in ``scripts/check`` and
``lint.yml`` since DB-C8).

Rule (framework semantics, ported from the JS source): every
``references/*.md`` link in a skill's ``SKILL.md`` and in the markdown files
directly inside that skill's ``references/`` directory must resolve to an
existing file inside that skill's own directory -- a per-skill install copies
only the skill directory, so a link that escapes it (``../../references/``)
is left behind. A ``#fragment`` must match a heading in the target file,
slugged the way GitHub renders anchors (lowercased, punctuation dropped,
spaces to hyphens, ``-1``/``-2`` for repeated headings). A path that reaches
the skill's ``references/shared/`` copy under any other spelling
(``./references/shared/``, a bare ``shared/`` from a reference file) fails
too: the sync script does not count that spelling, so it would neither write
nor keep the copy. Fenced code blocks are exempt (an example is not a link),
following CommonMark fence rules. Scope is deliberately narrow: paths that
are not ``references/*.md`` links (``tasks/todo.md``, ``PERF.md``) are not
this checker's business.

Layout adaptation for this tree (declared deviation from the JS original):

- The skills root defaults to ``skills/agent-skills/`` (this tree nests the
  vendored skills one level deeper than the framework's ``skills/``), and
  the repo root -- against which the shared-checklist source
  ``references/<file>.md`` is probed -- defaults to the tree root (two levels
  above this script). Both are overridable with ``--skills-dir``/``--root``.
  A skill-local copy colocated at ``references/<file>.md`` (no ``shared/``
  segment) resolves by the same inside-the-skill rule and passes.
- The closing hint does not tell the reader to run the framework's
  ``sync-shared-references.js``: no such script lives in this tree yet.

Modes: default is check (exit 1 when any violation is found); ``--report``
prints the same report and always exits 0 (the shadow mode other work
consumes to lock a measured baseline). ``--json <path>`` additionally writes
the machine-readable report (counts by kind + one row per violation).

    python scripts/ci/check_reference_links.py              # exit 1 on violations
    python scripts/ci/check_reference_links.py --report     # shadow: always exit 0
    python scripts/ci/check_reference_links.py --report --json report.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SKILLS_DIR = ROOT / "skills" / "agent-skills"

MISSING = "missing"
OUTSIDE = "outside"
ANCHOR = "anchor"
SPELLING = "spelling"
_KINDS = (MISSING, OUTSIDE, ANCHOR, SPELLING)

# Matches a link to a references/ markdown file, with any number of leading
# `../` segments and an optional `shared/`. Anchored on a non-path character
# so `myreferences/x.md` does not match. JS captures the fragment as
# [\p{L}\p{N}_-]+; Python's \w (unicode) is the closest stdlib equivalent.
REFERENCE_LINK_RE = re.compile(
    r"(?<![A-Za-z0-9._/-])((?:\.\./)*references/(?:shared/)?[A-Za-z0-9._-]+\.md)(?:#([\w-]+))?"
)
# Matches any relative path to a markdown file in a directory named shared/.
SHARED_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9._/-])(?:[A-Za-z0-9._-]+/+)*shared/+([A-Za-z0-9._-]+\.md)"
)

_HEADING_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_FENCE_CLOSE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*$")
_FENCE_OPEN_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
_LIST_ITEM_RE = re.compile(r"^([ \t]*)([-*+]|\d{1,9}[.)])([ \t]+|$)")
_LEADING_WS_RE = re.compile(r"^[ \t]*")
# Code spans keep their text; links/images keep their text; inline HTML drops.
_INLINE_RE = re.compile(r"(`+)([\s\S]*?)\1|!?\[([^\]]*)\]\([^)]*\)|<[^>]+>")


@dataclass(frozen=True)
class Violation:
    file: Path
    line: int
    kind: str
    link: str
    target: Path
    anchor: str | None = None
    spelling: str | None = None
    source: str | None = None


@dataclass
class Report:
    root: Path
    skills_dir: Path
    skills_checked: int = 0
    files_checked: int = 0
    results: list[tuple[Path, list[Violation]]] = field(default_factory=list)

    @property
    def violations(self) -> list[Violation]:
        return [v for _file, found in self.results for v in found]

    def by_kind(self) -> dict[str, int]:
        counts = {kind: 0 for kind in _KINDS}
        for violation in self.violations:
            counts[violation.kind] += 1
        return counts


def slugify(heading: str) -> str:
    """GitHub's heading anchor: rendered text, lowercased, letters/numbers/
    marks/underscore/hyphen/space kept, everything else dropped, spaces
    turned to hyphens. Markup inside a code span stays as written."""

    def _repl(match: re.Match[str]) -> str:
        if match.group(1):
            return match.group(2)
        if match.group(3) is not None:
            return match.group(3)
        return ""

    text = _INLINE_RE.sub(_repl, heading).lower()
    kept = "".join(
        ch for ch in text if ch in "_- " or unicodedata.category(ch)[0] in "LMN"
    )
    return kept.replace(" ", "-")


def _column_after(ws: str, start: int = 0) -> int:
    col = start
    for ch in ws:
        col = col + 4 - (col % 4) if ch == "\t" else col + 1
    return col


def _indent_of(line: str) -> int:
    return _column_after(_LEADING_WS_RE.match(line).group(0))


def strip_fenced_code_blocks(content: str) -> list[str]:
    """Blank out fenced code blocks line by line (CommonMark rules, ported
    from the framework linter): tilde fences, fences indented up to three
    spaces or to a list item's content column, closers at least as long as
    the opener. Stripped lines become empty so line numbers are preserved."""
    out: list[str] = []
    open_fence: tuple[str, int, int] | None = None  # (marker, length, container column)
    items: list[int] = []  # content columns of open list items, innermost last
    previous_blank = False

    def list_indent() -> int:
        return items[-1] if items else 0

    for line in content.splitlines():
        if open_fence is not None:
            close = _FENCE_CLOSE_RE.match(line)
            if (
                close
                and close.group(1)[0] == open_fence[0]
                and len(close.group(1)) >= open_fence[1]
                and _indent_of(line) <= open_fence[2] + 3
            ):
                open_fence = None
            out.append("")
            continue

        indent = _indent_of(line)
        blank = line.strip() == ""
        if not blank:
            item = _LIST_ITEM_RE.match(line)
            if item and indent <= list_indent() + 3:
                while items and list_indent() > indent:
                    items.pop()
                marker_end = indent + len(item.group(2))
                padding = _column_after(item.group(3), marker_end) - marker_end
                rest = line[item.end() :].strip()
                items.append(
                    marker_end + (padding if 1 <= padding <= 4 and rest else 1)
                )
            elif indent == 0:
                items.clear()
            elif previous_blank:
                while items and list_indent() > indent:
                    items.pop()
        previous_blank = blank

        start = _FENCE_OPEN_RE.match(line)
        # A backtick fence's info string may not contain backticks, so a line
        # like ```js``` is inline code, not an opener.
        if (
            start
            and indent <= list_indent() + 3
            and not (start.group(2)[0] == "`" and "`" in start.group(3))
        ):
            open_fence = (start.group(2)[0], len(start.group(2)), list_indent())
            out.append("")
            continue
        out.append(line)
    return out


def heading_anchors(file: Path) -> set[str]:
    """The anchors a file's ATX headings produce, outside fenced blocks.
    A repeated slug gets ``-1``, ``-2``, ... as on GitHub."""
    try:
        lines = strip_fenced_code_blocks(
            Path(file).read_text(encoding="utf-8-sig", errors="replace")
        )
    except OSError:
        return set()
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for line in lines:
        match = _HEADING_RE.match(line)
        if not match:
            continue
        slug = slugify(match.group(1))
        count = seen.get(slug, 0)
        anchor = slug if count == 0 else f"{slug}-{count}"
        while anchor in anchors:
            count += 1
            anchor = f"{slug}-{count}"
        anchors.add(anchor)
        seen[slug] = count + 1
    return anchors


def _resolve(base_dir: Path, link: str) -> Path:
    return (base_dir / link).resolve()


def find_violations(file: Path, skill_dir: Path, root: Path) -> list[Violation]:
    """Violations in one source file (a SKILL.md or a references/*.md file),
    with each link resolved from the directory of the file containing it."""
    file = Path(file).resolve()
    skill_dir = Path(skill_dir).resolve()
    root = Path(root).resolve()
    base_dir = file.parent
    shared_dir = skill_dir / "references" / "shared"
    shared_prefix = (
        "references/shared/" if base_dir == skill_dir else "../references/shared/"
    )
    try:
        lines = strip_fenced_code_blocks(
            file.read_text(encoding="utf-8-sig", errors="replace")
        )
    except OSError:
        return []

    violations: list[Violation] = []
    for lineno, line in enumerate(lines, 1):
        for match in REFERENCE_LINK_RE.finditer(line):
            link, anchor = match.group(1), match.group(2)
            target = _resolve(base_dir, link)
            if not target.exists():
                violations.append(Violation(file, lineno, MISSING, link, target))
            elif not target.is_relative_to(skill_dir):
                violations.append(Violation(file, lineno, OUTSIDE, link, target))
            elif anchor and anchor not in heading_anchors(target):
                violations.append(
                    Violation(file, lineno, ANCHOR, link, target, anchor=anchor)
                )

        for match in SHARED_PATH_RE.finditer(line):
            link, name = match.group(0), match.group(1)
            target = _resolve(base_dir, link)
            spelling = shared_prefix + name
            if target.parent != shared_dir or link == spelling:
                continue
            missing_source = not (root / "references" / name).exists()
            # A bare `shared/x.md` may be a path in the user's own project.
            if "references/" not in link and missing_source:
                continue
            violations.append(
                Violation(
                    file,
                    lineno,
                    SPELLING,
                    link,
                    target,
                    spelling=spelling,
                    source=f"references/{name}" if missing_source else None,
                )
            )
    return violations


def skill_reference_files(skill_dir: Path) -> list[Path]:
    """The markdown files directly inside a skill's own references/ directory."""
    refs_dir = Path(skill_dir) / "references"
    if not refs_dir.is_dir():
        return []
    return sorted(
        (p for p in refs_dir.iterdir() if p.is_file() and p.name.endswith(".md")),
        key=lambda p: p.name,
    )


def collect_violations(root: Path, skills_dir: Path) -> Report:
    report = Report(root=Path(root).resolve(), skills_dir=Path(skills_dir).resolve())
    if not report.skills_dir.is_dir():
        return report
    for entry in sorted(report.skills_dir.iterdir(), key=lambda p: p.name):
        skill_file = entry / "SKILL.md"
        if not entry.is_dir() or not skill_file.is_file():
            continue
        report.skills_checked += 1
        for source in [skill_file, *skill_reference_files(entry)]:
            report.files_checked += 1
            report.results.append(
                (source.resolve(), find_violations(source, entry, root))
            )
    return report


def _posix_rel(path: Path, root: Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _violation_message(violation: Violation, root: Path) -> str:
    target = _posix_rel(violation.target, root)
    if violation.kind == ANCHOR:
        return (
            f"L{violation.line}: {violation.link}#{violation.anchor} — no heading in "
            f"{target} produces #{violation.anchor}"
        )
    if violation.kind == SPELLING:
        suffix = (
            f"; {violation.source} does not exist either" if violation.source else ""
        )
        return (
            f"L{violation.line}: {violation.link} — the sync script does not see this "
            f"spelling, write `{violation.spelling}`{suffix}"
        )
    if violation.kind == OUTSIDE:
        return (
            f"L{violation.line}: {violation.link} — resolves to {target}, outside the "
            "skill, which a per-skill install leaves behind"
        )
    return f"L{violation.line}: {violation.link} — resolves to {target}, which does not exist"


def print_report(report: Report) -> None:
    print("Checking references/ links in skills...\n")
    anchor_errors = 0
    for source, violations in report.results:
        label = _posix_rel(source, report.root)
        if not violations:
            print(f"  ✓  {label}")
            continue
        print(f"  ✗  {label}")
        for violation in violations:
            if violation.kind == ANCHOR:
                anchor_errors += 1
            print(f"       {_violation_message(violation, report.root)}")

    total = len(report.violations)
    status = "FAILED" if total else "PASSED"
    print(f"\n{report.skills_checked} skills checked — {total} error(s) — {status}")
    if total > anchor_errors:
        print(
            "\nLinks to references/ are resolved from the directory of the file that contains them,"
        )
        print(
            "and a per-skill install copies only the skill directory. Link a shared checklist as"
        )
        print(
            "`references/shared/<file>.md` from SKILL.md and "
            "`../references/shared/<file>.md` from a file in references/."
        )
        print(
            "A colocated copy at `references/<file>.md` inside the skill also resolves from SKILL.md."
        )
    if anchor_errors:
        print(
            "\nAnchors are matched against GitHub's heading slugs: the heading text lowercased,"
        )
        print(
            "punctuation dropped, spaces turned to hyphens, and -1, -2, ... for repeated headings."
        )


def report_to_dict(report: Report) -> dict:
    return {
        "root": report.root.as_posix(),
        "skills_dir": report.skills_dir.as_posix(),
        "skills_checked": report.skills_checked,
        "files_checked": report.files_checked,
        "total_violations": len(report.violations),
        "by_kind": report.by_kind(),
        "violations": [
            {
                "file": _posix_rel(v.file, report.root),
                "line": v.line,
                "kind": v.kind,
                "link": v.link,
                "target": _posix_rel(v.target, report.root),
                "anchor": v.anchor,
                "spelling": v.spelling,
                "source": v.source,
            }
            for v in report.violations
        ],
    }


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(
        description="Validate references/*.md links (and #anchors) from skills."
    )
    ap.add_argument(
        "--report",
        action="store_true",
        help="shadow mode: print the report and always exit 0",
    )
    ap.add_argument(
        "--json",
        metavar="PATH",
        help="also write the machine-readable report to PATH",
    )
    ap.add_argument(
        "--skills-dir",
        default=str(DEFAULT_SKILLS_DIR),
        help="directory holding the skill directories (default: skills/agent-skills)",
    )
    ap.add_argument(
        "--root",
        default=str(ROOT),
        help="repo root for the shared references/ source probe and display paths",
    )
    args = ap.parse_args(argv)

    root = Path(args.root)
    skills_dir = Path(args.skills_dir)
    if not skills_dir.is_dir():
        print("Checking references/ links in skills...\n")
        print(
            f"No skills directory at {_posix_rel(skills_dir, root)} — nothing to check."
        )
        report = Report(root=root.resolve(), skills_dir=skills_dir.resolve())
        if args.json:
            Path(args.json).write_text(
                json.dumps(report_to_dict(report), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        return 0

    report = collect_violations(root, skills_dir)
    print_report(report)
    if args.json:
        Path(args.json).write_text(
            json.dumps(report_to_dict(report), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    if args.report:
        return 0
    return 1 if report.violations else 0


if __name__ == "__main__":
    sys.exit(main())
