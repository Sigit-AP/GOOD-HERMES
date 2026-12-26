"""B-PC-03: short-name skill aliases in the skill-command map.

Eight short names resolve to their canonical long-slug skills via a second
pass in ``scan_skill_commands`` (``agent/skill_commands.py``). Alias entries
are copies of the canonical dicts tagged ``alias_of`` only on the copy;
canonical entries stay untagged and unmutated. ``review``/``plan`` stay core
commands and are not aliased here; ``ship`` was activated by B-PC-04 (see
``tests/agent/test_ship_skill_fanout.py``).

Equivalence status per alias is the corrected B-PC-00 table (DB-BPC00-build);
this file asserts registration/mechanics only and claims no equivalence.
"""

from unittest.mock import patch

from agent.skill_commands import (
    build_skill_invocation_message,
    resolve_skill_command_key,
    scan_skill_commands,
)
from hermes_cli.commands import resolve_command

ALIASES = {
    "a11y": "accessibility-engineering",
    "build": "incremental-implementation",
    "code-simplify": "code-simplification",
    "constraints": "constraint-driven-development",
    "planning": "planning-and-task-breakdown",
    "spec": "spec-driven-development",
    "test": "test-driven-development",
    "webperf": "performance-optimization",
}


def _make_skill(skills_dir, name, body=None):
    skill_dir = skills_dir / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        f"name: {name}\n"
        f"description: Description for {name}.\n"
        "---\n\n"
        f"# {name}\n\n{body or f'Body of {name}.'}\n",
        encoding="utf-8",
    )
    return skill_dir


def _make_all_canonical(skills_dir):
    for canonical in ALIASES.values():
        _make_skill(skills_dir, canonical)


def test_all_eight_short_aliases_register_pointing_at_canonical(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_all_canonical(tmp_path)
        commands = scan_skill_commands()
        resolved = {
            alias: resolve_skill_command_key(alias) for alias in ALIASES
        }

    for alias, canonical in ALIASES.items():
        alias_key = f"/{alias}"
        canonical_key = f"/{canonical}"
        assert alias_key in commands, alias
        assert canonical_key in commands, canonical
        assert commands[alias_key]["skill_md_path"] == commands[canonical_key]["skill_md_path"]
        assert commands[alias_key]["skill_dir"] == commands[canonical_key]["skill_dir"]
        assert commands[alias_key]["name"] == canonical
        assert resolved[alias] == alias_key
    # Exactly the 8 canonicals + 8 aliases in this fixture (the B-PC-04
    # shipping-and-launch canonical is not created here, so /ship is absent).
    assert set(commands) == {
        *(f"/{c}" for c in ALIASES.values()),
        *(f"/{a}" for a in ALIASES),
    }


def test_alias_entries_are_copies_canonical_untagged_and_unmutated(tmp_path):
    """F6 copy semantics: identity differs, marker only on the copy, and
    mutating an alias entry never touches the canonical entry."""
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_all_canonical(tmp_path)
        commands = scan_skill_commands()

        for alias, canonical in ALIASES.items():
            alias_entry = commands[f"/{alias}"]
            canonical_entry = commands[f"/{canonical}"]
            assert alias_entry is not canonical_entry
            assert alias_entry["alias_of"] == f"/{canonical}"
            assert "alias_of" not in canonical_entry

        # Behavioral copy check: mutate every alias copy, canonicals intact.
        snapshot = {
            f"/{c}": dict(commands[f"/{c}"]) for c in ALIASES.values()
        }
        for alias in ALIASES:
            commands[f"/{alias}"]["description"] = "MUTATED-ALIAS"
            commands[f"/{alias}"]["name"] = "mutated"
        for canonical_key, before in snapshot.items():
            assert commands[canonical_key] == before
            assert "alias_of" not in commands[canonical_key]


def test_build_skill_invocation_message_via_short_alias(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_all_canonical(tmp_path)
        scan_skill_commands()
        msg = build_skill_invocation_message("/a11y", "audit this page")
    assert msg is not None
    assert "Body of accessibility-engineering." in msg


def test_review_and_plan_stay_core_never_skill(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_all_canonical(tmp_path)
        commands = scan_skill_commands()
        review_skill_key = resolve_skill_command_key("review")
        plan_skill_key = resolve_skill_command_key("plan")
        planning_skill_key = resolve_skill_command_key("planning")

    assert resolve_command("review") is not None
    assert resolve_command("plan") is not None
    assert review_skill_key is None
    assert plan_skill_key is None
    assert "/review" not in commands
    assert "/plan" not in commands
    # planning (skill alias) and plan (core) coexist without collision.
    assert planning_skill_key == "/planning"
    assert resolve_command("planning") is None


def test_ship_aliased_by_bpc04(tmp_path):
    """Supersedes the B-PC-03 slice-scoped negative: B-PC-04 activates
    ``ship`` -> ``shipping-and-launch`` on this same alias map."""
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_all_canonical(tmp_path)
        _make_skill(tmp_path, "shipping-and-launch")
        commands = scan_skill_commands()
        ship_key = resolve_skill_command_key("ship")
    assert "/shipping-and-launch" in commands
    assert "/ship" in commands
    assert ship_key == "/ship"
    assert commands["/ship"]["skill_md_path"] == commands["/shipping-and-launch"]["skill_md_path"]
    assert commands["/ship"]["alias_of"] == "/shipping-and-launch"
    assert "alias_of" not in commands["/shipping-and-launch"]


def test_short_aliases_never_enter_core_registry():
    """Negative probe: aliases live only in the skill map, not CommandDef."""
    for alias in ALIASES:
        assert resolve_command(alias) is None, alias


def test_alias_absent_when_canonical_skill_absent(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_skill(tmp_path, "spec-driven-development")
        commands = scan_skill_commands()
    assert commands["/spec"]["alias_of"] == "/spec-driven-development"
    for alias in ALIASES:
        if alias != "spec":
            assert f"/{alias}" not in commands


def test_existing_short_key_wins_over_alias(tmp_path):
    """First-wins guard: a real skill already claiming /a11y is not replaced."""
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_skill(tmp_path, "accessibility-engineering")
        _make_skill(tmp_path, "a11y", body="The real a11y skill.")
        commands = scan_skill_commands()
    assert commands["/a11y"]["name"] == "a11y"
    assert "alias_of" not in commands["/a11y"]
    assert commands["/a11y"]["skill_md_path"].endswith("a11y\\SKILL.md") or \
        commands["/a11y"]["skill_md_path"].endswith("a11y/SKILL.md")
