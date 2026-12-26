"""delegate_task input validation: tasks=[...] / legacy goal normalisation, per-task output schemas, images and personas."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

# Placeholder shapes for batch goal validation: bare 'TODO' / 'task N' labels, or unexpanded template markers. The
# marker regex is deliberately NARROW — only snake_case / space-separated placeholder identifiers (`<feature_name>`,
# `{file path}`, `<FEATURE-NAME>`), the shape LLM templates leave behind. Bare single-word brackets must never be
# rejected: legitimate goals are full of generics (`Vec<T>`), HTML tags (`<div>`), dict snippets (`{"key": 1}`), glob
# braces (`{a,b}`) and f-string style (`{i}`).
# See #81141.
_PLACEHOLDER_GOAL_RE = re.compile(r"^(todo|task\s*\d+)$", re.IGNORECASE)
_TEMPLATE_MARKER_RE = re.compile(
    r"<[A-Za-z][A-Za-z0-9]*(?:[ _-][A-Za-z0-9]+)+>|\{[A-Za-z][A-Za-z0-9]*(?:[ _-][A-Za-z0-9]+)+\}"
)
_MIN_BATCH_GOAL_LEN = 10

def _recover_tasks_from_json_string(tasks: Any) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    """``(parsed_list, None)`` for a JSON-array string, ``(None, error)`` for a bad string, ``(None, None)`` otherwise."""
    if not isinstance(tasks, str):
        return None, None
    raw = tasks.strip()
    if not raw:
        return None, "Provide either 'goal' (single task) or 'tasks' (batch)."
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"tasks must be a JSON array of task objects; received a string that could not be parsed as JSON ({exc.msg})."
    if not isinstance(parsed, list):
        return None, f"tasks must be a JSON array of task objects; parsed {type(parsed).__name__} instead."
    return parsed, None

def _validate_batch_tasks(task_list: list[dict[str, Any]]) -> Optional[str]:
    """Batch-only quality gate beyond per-task goal presence; actionable error or None. No minimum count: a one-entry
    array is the canonical single-task shape (legacy top-level `goal` is wrapped into one). Duplicate goals are
    deliberately NOT rejected — identical-goal fan-outs (best-of-N / ensemble sampling) are legitimate and blocking
    them broke real workflows. The too-short check applies only to multi-task fan-outs (terse goals there are
    usually unexpanded templates); a SINGLE task legitimately uses short goals ("Fix the tests").

    See #81141.
    """
    for i, task in enumerate(task_list):
        goal = str(task.get("goal", "")).strip()
        if _PLACEHOLDER_GOAL_RE.match(" ".join(goal.lower().split())):
            return (
                f"Task {i} has a placeholder goal ({goal!r}). Replace it "
                "with a specific, self-contained description of what the subagent should accomplish."
            )
        marker = _TEMPLATE_MARKER_RE.search(goal)
        if marker:
            return (
                f"Task {i} goal contains an unexpanded template marker "
                f"({marker.group(0)!r}). Substitute the real value before "
                "calling delegate_task — subagents cannot resolve placeholders."
            )
        if len(goal) < _MIN_BATCH_GOAL_LEN and len(task_list) >= 2:
            return (
                f"Task {i} goal is too short ({goal!r}). Write a specific, "
                f"self-contained goal of at least {_MIN_BATCH_GOAL_LEN} characters so the subagent knows "
                "exactly what to do."
            )
    return None

def _normalize_task_list(
    goal, context, tasks, output_schema, top_role: str, max_children: int
) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    """``(task_list, None)`` from ``tasks=[...]`` or the legacy single ``goal``, else ``(None, error)``."""
    recovered_tasks, tasks_error = _recover_tasks_from_json_string(tasks)
    if tasks_error:
        return None, tasks_error
    if recovered_tasks is not None:
        tasks = recovered_tasks
    # Small models emit tasks=[] alongside a single goal: treat as "no batch".
    if isinstance(tasks, list) and not tasks:
        tasks = None

    if tasks and isinstance(tasks, list):
        if len(tasks) > max_children:
            return None, (
                f"Too many tasks: {len(tasks)} provided, but max_concurrent_children is {max_children}. "
                f"Either reduce the task count, split into multiple delegate_task calls, or increase "
                f"delegation.max_concurrent_children in config.yaml."
            )
        task_list = tasks
    elif goal and isinstance(goal, str) and goal.strip():
        task_list = [{"goal": goal, "context": context, "role": top_role}]
        if output_schema is not None:
            task_list[0]["output_schema"] = output_schema
    else:
        return None, (
            "No tasks provided. Pass tasks=[{goal: '...', context: '...'}, "
            "...] — one entry per subagent (a single task is a one-entry array)."
        )

    for i, task in enumerate(task_list):
        if not isinstance(task, dict):
            return None, f"Task {i} must be an object, got {type(task).__name__}."
        if not task.get("goal", "").strip():
            return None, f"Task {i} is missing a 'goal'."
    # The single-goal form is exempt from the batch gate (short goals are valid there).
    batch_error = _validate_batch_tasks(task_list) if isinstance(tasks, list) else None
    return (None, batch_error) if batch_error else (task_list, None)

def _coerce_task_schemas(
    task_list: list[dict[str, Any]], output_schema: Optional[dict[str, Any]]
) -> tuple[list[Optional[dict[str, Any]]], Optional[str]]:
    """Per-task coerced output schemas. A malformed output_schema fails the whole call before any child spawns;
    schema-less tasks resolve to None and take no new code paths downstream."""
    from agent.subagents.output_schema import coerce_output_schema
    task_schemas: list[Optional[dict[str, Any]]] = []
    for i, task in enumerate(task_list):
        raw_schema = task.get("output_schema")
        if raw_schema is None and len(task_list) == 1 and output_schema is not None:
            raw_schema = output_schema
        coerced_schema, schema_err = coerce_output_schema(raw_schema)
        if schema_err:
            return [], f"Task {i} output_schema invalid: {schema_err}"
        task_schemas.append(coerced_schema)
    return task_schemas, None

# Per-task image ceiling: enough for screenshots/mocks while keeping the child's first request small.
_MAX_TASK_IMAGES = 8

def _normalize_task_images(task: dict, i: int) -> tuple[Optional[list[str]], Optional[str]]:
    """``(cleaned_list_or_None, None)`` for a task's optional ``images`` (local paths, http(s) or data: URLs), else
    ``(None, error)``. A bare string is wrapped into a one-entry list (small models emit scalars for arrays)."""
    raw = task.get("images")
    if raw is None:
        return None, None
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return None, f"Task {i} 'images' must be an array of local file paths or http(s) URLs."
    cleaned: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            return None, f"Task {i} 'images' entries must be non-empty strings (local file paths or http(s) URLs)."
        cleaned.append(item.strip())
    if len(cleaned) > _MAX_TASK_IMAGES:
        return None, (
            f"Task {i} has {len(cleaned)} images; the per-task limit is {_MAX_TASK_IMAGES}. "
            "Trim to the images the child actually needs to see."
        )
    return (cleaned or None), None

def _coerce_task_images(
    task_list: list[dict[str, Any]], images: Optional[list[str]]
) -> tuple[list[Optional[list[str]]], Optional[str]]:
    """Per-task validated image lists; a malformed list fails the whole call before any child spawns. The legacy
    top-level ``images`` applies to a single task only, like ``output_schema``."""
    task_images: list[Optional[list[str]]] = []
    for i, task in enumerate(task_list):
        if task.get("images") is None and len(task_list) == 1 and images is not None:
            task = {**task, "images": images}
        cleaned, err = _normalize_task_images(task, i)
        if err:
            return [], err
        task_images.append(cleaned)
    return task_images, None

_PERSONA_CONTEXT_PREFIX = "PERSONA: "

def _persona_name_from_context(context: Any) -> Optional[str]:
    """Persona name stamped at the head of a coerced task context (``PERSONA: <name>``), else None."""
    if not isinstance(context, str) or not context.startswith(_PERSONA_CONTEXT_PREFIX):
        return None
    name = context.splitlines()[0][len(_PERSONA_CONTEXT_PREFIX):].strip()
    return name or None

def _caller_persona(parent_agent: Any) -> Optional[str]:
    """Persona the CALLING agent itself runs under, if any: the ``_delegate_persona`` stamp set when it
    was built from a persona task, else the ``PERSONA:`` head of its inherited delegate context. Anything
    else (plain top-level agents, test doubles) resolves to None."""
    stamped = getattr(parent_agent, "_delegate_persona", None)
    if isinstance(stamped, str) and stamped.strip():
        return stamped.strip()
    return _persona_name_from_context(getattr(parent_agent, "_delegate_context", None))

def _coerce_task_personas(
    task_list: list[dict[str, Any]],
    *,
    parent_depth: int = 0,
    parent_persona: Optional[str] = None,
) -> tuple[list[dict[str, Any]], Optional[str]]:
    """Per-task persona validation + body injection into a COPY of each task.

    A known ``persona`` name (exact ``PERSONAS`` key, or a kebab-case name
    resolving generically to a persona file — both via ``get_persona``) is
    loaded fail-closed and its
    body prepended, labelled ``PERSONA: <name>``, to that task's ``context`` on a shallow copy — the
    caller's task dicts are never mutated (plan F4). Unknown names and load failures fail the whole call
    before any child spawns, with the task index (pattern of ``_coerce_task_schemas``); there is no
    fallback to a raw context. Tasks without ``persona`` (or ``persona=None``) pass through as unchanged
    copies. ``persona`` itself stays in the copied dict: it is a core-owned reserved parameter, so
    routing passes it legitimately while the route payload never carries it (``RESERVED_TASK_PARAMETERS``).

    Persona-to-persona guard (FW-AUD-D item 20): this module sees only the task list, so the caller
    passes its own spawn depth and persona provenance (``parent_depth``/``parent_persona``, from
    ``delegate_task`` in ``agent/subagents/spawn.py``, where ``_delegate_depth`` lives). A persona task
    is rejected fail-closed when the caller is itself nested (depth >= 1) or running under a persona —
    personas do not spawn personas, at any ``max_spawn_depth``. The defaults (depth 0, no persona) keep
    the top-level path byte-identical for direct callers."""
    from agent.agent_skills_quality import get_persona

    caller_depth = parent_depth if isinstance(parent_depth, int) and not isinstance(parent_depth, bool) else 0
    caller_persona = parent_persona.strip() if isinstance(parent_persona, str) and parent_persona.strip() else None

    copied: list[dict[str, Any]] = []
    for i, task in enumerate(task_list):
        task_copy = {**task}
        name = task.get("persona")
        if name is not None and (caller_persona is not None or caller_depth >= 1):
            return [], (
                f"Task {i} persona {name!r} rejected: persona spawning is only allowed from the top level "
                f"(caller depth={caller_depth}, caller persona={caller_persona!r}); a nested/persona session "
                "cannot spawn a persona child (persona-to-persona ban, FW-AUD-D item 20). "
                "Spawn it from the top-level session instead, or drop the 'persona' parameter."
            )
        if name is not None:
            try:
                loaded = get_persona(name)
            except (ValueError, OSError) as exc:
                return [], f"Task {i} persona invalid: {exc}"
            wrapper = f"PERSONA: {loaded.name}\n\n{loaded.text}"
            original = task.get("context")
            task_copy["context"] = f"{wrapper}\n\n{original}" if original else wrapper
        copied.append(task_copy)
    return copied, None
