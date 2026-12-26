"""Tests for tools/skill_linter.py — the advisory SKILL.md convention linter."""

from pathlib import Path

import pytest

from tools.skill_linter import (
    ERROR,
    WARNING,
    lint_content,
    lint_skill,
)


def test_fenced_examples_cannot_supply_required_headings_or_prose_warnings():
    for opening, middle, ending in [
        ("~~~md", "```", "~~~"),
        ("````md", "```", "````"),
        ("- item\n  1. nested\n     ~~~", "text", "     ~~~"),
        ("- item\n  - child\n\t```", "text", "\t```"),
        ("```md", "text", ""),
    ]:
        snippet = f"{opening}\n{middle}\n## Overview\n`grep`\n{ending}"
        findings = lint_content(CLEAN.replace("## Overview", snippet))
        assert any(f.rule == "missing-required-section" and "Overview" in f.message
                   for f in findings), opening
        assert not any(f.rule == "shell-utility-reference" for f in findings), opening


def test_indented_examples_and_inline_markers_do_not_hide_following_headings():
    for prefix in ("    ```", "\t~~~", "```js``` is inline", "- list\n\nend\n    ~~~"):
        content = CLEAN.replace("## Overview", prefix + "\n## Overview").replace("\n", "\r\n")
        assert not any(f.rule == "missing-required-section" for f in lint_content(content)), prefix

# A clean, peer-shaped SKILL.md that should produce zero findings. Since C5
# it also carries a "Use when" trigger and all five FW required sections, so
# the clean baseline stays clean under the shadow parity rules.
CLEAN_DESC = "Use when searching arXiv by keyword or ID."
CLEAN = """---
name: my-skill
description: Use when searching arXiv by keyword or ID.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [arxiv, research]
    related_skills: []
---

# My Skill

## Overview
Does a thing.

## When to Use
- When the user wants X.

## Common Rationalizations
- Skipping the search is fine.

## Red Flags
- Guessing an ID instead of searching.

## Verification
- The result set matches the query.

## Procedure
1. Use `read_file` to load it.
"""


def _rules(findings):
    return {f.rule for f in findings}


def test_clean_skill_has_no_findings():
    assert lint_content(CLEAN) == []


def test_description_too_long_is_warning():
    long_desc = "x" * 80
    content = CLEAN.replace(CLEAN_DESC, long_desc)
    findings = lint_content(content)
    assert "description-length" in _rules(findings)
    assert all(f.severity == WARNING for f in findings)


def test_marketing_words_flagged():
    content = CLEAN.replace(
        CLEAN_DESC,
        "A powerful comprehensive tool.",
    )
    findings = lint_content(content)
    assert "description-marketing" in _rules(findings)


def test_shell_utility_reference_in_prose_flagged():
    content = CLEAN.replace("Use `read_file` to load it.", "Use `grep` to find it.")
    findings = lint_content(content)
    assert "shell-utility-reference" in _rules(findings)


def test_shell_utility_inside_code_block_not_flagged():
    # A fenced code block legitimately shows grep; prose check must skip it.
    content = CLEAN + "\n```bash\ngrep -r foo .\n```\n"
    findings = lint_content(content)
    assert "shell-utility-reference" not in _rules(findings)


def test_missing_metadata_block_warns():
    content = """---
name: bare-skill
description: Does a thing briefly.
---

# Bare Skill

## When to Use
- now
"""
    findings = lint_content(content)
    rules = _rules(findings)
    assert "missing-metadata" in rules


def test_missing_when_to_use_section_warns():
    content = CLEAN.replace("## When to Use\n- When the user wants X.\n", "")
    findings = lint_content(content)
    # C5(b) supersedes the legacy single-section 'missing-section' rule.
    assert "missing-required-section" in _rules(findings)
    assert "missing-section" not in _rules(findings)


def test_bad_name_format_is_error():
    content = CLEAN.replace("name: my-skill", "name: My_Skill!")
    findings = lint_content(content)
    assert "name-format" in _rules(findings)
    assert any(f.severity == ERROR for f in findings)


