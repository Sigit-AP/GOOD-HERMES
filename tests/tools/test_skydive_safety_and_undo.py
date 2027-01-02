"""TDD tests for Global Path 3: Safety Gate Merger, Private Mode, Password Guard, App Notes & Stateful Undo."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_skydive_gate_and_app_notes_from_unified_codebase():
    from tools.computer_use.skydive import app_notes, gate

    assert gate.risky_words("Delete all files permanently") is True
    assert gate.risky_words("Open calculator") is False
    assert gate.is_input("computer.app('Notes').click(1)") is True
    assert gate.is_input("computer.app('Notes').read()") is False
    assert app_notes.is_app_notes({"Mail": ["Sign emails with 'Best, Sam'"]}) is True
    assert app_notes.is_app_notes("not-a-dict") is False


def test_private_mode_scope_enforces_single_app_ast_isolation():
    from tools.computer_use.skydive.scope import OneApp

    scope = OneApp("Mail")
    assert scope.refusal("computer.app('Mail').read()") is None
    assert scope.refusal("computer.app('Terminal').read()") is not None
    assert scope.refusal("eval('1+1')") is not None
    assert scope.refusal("import os\nos.system('rm -rf /')") is not None


def test_unified_hermes_gate_bridge_combines_private_mode_and_normal_safe():
    from tools.computer_use.skydive.hermes_gate_bridge import (
        SafetyMode,
        evaluate_unified_step,
    )

    res_read = evaluate_unified_step(
        title="Read Mail inbox",
        code="computer.app('Mail').read()",
        safety_mode=SafetyMode.SAFE,
        private_app="Mail",
    )
    assert res_read.decision == "allow"

    res_private_block = evaluate_unified_step(
        title="Read Terminal",
        code="computer.app('Terminal').read()",
        safety_mode=SafetyMode.NORMAL,
        private_app="Mail",
    )
    assert res_private_block.decision == "refuse"
    assert res_private_block.private_refusal is not None

    res_every = evaluate_unified_step(
        title="Click harmless button",
        code="computer.app('Notes').click(3)",
        safety_mode=SafetyMode.ASK_EVERY_CLICK,
    )
    assert res_every.decision == "confirm"

    res_risky = evaluate_unified_step(
        title="Delete invoice permanently",
        code="computer.app('Mail').click(9)",
        safety_mode=SafetyMode.SAFE,
    )
    assert res_risky.decision == "confirm"
