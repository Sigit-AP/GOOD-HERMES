"""B-PC-05: gateway menus (Telegram/Discord) show canonical skill names only.

Short aliases (``/a11y``, ``/ship``, ...) registered by B-PC-03/04 are copies of
the canonical skill entry tagged ``alias_of`` (see
``agent.skill_commands._apply_short_skill_aliases``). Typed dispatch still
resolves them, but menu surfaces must not advertise both spellings of the
same ``skill_md_path``: every duplicate burns a slot of Telegram's cap.
"""

from unittest.mock import patch

import hermes_cli.commands_platforms as commands_platforms
from agent.skill_commands import resolve_skill_command_key
from hermes_cli.commands_platforms import (
    _collect_gateway_skill_entries,
    _sanitize_telegram_name,
    discord_skill_commands_by_category,
    telegram_menu_commands,
)

# short -> canonical frontmatter name (``_SHORT_SKILL_ALIASES``, 9 entries).
ALIASES = {
    "a11y": "accessibility-engineering",
    "build": "incremental-implementation",
    "code-simplify": "code-simplification",
    "constraints": "constraint-driven-development",
    "planning": "planning-and-task-breakdown",
    "spec": "spec-driven-development",
    "test": "test-driven-development",
    "webperf": "performance-optimization",
    "ship": "shipping-and-launch",
}


def _fake_skill_map(skills_dir):
    """Canonical entries plus alias copies, mirroring the scan's copy semantics."""
    fake = {}
    for short, canonical in ALIASES.items():
        entry = {
            "name": canonical,
            "description": f"{canonical} skill",
            "skill_md_path": f"{skills_dir}/{canonical}/SKILL.md",
            "skill_dir": f"{skills_dir}/{canonical}",
        }
        fake[f"/{canonical}"] = entry
        alias_entry = dict(entry)
        alias_entry["alias_of"] = f"/{canonical}"
        fake[f"/{short}"] = alias_entry
    return fake


def _harness(tmp_path, monkeypatch, fake_cmds):
    """Patch menu sources to the fake map: 1 fake core command, no plugins/bundles."""
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir(exist_ok=True)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr("agent.skill_commands.get_skill_commands", lambda: fake_cmds)
    monkeypatch.setattr("tools.skills_tool.SKILLS_DIR", skills_dir)
    monkeypatch.setattr("agent.skill_utils.get_external_skills_dirs", lambda: [])
    monkeypatch.setattr("agent.skill_utils.get_project_skills_dirs", lambda: [])
    monkeypatch.setattr("agent.skill_utils.get_disabled_skill_names", lambda platform=None: set())
    monkeypatch.setattr("hermes_cli.plugins.get_plugin_commands", lambda: {})
    monkeypatch.setattr(commands_platforms, "_gateway_bundles", lambda: [])
    monkeypatch.setattr(
        commands_platforms, "telegram_bot_commands", lambda include_plugins=True: [("core_one", "Core one")]
    )
    monkeypatch.setattr(
        commands_platforms,
        "_telegram_command_menu_config",
        lambda: {"max_commands": 100, "priority_mode": "prepend", "priority": []},
    )
    return skills_dir


def test_telegram_menu_shows_canonical_only_no_alias_duplicates(tmp_path, monkeypatch):
    skills_dir = tmp_path / "skills"
    fake_cmds = _fake_skill_map(skills_dir)
    _harness(tmp_path, monkeypatch, fake_cmds)

    # Collector level: no two entries share a skill_md_path, canonical keys present.
    entries, _hidden = _collect_gateway_skill_entries(
        platform="telegram", max_slots=None, reserved_names={"core_one"},
        desc_limit=40, sanitize_name=_sanitize_telegram_name,
    )
    skill_paths = [fake_cmds[cmd_key]["skill_md_path"] for _n, _d, cmd_key, _r in entries if cmd_key]
    assert len(skill_paths) == len(set(skill_paths)), "duplicate skill_md_path in menu collection"
    entry_keys = {cmd_key for _n, _d, cmd_key, _r in entries}
    for short, canonical in ALIASES.items():
        assert f"/{canonical}" in entry_keys, f"canonical /{canonical} missing from menu"
        assert f"/{short}" not in entry_keys, f"alias /{short} duplicates /{canonical} in menu"

    # Menu level, cap raised above the candidate count so the cap cannot be
    # what hides the alias (F6: canonical presence asserted, not vacuous).
    menu, hidden = telegram_menu_commands(max_commands=100)
    names = [name for name, _desc in menu]
    assert hidden == 0
    for short, canonical in ALIASES.items():
        assert _sanitize_telegram_name(canonical) in names
        assert _sanitize_telegram_name(short) not in names


def test_telegram_menu_hidden_count_reported_when_over_cap(tmp_path, monkeypatch):
    fake_cmds = _fake_skill_map(tmp_path / "skills")
    _harness(tmp_path, monkeypatch, fake_cmds)

    # 1 core + 9 canonical skills = 10 candidates; aliases must not add to it.
    menu, hidden = telegram_menu_commands(max_commands=5)
    assert len(menu) == 5
    assert hidden == 5


def test_discord_autocomplete_canonical_only(tmp_path, monkeypatch):
    fake_cmds = _fake_skill_map(tmp_path / "skills")
    _harness(tmp_path, monkeypatch, fake_cmds)

    categories, uncategorized, _hidden = discord_skill_commands_by_category(set())
    listed = {cmd_key for _n, _d, cmd_key in uncategorized}
    for bucket in categories.values():
        listed.update(cmd_key for _n, _d, cmd_key in bucket)
    for short, canonical in ALIASES.items():
        assert f"/{canonical}" in listed, f"canonical /{canonical} missing from Discord picker"
        assert f"/{short}" not in listed, f"alias /{short} duplicates /{canonical} in Discord picker"


def test_short_aliases_still_resolve_for_typed_dispatch(tmp_path, monkeypatch):
    fake_cmds = _fake_skill_map(tmp_path / "skills")
    _harness(tmp_path, monkeypatch, fake_cmds)

    # Dispatch != menu: typed /<short> keeps resolving to the alias entry.
    for short, canonical in ALIASES.items():
        assert resolve_skill_command_key(short) == f"/{short}"
        assert resolve_skill_command_key(canonical) == f"/{canonical}"
