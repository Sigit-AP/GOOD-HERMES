"""Permanent fidelity guard for the restored agent-skills cluster (DP-A9).

Locks the DP-A1..A8 restorations so a regression (a lost Red Flags bullet, a
re-broken fence, a dangling ``references/`` citation, a drifted per-owner
copy) fails in ``just test-all``. Registration needs no workflow change: this
file sits in ``tests/skills/`` and ``pyproject.toml`` sets
``testpaths = ["tests"]``, so the existing suite lane picks it up.

Source of truth for the explicit tables below is the plan (DP-A3/A4/A6/A7/A8
in ``docs/comms/reports/DP-A-plan-skills.md``) plus the disk — never the
framework repo, which CI does not have. When a restored file is added or a
Red Flags section changes, update the table here in the same change; the
docstring warning is deliberate (plan DP-A9 risk note).

Boundary with the neighbouring CI checker: ``scripts/ci/check_reference_links.py``
(C7) owns ``references/*.md``-segment link resolution and anchors for those
forms. This test does not re-implement that checker; it owns (b) existence
for ``references/``/``scripts/`` citations in SKILL.md, the DP-A3/A4/A6-A8
content tables, and (g) the bare-sibling citation surface in
``references/*.md`` that C7's regex cannot see (see (g) below).

Subchecks, lettered as in the plan's DP-A9:
  (a) fence parity (no unclosed fence) and key headings outside fences;
  (b) every ``](references/...)`` / ``](scripts/...)`` / backticked
      ``references/<file>`` citation in a SKILL.md exists on disk;
  (c) zero ``references/shared/`` citations (SKILL.md and references/*.md);
  (d) ``_skill_linked_files(owner)`` lists every DP-A3/DP-A4 restored file;
  (e) Red Flags bullet counts equal the DP-A6/A7/A8 tables (24 skills;
      ``using-agent-skills`` has no such section at source, and the canonical
      TDD skill is excluded per DECISION-A3 — the obra canonical skill is
      not an agent-skills dir, and the FW TDD text lives as its
      ``references/agent-skills-tdd.md`` control, asserted separately);
  (f) DP-A3 per-owner copies are byte-identical (SHA-256) to their source.
Plus the C-DB-C9 mandate (checker recheck 2026-12-13, residu F1):
  (g) bare-sibling citations in ``references/*.md`` resolve to a sibling
      file, and ``#anchor`` fragments match a heading slug in that sibling.
      C7 is blind to this shape (its pattern requires a ``references/``
      segment) and does not check these anchors, so this guard owns it.
      Scope definition: a backticked bare ``<name>.md`` token in
      ``references/*.md`` (outside fences) is a sibling citation, EXCEPT
      three conventional user-project filenames — ``AGENTS.md``,
      ``README.md``, ``CONSTRAINTS.md`` — which the texts mention as files
      in the reader's own project (verified in context: slash-command docs
      in AGENTS.md, an orchestrator README, the user's constraints file),
      never as siblings in ``references/``. The exception applies only to
      unanchored tokens; an anchored bare token is always checked. A NEW
      bare name that does not resolve fails until it is either given a real
      sibling file or consciously added to PROJECT_FILE_MENTIONS with its
      context justification.
"""

import hashlib
import re
import unicodedata
from pathlib import Path

import pytest

from tools.skills_tool import _skill_linked_files

REPO = Path(__file__).resolve().parents[2]
AGENT_SKILLS = REPO / "skills" / "agent-skills"
TDD_CANONICAL = REPO / "skills" / "software-development" / "test-driven-development"

# ---------------------------------------------------------------------------
# Explicit plan tables (DP-A6/A7/A8 bullet counts; DP-A3 copies; DP-A4 files)
# ---------------------------------------------------------------------------

