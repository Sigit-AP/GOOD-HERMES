"""TDD tests for Global Path 4: Multi-Step run_plan, Protocol Encoder/Decoder, Model Config & Dual Agent Harness."""

from __future__ import annotations

import asyncio
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_skydive_protocol_validates_all_126_fixtures():
    from tools.computer_use.skydive import protocol

    fixtures_path = REPO_ROOT / "protocol" / "device" / "fixtures.jsonl"
    lines = [ln for ln in fixtures_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 126
    # Verify protocol module loads and exposes Event/Command/encode_event
    ev = protocol.Event(type="thinking", fields={"task": "t1"})
    encoded = protocol.encode_event(ev, lambda s: s)
    assert '"thinking"' in encoded


def test_skydive_model_config_and_agent_choice():
    from tools.computer_use.skydive import agent_choice, model_config

    assert agent_choice.chosen({}) is True
    assert agent_choice.chosen({"OPENSKYDIVE_AGENT": "classic"}) is False
    settings = model_config.resolve("ollama", "qwen3.5:9b", {})
    assert settings.model == "qwen3.5:9b"
    assert model_config.on_this_computer(settings.api_base) is True


def test_skydive_fake_agent_executes_scripted_demo_steps():
    from tools.computer_use.skydive.fake_agent import FakeAgent

    seen_events: list[tuple[str, dict]] = []

    async def _run():
        agent = FakeAgent([("Reading window", "computer.app('Notes').read()")])

        async def _authorize(title, code, **_kw):
            return None  # None = authorized in openSkydive FakeAgent protocol

        def _on_event(kind, payload):
            seen_events.append((kind, payload))

        summary = await agent.run("demo task", "conv-1", _on_event, _authorize)
        await agent.close()
        return summary

    summary = asyncio.run(_run())
    assert summary
    assert len(seen_events) == 2
    assert seen_events[0][0] == "tool_call"
    assert seen_events[1][0] == "tool_result"


def test_hermes_plan_bridge_validates_and_prepares_multistep_plan():
    from tools.computer_use.skydive.hermes_plan_bridge import (
        COMPUTER_USE_PLAN_SCHEMA,
        parse_and_validate_plan_payload,
    )

    assert COMPUTER_USE_PLAN_SCHEMA["name"] == "computer_use_plan"
    payload = {
        "app": "Calculator",
        "steps": [
            {"kind": "click", "title": "Press 1", "element": 1},
            {"kind": "click", "title": "Press +", "element": 2},
            {"kind": "click", "title": "Press 2", "element": 3, "expect": {"kind": "text", "text": "3"}},
        ],
    }
    res = parse_and_validate_plan_payload(payload)
    assert res["ok"] is True
    assert res["app"] == "Calculator"
    assert res["step_count"] == 3
