"""GOOD-HERMES tool bridge for openSkydive's multi-step `run_plan` execution engine."""

from __future__ import annotations

from typing import Any

MAX_PLAN_STEPS = 24
ALLOWED_PLAN_MODES: frozenset[str] = frozenset({"act", "background", "dry_run", "guide"})
_ALLOWED_KINDS: frozenset[str] = frozenset({"click", "double_click", "right_click", "type", "key", "scroll", "wait"})

COMPUTER_USE_PLAN_SCHEMA: dict[str, Any] = {
    "name": "computer_use_plan",
    "description": (
        "Execute multiple desktop UI steps in a single model call against one application "
        "(openSkydive run_plan engine): click, type, key, scroll, and wait with per-step "
        "verification, dialog detection, quick-click acceleration, and Private/Safe gate checks."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "app": {
                "type": "string",
                "description": "Target application name or driver app ID.",
            },
            "steps": {
                "type": "array",
                "maxItems": MAX_PLAN_STEPS,
                "description": "Ordered list of atomic UI steps to execute in one batch (1..24).",
                "items": {
                    "type": "object",
                    "properties": {
                        "kind": {
                            "type": "string",
                            "enum": ["click", "double_click", "right_click", "type", "key", "scroll", "wait"],
                        },
                        "title": {"type": "string"},
                        "element": {"type": "integer"},
                        "text": {"type": "string"},
                        "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                        "seconds": {"type": "number"},
                        "expect": {"type": "object"},
                        "risky": {"type": "boolean"},
                        "sensitive": {"type": "boolean"},
                    },
                    "required": ["kind", "title"],
                },
            },
            "mode": {
                "type": "string",
                "enum": ["act", "background", "dry_run", "guide"],
                "default": "act",
            },
            "safety_mode": {
                "type": "string",
                "enum": ["normal", "safe", "ask_every_click"],
                "description": "Optional safety mode (can only tighten, never downgrade host policy).",
            },
        },
        "required": ["app", "steps"],
    },
}


def build_plan_step_code(app: str, step: dict[str, Any]) -> str:
    """Compile a validated plan step into real openSkydive/openJiuwen SDK syntax for gate & execution."""
    kind = step["kind"]
    element = step.get("element")
    text = step.get("text")
    if kind == "key":
        return f"computer.app({app!r}).press_key({(text or '')!r})"
    if kind == "type":
        if element is not None:
            return f"computer.app({app!r}).element({element!r}).type_text({(text or '')!r})"
        return f"computer.app({app!r}).type_text({(text or '')!r})"
    if kind in ("click", "double_click", "right_click"):
        if element is not None:
            return f"computer.app({app!r}).element({element!r}).{kind}()"
        return f"computer.app({app!r}).{kind}()"
    if kind == "scroll":
        direction = step.get("direction") or "down"
        return f"computer.app({app!r}).scroll({direction!r})"
    if kind == "wait":
        seconds = step.get("seconds") if step.get("seconds") is not None else 0.5
        return f"computer.app({app!r}).read()"
    return f"computer.app({app!r}).read()"


def parse_and_validate_plan_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate a `computer_use_plan` tool payload against openSkydive's plan step contract."""
    app = str(payload.get("app", "")).strip()
    steps = payload.get("steps")
    mode = str(payload.get("mode", "act")).strip().lower()
    if not app:
        return {"ok": False, "error": "Missing non-empty 'app' target"}
    if mode not in ALLOWED_PLAN_MODES:
        return {"ok": False, "error": f"Unsupported mode: {mode!r} (expected one of {sorted(ALLOWED_PLAN_MODES)})"}
    if not isinstance(steps, list) or not steps:
        return {"ok": False, "error": "'steps' must be a non-empty list"}
    if len(steps) > MAX_PLAN_STEPS:
        return {"ok": False, "error": f"Too many steps ({len(steps)} > {MAX_PLAN_STEPS})"}

    normalized: list[dict[str, Any]] = []
    for idx, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            return {"ok": False, "error": f"Step {idx} must be an object"}
        kind = str(step.get("kind", "")).strip()
        title = str(step.get("title", "")).strip()
        if kind not in _ALLOWED_KINDS:
            return {"ok": False, "error": f"Step {idx} has unsupported kind: {kind!r}"}
        if not title:
            return {"ok": False, "error": f"Step {idx} missing non-empty title"}
        normalized.append({
            "index": idx,
            "kind": kind,
            "title": title,
            "element": step.get("element"),
            "text": step.get("text"),
            "direction": step.get("direction"),
            "seconds": step.get("seconds"),
            "expect": step.get("expect") or {"kind": "none"},
            "risky": bool(step.get("risky", False)),
            "sensitive": bool(step.get("sensitive", False)),
        })

    return {
        "ok": True,
        "app": app,
        "mode": mode,
        "step_count": len(normalized),
        "steps": normalized,
    }