# (e) Red Flags bullet counts per skill, in plan batch order A6, A7, A8.
RED_FLAGS_COUNTS: dict[str, int] = {
    # DP-A6 batch A (85)
    "accessibility-engineering": 11,
    "api-and-interface-design": 11,
    "browser-testing-with-devtools": 12,
    "ci-cd-and-automation": 7,
    "code-review-and-quality": 14,
    "code-simplification": 7,
    "constraint-driven-development": 10,
    "context-engineering": 6,
    "debugging-and-error-recovery": 7,
    # DP-A7 batch B (86)
    "deprecation-and-migration": 10,
    "documentation-and-adrs": 9,
    "doubt-driven-development": 13,
    "frontend-ui-engineering": 6,
    "git-workflow-and-versioning": 10,
    "idea-refine": 7,
    "incremental-implementation": 10,
    "interview-me": 11,
    "observability-and-instrumentation": 10,
    # DP-A8 batch C (64)
    "performance-optimization": 15,
    "planning-and-task-breakdown": 8,
    "security-and-hardening": 14,
    "shipping-and-launch": 8,
    "source-driven-development": 9,
    "spec-driven-development": 10,
}
# The 25th skill: no Red Flags section at source (plan DP-A8) — asserted 0.
NO_RED_FLAGS_SKILL = "using-agent-skills"

# (f)/(d) DP-A3 per-owner copies: (owner, filename, source owner). The copy
# and the source carry the same filename; ``debugging-and-error-recovery`` is
# deliberately absent (plan revision F1: its SKILL.md cites no such file).
DP_A3_COPIES: list[tuple[str, str, str]] = [
    ("doubt-driven-development", "orchestration-patterns.md", "using-agent-skills"),
    ("frontend-ui-engineering", "accessibility-checklist.md", "accessibility-engineering"),
    ("git-workflow-and-versioning", "agent-first-clis.md", "api-and-interface-design"),
    ("incremental-implementation", "definition-of-done.md", "using-agent-skills"),
    ("code-review-and-quality", "agent-first-clis.md", "api-and-interface-design"),
    ("code-review-and-quality", "security-checklist.md", "security-and-hardening"),
    ("code-review-and-quality", "performance-checklist.md", "performance-optimization"),
    ("context-engineering", "agent-first-clis.md", "api-and-interface-design"),
    ("planning-and-task-breakdown", "definition-of-done.md", "using-agent-skills"),
    ("shipping-and-launch", "definition-of-done.md", "using-agent-skills"),
    ("shipping-and-launch", "security-checklist.md", "security-and-hardening"),
    ("shipping-and-launch", "performance-checklist.md", "performance-optimization"),
    ("shipping-and-launch", "accessibility-checklist.md", "accessibility-engineering"),
]

# (d) DP-A4 restored files: (owner, path relative to the skill dir).
DP_A4_FILES: list[tuple[str, str]] = [
    ("performance-optimization", "references/optimization-patterns.md"),
    ("security-and-hardening", "references/hardening-patterns.md"),
    ("accessibility-engineering", "scripts/audit-a11y.sh"),
    ("constraint-driven-development", "references/floor-guard.md"),
    ("constraint-driven-development", "scripts/quality-gate.mjs"),
    ("idea-refine", "references/frameworks.md"),
    ("idea-refine", "references/refinement-criteria.md"),
    ("idea-refine", "references/examples.md"),
    ("idea-refine", "scripts/idea-refine.sh"),
]

# (a) Headings DP-A2 restored outside the Test Plan fence in browser-testing.
BROWSER_KEY_HEADINGS = [
    "## Screenshot-Based Verification",
    "## Accessibility Verification with DevTools",
    "## Console Analysis Patterns",
    "### What to Look For",
    "### Clean Console Standard",
]

# (g) Bare user-project filenames mentioned in references/*.md prose; these
# are not sibling citations (see module docstring for the justification).
PROJECT_FILE_MENTIONS = {"AGENTS.md", "README.md", "CONSTRAINTS.md"}

