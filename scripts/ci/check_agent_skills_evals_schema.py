#!/usr/bin/env python3
"""Schema/coverage guard for the imported agent-skills evals (DP-D2).

This guard proves the imported framework tree at ``evals/agent-skills/``
(decision D-2) still matches the canonical counts frozen by DM7/C-DM7:
112 positive + 58 negative trigger prompts, 42 behavioral evals, 161
expectations, 63 fixture files (26 case files). It parses the case JSON
shape from ``agent-skills-main/evals/cases`` (``{skill_name, trigger,
evals[]}``), recounts every bucket from disk, and requires each behavioral
``files[]`` reference to resolve inside the imported fixtures tree.

It deliberately does NOT execute triggers or behavioral scenarios: scoring
prompts against the skill catalog is DP-D3 and grading expectations is
DP-D4/DP-D10. It is also standalone rather than a mode of the DP-D1 runner
(``scripts/ci/check_agent_skills_evals.py``), whose ``--mode`` values are
``description``/``route-intent`` only; DP-D2 must not touch that runner.

    python3 scripts/ci/check_agent_skills_evals_schema.py
        [--cases-dir DIR] [--fixtures-dir DIR]

Exit codes: 0 = PASSED, 1 = FAILED (schema error or count deviation),
2 = CLI parse error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_CASE_FILES = 26
EXPECTED_POSITIVE = 112
EXPECTED_NEGATIVE = 58
EXPECTED_BEHAVIORAL = 42
EXPECTED_EXPECTATIONS = 161
EXPECTED_FIXTURES = 63
EXPECTED_TUPLE = (
    EXPECTED_POSITIVE,
    EXPECTED_NEGATIVE,
    EXPECTED_BEHAVIORAL,
    EXPECTED_EXPECTATIONS,
    EXPECTED_FIXTURES,
)
EVAL_KINDS = frozenset({"execution", "dialogue"})


def _resolve_fixture_path(root: Path, rel: str) -> Path:
    """Workspace-escape guard, same rule as the DP-D1 runner (JS:222-233)."""
    if Path(rel).is_absolute():
        raise ValueError(f"fixture path must be relative: {rel}")
    resolved_root = root.resolve()
    resolved_path = (resolved_root / rel).resolve()
    if resolved_path == resolved_root or resolved_root not in resolved_path.parents:
        raise ValueError(f"fixture path escapes workspace: {rel}")
    return resolved_path


def _trigger_error(label: str, item: object) -> str | None:
    if not isinstance(item, dict) or not isinstance(item.get("prompt"), str):
        return "has no prompt string"
    if label == "positive":
        top_k = item.get("top_k", 3)
        if type(top_k) is not int or top_k < 1:
            return "has invalid top_k (expected a positive integer)"
    elif "owner" in item:
        owner = item["owner"]
        if not isinstance(owner, str) or not owner.strip():
            return "has invalid owner (expected a nonempty skill name)"
    return None


def count_schema(
    cases_dir: Path,
    fixtures_dir: Path,
) -> tuple[tuple[int, int, int, int, int], int, int, int, list[str]]:
    """Recount (pos, neg, beh, exp, fixtures) plus refs from disk.

    Returns ``(counts, case_files, refs, unique_refs, errors)``. Counting
    follows the DM7 atom rules: one trigger element per positive/negative
    entry, one behavioral atom per ``evals[]`` element, one expectation per
    string in ``evals[].expectations[]``, one fixture per physical file.
    """
    errors: list[str] = []
    positive = negative = behavioral = expectations = 0
    refs: list[str] = []

    case_files = sorted(cases_dir.glob("*.json"), key=lambda p: p.name) if cases_dir.is_dir() else []
    if not cases_dir.is_dir():
        errors.append(f"--cases-dir {cases_dir}: not a directory")

    for path in case_files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # ValueError covers JSONDecodeError
            errors.append(f"{path.name}: invalid JSON -- {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{path.name}: top level is not an object")
            continue
        if data.get("skill_name") != path.stem:
            errors.append(f"{path.name}: skill_name {data.get('skill_name')!r} does not match filename")
        trigger = data.get("trigger")
        if not isinstance(trigger, dict):
            errors.append(f"{path.name}: trigger is not an object")
            trigger = {}
        for label in ("positive", "negative"):
            bucket = trigger.get(label)
            if not isinstance(bucket, list):
                errors.append(f"{path.name}: trigger.{label} is not a list")
                continue
            for index, item in enumerate(bucket):
                problem = _trigger_error(label, item)
                if problem:
                    errors.append(f"{path.name}: trigger.{label}[{index}] {problem}")
            if label == "positive":
                positive += len(bucket)
            else:
                negative += len(bucket)
        evals = data.get("evals")
        if not isinstance(evals, list):
            errors.append(f"{path.name}: evals is not a list")
            evals = []
        behavioral += len(evals)
        seen_eval_ids: set[int] = set()
        for ev in evals:
            if not isinstance(ev, dict):
                errors.append(f"{path.name}: eval entry is not an object")
                continue
            ev_id = ev.get("id")
            if isinstance(ev_id, int) and not isinstance(ev_id, bool):
                if ev_id in seen_eval_ids:
                    errors.append(f"{path.name}: duplicate eval id={ev_id}")
                seen_eval_ids.add(ev_id)
            shape_ok = (
                isinstance(ev_id, int)
                and not isinstance(ev_id, bool)
                and isinstance(ev.get("prompt"), str)
                and isinstance(ev.get("expected_output"), str)
                and isinstance(ev.get("expectations"), list)
                and len(ev.get("expectations")) > 0
                and all(isinstance(item, str) and item.strip() for item in ev["expectations"])
            )
            if not shape_ok:
                errors.append(f"{path.name}: eval id={ev_id!r} does not match evals schema")
            kind = ev.get("kind")
            if isinstance(kind, (list, dict)) or (kind or "execution") not in EVAL_KINDS:
                errors.append(f"{path.name}: eval id={ev_id!r} has unknown kind {kind!r}")
            exps = ev.get("expectations")
            if isinstance(exps, list):
                expectations += len(exps)
            files = ev.get("files")
            if files is not None and (
                not isinstance(files, list) or not all(isinstance(item, str) for item in files)
            ):
                errors.append(f"{path.name}: eval id={ev_id!r} files must be a list of strings")
                continue
            for rel in files or []:
                refs.append(rel)
                try:
                    fixture = _resolve_fixture_path(fixtures_dir, rel)
                except ValueError as exc:
                    errors.append(f"{path.name}: eval id={ev_id!r} invalid fixture path {rel!r} -- {exc}")
                    continue
                if not fixture.exists():
                    errors.append(f"{path.name}: eval id={ev_id!r} fixture not found: {rel}")

    fixture_files = 0
    if fixtures_dir.is_dir():
        fixture_files = sum(1 for item in fixtures_dir.rglob("*") if item.is_file())
    else:
        errors.append(f"--fixtures-dir {fixtures_dir}: not a directory")

    counts = (positive, negative, behavioral, expectations, fixture_files)
    return counts, len(case_files), len(refs), len(set(refs)), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "DP-D2 schema/coverage guard for evals/agent-skills: recounts "
            "(112, 58, 42, 161, 63) and requires every behavioral files[] "
            "reference to resolve. No trigger or behavioral execution."
        )
    )
    parser.add_argument(
        "--cases-dir",
        type=Path,
        default=REPO_ROOT / "evals" / "agent-skills" / "cases",
        help="Directory of <skill>.json case files (default: evals/agent-skills/cases).",
    )
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=REPO_ROOT / "evals" / "agent-skills" / "fixtures",
        help="Root that behavioral files[] entries resolve under "
             "(default: evals/agent-skills/fixtures).",
    )
    args = parser.parse_args(argv)

    counts, case_files, refs, unique_refs, errors = count_schema(args.cases_dir, args.fixtures_dir)
    positive, negative, behavioral, expectations, fixtures = counts
    print(
        f"agent-skills-evals schema: cases={case_files} pos={positive} neg={negative} "
        f"beh={behavioral} exp={expectations} fixtures={fixtures} "
        f"refs={refs}/{unique_refs}"
    )
    if case_files != EXPECTED_CASE_FILES:
        errors.append(f"case files: expected {EXPECTED_CASE_FILES}, got {case_files}")
    if counts != EXPECTED_TUPLE:
        errors.append(f"counts: expected {EXPECTED_TUPLE}, got {counts}")
    for error in errors:
        print(f"ERROR: {error}")
    print("FAILED" if errors else "PASSED")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