def test_name_dir_mismatch_is_error(tmp_path):
    skill_dir = tmp_path / "actual-dir"
    skill_dir.mkdir()
    findings = lint_content(CLEAN, skill_dir=skill_dir)  # name is my-skill
    assert "name-dir-mismatch" in _rules(findings)
    assert any(f.severity == ERROR for f in findings)


def test_dangling_reference_link_flagged(tmp_path):
    skill_dir = tmp_path / "my-skill"
    skill_dir.mkdir()
    content = CLEAN + "\nSee references/missing.md for detail.\n"
    findings = lint_content(content, skill_dir=skill_dir)
    assert "dangling-reference" in _rules(findings)


def test_present_reference_link_not_flagged(tmp_path):
    skill_dir = tmp_path / "my-skill"
    (skill_dir / "references").mkdir(parents=True)
    (skill_dir / "references" / "detail.md").write_text("x")
    content = CLEAN + "\nSee references/detail.md for detail.\n"
    findings = lint_content(content, skill_dir=skill_dir)
    assert "dangling-reference" not in _rules(findings)


def test_cwd_relative_and_write_template_paths_not_flagged(tmp_path):
    # ./assets/… are cwd-relative runtime paths (user inputs/outputs), and
    # NN-ref-{slug} is a write template — neither is a skill-owned reference.
    skill_dir = tmp_path / "my-skill"
    skill_dir.mkdir()
    content = CLEAN + (
        "\nRun `--lyrics=./assets/lyrics.txt --save_path=./assets/output.mp3`, "
        "or `Path(\"./templates/firm-template.pptx\")` if present. "
        "Record it in `{output-dir}/references/NN-ref-{slug}.md`.\n"
    )
    findings = lint_content(content, skill_dir=skill_dir)
    assert "dangling-reference" not in _rules(findings)


def test_dangling_cwd_skip_requires_token_boundary(tmp_path):
    # ``x./assets/…`` / ``../assets/…`` are NOT plain ./ cwd-relative paths —
    # the skip must not fire (checker C-dangling F1).
    skill_dir = tmp_path / "my-skill"
    skill_dir.mkdir()
    for text in ("Load x./assets/ghost.bin now.", "Load ../assets/ghost.bin now."):
        findings = lint_content(CLEAN + "\n" + text + "\n", skill_dir=skill_dir)
        assert "dangling-reference" in _rules(findings), text


def test_posix_primitive_without_platforms_warns(tmp_path):
    skill_dir = tmp_path / "my-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "scripts" / "run.py").write_text("import fcntl\nfcntl.flock(1, 2)\n")
    findings = lint_content(CLEAN, skill_dir=skill_dir)
    assert "platforms-gating" in _rules(findings)


def test_posix_primitive_with_platforms_ok(tmp_path):
    skill_dir = tmp_path / "my-skill"
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "scripts" / "run.py").write_text("import fcntl\n")
    content = CLEAN.replace(
        "version: 1.0.0", "version: 1.0.0\nplatforms: [linux, macos]"
    )
    findings = lint_content(content, skill_dir=skill_dir)
    assert "platforms-gating" not in _rules(findings)


def test_forbidden_file_flagged(tmp_path):
    skill_dir = tmp_path / "my-skill"
    skill_dir.mkdir()
    (skill_dir / "README.md").write_text("# readme")
    findings = lint_content(CLEAN, skill_dir=skill_dir)
    assert "forbidden-file" in _rules(findings)


def test_invalid_platforms_value_warns():
    content = CLEAN.replace(
        "version: 1.0.0", "version: 1.0.0\nplatforms: [linux, solaris]"
    )
    findings = lint_content(content)
    assert "platforms-value" in _rules(findings)


def test_missing_name_and_description_are_errors():
    content = CLEAN.replace("name: my-skill\n", "").replace(
        f"description: {CLEAN_DESC}\n", "")
    findings = lint_content(content)
    errors = {f.rule for f in findings if f.severity == ERROR}
    assert {"missing-name", "missing-description"} <= errors