_FENCE_OPEN_RE = re.compile(r"(`{3,}|~{3,})(.*)$")
_SKILL_CITATION_RE = re.compile(
    r"(?<![A-Za-z0-9._/-])((?:references|scripts)/[A-Za-z0-9._-]+)"
)
_BARE_MD_RE = re.compile(r"`([A-Za-z0-9._-]+\.md)(#[\w-]+)?`")
_HEADING_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def _outside_fence_lines(text: str) -> tuple[list[str], int | None]:
    """Lines with fenced-code content blanked (line numbers preserved).

    Returns ``(lines, unclosed_fence_lineno_or_None)``. Marker-length-aware,
    following CommonMark basics: a closer must use the opener's character, be
    at least as long, and carry no info string; a backtick opener whose info
    string contains a backtick is inline code, not a fence.
    """
    out: list[str] = []
    fence: tuple[str, int, int] | None = None  # (char, length, opener lineno)
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip(" ")
        if fence is not None:
            m = _FENCE_OPEN_RE.match(stripped)
            if (
                m
                and m.group(1)[0] == fence[0]
                and len(m.group(1)) >= fence[1]
                and m.group(2).strip() == ""
            ):
                fence = None
            out.append("")
            continue
        m = _FENCE_OPEN_RE.match(stripped)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = (m.group(1)[0], len(m.group(1)), lineno)
            out.append("")
            continue
        out.append(line)
    return out, (fence[2] if fence else None)


def _slugify(heading: str) -> str:
    """GitHub heading slug: lowercase, keep letters/numbers/marks/-/_/space,
    drop the rest, spaces to hyphens. Inline markup chars drop out."""
    text = heading.replace("`", "").lower()
    kept = "".join(
        ch for ch in text if ch in "_- " or unicodedata.category(ch)[0] in "LMN"
    )
    return kept.replace(" ", "-")


def _heading_anchors(text: str) -> set[str]:
    lines, _ = _outside_fence_lines(text)
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for line in lines:
        m = _HEADING_RE.match(line)
        if not m:
            continue
        slug = _slugify(m.group(1))
        count = seen.get(slug, 0)
        anchor = slug if count == 0 else f"{slug}-{count}"
        while anchor in anchors:
            count += 1
            anchor = f"{slug}-{count}"
        anchors.add(anchor)
        seen[slug] = count + 1
    return anchors


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def _skill_dirs() -> list[Path]:
    return sorted(
        p for p in AGENT_SKILLS.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()
    )


def _skill_params():
    return [pytest.param(p, id=p.name) for p in _skill_dirs()]


# ---------------------------------------------------------------------------
# Population sanity (the walker must not be vacuous)
# ---------------------------------------------------------------------------

def test_skill_population_is_the_agent_skills_25():
    names = [p.name for p in _skill_dirs()]
    assert len(names) == 25, names
    assert NO_RED_FLAGS_SKILL in names
    assert "browser-testing-with-devtools" in names
    assert "spec-driven-development" in names


# ---------------------------------------------------------------------------
# (a) Fence parity + key headings outside fences
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("skill_dir", _skill_params())
def test_fence_parity_and_key_headings_outside_fence(skill_dir):
    lines, unclosed = _outside_fence_lines(_read(skill_dir / "SKILL.md"))
    assert unclosed is None, (
        f"{_rel(skill_dir)}/SKILL.md: unclosed fence opened at line {unclosed}"
    )
    headings = [ln.rstrip() for ln in lines if _HEADING_RE.match(ln)]
    assert any(h.startswith("## Verification") for h in headings), (
        f"{skill_dir.name}: no ## Verification heading outside a fence"
    )
    if skill_dir.name in RED_FLAGS_COUNTS:
        assert any(h.startswith("## Red Flags") for h in headings), (
            f"{skill_dir.name}: ## Red Flags heading missing or inside a fence"
        )
    else:
        assert skill_dir.name == NO_RED_FLAGS_SKILL
        assert not any(h.startswith("## Red Flags") for h in headings), (
            f"{skill_dir.name}: must not grow a ## Red Flags section "
            "(none exists at source; plan DP-A8)"
        )
    if skill_dir.name == "browser-testing-with-devtools":
        for key in BROWSER_KEY_HEADINGS:
            assert any(h.startswith(key) for h in headings), (
                f"browser-testing-with-devtools: heading {key!r} missing "
                "or inside a fence (DP-A2 restoration)"
            )


