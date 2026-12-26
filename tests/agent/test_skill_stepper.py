"""Wave 4 (Phase C4 / B2 S1-S6 + B9 Pilot / GAS-L01 & U01): Opt-in procedural stepper tests.

Covers all B2 K1-K9 components and all B9 pilot offline scenarios on
`source-driven-development` (plus generic frontmatter/heading skills):
- P-A1..A7: linear advance, skip/jump rejection, missing checklist item rejection,
  empty evidence_refs rejection, path existence & skill_dir containment check,
  stale step_id rejection, post-DONE advance rejection
- P-S1..S5: status initial/mid/UNKNOWN_SESSION/read-only/multi-session isolation
- P-G1..G6: _build_skill_message / _render_skill_block gating (future steps withheld,
  stable-prefix boundary preserved), skill_view gating + dedup bypass after advance,
  file_path un-gated, non-pilot byte-identical control
- P-H1..H3: content_hash invalidation -> BLOCKED (no silent advance), unmutated control,
  SHA-256 hash reproducibility
- P-R1..R4: flag OFF rollback byte-identical, parse->None fail-safe legacy, non-pilot
  byte-identical, BLOCKED vs parse-None distinction
- K7 (P-TS1): turn-stop gate bounded nudge in apply_stop_gates (stops after cap & when DONE)
- K8: compaction retention formatting (STEPPER_INJECTION_HEADER/FOOTER, omits DONE cursors).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent import skill_commands, skill_stepper, turn_stop_gates
from tools import skill_stepper_tool, skills_tool

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_SKILL = "source-driven-development"
PILOT_MD = REPO_ROOT / "skills" / "agent-skills" / PILOT_SKILL / "SKILL.md"
CONTROL_SKILL = "frontend-ui-engineering"
CONTROL_MD = REPO_ROOT / "skills" / "agent-skills" / CONTROL_SKILL / "SKILL.md"


@pytest.fixture(autouse=True)
def _reset_stepper(monkeypatch):
    skill_stepper.reset_stepper_store_for_tests()
    monkeypatch.delenv("HERMES_SKILL_STEPPER", raising=False)
    monkeypatch.delenv("HERMES_SKILL_STEPPER_SKILLS", raising=False)
    yield
    skill_stepper.reset_stepper_store_for_tests()


def _make_pilot_tmp(tmp_path: Path) -> tuple[Path, Path, str]:
    skill_dir = tmp_path / PILOT_SKILL
    fixtures = skill_dir / "fixtures"
    fixtures.mkdir(parents=True)
    text = PILOT_MD.read_text(encoding="utf-8")
    md_path = skill_dir / "SKILL.md"
    md_path.write_text(text, encoding="utf-8")
    (fixtures / "package.json").write_text('{"dependencies":{"react":"19.1.0"}}\n', encoding="utf-8")
    (fixtures / "docs-page.md").write_text("# Official Docs\n", encoding="utf-8")
    (fixtures / "implemented.ts").write_text("// Source: https://react.dev/reference\n", encoding="utf-8")
    (fixtures / "citations.md").write_text("- https://react.dev/reference\n", encoding="utf-8")
    return skill_dir, md_path, text


def _checklist_all_true(step: skill_stepper.StepDefinition) -> dict[str, bool]:
    return {item: True for item in step.required_checklist}


# ── K1 Parser & P-A1..A7 Advance ──────────────────────────────────────────


class TestStepperParserAndAdvance:
    def test_k1_parses_pilot_4_linear_steps_and_9_verification_items(self):
        text = PILOT_MD.read_text(encoding="utf-8")
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        assert len(steps) == 4
        assert [s.step_id for s in steps] == ["step-1", "step-2", "step-3", "step-4"]
        assert sum(len(s.required_checklist) for s in steps) == 9
        assert "Detect Stack and Versions" in steps[0].title
        assert "Fetch Official Documentation" in steps[1].title
        assert "Implement Following Documented Patterns" in steps[2].title
        assert "Cite Your Sources" in steps[3].title

    def test_k1_unparseable_or_empty_returns_none(self):
        assert skill_stepper.parse_stepper_steps("") is None
        assert skill_stepper.parse_stepper_steps("# Plain skill\nNo steps here.\n") is None

    def test_p_a1_linear_advance_step_1_through_4_to_done(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()
        store.activate_or_get("sess-a1", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        evidence_files = [
            "fixtures/package.json",
            "fixtures/docs-page.md",
            "fixtures/implemented.ts",
            "fixtures/citations.md",
        ]
        for idx, (step, ev_file) in enumerate(zip(steps, evidence_files)):
            res = json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL,
                step_id=step.step_id,
                checklist=_checklist_all_true(step),
                evidence_refs=[ev_file],
                session_id="sess-a1",
            ))
            assert res["ok"] is True, res
            assert res["completed_step"] == step.step_id
            if idx < len(steps) - 1:
                assert res["state"] == "ACTIVE"
                assert res["next_step"] == steps[idx + 1].step_id
                assert steps[idx + 1].title in res["content"]
            else:
                assert res["state"] == "DONE"
                assert res["next_step"] is None

        st = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-a1"))
        assert st["ok"] is True
        assert st["state"] == "DONE"
        assert st["active"] is None
        assert st["done"] == ["step-1", "step-2", "step-3", "step-4"]

    def test_p_a2_jump_to_step_2_rejected_and_cursor_unchanged(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        skill_stepper.get_stepper_store().activate_or_get("sess-a2", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        res = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL,
            step_id="step-2",
            checklist=_checklist_all_true(steps[1]),
            evidence_refs=["fixtures/docs-page.md"],
            session_id="sess-a2",
        ))
        assert res["ok"] is False
        st = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-a2"))
        assert st["active"] == "step-1"
        assert st["done"] == []

    def test_p_a3_missing_or_false_checklist_rejected(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        skill_stepper.get_stepper_store().activate_or_get("sess-a3", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        bad_false = {item: False for item in steps[0].required_checklist}
        for payload in (bad_false, {}):
            res = json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL,
                step_id="step-1",
                checklist=payload,
                evidence_refs=["fixtures/package.json"],
                session_id="sess-a3",
            ))
            assert res["ok"] is False
        st = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-a3"))
        assert st["active"] == "step-1"

    def test_p_a4_empty_evidence_refs_rejected(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        skill_stepper.get_stepper_store().activate_or_get("sess-a4", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        res = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL,
            step_id="step-1",
            checklist=_checklist_all_true(steps[0]),
            evidence_refs=[],
            session_id="sess-a4",
        ))
        assert res["ok"] is False
        st = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-a4"))
        assert st["active"] == "step-1"

    def test_p_a5_path_existence_and_skill_dir_containment(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        outside = tmp_path / "outside.txt"
        outside.write_text("escape", encoding="utf-8")
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        skill_stepper.get_stepper_store().activate_or_get("sess-a5", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        # (a) Missing file inside skill_dir -> rejected
        r_missing = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/does-not-exist.json"], session_id="sess-a5",
        ))
        assert r_missing["ok"] is False

        # (b) Path outside skill_dir -> rejected
        r_escape = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=[str(outside)], session_id="sess-a5",
        ))
        assert r_escape["ok"] is False

        # (c) Real fixture inside skill_dir -> accepted
        r_ok = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/package.json"], session_id="sess-a5",
        ))
        assert r_ok["ok"] is True

    def test_p_a6_and_p_a7_stale_step_and_post_done_rejected(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        skill_stepper.get_stepper_store().activate_or_get("sess-a6", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        assert json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/package.json"], session_id="sess-a6",
        ))["ok"] is True

        # P-A6: replay stale step-1 -> rejected, stays step-2
        stale = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/package.json"], session_id="sess-a6",
        ))
        assert stale["ok"] is False
        assert json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-a6"))[
            "active"
        ] == "step-2"

        # Finish remaining steps, then P-A7: post-DONE advance -> rejected
        for s, ev in zip(steps[1:], ["fixtures/docs-page.md", "fixtures/implemented.ts", "fixtures/citations.md"]):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id=s.step_id, checklist=_checklist_all_true(s),
                evidence_refs=[ev], session_id="sess-a6",
            ))["ok"] is True
        extra = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-4", checklist=_checklist_all_true(steps[3]),
            evidence_refs=["fixtures/citations.md"], session_id="sess-a6",
        ))
        assert extra["ok"] is False
        assert json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-a6"))[
            "state"
        ] == "DONE"


# ── P-S1..S5 Status & Isolation ───────────────────────────────────────────


class TestStepperStatusAndIsolation:
    def test_p_s1_through_p_s5_status_readonly_and_session_isolation(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()
        store.activate_or_get("sess-A", PILOT_SKILL, text, steps, skill_dir=skill_dir)
        store.activate_or_get("sess-B", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        # P-S3: unknown session
        unk = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="nope"))
        assert unk["ok"] is False
        assert unk["error"] == "UNKNOWN_SESSION"

        # P-S1 + P-S4: initial status & 3x read-only idempotence
        s1 = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-A"))
        s2 = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-A"))
        s3 = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-A"))
        assert s1 == s2 == s3
        assert (s1["total"], s1["active"], s1["done"]) == (4, "step-1", [])

        # P-S2 + P-S5: advance sess-A twice; sess-B stays isolated at step-1
        for s, ev in zip(steps[:2], ["fixtures/package.json", "fixtures/docs-page.md"]):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id=s.step_id, checklist=_checklist_all_true(s),
                evidence_refs=[ev], session_id="sess-A",
            ))["ok"] is True
        st_a = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-A"))
        st_b = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-B"))
        assert (st_a["active"], st_a["done"]) == ("step-3", ["step-1", "step-2"])
        assert (st_b["active"], st_b["done"]) == ("step-1", [])


# ── P-G1..G6 Gating, Stable Prefix, skill_view Dedup, P-R1..R4 Rollback ──


class TestStepperGatingAndRollback:
    def test_p_g1_g2_g5_g6_and_p_r1_r2_message_gating_and_rollback(self, tmp_path, monkeypatch):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        loaded_pilot = {"name": PILOT_SKILL, "content": text}
        ctrl_text = CONTROL_MD.read_text(encoding="utf-8")
        loaded_ctrl = {"name": CONTROL_SKILL, "content": ctrl_text}

        # Baseline with flag OFF
        baseline_pilot = skill_commands._build_skill_message(
            loaded_pilot, skill_dir, "[ACTIVATE]", user_instruction="Do work", session_id="sess-g",
        )
        baseline_ctrl = skill_commands._build_skill_message(
            loaded_ctrl, CONTROL_MD.parent, "[ACTIVATE]", user_instruction="Do UI", session_id="sess-g",
        )

        # Turn opt-in flag ON for PILOT_SKILL only
        monkeypatch.setenv("HERMES_SKILL_STEPPER", "1")
        monkeypatch.setenv("HERMES_SKILL_STEPPER_SKILLS", PILOT_SKILL)

        # P-G1: Step 1 only; future steps strictly withheld; stable prefix intact
        registered_prefixes: list[str] = []
        monkeypatch.setattr(skill_commands, "register_stable_prefix", registered_prefixes.append)
        gated_s1 = skill_commands._build_skill_message(
            loaded_pilot, skill_dir, "[ACTIVATE]", user_instruction="Do work", session_id="sess-g",
        )
        assert "Skill Stepper:" in gated_s1
        assert "Step 1: Detect Stack and Versions" in gated_s1
        assert "Step 2: Fetch Official Documentation" not in gated_s1
        assert "Step 3: Implement Following Documented Patterns" not in gated_s1
        assert "Step 4: Cite Your Sources" not in gated_s1
        assert registered_prefixes and gated_s1.startswith(registered_prefixes[-1])

        # P-G2: Advance to Step 2 -> Step 2 only
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        assert json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/package.json"], session_id="sess-g",
        ))["ok"] is True
        gated_s2 = skill_commands._build_skill_message(
            loaded_pilot, skill_dir, "[ACTIVATE]", user_instruction="Do work", session_id="sess-g",
        )
        assert "Step 2: Fetch Official Documentation" in gated_s2
        assert "Step 1: Detect Stack and Versions" not in gated_s2
        assert "Step 3: Implement Following Documented Patterns" not in gated_s2

        # P-G5 / P-R3: non-pilot control skill stays byte-identical even with flag ON
        ctrl_with_flag = skill_commands._build_skill_message(
            loaded_ctrl, CONTROL_MD.parent, "[ACTIVATE]", user_instruction="Do UI", session_id="sess-g",
        )
        assert ctrl_with_flag == baseline_ctrl

        # P-R2: unparseable skill fails safe to legacy byte-identical with flag ON
        unparseable = {"name": PILOT_SKILL, "content": "# No steps at all\nPlain body.\n"}
        monkeypatch.delenv("HERMES_SKILL_STEPPER", raising=False)
        unp_off = skill_commands._build_skill_message(unparseable, skill_dir, "[ACTIVATE]", session_id="sess-u")
        monkeypatch.setenv("HERMES_SKILL_STEPPER", "1")
        unp_on = skill_commands._build_skill_message(unparseable, skill_dir, "[ACTIVATE]", session_id="sess-u")
        assert unp_on == unp_off

        # P-R1: Rollback (flag OFF) restores byte-identical pilot prompt
        monkeypatch.delenv("HERMES_SKILL_STEPPER", raising=False)
        after_rollback = skill_commands._build_skill_message(
            loaded_pilot, skill_dir, "[ACTIVATE]", user_instruction="Do work", session_id="sess-g",
        )
        assert after_rollback == baseline_pilot

    def test_p_g3_and_p_g4_skill_view_gating_dedup_bypass_and_file_path_intact(self, tmp_path, monkeypatch):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        monkeypatch.setenv("HERMES_SKILL_STEPPER", "1")
        monkeypatch.setenv("HERMES_SKILL_STEPPER_SKILLS", PILOT_SKILL)
        monkeypatch.setattr(
            skills_tool, "skill_search_dirs", lambda: ([("local", tmp_path)], tmp_path),
        )
        monkeypatch.setattr(skills_tool, "_is_skill_disabled", lambda *a, **kw: False)

        # First view -> Step 1 slice + stepper metadata
        v1 = json.loads(skills_tool._skill_view_with_bump(
            {"name": PILOT_SKILL}, task_id="sess-sv", session_id="sess-sv",
        ))
        assert v1["success"] is True
        assert "stepper" in v1 and v1["stepper"]["active"] == "step-1"
        assert "Step 1: Detect Stack and Versions" in v1["content"]
        assert "Step 2: Fetch Official Documentation" not in v1["content"]

        # Advance to Step 2
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        assert json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/package.json"], session_id="sess-sv",
        ))["ok"] is True

        # Second view -> Step 2 slice (NOT a stale dedup stub!)
        v2 = json.loads(skills_tool._skill_view_with_bump(
            {"name": PILOT_SKILL}, task_id="sess-sv", session_id="sess-sv",
        ))
        assert v2["success"] is True
        assert v2.get("already_loaded") is not True
        assert v2["stepper"]["active"] == "step-2"
        assert "Step 2: Fetch Official Documentation" in v2["content"]
        assert "Step 1: Detect Stack and Versions" not in v2["content"]

        # P-G4: file_path fetch is NEVER gated
        fp = json.loads(skills_tool.skill_view(PILOT_SKILL, file_path="fixtures/package.json", task_id="sess-sv"))
        assert fp["success"] is True
        assert '"react"' in fp["content"]


# ── P-H1..H3 Hash Invalidation, K7 Turn-Stop Gate, K8 Compaction ─────────


class TestStepperHashInvalidationStopGateAndCompaction:
    def test_p_h1_h2_h3_content_hash_invalidation_blocks_without_silent_advance(self, tmp_path):
        skill_dir, md_path, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()
        store.activate_or_get("sess-h1", PILOT_SKILL, text, steps, skill_dir=skill_dir)
        store.activate_or_get("sess-h2", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        # P-H3: hash matches SHA-256 of SKILL.md
        expected_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        st = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-h1"))
        assert st["content_hash"] == expected_hash

        # Advance Step 1 on both sessions
        for sid in ("sess-h1", "sess-h2"):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
                evidence_refs=["fixtures/package.json"], session_id=sid,
            ))["ok"] is True

        # P-H2 control (unmutated): Step 2 advances normally on sess-h2
        assert json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-2", checklist=_checklist_all_true(steps[1]),
            evidence_refs=["fixtures/docs-page.md"], session_id="sess-h2",
        ))["ok"] is True

        # P-H1 mutated: append 1 byte to SKILL.md -> status BLOCKED, advance rejected
        md_path.write_text(text + "\n", encoding="utf-8")
        st_blocked = json.loads(skill_stepper_tool.skill_stepper_status(skill=PILOT_SKILL, session_id="sess-h1"))
        assert st_blocked["state"] == "BLOCKED"
        adv_blocked = json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-2", checklist=_checklist_all_true(steps[1]),
            evidence_refs=["fixtures/docs-page.md"], session_id="sess-h1",
        ))
        assert adv_blocked["ok"] is False
        assert "BLOCKED" in adv_blocked["error"]

    def test_k7_turn_stop_gate_nudges_active_stepper_and_respects_cap(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        skill_stepper.get_stepper_store().activate_or_get("sess-ts", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        agent = SimpleNamespace(
            session_id="sess-ts",
            _emit_interim_assistant_message=lambda _m: None,
            _flush_messages_to_session_db=lambda _m, _h: None,
            _interim_content_was_streamed=lambda _s: False,
        )
        messages: list[dict] = []

        # Attempt 1 & 2 nudge; attempt 3 stops nudging (bounded anti-loop cap)
        for attempt in range(skill_stepper.MAX_STEPPER_STOP_NUDGES):
            verdict = turn_stop_gates.apply_stop_gates(
                agent,
                {"role": "assistant", "content": "Done!"},
                final_response="Done!",
                messages=messages,
                conversation_history=[],
                pending_verification_response=None,
                pending_verification_response_previewed=False,
            )
            assert verdict.continue_turn is True
            assert PILOT_SKILL in messages[-1]["content"]
            assert "step-1" in messages[-1]["content"]

        verdict_capped = turn_stop_gates.apply_stop_gates(
            agent,
            {"role": "assistant", "content": "Done!"},
            final_response="Done!",
            messages=messages,
            conversation_history=[],
            pending_verification_response=None,
            pending_verification_response_previewed=False,
        )
        assert verdict_capped.continue_turn is False
        assert verdict_capped.final_response == "Done!"

    def test_k8_compaction_retention_formats_active_cursor_and_omits_done(self, tmp_path):
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()
        store.activate_or_get("sess-cmp", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        block = store.format_for_compaction_injection("sess-cmp")
        assert block is not None
        assert skill_stepper.STEPPER_INJECTION_HEADER in block
        assert skill_stepper.STEPPER_INJECTION_FOOTER in block
        assert PILOT_SKILL in block
        assert "step-1" in block

        # Once all steps are DONE, compaction injection returns None
        for s, ev in zip(steps, [
            "fixtures/package.json", "fixtures/docs-page.md",
            "fixtures/implemented.ts", "fixtures/citations.md",
        ]):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id=s.step_id, checklist=_checklist_all_true(s),
                evidence_refs=[ev], session_id="sess-cmp",
            ))["ok"] is True
        assert store.format_for_compaction_injection("sess-cmp") is None

    def test_tool_discovery_includes_skill_stepper_tool_and_passes_guard(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "check_tool_discovery", REPO_ROOT / "scripts" / "check_tool_discovery.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        tracked = [
            p.relative_to(REPO_ROOT).as_posix()
            for p in (REPO_ROOT / "tools").rglob("*.py")
        ]
        rc, output = mod.run_check(tracked=tracked)
        assert rc == 0, output
        assert "tools.skill_stepper_tool" in mod.listed_tool_modules(REPO_ROOT / "tools" / "registry.py")

    def test_stepper_tools_gated_by_opt_in_check_fn(self, monkeypatch):
        from tools import registry as reg_mod

        assert skill_stepper_tool._check_stepper_reqs() is False
        monkeypatch.setenv("HERMES_SKILL_STEPPER", "1")
        assert skill_stepper_tool._check_stepper_reqs() is True
        assert reg_mod.registry.get_entry("skill_stepper_advance") is not None
        assert reg_mod.registry.get_entry("skill_stepper_status") is not None

    def test_compaction_fold_reinjects_dedupes_and_strips_when_done(self, tmp_path):
        from agent import conversation_compression as comp

        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()
        agent = SimpleNamespace(
            session_id="sess-fold",
            _repair_message_sequence=lambda _m: None,
        )

        # Control: no active stepper -> 0 bytes changed
        clean = [{"role": "user", "content": "hello"}]
        comp._fold_stepper_snapshot(agent, clean)
        assert clean == [{"role": "user", "content": "hello"}]

        # Active stepper -> folded into compressed messages
        store.activate_or_get("sess-fold", PILOT_SKILL, text, steps, skill_dir=skill_dir)
        msgs = [{"role": "user", "content": "working on task"}]
        comp._fold_stepper_snapshot(agent, msgs)
        assert any(skill_stepper.STEPPER_INJECTION_HEADER in str(m.get("content", "")) for m in msgs)
        assert any("step-1" in str(m.get("content", "")) for m in msgs)

        # Advance to step-2 and compact again -> no duplicate header stacking, reflects step-2
        assert json.loads(skill_stepper_tool.skill_stepper_advance(
            skill=PILOT_SKILL, step_id="step-1", checklist=_checklist_all_true(steps[0]),
            evidence_refs=["fixtures/package.json"], session_id="sess-fold",
        ))["ok"] is True
        comp._fold_stepper_snapshot(agent, msgs)
        joined = "\n".join(str(m.get("content", "")) for m in msgs)
        assert joined.count(skill_stepper.STEPPER_INJECTION_HEADER) == 1
        assert "step-2" in joined
        assert "step-1" not in joined

        # Complete all steps and compact -> stale snapshot completely stripped
        for s, ev in zip(steps[1:], ["fixtures/docs-page.md", "fixtures/implemented.ts", "fixtures/citations.md"]):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id=s.step_id, checklist=_checklist_all_true(s),
                evidence_refs=[ev], session_id="sess-fold",
            ))["ok"] is True
        comp._fold_stepper_snapshot(agent, msgs)
        joined_done = "\n".join(str(m.get("content", "")) for m in msgs)
        assert skill_stepper.STEPPER_INJECTION_HEADER not in joined_done
        assert "working on task" in joined_done

    def test_done_and_blocked_cursors_do_not_leak_stepper_tool_availability(self, tmp_path, monkeypatch):
        monkeypatch.delenv("HERMES_SKILL_STEPPER", raising=False)
        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()

        assert skill_stepper_tool._check_stepper_reqs() is False
        store.activate_or_get("sess-leak", PILOT_SKILL, text, steps, skill_dir=skill_dir)
        assert skill_stepper_tool._check_stepper_reqs() is True

        for s, ev in zip(
            steps,
            ["fixtures/package.json", "fixtures/docs-page.md", "fixtures/implemented.ts", "fixtures/citations.md"],
        ):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id=s.step_id, checklist=_checklist_all_true(s),
                evidence_refs=[ev], session_id="sess-leak",
            ))["ok"] is True
        # DONE cursor must not keep stepper tools exposed when flag is OFF
        assert skill_stepper_tool._check_stepper_reqs() is False

        # BLOCKED cursor must also not keep stepper tools exposed when flag is OFF
        store.activate_or_get("sess-blk", PILOT_SKILL, text, steps, skill_dir=skill_dir)
        assert skill_stepper_tool._check_stepper_reqs() is True
        store.activate_or_get("sess-blk", PILOT_SKILL, text + "\n# changed\n", steps, skill_dir=skill_dir)
        assert skill_stepper_tool._check_stepper_reqs() is False

    def test_get_tool_definitions_reflects_stepper_opt_in_and_composite_toolsets(self, monkeypatch):
        from tools.schemas import get_tool_definitions

        monkeypatch.delenv("HERMES_SKILL_STEPPER", raising=False)

        def _stepper_names(toolsets):
            return {
                row["function"]["name"]
                for row in get_tool_definitions(
                    enabled_toolsets=toolsets,
                    quiet_mode=True,
                    skip_tool_search_assembly=True,
                )
                if row["function"]["name"].startswith("skill_stepper_")
            }

        # Warm memo cache with flag OFF: zero stepper tools exposed on composite toolsets
        assert _stepper_names(["hermes-cli"]) == set()
        assert _stepper_names(["coding"]) == set()

        # Flip flag ON: uncached check_fn + memo key must immediately expose both tools
        monkeypatch.setenv("HERMES_SKILL_STEPPER", "1")
        expected = {"skill_stepper_advance", "skill_stepper_status"}
        assert _stepper_names(["hermes-cli"]) == expected
        assert _stepper_names(["coding"]) == expected

        # Flip flag OFF again: must immediately disappear without stale TTL grace
        monkeypatch.delenv("HERMES_SKILL_STEPPER", raising=False)
        assert _stepper_names(["hermes-cli"]) == set()
        assert _stepper_names(["coding"]) == set()

    def test_compaction_fold_todo_plus_stepper_no_consecutive_user_and_rehydrated_strip(self, tmp_path):
        from agent import conversation_compression as comp
        from agent import conversation_compression_scaffolding as scaff
        from tools.todo_tool import TODO_INJECTION_HEADER

        skill_dir, _, text = _make_pilot_tmp(tmp_path)
        steps = skill_stepper.parse_stepper_steps(text, skill_name=PILOT_SKILL)
        assert steps is not None
        store = skill_stepper.get_stepper_store()
        store.activate_or_get("sess-combo", PILOT_SKILL, text, steps, skill_dir=skill_dir)

        todo_block = scaff.close_todo_snapshot(f"{TODO_INJECTION_HEADER}\n- [ ] Task A")
        agent = SimpleNamespace(
            session_id="sess-combo",
            _repair_message_sequence=lambda _m: None,
        )
        # Assistant tail followed by synthetic todo snapshot (as produced by _fold_todo_snapshot)
        msgs = [
            {"role": "assistant", "content": "Summary of earlier work."},
            {"role": "user", "content": todo_block, "_todo_snapshot_synthetic": True},
        ]
        comp._fold_stepper_snapshot(agent, msgs)
        user_rows = [m for m in msgs if m.get("role") == "user"]
        assert len(user_rows) == 1, f"expected single user row, got {len(user_rows)}"
        assert TODO_INJECTION_HEADER in user_rows[0]["content"]
        assert skill_stepper.STEPPER_INJECTION_HEADER in user_rows[0]["content"]
        assert scaff.is_user_role_scaffolding(user_rows[0]) is True

        # Rehydrated standalone stepper row (transient '_' flag stripped by DB reload) must be popped on DONE
        snapshot_only = store.format_for_compaction_injection("sess-combo")
        assert snapshot_only is not None
        rehydrated = [
            {"role": "assistant", "content": "Prior assistant reply."},
            {"role": "user", "content": snapshot_only},
        ]
        for s, ev in zip(
            steps,
            ["fixtures/package.json", "fixtures/docs-page.md", "fixtures/implemented.ts", "fixtures/citations.md"],
        ):
            assert json.loads(skill_stepper_tool.skill_stepper_advance(
                skill=PILOT_SKILL, step_id=s.step_id, checklist=_checklist_all_true(s),
                evidence_refs=[ev], session_id="sess-combo",
            ))["ok"] is True
        comp._fold_stepper_snapshot(agent, rehydrated)
        assert len(rehydrated) == 1
        assert rehydrated[0]["role"] == "assistant"

        # Session rotation carries active cursors from parent to child session
        store.activate_or_get("sess-parent", PILOT_SKILL, text, steps, skill_dir=skill_dir)
        store.carry_session("sess-parent", "sess-child")
        assert store.active_cursors("sess-parent") == []
        assert len(store.active_cursors("sess-child")) == 1

