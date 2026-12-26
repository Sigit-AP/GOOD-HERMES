"""CI enforcement of the skill authoring standards (AGENTS.md hardline).

Every bundled (skills/) and optional (optional-skills/) SKILL.md must satisfy
the programmatically-checkable subset of the authoring standards. Judgment
calls (tier placement, router-skill smell, prose quality) stay with review;
everything here is mechanical.

Pre-existing violations that need non-trivial content work are grandfathered
in the GRANDFATHER dict below. Do NOT add new entries for new skills — fix
the skill instead. Remove entries as the debt is paid down.
"""
import re
from pathlib import Path

import pytest
import hermes_yaml as yaml

from agent.skill_utils import SKILL_PROMPT_DESC_LIMIT
from tools.skill_linter import (
    RULE_DESCRIPTION_TRIGGER,
    RULE_EMPTY_SUBDIRECTORY,
    RULE_EXEMPTION_REFUSED,
    RULE_FRONTMATTER_YAML,
    RULE_MISSING_FRONTMATTER,
    RULE_MISSING_REQUIRED_SECTION,
    RULE_NON_KEBAB_CASE,
    RULE_NON_SPEC_FRONTMATTER_KEY,
    RULE_PERSONA_COMPOSITION,
    RULE_PERSONA_FRONTMATTER,
    RULE_SKILL_LINE_BUDGET,
    RULE_WORKFLOW_STEP,
    lint_skill,
)

REPO = Path(__file__).resolve().parents[2]
MARKETING = re.compile(
    r"\b(powerful|comprehensive|seamless|revolutionary|cutting-edge|state-of-the-art)\b",
    re.IGNORECASE,
)
MACHINE_LOCAL = re.compile(r"/home/(?!runner\b)[a-z0-9_-]+/|[A-Z]:\\+Users\\+(?!<)")
SHELL_FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})\s*(bash|sh|shell|zsh|console)\b", re.IGNORECASE)
# A line-continuation backslash must be the last character on its line: a
# comment after it voids the continuation and the flags below run as a
# separate command when the snippet is pasted (#113448).
CONTINUATION_THEN_COMMENT = re.compile(r"\\\s+#")

# ---------------------------------------------------------------------------
# Grandfathered pre-existing debt. Shrink this list; never grow it.
# ---------------------------------------------------------------------------
GRANDFATHER: dict[str, set[str]] = {
    # (empty — the Aug 2026 sweep cleared all mechanical violations)
}

def _skill_paths():
    return sorted(
        list(REPO.glob("skills/**/SKILL.md"))
        + list(REPO.glob("optional-skills/**/SKILL.md"))
    )

def _rel(p: Path) -> str:
    return str(p.parent.relative_to(REPO))

def _params():
    return [pytest.param(p, id=_rel(p)) for p in _skill_paths()]

def _grandfathered(p: Path, rule: str) -> bool:
    return rule in GRANDFATHER.get(_rel(p), set())

def _frontmatter(p: Path):
    content = p.read_text(encoding="utf-8")
    assert content.startswith("---"), f"{_rel(p)}: SKILL.md must start with ---"
    m = re.search(r"\n---\s*\n", content[3:])
    assert m, f"{_rel(p)}: unclosed frontmatter"
    fm = yaml.safe_load(content[3 : m.start() + 3])
    assert isinstance(fm, dict), f"{_rel(p)}: frontmatter must be a YAML mapping"
    return fm, content

ALL_SKILL_NAMES = None

def _all_names():
    global ALL_SKILL_NAMES
    if ALL_SKILL_NAMES is None:
        names = set()
        for p in _skill_paths():
            names.add(p.parent.name)
        ALL_SKILL_NAMES = names
    return ALL_SKILL_NAMES

def test_at_least_the_expected_population():
    # sanity: the globs actually find the trees (not a count snapshot)
    paths = _skill_paths()
    assert any("optional-skills" in str(p) for p in paths)
    assert any(str(p.parent).startswith(str(REPO / "skills")) for p in paths)

@pytest.mark.parametrize("p", _params())
def test_required_frontmatter_fields(p):
    fm, _ = _frontmatter(p)
    missing = [
        f
        for f in ("name", "description", "version", "author", "license", "platforms")
        if f not in fm
    ]
    if missing and not _grandfathered(p, "fields"):
        pytest.fail(f"{_rel(p)}: missing frontmatter fields: {missing}")
    hermes = (fm.get("metadata") or {}).get("hermes") or {}
    if not (hermes.get("tags") or fm.get("tags")) and not _grandfathered(p, "tags"):
        pytest.fail(f"{_rel(p)}: no tags (metadata.hermes.tags or top-level tags)")