# ---------------------------------------------------------------------------
# (b) SKILL.md references//scripts/ citations exist on disk
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("skill_dir", _skill_params())
def test_skill_md_citations_exist(skill_dir):
    lines, _ = _outside_fence_lines(_read(skill_dir / "SKILL.md"))
    missing = []
    for lineno, line in enumerate(lines, 1):
        for m in _SKILL_CITATION_RE.finditer(line):
            # A sentence-final period is punctuation, never part of a filename.
            target = m.group(1).rstrip(".")
            if not (skill_dir / target).exists():
                missing.append(f"SKILL.md:{lineno}: {target}")
    assert not missing, (
        f"{skill_dir.name}: dangling references//scripts/ citations:\n"
        + "\n".join(missing)
    )


# ---------------------------------------------------------------------------
# (c) Zero references/shared/ citations
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("skill_dir", _skill_params())
def test_no_shared_citations(skill_dir):
    files = [skill_dir / "SKILL.md", *sorted((skill_dir / "references").glob("*.md"))]
    hits = []
    for path in files:
        if not path.is_file():
            continue
        lines, _ = _outside_fence_lines(_read(path))
        for lineno, line in enumerate(lines, 1):
            if "references/shared/" in line:
                hits.append(f"{_rel(path)}:{lineno}")
    assert not hits, (
        f"{skill_dir.name}: references/shared/ citations remain "
        "(DECISION-A1 flatten layout): " + ", ".join(hits)
    )


# ---------------------------------------------------------------------------
# (d) DP-A3/DP-A4 restored files appear in _skill_linked_files(owner)
# ---------------------------------------------------------------------------

_LINKED_ROWS = [
    pytest.param(owner, f"references/{name}", id=f"DP-A3:{owner}/{name}")
    for owner, name, _src in DP_A3_COPIES
] + [
    pytest.param(owner, rel, id=f"DP-A4:{owner}/{rel}") for owner, rel in DP_A4_FILES
]


@pytest.mark.parametrize("owner,relpath", _LINKED_ROWS)
def test_restored_files_in_linked_files(owner, relpath):
    linked = _skill_linked_files(AGENT_SKILLS / owner)
    flat = [entry for entries in linked.values() for entry in entries]
    assert relpath in flat, (
        f"{owner}: {relpath} not in _skill_linked_files (got {sorted(flat)})"
    )


# ---------------------------------------------------------------------------
# (e) Red Flags bullet counts (DP-A6/A7/A8 tables)
# ---------------------------------------------------------------------------

def _red_flags_bullet_count(skill_dir: Path) -> int:
    lines, _ = _outside_fence_lines(_read(skill_dir / "SKILL.md"))
    start = next(
        (i for i, ln in enumerate(lines) if ln.startswith("## Red Flags")), None
    )
    if start is None:
        return 0
    count = 0
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        if _BULLET_RE.match(line):
            count += 1
    return count


@pytest.mark.parametrize(
    "name,expected",
    [pytest.param(n, c, id=n) for n, c in RED_FLAGS_COUNTS.items()],
)
def test_red_flags_bullet_counts(name, expected):
    actual = _red_flags_bullet_count(AGENT_SKILLS / name)
    assert actual == expected, (
        f"{name}: Red Flags section has {actual} bullets, plan table says {expected}"
    )


def test_using_agent_skills_red_flags_count_is_zero():
    # Excluded with reason: the FW source has no Red Flags section for this
    # meta-skill (plan DP-A8), so none may be invented here.
    assert _red_flags_bullet_count(AGENT_SKILLS / NO_RED_FLAGS_SKILL) == 0


# ---------------------------------------------------------------------------
# (f) DP-A3 copies byte-identical to their source owner file
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "owner,name,source_owner",
    [
        pytest.param(o, n, s, id=f"{o}/{n}<-{s}")
        for o, n, s in DP_A3_COPIES
    ],
)
def test_dp_a3_copies_byte_identical(owner, name, source_owner):
    copy_path = AGENT_SKILLS / owner / "references" / name
    source_path = AGENT_SKILLS / source_owner / "references" / name
    assert copy_path.is_file(), f"{_rel(copy_path)}: DP-A3 copy missing"
    assert source_path.is_file(), f"{_rel(source_path)}: DP-A3 source missing"
    copy_hash = hashlib.sha256(copy_path.read_bytes()).hexdigest()
    source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
    assert copy_hash == source_hash, (
        f"{owner}/references/{name} drifted from {source_owner}/references/{name} "
        f"(sha256 {copy_hash[:12]} != {source_hash[:12]})"
    )