def test_self_declared_exemption_controls(tmp_path):
    sections = "\n".join([
        "## Overview", "x", "## When to Use", "x", "## Common Rationalizations", "x",
        "## Red Flags", "x", "## Verification", "x", ""])

    def content(name, extra):
        fm = f"---\nname: {name}\ndescription: Routes work. Use when choosing.\n{extra}---\n"
        return fm + "\n" + sections

    allowlisted = tmp_path / "using-agent-skills"
    allowlisted.mkdir()
    ok = lint_content(content("using-agent-skills", "type: meta\n"), skill_dir=allowlisted)
    assert [f for f in ok if f.rule == "exemption-refused"] == []
    assert [f for f in ok if f.rule == "missing-required-section"] == []

    alpha = tmp_path / "alpha"
    alpha.mkdir()
    for extra in ("type: meta\n", "exempt: sections\n"):
        refused = [f for f in lint_content(content("alpha", extra), skill_dir=alpha)
                   if f.rule == "exemption-refused"]
        assert len(refused) == 1 and refused[0].severity == ERROR, extra


def test_unclosed_frontmatter_block_is_reported_once():
    content = "---\nname: my-skill\ndescription: Use when testing.\n"
    findings = lint_content(content)
    assert [f.rule for f in findings] == ["missing-frontmatter"]
    assert findings[0].severity == ERROR


def test_lint_skill_reads_from_disk(tmp_path):
    skill_dir = tmp_path / "my-skill"
    skill_dir.mkdir()
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(CLEAN)
    findings = lint_skill(skill_md)
    assert findings == []


def test_author_caps_warned():
    content = CLEAN.replace("author: Hermes Agent", "author: hermes agent")
    findings = lint_content(content)
    assert "author-caps" in _rules(findings)


def test_incident_log_shape_flagged_and_rule_shape_not():
    # A body narrating incidents by PR number is a log, not a lesson; the same lesson stated as a
    # rule + why with no numbers passes. Density-gated so one citation in a long body is fine.
    log = CLEAN.replace(
        "1. Use `read_file` to load it.",
        "In #12345 the watcher died; #23456 was the same; see PR #34567 and issue #45678 for the fix.",
    )
    rule = CLEAN.replace(
        "1. Use `read_file` to load it.",
        "Launch the watcher from a directory that outlives the watch; a deleted cwd reads as a stall.",
    )
    assert "incident-log-shape" in _rules(lint_content(log))
    assert "incident-log-shape" not in _rules(lint_content(rule))


def test_incident_log_shape_ignores_numeric_hex_colors():
    # Bare 6-digit tokens are hex colors (palette tables), not issue refs;
    # explicit PR/issue forms remain counted at 6 digits.
    palette = CLEAN.replace(
        "1. Use `read_file` to load it.",
        "| c-teal | #E1F5EE | #9FE1CB | #085041 | #04342C |\n"
        "| c-gray | #F1EFE8 | #888780 | #444441 | #2C2C2A |\n"
        "| c-red | #FCEBEB | #F09595 | #A32D2D | #501313 |",
    )
    assert "incident-log-shape" not in _rules(lint_content(palette))


def test_references_sprawl_flagged_above_cap(tmp_path):
    from tools.skill_linter import _MAX_REFERENCE_FILES
    skill_dir = tmp_path / "my-skill"
    refs = skill_dir / "references"
    refs.mkdir(parents=True)
    for i in range(_MAX_REFERENCE_FILES + 1):
        (refs / f"note-{i}.md").write_text("x")
    (skill_dir / "SKILL.md").write_text(CLEAN)
    assert "references-sprawl" in _rules(lint_skill(skill_dir / "SKILL.md"))
    (refs / f"note-{_MAX_REFERENCE_FILES}.md").unlink()
    assert "references-sprawl" not in _rules(lint_skill(skill_dir / "SKILL.md"))