@pytest.mark.parametrize("p", _params())
def test_name_matches_directory(p):
    fm, _ = _frontmatter(p)
    if fm.get("name") != p.parent.name and not _grandfathered(p, "name"):
        pytest.fail(
            f"{_rel(p)}: frontmatter name {fm.get('name')!r} != dir {p.parent.name!r}"
        )

@pytest.mark.parametrize("p", _params())
def test_description_hardline(p):
    fm, _ = _frontmatter(p)
    desc = str(fm.get("description") or "")
    if _grandfathered(p, "description"):
        return
    # The index's clip width: a shipped description over it would reach the prompt clipped.
    assert len(desc) <= SKILL_PROMPT_DESC_LIMIT, (
        f"{_rel(p)}: description {len(desc)} chars (hardline {SKILL_PROMPT_DESC_LIMIT})")
    assert desc.rstrip().endswith("."), f"{_rel(p)}: description must end with a period"
    m = MARKETING.search(desc)
    assert not m, f"{_rel(p)}: marketing word in description: {m.group(0)!r}"

@pytest.mark.parametrize("p", _params())
def test_related_skills_resolve(p):
    fm, _ = _frontmatter(p)
    hermes = (fm.get("metadata") or {}).get("hermes") or {}
    dangling = [
        rs for rs in (hermes.get("related_skills") or []) if rs not in _all_names()
    ]
    if dangling and not _grandfathered(p, "related"):
        pytest.fail(f"{_rel(p)}: dangling related_skills: {dangling}")

@pytest.mark.parametrize("p", _params())
def test_no_machine_local_paths(p):
    _, content = _frontmatter(p)
    m = MACHINE_LOCAL.search(content)
    if m and not _grandfathered(p, "paths"):
        pytest.fail(f"{_rel(p)}: machine-local path {m.group(0)!r}")

@pytest.mark.parametrize("p", _params())
def test_size_limit(p):
    _, content = _frontmatter(p)
    if len(content) > 100_000 and not _grandfathered(p, "size"):
        pytest.fail(
            f"{_rel(p)}: {len(content)} chars > 100k — split into references/"
        )

def _shell_fence_lines(content: str):
    """Yield (lineno, line) for every line inside a fenced bash/sh block."""
    fence = None
    for i, line in enumerate(content.splitlines(), 1):
        if fence is None:
            m = SHELL_FENCE_OPEN.match(line)
            if m:
                fence = m.group(1)
            continue
        if line.strip().startswith(fence):
            fence = None
            continue
        yield i, line

@pytest.mark.parametrize("p", _params())
def test_shell_snippets_paste_safe(p):
    _, content = _frontmatter(p)
    bad = [
        f"{_rel(p)}/SKILL.md:{i}: {line.strip()}"
        for i, line in _shell_fence_lines(content)
        if CONTINUATION_THEN_COMMENT.search(line)
    ]
    assert not bad, (
        "comment after a line-continuation backslash breaks the pasted command; "
        "move the note above the whole command:\n" + "\n".join(bad)
    )

# ---------------------------------------------------------------------------
# C6 promotion (DP-C): only the C5 shadow rule with zero violations on the
# recount is blocking here. The other C5 families (description-trigger,
# missing-required-section, non-spec-frontmatter-key, non-kebab-case,
# skill-line-budget) remain advisory in tools.skill_linter until their counts
# reach zero. Rule id and logic are imported from tools.skill_linter
# (single source); no GRANDFATHER entry is added for this rule.
# ---------------------------------------------------------------------------

def _empty_subdirectory_findings(p: Path):
    return [f for f in lint_skill(p) if f.rule == RULE_EMPTY_SUBDIRECTORY]

@pytest.mark.parametrize("p", _params())
def test_no_empty_subdirectories(p):
    if _grandfathered(p, RULE_EMPTY_SUBDIRECTORY):
        return
    bad = [f.message for f in _empty_subdirectory_findings(p)]
    assert not bad, (
        f"{_rel(p)}: empty subdirectory ({RULE_EMPTY_SUBDIRECTORY}):\n"
        + "\n".join(bad)
    )