# ---------------------------------------------------------------------------
# TDD control (plan DP-A9 intro: TDD references as an existence control;
# DECISION-A3 keeps the obra canonical skill and the FW TDD reference)
# ---------------------------------------------------------------------------

def test_tdd_canonical_reference_control_exists():
    assert (TDD_CANONICAL / "SKILL.md").is_file()
    assert (TDD_CANONICAL / "references" / "agent-skills-tdd.md").is_file()


# ---------------------------------------------------------------------------
# (g) Bare-sibling citations in references/*.md (C-DB-C9 mandate)
# ---------------------------------------------------------------------------

def _bare_sibling_violations(path: Path) -> list[str]:
    """Dangling bare-sibling citations in one references/*.md file.

    A backticked bare ``<name>.md`` token (optionally ``#anchored``) outside
    fences must resolve to a sibling file in the same ``references/`` dir,
    and an anchor must match a heading slug there. Unanchored tokens naming
    a PROJECT_FILE_MENTIONS user-project file are not sibling citations.
    """
    lines, _ = _outside_fence_lines(_read(path))
    violations: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
    for lineno, line in enumerate(lines, 1):
        for m in _BARE_MD_RE.finditer(line):
            name, anchor = m.group(1), m.group(2)
            if anchor is None and name in PROJECT_FILE_MENTIONS:
                continue
            target = path.parent / name
            token = m.group(0)
            if not target.is_file():
                violations.append(
                    f"{_rel(path)}:{lineno}: bare sibling citation {token} "
                    f"does not resolve to {_rel(target)}"
                )
            elif anchor and anchor[1:] not in anchor_cache.setdefault(
                target, _heading_anchors(_read(target))
            ):
                violations.append(
                    f"{_rel(path)}:{lineno}: bare sibling citation {token} — "
                    f"no heading in {_rel(target)} produces {anchor}"
                )
    return violations


def _reference_file_params():
    files = sorted(AGENT_SKILLS.glob("*/references/*.md"))
    return [pytest.param(p, id=_rel(p)) for p in files]


@pytest.mark.parametrize("ref_file", _reference_file_params())
def test_bare_sibling_citations_resolve(ref_file):
    violations = _bare_sibling_violations(ref_file)
    assert not violations, "dangling bare-sibling citations:\n" + "\n".join(violations)


def test_bare_sibling_helper_is_sensitive(tmp_path):
    """Fixture control for (g): the helper must flag a dead bare citation
    and a missing anchor, while sparing good citations, project-file
    mentions, and fenced examples. If this test ever passes vacuously the
    guard above it is not protecting anything."""
    refs = tmp_path / "some-skill" / "references"
    refs.mkdir(parents=True)
    (refs / "performance-checklist.md").write_text(
        "# Checklist\n\n## Caching Strategies\n\nbody\n", encoding="utf-8"
    )
    citing = refs / "consumer.md"
    citing.write_text(
        "good bare `performance-checklist.md`\n"
        "good anchored `performance-checklist.md#caching-strategies`\n"
        "dead bare `ghost-checklist.md`\n"
        "dead anchor `performance-checklist.md#no-such-heading`\n"
        "dead anchored `ghost-checklist.md#whatever`\n"
        "project file `README.md` is not a sibling citation\n"
        "```\n"
        "fenced example `ghost-checklist.md` is not a citation\n"
        "```\n",
        encoding="utf-8",
    )
    # _rel() is repo-relative; violations cite via the tmp path instead.
    violations = _bare_sibling_violations(citing)
    assert len(violations) == 3, violations
    joined = "\n".join(violations)
    assert "`ghost-checklist.md`" in joined  # dead bare (and dead anchored)
    assert "#no-such-heading" in joined  # missing anchor on a real sibling
    assert "caching-strategies" not in joined  # the good anchor is spared
    assert "README.md" not in joined  # project-file mention is spared