def test_oversized_body_flagged_above_budget_and_not_below():
    # skill_view loads SKILL.md whole and it rides in context for the rest of the session, so the
    # body has a soft budget. Threshold-relative on purpose: the number is a calibration, not a
    # contract. The finding names the size so the author sees how far over they are.
    from tools.skill_linter import _BODY_SOFT_BUDGET_CHARS
    filler = "- Prefer the native tool; the shell path loses the structured result.\n"
    over = CLEAN + filler * (_BODY_SOFT_BUDGET_CHARS // len(filler) + 1)
    under = CLEAN + filler * (_BODY_SOFT_BUDGET_CHARS // len(filler) // 2)
    found = [f for f in lint_content(over) if f.rule == "oversized-body"]
    assert found and found[0].severity == WARNING
    assert "oversized-body" not in _rules(lint_content(under))


# --- C5 shadow parity families (a)-(f) ---

def test_description_without_trigger_warns():
    content = CLEAN.replace(
        CLEAN_DESC, "Search arXiv papers by keyword, author, or ID.")
    found = [f for f in lint_content(content) if f.rule == "description-trigger"]
    assert found and found[0].severity == WARNING


def test_description_negated_trigger_only_warns():
    content = CLEAN.replace(CLEAN_DESC, "Do not use when searching arXiv.")
    assert "description-trigger" in _rules(lint_content(content))
    content2 = CLEAN.replace(CLEAN_DESC, "Never use before searching arXiv.")
    assert "description-trigger" in _rules(lint_content(content2))


def test_description_negated_plus_positive_trigger_ok():
    content = CLEAN.replace(
        CLEAN_DESC, "Do not use when bored. Use when searching arXiv.")
    assert "description-trigger" not in _rules(lint_content(content))


def test_missing_required_sections_warn_per_section():
    content = CLEAN.replace("## Red Flags\n- Guessing an ID instead of searching.\n\n", "")
    content = content.replace("## Verification\n- The result set matches the query.\n\n", "")
    found = [f for f in lint_content(content) if f.rule == "missing-required-section"]
    assert len(found) == 2
    assert all(f.severity == WARNING for f in found)
    joined = " ".join(f.message for f in found)
    assert "Red Flags" in joined and "Verification" in joined


def test_section_exemption_is_validator_owned_for_meta_skill(tmp_path):
    from tools.skill_linter import SECTION_EXEMPT_SKILLS
    assert "using-agent-skills" in SECTION_EXEMPT_SKILLS
    sparse = CLEAN.replace("## Overview\nDoes a thing.\n\n", "")
    sparse = sparse.replace("## Common Rationalizations\n- Skipping the search is fine.\n\n", "")
    sparse = sparse.replace("## Red Flags\n- Guessing an ID instead of searching.\n\n", "")
    sparse = sparse.replace("## Verification\n- The result set matches the query.\n\n", "")
    # Exempt by directory name (walker/lint_skill path).
    meta_dir = tmp_path / "using-agent-skills"
    meta_dir.mkdir()
    assert "missing-required-section" not in _rules(
        lint_content(sparse, skill_dir=meta_dir))
    # Exempt by frontmatter name on the content-only create path.
    named = sparse.replace("name: my-skill", "name: using-agent-skills")
    assert "missing-required-section" not in _rules(lint_content(named))
    # Control: the same sparse content under a non-exempt identity warns.
    other_dir = tmp_path / "my-skill"
    other_dir.mkdir()
    assert "missing-required-section" in _rules(
        lint_content(sparse, skill_dir=other_dir))


def test_non_spec_frontmatter_key_warns_and_d_keys_do_not():
    content = CLEAN.replace("version: 1.0.0", "version: 1.0.0\nmodel-hint: turbo")
    found = [f for f in lint_content(content)
             if f.rule == "non-spec-frontmatter-key"]
    assert found and found[0].severity == WARNING
    assert "model-hint" in found[0].message
    # D walker-required keys (version/author/platforms) are allowed: CLEAN
    # carries version+author and stays clean, and platforms adds no finding.
    with_platforms = CLEAN.replace(
        "version: 1.0.0", "version: 1.0.0\nplatforms: [linux, macos]")
    assert "non-spec-frontmatter-key" not in _rules(lint_content(with_platforms))


def test_non_kebab_directory_and_supporting_file_warn(tmp_path):
    bad_dir = tmp_path / "My_Skill"
    (bad_dir / "references").mkdir(parents=True)
    (bad_dir / "references" / "Bad_Name.md").write_text("x")
    (bad_dir / "references" / "good-name.md").write_text("x")
    findings = lint_content(CLEAN, skill_dir=bad_dir)
    found = [f for f in findings if f.rule == "non-kebab-case"]
    assert len(found) == 2
    assert all(f.severity == WARNING for f in found)


def test_empty_subdirectory_warns_and_nonempty_does_not(tmp_path):
    skill_dir = tmp_path / "my-skill"
    (skill_dir / "references").mkdir(parents=True)
    (skill_dir / "references" / "detail.md").write_text("x")
    (skill_dir / "empty-dir").mkdir()
    (skill_dir / "nested-empty").mkdir()
    found = [f for f in lint_content(CLEAN, skill_dir=skill_dir)
             if f.rule == "empty-subdirectory"]
    assert {f.message.split("'")[1] for f in found} == {
        "empty-dir/", "nested-empty/"}
    assert all(f.severity == WARNING for f in found)


def test_skill_line_budget_warns_over_500_lines():
    over = CLEAN + "- detail line\n" * 600
    found = [f for f in lint_content(over) if f.rule == "skill-line-budget"]
    assert found and found[0].severity == WARNING
    assert "skill-line-budget" not in _rules(lint_content(CLEAN))


def test_shadow_report_harness(tmp_path):
    import json as _json

    from tools.skill_linter import build_shadow_report, main
    # Mini-population: one violating skill, one exempt sparse meta-skill.
    bad = tmp_path / "skills" / "bad-skill"
    bad.mkdir(parents=True)
    (bad / "SKILL.md").write_text(
        CLEAN.replace(CLEAN_DESC, "Search arXiv papers by keyword.")
        .replace("## Verification\n- The result set matches the query.\n\n", ""))
    meta = tmp_path / "skills" / "using-agent-skills"
    meta.mkdir(parents=True)
    (meta / "SKILL.md").write_text(
        CLEAN.replace("name: my-skill", "name: using-agent-skills")
        .replace("## Overview\nDoes a thing.\n\n", "")
        .replace("## Common Rationalizations\n- Skipping the search is fine.\n\n", "")
        .replace("## Red Flags\n- Guessing an ID instead of searching.\n\n", "")
        .replace("## Verification\n- The result set matches the query.\n\n", ""))

    report = build_shadow_report(tmp_path)
    assert report["population"] == 2
    trigger = report["by_rule"]["description-trigger"]
    assert trigger["count"] == 1
    assert trigger["files"] == ["skills/bad-skill/SKILL.md"]
    section_files = report["by_rule"]["missing-required-section"]["files"]
    assert section_files == ["skills/bad-skill/SKILL.md"]

    # The named CLI harness writes the same shape and exits 0 (shadow).
    # main() derives root from __file__; point it at the mini-population.
    out = tmp_path / "report.json"
    import tools.skill_linter as linter_mod
    orig = linter_mod.__file__
    try:
        linter_mod.__file__ = str(tmp_path / "tools" / "skill_linter.py")
        assert main(["--report-json", str(out)]) == 0
    finally:
        linter_mod.__file__ = orig
    data = _json.loads(out.read_text(encoding="utf-8"))
    assert data["population"] == 2
    assert data["by_rule"]["description-trigger"]["count"] == 1


# ── FIX-8 / GAS-G15+G16: persona shape (FW lintPersona, D layout) ──

from tools.skill_linter import RULE_PERSONA_COMPOSITION, RULE_PERSONA_FRONTMATTER


def _lint_persona_tree(tmp_path, persona_text: str, filename: str = "persona-code-reviewer.md"):
    skill_dir = tmp_path / "my-skill"
    (skill_dir / "references").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(CLEAN, encoding="utf-8")
    (skill_dir / "references" / filename).write_text(persona_text, encoding="utf-8")
    findings = lint_skill(skill_dir / "SKILL.md")
    return [f for f in findings if f.rule in (RULE_PERSONA_FRONTMATTER, RULE_PERSONA_COMPOSITION)]


_GOOD_PERSONA = """# code-reviewer.md

---
name: code-reviewer
description: Reviews code across five axes.
---

# Senior Code Reviewer

## Rules
Be strict.

## Composition
Delegate checks.
"""


def test_persona_wellformed_passes(tmp_path):
    assert _lint_persona_tree(tmp_path, _GOOD_PERSONA) == []


def test_missing_persona_frontmatter_does_not_cascade_into_heading_errors(tmp_path):
    found = _lint_persona_tree(tmp_path, "# Persona\n\n## Rules\n")
    assert [f.rule for f in found] == [RULE_PERSONA_FRONTMATTER]


def test_persona_composition_ignores_case_spaces_and_following_example(tmp_path):
    text = _GOOD_PERSONA.replace("## Composition", "## composition   ")
    assert _lint_persona_tree(tmp_path, text + "\n```markdown\n## Review\n```\n") == []


@pytest.mark.parametrize("description", [
    '"unterminated',
    "'don't do X'",
    "Reviews: code",
    "`review` code",
    "true",
    "[review, code]",
])
def test_persona_invalid_yaml_or_nontext_description_is_reported(tmp_path, description):
    content = _GOOD_PERSONA.replace("Reviews code across five axes.", description)
    found = _lint_persona_tree(tmp_path, content)
    assert any(f.rule == RULE_PERSONA_FRONTMATTER for f in found)


def test_persona_valid_yaml_spacing_and_quoted_colon_are_accepted(tmp_path):
    content = _GOOD_PERSONA.replace("name:", "name :").replace(
        "description: Reviews code across five axes.", 'description : "Reviews: code"'
    )
    assert _lint_persona_tree(tmp_path, content) == []


def test_persona_read_failure_is_not_a_clean_lint(tmp_path, monkeypatch):
    read_text = Path.read_text

    def fail_persona(path, *args, **kwargs):
        if path.name == "persona-code-reviewer.md":
            raise PermissionError("fixture denied")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_persona)
    found = _lint_persona_tree(tmp_path, _GOOD_PERSONA)
    assert any(f.rule == RULE_PERSONA_FRONTMATTER and "read" in f.message for f in found)


def test_persona_name_mismatch_fails(tmp_path):
    bad = _GOOD_PERSONA.replace("name: code-reviewer", "name: someone-else")
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_FRONTMATTER]