def test_no_empty_subdirectories_catches_fixture(tmp_path):
    # Sensitivity (fixture, not a mutation of the real tree): the same helper
    # the parametrized walker uses must flag a synthetic empty subdir, and
    # must not flag a populated one.
    def _write_skill(skill_dir: Path) -> Path:
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\n"
            f"name: {skill_dir.name}\n"
            "description: Use when a fixture skill needs a layout check.\n"
            "version: 1.0.0\n"
            "author: Hermes Agent\n"
            "license: MIT\n"
            "metadata:\n"
            "  hermes:\n"
            "    tags: [fixture]\n"
            "    related_skills: []\n"
            "---\n\n# Fixture\n\n## Overview\nFixture.\n",
            encoding="utf-8",
        )
        return skill_dir / "SKILL.md"

    dirty_md = _write_skill(tmp_path / "fixture-skill")
    (tmp_path / "fixture-skill" / "scripts").mkdir()
    dirty = _empty_subdirectory_findings(dirty_md)
    assert [f.rule for f in dirty] == [RULE_EMPTY_SUBDIRECTORY]
    assert any("scripts" in f.message for f in dirty)

    clean_md = _write_skill(tmp_path / "clean-skill")
    refs = tmp_path / "clean-skill" / "references"
    refs.mkdir()
    (refs / "guide.md").write_text("# Guide\n", encoding="utf-8")
    assert _empty_subdirectory_findings(clean_md) == []


# FIX-8 (GAS-G15) promotion: persona shape measured 0 violations over the
# bundled personas, so both persona rules block here under the same C6
# pattern (rule id + logic imported from tools.skill_linter, single source).

_PERSONA_RULES = (RULE_PERSONA_FRONTMATTER, RULE_PERSONA_COMPOSITION)


def _persona_findings(p: Path):
    return [f for f in lint_skill(p) if f.rule in _PERSONA_RULES]


@pytest.mark.parametrize("p", _params())
def test_personas_wellformed(p):
    if _grandfathered(p, RULE_PERSONA_FRONTMATTER) or _grandfathered(p, RULE_PERSONA_COMPOSITION):
        return
    bad = [f.message for f in _persona_findings(p)]
    assert not bad, (
        f"{_rel(p)}: persona shape violation:\n" + "\n".join(bad)
    )


def test_persona_lint_catches_fixture(tmp_path):
    def _write_skill_with_persona(skill_dir: Path, persona_text: str) -> Path:
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\n"
            f"name: {skill_dir.name}\n"
            "description: Use when a fixture skill needs a persona check.\n"
            "version: 1.0.0\n"
            "author: Hermes Agent\n"
            "license: MIT\n"
            "metadata:\n"
            "  hermes:\n"
            "    tags: [fixture]\n"
            "    related_skills: []\n"
            "---\n\n# Fixture\n\n## Overview\nFixture.\n",
            encoding="utf-8",
        )
        refs = skill_dir / "references"
        refs.mkdir()
        (refs / "persona-code-reviewer.md").write_text(persona_text, encoding="utf-8")
        return skill_dir / "SKILL.md"

    dirty = _write_skill_with_persona(
        tmp_path / "dirty-skill",
        "---\nname: wrong-name\n---\n\n# Reviewer\n\n## Rules\nBe strict.\n",
    )
    found = _persona_findings(dirty)
    assert {f.rule for f in found} == {RULE_PERSONA_FRONTMATTER, RULE_PERSONA_COMPOSITION}

    clean = _write_skill_with_persona(
        tmp_path / "clean-skill",
        "---\nname: code-reviewer\ndescription: Reviews code.\n---\n\n"
        "# Reviewer\n\n## Rules\nBe strict.\n\n## Composition\nDelegate checks.\n",
    )
    assert _persona_findings(clean) == []


# C1.2 (GAS-G01) shadow-family promotion: rules verified at 0 violations on
# their target population promote from shadow WARNINGs to blocking CI checks
# here (single source of truth in tools.skill_linter; legacy debt outside
# agent-skills stays isolated rather than hidden).

_GLOBAL_PROMOTED_RULES = frozenset({
    RULE_DESCRIPTION_TRIGGER,
    RULE_MISSING_FRONTMATTER,
    RULE_FRONTMATTER_YAML,
    RULE_WORKFLOW_STEP,
    RULE_EXEMPTION_REFUSED,
})
_AGENT_SKILLS_STRICT_RULES = frozenset({
    RULE_NON_SPEC_FRONTMATTER_KEY,
    RULE_MISSING_REQUIRED_SECTION,
    RULE_SKILL_LINE_BUDGET,
})


