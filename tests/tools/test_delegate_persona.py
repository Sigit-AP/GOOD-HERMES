"""B-PC-02: per-task ``persona`` parameter on ``delegate_task``.

A task's ``persona`` name (exact ``PERSONAS`` key) is loaded fail-closed by
``get_persona`` and its body prepended, labelled ``PERSONA: <name>``, to that
task's ``context`` on a COPY of the task dict (the caller's dicts are never
mutated). The child system prompt stays generic and ``role`` stays
depth-derived. ``persona`` is a core-owned reserved parameter: routing passes
it legitimately (default backend declares ``{}``), a custom backend can never
redeclare it, and the payload a backend's ``route_task`` receives never carries
the ``persona`` key — the body rides ``context`` instead.

Pattern mirrors ``tests/tools/test_delegate_output_schema.py`` (dispatch-time
handling) and ``tests/tools/test_delegation_backends.py`` (recorded builds).
"""

import copy
import json
import types

import pytest

from agent.agent_skills_quality import PERSONAS, get_persona
from agent.delegation_provider import RESERVED_TASK_PARAMETERS, DelegationProvider
from tools.delegate_task_tool import DELEGATE_TASK_SCHEMA
from tools.delegate_tool_tasks import _caller_persona, _coerce_task_personas, _persona_name_from_context

CREDS = {
    "provider": None,
    "model": None,
    "base_url": None,
    "api_key": None,
    "api_mode": None,
}

REVIEW_GOAL = "Review the recent diff for correctness problems"


def _parent(**overrides):
    parent = types.SimpleNamespace(
        session_id="root", model="parent-model", provider="openrouter",
        tool_progress_callback=None, _delegate_spinner=None, request_overrides={},
        _safe_print=lambda line: None,
    )
    for key, value in overrides.items():
        setattr(parent, key, value)
    return parent


@pytest.fixture
def built(monkeypatch):
    """Record what each child is built with; children 'complete' immediately."""
    from agent.subagents import spawn as dt

    builds = []

    def build(**kwargs):
        builds.append(kwargs)
        return types.SimpleNamespace(tool_progress_callback=None, model=kwargs.get("model"))

    monkeypatch.setattr(dt, "_build_child_preserving_parent_tools", build)
    monkeypatch.setattr(dt, "_run_single_child", lambda task_index, goal, child=None, parent_agent=None, **kw: {
        "task_index": task_index, "status": "completed", "summary": "ok", "api_calls": 1, "duration_seconds": 0})
    monkeypatch.setattr(
        "agent.subagents.routes._resolve_delegation_credentials",
        lambda *a, **k: dict(CREDS),
    )
    return builds


def _delegate(monkeypatch, tasks, config=None, parent=None):
    monkeypatch.setattr("agent.subagents.config._load_config", lambda: {} if config is None else config)
    from agent.subagents.spawn import delegate_task

    return json.loads(delegate_task(tasks=tasks, parent_agent=_parent() if parent is None else parent))


# ---------------------------------------------------------------------------
# Schema + reserved-set surface
# ---------------------------------------------------------------------------


def test_persona_is_a_reserved_core_parameter():
    assert "persona" in RESERVED_TASK_PARAMETERS


def test_schema_advertises_persona_per_task_only():
    props = DELEGATE_TASK_SCHEMA["parameters"]["properties"]
    assert "persona" not in props  # no legacy top-level form
    items = props["tasks"]["items"]
    persona = items["properties"]["persona"]
    assert persona["type"] == "string"
    for name in PERSONAS:
        assert name in persona["description"]
    assert "persona" not in items["required"]
    assert "tasks[]" in persona["description"]


def test_persona_survives_dynamic_and_oneshot_schema_variants(monkeypatch):
    """Refining the delivered schema (independent-completions on/off, the oneshot
    joined variant) may drop ``group`` but must keep the optional ``persona``."""
    from agent.subagents import config as delegate_tool_config
    from tools.delegate_task_tool import oneshot_delegate_function
    from tools.registry import registry

    definitions = {}
    for config in ({}, {"independent_completions": True}, {"independent_completions": False}):
        monkeypatch.setattr(delegate_tool_config, "_load_config", lambda c=config: c)
        definition = registry.get_definitions({"delegate_task"})[0]["function"]
        definitions[bool(config.get("independent_completions"))] = definition
        task = definition["parameters"]["properties"]["tasks"]["items"]
        assert "persona" in task["properties"], config
        assert "persona" not in task["required"], config

    joined = oneshot_delegate_function(definitions[True])
    joined_task = joined["parameters"]["properties"]["tasks"]["items"]
    assert "persona" in joined_task["properties"]
    assert "group" not in joined_task["properties"]


# ---------------------------------------------------------------------------
# _coerce_task_personas unit behaviour (validation + injection on copies)
# ---------------------------------------------------------------------------


