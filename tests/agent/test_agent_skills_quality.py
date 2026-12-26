"""Behaviour contracts for the agent-skills quality engine.

Covers agent/agent_skills_quality.py — the single source of truth that
replaced the scattered quality owners in background_review,
review_engine, curator, verification_stop and delegate_task_tool.
Also guards that every source skill from addyosmani/agent-skills is
integrated (25 new Hermes skills + TDD merged into the existing skill).
"""

from pathlib import Path

from agent.agent_skills_quality import (
    CURATOR_SKILL_ANATOMY_ADDENDUM,
    DEFINITION_OF_DONE,
    FIVE_AXIS_REVIEW_GOAL,
    LIFECYCLE,
    MAKER_CHECKER_CONTRACT,
    PERSONAS,
    ROUTER_SYSTEM_PROMPT,
    VERIFICATION_GATES_BLOCK,
    build_route_note,
    lifecycle_sequence,
    route_intent,
    skill_names,
)

REPO = Path(__file__).resolve().parents[2]

EXPECTED_26 = {
    "using-agent-skills",
    "interview-me",
    "idea-refine",
    "spec-driven-development",
    "constraint-driven-development",
    "planning-and-task-breakdown",
    "incremental-implementation",
    "context-engineering",
    "source-driven-development",
    "doubt-driven-development",
    "frontend-ui-engineering",
    "api-and-interface-design",
    "browser-testing-with-devtools",
    "debugging-and-error-recovery",
    "code-review-and-quality",
    "code-simplification",
    "security-and-hardening",
    "performance-optimization",
    "accessibility-engineering",
    "git-workflow-and-versioning",
    "ci-cd-and-automation",
    "deprecation-and-migration",
    "documentation-and-adrs",
    "observability-and-instrumentation",
    "shipping-and-launch",
    "test-driven-development",
}


def test_all_26_source_skills_integrated():
    assert set(skill_names()) == EXPECTED_26
    for name in EXPECTED_26 - {"test-driven-development"}:
        skill = REPO / "skills" / "agent-skills" / name / "SKILL.md"
        assert skill.is_file(), f"missing integrated skill: {name}"
    # Collision handled by merge, not duplication.
    tdd = REPO / "skills" / "software-development" / "test-driven-development"
    assert (tdd / "SKILL.md").is_file()
    assert (tdd / "references" / "agent-skills-tdd.md").is_file()
    assert (tdd / "references" / "testing-patterns.md").is_file()


def test_persona_composition_links_resolve_to_hermes_guide():
    import re

    guide = (REPO / "docs/agent-skills/agents.md").resolve(strict=True)
    personas = list((REPO / "skills").glob("*/*/references/persona-*.md"))
    assert personas
    for persona in personas:
        links = re.findall(r"\[docs/agents\.md\]\(([^)]+)\)", persona.read_text(encoding="utf-8"))
        assert links, persona
        for target in links:
            assert (persona.parent / target).resolve(strict=True) == guide


def test_workflow_request_precedes_subject_and_incidental_ci():
    assert route_intent("Interview me about requirements for the mobile app")[0] == "interview-me"
    assert route_intent("Check WCAG contrast in CI")[0] == "accessibility-engineering"
    assert route_intent("Configure CI")[0] == "ci-cd-and-automation"
    assert "ci-cd-and-automation" not in route_intent("Specific choices")
    assert route_intent("Review the implementation before merge")[0] == "code-review-and-quality"


def test_incidental_fragments_do_not_inject_turn_notes():
    from types import SimpleNamespace

    from agent.turn_context import consume_agent_skills_route_note, stage_agent_skills_route_note

    agent = SimpleNamespace()
    for request in ("Specific choices", "Inspect the colors", "I had breakfast",
                    "Preview a file", "Encode the output"):
        assert not stage_agent_skills_route_note(agent, request), request
        assert not consume_agent_skills_route_note(agent)
    request = "Review the migrations"
    assert stage_agent_skills_route_note(agent, request)
    note = consume_agent_skills_route_note(agent)
    assert "deprecation-and-migration" in note and "code-review-and-quality" in note
    assert not consume_agent_skills_route_note(agent)
    assert not stage_agent_skills_route_note(agent, request)


