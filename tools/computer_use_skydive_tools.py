"""Auto-discovered GOOD-HERMES tool registration for unified openSkydive device capabilities.

Registers `computer_use_plan`, `computer_use_instant`, `computer_use_locate`, and
`computer_use_watch_click` at module top-level in `tools.registry.registry` (verified by
`scripts/check_tool_discovery.py`) without modifying the byte-frozen `computer_use` schema.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Optional

from approval.gate import evaluate_skydive_step
from tools.computer_use.skydive.hermes_gate_bridge import (
    SafetyMode,
    parse_safety_mode,
    strictest_safety_mode,
)
from tools.computer_use.skydive.hermes_instant_bridge import (
    COMPUTER_USE_INSTANT_SCHEMA,
    resolve_instant_command,
)
from tools.computer_use.skydive.hermes_plan_bridge import (
    COMPUTER_USE_PLAN_SCHEMA,
    build_plan_step_code,
    parse_and_validate_plan_payload,
)
from tools.computer_use.skydive.hermes_vision_bridge import (
    COMPUTER_USE_LOCATE_SCHEMA,
    COMPUTER_USE_WATCH_CLICK_SCHEMA,
    system1_status,
)
from tools.registry import registry

_MAX_WATCH_CLICKS = 1000
_MAX_WATCH_SECONDS = 120.0
_MIN_REGION_PX = 112.0


def _skydive_tools_available() -> bool:
    """Real availability check: wizard-enabled by owner, supported desktop OS, driver present, not disabled."""
    from approval.device_control import is_enabled as _device_control_enabled

    if not _device_control_enabled():
        return False
    if os.environ.get("HERMES_SKYDIVE_DISABLE", "").strip().lower() in ("1", "true", "yes"):
        return False
    if sys.platform not in ("darwin", "win32", "linux"):
        return False
    return (Path(__file__).resolve().parent / "computer_use" / "skydive" / "driver.py").is_file()


def _wizard_gate_error(tool_name: str) -> Optional[str]:
    from approval.device_control import tool_refusal as _device_tool_refusal

    if refusal := _device_tool_refusal(tool_name):
        return json.dumps({"ok": False, "code": "device_control_disabled", "error": refusal})
    return None


def _resolve_authoritative_safety_mode(args: dict[str, Any]) -> SafetyMode:
    """Compute authoritative safety mode: model args may ONLY tighten, never downgrade host policy."""
    raw_host = (os.environ.get("HERMES_SKYDIVE_SAFETY_MODE") or "").strip()
    host_mode = parse_safety_mode(raw_host, default=SafetyMode.SAFE) if raw_host else SafetyMode.NORMAL
    if "safety_mode" not in args or args.get("safety_mode") is None:
        return host_mode
    req_mode = parse_safety_mode(args.get("safety_mode"), default=SafetyMode.SAFE)
    return strictest_safety_mode(host_mode, req_mode)


def _validate_region(region: Any) -> Optional[str]:
    if region is None:
        return None
    if not isinstance(region, (list, tuple)) or len(region) != 4:
        return "'region' must be a 4-number array [x0, y0, x1, y1]"
    try:
        x0, y0, x1, y1 = (float(v) for v in region)
    except (TypeError, ValueError):
        return "'region' elements must be numbers"
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
        return "'region' elements must be finite numbers"
    if (x1 - x0) < _MIN_REGION_PX or (y1 - y0) < _MIN_REGION_PX:
        return f"'region' width and height must each be at least {int(_MIN_REGION_PX)} px"
    return None


def handle_computer_use_plan(args: dict[str, Any], *, backend: Any = None, **_kw: Any) -> str:
    if err := _wizard_gate_error("computer_use_plan"):
        return err
    validated = parse_and_validate_plan_payload(args)
    if not validated.get("ok"):
        return json.dumps(validated)
    app = validated["app"]
    mode = validated["mode"]
    safety = _resolve_authoritative_safety_mode(args)
    private_app = (os.environ.get("HERMES_SKYDIVE_PRIVATE_APP") or "").strip() or None

    results: list[dict[str, Any]] = []
    all_allowed = True
    for step in validated["steps"]:
        code = build_plan_step_code(app, step)
        verdict = evaluate_skydive_step(
            title=step["title"],
            code=code,
            safety_mode=safety.value,
            private_app=private_app,
            risky=bool(step.get("risky", False)),
            sensitive=bool(step.get("sensitive", False)),
        )
        step_entry: dict[str, Any] = {
            "index": step["index"],
            "title": step["title"],
            "kind": step["kind"],
            "code": code,
            "gate": verdict["decision"],
            "reason": verdict["reason"],
            "dry_run": mode in ("dry_run", "guide"),
            "executed": False,
        }
        if verdict["decision"] != "allow":
            all_allowed = False
            results.append(step_entry)
            break

        # In live execution modes (`act` / `background`), execute against attached backend;
        # fail closed with `driver_unavailable` if no backend is attached instead of faking success.
        if mode in ("act", "background"):
            if backend is None:
                step_entry["executed"] = False
                step_entry["error_code"] = "driver_unavailable"
                step_entry["reason"] = "No live computer-use backend attached for act/background plan execution"
                results.append(step_entry)
                return json.dumps({
                    "ok": False,
                    "code": "driver_unavailable",
                    "app": app,
                    "mode": mode,
                    "safety_mode": safety.value,
                    "executed": False,
                    "results": results,
                })
            exec_res = backend._exec_step(
                step["kind"],
                step["title"],
                code,
                sensitive=bool(step.get("sensitive", False)),
                risky=bool(step.get("risky", False)),
            )
            step_entry["executed"] = bool(exec_res.ok)
            step_entry["output"] = exec_res.message
            if not exec_res.ok:
                step_entry["error_code"] = exec_res.code
                results.append(step_entry)
                return json.dumps({
                    "ok": False,
                    "code": exec_res.code or "step_failed",
                    "app": app,
                    "mode": mode,
                    "safety_mode": safety.value,
                    "executed": False,
                    "results": results,
                })
        results.append(step_entry)

    return json.dumps({
        "ok": True,
        "app": app,
        "mode": mode,
        "safety_mode": safety.value,
        "all_allowed": all_allowed,
        "executed": mode in ("act", "background") and all_allowed,
        "results": results,
    })


def handle_computer_use_instant(args: dict[str, Any], **_kw: Any) -> str:
    if err := _wizard_gate_error("computer_use_instant"):
        return err
    utterance = str(args.get("utterance", ""))
    dry_run = bool(args.get("dry_run", False))
    return json.dumps(resolve_instant_command(utterance, dry_run=dry_run))


def handle_computer_use_locate(args: dict[str, Any], **_kw: Any) -> str:
    if err := _wizard_gate_error("computer_use_locate"):
        return err
    app = str(args.get("app", "")).strip()
    target = str(args.get("target", "")).strip()
    if not app or not target:
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": "Missing non-empty 'app' or 'target'"})
    region_err = _validate_region(args.get("region"))
    if region_err:
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": region_err})
    st = system1_status()
    if not st.get("available"):
        return json.dumps({
            "ok": False,
            "code": "system1_unavailable",
            "tool": "computer_use_locate",
            "app": app,
            "target": target,
            "system1": st,
        })
    return json.dumps({
        "ok": False,
        "code": "frame_source_required",
        "tool": "computer_use_locate",
        "app": app,
        "target": target,
        "system1": st,
    })


def handle_computer_use_watch_click(args: dict[str, Any], **_kw: Any) -> str:
    if err := _wizard_gate_error("computer_use_watch_click"):
        return err
    app = str(args.get("app", "")).strip()
    target = str(args.get("target", "")).strip()
    if not app or not target:
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": "Missing non-empty 'app' or 'target'"})
    region_err = _validate_region(args.get("region"))
    if region_err:
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": region_err})
    max_clicks = args.get("max_clicks", 600)
    max_seconds = args.get("max_seconds", 30.0)
    if isinstance(max_clicks, bool) or isinstance(max_seconds, bool):
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": "'max_clicks' and 'max_seconds' must be numeric"})
    try:
        max_clicks_int = int(max_clicks)
        max_seconds_flt = float(max_seconds)
    except (TypeError, ValueError):
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": "'max_clicks' and 'max_seconds' must be numeric"})
    if max_clicks_int < 1 or max_clicks_int > _MAX_WATCH_CLICKS:
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": f"'max_clicks' must be in 1..{_MAX_WATCH_CLICKS}"})
    if not math.isfinite(max_seconds_flt) or max_seconds_flt <= 0.0 or max_seconds_flt > _MAX_WATCH_SECONDS:
        return json.dumps({"ok": False, "code": "invalid_arguments", "error": f"'max_seconds' must be in (0, {_MAX_WATCH_SECONDS}]"})
    st = system1_status()
    if not st.get("available"):
        return json.dumps({
            "ok": False,
            "code": "system1_unavailable",
            "tool": "computer_use_watch_click",
            "app": app,
            "target": target,
            "max_clicks": max_clicks_int,
            "max_seconds": max_seconds_flt,
            "system1": st,
        })
    return json.dumps({
        "ok": False,
        "code": "frame_source_required",
        "tool": "computer_use_watch_click",
        "app": app,
        "target": target,
        "max_clicks": max_clicks_int,
        "max_seconds": max_seconds_flt,
        "system1": st,
    })


registry.register(
    name="computer_use_plan",
    toolset="computer_use_skydive",
    schema=COMPUTER_USE_PLAN_SCHEMA,
    handler=handle_computer_use_plan,
    check_fn=_skydive_tools_available,
    requires_env=[],
    description="Batch multi-step desktop plan execution (openSkydive run_plan).",
)
registry.register(
    name="computer_use_instant",
    toolset="computer_use_skydive",
    schema=COMPUTER_USE_INSTANT_SCHEMA,
    handler=handle_computer_use_instant,
    check_fn=_skydive_tools_available,
    requires_env=[],
    description="Zero-LLM-cost instant desktop/OS/window/file/browser/timer/undo commands.",
)
registry.register(
    name="computer_use_locate",
    toolset="computer_use_skydive",
    schema=COMPUTER_USE_LOCATE_SCHEMA,
    handler=handle_computer_use_locate,
    check_fn=_skydive_tools_available,
    requires_env=[],
    description="Local System-1 vision target locator (GUI-Actor-2B).",
)
registry.register(
    name="computer_use_watch_click",
    toolset="computer_use_skydive",
    schema=COMPUTER_USE_WATCH_CLICK_SCHEMA,
    handler=handle_computer_use_watch_click,
    check_fn=_skydive_tools_available,
    requires_env=[],
    description="Local System-1 high-speed repeated click loop with region/pointer safety.",
)