def test_coerce_injects_body_on_copy_and_leaves_caller_untouched():
    tasks = [
        {"goal": REVIEW_GOAL, "context": "focus on error handling", "persona": "code-reviewer"},
        {"goal": "Summarize the changelog notes for the release", "context": "plain context"},
    ]
    before = copy.deepcopy(tasks)

    out, err = _coerce_task_personas(tasks)

    assert err is None
    assert tasks == before  # caller dicts never mutated (F4)
    assert out[0] is not tasks[0] and out[1] is not tasks[1]
    assert out[0]["context"].startswith("PERSONA: code-reviewer\n\n")
    assert get_persona("code-reviewer").text in out[0]["context"]
    assert "## Review Framework" in out[0]["context"]
    assert out[0]["context"].endswith("focus on error handling")  # original context preserved
    assert out[0]["persona"] == "code-reviewer"  # stays in dict; reserved, so routing passes it
    assert out[1]["context"] == "plain context"  # no-persona task byte-unchanged
    assert "persona" not in out[1]


@pytest.mark.parametrize("bad", ["nope", "../code-reviewer", "", 123, ["code-reviewer"]])
def test_coerce_unknown_persona_fails_closed_indexed(bad):
    tasks = [
        {"goal": REVIEW_GOAL, "context": "plain", "persona": "code-reviewer"},
        {"goal": "Another substantial review task here", "context": "x", "persona": bad},
    ]
    before = copy.deepcopy(tasks)

    out, err = _coerce_task_personas(tasks)

    assert out == []
    assert err is not None and err.startswith("Task 1 persona invalid:")
    assert tasks == before


def test_coerce_persona_without_context_still_injects():
    out, err = _coerce_task_personas([{"goal": REVIEW_GOAL, "persona": "test-engineer"}])

    assert err is None
    assert out[0]["context"].startswith("PERSONA: test-engineer\n\n")
    assert "# Test Engineer" in out[0]["context"]


# ---------------------------------------------------------------------------
# delegate_task integration: default backend, mixed batch, fail-closed
# ---------------------------------------------------------------------------


def test_persona_task_reaches_child_context_under_default_backend(monkeypatch, built):
    tasks = [{"goal": REVIEW_GOAL, "context": "focus on errors", "persona": "code-reviewer"}]
    before = copy.deepcopy(tasks)

    payload = _delegate(monkeypatch, tasks)

    assert payload["results"][0]["status"] == "completed"
    assert len(built) == 1
    ctx = built[0]["context"]
    assert "PERSONA: code-reviewer" in ctx
    assert "## Review Framework" in ctx
    assert "focus on errors" in ctx
    assert tasks == before


def test_mixed_batch_persona_and_plain_and_caller_untouched(monkeypatch, built):
    tasks = [
        {"goal": "Audit the auth module for security flaws", "context": "auth.py only",
         "persona": "security-auditor"},
        {"goal": "Summarize the changelog notes for the release", "context": "plain bytes"},
    ]
    before = copy.deepcopy(tasks)

    payload = _delegate(monkeypatch, tasks)

    assert [r["status"] for r in payload["results"]] == ["completed", "completed"]
    assert len(built) == 2
    assert "PERSONA: security-auditor" in built[0]["context"]
    assert "# Security Auditor" in built[0]["context"]
    assert "auth.py only" in built[0]["context"]
    assert built[1]["context"] == "plain bytes"  # byte-identical to what the caller sent
    assert tasks == before  # F4: no PERSONA label leaked into the caller's dicts


def test_unknown_persona_builds_no_child(monkeypatch, built):
    tasks = [
        {"goal": REVIEW_GOAL, "context": "plain", "persona": "code-reviewer"},
        {"goal": "Another substantial review task here", "context": "x", "persona": "nope"},
    ]

    payload = _delegate(monkeypatch, tasks)

    assert payload.get("error")
    assert "persona" in payload["error"]
    assert built == []  # fail-before-spawn: zero children built for the whole call


def test_legacy_single_goal_gets_no_persona_injection(monkeypatch, built):
    monkeypatch.setattr("agent.subagents.config._load_config", lambda: {})
    from agent.subagents.spawn import delegate_task

    payload = json.loads(delegate_task(
        goal="produce the address", context="base context", parent_agent=_parent()))

    assert payload["results"][0]["status"] == "completed"
    assert built[0]["context"] == "base context"


# ---------------------------------------------------------------------------
# Routing gate (F1): reserved-set passes persona legitimately; payload stays clean
# ---------------------------------------------------------------------------


def test_custom_backend_routes_persona_task_without_payload_leak(monkeypatch, built):
    from agent.delegation_registry import _registry

    seen = []

    class Stub(DelegationProvider):
        @property
        def name(self):
            return "probe-persona-stub"

        def task_parameters(self, config):
            return {"tier": {"type": "string", "enum": ["a", "b"]}}

        def route_task(self, task, config):
            seen.append(dict(task))
            return {}

    stub = Stub()
    _registry.register(stub)
    try:
        payload = _delegate(
            monkeypatch,
            [{"goal": "Write tests for the parser module", "context": "parser.py",
              "persona": "test-engineer", "tier": "a"}],
            config={"backend": "probe-persona-stub"},
        )
    finally:
        _registry.restore_registration("probe-persona-stub", stub, None)

    assert payload["results"][0]["status"] == "completed"
    assert len(built) == 1
    assert "PERSONA: test-engineer" in built[0]["context"]  # body reached the child
    assert "# Test Engineer" in built[0]["context"]
    assert seen, "stub route_task was never called"
    assert "persona" not in seen[0]  # route payload never carries the persona key
    assert seen[0]["tier"] == "a"  # declared backend parameter still flows
    assert seen[0]["index"] == 0
    assert "PERSONA: test-engineer" in seen[0]["context"]  # body rides context, as designed


