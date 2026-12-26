"""B-PC-04: ``/ship`` alias + three-persona fan-out procedure in the
``shipping-and-launch`` skill body.

Static gate: the SKILL.md body names the three Phase A personas, prescribes
ONE ``delegate_task`` call whose ``tasks`` array sets ``persona`` per task,
carries the Phase B merge, the Phase C GO/NO-GO template with a mandatory
rollback plan, and Rules 1-5 (restored from FW ``commands/ship.toml``).

Bridge gate (no live model): the persona names/descriptions are parsed out of
the body itself and fed as fixture input to one real ``delegate_task`` call
through the B-PC-02 ``persona`` path; asserts each built child receives its
own persona body in ``context`` and no other persona's. This proves the
contract the procedure text relies on — not that a live model will follow
the text (that remains U03/UNVERIFIED).

Alias gate: ``ship`` registers on the B-PC-03 short-alias map as a copy-dict
(F6: canonical entry untagged/unmutated) pointing at ``shipping-and-launch``,
and never enters the core ``COMMAND_REGISTRY``.
"""

import copy
import json
import re
import types
from pathlib import Path
from unittest.mock import patch

import pytest

from agent.agent_skills_quality import PERSONAS, get_persona
from agent.skill_commands import (
    build_skill_invocation_message,
    resolve_skill_command_key,
    scan_skill_commands,
)
from hermes_cli.commands import resolve_command

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_MD = REPO_ROOT / "skills" / "agent-skills" / "shipping-and-launch" / "SKILL.md"

EXPECTED_PERSONAS = ["code-reviewer", "security-auditor", "test-engineer"]
# Discriminating body fragments, one per persona (own-read of the persona
# bodies via get_persona in DB-BPC02-build / test_delegate_persona.py).
PERSONA_MARKERS = {
    "code-reviewer": "## Review Framework",
    "security-auditor": "# Security Auditor",
    "test-engineer": "# Test Engineer",
}

CREDS = {
    "provider": None,
    "model": None,
    "base_url": None,
    "api_key": None,
    "api_mode": None,
}


def _body() -> str:
    return SKILL_MD.read_text(encoding="utf-8")


def _phase_a_entries(body: str):
    """(name, description) pairs parsed from the body's Phase A list."""
    section = body.split("Phase A — Parallel fan-out", 1)[1].split("Phase B", 1)[0]
    entries = re.findall(r"^\d+\.\s+\*\*`([^`]+)`\*\*\s+—\s+(.+)$", section, re.MULTILINE)
    return [(name.strip(), desc.strip()) for name, desc in entries]


# ---------------------------------------------------------------------------
# Static gate: the restored procedure is present in the body
# ---------------------------------------------------------------------------


def test_body_names_all_three_phase_a_personas():
    entries = _phase_a_entries(_body())
    assert [name for name, _desc in entries] == EXPECTED_PERSONAS
    for name in EXPECTED_PERSONAS:
        assert name in PERSONAS  # loader keys the procedure relies on (B-PC-01/02)


def test_body_prescribes_single_delegate_task_call_with_per_task_persona():
    body = _body()
    assert "one** `delegate_task` call" in body
    assert "`tasks` array" in body
    assert "`persona` parameter" in body
    # The generic pre-B-PC-04 boilerplate step is replaced, not stacked on.
    assert "spawn personas via `delegate_task` with\na persona file" not in body
    assert "a persona file if this skill ships one" not in body


def test_body_carries_phase_b_merge_phase_c_template_and_rules():
    body = _body()
    for heading in ("Phase B — Merge in main context", "Phase C — Decision and rollback", "#### Rules"):
        assert heading in body
    for axis in ("Code Quality", "Security", "Performance", "Accessibility", "Infrastructure", "Documentation"):
        assert f"**{axis}**" in body
    # Phase C template (ship.toml:42-63) incl. mandatory rollback plan.
    assert "## Ship Decision: GO | NO-GO" in body
    assert "### Blockers (must fix before ship)" in body
    assert "### Rollback plan" in body
    assert "Trigger conditions:" in body and "Rollback procedure:" in body
    assert "### Specialist reports (full)" in body
    # Rules 1-5 (ship.toml:67-71), incl. the narrow skip rule (Rule 5).
    assert "1. The three Phase A personas run in parallel — never sequentially." in body
    assert "2. Personas do not call each other. The main agent merges in Phase B." in body
    assert "3. The rollback plan is mandatory before any GO decision." in body
    assert "4. If any persona returns a Critical finding, the default verdict is NO-GO" in body
    assert "5. **Skip the fan-out only if all of the following are true:**" in body
    assert "2 files or fewer" in body and "under 50 lines" in body


