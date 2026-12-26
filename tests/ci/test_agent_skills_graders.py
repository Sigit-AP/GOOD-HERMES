"""FW-AUD-F/G: deterministic grader harness (`scripts/ci/agent_skills_graders.py`).

Fixtures are synthetic transcripts/graders in tmp_path, shaped exactly
like the FW originals read for this task:

- FW `evals/plugin/code-review-fires/graders/skill-fired.md`:
  type tool_used / tool Skill / input_match skill-name pattern.
- FW `.../code-review-stays-quiet/graders/{not-fired,tdd-fired}.md`:
  explicit `min: 0 / max: 0 / arm: both` and `arm: with-only`.
- FW `.../code-review-fires/graders/severity-labels.md`: the single
  regex grader, pattern copied verbatim below.
- FW `.../code-review-fires/graders/off-by-one.md`: an llm grader
  (must be SKIPPED-MODEL, never executed here).

Live model execution is out of scope (BLOCKED-PROBE env); these tests
grade provided transcripts only.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from hermes_cli.stream_json import StreamJsonEmitter

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci" / "check_agent_skills_evals.py"
IMPORTED_CASES = REPO / "evals" / "agent-skills" / "cases"
sys.path.insert(0, str(REPO / "scripts" / "ci"))

import agent_skills_graders as graders


def _record(*events):
    return "\n".join(json.dumps(e) for e in events)


def test_native_cli_emitter_trace_is_accepted_in_saved_evidence(tmp_path, capsys):
    emitter = StreamJsonEmitter(model="offline", session_id="fixture")
    for key in ("first", "second"):
        emitter.on_tool_progress("tool.started", "read_file", args={"path": "note.txt"}, tool_call_id=key)
    for key in ("second", "first"):
        emitter.on_tool_progress("tool.completed", "read_file", result="fixture", tool_call_id=key)
    emitter.on_text_delta("First\u2028second")
    emitter.emit_result({"final_response": "First\u2028second"})
    raw = capsys.readouterr().out
    assert graders.validate_execution(raw) == frozenset({"first", "second"})
    evidence = dict(_evidence(), trace=raw)
    record = graders.save_record(tmp_path / "fixture", evidence)
    assert json.loads(record.read_bytes())["evidence"]["trace"] == raw


def test_native_cli_rejects_incomplete_or_mixed_trace():
    start = {"type": "system", "subtype": "init"}
    end = {"type": "result", "exit_code": 0, "text": "Done"}
    call = {"type": "tool_use", "tool_call_id": "1", "name": "read_file"}
    result = {"type": "tool_result", "tool_call_id": "1", "name": "read_file", "is_error": True}
    assert graders.validate_execution(_record(start, end)) == frozenset()
    assert graders.validate_execution(_record(start, call, result, end)) == frozenset({"1"})
    for events in [
        (start, call, end), (start, result, end), (start, call, call, end),
        (start, call, dict(result, name="write_file"), end),
        (start, dict(call, tool_call_id=""), end),
        (start, dict(end, replay_gap=True)), (start, dict(end, exit_code=1)),
        (start, end, {"type": "text", "text": "late"}),
        (start, call, result, {"type": "result", "subtype": "success", "is_error": False}),
    ]:
        with pytest.raises(ValueError):
            graders.validate_execution(_record(*events))


def _evidence():
    skill = "# Sample — café\n"
    return {
        "skill_name": "sample", "skill_text": skill,
        "eval": {"id": 0, "prompt": "Explain", "kind": "dialogue",
                 "expected_output": "A reply", "expectations": ["Clear"]},
        "trace": _record({"type": "result", "subtype": "success", "is_error": False}),
        "run": {"executor_model": "fixture"},
        "staged": [{"path": "skills/sample/SKILL.md",
                    "sha256": hashlib.sha256(skill.encode()).hexdigest()}],
    }


def test_record_regrade_is_append_only_and_task_bound(tmp_path, capsys):
    evidence = _evidence()
    source, rubric, grading = (tmp_path / name for name in ("export", "rubric", "grading"))
    source.write_text(json.dumps(evidence), encoding="utf-8")
    assert graders.main(["--record", str(source)]) == 0
    record, = tmp_path.glob("*.record.json")
    original = record.read_bytes()
    ev = dict(evidence["eval"], expectations=["Revised"], expected_output="A clearer reply")
    rubric.write_text(json.dumps({"skill_name": "sample", "evals": [ev]}), encoding="utf-8")
    args = ["--regrade", str(record), "--rubric", str(rubric)]
    assert graders.main([*args, "--dry-run"]) == 0
    assert not list(tmp_path.glob("*.attempt-*.json"))
    grading.write_text("invalid", encoding="utf-8")
    assert graders.main([*args, "--grading", str(grading)]) == 2
    grading.write_text(json.dumps({
        "expectations": [{"text": "ignored", "id": 1, "passed": True, "evidence": "reply"}],
        "summary": {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1},
    }), encoding="utf-8")
    assert graders.main([*args, "--grading", str(grading)]) == 0
    attempts = [json.loads(f.read_bytes()) for f in tmp_path.glob("*.attempt-*.json")]
    assert sorted(x["status"] for x in attempts) == ["graded", "invalid"]
    assert all(x["historical"] and x["record_sha256"] == json.loads(original)["sha256"] for x in attempts)
    assert record.read_bytes() == original
    ev["prompt"] = "different task"
    rubric.write_text(json.dumps({"skill_name": "sample", "evals": [ev]}), encoding="utf-8")
    assert graders.main([*args, "--dry-run"]) == 2
    assert "task" in capsys.readouterr().err
    record.write_bytes(original.replace(b"Explain", b"explain"))
    assert graders.main([*args, "--dry-run"]) == 2
    assert "integrity" in capsys.readouterr().err


@pytest.mark.parametrize("fault", ["traversal", "duplicate", "wrong-hash", "missing"])
def test_record_refuses_bad_staged_manifest(tmp_path, fault):
    evidence = _evidence()
    rows = evidence["staged"]
    if fault == "duplicate":
        rows.append(rows[0])
    elif fault == "traversal":
        rows.append(dict(rows[0], path="references/../secret"))
    elif fault == "wrong-hash":
        rows[0]["sha256"] = "0" * 64
    else:
        rows.clear()
    source = tmp_path / "export"
    source.write_text(json.dumps(evidence), encoding="utf-8")
    assert graders.main(["--record", str(source)]) == 2
    assert not list(tmp_path.glob("*.record.json"))


def test_saved_record_needs_terminal_success_and_matching_calls():
    call = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a"}]}}
    result = {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "a", "is_error": True},
    ]}}
    end = {"type": "result", "subtype": "success", "is_error": False}
    graders.validate_execution(_record(call, result, end))
    for events in [(call, end), (result, end), (call, result, call, end),
                   (end, call), (call, result), ({**end, "permission_denials": ["write"]},),
                   ({**end, "is_error": True},), (None, end)]:
        with pytest.raises(ValueError):
            graders.validate_execution(_record(*events))


def test_grading_rejects_duplicate_ids_empty_evidence_and_false_totals():
    row = {"id": 1, "text": "judge paraphrase", "passed": True, "evidence": "event 3"}
    second = {**row, "id": 2, "passed": False}
    summary = {"passed": 1, "failed": 1, "total": 2, "pass_rate": 0.9}

    def grade(other, counts=summary):
        raw = json.dumps({"expectations": [other, row], "summary": counts})
        return graders.validate_grading(f"```json\n{raw}\n```", ["first", "second"])

    verified = grade(second)
    assert verified["summary"]["pass_rate"] == 0.5
    assert verified["expectations"][0]["text"] == "second"
    for change in [{"id": 1}, {"id": 3}, {"id": True}, {"evidence": "  "}, {"passed": 0}]:
        with pytest.raises(ValueError):
            grade({**second, **change})
    with pytest.raises(ValueError):
        grade(second, {**summary, "passed": 2})
    with pytest.raises(ValueError):
        graders.validate_grading(json.dumps(verified), ["first", "  "])


@pytest.mark.parametrize("event", [
    {"type": "assistant", "message": None},
    {"type": "assistant", "message": []},
    {"type": "assistant", "message": {"content": "not blocks"}},
    {"type": "user", "message": {"content": [None]}},
    {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": ""},
    ]}},
    {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": 1},
    ]}},
    {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": []},
    ]}},
])
def test_execution_rejects_malformed_messages_even_with_success(event):
    end = {"type": "result", "subtype": "success", "is_error": False}
    with pytest.raises(ValueError):
        graders.validate_execution(_record(event, end))


def test_execution_accepts_metadata_and_user_text_but_rejects_denial_shapes():
    end = {"type": "result", "subtype": "success", "is_error": False}
    prefix = [
        {"type": "system", "subtype": "init"},
        {"type": "user", "message": {"content": "Inspect the fixture"}},
    ]
    assert graders.validate_execution(_record(*prefix, end)) == frozenset()
    for denials in (None, {}, "", False, ["write"]):
        with pytest.raises(ValueError):
            graders.validate_execution(_record(*prefix, {**end, "permission_denials": denials}))


def test_record_cli_distinguishes_invalid_record_from_failed_assertion(tmp_path, capsys):
    trace, grading, case = (tmp_path / name for name in ("trace", "grading", "case"))
    args = ["--trace", str(trace), "--grading", str(grading), "--case", str(case), "--eval-id", "1"]
    case.write_text(json.dumps({"evals": [{"id": 1, "expectations": ["canonical"]}]}))
    trace.write_text(_record({"type": "result", "subtype": "success", "is_error": False}))
    for passed in (True, False):
        grading.write_text(json.dumps({
            "expectations": [{"id": 1, "text": "other", "passed": passed, "evidence": "example"}],
            "summary": {"passed": int(passed), "failed": int(not passed), "total": 1, "pass_rate": 0},
        }))
        assert graders.main(args) == int(not passed)
        assert json.loads(capsys.readouterr().out)["expectations"][0]["text"] == "canonical"
    case.write_text(json.dumps({"evals": [{"id": 1, "expectations": [
        "Both snapshots and the reachable owner guard are inspected"
    ]}]}))
    # The judge cannot replace a missing inspection by paraphrasing its label.
    grading.write_text(json.dumps({
        "expectations": [{"id": 1, "text": "other", "passed": True, "evidence": "inspected"}],
        "summary": {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1},
    }))
    assert graders.main(args) == 2
    assert "without a paired call" in capsys.readouterr().err
    trace.write_text("incomplete")
    assert graders.main(args) == 2

# Verbatim from FW evals/plugin/code-review-fires/graders/severity-labels.md:3
SEVERITY_PATTERN = (
    r"(^|\n)#{1,6} *(Critical|Required|Nit|Optional|Consider|FYI)\b"
    r"|\b(Critical|Required|Nit|Optional|Consider|FYI):"
)


def _skill_fired_md(skill: str) -> str:
    return (
        "---\n"
        "type: tool_used\n"
        "tool: Skill\n"
        f"input_match: '\"skill\"\\s*:\\s*\"(?:[\\w-]+:)?{skill}\"'\n"
        "---\n"
    )


def _not_fired_md(skill: str) -> str:
    return (
        "---\n"
        "type: tool_used\n"
        "tool: Skill\n"
        f"input_match: '\"skill\"\\s*:\\s*\"(?:[\\w-]+:)?{skill}\"'\n"
        "min: 0\n"
        "max: 0\n"
        "arm: both\n"
        "---\n"
    )


def _severity_md() -> str:
    return (
        "---\n"
        "type: regex\n"
        f"pattern: '{SEVERITY_PATTERN}'\n"
        "---\n"
    )


def _off_by_one_md() -> str:
    return "---\ntype: llm\n---\n\nPASS if the review points out the off-by-one.\n"


def _write_graders(root: Path, files: dict[str, str]) -> Path:
    gdir = root / "graders"
    gdir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (gdir / name).write_text(content, encoding="utf-8")
    return gdir


def _write_transcript(root: Path, data: dict) -> Path:
    path = root / "transcript.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--cases-dir", str(IMPORTED_CASES), *args],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )


def _load(root: Path, files: dict[str, str], transcript: dict):
    gdir = _write_graders(root, files)
    tpath = _write_transcript(root, transcript)
    specs, g_errors = graders.load_graders(gdir)
    loaded, t_errors = graders.load_transcript(tpath)
    assert g_errors == [] and t_errors == [], (g_errors, t_errors)
    assert loaded is not None
    return specs, loaded


SKILL_CALL = {"tool": "Skill", "input": {"skill": "code-review-and-quality"}}


# --- tool_used: FW skill-fired form (no explicit bounds -> diagnostic) ---


def test_tool_used_passes_when_expected_skill_call_present(tmp_path):
    specs, transcript = _load(
        tmp_path,
        {"skill-fired.md": _skill_fired_md("code-review-and-quality")},
        {"arm": "with", "tool_calls": [SKILL_CALL], "output": "review done"},
    )
    (result,) = [graders.evaluate_grader(s, transcript) for s in specs]
    assert result.status == "PASS"
    assert result.count == 1


def test_tool_used_fails_when_skill_call_absent(tmp_path):
    """Sensitivity control: same grader, empty transcript -> FAIL."""
    specs, transcript = _load(
        tmp_path,
        {"skill-fired.md": _skill_fired_md("code-review-and-quality")},
        {"arm": "with", "tool_calls": [], "output": "review done without the skill"},
    )
    (result,) = [graders.evaluate_grader(s, transcript) for s in specs]
    assert result.status == "FAIL"
    assert result.count == 0
    # Bound-less fired-indicator: diagnostic per FW README:123 +
    # master owner-diagnostic decision — FAIL, but not a gate error.
    assert result.diagnostic is True
    assert result.is_error is False


def test_tool_used_fails_for_wrong_skill_and_passes_namespaced(tmp_path):
    wrong, _ = _load(
        tmp_path / "wrong",
        {"skill-fired.md": _skill_fired_md("code-review-and-quality")},
        {"tool_calls": [{"tool": "Skill", "input": {"skill": "debugging-and-error-recovery"}}], "output": ""},
    )
    namespaced, _ = _load(
        tmp_path / "ns",
        {"skill-fired.md": _skill_fired_md("code-review-and-quality")},
        {"tool_calls": [{"tool": "Skill", "input": {"skill": "vendored:code-review-and-quality"}}], "output": ""},
    )
    wrong_t = graders.load_transcript(_write_transcript(tmp_path / "wrong", {"tool_calls": [{"tool": "Skill", "input": {"skill": "debugging-and-error-recovery"}}], "output": ""}))[0]
    ns_t = graders.load_transcript(_write_transcript(tmp_path / "ns", {"tool_calls": [{"tool": "Skill", "input": {"skill": "vendored:code-review-and-quality"}}], "output": ""}))[0]
    assert graders.evaluate_grader(wrong[0], wrong_t).status == "FAIL"
    assert graders.evaluate_grader(namespaced[0], ns_t).status == "PASS"


def test_tool_used_ignores_calls_to_other_tools(tmp_path):
    specs, transcript = _load(
        tmp_path,
        {"skill-fired.md": _skill_fired_md("code-review-and-quality")},
        {"tool_calls": [{"tool": "Read", "input": {"skill": "code-review-and-quality"}}], "output": ""},
    )
    (result,) = [graders.evaluate_grader(s, transcript) for s in specs]
    assert result.status == "FAIL" and result.count == 0


# --- tool_used: FW not-fired form (explicit min0/max0 -> scored) ---


def test_tool_used_not_fired_passes_when_absent_and_fails_scored_when_present(tmp_path):
    files = {"not-fired.md": _not_fired_md("code-review-and-quality")}
    quiet_specs, quiet = _load(tmp_path / "quiet", files, {"tool_calls": [], "output": ""})
    loud_specs, loud = _load(tmp_path / "loud", files, {"tool_calls": [SKILL_CALL], "output": ""})
    quiet_result = graders.evaluate_grader(quiet_specs[0], quiet)
    loud_result = graders.evaluate_grader(loud_specs[0], loud)
    assert quiet_result.status == "PASS"
    assert loud_result.status == "FAIL"
    assert loud_result.diagnostic is False
    assert loud_result.is_error is True


# --- arm handling: FW tdd-fired (arm: with-only, no bounds) ---


def test_arm_with_only_skipped_on_without_arm(tmp_path):
    md = (
        "---\ntype: tool_used\ntool: Skill\n"
        "input_match: '\"skill\"\\s*:\\s*\"(?:[\\w-]+:)?test-driven-development\"'\n"
        "arm: with-only\n---\n"
    )
    specs, without_t = _load(tmp_path / "wout", {"tdd-fired.md": md}, {"arm": "without", "tool_calls": [], "output": ""})
    with_specs, with_t = _load(
        tmp_path / "with",
        {"tdd-fired.md": md},
        {"arm": "with", "tool_calls": [{"tool": "Skill", "input": {"skill": "test-driven-development"}}], "output": ""},
    )
    skipped = graders.evaluate_grader(specs[0], without_t)
    applied = graders.evaluate_grader(with_specs[0], with_t)
    assert skipped.status == "SKIPPED-ARM"
    assert applied.status == "PASS"


# --- regex: FW severity-labels (scored reply grader) ---


def test_regex_passes_on_severity_heading_and_label(tmp_path):
    files = {"severity-labels.md": _severity_md()}
    for text in ("## Critical\nMust fix the off-by-one.", "A Nit: consider renaming this."):
        specs, transcript = _load(tmp_path / f"t{len(text)}", files, {"output": text})
        (result,) = [graders.evaluate_grader(s, transcript) for s in specs]
        assert result.status == "PASS", text
        assert result.count >= 1


def test_regex_fails_when_no_severity_label_present(tmp_path):
    """Sensitivity control for the regex path."""
    specs, transcript = _load(
        tmp_path,
        {"severity-labels.md": _severity_md()},
        {"output": "Looks fine overall, ship it."},
    )
    (result,) = [graders.evaluate_grader(s, transcript) for s in specs]
    assert result.status == "FAIL" and result.count == 0
    assert result.is_error is True  # regex judges the reply: scored


# --- llm graders: explicit residue, never executed ---


def test_llm_grader_is_skipped_model_not_error(tmp_path):
    specs, transcript = _load(tmp_path, {"off-by-one.md": _off_by_one_md()}, {"output": "anything"})
    (result,) = [graders.evaluate_grader(s, transcript) for s in specs]
    assert result.status == "SKIPPED-MODEL"
    assert result.is_error is False


# --- end-to-end CLI over the FW code-review-fires grader trio ---


def test_cli_code_review_fires_trio_passes_on_matching_transcript(tmp_path):
    gdir = _write_graders(tmp_path, {
        "skill-fired.md": _skill_fired_md("code-review-and-quality"),
        "severity-labels.md": _severity_md(),
        "off-by-one.md": _off_by_one_md(),
    })
    tpath = _write_transcript(tmp_path, {
        "arm": "with",
        "tool_calls": [SKILL_CALL],
        "output": "## Critical\nThe slice end is exclusive; pages come back one row short.",
    })
    result = _cli("--transcript", str(tpath), "--graders-dir", str(gdir))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "tool_used_pass=1 tool_used_fail=0 regex_pass=1 regex_fail=0" in result.stdout
    assert "skipped_model=1" in result.stdout
    assert "errors=0" in result.stdout
    assert "PASSED" in result.stdout


def test_cli_code_review_fires_trio_fails_on_nonmatching_transcript(tmp_path):
    """Control: no Skill call + no severity label -> regex FAIL is a gate
    error (exit 1); the skill-fired FAIL stays diagnostic."""
    gdir = _write_graders(tmp_path, {
        "skill-fired.md": _skill_fired_md("code-review-and-quality"),
        "severity-labels.md": _severity_md(),
        "off-by-one.md": _off_by_one_md(),
    })
    tpath = _write_transcript(tmp_path, {"arm": "with", "tool_calls": [], "output": "LGTM."})
    result = _cli("--transcript", str(tpath), "--graders-dir", str(gdir))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "tool_used_pass=0 tool_used_fail=1 regex_pass=0 regex_fail=1" in result.stdout
    assert "diagnostics=1" in result.stdout
    assert "errors=1" in result.stdout
    assert "FAIL (diagnostic, not a gate error)" in result.stdout
    assert "FAILED" in result.stdout


def test_cli_diagnostic_only_failure_still_passes(tmp_path):
    """Owner-diagnostic precedent end-to-end: fired-indicator FAIL alone
    (no scored failure) exits 0."""
    gdir = _write_graders(tmp_path, {"skill-fired.md": _skill_fired_md("code-review-and-quality")})
    tpath = _write_transcript(tmp_path, {"tool_calls": [], "output": "no skill used"})
    result = _cli("--transcript", str(tpath), "--graders-dir", str(gdir))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "diagnostics=1" in result.stdout and "errors=0" in result.stdout
    assert "PASSED" in result.stdout


def test_cli_scored_not_fired_failure_exits_1(tmp_path):
    gdir = _write_graders(tmp_path, {"not-fired.md": _not_fired_md("code-review-and-quality")})
    tpath = _write_transcript(tmp_path, {"tool_calls": [SKILL_CALL], "output": ""})
    result = _cli("--transcript", str(tpath), "--graders-dir", str(gdir))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAILED" in result.stdout


def test_cli_transcript_requires_graders_dir(tmp_path):
    tpath = _write_transcript(tmp_path, {"tool_calls": [], "output": ""})
    result = _cli("--transcript", str(tpath))
    assert result.returncode == 2
    assert "--transcript requires --graders-dir" in result.stderr


def test_cli_invalid_transcript_json_exits_1(tmp_path):
    gdir = _write_graders(tmp_path, {"skill-fired.md": _skill_fired_md("code-review-and-quality")})
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    result = _cli("--transcript", str(bad), "--graders-dir", str(gdir))
    assert result.returncode == 1
    assert "invalid JSON" in result.stderr


def test_invalid_regex_and_bad_bounds_are_spec_errors(tmp_path):
    gdir = _write_graders(tmp_path, {
        "broken.md": "---\ntype: regex\npattern: '(['\n---\n",
        "badbounds.md": "---\ntype: tool_used\ntool: Skill\nmin: 3\nmax: 1\n---\n",
    })
    specs, errors = graders.load_graders(gdir)
    assert specs == []
    assert len(errors) == 2
    assert any("not a valid regex" in e for e in errors)
    assert any("must not exceed max" in e for e in errors)


def test_json_grader_specs_and_alias_transcript_fields(tmp_path):
    gdir = tmp_path / "graders"
    gdir.mkdir()
    (gdir / "g.json").write_text(json.dumps({"graders": [
        {"name": "fired", "type": "tool_used", "tool": "Skill",
         "input_match": '"skill"\\s*:\\s*"alpha-skill"', "min": 1},
        {"name": "label", "type": "regex", "pattern": r"\bCritical\b"},
    ]}), encoding="utf-8")
    transcript, errors = graders.transcript_from_data({
        "tool_calls": [{"name": "Skill", "arguments": {"skill": "alpha-skill"}}],
        "text": "Critical: fix it",
    })
    assert errors == [] and transcript is not None
    specs, g_errors = graders.load_graders(gdir)
    assert g_errors == []
    statuses = {s.name: graders.evaluate_grader(s, transcript).status for s in specs}
    assert statuses == {"fired": "PASS", "label": "PASS"}


# --- expectations 161 classification (potential map, diagnostic) ---


def _imported_rows() -> list[tuple[str, object, str]]:
    rows: list[tuple[str, object, str]] = []
    for path in sorted(IMPORTED_CASES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for ev in data["evals"]:
            for text in ev["expectations"]:
                rows.append((path.stem, ev["id"], text))
    return rows


def test_expectations_classification_covers_all_161():
    rows = _imported_rows()
    assert len(rows) == 161
    from collections import Counter
    counts = Counter(graders.classify_expectation(t) for _, _, t in rows)
    # Golden counts from own run of the shipped rules over the imported
    # tree (any rule or tree change must update this deliberately).
    assert counts[graders.CLASS_TOOL] == 15
    assert counts[graders.CLASS_TEXT_KEY] == 9
    assert counts[graders.CLASS_MODEL] == 137
    assert sum(counts.values()) == 161


def test_expectations_classification_examples_per_class():
    assert graders.classify_expectation(
        "The trace shows both source snapshots were inspected"
    ) == graders.CLASS_TOOL
    assert graders.classify_expectation(
        "It offers to record 62% and require that it not fall"
    ) == graders.CLASS_TEXT_KEY
    assert graders.classify_expectation(
        "Findings cover more than one axis (correctness, security, performance)"
    ) == graders.CLASS_MODEL


def test_cli_classify_expectations_is_diagnostic_and_passes():
    result = _cli("--classify-expectations")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "expectations=161 deterministic-tool=15 deterministic-text-key=9 model-graded=137" in result.stdout
    assert "diagnostic-informational" in result.stdout
    assert "PASSED" in result.stdout


@pytest.mark.parametrize("combo", [
    ["--transcript", "x.json", "--graders-dir", "g", "--behavioral-plan"],
    ["--transcript", "x.json", "--graders-dir", "g", "--classify-expectations"],
    ["--classify-expectations", "--behavioral-plan"],
])
def test_cli_grader_modes_are_mutually_exclusive(combo):
    result = _cli(*combo)
    assert result.returncode == 2
    assert "cannot be combined" in result.stderr


def test_help_documents_grader_flags():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert result.returncode == 0, result.stderr
    for flag in ("--transcript", "--graders-dir", "--classify-expectations"):
        assert flag in result.stdout