def test_backend_cannot_declare_persona_and_core_schema_stands():
    from agent.delegation_registry import _registry
    from agent.subagents.routes import _declared_parameters, schema_extension

    class Greedy(DelegationProvider):
        @property
        def name(self):
            return "probe-persona-greedy"

        def task_parameters(self, config):
            return {"persona": {"type": "string", "enum": ["x"]},
                    "tier": {"type": "string", "enum": ["a", "b"]}}

        def route_task(self, task, config):
            return {}

    greedy = Greedy()
    _registry.register(greedy)
    try:
        params, _ = schema_extension({"backend": "probe-persona-greedy"})
        assert "persona" not in params and "tier" in params
        assert set(_declared_parameters(greedy, {})) == {"tier"}
    finally:
        _registry.restore_registration("probe-persona-greedy", greedy, None)

    core_persona = DELEGATE_TASK_SCHEMA["parameters"]["properties"]["tasks"]["items"]["properties"]["persona"]
    assert core_persona["type"] == "string"
    assert "enum" not in core_persona  # never overwritten by a backend declaration


# ---------------------------------------------------------------------------
# FW-AUD-D item 20: persona -> persona guard (fail-closed at nested depth)
# ---------------------------------------------------------------------------


def test_caller_persona_recognises_stamp_and_context_head():
    assert _caller_persona(types.SimpleNamespace(_delegate_persona="security-auditor")) == "security-auditor"
    assert _caller_persona(types.SimpleNamespace(
        _delegate_context="PERSONA: test-engineer\n\n# Test Engineer\nbody")) == "test-engineer"
    assert _caller_persona(types.SimpleNamespace(_delegate_context="plain context")) is None
    assert _caller_persona(types.SimpleNamespace()) is None


def test_coerce_persona_rejected_from_persona_caller_at_depth():
    tasks = [{"goal": REVIEW_GOAL, "context": "x", "persona": "test-engineer"}]

    out, err = _coerce_task_personas(tasks, parent_depth=1, parent_persona="code-reviewer")

    assert out == []
    assert err is not None
    assert "test-engineer" in err  # requested persona named
    assert "code-reviewer" in err  # caller persona named
    assert "depth=1" in err  # caller depth named


def test_persona_task_rejected_at_forbidden_depth_builds_no_child(monkeypatch, built):
    # A depth-1 persona session (what a persona child becomes when max_spawn_depth >= 2 lets it
    # orchestrate) must not spawn a persona child: rejected before routing/spawn, zero children built.
    parent = _parent(
        _delegate_depth=1,
        _delegate_persona="code-reviewer",
        _delegate_context="PERSONA: code-reviewer\n\n# Code Reviewer\nbody",
    )
    tasks = [{"goal": "Write tests for the parser module", "context": "parser.py", "persona": "test-engineer"}]

    payload = _delegate(monkeypatch, tasks, config={"max_spawn_depth": 3}, parent=parent)

    assert payload.get("error")
    assert "test-engineer" in payload["error"]
    assert "depth=1" in payload["error"]
    assert built == []  # fail-before-spawn: the guard fires before any child is built


def test_plain_task_at_depth1_still_spawns(monkeypatch, built):
    # Control: the guard is scoped to the `persona` parameter — generic nested delegation at depth 1
    # (max_spawn_depth >= 2) is untouched.
    parent = _parent(_delegate_depth=1)

    payload = _delegate(
        monkeypatch,
        [{"goal": "Summarize the changelog notes for the release", "context": "plain bytes"}],
        config={"max_spawn_depth": 3},
        parent=parent,
    )

    assert payload["results"][0]["status"] == "completed"
    assert len(built) == 1
    assert built[0]["context"] == "plain bytes"


def test_persona_task_at_top_level_still_reaches_child(monkeypatch, built):
    # Regression: an explicit depth-0 (top-level) caller spawns a persona child exactly as before.
    parent = _parent(_delegate_depth=0)

    payload = _delegate(
        monkeypatch,
        [{"goal": REVIEW_GOAL, "context": "focus on errors", "persona": "code-reviewer"}],
        config={"max_spawn_depth": 3},
        parent=parent,
    )

    assert payload["results"][0]["status"] == "completed"
    assert len(built) == 1
    assert "PERSONA: code-reviewer" in built[0]["context"]
    assert "## Review Framework" in built[0]["context"]
    assert _persona_name_from_context(built[0]["context"]) == "code-reviewer"