def test_lifecycle_order_define_to_ship():
    seq = lifecycle_sequence()
    assert seq[0] == "using-agent-skills"
    assert seq[1] == "interview-me"
    assert seq[-1] == "shipping-and-launch"
    assert list(LIFECYCLE) == ["DEFINE", "PLAN", "BUILD", "VERIFY", "REVIEW", "SHIP"]
    # Total population: 26 source skills across the lifecycle.
    assert len(seq) == 26


def test_router_intent_mapping():
    assert route_intent("please review this code before merge")[0] == "code-review-and-quality"
    assert "debugging-and-error-recovery" in route_intent("the build is broken, debug this bug")
    assert "spec-driven-development" in route_intent("new feature, write a spec first")
    assert "accessibility-engineering" in route_intent("audit wcag accessibility")
    assert "planning-and-task-breakdown" in route_intent("I have a spec, break it into tasks")
    assert route_intent("") == []


# DP-A10: Tier-0 descriptions are hardline-capped at <=60 chars, so trigger
# fragments cut from the long FW descriptions are compensated in the router
# table. Each phrase below is verbatim from the owner skill's SKILL.md body
# (When-to-Use bullet, intro, or heading) and was unrouted (or routed to a
# competitor) before it was added. One assert per added phrase: the phrase's
# sentence must route to its owner as the FIRST result.
DP_A10_PHRASES = [
    ("keyboard navigation", "accessibility-engineering", "Keyboard navigation is broken on this page"),
    ("screen reader", "accessibility-engineering", "The screen reader can't read this button"),
    ("module boundaries", "api-and-interface-design", "Define module boundaries between frontend and backend"),
    ("console errors", "browser-testing-with-devtools", "Capture console errors from the page"),
    ("network requests", "browser-testing-with-devtools", "Analyze network requests and inspect the responses"),
    ("github actions", "ci-cd-and-automation", "Configure GitHub Actions so checks run automatically"),
    ("five-axis", "code-review-and-quality", "Assess this pull request on the five-axis quality dimensions before it enters main"),
    ("deeply nested", "code-simplification", "This code is deeply nested with long functions and unclear names, clean it up"),
    ("shipping junk", "constraint-driven-development", "Stop shipping junk, define our quality standards once"),
    ("hallucinated apis", "context-engineering", "Agent output is full of hallucinated APIs"),
    ("root cause", "debugging-and-error-recovery", "Something worked yesterday and now behavior doesn't match expectations, find the root cause"),
    ("sunset", "deprecation-and-migration", "Sunset this legacy feature that nobody owns but everybody depends on"),
    ("expand/contract", "deprecation-and-migration", "Rename this database column without downtime using expand/contract"),
    ("architecture decision", "documentation-and-adrs", "Document this architecture decision and the reasoning behind it"),
    ("non-trivial", "doubt-driven-development", "Cross-examine this non-trivial irreversible decision"),
    ("adversarial", "doubt-driven-development", "Give this claim an adversarial review before it stands"),
    ("responsive layouts", "frontend-ui-engineering", "Implement responsive layouts for this user-facing page"),
    ("merge conflict", "git-workflow-and-versioning", "Resolve a merge conflict on main"),
    ("refine this idea", "idea-refine", "Help me refine this idea before converging on one"),
    ("thin vertical slices", "incremental-implementation", "Roll this out in thin vertical slices and verify each step"),
    ("underspecified", "interview-me", "This ask is underspecified"),
    ("are we sure", "interview-me", "Before we start, are we sure about the goal?"),
    ("tracing", "observability-and-instrumentation", "Add tracing to this background job so incidents are diagnosable"),
    ("bottleneck", "performance-optimization", "Profile it and fix the bottlenecks"),
    ("n+1", "performance-optimization", "Fix the n+1 query patterns hammering the database"),
    ("implementable units", "planning-and-task-breakdown", "Break the spec into implementable units"),
    ("supply chain", "security-and-hardening", "Review the supply chain risks for this payment feature"),
    ("gdpr", "security-and-hardening", "Check GDPR compliance for the data we store"),
    ("official documentation", "source-driven-development", "Check the official documentation for this framework before implementing"),
    ("acceptance criteria", "spec-driven-development", "Spell out the acceptance criteria before anyone writes code"),
]


