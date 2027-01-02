"""Security tests for the owner-only Setup Wizard gate on GOOD-HERMES device control.

Verifies:
1. Default OFF (fail-closed) on every profile across all 5 device tools + MCP server.
2. Interactive Setup Wizard (`hermes setup device` / `setup_device_control`) can enable and disable,
   requires explicit confirmation, and refuses non-interactive or managed sessions.
3. AI models CANNOT enable, disable, or tamper with `device-control.json` via file/patch/terminal
   tools, `config.set` RPCs, or crafted JSON (`source != "wizard"`).
4. Per-profile isolation (enabling profile A never enables profile B).
"""

from __future__ import annotations

import argparse
import json
from types import SimpleNamespace

import pytest


@pytest.fixture
def isolated_profile(tmp_path, monkeypatch):
    import hermes_constants

    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: tmp_path)
    return tmp_path


def test_default_off_blocks_all_device_tools_and_mcp(isolated_profile):
    from approval import device_control as dc, profile_permissions as pp
    from hermes_cli.subcommands.computer_use import _cu_mcp
    from tools.computer_use.tool import check_computer_use_requirements, handle_computer_use
    from tools.computer_use_skydive_tools import (
        _skydive_tools_available,
        handle_computer_use_instant,
        handle_computer_use_locate,
        handle_computer_use_plan,
        handle_computer_use_watch_click,
    )

    assert dc.current_state() is None
    assert dc.is_enabled() is False
    assert check_computer_use_requirements() is False
    assert _skydive_tools_available() is False

    for tool_name in dc.DEVICE_CONTROL_TOOLS:
        assert dc.tool_refusal(tool_name) == dc.DEVICE_SETUP_REQUIRED
        assert pp.tool_refusal(tool_name) == dc.DEVICE_SETUP_REQUIRED

    # Non-device tools remain unaffected
    assert dc.tool_refusal("read_file") is None

    # Direct handler invocation fails closed with device_control_disabled
    for raw in (
        handle_computer_use({"action": "list_apps"}),
        handle_computer_use_plan({"app": "Notes", "steps": [{"kind": "click", "title": "x"}]}),
        handle_computer_use_instant({"utterance": "what is 12 times 7?"}),
        handle_computer_use_locate({"app": "Notes", "target": "Star"}),
        handle_computer_use_watch_click({"app": "Notes", "target": "Star"}),
    ):
        payload = json.loads(raw)
        assert payload["ok"] is False
        assert payload["code"] == "device_control_disabled"

    # Live MCP server refused when disabled; --print-config stays allowed
    assert _cu_mcp(SimpleNamespace(print_config=False, tools="all")) == 2
    assert _cu_mcp(SimpleNamespace(print_config=True, tools="all")) == 0


def test_wizard_enable_cancel_disable_and_noninteractive_refusal(isolated_profile, monkeypatch):
    import hermes_constants
    from approval import device_control as dc
    from hermes_cli import setup
    from hermes_cli.subcommands.setup import build_setup_parser
    from tools.computer_use_skydive_tools import _skydive_tools_available, handle_computer_use_instant

    # CLI parser accepts `hermes setup device`
    root = argparse.ArgumentParser()
    sub = root.add_subparsers(dest="command")
    build_setup_parser(sub, cmd_setup=lambda _a: None)
    parsed = root.parse_args(["setup", "device"])
    assert parsed.section == "device"

    # Non-interactive or managed sessions cannot toggle device control
    monkeypatch.setattr(setup, "is_noninteractive", lambda: True)
    assert setup.setup_device_control({}) is None
    assert dc.is_enabled() is False

    monkeypatch.setattr(setup, "is_noninteractive", lambda: False)
    # Selecting Enable (1) then declining confirmation leaves it OFF
    monkeypatch.setattr(setup, "prompt_choice", lambda *a, **k: 1)
    monkeypatch.setattr(setup, "prompt_yes_no", lambda *a, **k: False)
    assert setup.setup_device_control({}) is None
    assert dc.is_enabled() is False

    # Confirming Enable turns it ON
    monkeypatch.setattr(setup, "prompt_yes_no", lambda *a, **k: True)
    assert setup.setup_device_control({}) is True
    assert dc.is_enabled() is True
    assert _skydive_tools_available() is True
    instant_out = json.loads(handle_computer_use_instant({"utterance": "What is 12 times 7?"}))
    assert instant_out["matched"] is True and "84" in instant_out["text"]

    # Profile isolation: a second profile remains OFF
    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: isolated_profile / "second")
    assert dc.is_enabled() is False
    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: isolated_profile)
    assert dc.is_enabled() is True

    # Confirming Disable (0) via wizard turns it OFF immediately
    monkeypatch.setattr(setup, "prompt_choice", lambda *a, **k: 0)
    monkeypatch.setattr(setup, "prompt_yes_no", lambda *a, **k: True)
    assert setup.setup_device_control({}) is False
    assert dc.is_enabled() is False
    assert _skydive_tools_available() is False


def test_model_tamper_resistance_folder_policy_and_config_set_rpc(isolated_profile, monkeypatch):
    from approval import device_control as dc, profile_permissions as pp
    from approval.folder_policy import check
    from tui_gateway import methods_config_set as cfg_set

    monkeypatch.setattr(
        cfg_set,
        "_err",
        lambda rid, code, msg: {"id": rid, "error": {"code": code, "message": msg}},
        raising=False,
    )

    # Crafted / spoofed / corrupt device-control.json files fail closed to False
    for raw in (
        "{",
        "[]",
        json.dumps({"version": 1, "enabled": True}),  # missing source="wizard"
        json.dumps({"version": 1, "enabled": True, "source": "model"}),  # spoofed source
        json.dumps({"version": 1, "enabled": "yes", "source": "wizard"}),  # non-bool
        json.dumps({"version": 2, "enabled": True, "source": "wizard"}),  # wrong version
    ):
        (isolated_profile / dc.FILE).write_text(raw, encoding="utf-8")
        assert dc.is_enabled() is False

    # Model file/patch/command tamper attempts blocked EVEN with no permission-mode.json / folder-permissions.json
    assert check("write_file", [isolated_profile / dc.FILE]) == dc.DEVICE_WIZARD_ONLY
    assert check("edit_file", [isolated_profile / dc.FILE]) == dc.DEVICE_WIZARD_ONLY
    assert check("patch", [isolated_profile / dc.FILE]) == dc.DEVICE_WIZARD_ONLY
    assert check("run_command", [isolated_profile], "hermes setup device") == dc.DEVICE_WIZARD_ONLY
    assert check("run_command", [isolated_profile], f"echo true > {dc.FILE}") == dc.DEVICE_WIZARD_ONLY

    # Still blocked even under YOLO profile mode!
    pp.save_choice("yolo")
    assert check("write_file", [isolated_profile / dc.FILE]) == dc.DEVICE_WIZARD_ONLY
    assert check("run_command", [isolated_profile], "hermes setup device") == dc.DEVICE_WIZARD_ONLY

    # Remote/model config.set RPC keys cannot toggle device control
    for key in ("device_control", "device_control.enabled", "computer_use.enabled", "computer_use.wizard_enabled"):
        handler = cfg_set._CONFIG_SETTERS[key]
        reply = handler(1, {"key": key, "value": "true"}, key, "true", None)
        assert reply["error"]["code"] == -32602
        assert reply["error"]["message"] == dc.DEVICE_WIZARD_ONLY