def test_persona_missing_description_fails(tmp_path):
    bad = _GOOD_PERSONA.replace("description: Reviews code across five axes.\n", "")
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_FRONTMATTER]


def test_persona_missing_composition_fails(tmp_path):
    bad = _GOOD_PERSONA.replace("## Composition\nDelegate checks.\n", "")
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_COMPOSITION]


def test_persona_composition_must_be_last(tmp_path):
    bad = _GOOD_PERSONA + "\n## Appendix\nExtra.\n"
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_COMPOSITION]


def test_persona_composition_inside_fence_does_not_count(tmp_path):
    bad = _GOOD_PERSONA.replace(
        "## Composition\nDelegate checks.\n",
        "```markdown\n## Composition\n```\n",
    )
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_COMPOSITION]


# ── C-FIX-8 follow-up (F1/F3a): tilde/unclosed fences + unclosed frontmatter ──


def test_persona_unclosed_frontmatter_fails(tmp_path):
    # Opening --- with no closing ---: explicit persona-frontmatter finding
    # (exactly one), not name/description swept to EOF.
    bad = _GOOD_PERSONA.replace(
        "description: Reviews code across five axes.\n---\n",
        "description: Reviews code across five axes.\n")
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_FRONTMATTER]
    assert "unclosed" in found[0].message


def test_persona_composition_inside_tilde_fence_does_not_count(tmp_path):
    bad = _GOOD_PERSONA.replace(
        "## Composition\nDelegate checks.\n",
        "~~~markdown\n## Composition\n~~~\n",
    )
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_COMPOSITION]


def test_persona_composition_inside_unclosed_fence_does_not_count(tmp_path):
    bad = _GOOD_PERSONA.replace(
        "## Composition\nDelegate checks.\n",
        "```markdown\n## Composition\n",
    )
    found = _lint_persona_tree(tmp_path, bad)
    assert [f.rule for f in found] == [RULE_PERSONA_COMPOSITION]


def test_persona_real_composition_after_tilde_fence_passes(tmp_path):
    # A closed ~~~ block must not swallow the real Composition heading.
    good = _GOOD_PERSONA.replace(
        "## Composition\nDelegate checks.\n",
        "~~~\n## Example\n~~~\n\n## Composition\nDelegate checks.\n",
    )
    assert _lint_persona_tree(tmp_path, good) == []