def test_router_dp_a10_trigger_phrases_route_to_owner_first():
    for phrase, owner, sentence in DP_A10_PHRASES:
        routed = route_intent(sentence)
        assert routed and routed[0] == owner, f"DP-A10 phrase {phrase!r}: {sentence!r} -> {routed}, want first {owner!r}"


def test_router_dp_a10_negative_samples_keep_old_owner():
    # Generic words must not be stolen by the new phrases (plan DP-A10 step 2:
    # e.g. a bare "audit" was deliberately NOT added to security, because
    # a11y/perf intents also say audit). The meta-skill still has no entry.
    negatives = [
        ("audit wcag accessibility", "accessibility-engineering"),
        ("update the documentation for this feature", "documentation-and-adrs"),
        ("the page is slow, performance problem", "performance-optimization"),
        ("please review this code before merge", "code-review-and-quality"),
        ("I have a spec, break it into tasks", "planning-and-task-breakdown"),
        ("Set up a CI pipeline with quality gates on every pull request", "ci-cd-and-automation"),
        ("Add logs, metrics, traces and alerts for this service", "observability-and-instrumentation"),
    ]
    for sentence, owner in negatives:
        routed = route_intent(sentence)
        assert routed and routed[0] == owner, f"negative sample {sentence!r} -> {routed}, want first {owner!r}"
    assert route_intent("using agent skills") == []


def test_five_axis_review_goal_replaces_old_inline_prompt():
    for axis in ("Correctness", "Readability", "Architecture", "Security", "Performance"):
        assert axis in FIVE_AXIS_REVIEW_GOAL
    assert "what was verified vs. only read" in FIVE_AXIS_REVIEW_GOAL


def test_definition_of_done_and_gates_present():
    assert "DEFINITION OF DONE" in DEFINITION_OF_DONE
    assert "fail" in DEFINITION_OF_DONE and "pass with it" in DEFINITION_OF_DONE
    assert "Nothing to save" in VERIFICATION_GATES_BLOCK
    assert "Verification" in CURATOR_SKILL_ANATOMY_ADDENDUM


def test_maker_checker_contract_and_personas():
    assert "never verifies its own work" in MAKER_CHECKER_CONTRACT
    assert set(PERSONAS) == {
        "code-reviewer",
        "test-engineer",
        "security-auditor",
        "web-performance-auditor",
        "accessibility-auditor",
    }
    for rel in PERSONAS.values():
        assert (REPO / rel).is_file(), f"persona file missing: {rel}"


def test_old_owners_delegate_to_engine():
    review = (REPO / "agent" / "review_engine.py").read_text(encoding="utf-8")
    assert "from agent.agent_skills_quality import FIVE_AXIS_REVIEW_GOAL" in review
    assert "independent senior reviewer. Thoroughly review" not in review

    bg = (REPO / "agent" / "background_review.py").read_text(encoding="utf-8")
    assert bg.count("VERIFICATION_GATES_BLOCK") >= 4  # import + 3 prompts

    curator = (REPO / "agent" / "curator.py").read_text(encoding="utf-8")
    assert "CURATOR_SKILL_ANATOMY_ADDENDUM" in curator

    vstop = (REPO / "agent" / "verification_stop.py").read_text(encoding="utf-8")
    assert "DEFINITION_OF_DONE_SUMMARY" in vstop


