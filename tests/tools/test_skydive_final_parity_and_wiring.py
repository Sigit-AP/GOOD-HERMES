"""Final end-to-end parity, live registry dispatch, disk existence, and Blood final-bench verification test."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_100_percent_parity_ledger_every_port_exists_on_disk():
    ledger_path = REPO_ROOT / "docs" / "skydive-integration" / "PARITY_LEDGER.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))

    assert ledger["total_files"] == 1487
    assert ledger["dropped_functional_count"] == 0
    assert ledger["counts_by_status"] == {"VERIFIED_GREEN": 1487}

    missing_on_disk: list[str] = []
    for entry in ledger["entries"]:
        assert entry["status"] == "VERIFIED_GREEN"
        assert entry["integration_mode"] != "DROPPED"
        target = REPO_ROOT / entry["target_path"]
        if entry["integration_mode"] == "PORT_1_TO_1":
            if not target.is_file():
                missing_on_disk.append(entry["target_path"])
        else:
            if not target.exists():
                missing_on_disk.append(entry["target_path"])
    assert missing_on_disk == [], f"Missing ledger targets on disk: {missing_on_disk[:10]}"

    # Verify all 7 durable PM Shipping Artifacts exist and are non-empty
    for doc_name in ("architecture.md", "flows.md", "permissions.md", "variables.md", "automation.md", "cron.md", "tests.md"):
        doc_path = REPO_ROOT / "docs" / "skydive-integration" / doc_name
        assert doc_path.is_file() and doc_path.stat().st_size > 200, f"Missing/thin PM Shipping Artifact: {doc_name}"


def test_live_hermes_registry_executes_all_skydive_tools(tmp_path, monkeypatch):
    import hermes_constants
    from approval import device_control
    from tools.registry import discover_builtin_tools, registry

    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: tmp_path)
    imported = discover_builtin_tools()
    assert "tools.computer_use_skydive_tools" in imported
    # Default OFF before wizard opt-in (enforced at both registry.dispatch and handler layer)
    assert device_control.is_enabled() is False
    blocked = json.loads(registry.dispatch("computer_use_instant", {"utterance": "what is 12 times 7?"}))
    assert blocked.get("error") == device_control.DEVICE_SETUP_REQUIRED
    from tools.computer_use_skydive_tools import handle_computer_use_instant
    direct_blocked = json.loads(handle_computer_use_instant({"utterance": "what is 12 times 7?"}))
    assert direct_blocked.get("ok") is False and direct_blocked.get("code") == "device_control_disabled"
    # Enable via owner wizard persistence on isolated tmp profile
    device_control.save_choice(True)
    assert device_control.is_enabled() is True
    for tool_name in ("computer_use_plan", "computer_use_instant", "computer_use_locate", "computer_use_watch_click"):
        assert tool_name in registry._tools, f"{tool_name} not registered by discover_builtin_tools()"

    # Execute real instant command through live registry handler
    math_out = json.loads(registry.dispatch("computer_use_instant", {"utterance": "what is 12 times 7?"}))
    assert math_out["matched"] is True
    assert "84" in math_out["text"]

    undo_out = json.loads(registry.dispatch("computer_use_instant", {"utterance": "undo that"}))
    assert undo_out["matched"] is True
    assert undo_out["action"] == "undo_that"

    # Execute real multi-step plan validation + unified gate through live registry handler
    plan_out = json.loads(
        registry.dispatch(
            "computer_use_plan",
            {
                "app": "Calculator",
                "mode": "dry_run",
                "steps": [
                    {"kind": "click", "title": "Press 1", "element": 1},
                    {"kind": "click", "title": "Press +", "element": 2},
                ],
            },
        )
    )
    assert plan_out["ok"] is True
    assert len(plan_out["results"]) == 2
    assert all(r["gate"] == "allow" for r in plan_out["results"])


def test_unified_gate_enforces_chords_password_and_real_skydive_backend(tmp_path, monkeypatch):
    import hermes_constants
    from approval import device_control
    from plugins.computer_use.skydive.backend import SkydiveComputerUseBackend
    from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step

    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: tmp_path)
    device_control.save_choice(True)

    # Risky chord flagged in safe mode
    res_chord = evaluate_unified_step(
        title="Close tab",
        code="computer.app('Chrome').press_key('ctrl+w')",
        safety_mode=SafetyMode.SAFE,
    )
    assert res_chord.decision == "confirm"
    assert len(res_chord.risky_chords) >= 1

    # Password field flagged
    res_pwd = evaluate_unified_step(
        title="Type password into login",
        code="computer.app('Mail').type_text('secret123')",
        safety_mode=SafetyMode.NORMAL,
    )
    assert res_pwd.decision == "confirm"
    assert res_pwd.password_sensitive is True

    # Verify approval.gate.evaluate_skydive_step live wiring
    from approval.gate import evaluate_skydive_step
    gate_out = evaluate_skydive_step(
        title="Delete all files permanently",
        code="computer.app('Mail').click(9)",
        safety_mode="safe",
    )
    assert gate_out["decision"] == "confirm"

    # Verify hermes_cli.voice & tools.user_device live wiring
    from hermes_cli.voice import get_live_duplex_voice_capabilities
    from tools.user_device.descriptor import device_tool_names

    assert len(get_live_duplex_voice_capabilities()["providers"]) == 6
    assert "computer_use_plan" in device_tool_names({"computer_use": True, "skydive_device": True})
    assert "computer_use_plan" not in device_tool_names({"computer_use": True})

    # Execute real multi-step plan validation + unified gate with explicit safety_mode="safe"
    from tools.registry import registry

    plan_safe = json.loads(
        registry.dispatch(
            "computer_use_plan",
            {
                "app": "Mail",
                "mode": "act",
                "safety_mode": "safe",
                "steps": [
                    {"kind": "click", "title": "Delete all messages permanently", "element": 9},
                ],
            },
        )
    )
    assert plan_safe["ok"] is True
    assert plan_safe["safety_mode"] == "safe"
    assert plan_safe["results"][0]["gate"] == "confirm"

    # Verify scripts/check_tool_discovery.py AST contract directly (even before git add)
    import importlib.util
    import subprocess

    spec = importlib.util.spec_from_file_location(
        "check_tool_discovery", REPO_ROOT / "scripts" / "check_tool_discovery.py"
    )
    assert spec is not None and spec.loader is not None
    discovery_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(discovery_mod)

    assert discovery_mod.module_registers_tools(REPO_ROOT / "tools" / "computer_use_skydive_tools.py") is True
    tracked_raw = subprocess.run(
        ["git", "ls-files", "-z", "--", "tools/*.py"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True, timeout=30,
    ).stdout
    tracked_files = [f for f in tracked_raw.split("\0") if f]
    if "tools/computer_use_skydive_tools.py" not in tracked_files:
        tracked_files.append("tools/computer_use_skydive_tools.py")
    rc, msg = discovery_mod.run_check(tracked=tracked_files)
    assert rc == 0, msg

    # Real SkydiveComputerUseBackend runs cleanly in explicit demo=True mode even inside an active asyncio event loop
    import asyncio
    backend = SkydiveComputerUseBackend(permission_mode="standard", demo=True)
    async def _run_in_loop():
        backend.start()
        backend.focus_app("Notes")
        cap = backend.capture(app="Notes")
        assert cap.app == "Notes"
        assert "Demo" in cap.note
        click_res = backend.click(element=1)
        assert click_res.ok is True
        backend.type_text("hello world")  # non-secret must NOT enter _session_secrets
        assert "hello world" not in backend._session_secrets
        backend.type_text("sk-or-v1-secret1234567890", sensitive=True)
        assert "sk-or-v1-secret1234567890" in backend._session_secrets
        backend.stop()
    asyncio.run(_run_in_loop())


def test_unified_runtime_wiring_and_polyglot_sources_present():
    from tools.computer_use.skydive import screen_stream
    from tools.computer_use.skydive.runtime_wiring import unified_device_capabilities_summary

    summary = unified_device_capabilities_summary()
    assert len(summary["schemas"]) == 4
    assert len(summary["mcp"]["tools"]) == 8
    assert len(summary["voice"]["providers"]) == 6
    assert summary["log_redaction_enabled"] is True

    # Verify screen_stream._REPO points to actual GOOD-HERMES repo root (not repo/tools)
    assert screen_stream._REPO == REPO_ROOT
    assert (REPO_ROOT / "apps" / "desktop" / "electron" / "skydive-overlay.ts").is_file()
    assert (REPO_ROOT / "apps" / "desktop" / "src" / "overlay" / "main.ts").is_file()
    assert (REPO_ROOT / "native" / "device-helper" / "Cargo.toml").is_file()
    assert (REPO_ROOT / "qc" / "skydive-qc" / "package.blood").is_file()
    if sys.platform == "win32":
        assert (REPO_ROOT / "native" / "screen-stream-win" / "ScreenStream.cs").is_file()
