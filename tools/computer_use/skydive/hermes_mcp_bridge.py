"""GOOD-HERMES Unified Device MCP Server & Remote `device="user"` Extension Bridge.

Exposes 100% of openSkydive's dual-mode MCP server tools (`drive`: begin/observe/act/finish;
`handoff`: run_task/set_mode + shared control tools: task_status/stop) through GOOD-HERMES
(`hermes computer-use mcp`), and registers Skydive device tools with GOOD-HERMES's
`tools/user_device/` bridge so remote agents can invoke them on `device="user"` as well as `device="agent"`.
"""

from __future__ import annotations

from typing import Any

DRIVE_TOOL_NAMES: tuple[str, ...] = ("begin", "observe", "act", "finish")
HANDOFF_TOOL_NAMES: tuple[str, ...] = ("run_task", "set_mode", "task_status", "stop")
SHARED_CONTROL_TOOL_NAMES: tuple[str, ...] = ("task_status", "stop")
SKYDIVE_USER_DEVICE_TOOLS: tuple[str, ...] = (
    "computer_use",
    "computer_use_plan",
    "computer_use_instant",
    "computer_use_locate",
    "computer_use_watch_click",
)

_EVERY_TOOL_SET = frozenset({"drive", "handoff"})


def parse_mcp_tool_sets(tool_set: str) -> frozenset[str]:
    """Parse `--tools` value ('all', 'drive', 'handoff', or 'drive,handoff') case-insensitively."""
    raw = str(tool_set or "").strip().lower()
    normalized = "drive,handoff" if raw == "all" else raw
    try:
        from tools.computer_use.skydive import mcp_server

        return mcp_server.tool_sets(normalized)
    except ImportError:
        names = frozenset(name.strip() for name in normalized.split(",") if name.strip())
        unknown = names - _EVERY_TOOL_SET
        if unknown or not names:
            raise ValueError(
                f"Unknown tool set {', '.join(sorted(unknown)) or tool_set!r}. Use drive, handoff or both."
            )
        return names


def describe_mcp_surface(tool_set: str = "drive,handoff") -> dict[str, Any]:
    """Return the exposed Drive/Handoff MCP tools, shared control tools, and `--print-config` client snippets."""
    selected = parse_mcp_tool_sets(tool_set)
    try:
        import mcp  # noqa: F401
        sdk_available = True
    except ImportError:
        sdk_available = False
    tools: list[str] = []
    if "drive" in selected:
        tools.extend(DRIVE_TOOL_NAMES)
    if "handoff" in selected:
        tools.extend(HANDOFF_TOOL_NAMES)
    # Reflect mcp_server.py accurately: task_status & stop are always exposed as shared control tools
    effective_tools = list(dict.fromkeys([*tools, *SHARED_CONTROL_TOOL_NAMES]))
    return {
        "tool_sets": sorted(selected),
        "tools": tools,
        "shared_control_tools": list(SHARED_CONTROL_TOOL_NAMES),
        "effective_tools": effective_tools,
        "mcp_sdk_available": sdk_available,
        "user_device_compatible": list(SKYDIVE_USER_DEVICE_TOOLS),
        "print_config_clients": ["claude-code", "codex", "cursor"],
    }


def print_mcp_client_config(binary_cmd: str = "hermes") -> dict[str, Any]:
    """Generate ready-to-use MCP config snippets for Claude Code, Codex, and Cursor."""
    return {
        "claude_code": f"{binary_cmd} computer-use mcp",
        "codex_toml": {
            "command": binary_cmd,
            "args": ["computer-use", "mcp"],
            "tool_timeout_sec": 600,
        },
        "cursor_json": {
            "mcpServers": {
                "good-hermes-device": {
                    "command": binary_cmd,
                    "args": ["computer-use", "mcp"],
                }
            }
        },
    }