# ---------------------------------------------------------------------------
# Bridge gate: one delegate_task call built FROM the body text (B-PC-02 path)
# ---------------------------------------------------------------------------


@pytest.fixture
def built(monkeypatch):
    """Same recording-build fixture pattern as tests/tools/test_delegate_persona.py."""
    from agent.subagents import spawn as dt

    builds = []

    def build(**kwargs):
        builds.append(kwargs)
        return types.SimpleNamespace(tool_progress_callback=None, model=kwargs.get("model"))

    monkeypatch.setattr(dt, "_build_child_preserving_parent_tools", build)
    monkeypatch.setattr(dt, "_run_single_child", lambda task_index, goal, child=None, parent_agent=None, **kw: {
        "task_index": task_index, "status": "completed", "summary": "ok", "api_calls": 1, "duration_seconds": 0})
    monkeypatch.setattr(
        "agent.subagents.routes._resolve_delegation_credentials",
        lambda *a, **k: dict(CREDS),
    )
    return builds


def test_single_delegate_call_from_body_personas_delivers_each_persona_body(monkeypatch, built):
    from agent.subagents.spawn import delegate_task

    entries = _phase_a_entries(_body())
    assert [name for name, _ in entries] == EXPECTED_PERSONAS
    tasks = [
        {"goal": f"/ship Phase A: {desc}", "context": desc, "persona": name}
        for name, desc in entries
    ]
    before = copy.deepcopy(tasks)

    monkeypatch.setattr("agent.subagents.config._load_config", lambda: {})
    parent = types.SimpleNamespace(
        session_id="root", model="parent-model", provider="openrouter",
        tool_progress_callback=None, _delegate_spinner=None, request_overrides={},
        _safe_print=lambda line: None,
    )
    payload = json.loads(delegate_task(tasks=tasks, parent_agent=parent))

    assert [r["status"] for r in payload["results"]] == ["completed"] * 3
    assert len(built) == 3  # one batch call, three children
    assert tasks == before  # caller dicts never mutated (B-PC-02 F4 copy semantics)

    for build_kwargs, (name, desc) in zip(built, entries):
        ctx = build_kwargs["context"]
        # Labelled wrapper prepended by the B-PC-02 coercion.
        assert ctx.startswith(f"PERSONA: {name}\n\n")
        assert PERSONA_MARKERS[name] in ctx
        assert get_persona(name).text in ctx
        assert desc in ctx  # the body's own task description rode along
        for other in EXPECTED_PERSONAS:
            if other != name:
                assert f"PERSONA: {other}" not in ctx  # no cross-persona leakage


# ---------------------------------------------------------------------------
# Alias gate: /ship on the B-PC-03 map, copy-dict semantics (F6)
# ---------------------------------------------------------------------------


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


def test_ship_alias_registers_as_copy_of_canonical(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_skill(tmp_path, "shipping-and-launch")
        commands = scan_skill_commands()
        ship_key = resolve_skill_command_key("ship")

    assert ship_key == "/ship"
    assert "/shipping-and-launch" in commands and "/ship" in commands
    alias_entry = commands["/ship"]
    canonical_entry = commands["/shipping-and-launch"]
    assert alias_entry["skill_md_path"] == canonical_entry["skill_md_path"]
    assert alias_entry["skill_dir"] == canonical_entry["skill_dir"]
    assert alias_entry["name"] == "shipping-and-launch"
    # F6: marker only on the copy; canonical entry untagged and unmutated.
    assert alias_entry is not canonical_entry
    assert alias_entry["alias_of"] == "/shipping-and-launch"
    assert "alias_of" not in canonical_entry


def test_ship_alias_absent_when_canonical_absent_and_not_core(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_skill(tmp_path, "spec-driven-development")
        commands = scan_skill_commands()
    assert "/ship" not in commands  # fail-safe: no canonical skill, no alias
    assert resolve_command("ship") is None  # never a core CommandDef (D4)


def test_build_skill_invocation_message_via_ship_alias(tmp_path):
    with patch("tools.skills_tool.SKILLS_DIR", tmp_path):
        _make_skill(tmp_path, "shipping-and-launch", body="Ship body marker.")
        scan_skill_commands()
        msg = build_skill_invocation_message("/ship", "release the change")
    assert msg is not None
    assert "Ship body marker." in msg
