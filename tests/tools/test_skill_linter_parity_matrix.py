"""Per-case parity matrix for the 93 FW ``skill-lint-test.js`` cases (U25).

Each collected test maps one-to-one to a registered case in the read-only
framework source ``scripts/lib/skill-lint-test.js``. Adaptations to the D
contract are deliberate and recorded in the U25 report:

- D keeps the C5 parity rules advisory WARNINGs in shadow mode; structural
  errors (name format/match, missing frontmatter, invalid YAML) are ERRORs.
- D validates the skill directory through ``skill_dir=...`` rather than a
  bare ``dirName`` argument, and persona files live under ``references/``.
- D uses the shared safe YAML loader instead of the source's line regexes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import skill_linter as sl


def _with_all_sections(frontmatter: str) -> str:
    return "\n".join([
        frontmatter,
        "",
        "## Overview",
        "x",
        "## When to Use",
        "x",
        "## Common Rationalizations",
        "x",
        "## Red Flags",
        "x",
        "## Verification",
        "x",
        "",
    ])


VALID_FRONTMATTER = "\n".join([
    "---",
    "name: alpha",
    "description: Designs alphas. Use when building one.",
    "---",
])

CLEAN_ALPHA = """---
name: alpha
description: Designs alphas. Use when building one.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [alpha]
    related_skills: []
---

# Alpha

## Overview
Does a thing.

## When to Use
- When the user wants X.

## Common Rationalizations
- Skipping the check is fine.

## Red Flags
- Guessing instead of checking.

