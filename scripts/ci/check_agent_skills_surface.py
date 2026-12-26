#!/usr/bin/env python3
"""Permanent guard for the agent-skills surface (E-Q2, slot S2 double registration).

Locks E-03..E-06 in place with three subchecks, stdlib-only (bare checkout, no toolchain):

- ``references`` -- branch driven by the U20 token recorded in
  ``docs/agent-skills/adoption-decisions.md`` §7 (fail-closed: token missing,
  duplicated, or unknown = red). Branch ``NO-FALLBACK*`` (incl.
  ``NO-FALLBACK-BY-DEFAULT``): the 21 frozen (citing skill, file) citation pairs
  resolved relatively 21/21, and the hash of each per-skill copy's body
  (after the 5-line adaptation header) equals its canonical owner's body.
  Branch ``FALLBACK-OK``: relative failures are informational by design; what
  fails the guard is a missing canonical file, a citation outside the canonical
  8, or a token whose probe evidence is not referenced in the appendix. The
  static fallback semantics asserted is exactly the REGISTRY §2 owner map --
  never a claim about live runtime behaviour.
- ``docs`` -- per-document U19 variant read from the same appendix table
  (fail-closed on missing/ambiguous rows). ``tidak-ada-padanan``: file present
  in ``docs/agent-skills/`` + H2-coverage phrases present. ``padanan-bernama-lain``:
  stub present + references the counterpart + coverage verified ON the
  counterpart. ``parsial``: per commander decision (MASTER-STATUS-D:97,
  extend-counterparts replaces the plan's STOP-for-partials) the extend doc is
  present + references the counterpart + coverage is the union of extend doc
  and counterpart (extend doc supplies what the partial counterpart lacks).
  Relative links in our docs must resolve.
- ``skill-gap`` -- ``.github/ISSUE_TEMPLATE/skill-gap.yml`` parses and its
  "Affected skill" dropdown equals the 26 source names in REGISTRY.md §1,
  plus exactly the one framework escape-hatch option ``other / not sure``
  (GAS-K08); any other extra/missing/duplicated option is an error.

Registered twice (S2 pattern): ``scripts/check`` ``_GUARDS`` (local mirror)
and a bare-checkout step in ``.github/workflows/repo-guards.yml`` so it also
runs on docs-only PRs (classifier puts ``docs/`` in ``_PY_SKIP``).

Exit codes: 0 = all selected subchecks pass, 1 = a subcheck failed,
2 = CLI parse error.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ADOPTION = Path("docs/agent-skills/adoption-decisions.md")

# Canonical owner map: the 8 references of REGISTRY.md §2
# (skills/agent-skills/REGISTRY.md:49-56). file -> owner references dir (repo-relative).
CANONICAL_OWNERS = {
    "definition-of-done.md": "skills/agent-skills/using-agent-skills/references",
    "orchestration-patterns.md": "skills/agent-skills/using-agent-skills/references",
    "testing-patterns.md": "skills/software-development/test-driven-development/references",
    "security-checklist.md": "skills/agent-skills/security-and-hardening/references",
    "performance-checklist.md": "skills/agent-skills/performance-optimization/references",
    "accessibility-checklist.md": "skills/agent-skills/accessibility-engineering/references",
    "observability-checklist.md": "skills/agent-skills/observability-and-instrumentation/references",
    "agent-first-clis.md": "skills/agent-skills/api-and-interface-design/references",
}

# The frozen 21 (skill dir, file) citation pairs of DM10 Tabel 2 / DP-E E-05
# plus the FIX-AUD-A debugging-and-error-recovery pair and the GAS-S14
# api-and-interface-design pair (canonical owner citing its own canonical copy):
# every distinct `references/<canon8>.md` citation in a SKILL.md.
EXPECTED_PAIRS = frozenset({
    ("skills/agent-skills/accessibility-engineering", "accessibility-checklist.md"),
    ("skills/agent-skills/api-and-interface-design", "agent-first-clis.md"),
    ("skills/agent-skills/code-review-and-quality", "agent-first-clis.md"),
    ("skills/agent-skills/code-review-and-quality", "performance-checklist.md"),
    ("skills/agent-skills/code-review-and-quality", "security-checklist.md"),
    ("skills/agent-skills/context-engineering", "agent-first-clis.md"),
    ("skills/agent-skills/debugging-and-error-recovery", "agent-first-clis.md"),
    ("skills/agent-skills/doubt-driven-development", "orchestration-patterns.md"),
    ("skills/agent-skills/frontend-ui-engineering", "accessibility-checklist.md"),
    ("skills/agent-skills/git-workflow-and-versioning", "agent-first-clis.md"),
    ("skills/agent-skills/incremental-implementation", "definition-of-done.md"),
    ("skills/agent-skills/observability-and-instrumentation", "observability-checklist.md"),
    ("skills/agent-skills/performance-optimization", "performance-checklist.md"),
    ("skills/agent-skills/planning-and-task-breakdown", "definition-of-done.md"),
    ("skills/agent-skills/security-and-hardening", "security-checklist.md"),
    ("skills/agent-skills/shipping-and-launch", "accessibility-checklist.md"),
    ("skills/agent-skills/shipping-and-launch", "definition-of-done.md"),
    ("skills/agent-skills/shipping-and-launch", "performance-checklist.md"),
    ("skills/agent-skills/shipping-and-launch", "security-checklist.md"),
    ("skills/software-development/test-driven-development", "testing-patterns.md"),
    ("skills/agent-skills/using-agent-skills", "definition-of-done.md"),
})

EXPECTED_DOCS = (
    "skill-anatomy.md", "getting-started.md", "agents.md", "adoption-guide.md",
    "developer-onboarding.md", "advanced-per-agent-configuration.md", "comparison.md",
)

# H2-coverage phrases per document (DM10 Tabel 1 kewajiban isi; host-specific
# sections stripped in D are excluded -- see DB-E02-build.md §1.2).
REQUIRED_PHRASES = {
    "skill-anatomy.md": (
        "file location", "SKILL.md format", "overview", "when to use", "core process",
        "techniques", "rationalizations", "red flags", "verification", "section purposes",
        "supporting files", "shared references", "context efficiency", "script requirements",
        "writing principles", "write the procedure", "naming", "cross-skill references",
        "required vs recommended",
    ),
    "getting-started.md": (
        "how skills work", "quick start", "recommended setup", "skill anatomy",
        "using agents", "using commands", "using references", "spec", "tips",
    ),
    "agents.md": (
        "relation to skills", "when to use", "decision matrix", "valid orchestration",
        "invalid orchestration", "rules", "adding a persona",
    ),
    "adoption-guide.md": ("which path", "greenfield", "brownfield", "converg"),
    "developer-onboarding.md": (
        "mental model", "local setup", "verification loop", "contribution paths",
        "pre-pr", "suggested reading",
    ),
    "advanced-per-agent-configuration.md": (
        "principles", "vendor field", "automating with scripts", "status",
    ),
    "comparison.md": (
        "at a glance", "three projects", "head-to-head", "superpowers",
        "how to decide", "combining", "sources",
    ),
}

_TOKEN_RE = re.compile(r"U20-RESULT:\s*([A-Z][A-Z\-]*)")
_CITATION_RE = re.compile(r"references/([A-Za-z0-9_\-]+\.md)")
_LINK_RE = re.compile(r"\]\(\s*([^)\s]+)\s*\)")


def _read(repo: Path, rel: str) -> str | None:
    path = repo / rel
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8-sig", errors="replace")


def parse_token(text: str | None, errors: list[str]) -> str | None:
    """Return the branch family ('NO-FALLBACK' / 'FALLBACK-OK') or None."""
    if text is None:
        errors.append(f"{ADOPTION.as_posix()}: missing -- U20 token unreadable (fail-closed)")
        return None
    tokens = _TOKEN_RE.findall(text)
    if len(tokens) != 1:
        errors.append(f"{ADOPTION.as_posix()}: expected exactly one U20-RESULT token, got {tokens} (fail-closed)")
        return None
    token = tokens[0]
    if token.startswith("NO-FALLBACK"):
        return "NO-FALLBACK"
    if token == "FALLBACK-OK":
        return "FALLBACK-OK"
    errors.append(f"{ADOPTION.as_posix()}: unknown U20-RESULT token {token!r} (fail-closed)")
    return None


def parse_variants(text: str | None, errors: list[str]) -> dict[str, tuple[str, str | None]]:
    """Parse the §7.2 variant table: doc -> (variant, counterpart path or None)."""
    rows: dict[str, tuple[str, str | None]] = {}
    if text is None:
        errors.append(f"{ADOPTION.as_posix()}: missing -- U19 table unreadable (fail-closed)")
        return rows
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip().strip("`").strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 3 or cells[0] not in EXPECTED_DOCS:
            continue
        doc, variant, path = cells[0], cells[1], cells[2]
        if doc in rows:
            errors.append(f"{ADOPTION.as_posix()}: duplicate U19 row for {doc} (fail-closed)")
            continue
        if variant not in ("tidak-ada-padanan", "padanan-bernama-lain", "parsial"):
            errors.append(f"{ADOPTION.as_posix()}: {doc}: unknown variant {variant!r} (fail-closed)")
            continue
        counterpart = None if path in ("", "—", "-", "None") else path
        if variant != "tidak-ada-padanan" and counterpart is None:
            errors.append(f"{ADOPTION.as_posix()}: {doc}: variant {variant} without counterpart path (fail-closed)")
            continue
        rows[doc] = (variant, counterpart)
    missing = [d for d in EXPECTED_DOCS if d not in rows]
    if missing:
        errors.append(f"{ADOPTION.as_posix()}: U19 table missing rows for {missing} (fail-closed)")
    return rows


def _body_hash(text: str) -> str:
    """Hash of the body after the 5-line adaptation header, when present (E-05 method)."""
    lines = text.splitlines()
    if len(lines) >= 5 and lines[2].startswith("Adapted for Hermes"):
        body = lines[5:]
    else:
        body = lines
    return hashlib.sha256("\n".join(body).encode("utf-8")).hexdigest()


def _skill_files(repo: Path) -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    base = repo / "skills" / "agent-skills"
    if base.is_dir():
        for skill_md in sorted(base.glob("*/SKILL.md")):
            found.append((skill_md.parent.relative_to(repo).as_posix(), skill_md))
    tdd = repo / "skills/software-development/test-driven-development/SKILL.md"
    if tdd.is_file():
        found.append(("skills/software-development/test-driven-development", tdd))
    return found


def check_references(repo: Path, branch: str | None, adoption_text: str | None) -> tuple[list[str], str]:
    errors: list[str] = []
    branch_label = branch or "UNKNOWN(fail-closed)"

    registry = _read(repo, "skills/agent-skills/REGISTRY.md")
    if registry is None:
        errors.append("skills/agent-skills/REGISTRY.md: missing -- canonical owner map unreadable")
    else:
        for fname, owner in CANONICAL_OWNERS.items():
            if f"{owner}/" not in registry:
                errors.append(
                    f"skills/agent-skills/REGISTRY.md: §2 no longer names canonical owner {owner}/ for {fname}"
                )

    for fname, owner in CANONICAL_OWNERS.items():
        if not (repo / owner / fname).is_file():
            errors.append(f"{owner}/{fname}: canonical file missing")

    # Scope is the 8 shared canonical references (the E-05 21-pair denominator).
    # Other `references/*.md` citations are a skill's own files (personas, local
    # patterns) -- owned by the DP-A9 fidelity guard, not this surface guard.
    derived: set[tuple[str, str]] = set()
    shared_layout: list[str] = []
    for skill_rel, skill_md in _skill_files(repo):
        text = skill_md.read_text(encoding="utf-8-sig", errors="replace")
        for fname in _CITATION_RE.findall(text):
            if fname in CANONICAL_OWNERS:
                derived.add((skill_rel, fname))
        if "references/shared/" in text:
            shared_layout.append(skill_rel)

    if branch == "NO-FALLBACK":
        if derived != EXPECTED_PAIRS:
            errors.append(
                "citation pairs drifted from the frozen 21: "
                f"missing={sorted(EXPECTED_PAIRS - derived)} extra={sorted(derived - EXPECTED_PAIRS)}"
            )
        resolved = 0
        for skill_rel, fname in sorted(derived & EXPECTED_PAIRS):
            copy_path = repo / skill_rel / "references" / fname
            canon_path = repo / CANONICAL_OWNERS[fname] / fname
            if not copy_path.is_file():
                errors.append(
                    f"{skill_rel}/references/{fname}: citation does not resolve relatively (NO-FALLBACK branch)"
                )
                continue
            resolved += 1
            if canon_path.is_file():
                copy_hash = _body_hash(copy_path.read_text(encoding="utf-8-sig", errors="replace"))
                canon_hash = _body_hash(canon_path.read_text(encoding="utf-8-sig", errors="replace"))
                if copy_hash != canon_hash:
                    errors.append(
                        f"{skill_rel}/references/{fname}: body hash {copy_hash[:12]} != canonical "
                        f"{CANONICAL_OWNERS[fname]}/{fname} {canon_hash[:12]} (copy drift)"
                    )
        return errors, f"branch={branch_label} pairs={len(derived & EXPECTED_PAIRS)}/21 resolved={resolved}/21"
    if branch == "FALLBACK-OK":
        proof_ok = adoption_text is not None and "DB-E02-build.md" in adoption_text and "probe" in adoption_text.lower()
        if not proof_ok:
            errors.append(f"{ADOPTION.as_posix()}: FALLBACK-OK token without referenced probe evidence in the appendix")
        for skill_rel in shared_layout:
            errors.append(f"{skill_rel}/SKILL.md: references/shared/ citation is outside the canonical-8 owner map")
        unresolved = sum(
            1 for skill_rel, fname in derived
            if fname in CANONICAL_OWNERS and not (repo / skill_rel / "references" / fname).is_file()
        )
        return errors, f"branch={branch_label} pairs={len(derived)} informational-unresolved={unresolved}"
    return errors, f"branch={branch_label} pairs={len(derived)}"


def _links_resolve(repo: Path, doc_path: Path, text: str, errors: list[str]) -> None:
    for raw in _LINK_RE.findall(text):
        target = raw.strip("<>").split("#", 1)[0]
        if not target or re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*:", target) or target.startswith("//"):
            continue
        if not (doc_path.parent / target).exists():
            errors.append(f"{doc_path.relative_to(repo).as_posix()}: relative link {raw!r} does not resolve")


def _references_counterpart(stub_text: str, stub_path: Path, counterpart: Path) -> bool:
    if counterpart.relative_to(stub_path.parents[2]).as_posix() in stub_text:
        return True
    for raw in _LINK_RE.findall(stub_text):
        target = raw.strip("<>").split("#", 1)[0]
        if target and not re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*:", target):
            resolved = (stub_path.parent / target).resolve()
            if resolved == counterpart.resolve():
                return True
    return False


def check_docs(
    repo: Path, variants: dict[str, tuple[str, str | None]]
) -> tuple[list[str], str]:
    errors: list[str] = []
    checked = 0
    for doc in EXPECTED_DOCS:
        if doc not in variants:
            continue  # already reported fail-closed by parse_variants
        variant, counterpart_rel = variants[doc]
        target_rel = f"docs/agent-skills/{doc}"
        target = repo / target_rel
        phrases = REQUIRED_PHRASES[doc]
        if not target.is_file():
            errors.append(f"{target_rel}: missing (variant {variant}; E-03/E-04 doc not built)")
            continue
        checked += 1
        text = target.read_text(encoding="utf-8-sig", errors="replace")
        _links_resolve(repo, target, text, errors)
        lower = text.lower()
        if variant == "tidak-ada-padanan":
            missing = [p for p in phrases if p.lower() not in lower]
            if missing:
                errors.append(f"{target_rel}: missing coverage phrases {missing}")
        else:
            assert counterpart_rel is not None
            counterpart = repo / counterpart_rel
            if not counterpart.is_file():
                errors.append(f"{target_rel}: counterpart {counterpart_rel} missing")
                continue
            if not _references_counterpart(text, target, counterpart):
                errors.append(f"{target_rel}: does not reference counterpart {counterpart_rel}")
            canon_lower = counterpart.read_text(encoding="utf-8-sig", errors="replace").lower()
            if variant == "padanan-bernama-lain":
                missing = [p for p in phrases if p.lower() not in canon_lower]
                surface = f"counterpart {counterpart_rel}"
            else:  # parsial -> extend-counterparts (commander decision): union coverage
                missing = [p for p in phrases if p.lower() not in lower and p.lower() not in canon_lower]
                surface = "extend doc + counterpart union"
            if missing:
                errors.append(f"{target_rel}: missing coverage phrases on {surface}: {missing}")
    return errors, f"docs-present={checked}/7 variants-from-appendix={len(variants)}/7"


def _registry_skill_names(repo: Path) -> list[str] | None:
    """The 26 source-skill names of REGISTRY.md §1, and nothing else.

    Only table rows inside the §1 section count (heading `## 1.` up to the next
    `## ` heading): the header row, the `---` separator, the heading line itself,
    and the prose paragraph after the table (§1 closing prose) are all excluded.
    Returns None (fail-closed) unless exactly 26 unique names are found.
    """
    registry = _read(repo, "skills/agent-skills/REGISTRY.md")
    if registry is None:
        return None
    names: list[str] = []
    in_section1 = False
    for line in registry.splitlines():
        if line.startswith("## "):
            if in_section1:
                break
            in_section1 = line.startswith("## 1.")
            continue
        if not in_section1 or not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or not cells[0] or cells[0] == "Source skill":
            continue
        if all(set(cell) <= {"-", ":"} for cell in cells if cell):
            continue  # separator row
        names.append(cells[0])
    if len(names) != 26 or len(set(names)) != 26:
        return None
    return names


def _dropdown_options(text: str) -> list[str] | None:
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        yaml = None  # type: ignore[assignment]
    if yaml is not None:
        try:
            data = yaml.safe_load(text)
        except Exception as exc:  # invalid YAML must be red, never masked by fallback
            raise ValueError(f"YAML parse error: {exc}") from exc
        if not isinstance(data, dict):
            return None
        for item in data.get("body") or []:
            if isinstance(item, dict) and item.get("type") == "dropdown":
                attrs = item.get("attributes") or {}
                opts = attrs.get("options")
                return [str(o) for o in opts] if isinstance(opts, list) else None
        return None
    # Stdlib fallback (bare checkout may lack PyYAML): first `options:` block items.
    lines = text.splitlines()
    for i, line in enumerate(lines):
        match = re.match(r"^(\s*)options:\s*$", line)
        if not match:
            continue
        base_indent = len(match.group(1))
        options: list[str] = []
        for follow in lines[i + 1:]:
            if not follow.strip():
                continue
            item = re.match(r"^(\s*)-\s+(.+?)\s*$", follow)
            if item and len(item.group(1)) > base_indent:
                options.append(item.group(2).strip("'\""))
            else:
                break
        return options or None
    return None


def check_skill_gap(repo: Path) -> tuple[list[str], str]:
    errors: list[str] = []
    rel = ".github/ISSUE_TEMPLATE/skill-gap.yml"
    text = _read(repo, rel)
    if text is None:
        return [f"{rel}: missing (E-06 form not built)"], "dropdown=missing"
    try:
        options = _dropdown_options(text)
    except ValueError as exc:
        return [f"{rel}: {exc}"], "dropdown=unparseable"
    if options is None:
        return [f"{rel}: no dropdown options found"], "dropdown=none"
    expected = _registry_skill_names(repo)
    if expected is None:
        return [f"{rel}: REGISTRY.md §1 names unreadable"], f"dropdown={len(options)}"
    if len(options) != len(set(options)):
        errors.append(f"{rel}: duplicate dropdown options")
    # GAS-K08: the framework form carries exactly one non-registry escape
    # hatch, "other / not sure" — required, not optional (checker C-FIX-11sisa:
    # a missing hatch must be red, not silently accepted); the 26 registry
    # names must otherwise match.
    if options.count("other / not sure") != 1:
        errors.append(
            f"{rel}: dropdown must contain exactly one 'other / not sure' option "
            f"(found {options.count('other / not sure')})"
        )
    core = [o for o in options if o != "other / not sure"]
    if set(core) != set(expected):
        errors.append(
            f"{rel}: dropdown {sorted(set(core) ^ set(expected))} differs from "
            f"REGISTRY.md §1 names (dropdown={len(core)} registry={len(expected)})"
        )
    return errors, f"dropdown={len(options)}/registry={len(expected)}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT,
                        help="repo root (default: parents[2] of this script)")
    parser.add_argument("--subcheck", choices=("all", "references", "docs", "skill-gap"),
                        default="all", help="run one subcheck only (default: all)")
    args = parser.parse_args(argv)
    repo: Path = args.repo_root.resolve()

    adoption_text = _read(repo, ADOPTION.as_posix())
    token_errors: list[str] = []
    branch = parse_token(adoption_text, token_errors)
    variant_errors: list[str] = []
    variants = parse_variants(adoption_text, variant_errors)

    results: dict[str, tuple[list[str], str]] = {}
    wanted = ("references", "docs", "skill-gap") if args.subcheck == "all" else (args.subcheck,)
    if "references" in wanted:
        ref_errors, ref_note = check_references(repo, branch, adoption_text)
        results["references"] = (token_errors + ref_errors, ref_note)
    if "docs" in wanted:
        doc_errors, doc_note = check_docs(repo, variants)
        results["docs"] = (variant_errors + doc_errors, doc_note)
    if "skill-gap" in wanted:
        results["skill-gap"] = check_skill_gap(repo)

    failed: list[str] = []
    for name in ("references", "docs", "skill-gap"):
        if name not in results:
            continue
        errors, note = results[name]
        print(f"{name}: {'FAILED' if errors else 'OK'} ({note})")
        for error in errors:
            print(f"ERROR: {error}")
        if errors:
            failed.append(name)
    print("agent-skills-surface: FAILED" if failed else "agent-skills-surface: PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
