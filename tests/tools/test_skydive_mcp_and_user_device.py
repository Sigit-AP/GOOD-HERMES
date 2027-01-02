"""TDD tests for Global Path 8: Unified Device MCP Server (`Drive` + `Handoff`) & `device="user"` bridge."""

from __future__ import annotations

import argparse


def test_unified_mcp_surface_exposes_drive_and_handoff_tools():
    from tools.computer_use.skydive.hermes_mcp_bridge import (
        DRIVE_TOOL_NAMES,
        HANDOFF_TOOL_NAMES,
        describe_mcp_surface,
        print_mcp_client_config,
    )

    all_surface = describe_mcp_surface("all")
    for t in (*DRIVE_TOOL_NAMES, *HANDOFF_TOOL_NAMES):
        assert t in all_surface["tools"]

    drive_only = describe_mcp_surface("drive")
    assert set(drive_only["tools"]) == set(DRIVE_TOOL_NAMES)

    handoff_only = describe_mcp_surface("handoff")
    assert set(handoff_only["tools"]) == set(HANDOFF_TOOL_NAMES)

    cfg = print_mcp_client_config()
    assert "good-hermes-device" in cfg["cursor_json"]["mcpServers"]
    assert cfg["codex_toml"]["args"] == ["computer-use", "mcp"]


def test_cli_registers_computer_use_mcp_subcommand():
    from hermes_cli.subcommands.computer_use import build_computer_use_parser

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd")
    build_computer_use_parser(sub)

    args = parser.parse_args(["computer-use", "mcp", "--tools", "drive", "--print-config"])
    assert args.computer_use_action == "mcp"
    assert args.tools == "drive"
    assert args.print_config is True