def test_runtime_route_note_and_staging():
    note = build_route_note("please review this code before merge")
    assert "code-review-and-quality" in note
    assert build_route_note("hello how are you") == ""
    assert "using-agent-skills" in ROUTER_SYSTEM_PROMPT

    from types import SimpleNamespace

    from agent.turn_context import consume_agent_skills_route_note, stage_agent_skills_route_note

    agent = SimpleNamespace()
    assert stage_agent_skills_route_note(agent, "debug this broken build bug") is True
    # dedupe: identical ask stays quiet
    assert stage_agent_skills_route_note(agent, "debug this broken build bug") is False
    staged = consume_agent_skills_route_note(agent)
    assert "debugging-and-error-recovery" in staged
    assert consume_agent_skills_route_note(agent) == ""


def test_e2e_main_dispatches_child_and_parent_checks_handle(monkeypatch):
    """Real delegation rail: parent dispatches a child, the completion
    re-enters the parent queue, and the parent checker (maker/checker
    contract) accepts only summaries carrying a verifiable handle."""
    import json
    import re
    import time
    from unittest.mock import MagicMock

    import agent.subagents.spawn as dt
    from agent.agent_skills_quality import PERSONAS

    parent = MagicMock()
    parent._delegate_depth = 0
    parent.session_id = "e2e-parent"
    parent._interrupt_requested = False
    parent._active_children = []
    parent._active_children_lock = None

    mode = {"bad": False}

    def fake_run_single_child(task_index, goal, child=None, parent_agent=None, **kw):
        summary = (
            "uploaded successfully, done!"
            if mode["bad"]
            else "REVIEW: ok. Handle: tests/agent/test_agent_skills_quality.py (passed)"
        )
        return {
            "task_index": 0,
            "status": "completed",
            "summary": summary,
            "api_calls": 2,
            "duration_seconds": 0.1,
            "model": "m",
            "exit_reason": "completed",
        }

    fake_child = MagicMock()
    fake_child._delegate_role = "leaf"
    creds = {
        "model": "m", "provider": None, "base_url": None, "api_key": None,
        "api_mode": None, "command": None, "args": None,
    }
    monkeypatch.setattr(dt, "_build_child_agent", lambda **kw: fake_child)
    monkeypatch.setattr(dt, "_run_single_child", fake_run_single_child)
    monkeypatch.setattr("agent.subagents.routes._resolve_delegation_credentials", lambda *a, **k: creds)

    from terminal_backends.process_registry import process_registry

    def collect():
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                evt = process_registry.completion_queue.get(timeout=0.5)
            except Exception:
                continue
            if evt.get("type") == "async_delegation":
                return evt["results"][0]["summary"]
        return None

    ctx = FIVE_AXIS_REVIEW_GOAL + "\nPersona: " + PERSONAS["code-reviewer"]
    out = dt.delegate_task(tasks=[{"goal": "Review recent work", "context": ctx}], background=True, parent_agent=parent)
    assert json.loads(out)["status"] == "dispatched"
    good = collect()
    assert good is not None

    mode["bad"] = True
    out = dt.delegate_task(tasks=[{"goal": "Upload it", "context": "upload"}], background=True, parent_agent=parent)
    assert json.loads(out)["status"] == "dispatched"
    bad = collect()
    assert bad is not None

    handle = re.compile(r"(https?://\S+|[A-Za-z]:\\[\w\\.-]+|[\w/.-]+\.py\b|passed|PR #?\d+)")
    assert handle.search(good), "parent must accept child summary with verifiable handle"
    assert not handle.search(bad), "parent must reject child self-report without a handle"


def test_skills_index_system_prompt_carries_router():
    from agent.prompt_builder import _render_skills_index

    rendered = _render_skills_index(
        {"agent-skills": [("using-agent-skills", "Routes work.")]
        },
        compact_categories=None,
        available_tools={"skill_view", "terminal"},
    )
    assert ROUTER_SYSTEM_PROMPT in rendered
    assert "agent-skills" in rendered
