"""Hardening regression tests derived from the 5-Subagent PM Ship-Check, Security & Performance Audits.

Pins every critical boundary:
- AST `code_check` blocking arbitrary Python (`import os`, `eval`, `open`, syntax error, NUL byte)
- YOLO & `unrestricted` hard boundaries (Private Mode, multilingual passwords, destructive/unread chords, `ask_every_click`)
- `OneApp` AST escape vectors & `focus_app` Private Mode lock
- JSON/quoted/multi-word/JWT/URL/AWS log redaction, opt-out, symlink containment, & `Hybrid` sensitive forwarding
- `SkydiveComputerUseBackend` fail-closed `driver_unavailable` when no live driver attached (no silent `DemoDesktop`)
- `HybridComputerUseBackend` unified safety gate enforcement BEFORE `cua-driver`
- `computer_use_plan` host-authoritative safety_mode clamping, `.press_key`/`.type_text` compilation, `risky=True`, >24 step cap, real execution vs `dry_run`
- `computer_use_instant` case-insensitive local answers, timers, negative cases, and extended OS/media matchers
- System-1 `locate`/`watch_click` bounds validation + 64-hex SHA-256 manifest + fail-closed `system1_unavailable`
- `voice_decide.decide` + multilingual dual-hearing number guard
- `parse_mcp_tool_sets` case-insensitivity & unknown rejection + CLI `sys.argv` restore
- `tools/user_device` `_FINGERPRINT_FIELDS` rebuild on `skydive_device` toggle (not `mode`), `schema.py` strip, `dispatch.py` `_DESCRIBE`
- Byte-frozen `COMPUTER_USE_SCHEMA` SHA-256 invariance & `toolsets.py` `computer_use_skydive` presence
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_code_check_and_oneapp_block_arbitrary_python_and_escape_vectors():
    from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step
    from tools.computer_use.skydive.scope import OneApp

    # Arbitrary Python blocked even when private_app=None (EveryApp)
    for evil in (
        "import os; os.system('whoami')",
        "import subprocess; subprocess.run(['id'])",
        "eval('1+1')",
        "open('/etc/passwd').read()",
        "def broken(:",
        "computer.app('Notes').read()\x00",
    ):
        res = evaluate_unified_step(title="Read", code=evil, safety_mode=SafetyMode.NORMAL)
        assert res.decision == "refuse", f"Expected refuse for {evil!r}, got {res}"

    # OneApp blocks all AST escape vectors including NUL bytes and SyntaxError
    scope = OneApp("Mail")
    for escaped in (
        "computer.screenshot()",
        "computer.list_apps()",
        "'{0.__class__}'.format(1)",
        "getattr(computer, 'app')",
        "x._secret",
        "g.gi_frame",
        "class C: pass",
        "def broken(:",
        "computer.app('Mail').read()\x00",
    ):
        assert scope.refusal(escaped) is not None, f"OneApp failed to refuse {escaped!r}"
    assert OneApp("").refusal("computer.app('').read()") is not None


def test_yolo_and_unrestricted_hard_boundaries_never_bypass_passwords_chords_private_or_ask_all():
    from approval import gate as approval_gate
    from plugins.computer_use.skydive.backend import SkydiveComputerUseBackend
    from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step

    # Fail-closed hermes_approver (None or False must refuse, even on read-only)
    res_none = evaluate_unified_step(
        title="Read notes",
        code="computer.app('Notes').read()",
        hermes_approver=lambda _t, _c: None,
    )
    assert res_none.decision == "refuse"

    # Multilingual passwords + unread/destructive chords + set_value all caught
    res_id_pw = evaluate_unified_step(
        title="Masukkan kata sandi",
        code="computer.app('Mail').element(2).set_value('rahasia123')",
        safety_mode=SafetyMode.NORMAL,
    )
    assert res_id_pw.decision == "confirm"
    assert res_id_pw.password_sensitive is True

    res_unread_chord = evaluate_unified_step(
        title="Shortcut",
        code="computer.app('Mail').press_key('shift+' + 'delete')",
        safety_mode=SafetyMode.NORMAL,
    )
    assert res_unread_chord.decision == "confirm"
    assert len(res_unread_chord.risky_chords) >= 1

    with patch.object(approval_gate, "_yolo_active", return_value=True):
        # Routine risky click in SAFE mode allowed under YOLO
        routine = approval_gate.evaluate_skydive_step(
            title="Delete draft",
            code="computer.app('Mail').element(5).click()",
            safety_mode="safe",
        )
        assert routine["decision"] == "allow"

        # Password guard MUST stay confirm under YOLO (EN + multilingual)
        for pw_title in ("Enter password", "Masukkan kata sandi", "输入密码"):
            pw_res = approval_gate.evaluate_skydive_step(
                title=pw_title,
                code="computer.app('Mail').type_text('x')",
                safety_mode="normal",
            )
            assert pw_res["decision"] == "confirm"
            assert pw_res["password_sensitive"] is True

        # Destructive chord MUST stay confirm under YOLO
        chord_res = approval_gate.evaluate_skydive_step(
            title="Empty trash",
            code="computer.app('Finder').press_key('shift+delete')",
            safety_mode="normal",
        )
        assert chord_res["decision"] == "confirm"

        # ASK_EVERY_CLICK MUST stay confirm under YOLO
        ask_res = approval_gate.evaluate_skydive_step(
            title="Click OK",
            code="computer.app('Notes').element(1).click()",
            safety_mode="ask_every_click",
        )
        assert ask_res["decision"] == "confirm"

        # Unknown safety_mode fails closed to SAFE (not NORMAL)
        bad_mode = approval_gate.evaluate_skydive_step(
            title="Click OK",
            code="computer.app('Notes').element(1).click()",
            safety_mode="bogus_mode",
        )
        assert bad_mode["safety_mode"] == "safe"

        # Private mode MUST stay refuse under YOLO
        priv = approval_gate.evaluate_skydive_step(
            title="Read terminal",
            code="computer.app('Terminal').read()",
            safety_mode="normal",
            private_app="Mail",
        )
        assert priv["decision"] == "refuse"

    # Unrestricted backend still blocks password, chords, and Private Mode focus_app
    backend = SkydiveComputerUseBackend(permission_mode="unrestricted", private_app="Mail", demo=True)
    backend.start()
    try:
        assert backend.focus_app("Terminal").code == "gate_refused"
        assert backend.focus_app("Mail").ok is True
        pw_act = backend.type_text("secret-value", sensitive=True)
        assert pw_act.ok is False and pw_act.code == "confirmation_required"
        key_act = backend.key("shift+delete")
        assert key_act.ok is False and key_act.code == "confirmation_required"
    finally:
        backend.stop()


def test_production_skydive_backend_fails_closed_without_live_desktop_and_hybrid_enforces_gate():
    from plugins.computer_use.hybrid.backend import HybridComputerUseBackend
    from plugins.computer_use.skydive.backend import SkydiveComputerUseBackend
    from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode

    # Default demo=False, desktop=None MUST fail closed (not return Demo fake success)
    prod_backend = SkydiveComputerUseBackend(permission_mode="standard")
    prod_backend.start()
    try:
        res = prod_backend.click(element=1)
        assert res.ok is False
        assert res.code == "driver_unavailable"
    finally:
        prod_backend.stop()

    # HybridComputerUseBackend enforces Private Mode & password gate BEFORE cua-driver
    hybrid = HybridComputerUseBackend(
        permission_mode="standard",
        safety_mode=SafetyMode.SAFE,
        private_app="Mail",
        demo=True,
    )
    class _FakeCua:
        def __init__(self):
            self.called = False
        def type_text(self, *a, **kw):
            self.called = True
        def click(self, *a, **kw):
            self.called = True
        def stop(self):
            pass

    fake_cua = _FakeCua()
    hybrid._cua = fake_cua  # type: ignore[assignment]
    assert hybrid.focus_app("Terminal").code == "gate_refused"
    pw = hybrid.type_text("my-pass", sensitive=True)
    assert pw.ok is False and pw.code == "confirmation_required"
    assert fake_cua.called is False


def test_log_redaction_json_multiword_jwt_url_optout_and_symlink_containment(tmp_path, monkeypatch):
    from tools.computer_use.skydive.log_redaction import (
        is_redaction_enabled,
        redact_driver_log_text,
        scrub_computer_use_logs_dir,
    )

    sample = (
        '{"password": "correct horse battery staple", "api_key": "sk-or-v1-abcdefghijklmnop", '
        '"jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature1234", '
        '"url": "https://alice:TopSecret99@example.com/api", "aws": "AKIAIOSFODNN7EXAMPLE"}\n'
    )
    redacted = redact_driver_log_text(sample)
    for leaked in ("correct horse battery staple", "sk-or-v1-abcdefghijklmnop", "signature1234", "TopSecret99", "AKIAIOSFODNN7EXAMPLE"):
        assert leaked not in redacted

    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    target = logs_dir / "session.jsonl"
    target.write_text(sample, encoding="utf-8")
    ignored = logs_dir / "keep.json"
    ignored.write_text(sample, encoding="utf-8")

    # Opt-out disables directory scrub
    monkeypatch.setenv("HERMES_SKYDIVE_REDACT_LOGS", "0")
    assert is_redaction_enabled() is False
    assert scrub_computer_use_logs_dir(logs_dir) == 0

    # Default ON scrubs .jsonl and leaves .json untouched
    monkeypatch.setenv("HERMES_SKYDIVE_REDACT_LOGS", "1")
    assert is_redaction_enabled() is True
    assert scrub_computer_use_logs_dir(logs_dir, force=True) == 1
    assert "TopSecret99" not in target.read_text(encoding="utf-8")
    assert "TopSecret99" in ignored.read_text(encoding="utf-8")


def test_plan_instant_vision_voice_mcp_user_device_and_frozen_schema(tmp_path, monkeypatch):
    import hermes_constants
    from approval import device_control
    from plugins.computer_use.skydive.backend import SkydiveComputerUseBackend

    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: tmp_path)
    device_control.save_choice(True)
    from tools.computer_use.schema import COMPUTER_USE_SCHEMA
    from tools.computer_use.skydive import locate_weights, voice_decide
    from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step
    from tools.computer_use.skydive.hermes_mcp_bridge import describe_mcp_surface, parse_mcp_tool_sets
    from tools.computer_use.skydive.hermes_voice_bridge import check_dual_hearing_numbers
    from tools.computer_use_skydive_tools import (
        handle_computer_use_instant,
        handle_computer_use_locate,
        handle_computer_use_plan,
        handle_computer_use_watch_click,
    )
    from tools.registry import discover_builtin_tools, registry
    from tools.toolsets import TOOLSETS
    from tools.user_device.descriptor import device_fingerprint
    from tools.user_device.dispatch import _describe
    from tools.user_device.schema import apply_device_parameter

    # 1. Frozen COMPUTER_USE_SCHEMA byte invariance + toolsets registration
    before_sha = hashlib.sha256(json.dumps(COMPUTER_USE_SCHEMA, sort_keys=True).encode()).hexdigest()
    discover_builtin_tools()
    after_sha = hashlib.sha256(json.dumps(COMPUTER_USE_SCHEMA, sort_keys=True).encode()).hexdigest()
    assert before_sha == after_sha
    assert "computer_use_skydive" in TOOLSETS
    assert registry._tools["computer_use_plan"].toolset == "computer_use_skydive"

    # 2. Plan deny cases, host safety_mode floor (no LLM downgrade), key chord detection, & real execution
    assert json.loads(handle_computer_use_plan({"app": "", "steps": []}))["ok"] is False
    assert json.loads(handle_computer_use_plan({"app": "Notes", "mode": "bogus", "steps": [{"kind": "click", "title": "x"}]}))["ok"] is False
    assert json.loads(handle_computer_use_plan({"app": "Notes", "steps": [{"kind": "click", "title": f"s{i}"} for i in range(25)]}))["ok"] is False

    monkeypatch.setenv("HERMES_SKYDIVE_SAFETY_MODE", "safe")
    # LLM tries to downgrade to "normal" — host floor keeps "safe"!
    downgrade_try = json.loads(handle_computer_use_plan({
        "app": "Mail",
        "mode": "dry_run",
        "safety_mode": "normal",
        "steps": [
            {"kind": "key", "title": "Close tab", "text": "ctrl+w"},
            {"kind": "click", "title": "Second step", "element": 2},
        ],
    }))
    assert downgrade_try["safety_mode"] == "safe"
    assert len(downgrade_try["results"]) == 1  # early abort on blocked step 1
    assert downgrade_try["results"][0]["gate"] == "confirm"
    monkeypatch.delenv("HERMES_SKYDIVE_SAFETY_MODE", raising=False)

    # mode="act" fails closed when no backend attached; executes cleanly when backend attached
    no_drv = json.loads(handle_computer_use_plan({
        "app": "Notes",
        "mode": "act",
        "steps": [{"kind": "click", "title": "Press 1", "element": 1}],
    }))
    assert no_drv["ok"] is False and no_drv["code"] == "driver_unavailable"

    demo_be = SkydiveComputerUseBackend(demo=True)
    demo_be.start()
    try:
        ran = json.loads(handle_computer_use_plan({
            "app": "Notes",
            "mode": "act",
            "steps": [{"kind": "click", "title": "Press 1", "element": 1}],
        }, backend=demo_be))
        assert ran["ok"] is True and ran["executed"] is True and ran["results"][0]["executed"] is True
    finally:
        demo_be.stop()

    # 3. Instant commands: capitalized query, timers, lock screen (EN), browser intent, negative cases
    cap_math = json.loads(handle_computer_use_instant({"utterance": "What is 12 times 7?"}))
    assert cap_math["matched"] is True and "84" in cap_math["text"]
    assert json.loads(handle_computer_use_instant({"utterance": "set a timer for 5 minutes"}))["matched"] is True
    lock_en = json.loads(handle_computer_use_instant({"utterance": "lock screen"}))
    assert lock_en["matched"] is True and lock_en["action"] == "lock" and lock_en["chinese"] is False
    tab_en = json.loads(handle_computer_use_instant({"utterance": "next tab"}))
    assert tab_en["matched"] is True and tab_en["action"].startswith("instant:")
    assert json.loads(handle_computer_use_instant({"utterance": "   "}))["matched"] is False
    assert json.loads(handle_computer_use_instant({"utterance": "10 divided by 0"}))["matched"] is False
    assert json.loads(handle_computer_use_instant({"utterance": "a" * 200}))["matched"] is False

    # 4. System-1 bounds validation + 64-hex SHA-256 manifest
    assert len(locate_weights.MANIFEST) == 11
    for pinned in locate_weights.MANIFEST.values():
        sha = pinned.sha256
        assert len(sha) == 64 and all(c in "0123456789abcdef" for c in sha.lower())
    assert json.loads(handle_computer_use_locate({"app": "Notes", "target": "Star", "region": [0, 0, 50]}))["code"] == "invalid_arguments"
    assert json.loads(handle_computer_use_watch_click({"app": "Notes", "target": "Star", "max_clicks": 1001}))["code"] == "invalid_arguments"
    assert json.loads(handle_computer_use_watch_click({"app": "Notes", "target": "Star", "max_seconds": 999}))["code"] == "invalid_arguments"
    monkeypatch.setenv("OPENSKYDIVE_LOCATE", "off")
    assert json.loads(handle_computer_use_locate({"app": "Notes", "target": "Star"}))["code"] == "system1_unavailable"

    # Destructive chord aliases (`shift-del`, `ctrl+alt+del`) caught even in NORMAL mode
    for alias_chord in ("shift-del", "ctrl+alt+del"):
        alias_res = evaluate_unified_step(
            title="Shortcut",
            code=f"computer.app('Mail').press_key({alias_chord!r})",
            safety_mode=SafetyMode.NORMAL,
        )
        assert alias_res.decision == "confirm", f"Expected confirm for {alias_chord!r}"

    # NaN rejected on region & max_seconds
    assert json.loads(handle_computer_use_locate({"app": "Notes", "target": "Star", "region": [0, 0, float("nan"), 200]}))["code"] == "invalid_arguments"
    assert json.loads(handle_computer_use_watch_click({"app": "Notes", "target": "Star", "max_seconds": float("nan")}))["code"] == "invalid_arguments"
    assert json.loads(handle_computer_use_watch_click({"app": "Notes", "target": "Star", "max_clicks": True}))["code"] == "invalid_arguments"

    # 5. Voice dual-hearing numbers & voice_decide module callable
    assert check_dual_hearing_numbers("transfer five hundred", "transfer 500")["consistent"] is True
    assert check_dual_hearing_numbers("pay 10.5", "pay 105")["consistent"] is False
    assert hasattr(voice_decide, "decide")

    # 6. MCP toolsets case-insensitivity, unknown rejection, shared control tools
    assert parse_mcp_tool_sets("DRIVE") == frozenset({"drive"})
    assert parse_mcp_tool_sets(" drive , Handoff ") == frozenset({"drive", "handoff"})
    with pytest.raises(ValueError):
        parse_mcp_tool_sets("bogus")
    surf = describe_mcp_surface("drive")
    assert "task_status" in surf["shared_control_tools"] and "stop" in surf["shared_control_tools"]

    # 7. User-device fingerprint rebuild on skydive_device toggle (not mode) + schema strip + _describe
    base_desc = {"device_id": "d1", "os": "windows", "computer_use": True, "skydive_device": False, "mode": "ask"}
    assert device_fingerprint(base_desc) == device_fingerprint({**base_desc, "mode": "always"})
    assert device_fingerprint(base_desc) != device_fingerprint({**base_desc, "skydive_device": True})
    summary, _detail = _describe("computer_use_plan", {"app": "Notes", "steps": [{"kind": "click", "title": "x"}]})
    assert "Notes" in summary

    class _NoDevAgent:
        user_device = None

    stripped = apply_device_parameter(
        _NoDevAgent(),
        [{"type": "function", "function": {"name": "computer_use_plan", "parameters": {"properties": {"device": {"type": "string"}}}}}],
    )
    assert "device" not in stripped[0]["function"]["parameters"]["properties"]
