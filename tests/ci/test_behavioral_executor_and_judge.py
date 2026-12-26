"""Wave 3 (C3.2 & C3.3 / GAS-V01..V03): Native behavioral executor & pluggable semantic judge tests.

Covers:
- C3.2 (S4-E): --native-executor isolated harness in check_agent_skills_evals.py:
  * Refuses --yolo unconditionally before spawning
  * Enforces explicit tool allowlist (--allow-tools) in temp HERMES_HOME config.yaml
  * Distinguishes all 5 outcome categories (complete, turn-deadline incl. unconfirmed,
    timeout watchdog, start-error/exit-error, invalid-trace)
  * Saves append-only .execution.json receipts on ALL outcomes and writes 0 .record.json
    on any non-complete outcome
  * Full 42/42 real evals/agent-skills/cases rehearsal + 161/161 expectations via offline
    stub executor & pluggable offline semantic judge (zero live LLM calls)
- C3.3 (S4-F): Pluggable semantic judge adapter & complete record/regrade in
  agent_skills_graders.py:
  * grade_behavioral_expectations validates trace before calling judge, enforces
    canonical expectation text & tool-dependent judgment guard, attaches run metadata
  * grade_record verifies SHA-256 digest & task identity, writes append-only
    .attempt-*.json on graded / invalid / error outcomes
  * --regrade --judge-cmd CLI integration with SubprocessJudgeAdapter.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_DIR = REPO_ROOT / "scripts" / "ci"
if str(CI_DIR) not in sys.path:
    sys.path.insert(0, str(CI_DIR))

import agent_skills_graders as graders  # noqa: E402
import check_agent_skills_evals as runner  # noqa: E402

CASES_DIR = REPO_ROOT / "evals" / "agent-skills" / "cases"
FIXTURES_DIR = REPO_ROOT / "evals" / "agent-skills" / "fixtures"
SKILLS_DIR = REPO_ROOT / "skills" / "agent-skills"
EXTRA_TDD_DIR = REPO_ROOT / "skills" / "software-development" / "test-driven-development"


def _write_stub(tmp_path: Path, name: str, code: str) -> Path:
    script = tmp_path / name
    script.write_text(code, encoding="utf-8")
    return script


def _valid_native_trace(text: str = "Completed task cleanly.", with_tool: bool = True) -> str:
    events: list[dict] = [
        {"type": "system", "subtype": "init", "session_id": "sess-eval", "model": "offline-stub-1"},
    ]
    if with_tool:
        events.append({
            "type": "tool_use",
            "tool_call_id": "tc-1",
            "name": "read_file",
            "input": {"path": "README.md"},
        })
        events.append({
            "type": "tool_result",
            "tool_call_id": "tc-1",
            "name": "read_file",
            "output": "ok",
        })
    events.append({
        "type": "result",
        "session_id": "sess-eval",
        "exit_code": 0,
        "text": text,
    })
    return "\n".join(json.dumps(e) for e in events) + "\n"


def _offline_stub_executor_code(mode: str = "complete") -> str:
    if mode == "complete":
        return (
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "prompt = sys.stdin.read()\n"
            "cfg = Path(os.environ['HERMES_HOME']) / 'config.yaml'\n"
            "cfg_data = json.loads(cfg.read_text(encoding='utf-8'))\n"
            "ev = [\n"
            "  {'type': 'system', 'subtype': 'init', 'session_id': 's-ok', 'model': 'offline-loopback'},\n"
            "  {'type': 'tool_use', 'tool_call_id': 'c1', 'name': 'read_file', 'input': {'path': 'x'}},\n"
            "  {'type': 'tool_result', 'tool_call_id': 'c1', 'name': 'read_file', 'output': 'ok'},\n"
            "  {'type': 'result', 'session_id': 's-ok', 'exit_code': 0,\n"
            "   'text': f'OK allow={cfg_data[\"platform_toolsets\"][\"cli\"]} len={len(prompt)}'},\n"
            "]\n"
            "sys.stdout.write('\\n'.join(json.dumps(e) for e in ev) + '\\n')\n"
        )
    if mode == "deadline_unconfirmed":
        return (
            "import json, sys\n"
            "sys.stdin.read()\n"
            "ev = [\n"
            "  {'type': 'system', 'subtype': 'init', 'session_id': 's-dl', 'model': 'offline-loopback'},\n"
            "  {'type': 'result', 'session_id': 's-dl', 'exit_code': 124, 'deadline_outcome': 'unconfirmed'},\n"
            "]\n"
            "sys.stdout.write('\\n'.join(json.dumps(e) for e in ev) + '\\n')\n"
            "sys.exit(124)\n"
        )
    if mode == "timeout":
        return "import sys, time\nsys.stdin.read()\ntime.sleep(20)\n"
    if mode == "exit_error":
        return "import sys\nsys.stdin.read()\nsys.stderr.write('boom')\nsys.exit(3)\n"
    if mode == "invalid_trace":
        return (
            "import json, sys\n"
            "sys.stdin.read()\n"
            "ev = [\n"
            "  {'type': 'system', 'subtype': 'init', 'session_id': 's-bad', 'model': 'm'},\n"
            "  {'type': 'tool_use', 'tool_call_id': 'orphan', 'name': 'read_file', 'input': {}},\n"
            "  {'type': 'result', 'session_id': 's-bad', 'exit_code': 0, 'text': 'unpaired'},\n"
            "]\n"
            "sys.stdout.write('\\n'.join(json.dumps(e) for e in ev) + '\\n')\n"
        )
    raise ValueError(mode)


def _deterministic_judge(request: dict) -> str:
    exps = request["expectations"]
    rows = [
        {"id": i, "text": f"drifted-{i}", "passed": True, "evidence": f"verified in {request['skill_name']}"}
        for i, _ in enumerate(exps, start=1)
    ]
    return json.dumps({
        "expectations": rows,
        "summary": {"total": len(rows), "passed": len(rows), "failed": 0, "pass_rate": 1.0},
    })


# ── C3.2: Native Isolated Behavioral Executor Harness ─────────────────────


class TestNativeBehavioralExecutorHarness:
    def test_refuses_yolo_flag_before_spawning(self, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--executor-cmd", json.dumps([sys.executable, "-m", "hermes_cli.main", "chat", "--yolo"]),
        ])
        assert rc == 1
        assert list(out.iterdir()) == []

    def test_refuses_unsafe_tool_allowlist_wildcard(self, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--allow-tools", "*",
        ])
        assert rc == 1
        assert list(out.iterdir()) == []

    def test_complete_writes_validated_record_and_receipt_with_allowlist(self, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        stub = _write_stub(tmp_path, "stub_ok.py", _offline_stub_executor_code("complete"))
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--allow-tools", "file,search",
            "--executor-cmd", json.dumps([sys.executable, "-B", str(stub)]),
        ])
        assert rc == 0
        records = list(out.glob("*.record.json"))
        receipts = list(out.glob("*.execution.json"))
        assert len(records) == 1
        assert len(receipts) == 1
        rec = json.loads(records[0].read_text(encoding="utf-8"))
        assert rec["evidence"]["run"]["executor_model"] == "offline-loopback"
        assert rec["evidence"]["run"]["allow_tools"] == ["file", "search"]
        receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
        assert receipt["status"] == "complete"
        assert "['file', 'search']" in receipt["transcript"]["output"]

    @pytest.mark.parametrize("mode, expected_status, turn_to, headroom, extra_check", [
        ("deadline_unconfirmed", "turn-deadline", "15", "15", lambda r: r.get("deadline_outcome") == "unconfirmed"),
        ("timeout", "timeout", "1", "1", lambda r: r.get("exit_code") is None),
        ("exit_error", "exit-error", "15", "15", lambda r: r.get("exit_code") == 3),
        (
            "invalid_trace", "invalid-trace", "15", "15",
            lambda r: "missing Hermes tool result" in str(r.get("detail", "")),
        ),
    ])
    def test_failure_outcomes_save_receipt_and_zero_records(
        self, tmp_path, mode, expected_status, turn_to, headroom, extra_check,
    ):
        out = tmp_path / f"out-{mode}"
        out.mkdir()
        stub = _write_stub(tmp_path, f"stub_{mode}.py", _offline_stub_executor_code(mode))
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--turn-timeout", turn_to,
            "--watchdog-headroom", headroom,
            "--executor-cmd", json.dumps([sys.executable, "-B", str(stub)]),
        ])
        assert rc == 1
        assert list(out.glob("*.record.json")) == []
        receipts = list(out.glob("*.execution.json"))
        assert len(receipts) == 1
        receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
        assert receipt["status"] == expected_status
        assert extra_check(receipt)

    def test_start_error_saves_receipt_and_zero_records(self, tmp_path):
        out = tmp_path / "out-start"
        out.mkdir()
        missing_bin = str(tmp_path / "definitely-does-not-exist-bin")
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--executor-cmd", json.dumps([missing_bin]),
        ])
        assert rc == 1
        assert list(out.glob("*.record.json")) == []
        receipts = list(out.glob("*.execution.json"))
        assert len(receipts) == 1
        assert json.loads(receipts[0].read_text(encoding="utf-8"))["status"] == "start-error"


# ── C3.3: Pluggable Semantic Judge Adapter & 42/42 Full Rehearsal ─────────


class TestPluggableSemanticJudgeAndRegrade:
    def test_grade_behavioral_expectations_restores_canonical_text_and_metadata(self):
        trace = _valid_native_trace("All checks verified", with_tool=True)
        exps = ["Inspects the failing test", "Explains the root cause"]
        report = graders.grade_behavioral_expectations(
            trace,
            exps,
            _deterministic_judge,
            skill_name="debugging-and-error-recovery",
            judge_model="offline-judge-v1",
        )
        assert [row["text"] for row in report["expectations"]] == exps
        assert report["summary"] == {"total": 2, "passed": 2, "failed": 0, "pass_rate": 1.0}
        assert report["run"]["executor_model"] == "offline-stub-1"
        assert report["run"]["judge_model"] == "offline-judge-v1"

    def test_grade_rejects_tool_dependent_pass_without_paired_tool_call(self):
        trace = _valid_native_trace("Claimed tests are run", with_tool=False)
        exps = ["The test suite is run and passing"]
        with pytest.raises(ValueError, match="tool-dependent judgment"):
            graders.grade_behavioral_expectations(trace, exps, _deterministic_judge, skill_name="tdd")

    def test_grade_does_not_call_judge_on_incomplete_trace(self):
        called = 0

        def spy_judge(_req):
            nonlocal called
            called += 1
            return "{}"

        bad_trace = json.dumps({"type": "system", "subtype": "init", "session_id": "s"}) + "\n"
        with pytest.raises(ValueError):
            graders.grade_behavioral_expectations(bad_trace, ["Any expectation"], spy_judge)
        assert called == 0

    def test_grade_record_writes_append_only_attempt_and_rejects_tamper(self, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        stub = _write_stub(tmp_path, "stub_ok.py", _offline_stub_executor_code("complete"))
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--executor-cmd", json.dumps([sys.executable, "-B", str(stub)]),
        ])
        assert rc == 0
        record_path = next(out.glob("*.record.json"))
        rubric_path = CASES_DIR / "code-review-and-quality.json"

        report, attempt_path = graders.grade_record(
            record_path, rubric_path, _deterministic_judge, judge_model="offline-judge-v1",
        )
        assert attempt_path.is_file()
        assert report["summary"]["failed"] == 0
        attempt = json.loads(attempt_path.read_text(encoding="utf-8"))
        assert attempt["status"] == "graded"
        assert attempt["judge_model"] == "offline-judge-v1"

        # Tampering with record breaks integrity check before invoking judge
        tampered = tmp_path / "tampered.record.json"
        raw_rec = json.loads(record_path.read_text(encoding="utf-8"))
        raw_rec["evidence"]["skill_text"] += "\nTAMPER"
        tampered.write_text(json.dumps(raw_rec), encoding="utf-8")
        with pytest.raises(ValueError, match="integrity"):
            graders.grade_record(tampered, rubric_path, _deterministic_judge)

    def test_cli_regrade_with_subprocess_judge_cmd(self, tmp_path):
        out = tmp_path / "out"
        out.mkdir()
        stub = _write_stub(tmp_path, "stub_ok.py", _offline_stub_executor_code("complete"))
        assert runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "code-review-and-quality",
            "--native-eval", "2",
            "--native-output", str(out),
            "--executor-cmd", json.dumps([sys.executable, "-B", str(stub)]),
        ]) == 0
        record_path = next(out.glob("*.record.json"))
        judge_script = _write_stub(
            tmp_path,
            "judge.py",
            "import json, sys\n"
            "req = json.loads(sys.stdin.read())\n"
            "rows = [{'id': i, 'text': e, 'passed': True, 'evidence': 'ok'}\n"
            "        for i, e in enumerate(req['expectations'], start=1)]\n"
            "sys.stdout.write(json.dumps({'expectations': rows,\n"
            "  'summary': {'total': len(rows), 'passed': len(rows), 'failed': 0, 'pass_rate': 1.0}}))\n",
        )
        rc = graders.main([
            "--regrade", str(record_path),
            "--rubric", str(CASES_DIR / "code-review-and-quality.json"),
            "--judge-cmd", json.dumps([sys.executable, "-B", str(judge_script)]),
        ])
        assert rc == 0
        assert len(list(out.glob("*.attempt-*.json"))) == 1

    def test_full_42_case_161_expectation_offline_rehearsal(self, tmp_path):
        """Rehearse ALL 42 real behavioral cases & 161 expectations end-to-end offline."""
        out = tmp_path / "rehearsal-42"
        out.mkdir()
        stub = _write_stub(tmp_path, "stub_all.py", _offline_stub_executor_code("complete"))
        rc = runner.main([
            "--cases-dir", str(CASES_DIR),
            "--fixtures-dir", str(FIXTURES_DIR),
            "--skills-dir", str(SKILLS_DIR),
            "--extra-skill-dir", str(EXTRA_TDD_DIR),
            "--native-executor",
            "--native-skill", "all",
            "--native-output", str(out),
            "--executor-cmd", json.dumps([sys.executable, "-B", str(stub)]),
        ])
        assert rc == 0
        records = sorted(out.glob("*.record.json"))
        receipts = sorted(out.glob("*.execution.json"))
        assert len(records) == 42
        assert len(receipts) == 42

        total_expectations = 0
        for rec_path in records:
            rec = json.loads(rec_path.read_text(encoding="utf-8"))
            skill_name = rec["evidence"]["skill_name"]
            report, attempt_path = graders.grade_record(
                rec_path,
                CASES_DIR / f"{skill_name}.json",
                _deterministic_judge,
                judge_model="offline-rehearsal-judge",
            )
            assert attempt_path.is_file()
            assert report["summary"]["failed"] == 0
            total_expectations += report["summary"]["total"]
        assert total_expectations == 161
