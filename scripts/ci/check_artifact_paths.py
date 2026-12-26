#!/usr/bin/env python3
"""Guard spec/plan/todo artifact paths against silent drift (C11 padanan).

Python padanan of the framework validator ``scripts/validate-artifact-paths.js``
(FW, read own; not executed): the ``/spec`` -> ``/plan`` -> ``/build`` pipeline
producers and consumers must agree on one canonical set of artifact paths, or
the pipeline breaks silently (FW header, ``validate-artifact-paths.js:5-22``).
Absent guarded files are skipped, not failed; the validator checks path
consistency, not presence (FW ``:42-43``).

Allowlist decision for D (``ARTIFACT_ALLOWLIST_D`` below): the FW set is
``SPEC.md``, ``docs/SPEC.md``, ``tasks/plan.md``, ``tasks/todo.md`` (FW
``:35-40``; ``DM6-scripts.md:59``). The narrowest set consistent with the D
evidence is the 3-entry subset without the ``docs/SPEC.md`` alternate:
``DM8-evals-plugin-gates.md:90`` names exactly ``SPEC.md``/``tasks/plan.md``/
``tasks/todo.md``, probe C1 found zero ``tasks/plan.md`` mentions in the D
docs tree (``DB-C1-build.md`` U08), and the only pipeline files present in D
(``skills/agent-skills/spec-driven-development/SKILL.md``,
``skills/agent-skills/planning-and-task-breakdown/SKILL.md``) reference only
those three. Rationale and residual risk are recorded in
``docs/comms/reports/DB-C11-build.md``; widening the convention means editing
this list and every guarded file in the same change (FW ``:15-17``).

PRES-1 presence copies of the three ``/build`` consumers enumerate
``docs/SPEC.md`` only as a fallback alongside canonical ``SPEC.md`` on the
same line (FW: the alternate accepted by ``/build``, ``:37``); that
enumeration is not a canonical claim and is not flagged. A sole
``docs/SPEC.md`` mention remains a violation in every file; the canonical
allowlist above is unchanged (3 entries). See ``DB-C11-build.md``.

Guarded files: the FW list (``:49-69``) with the two skill entries remapped
to their D locations under ``skills/agent-skills/`` (the FW ``skills/...``
paths do not exist in D). Command surfaces and FW docs are kept verbatim;
absent ones are skipped exactly as in FW.

    python3 scripts/ci/check_artifact_paths.py [--root DIR]

Exit codes: 0 = PASSED, 1 = FAILED (one or more drifted paths), 2 = CLI error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT = REPO_ROOT

# Canonical artifact paths for D: the only spec/plan/todo artifact paths the
# guarded pipeline files may reference. Comparison is exact and
# case-sensitive, as in FW (the regex is case-insensitive, the set is not).
ARTIFACT_ALLOWLIST_D = frozenset({
    'SPEC.md',        # spec, project root (produced by /spec, read by /build)
    'tasks/plan.md',  # plan (produced by /plan, read by /build)
    'tasks/todo.md',  # task list (produced by /plan)
})

# Consumer-accepted alternate (FW ``:37``: "accepted by /build"), NOT canonical
# in D. Flagged everywhere except a build-consumer line that also names the
# canonical ``SPEC.md`` (fallback enumeration, PRES-1 trio adjudication).
CONSUMER_ACCEPTED_ALTERNATE = 'docs/SPEC.md'
_BUILD_CONSUMER_NAMES = frozenset({'build.md', 'build.toml'})

# The files that make up the spec -> plan -> build pipeline in D. Absent
# files are skipped, not failed. FW command surfaces are kept verbatim so a
# future D surface is guarded automatically; the two skill entries are
# remapped from FW ``skills/<name>/SKILL.md`` to the D vendored location.
GUARDED_FILES = (
    # Claude Code commands (FW surface, absent in D today)
    '.claude/commands/spec.md',
    '.claude/commands/plan.md',
    '.claude/commands/build.md',
    # Gemini CLI commands (FW surface, absent in D today)
    '.gemini/commands/spec.toml',
    '.gemini/commands/planning.toml',
    '.gemini/commands/build.toml',
    # Root command set (Antigravity, Codex, and other TOML-based hosts)
    'commands/spec.toml',
    'commands/planning.toml',
    'commands/build.toml',
    # Skills the commands invoke (D location: skills/agent-skills/)
    'skills/agent-skills/spec-driven-development/SKILL.md',
    'skills/agent-skills/planning-and-task-breakdown/SKILL.md',
    # Docs that tell users where the artifacts live (FW paths, absent in D)
    'docs/getting-started.md',
    'docs/adoption-guide.md',
    'docs/copilot-setup.md',
)

# Matches a path-like token ending in a spec/plan/todo artifact filename,
# including an optional directory prefix with bracket placeholders like
# docs/features/[feature-name]/spec.md. Case-insensitive so SPEC.md and a
# drifted spec.md are both caught, then compared against the allowlist. The
# lookbehind keeps the match from starting mid-word, so ``test-plan.md`` or
# ``release_todo.md`` are not mistaken for a drifted ``plan.md``/``todo.md``.
# Direct port of FW ``validate-artifact-paths.js:77``.
ARTIFACT_RE = re.compile(
    r'(?<![A-Za-z0-9._\[\]-])(?:[A-Za-z0-9._\[\]-]+/)*(?:spec|plan|todo)\.md',
    re.IGNORECASE,
)


def find_violations(rel_path: str, root: Path | None = None) -> list[tuple[int, str]] | None:
    """Return ``(line, match)`` violations for one guarded file.

    ``None`` means the file is absent (skipped, per FW semantics); an empty
    list means the file is present and clean.
    """
    base = ROOT if root is None else root
    abs_path = base / rel_path
    if not abs_path.is_file():
        return None

    is_build_consumer = rel_path.rsplit('/', 1)[-1] in _BUILD_CONSUMER_NAMES
    violations: list[tuple[int, str]] = []
    lines = abs_path.read_text(encoding='utf-8', errors='replace').splitlines()
    for i, line in enumerate(lines, start=1):
        tokens = [match.group(0) for match in ARTIFACT_RE.finditer(line)]
        canonical_present = 'SPEC.md' in tokens
        for token in tokens:
            if token in ARTIFACT_ALLOWLIST_D:
                continue
            if (
                token == CONSUMER_ACCEPTED_ALTERNATE
                and is_build_consumer
                and canonical_present
            ):
                continue  # fallback enumeration next to canonical, not a claim
            violations.append((i, token))
    return violations


def main(argv: list[str] | None = None) -> int:
    # Output uses FW-style markers; force UTF-8 so a cp1252 Windows pipe
    # cannot crash the guard before it reports (CI lanes are UTF-8 already).
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(
        prog='check_artifact_paths',
        description='Guard spec/plan/todo artifact paths against drift (FW validate-artifact-paths padanan).',
    )
    parser.add_argument(
        '--root',
        help='tree root to scan (default: repo root derived from this file)',
    )
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else ROOT

    print('Checking spec/plan/todo artifact paths...\n')

    checked = 0
    errors = 0

    for rel_path in GUARDED_FILES:
        violations = find_violations(rel_path, root=root)
        if violations is None:
            continue  # file not present, skip
        checked += 1

        if not violations:
            print(f'  \u2713  {rel_path}')
        else:
            print(f'  \u2717  {rel_path}')
            for lineno, match in violations:
                print(f'       L{lineno}: {match} \u2014 not an approved spec/plan/todo artifact path')
                errors += 1

    status = 'FAILED' if errors > 0 else 'PASSED'
    print(f'\n{checked} files checked \u2014 {errors} error(s) \u2014 {status}')

    if errors > 0:
        print('\nThe spec -> plan -> build pipeline expects one set of artifact paths.')
        print('Either use a path from ARTIFACT_ALLOWLIST_D, or change the convention')
        print('across every guarded file and update the allowlist in the same change.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