## Verification
- The result matches the query.
"""


def _lint(tmp_path, dir_name: str, content: str):
    d = tmp_path / dir_name
    d.mkdir(exist_ok=True)
    return sl.lint_content(content, skill_dir=d)


def _by_rule(findings, rule: str):
    return [f for f in findings if f.rule == rule]


# ─── Section exemptions ──────────────────────────────────────────────────────


def test_object_prototype_key_directory_is_not_exempt(tmp_path):
    content = "\n".join([
        "---",
        "name: constructor",
        "description: Does a thing. Use when you need it.",
        "---",
        "",
        "no sections here",
        "",
    ])
    findings = _lint(tmp_path, "constructor", content)
    assert len(_by_rule(findings, "missing-required-section")) == 5


def test_allowlisted_skill_is_still_exempt(tmp_path):
    content = "\n".join([
        "---",
        "name: using-agent-skills",
        "description: Routes to other skills. Use when choosing one.",
        "---",
        "",
        "no sections here",
        "",
    ])
    findings = _lint(tmp_path, "using-agent-skills", content)
    assert _by_rule(findings, "missing-required-section") == []


def test_self_claimed_exemption_is_ignored_and_reported(tmp_path):
    content = _with_all_sections("\n".join([
        "---",
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "exempt: sections",
        "---",
    ]))
    findings = _lint(tmp_path, "alpha", content)
    nonspec = _by_rule(findings, "non-spec-frontmatter-key")
    refused = _by_rule(findings, "exemption-refused")
    assert len(nonspec) == 1 and "exempt" in nonspec[0].message
    assert len(refused) == 1 and refused[0].severity == sl.ERROR
    assert "SECTION_EXEMPT_SKILLS allowlist" in refused[0].message
    # A self-claimed exemption cannot waive the required sections.
    sparse = "\n".join([
        "---",
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "exempt: sections",
        "---",
        "",
        "no sections here",
        "",
    ])
    assert len(_by_rule(_lint(tmp_path, "alpha", sparse),
                         "missing-required-section")) == 5
    assert len(_by_rule(_lint(tmp_path, "alpha", sparse), "exemption-refused")) == 1


# ─── Guardrails ──────────────────────────────────────────────────────────────


def test_fully_valid_skill_produces_no_errors(tmp_path):
    findings = _lint(tmp_path, "alpha", _with_all_sections(VALID_FRONTMATTER))
    assert [f for f in findings if f.severity == sl.ERROR] == []


def test_description_without_trigger_clause(tmp_path):
    content = _with_all_sections("\n".join([
        "---",
        "name: alpha",
        "description: Designs alpha things and nothing more.",
        "---",
    ]))
    found = _by_rule(_lint(tmp_path, "alpha", content), "description-trigger")
    assert len(found) == 1


def test_negated_only_triggers_rejected_regardless_of_count(tmp_path):
    content = _with_all_sections("\n".join([
        "---",
        "name: alpha",
        "description: Designs alphas. Do not use when building betas. "
                       "Never use when the input is JSON.",
        "---",
    ]))
    assert len(_by_rule(_lint(tmp_path, "alpha", content), "description-trigger")) == 1


def test_frontmatter_name_disagrees_with_directory(tmp_path):
    content = _with_all_sections("\n".join([
        "---",
        "name: beta",
        "description: Designs alphas. Use when building one.",
        "---",
    ]))
    errors = [f for f in _lint(tmp_path, "alpha", content) if f.severity == sl.ERROR]
    assert [f.rule for f in errors] == ["name-dir-mismatch"]


def test_workflow_step_declared_without_process_section(tmp_path):
    content = _with_all_sections(VALID_FRONTMATTER).replace(
        "## Common Rationalizations",
        "\n".join([
            "## The Optimization Workflow",
            "",
            "```",
            "1. MEASURE \u2192 Establish a baseline",
            "2. GUARD   \u2192 Prevent regression",
            "```",
            "",
            "### Step 1: Measure",
            "",
            "Measure first.",
            "",
            "## Common Rationalizations",
        ]),
    )
    found = _by_rule(_lint(tmp_path, "alpha", content), "workflow-step-missing")
    assert len(found) == 1
    assert "Step 2" in found[0].message


def test_missing_frontmatter_block_reported(tmp_path):
    findings = _lint(tmp_path, "alpha", "## Overview\nx\n")
    assert [f.rule for f in findings] == ["missing-frontmatter"]
    assert findings[0].severity == sl.ERROR
    assert "Missing or malformed YAML frontmatter" in findings[0].message


# ─── Fenced-block stripping ────────────────────────────────────────────────


def _skill_with_overview(block: str) -> str:
    return "\n".join([
        "---",
        "name: fenced",
        "description: Exercises fence parsing. Use when testing the linter.",
        "---",
        "",
        block,
        "",
        "## When to Use",
        "x",
        "## Common Rationalizations",
        "x",
        "## Red Flags",
        "x",
        "## Verification",
        "x",
        "",
    ])


OVERVIEW = "## Overview\nx"


def _overview_missing(findings) -> bool:
    return any(f.rule == "missing-required-section" and "Overview" in f.message
               for f in findings)


def test_real_overview_heading_satisfies_check(tmp_path):
    findings = _lint(tmp_path, "fenced", _skill_with_overview(OVERVIEW))
    assert not _overview_missing(findings)


@pytest.mark.parametrize("block", [
    "```markdown\n## Overview\n```",
    "```\n## Overview\n```",
    "~~~markdown\n## Overview\n~~~",
    " ```\n## Overview\n ```",
    "   ```\n## Overview\n   ```",
    "```\n## Overview\n`````",
    "````\n## Overview\n````",
], ids=[
    "a heading inside a backtick fence does not satisfy the check",
    "a heading inside an unlabeled fence does not satisfy the check",
    "a heading inside a tilde fence does not satisfy the check",
    "a heading inside a fence indented one space does not satisfy the check",
    "a heading inside a fence indented three spaces does not satisfy the check",
    "a heading inside a fence with a longer closer does not satisfy the check",
    "a heading inside a four-backtick fence does not satisfy the check",
])
def test_heading_inside_fence_does_not_satisfy_check(tmp_path, block):
    findings = _lint(tmp_path, "fenced", _skill_with_overview(block))
    assert _overview_missing(findings)


@pytest.mark.parametrize("block", [
    "```\nexample\n```\n\n" + OVERVIEW,
    "```\nexample\n`````\n\n" + OVERVIEW,
    "```\nexample\n   ```\n\n" + OVERVIEW,
    "~~~\nexample\n~~~\n\n" + OVERVIEW,
    "```\nexample\n```   \n\n" + OVERVIEW,
], ids=[
    "prose after a same-length closer is still linted",
    "prose after a longer closer is still linted",
    "prose after an indented closer is still linted",
    "prose after a tilde fence closer is still linted",
    "prose after a closer with trailing spaces is still linted",
])
def test_prose_after_closer_is_still_linted(tmp_path, block):
    findings = _lint(tmp_path, "fenced", _skill_with_overview(block))
    assert not _overview_missing(findings)


def test_shorter_run_does_not_close_longer_fence(tmp_path):
    block = "````\n```\n## Overview\n```\n````"
    assert _overview_missing(_lint(tmp_path, "fenced", _skill_with_overview(block)))


def test_backtick_and_tilde_do_not_close_each_other(tmp_path):
    for block in ["~~~\n```\n## Overview\n~~~", "```\n~~~\n## Overview\n```"]:
        findings = _lint(tmp_path, "fenced", _skill_with_overview(block))
        assert _overview_missing(findings), block


def test_fence_indented_four_spaces_is_indented_code_not_fence(tmp_path):
    block = "    ```\n" + OVERVIEW
    assert not _overview_missing(_lint(tmp_path, "fenced", _skill_with_overview(block)))


def test_backtick_run_with_inline_backticks_is_prose(tmp_path):
    block = "```js``` is how you write inline code for a fence\n" + OVERVIEW
    assert not _overview_missing(_lint(tmp_path, "fenced", _skill_with_overview(block)))


def test_unterminated_fence_swallows_everything_after(tmp_path):
    block = "```\n" + OVERVIEW
    findings = _lint(tmp_path, "fenced", _skill_with_overview(block))
    assert _overview_missing(findings)
    assert any(f.rule == "missing-required-section" and "Verification" in f.message
               for f in findings)


def test_crlf_line_endings_are_handled(tmp_path):
    content = _skill_with_overview("```\n## Overview\n```").replace("\n", "\r\n")
    assert _overview_missing(_lint(tmp_path, "fenced", content))


# ── Frontmatter must be valid YAML, not merely splittable ───────────────────


def _fm_lines(*lines: str) -> str:
    return _with_all_sections("\n".join(["---", "name: alpha", *lines, "---"]))


def _yaml_findings(tmp_path, content: str):
    return _by_rule(_lint(tmp_path, "alpha", content), "frontmatter-yaml")


def test_valid_frontmatter_reports_no_yaml_error(tmp_path):
    assert _yaml_findings(tmp_path, _fm_lines(
        "description: Use when you need alpha")) == []


def test_unquoted_value_containing_colon_rejected(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        "description: Use when you need alpha: auth, secrets and review"))
    assert len(found) == 1


def test_quoting_value_makes_it_valid(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        'description: "Use when you need alpha: auth, secrets and review"'))
    assert found == []


def test_colon_without_trailing_space_left_alone(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        "description: Use when you need alpha",
        "docs: https://example.com/a:b"))
    assert found == []


def test_tab_indentation_rejected(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        "description: Use when you need alpha", "meta:", "\tlevel: core"))
    assert len(found) == 1


def test_unterminated_quote_rejected(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        'description: "Use when you need alpha'))
    assert len(found) == 1


@pytest.mark.parametrize("value", [
    "description: 'Use when you don't know what to build'",
    'description: "Use when the "fast" path breaks"',
], ids=[
    "an apostrophe inside single quotes is rejected",
    "a bare double quote inside double quotes is rejected",
])
def test_quote_closes_before_end_rejected(tmp_path, value):
    assert len(_yaml_findings(tmp_path, _fm_lines(value))) == 1


def test_double_quote_escaped_away_never_closes(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        'description: "Use when a path ends in \\"'))
    assert len(found) == 1


def test_escaped_quotes_inside_quoted_value_accepted(tmp_path):
    for value in [
        "description: 'Use when it''s fine'",
        'description: "Use when a \\"quoted\\" word appears"',
        'description: "Use when a path ends in \\\\"',
        "description: 'Use when a path ends in \\'",
    ]:
        assert _yaml_findings(tmp_path, _fm_lines(value)) == [], value


@pytest.mark.parametrize("value", [
    "`alpha` designs things. Use when alpha.",
    "@team owns this. Use when alpha.",
    "%complete coverage. Use when alpha.",
], ids=[
    "an unquoted value starting with a backtick is rejected",
    "an unquoted value starting with an at sign is rejected",
    "an unquoted value starting with a percent sign is rejected",
])
def test_unquoted_reserved_starter_rejected(tmp_path, value):
    assert len(_yaml_findings(tmp_path, _fm_lines(f"description: {value}"))) == 1


@pytest.mark.parametrize("value", [
    "- Designs things. Use when alpha.",
    "? Designs things. Use when alpha.",
    "& Designs things. Use when alpha.",
], ids=[
    "an unquoted value starting with a dash and a space is rejected",
    "an unquoted value starting with a question mark and a space is rejected",
    "an unquoted value starting with an ampersand and a space is rejected",
])
def test_unquoted_indicator_with_space_rejected(tmp_path, value):
    assert len(_yaml_findings(tmp_path, _fm_lines(f"description: {value}"))) == 1


def test_quoting_makes_reserved_starts_valid(tmp_path):
    for value in ["`alpha` x", "@team x", "%x", "- x", "? x", "& x"]:
        assert _yaml_findings(tmp_path, _fm_lines(f'description: "{value}"')) == [], value


def test_starts_that_yaml_accepts_are_not_rejected(tmp_path):
    for value in [
        ":platform is fine",
        "-hyphenated is fine",
        "Designs `alpha` things",
        "Designs @team things",
        "#not-a-comment-here",
        "&anchor-like but valid",
        "[a, b]",
    ]:
        assert _yaml_findings(tmp_path, _fm_lines(f"description: {value}")) == [], value


def test_indicator_characters_both_parsers_reject_flagged(tmp_path):
    for value in [
        ",leading comma",
        "*alias-like",
        "`skill` does X",
        "@team owns this",
        "%directive-like",
    ]:
        assert len(_yaml_findings(tmp_path,
                                 _fm_lines(f"description: {value}"))) == 1, value


def test_one_line_block_scalar_header_flagged_real_block_scalar_allowed(tmp_path):
    for value in ["|folded text", ">folded text"]:
        assert len(_yaml_findings(tmp_path, _fm_lines(f"description: {value}"))) == 1
    assert _yaml_findings(tmp_path, _fm_lines("description: |")) == []


def test_duplicate_key_not_reported(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        "description: Use when you need alpha",
        "description: Use when you need alpha"))
    assert found == []


def test_yaml_error_names_the_line(tmp_path):
    found = _yaml_findings(tmp_path, _fm_lines(
        "description: Use when you need alpha", "owner: team: platform"))
    assert len(found) == 1
    assert found[0].message.startswith("Frontmatter line 4 ")


# ─── Context budget ──────────────────────────────────────────────────────────


def test_skill_over_500_lines_warns(tmp_path):
    padded = _with_all_sections(VALID_FRONTMATTER) + "\n" * 600
    findings = _lint(tmp_path, "alpha", padded)
    assert [f for f in findings if f.severity == sl.ERROR] == []
    found = _by_rule(findings, "skill-line-budget")
    assert len(found) == 1 and found[0].severity == sl.WARNING


def test_skill_at_exactly_500_lines_not_flagged(tmp_path):
    base = _with_all_sections(VALID_FRONTMATTER)
    at_budget = base + "\n" * (500 - base.count("\n"))
    assert at_budget.count("\n") == 500
    assert _by_rule(_lint(tmp_path, "alpha", at_budget), "skill-line-budget") == []


# ─── Layout ──────────────────────────────────────────────────────────────────


def _layout_skill(tmp_path, dirs=(), files=()):
    d = tmp_path / "alpha"
    for rel in dirs:
        (d / rel).mkdir(parents=True, exist_ok=True)
    for rel, body in files:
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    (d / "SKILL.md").write_text(CLEAN_ALPHA, encoding="utf-8")
    return sl.lint_skill(d / "SKILL.md")


def test_empty_scripts_directory_reported(tmp_path):
    found = _by_rule(_layout_skill(tmp_path, dirs=["scripts"]), "empty-subdirectory")
    assert len(found) == 1 and "scripts/" in found[0].message


def test_nested_only_empty_directory_reported_once(tmp_path):
    found = _by_rule(_layout_skill(tmp_path, dirs=["references", "references/deep"]),
                     "empty-subdirectory")
    assert len(found) == 1 and "references/" in found[0].message


def test_directory_holding_file_is_not_empty(tmp_path):
    found = _layout_skill(tmp_path, files=[
        ("scripts/helper.sh", "#!/bin/bash\nset -e\n")])
    assert _by_rule(found, "empty-subdirectory") == []


def test_bad_supporting_md_filename_reported(tmp_path):
    found = _by_rule(_layout_skill(tmp_path, files=[("Refinement_Criteria.md", "x\n")]),
                     "non-kebab-case")
    assert len(found) == 1
    assert "Refinement_Criteria.md" in found[0].message


def test_bad_supporting_file_named_by_relative_path(tmp_path):
    found = _by_rule(_layout_skill(tmp_path, files=[("references/Floor_Guard.md", "x\n")]),
                     "non-kebab-case")
    assert len(found) == 1 and "references/Floor_Guard.md" in found[0].message


def test_skill_md_exempt_from_supporting_name_rule(tmp_path):
    found = _layout_skill(tmp_path, files=[("examples.md", "x\n")])
    assert _by_rule(found, "non-kebab-case") == []


def test_non_markdown_files_left_to_script_conventions(tmp_path):
    found = _layout_skill(tmp_path, files=[
        ("scripts/Idea_Refine.sh", "#!/bin/bash\nset -e\n")])
    assert _by_rule(found, "non-kebab-case") == []


# ─── Spec-only top-level frontmatter keys ───────────────────────────────────


def _skill_with_frontmatter(lines) -> str:
    return _with_all_sections("\n".join(["---", *lines, "---"]))


def test_vendor_field_rejected_and_message_names_key(tmp_path):
    content = _skill_with_frontmatter([
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "model: claude-opus-5",
    ])
    found = _by_rule(_lint(tmp_path, "alpha", content), "non-spec-frontmatter-key")
    assert len(found) == 1 and "'model'" in found[0].message
    assert found[0].severity == sl.WARNING


def test_every_unknown_top_level_key_reported_in_order(tmp_path):
    content = _skill_with_frontmatter([
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "max_turns: 10",
        "tools: [read_file]",
        "context: fork",
    ])
    found = _by_rule(_lint(tmp_path, "alpha", content), "non-spec-frontmatter-key")
    keys = [msg.split("key '", 1)[1].split("'", 1)[0] for msg in (f.message for f in found)]
    assert keys == ["max_turns", "tools", "context"]


def test_all_six_spec_keys_accepted_at_top_level(tmp_path):
    content = _skill_with_frontmatter([
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "license: MIT",
        "compatibility: Requires git and a test runner",
        "allowed-tools: Read Grep",
        "metadata:",
        "  author: someone",
    ])
    assert _by_rule(_lint(tmp_path, "alpha", content), "non-spec-frontmatter-key") == []


def test_vendor_fields_nested_under_metadata_not_top_level(tmp_path):
    content = _skill_with_frontmatter([
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "metadata:",
        "  model: gemini-3-pro",
        "  max_turns: 10",
        "  tools:",
        "    - read_file",
    ])
    assert _by_rule(_lint(tmp_path, "alpha", content), "non-spec-frontmatter-key") == []


def test_top_level_keys_only_column_zero_in_order(tmp_path):
    content = "\n".join([
        "---",
        "name: alpha",
        "# a comment: with a colon",
        "metadata:",
        "  model: x",
        "  tools:",
        "    - a",
        "allowed-tools: Read",
        "---",
        "",
        "body: not frontmatter",
    ])
    found = _by_rule(_lint(tmp_path, "alpha", content), "non-spec-frontmatter-key")
    assert found == []


def test_top_level_keys_empty_without_frontmatter(tmp_path):
    found = _lint(tmp_path, "alpha", "## Overview\nx\n")
    assert _by_rule(found, "non-spec-frontmatter-key") == []


def test_spec_key_check_tolerates_crlf(tmp_path):
    content = _skill_with_frontmatter([
        "name: alpha",
        "description: Designs alphas. Use when building one.",
        "temperature: 0.2",
    ]).replace("\n", "\r\n")
    found = _by_rule(_lint(tmp_path, "alpha", content), "non-spec-frontmatter-key")
    assert len(found) == 1 and "temperature" in found[0].message


def test_parse_frontmatter_ignores_comments_and_nested_metadata(tmp_path):
    content = "\n".join([
        "---",
        "name: alpha",
        "# note: this is a comment",
        "description: Designs alphas. Use when building one.",
        "metadata:",
        "  name: beta",
        "  description: Nested details without trigger",
        "---",
        "",
    ])
    findings = _lint(tmp_path, "alpha", content)
    assert _by_rule(findings, "name-dir-mismatch") == []
    assert _by_rule(findings, "description-trigger") == []
    assert _by_rule(findings, "frontmatter-yaml") == []


def test_yaml_errors_ignore_comment_lines_with_colons_or_quotes(tmp_path):
    content = "\n".join([
        "---",
        "name: alpha",
        "# note: a comment: with a colon and \"unclosed quote",
        'description: "Designs alphas. Use when building one."',
        "---",
        "",
    ])
    assert _yaml_findings(tmp_path, content) == []


def test_skill_with_comments_and_nested_metadata_passes_validation(tmp_path):
    content = CLEAN_ALPHA.replace(
        "description: Designs alphas. Use when building one.\n",
        "description: Designs alphas. Use when building one.\n"
        "# Note: keep description up to date: check docs\n",
    ).replace(
        "metadata:\n  hermes:",
        "metadata:\n  name: beta\n  description: Internal notes\n  hermes:",
    )
    assert _lint(tmp_path, "alpha", content) == []


# ─── Personas ────────────────────────────────────────────────────────────────


PERSONA_BODY = "# Persona\n\n## Rules\n\nBe precise.\n\n## Composition\n\n- **Invoke via:** `/ship`.\n"


def _persona_file(name="code-reviewer", description="Reviews changes. Use before merging.",
                  body=PERSONA_BODY, include_name=True, include_description=True) -> str:
    fm = ["---"]
    if include_name:
        fm.append(f"name: {name}")
    if include_description:
        fm.append(f"description: {description}")
    fm.append("---")
    return "\n".join(fm) + "\n\n" + body


def _persona_findings(tmp_path, persona_text: str):
    d = tmp_path / "alpha"
    (d / "references").mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(CLEAN_ALPHA, encoding="utf-8")
    (d / "references" / "persona-code-reviewer.md").write_text(
        persona_text, encoding="utf-8")
    findings = sl.lint_skill(d / "SKILL.md")
    return [f for f in findings
            if f.rule in ("persona-frontmatter", "persona-composition")]


def test_persona_conforming_produces_no_errors(tmp_path):
    assert _persona_findings(tmp_path, _persona_file()) == []


def test_persona_name_must_match_file_stem(tmp_path):
    found = _persona_findings(tmp_path, _persona_file(name="reviewer"))
    assert [f.rule for f in found] == ["persona-frontmatter"]
    assert "reviewer" in found[0].message


def test_persona_description_required(tmp_path):
    found = _persona_findings(tmp_path, _persona_file(include_description=False))
    assert [f.rule for f in found] == ["persona-frontmatter"]
    assert "description" in found[0].message


def test_persona_missing_frontmatter_reported_and_nothing_else(tmp_path):
    found = _persona_findings(tmp_path, "# Persona\n\n## Composition\n")
    assert [f.rule for f in found] == ["persona-frontmatter"]
    assert "frontmatter" in found[0].message


def test_persona_invalid_yaml_reported(tmp_path):
    found = _persona_findings(
        tmp_path, _persona_file(description="Reviews: everything. Use before merging."))
    assert [f.rule for f in found] == ["persona-frontmatter"]


def test_persona_composition_section_required(tmp_path):
    found = _persona_findings(tmp_path, _persona_file(body="# Persona\n\n## Rules\n\nBe precise.\n"))
    assert [f.rule for f in found] == ["persona-composition"]


def test_persona_composition_must_be_last(tmp_path):
    body = (PERSONA_BODY + "\n## Output Format\n\nA report.\n")
    found = _persona_findings(tmp_path, _persona_file(body=body))
    assert [f.rule for f in found] == ["persona-composition"]
    assert "Output Format" in found[0].message


def test_persona_fenced_heading_after_composition_ignored(tmp_path):
    body = "\n".join([
        "# Persona", "", "## Composition", "",
        "- **Invoke via:** `/ship`. Report in this shape:", "",
        "```markdown", "## Review: [title]", "Findings...", "```", "",
    ])
    assert _persona_findings(tmp_path, _persona_file(body=body)) == []


def test_persona_composition_case_insensitive_trailing_spaces(tmp_path):
    body = "# Persona\n\n## composition   \n\n- **Invoke via:** `/ship`.\n"
    assert _persona_findings(tmp_path, _persona_file(body=body)) == []


# ─── Fences indented to a list item's content column ────────────────────────


def _surviving_prose(doc: str):
    return [line for line in sl._strip_code_blocks(doc).split("\n") if line.strip() != ""]


@pytest.mark.parametrize("doc", [
    "- Item:\n\n    ```js\n    FENCED\n    ```",
    "- Item:\n\n    ~~~js\n    FENCED\n    ~~~",
    "10. Item:\n\n    ```js\n    FENCED\n    ```",
    "- Item:\n\n  \t```js\n  \tFENCED\n  \t```",
    "- Outer:\n  - Inner:\n\n    ```js\n    FENCED\n    ```",
    "- Item:\n\n    ```js\n    FENCED\n    `````",
], ids=[
    "a backtick fence under a list item is stripped",
    "a tilde fence under a list item is stripped",
    "a fence under a numbered list item is stripped",
    "a fence under a list item indented with a tab is stripped",
    "a fence under a nested list item is stripped",
    "a fence under a list item closed by a longer run is stripped",
])
def test_list_indented_fence_is_stripped(doc):
    assert not any("FENCED" in line for line in _surviving_prose(doc))


def test_indented_block_top_level_is_not_fence():
    doc = "Paragraph.\n\n    ```js\n    KEPT\n    ```"
    assert any("KEPT" in line for line in _surviving_prose(doc))


def test_list_end_returns_indented_blocks_to_top_level_rule():
    doc = "- Item:\n\nBack to prose.\n\n    ```js\n    KEPT\n    ```"
    assert any("KEPT" in line for line in _surviving_prose(doc))


def test_prose_after_list_indented_fence_still_linted():
    doc = "- Item:\n\n    ```js\n    FENCED\n    ```\n\nAfter."
    prose = _surviving_prose(doc)
    assert not any("FENCED" in line for line in prose)
    assert any("After." in line for line in prose)


def test_closer_judged_against_container_not_opener():
    doc = "   ```md\n      ```\nSTILL-CODE\n   ```\nAFTER"
    prose = _surviving_prose(doc)
    assert not any("STILL-CODE" in line for line in prose)
    assert any("AFTER" in line for line in prose)


def test_list_marker_in_top_level_indented_code_opens_no_list():
    doc = "Paragraph.\n\n    - Item:\n\n      ```js\n      KEPT\n      ```"
    assert any("KEPT" in line for line in _surviving_prose(doc))


def test_wide_padding_after_marker_content_column_one():
    doc = "-     code\n\n      ```js\n      KEPT\n      ```"
    assert any("KEPT" in line for line in _surviving_prose(doc))


def test_dedented_paragraph_after_blank_ends_list_item():
    doc = "- Item:\n\n Para.\n\n    ```js\n    KEPT\n    ```"
    assert any("KEPT" in line for line in _surviving_prose(doc))


def test_nested_item_ending_returns_to_parent_item():
    doc = "- Outer:\n  - Inner:\n\n  Outer again.\n\n    ```js\n    FENCED\n    ```"
    assert not any("FENCED" in line for line in _surviving_prose(doc))


def test_backtick_info_string_disqualifies_opener_inside_list():
    doc = "- Item:\n\n    ```js``` inline\n    KEPT"
    assert any("KEPT" in line for line in _surviving_prose(doc))
