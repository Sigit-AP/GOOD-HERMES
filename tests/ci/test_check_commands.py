"""scripts/ci/check_commands.py on temp trees (D-form of FW validate-commands).

The sandbox mirrors the D surfaces the guard reads: ``commands/*.toml``
presence copies, ``_SHORT_SKILL_ALIASES`` in ``agent/skill_commands.py``,
core ``CommandDef`` entries in ``hermes_cli/commands.py``, and skill dirs
with SKILL.md frontmatter names. Every case starts consistent, then
breaks exactly one relationship -- an alias whose target slug has no
skill dir (orphan), a presence-copy name with no D surface, a dropped
core entry -- and must turn the guard red naming the file. The real
tree must stay green with all ten presence-copy names mapped.

Deviation pinned explicitly: alias target resolution follows D's scan
semantics (whole ``skills/**`` catalog), because ``test`` ->
``test-driven-development`` is D's native skill under
``skills/software-development/``, not a vendored
``skills/agent-skills/`` copy (see the guard docstring).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci" / "check_commands.py"
sys.path.insert(0, str(SCRIPT.parent))

import check_commands as cc

SKILL_COMMANDS_TEXT = '''from __future__ import annotations

_SHORT_SKILL_ALIASES: dict[str, str] = {
    "a11y": "accessibility-engineering",
    "planning": "planning-and-task-breakdown",
    "test": "test-driven-development",
}
'''

CORE_COMMANDS_TEXT = '''from dataclasses import dataclass


@dataclass(frozen=True)
class CommandDef:
    name: str
    description: str
    category: str
    aliases: tuple = ()


COMMAND_REGISTRY = [
    CommandDef("review", "Spawn an independent subagent to review", "Session"),
    CommandDef("plan", "Write a markdown implementation plan", "Session"),
    CommandDef("new", "Start a new session", "Session", aliases=("reset",)),
]
'''


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _skill(root: Path, rel_dir: str, name: str) -> None:
    _write(
        root,
        f"{rel_dir}/SKILL.md",
        f"---\nname: {name}\ndescription: {name}\n---\n\n# {name}\n",
    )


def _toml_cmd(root: Path, rel_dir: str, stem: str, description: str) -> None:
    _write(root, f"{rel_dir}/{stem}.toml", f'description = "{description}"\nprompt = "Run command"\n')


def _claude_cmd(root: Path, stem: str, description: str) -> None:
    _write(
        root,
        f".claude/commands/{stem}.md",
        f"---\ndescription: {description}\ndisable-model-invocation: true\n---\n\n# Command\n",
    )


def _full_trio(root: Path, canonical: str, description: str, claude_stem: str | None = None) -> None:
    """Write one command on all three presence surfaces (twin-complete)."""
    _toml_cmd(root, "commands", canonical, description)
    _toml_cmd(root, ".gemini/commands", canonical, description)
    _claude_cmd(root, claude_stem or canonical, description)


def _sandbox(tmp_path: Path) -> Path:
    """A minimal tree where every presence-copy name has a D surface.

    TOML files carry a ``description`` (F1 extension: present presence
    files must parse with a non-empty description, and descriptions of
    the same command must agree across present surfaces).
    """
    root = tmp_path / "repo"
    # Twin-complete trio for every sandbox name (presence-parity requirement);
    # Claude stem `plan` serves canonical `planning` (FW NAME_MAP).
    for stem in ("a11y", "review", "code-review-and-quality"):
        _full_trio(root, stem, f"Description of {stem}")
    _full_trio(root, "planning", "Description of planning", claude_stem="plan")
    # `plan` also exists as a TOML canonical here (core /plan fixture);
    # its Claude twin is the same shared .claude/commands/plan.md file.
    _toml_cmd(root, "commands", "plan", "Description of plan")
    _toml_cmd(root, ".gemini/commands", "plan", "Description of plan")
    _write(root, "agent/skill_commands.py", SKILL_COMMANDS_TEXT)
    _write(root, "hermes_cli/commands.py", CORE_COMMANDS_TEXT)
    _skill(root, "skills/agent-skills/accessibility-engineering", "accessibility-engineering")
    _skill(root, "skills/agent-skills/planning-and-task-breakdown", "planning-and-task-breakdown")
    _skill(root, "skills/agent-skills/code-review-and-quality", "code-review-and-quality")
    # Native D skill outside skills/agent-skills/ (the `test` alias target).
    _skill(root, "skills/software-development/test-driven-development", "test-driven-development")
    return root


def _run(root: Path, capsys) -> tuple[int, str]:
    rc = cc.main(["--root", str(root)])
    return rc, capsys.readouterr().out


def test_consistent_tree_passes_with_surface_table(tmp_path, capsys):
    rc, out = _run(_sandbox(tmp_path), capsys)
    assert rc == 0, out
    assert "a11y \u2014 alias /a11y -> accessibility-engineering" in out
    assert "planning \u2014 alias /planning -> planning-and-task-breakdown" in out
    assert "review \u2014 core CommandDef /review" in out
    assert "plan \u2014 core CommandDef /plan" in out
    assert "code-review-and-quality \u2014 skill slug /code-review-and-quality" in out
    assert "5 commands checked \u2014 0 error(s) \u2014 PASSED" in out
    # FW checks with no D counterpart are declared, not silently skipped.
    assert "FW checks with no D counterpart (not validated here)" in out
    assert "description sync" in out


def test_native_alias_target_outside_agent_skills_passes(tmp_path, capsys):
    # `test` -> test-driven-development lives at skills/software-development/,
    # matching D's scan semantics (agent/skill_commands.py:448-449).
    root = _sandbox(tmp_path)
    _full_trio(root, "test", "Description of test")
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert (
        "test \u2014 alias /test -> test-driven-development "
        "(skills/software-development/test-driven-development)" in out
    )


def test_alias_target_slug_missing_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    (root / "skills" / "agent-skills" / "accessibility-engineering" / "SKILL.md").unlink()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "agent/skill_commands.py: alias 'a11y' -> 'accessibility-engineering' -- orphan alias" in out
    assert "target slug 'accessibility-engineering' has no skill dir" in out
    assert "FAILED" in out


def test_unmapped_toml_name_fails_per_name(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _full_trio(root, "bogus", "Description of bogus")
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "commands/bogus.toml: no D surface for 'bogus'" in out
    assert "6 commands checked \u2014 1 error(s) \u2014 FAILED" in out


def test_orphan_alias_without_toml_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        "agent/skill_commands.py",
        SKILL_COMMANDS_TEXT.replace(
            '"test": "test-driven-development",',
            '"test": "test-driven-development",\n    "ghost": "ghost-skill",',
        ),
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "agent/skill_commands.py: alias 'ghost' -> 'ghost-skill' -- orphan alias" in out
    assert "FAILED" in out


def test_dropped_core_entry_unmaps_review(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        "hermes_cli/commands.py",
        CORE_COMMANDS_TEXT.replace(
            '    CommandDef("review", "Spawn an independent subagent to review", "Session"),\n',
            "",
        ),
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "commands/review.toml: no D surface for 'review'" in out


def test_core_alias_name_maps_to_canonical(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _full_trio(root, "reset", "Description of reset")
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "reset \u2014 core CommandDef /new" in out


def test_slug_from_frontmatter_name_not_dir(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _skill(root, "skills/agent-skills/oddly-named-dir", "fancy-skill")
    _full_trio(root, "fancy-skill", "Description of fancy-skill")
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "fancy-skill \u2014 skill slug /fancy-skill (skills/agent-skills/oddly-named-dir)" in out


def test_missing_commands_dir_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    (root / "commands" / "a11y.toml").unlink()
    for toml in (root / "commands").glob("*.toml"):
        toml.unlink()
    (root / "commands").rmdir()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "commands: missing directory" in out
    assert "FAILED" in out


def test_cli_validates_a_consistent_tree(tmp_path):
    root = _sandbox(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASSED" in proc.stdout
    assert proc.stderr == ""


def test_cli_red_on_unmapped_name(tmp_path):
    root = _sandbox(tmp_path)
    _full_trio(root, "bogus", "Description of bogus")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "commands/bogus.toml: no D surface for 'bogus'" in proc.stdout
    assert "FAILED" in proc.stdout


def test_trio_descriptions_match_green_incl_plan_grouping(tmp_path, capsys):
    # F1 extension: Claude `plan` groups with TOML `planning` (FW NAME_MAP),
    # and matching descriptions across all three present surfaces stay green.
    root = _sandbox(tmp_path)
    _toml_cmd(root, ".gemini/commands", "review", "Description of review")
    _claude_cmd(root, "review", "Description of review")
    _toml_cmd(root, ".gemini/commands", "planning", "Description of planning")
    _claude_cmd(root, "plan", "Description of planning")
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "review \u2014 descriptions match across 3 surface(s)" in out
    assert (
        "planning \u2014 descriptions match across 3 surface(s): "
        "commands/planning.toml, .gemini/commands/planning.toml, "
        ".claude/commands/plan.md" in out
    )
    assert "0 error(s) \u2014 PASSED" in out


def test_description_sync_mismatch_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _toml_cmd(root, ".gemini/commands", "review", "A different review description")
    _claude_cmd(root, "review", "Description of review")
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "description-sync drift for 'review'" in out
    assert ".gemini/commands/review.toml" in out
    assert "commands/review.toml" in out
    assert ".claude/commands/review.md" in out
    assert "1 error(s) \u2014 FAILED" in out


def test_broken_claude_frontmatter_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    # Unquoted colon: a real YAML parser rejects the nested mapping (FW test class).
    _write(
        root,
        ".claude/commands/review.md",
        "---\ndescription: Review the thing: quickly\n---\n\n# Command\n",
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert ".claude/commands/review.md: frontmatter is not valid YAML" in out
    assert "FAILED" in out


def _hide_yaml_parsers(monkeypatch) -> None:
    """Force ``_yaml_block_mapping``'s bare-stdlib fallback.

    ``None`` in ``sys.modules`` makes the optional imports raise
    ImportError, so the guard must judge frontmatter without PyYAML or
    ruamel.yaml -- the documented fallback path.
    """
    for name in ("yaml", "ruamel", "ruamel.yaml"):
        monkeypatch.setitem(sys.modules, name, None)


def test_stdlib_fallback_rejects_unquoted_colon_like_real_yaml(tmp_path, capsys, monkeypatch):
    # Regression: the fallback used to take everything after ``description:``
    # as the value, so invalid YAML passed when no real parser was importable.
    # With both surfaces carrying the same invalid text, description-sync
    # stayed green too -- the guard only caught this because PyYAML is
    # installed in the project env.
    _hide_yaml_parsers(monkeypatch)
    root = _sandbox(tmp_path)
    broken = "Review the thing: quickly"
    _toml_cmd(root, "commands", "review", broken)
    _toml_cmd(root, ".gemini/commands", "review", broken)
    _write(
        root,
        ".claude/commands/review.md",
        f"---\ndescription: {broken}\n---\n\n# Command\n",
    )
    rc, out = _run(root, capsys)
    assert rc == 1, out
    assert ".claude/commands/review.md: frontmatter is not valid YAML" in out
    assert "FAILED" in out


def test_stdlib_fallback_rejects_nested_mapping(tmp_path, capsys, monkeypatch):
    # A nested mapping is valid YAML but outside the flat extractor's
    # competence: the fallback must fail closed instead of reading only
    # ``description`` and ignoring the rest.
    _hide_yaml_parsers(monkeypatch)
    root = _sandbox(tmp_path)
    _write(
        root,
        ".claude/commands/review.md",
        "---\ndescription: Description of review\nmetadata:\n  owner: team\n---\n\n# Command\n",
    )
    rc, out = _run(root, capsys)
    assert rc == 1, out
    assert ".claude/commands/review.md: frontmatter is not valid YAML" in out
    assert "FAILED" in out


@pytest.mark.parametrize(
    "value",
    ["- just a sequence entry", "-", "? complex key", "[not, a, scalar]", "{not: a mapping}"],
)
def test_stdlib_fallback_rejects_yaml_shapes_it_cannot_validate(
    tmp_path, capsys, monkeypatch, value
):
    # Sibling shapes of the same class: each is rejected by a real parser
    # (or not a scalar), so the flat fallback must not accept them either.
    _hide_yaml_parsers(monkeypatch)
    root = _sandbox(tmp_path)
    _write(
        root,
        ".claude/commands/review.md",
        f"---\ndescription: {value}\n---\n\n# Command\n",
    )
    rc, out = _run(root, capsys)
    assert rc == 1, out
    assert ".claude/commands/review.md: frontmatter is not valid YAML" in out
    assert "FAILED" in out


def test_stdlib_fallback_accepts_flat_quoted_frontmatter(tmp_path, capsys, monkeypatch):
    # Quoted values may contain ``: `` and stay valid YAML; flat extra keys
    # (``disable-model-invocation``) are fine. The fallback must not turn
    # every colon into an error.
    _hide_yaml_parsers(monkeypatch)
    root = _sandbox(tmp_path)
    description = "Review the thing: quickly"
    _toml_cmd(root, "commands", "review", description)
    _toml_cmd(root, ".gemini/commands", "review", description)
    _write(
        root,
        ".claude/commands/review.md",
        f'---\ndescription: "{description}"\ndisable-model-invocation: true\n---\n\n# Command\n',
    )
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "review \u2014 descriptions match across 3 surface(s)" in out
    assert "0 error(s) \u2014 PASSED" in out


def test_empty_toml_description_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, ".gemini/commands/review.toml", 'description = ""\nprompt = "Run"\n')
    rc, out = _run(root, capsys)
    assert rc == 1
    assert ".gemini/commands/review.toml: description is empty" in out
    assert "FAILED" in out


def test_missing_claude_frontmatter_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, ".claude/commands/review.md", "# Command without frontmatter\n")
    rc, out = _run(root, capsys)
    assert rc == 1
    assert ".claude/commands/review.md: missing or unterminated YAML frontmatter" in out
    assert "FAILED" in out


def test_twin_missing_gemini_file_fails_named(tmp_path, capsys):
    # Presence-parity twin: deleting one trio file turns the guard red,
    # naming the missing file and its command (recheck residu).
    root = _sandbox(tmp_path)
    (root / ".gemini" / "commands" / "review.toml").unlink()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "missing twin file(s) for 'review': .gemini/commands/review.toml" in out
    assert "1 error(s) \u2014 FAILED" in out


def test_twin_missing_claude_file_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    (root / ".claude" / "commands" / "a11y.md").unlink()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "missing twin file(s) for 'a11y': .claude/commands/a11y.md" in out
    assert "1 error(s) \u2014 FAILED" in out


def test_twin_complete_trio_is_green_for_the_case(tmp_path, capsys):
    # The sandbox itself is twin-complete; a fresh full trio stays green.
    root = _sandbox(tmp_path)
    _full_trio(root, "test", "Description of test")
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert (
        "test \u2014 present on all 3 surfaces: commands/test.toml, "
        ".gemini/commands/test.toml, .claude/commands/test.md" in out
    )


def test_real_tree_is_green_with_ten_mapped_names(capsys):
    assert cc.main([]) == 0
    out = capsys.readouterr().out
    expected = {
        "a11y": "alias /a11y -> accessibility-engineering (skills/agent-skills/accessibility-engineering)",
        "build": "alias /build -> incremental-implementation (skills/agent-skills/incremental-implementation)",
        "code-simplify": "alias /code-simplify -> code-simplification (skills/agent-skills/code-simplification)",
        "constraints": (
            "alias /constraints -> constraint-driven-development "
            "(skills/agent-skills/constraint-driven-development)"
        ),
        "planning": "alias /planning -> planning-and-task-breakdown (skills/agent-skills/planning-and-task-breakdown)",
        "review": "core CommandDef /review (hermes_cli/commands.py)",
        "ship": "alias /ship -> shipping-and-launch (skills/agent-skills/shipping-and-launch)",
        "spec": "alias /spec -> spec-driven-development (skills/agent-skills/spec-driven-development)",
        "test": "alias /test -> test-driven-development (skills/software-development/test-driven-development)",
        "webperf": "alias /webperf -> performance-optimization (skills/agent-skills/performance-optimization)",
    }
    for name, detail in expected.items():
        assert f"{name} \u2014 {detail}" in out, name
    # F1 extension: the PRES-1 trio is present 10/10/10 and in sync,
    # with Claude `plan` grouped under TOML `planning`.
    for name in expected:
        assert f"{name} \u2014 descriptions match across 3 surface(s)" in out, name
        assert f"{name} \u2014 present on all 3 surfaces" in out, name
    assert ".claude/commands/plan.md" in out
    assert "10 commands checked \u2014 0 error(s) \u2014 PASSED" in out


# --- FW validate-commands parity gaps -----------------------------------------
#
# The source companion test has cases the D suite above did not exercise:
# escaped TOML quotes, tab-indented frontmatter, TOML values not fed through
# YAML rules, nested-metadata description scoping, and the exact missing-twin
# direction from a present Claude command. They are re-expressed here against
# the D guard; message wording is the D adaptation recorded in the report.


def test_escaped_quotes_in_toml_descriptions_parse(tmp_path, capsys):
    root = _sandbox(tmp_path)
    description = 'Review "important" changes'
    _write(
        root,
        "commands/review.toml",
        'description = "Review \\"important\\" changes"\nprompt = "Run command"\n',
    )
    _write(
        root,
        ".gemini/commands/review.toml",
        'description = "Review \\"important\\" changes"\nprompt = "Run command"\n',
    )
    _claude_cmd(root, "review", description)
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "review \u2014 descriptions match across 3 surface(s)" in out
    assert "0 error(s) \u2014 PASSED" in out


def test_quoted_colon_description_passes_with_real_parser(tmp_path, capsys):
    # FW case 9: quoting the same colon value makes it valid YAML again.
    root = _sandbox(tmp_path)
    description = "Review the thing: quickly"
    _toml_cmd(root, "commands", "review", description)
    _toml_cmd(root, ".gemini/commands", "review", description)
    _write(
        root,
        ".claude/commands/review.md",
        f'---\ndescription: "{description}"\n---\n\n# Command\n',
    )
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "review \u2014 descriptions match across 3 surface(s)" in out
    assert "0 error(s) \u2014 PASSED" in out


def test_tab_indented_claude_frontmatter_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        ".claude/commands/review.md",
        "---\ndescription: Description of review\nmeta:\n\tlevel: core\n---\n\n# Command\n",
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert ".claude/commands/review.md: frontmatter is not valid YAML" in out
    assert "FAILED" in out


def test_toml_descriptions_are_not_put_through_yaml_rules(tmp_path, capsys):
    root = _sandbox(tmp_path)
    description = "Description of review: quickly"
    _toml_cmd(root, "commands", "review", description)
    _toml_cmd(root, ".gemini/commands", "review", description)
    _write(
        root,
        ".claude/commands/review.md",
        f'---\ndescription: "{description}"\n---\n\n# Command\n',
    )
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "unquoted" not in out.lower()
    assert ".gemini/commands/review.toml: " not in out
    assert "0 error(s) \u2014 PASSED" in out


def test_nested_metadata_cannot_hide_top_level_description_drift(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        ".claude/commands/review.md",
        "---\nmetadata:\n  description: Review a change\n"
        "description: Inspect a change\n---\n\n# Command\n",
    )
    _toml_cmd(root, "commands", "review", "Review a change")
    _toml_cmd(root, ".gemini/commands", "review", "Review a change")
    rc, out = _run(root, capsys)
    assert rc == 1, out
    assert "description-sync drift for 'review'" in out
    assert "Inspect a change" in out
    assert "FAILED" in out


def test_matching_top_level_descriptions_ignore_nested_metadata(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        ".claude/commands/review.md",
        "---\nmetadata:\n  description: Internal metadata\n"
        "description: Review a change\n---\n\n# Command\n",
    )
    _toml_cmd(root, "commands", "review", "Review a change")
    _toml_cmd(root, ".gemini/commands", "review", "Review a change")
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "review \u2014 descriptions match across 3 surface(s)" in out


def test_nested_description_does_not_supply_missing_top_level_description(
    tmp_path, capsys
):
    root = _sandbox(tmp_path)
    _write(
        root,
        ".claude/commands/review.md",
        "---\nmetadata:\n  description: Review a change\n---\n\n# Command\n",
    )
    _toml_cmd(root, "commands", "review", "Review a change")
    _toml_cmd(root, ".gemini/commands", "review", "Review a change")
    rc, out = _run(root, capsys)
    assert rc == 1, out
    # FW says "missing or malformed description"; D names the exact problem.
    assert ".claude/commands/review.md: missing description" in out
    assert "FAILED" in out


def test_twin_missing_antigravity_file_fails_named(tmp_path, capsys):
    # FW case: Claude command present, one TOML directory missing the file.
    root = _sandbox(tmp_path)
    (root / "commands" / "review.toml").unlink()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "missing twin file(s) for 'review': commands/review.toml" in out
    assert "FAILED" in out


def test_description_sync_reports_every_surface_description(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _toml_cmd(root, "commands", "review", "Audit a change")
    _toml_cmd(root, ".gemini/commands", "review", "Inspect a change")
    _claude_cmd(root, "review", "Review a change")
    rc, out = _run(root, capsys)
    assert rc == 1, out
    assert "commands/review.toml='Audit a change'" in out
    assert ".gemini/commands/review.toml='Inspect a change'" in out
    assert ".claude/commands/review.md='Review a change'" in out
    assert "FAILED" in out


def test_missing_toml_description_fails_named(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, ".gemini/commands/review.toml", 'prompt = "Run command"\n')
    rc, out = _run(root, capsys)
    assert rc == 1
    assert ".gemini/commands/review.toml: missing description" in out
    assert "FAILED" in out
