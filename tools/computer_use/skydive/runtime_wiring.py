"""Canonical runtime wiring entrypoint for all unified openSkydive capabilities inside GOOD-HERMES."""

from __future__ import annotations

from typing import Any

from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step
from tools.computer_use.skydive.hermes_instant_bridge import COMPUTER_USE_INSTANT_SCHEMA, try_local_answer
from tools.computer_use.skydive.hermes_mcp_bridge import (
    DRIVE_TOOL_NAMES,
    HANDOFF_TOOL_NAMES,
    SKYDIVE_USER_DEVICE_TOOLS,
    describe_mcp_surface,
    print_mcp_client_config,
)
from tools.computer_use.skydive.hermes_plan_bridge import (
    COMPUTER_USE_PLAN_SCHEMA,
    parse_and_validate_plan_payload,
)
from tools.computer_use.skydive.hermes_voice_bridge import (
    SUPPORTED_LIVE_VOICE_PROVIDERS,
    check_dual_hearing_numbers,
    live_voice_capabilities,
)
from tools.computer_use.skydive.hermes_vision_bridge import (
    COMPUTER_USE_LOCATE_SCHEMA,
    COMPUTER_USE_WATCH_CLICK_SCHEMA,
    system1_status,
)
from tools.computer_use.skydive.log_redaction import is_redaction_enabled, redact_driver_log_text

UNIFIED_SKYDIVE_SCHEMAS: tuple[dict[str, Any], ...] = (
    COMPUTER_USE_PLAN_SCHEMA,
    COMPUTER_USE_INSTANT_SCHEMA,
    COMPUTER_USE_LOCATE_SCHEMA,
    COMPUTER_USE_WATCH_CLICK_SCHEMA,
)


def unified_device_capabilities_summary() -> dict[str, Any]:
    """Return a single unified capability manifest across all 9 Global Paths."""
    return {
        "schemas": [s["name"] for s in UNIFIED_SKYDIVE_SCHEMAS],
        "mcp": describe_mcp_surface("drive,handoff"),
        "voice": live_voice_capabilities(),
        "system1": system1_status(),
        "safety_modes": [m.value for m in SafetyMode],
        "log_redaction_enabled": is_redaction_enabled(),
        "user_device_tools": list(SKYDIVE_USER_DEVICE_TOOLS),
    }


__all__ = [
    "COMPUTER_USE_INSTANT_SCHEMA",
    "COMPUTER_USE_LOCATE_SCHEMA",
    "COMPUTER_USE_PLAN_SCHEMA",
    "COMPUTER_USE_WATCH_CLICK_SCHEMA",
    "DRIVE_TOOL_NAMES",
    "HANDOFF_TOOL_NAMES",
    "SKYDIVE_USER_DEVICE_TOOLS",
    "SUPPORTED_LIVE_VOICE_PROVIDERS",
    "SafetyMode",
    "UNIFIED_SKYDIVE_SCHEMAS",
    "check_dual_hearing_numbers",
    "describe_mcp_surface",
    "evaluate_unified_step",
    "is_redaction_enabled",
    "live_voice_capabilities",
    "parse_and_validate_plan_payload",
    "print_mcp_client_config",
    "redact_driver_log_text",
    "system1_status",
    "try_local_answer",
    "unified_device_capabilities_summary",
]