def _agent_skills_params():
    return [
        pytest.param(p, id=_rel(p))
        for p in sorted(REPO.glob("skills/agent-skills/*/SKILL.md"))
    ]


@pytest.mark.parametrize("p", _params())
def test_promoted_global_shadow_rules(p):
    findings = [
        f for f in lint_skill(p)
        if f.rule in _GLOBAL_PROMOTED_RULES and not _grandfathered(p, f.rule)
    ]
    if str(p.relative_to(REPO)).replace("\\", "/").startswith("skills/"):
        findings.extend(
            f for f in lint_skill(p)
            if f.rule == RULE_NON_KEBAB_CASE and not _grandfathered(p, f.rule)
        )
    assert not findings, (
        f"{_rel(p)}: promoted shadow lint violation:\n"
        + "\n".join(f"[{f.rule}] {f.message}" for f in findings)
    )


@pytest.mark.parametrize("p", _agent_skills_params())
def test_agent_skills_pack_strict_lint_rules(p):
    findings = [
        f for f in lint_skill(p)
        if f.rule in _AGENT_SKILLS_STRICT_RULES and not _grandfathered(p, f.rule)
    ]
    assert not findings, (
        f"{_rel(p)}: agent-skills strict lint violation:\n"
        + "\n".join(f"[{f.rule}] {f.message}" for f in findings)
    )


def test_promoted_shadow_rules_catch_fixtures(tmp_path):
    """Negative + positive controls proving every promoted C1.2 rule fires."""
    bad_dir = tmp_path / "Bad_Skill"
    bad_dir.mkdir()
    bad_md = bad_dir / "SKILL.md"
    bad_md.write_text(
        "---\n"
        "name: Bad_Skill\n"
        "description: Runs a thing without a trigger clause.\n"
        "type: meta\n"
        "foreign_key: nope\n"
        "---\n\n"
        "# Bad Skill\n\n"
        "## The Demo Workflow\n\n"
        "1. CHECK \u2192 verify inputs\n"
        "2. FIX \u2192 apply change\n"
        + ("line\n" * 510),
        encoding="utf-8",
    )
    fired = {f.rule for f in lint_skill(bad_md)}
    for expected in (
        RULE_DESCRIPTION_TRIGGER,
        RULE_EXEMPTION_REFUSED,
        RULE_NON_SPEC_FRONTMATTER_KEY,
        RULE_NON_KEBAB_CASE,
        RULE_MISSING_REQUIRED_SECTION,
        RULE_WORKFLOW_STEP,
        RULE_SKILL_LINE_BUDGET,
    ):
        assert expected in fired, f"expected {expected} in {fired}"

    yaml_dir = tmp_path / "yaml-broken"
    yaml_dir.mkdir()
    yaml_md = yaml_dir / "SKILL.md"
    yaml_md.write_text("---\nname: [unclosed\n---\n# Broken\n", encoding="utf-8")
    assert RULE_FRONTMATTER_YAML in {f.rule for f in lint_skill(yaml_md)}

    nofm_dir = tmp_path / "no-fm"
    nofm_dir.mkdir()
    nofm_md = nofm_dir / "SKILL.md"
    nofm_md.write_text("# No Frontmatter\n", encoding="utf-8")
    assert RULE_MISSING_FRONTMATTER in {f.rule for f in lint_skill(nofm_md)}

    good_dir = tmp_path / "clean-promoted"
    good_dir.mkdir()
    good_md = good_dir / "SKILL.md"
    good_md.write_text(
        "---\n"
        "name: clean-promoted\n"
        "description: Use when testing promoted shadow rules.\n"
        "version: 1.0.0\n"
        "author: Hermes Agent\n"
        "license: MIT\n"
        "platforms: [linux, macos, windows]\n"
        "metadata:\n"
        "  hermes:\n"
        "    tags: [fixture]\n"
        "---\n\n"
        "# Clean Promoted\n\n"
        "## Overview\nClean.\n\n"
        "## When to Use\nTesting.\n\n"
        "## Common Rationalizations\nNone.\n\n"
        "## Red Flags\n- None\n\n"
        "## Verification\n- Checked\n",
        encoding="utf-8",
    )
    all_promoted = _GLOBAL_PROMOTED_RULES | _AGENT_SKILLS_STRICT_RULES | {RULE_NON_KEBAB_CASE}
    assert [f for f in lint_skill(good_md) if f.rule in all_promoted] == []
