"""Hermes tools for the opt-in procedural skill stepper (Wave 4 / B2 S2 / K5 & K6).

Thin delegation layer over ``agent.skill_stepper`` exposing:
- ``skill_stepper_advance``: structurally verify checklist + evidence_refs and
  advance the active step linearly to unlock the next step slice.
- ``skill_stepper_status``: read-only progress inspection (``UNKNOWN_SESSION``
  when no stepper cursor exists for ``(session_id, skill)``).
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

from agent.skill_stepper import get_stepper_store, is_stepper_tool_available
from tools.registry import no_cache_check_fn, registry


def _resolve_session(task_id: Optional[str], session_id: Optional[str]) -> str:
    return str(session_id or task_id or "default")


def skill_stepper_advance(
    skill: str,
    step_id: str,
    checklist: dict[str, bool],
    evidence_refs: list[str],
    *,
    task_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> str:
    """Validate checklist + evidence_refs for the active step and advance linearly."""
    sid = _resolve_session(task_id, session_id)
    result = get_stepper_store().advance(
        sid,
        skill_name=str(skill or ""),
        step_id=str(step_id or ""),
        checklist=checklist,
        evidence_refs=evidence_refs,
    )
    return json.dumps(result, ensure_ascii=False)


def skill_stepper_status(
    skill: str,
    *,
    task_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> str:
    """Return read-only status of the active skill stepper cursor."""
    sid = _resolve_session(task_id, session_id)
    result = get_stepper_store().status(sid, skill_name=str(skill or ""))
    return json.dumps(result, ensure_ascii=False)


SKILL_STEPPER_ADVANCE_SCHEMA = {
    "name": "skill_stepper_advance",
    "description": (
        "Advance an active opt-in procedural skill stepper after completing the "
        "active step's required checklist items and supplying non-empty evidence_refs."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "skill": {"type": "string", "description": "Name of the active stepper skill"},
            "step_id": {"type": "string", "description": "Active step identifier (e.g. 'step-1')"},
            "checklist": {
                "type": "object",
                "description": "Mapping of each required checklist item string to true",
            },
            "evidence_refs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Non-empty list of file paths or citation URLs evidencing completion",
            },
        },
        "required": ["skill", "step_id", "checklist", "evidence_refs"],
    },
}

SKILL_STEPPER_STATUS_SCHEMA = {
    "name": "skill_stepper_status",
    "description": "Inspect read-only progress of an active opt-in procedural skill stepper.",
    "parameters": {
        "type": "object",
        "properties": {
            "skill": {"type": "string", "description": "Name of the stepper skill"},
        },
        "required": ["skill"],
    },
}


@no_cache_check_fn
def _check_stepper_reqs() -> bool:
    """Opt-in gate: expose stepper tools only when HERMES_SKILL_STEPPER is on or active."""
    return is_stepper_tool_available()


def _handle_advance(args: dict[str, Any], **kw: Any) -> str:
    return skill_stepper_advance(
        skill=args.get("skill", ""),
        step_id=args.get("step_id", ""),
        checklist=args.get("checklist", {}),
        evidence_refs=args.get("evidence_refs", []),
        task_id=kw.get("task_id"),
        session_id=kw.get("session_id"),
    )


def _handle_status(args: dict[str, Any], **kw: Any) -> str:
    return skill_stepper_status(
        skill=args.get("skill", ""),
        task_id=kw.get("task_id"),
        session_id=kw.get("session_id"),
    )


registry.register(
    name="skill_stepper_advance",
    toolset="skills",
    schema=SKILL_STEPPER_ADVANCE_SCHEMA,
    handler=_handle_advance,
    check_fn=_check_stepper_reqs,
    emoji="🧭",
)
registry.register(
    name="skill_stepper_status",
    toolset="skills",
    schema=SKILL_STEPPER_STATUS_SCHEMA,
    handler=_handle_status,
    check_fn=_check_stepper_reqs,
    emoji="📋",
)
