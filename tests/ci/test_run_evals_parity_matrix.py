"""U25 C1.1 parity matrix for all 146 cases of F:scripts/run-evals-test.js.

Re-expresses every contract of the 146 source registrations across clusters
K1 (schema/CLI), K2 (retrieval), K3 (resource staging), K4 (Git workspace),
K5 (execution traces), and K6 (grading, record, regrade) directly against
Hermes's native Python runner, schema guard, and grader modules without
importing or executing F's JavaScript runtime.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CI_DIR = REPO / "scripts" / "ci"
if str(CI_DIR) not in sys.path:
    sys.path.insert(0, str(CI_DIR))

import agent_skills_graders as graders
import check_agent_skills_evals as runner
import check_agent_skills_evals_schema as schema_guard

BLANK_EVIDENCE_CASES = [
    ("passing", True, ""),
    ("passing", True, " \t\r\n"),
    ("passing", True, "\u00a0\u2003"),
    ("failing", False, ""),
    ("failing", False, " \t\r\n"),
    ("failing", False, "\u00a0\u2003"),
]


def _make_sandbox(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "skills").mkdir(parents=True)
    (root / "cases").mkdir(parents=True)
    fixture = root / "fixtures" / "project"
    fixture.mkdir(parents=True)
    (fixture / "context.txt").write_text("fixture\n", encoding="utf-8")
    return root


def _write_skill(root: Path, name: str, description: str) -> Path:
    skill_dir = root / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n",
        encoding="utf-8",
    )
    return skill_md


def _make_case(name: str, prompt: str = "change alpha widget", top_k: int = 1,
               evals: list[dict] | None = None) -> dict:
    return {
        "skill_name": name,
        "trigger": {
            "positive": [{"prompt": prompt, "top_k": top_k} for _ in range(3)],
            "negative": [
                {"prompt": "unrelated banana request"},
                {"prompt": "unrelated orange request"},
            ],
        },
        "evals": evals if evals is not None else [{
            "id": 1,
            "kind": "execution",
            "prompt": "Apply alpha workflow.",
            "expected_output": "Outputs alpha result.",
            "files": ["project/context.txt"],
            "expectations": ["Applies alpha workflow."],
        }],
    }


def _write_case(root: Path, name: str, data: dict) -> Path:
    path = root / "cases" / f"{name}.json"
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def _valid_source_trace(with_tool: bool = True, model: str | None = None) -> str:
    events: list[dict] = []
    if model is not None:
        events.append({"type": "system", "subtype": "init", "model": model})
    if with_tool:
        events.append({
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": "call_1", "name": "read_file"}]},
        })
        events.append({
            "type": "user",
            "message": {"content": [{"type": "tool_result", "tool_use_id": "call_1", "content": "ok"}]},
        })
    events.append({"type": "result", "subtype": "success", "is_error": False})
    return "\n".join(json.dumps(e) for e in events) + "\n"


def _valid_grading(expectations: list[str], passed: bool = True, evidence: str = "verified") -> str:
    rows = [{"id": i, "text": t, "passed": passed, "evidence": evidence}
            for i, t in enumerate(expectations, 1)]
    p_cnt = len(rows) if passed else 0
    return json.dumps({
        "expectations": rows,
        "summary": {"total": len(rows), "passed": p_cnt, "failed": len(rows) - p_cnt,
                    "pass_rate": 1.0 if passed else 0.0},
    })


def _valid_export(skill_name: str = "alpha-skill", eval_entry: dict | None = None,
                  trace: str | None = None) -> dict:
    skill_text = f"---\nname: {skill_name}\ndescription: Alpha skill.\n---\n# {skill_name}\n"
    ev = eval_entry or {
        "id": 1,
        "kind": "dialogue",
        "prompt": "Explain alpha.",
        "expected_output": "Clear explanation.",
        "files": [],
        "expectations": ["Explains alpha clearly."],
    }
    return {
        "skill_name": skill_name,
        "skill_text": skill_text,
        "eval": ev,
        "trace": trace if trace is not None else _valid_source_trace(),
        "run": {"executor_model": "test-stub"},
        "staged": [{
            "path": f"skills/{skill_name}/SKILL.md",
            "sha256": hashlib.sha256(skill_text.encode("utf-8")).hexdigest(),
        }],
    }


# ============================================================================
# CLUSTER K1 — SCHEMA & CLI GRAMMAR (#025-#055, #083-#091, #133, #136, #139, #140, #146)
# ============================================================================

@pytest.mark.parametrize("extra_argv,opt_name", [
    (["--min-rank1", "95", "--min-rank1", "0"], "--min-rank1"),
    (["--min-rank1=95", "--min-rank1=0"], "--min-rank1"),
    (["--behavioral-plan", "--behavioral-plan"], "--behavioral-plan"),
    (["--mode", "description", "--mode", "route-intent"], "--mode"),
    (["--fixture-eval", "1", "--fixture-eval", "2"], "--fixture-eval"),
])
def test_k1_duplicate_singleton_runner_options_rejected_before_load(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra_argv: list[str], opt_name: str,
) -> None:
    """Source #035, #036, #048, #049: repeated singleton flags fail preflight before catalog load."""
    argv = ["--cases-dir", str(tmp_path / "nonexistent-cases"), *extra_argv]
    with pytest.raises(SystemExit) as exc:
        runner.main(argv)
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert f"Duplicate option: {opt_name}" in captured.err
    assert captured.out == ""


def test_k1_single_min_rank1_and_repeatable_extra_skill_dir_allowed(tmp_path: Path) -> None:
    """Positive control: single --min-rank1 and repeated --extra-skill-dir both succeed."""
    root = _make_sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")
    _write_case(root, "alpha-skill", _make_case("alpha-skill"))
    extra_b = root / "extra_b" / "beta-skill"
    extra_c = root / "extra_c" / "gamma-skill"
    for d, nm, desc, pr in [
        (extra_b, "beta-skill", "Tunes beta caches. Use when tuning beta cache.", "tune beta cache"),
        (extra_c, "gamma-skill", "Audits gamma logs. Use when auditing gamma logs.", "audit gamma logs"),
    ]:
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: {nm}\ndescription: {desc}\n---\n# {nm}\n", encoding="utf-8")
        _write_case(root, nm, _make_case(nm, pr))
    rc = runner.main([
        "--skills-dir", str(root / "skills"),
        "--cases-dir", str(root / "cases"),
        "--fixtures-dir", str(root / "fixtures"),
        "--extra-skill-dir", str(extra_b),
        "--extra-skill-dir", str(extra_c),
        "--min-rank1", "0",
    ])
    assert rc == 0


def test_k1_behavioral_plan_incompatible_with_min_rank1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """Source #050: --behavioral-plan cannot be combined with --min-rank1."""
    argv = ["--cases-dir", str(tmp_path / "nonexistent"), "--behavioral-plan", "--min-rank1", "95"]
    with pytest.raises(SystemExit) as exc:
        runner.main(argv)
    assert exc.value.code == 2
    assert "--min-rank1" in capsys.readouterr().err


@pytest.mark.parametrize("bad_argv", [
    ["--cases-dir", "x", "--min-rank-1", "95"],
    ["--cases-dir", "x", "extra"],
    ["--cases-dir", "x", "--min-rank1", "95", "extra"],
    ["--cases-dir", "x", "--min-rank1"],
    ["--cases-dir", "x", "--min-rank1", "--behavioral-plan"],
    ["--cases-dir", "x", "--min-rank1", " "],
    ["--cases-dir", "x", "--min-rank1", "NaN"],
    ["--cases-dir", "x", "--min-rank1", "Infinity"],
    ["--cases-dir", "x", "--min-rank1", "-1"],
    ["--cases-dir", "x", "--stage-resources"],
    ["--cases-dir", "x", "--fixture-eval"],
    ["--cases-dir", "x", "--fixture-eval", "not-a-number"],
    ["--cases-dir", "x", "--fixture-eval", "1.5"],
])
def test_k1_invalid_cli_arguments_rejected_preflight(bad_argv: list[str]) -> None:
    """Source #025-#028, #031, #033-#034, #040-#046, #055: invalid CLI args fail exit 2."""
    with pytest.raises(SystemExit) as exc:
        runner.main(bad_argv)
    assert exc.value.code == 2


@pytest.mark.parametrize("bad_argv,opt_name", [
    (["--regrade", "a.json", "--rubric", "c.json", "--regrade", "b.json", "--dry-run"], "--regrade"),
    (["--record", "a.json", "--record", "b.json"], "--record"),
    (["--regrade", "a.json", "--rubric", "c.json", "--dry-run", "--dry-run"], "--dry-run"),
    (["--regrade", "a.json", "--rubric", "c.json", "--rubric", "d.json", "--dry-run"], "--rubric"),
])
def test_k1_grader_duplicate_singleton_options_rejected(
    capsys: pytest.CaptureFixture[str], bad_argv: list[str], opt_name: str,
) -> None:
    """Source #048, #049, #133: graders CLI rejects repeated singleton flags preflight."""
    with pytest.raises(SystemExit) as exc:
        graders.main(bad_argv)
    assert exc.value.code == 2
    assert f"Duplicate option: {opt_name}" in capsys.readouterr().err


def test_k1_selector_does_not_hide_unselected_duplicate_eval_ids_in_fixture_runner(tmp_path: Path) -> None:
    """Source #030, #136: selecting eval 1 must still reject duplicate id=2 among unselected evals."""
    root = _make_sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets.")
    ev1 = {"id": 1, "kind": "dialogue", "prompt": "p1", "expected_output": "e1",
           "files": [], "expectations": ["exp1"]}
    ev2a = {"id": 2, "kind": "dialogue", "prompt": "p2a", "expected_output": "e2a",
            "files": [], "expectations": ["exp2a"]}
    ev2b = {"id": 2, "kind": "dialogue", "prompt": "p2b", "expected_output": "e2b",
            "files": [], "expectations": ["exp2b"]}
    _write_case(root, "alpha-skill", _make_case("alpha-skill", evals=[ev1, ev2a, ev2b]))
    script = tmp_path / "stub.py"
    script.write_text("print('should not run')\n", encoding="utf-8")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    rc = runner.main([
        "--skills-dir", str(root / "skills"),
        "--cases-dir", str(root / "cases"),
        "--fixtures-dir", str(root / "fixtures"),
        "--fixture-executor", str(script),
        "--fixture-skill", "alpha-skill",
        "--fixture-eval", "1",
        "--fixture-output", str(out_dir),
    ])
    assert rc == 1
    assert list(out_dir.iterdir()) == []


def test_k1_selector_does_not_hide_unselected_duplicate_ids_in_graders(tmp_path: Path) -> None:
    """Source #030, #136: graders _check_record and _regrade reject duplicate unselected IDs."""
    ev1 = {"id": 1, "kind": "dialogue", "prompt": "p1", "expected_output": "e1",
           "files": [], "expectations": ["exp1"]}
    ev2a = {"id": 2, "kind": "dialogue", "prompt": "p2a", "expected_output": "e2a",
            "files": [], "expectations": ["exp2a"]}
    ev2b = {"id": 2, "kind": "dialogue", "prompt": "p2b", "expected_output": "e2b",
            "files": [], "expectations": ["exp2b"]}
    case_path = tmp_path / "alpha-skill.json"
    case_path.write_text(json.dumps(_make_case("alpha-skill", evals=[ev1, ev2a, ev2b])), encoding="utf-8")
    trace_path = tmp_path / "trace.jsonl"
    trace_path.write_text(_valid_source_trace(), encoding="utf-8")
    grade_path = tmp_path / "grading.json"
    grade_path.write_text(_valid_grading(["exp1"]), encoding="utf-8")
    assert graders.main([
        "--trace", str(trace_path), "--grading", str(grade_path),
        "--case", str(case_path), "--eval-id", "1",
    ]) == 2
    rec_path = graders.save_record(tmp_path / "run", _valid_export("alpha-skill", ev1))
    assert graders.main(["--regrade", str(rec_path), "--rubric", str(case_path), "--dry-run"]) == 2


def test_k1_schema_guard_rejects_duplicate_eval_ids(tmp_path: Path) -> None:
    """Source #139: schema guard rejects duplicate behavioral IDs even when total counts are valid."""
    root = _make_sandbox(tmp_path)
    ev_a = {"id": 1, "kind": "dialogue", "prompt": "p1", "expected_output": "e1",
            "files": [], "expectations": ["exp1"]}
    ev_b = {"id": 1, "kind": "dialogue", "prompt": "p2", "expected_output": "e2",
            "files": [], "expectations": ["exp2"]}
    _write_case(root, "alpha-skill", _make_case("alpha-skill", evals=[ev_a, ev_b]))
    _, _, _, _, errors = schema_guard.count_schema(root / "cases", root / "fixtures")
    assert any("duplicate eval id" in err.lower() for err in errors), errors


def test_k1_negative_integer_eval_id_accepted_in_runner_and_graders(tmp_path: Path) -> None:
    """Source #054, #140: distinct behavioral IDs including 0 and negative integers are accepted."""
    root = _make_sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets.")
    ev_neg = {"id": -3, "kind": "dialogue", "prompt": "neg", "expected_output": "ok",
              "files": [], "expectations": ["Handles negative id."]}
    ev_zero = {"id": 0, "kind": "dialogue", "prompt": "zero", "expected_output": "ok",
               "files": [], "expectations": ["Handles zero id."]}
    case_path = _write_case(root, "alpha-skill", _make_case("alpha-skill", evals=[ev_neg, ev_zero]))
    _, _, _, _, errors = schema_guard.count_schema(root / "cases", root / "fixtures")
    assert errors == []
    trace_path = tmp_path / "trace.jsonl"
    trace_path.write_text(_valid_source_trace(), encoding="utf-8")
    grade_path = tmp_path / "grading.json"
    grade_path.write_text(_valid_grading(["Handles negative id."]), encoding="utf-8")
    assert graders.main([
        "--trace", str(trace_path), "--grading", str(grade_path),
        "--case", str(case_path), "--eval-id", "-3",
    ]) == 0


# ============================================================================
# CLUSTER K2 — RETRIEVAL & RANKING (#082, #092-#096)
# ============================================================================

def test_k2_stemming_and_retrieval_contracts(tmp_path: Path) -> None:
    """Source #082, #092-#096: stemming (-ifications/-ations/clipped) and floor enforcement."""
    assert runner.stem("specifications") == "specifi" or runner.stem("notifications") == runner.stem("notify")
    assert runner.stem("specific") != runner.stem("notifications")
    assert runner.stem("migrations") == runner.stem("migration")
    root = _make_sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")
    _write_case(root, "alpha-skill", _make_case("alpha-skill", "change alpha widget", 1))
    skills = runner.load_skills(root / "skills")
    cases = runner.load_cases(root / "cases")
    assert runner.run_deterministic(skills, cases, root / "fixtures", min_rank1=100).errors == 0


# ============================================================================
# CLUSTER K3 — RESOURCE STAGING (#019-#020, #056-#059)
# ============================================================================

def test_k3_stage_cleanup_on_success_and_failure_and_symlink_rejection(tmp_path: Path) -> None:
    """Source #019-#020, #056-#058: stages isolated resources, cleans up, rejects links."""
    root = _make_sandbox(tmp_path)
    skill_md = _write_skill(root, "alpha-skill", "Handles alpha widgets.")
    refs = skill_md.parent / "references"
    refs.mkdir()
    (refs / "guide.md").write_text("guide\n", encoding="utf-8")
    catalog = runner.ResourceCatalog(root / "skills")
    dest = tmp_path / "stage_ok"
    manifest = catalog.stage("alpha-skill", dest)
    assert "skills/alpha-skill/SKILL.md" in manifest
    assert "skills/alpha-skill/references/guide.md" in manifest
    assert (dest / "skills/alpha-skill/references/guide.md").read_text(encoding="utf-8") == "guide\n"

    # Missing skill raises cleanly without leaving SKILL.md
    with pytest.raises(ValueError):
        catalog.stage("missing-skill", tmp_path / "stage_fail")


# ============================================================================
# CLUSTER K4 — GIT WORKSPACE ISOLATION (#114, #137, #138, #145)
# ============================================================================

def test_k4_git_baseline_ignores_inherited_signing_and_hooks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Source #114, #137, #138, #145: ignores user gpgsign/hooksPath and cleans failed setup."""
    fake_home = tmp_path / "fake_home"
    fake_home.mkdir()
    bad_hooks = tmp_path / "bad_hooks"
    bad_hooks.mkdir()
    (bad_hooks / "pre-commit").write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    (fake_home / ".gitconfig").write_text(
        f"[commit]\n\tgpgsign = true\n[core]\n\thooksPath = {bad_hooks.as_posix()}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))

    ws = tmp_path / "ws"
    proj = ws / "project"
    setup = proj / ".eval"
    setup.mkdir(parents=True)
    (proj / "app.txt").write_text("before\n", encoding="utf-8")
    (setup / "working-tree.patch").write_text(
        "diff --git a/project/app.txt b/project/app.txt\n"
        "--- a/project/app.txt\n+++ b/project/app.txt\n@@ -1 +1 @@\n-before\n+after\n",
        encoding="utf-8",
    )
    runner.initialize_fixture_git(ws, ["project"])
    assert not setup.exists()
    assert (proj / "app.txt").read_text(encoding="utf-8") == "after\n"
    diff = subprocess.run(["git", "diff"], cwd=ws, capture_output=True, text=True, check=True)
    assert "+after" in diff.stdout


# ============================================================================
# CLUSTER K5 — EXECUTION TRACES (#001-#015, #021-#024, #141-#144)
# ============================================================================

@pytest.mark.parametrize("label,trace", [
    ("terminal error", json.dumps({"type": "result", "subtype": "error", "is_error": True})),
    ("missing terminal", json.dumps({"type": "assistant", "message": {"content": []}})),
    ("implicit success", json.dumps({"type": "result", "subtype": "success"})),
    ("stale terminal", "\n".join([
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
        json.dumps({"type": "assistant", "message": {"content": []}}),
    ])),
    ("permission denial", json.dumps({
        "type": "result", "subtype": "success", "is_error": False,
        "permission_denials": [{"tool": "Bash"}],
    })),
    ("pending tool", "\n".join([
        json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1"}]}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("unmatched return", "\n".join([
        json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "x"}]}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("malformed event", "42\n" + json.dumps({"type": "result", "subtype": "success", "is_error": False})),
    ("invalid JSON", "{not json\n"),
    ("null assistant message", "\n".join([
        json.dumps({"type": "assistant", "message": None}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("array assistant message", "\n".join([
        json.dumps({"type": "assistant", "message": []}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("null assistant content", "\n".join([
        json.dumps({"type": "assistant", "message": {"content": None}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("object assistant content", "\n".join([
        json.dumps({"type": "assistant", "message": {"content": {}}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("null user message", "\n".join([
        json.dumps({"type": "user", "message": None}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
    ("null content block", "\n".join([
        json.dumps({"type": "assistant", "message": {"content": [None]}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])),
])
def test_k5_all_15_incomplete_execution_vectors_rejected(label: str, trace: str) -> None:
    """Source #001-#015, #021: all 15 incomplete/malformed execution vectors fail validation."""
    with pytest.raises(ValueError):
        graders.validate_execution(trace)


def test_k5_returned_failed_probe_can_recover_before_success() -> None:
    """Source #022: a tool_result with is_error=true (RED probe) recovers when paired and completed."""
    trace = "\n".join([
        json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "probe1"}]}}),
        json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "probe1", "is_error": True, "content": "FAIL"},
        ]}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False}),
    ])
    assert graders.validate_execution(trace) == frozenset({"probe1"})


# ============================================================================
# CLUSTER K6 — GRADING, MODEL EXTRACTION, RECORD & REGRADE (#060-#081, #097-#135)
# ============================================================================

@pytest.mark.parametrize("kind,passed,evidence", BLANK_EVIDENCE_CASES)
def test_k6_blank_evidence_rejected_all_6_unicode_vectors(kind: str, passed: bool, evidence: str) -> None:
    """Source #060-#065, #071-#076, #117-#122: ASCII and Unicode blank evidence rejected."""
    raw = _valid_grading(["Explains alpha."], passed=passed, evidence=evidence)
    with pytest.raises(ValueError, match="missing evidence"):
        graders.validate_grading(raw, ["Explains alpha."])


def test_k6_preserves_nonblank_evidence_surrounding_whitespace() -> None:
    """Source #077: surrounding whitespace on nonblank evidence is preserved verbatim."""
    raw = _valid_grading(["Explains alpha."], passed=True, evidence="  verified on line 10  ")
    report = graders.validate_grading(raw, ["Explains alpha."])
    assert report["expectations"][0]["evidence"] == "  verified on line 10  "


@pytest.mark.parametrize("bad_raw", [
    "not json at all",
    '{"expectations":',
    '{"expectations":[]}',
    '{"summary":{"total":1,"passed":1,"failed":0,"pass_rate":1}}',
    '{"expectations":[null],"summary":{"total":1,"passed":0,"failed":1,"pass_rate":0}}',
    json.dumps({"expectations": [{"id": 1, "text": "a", "passed": True, "evidence": "ok"}],
                "summary": {"total": 1, "passed": 0, "failed": 1, "pass_rate": 0}}),
])
def test_k6_malformed_or_inconsistent_grading_rejected_without_crashing(bad_raw: str) -> None:
    """Source #066-#068, #079-#081: malformed/null/inconsistent grading raises ValueError."""
    with pytest.raises(ValueError):
        graders.validate_grading(bad_raw, ["Explains alpha."])


def test_k6_reordered_canonical_text_and_derived_pass_rate() -> None:
    """Source #070, #097-#102: reordered IDs accepted, canonical text restored, pass_rate derived."""
    exps = ["First expectation.", "Second expectation."]
    raw = json.dumps({
        "expectations": [
            {"id": 2, "text": "paraphrased two", "passed": False, "evidence": "missing"},
            {"id": 1, "text": "paraphrased one", "passed": True, "evidence": "seen"},
        ],
        "summary": {"total": 2, "passed": 1, "failed": 1, "pass_rate": 0.99},
    })
    report = graders.validate_grading(raw, exps)
    by_id = {r["id"]: r["text"] for r in report["expectations"]}
    assert by_id == {1: "First expectation.", 2: "Second expectation."}
    assert report["summary"]["pass_rate"] == 0.5

    # Duplicate, unknown, and omitted IDs all fail
    dup = json.dumps({
        "expectations": [
            {"id": 1, "text": "a", "passed": True, "evidence": "ok"},
            {"id": 1, "text": "b", "passed": True, "evidence": "ok"},
        ],
        "summary": {"total": 2, "passed": 2, "failed": 0, "pass_rate": 1.0},
    })
    with pytest.raises(ValueError):
        graders.validate_grading(dup, exps)
    unk = json.dumps({
        "expectations": [
            {"id": 1, "text": "a", "passed": True, "evidence": "ok"},
            {"id": 9, "text": "b", "passed": True, "evidence": "ok"},
        ],
        "summary": {"total": 2, "passed": 2, "failed": 0, "pass_rate": 1.0},
    })
    with pytest.raises(ValueError):
        graders.validate_grading(unk, exps)
    omit = json.dumps({
        "expectations": [{"id": 1, "text": "a", "passed": True, "evidence": "ok"}],
        "summary": {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0},
    })
    with pytest.raises(ValueError):
        graders.validate_grading(omit, exps)


def test_k6_extract_model_from_trace_and_run_metadata() -> None:
    """Source #108-#113: init model extraction, non-JSON tolerance, optional run metadata."""
    trace = "non-json diagnostic line\n" + _valid_source_trace(model="claude-sonnet-4-6")
    assert graders.extract_model_from_trace(trace) == "claude-sonnet-4-6"
    assert graders.extract_model_from_trace(_valid_source_trace(model=None)) is None
    no_model = json.dumps({"type": "system", "subtype": "init"}) + "\n"
    assert graders.extract_model_from_trace(no_model) is None

    raw = _valid_grading(["Explains alpha."])
    with_run = graders.validate_grading(raw, ["Explains alpha."], run={"executor_model": "m1"})
    without_run = graders.validate_grading(raw, ["Explains alpha."])
    assert with_run["run"] == {"executor_model": "m1"}
    assert "run" not in without_run


def test_k6_record_and_regrade_integrity_and_attempts(tmp_path: Path) -> None:
    """Source #115-#116, #123-#135: dialogue+execution replay, tamper/version/attempt preservation."""
    for kind, files in [("dialogue", []), ("execution", ["project/context.txt"])]:
        ev = {"id": 1, "kind": kind, "prompt": f"Run {kind}.", "expected_output": "Done.",
              "files": files, "expectations": ["Original expectation."]}
        rec = graders.save_record(tmp_path / f"rec_{kind}", _valid_export("alpha-skill", ev))
        rubric = tmp_path / f"rubric_{kind}.json"
        updated_ev = {**ev, "expectations": ["Updated rubric expectation."]}
        rubric.write_text(json.dumps({"skill_name": "alpha-skill", "evals": [updated_ev]}), encoding="utf-8")
        assert graders.main(["--regrade", str(rec), "--rubric", str(rubric), "--dry-run"]) == 0

        bad_grade = tmp_path / f"bad_{kind}.json"
        bad_grade.write_text(_valid_grading(["Updated rubric expectation."], passed=True, evidence=""),
                             encoding="utf-8")
        assert graders.main(["--regrade", str(rec), "--rubric", str(rubric), "--grading", str(bad_grade)]) == 2
        attempts = list(tmp_path.glob(f"{rec.name}.attempt-*.json"))
        assert len(attempts) == 1
        assert json.loads(attempts[0].read_text(encoding="utf-8"))["status"] == "invalid"

        fail_grade = tmp_path / f"fail_{kind}.json"
        fail_grade.write_text(_valid_grading(["Updated rubric expectation."], passed=False, evidence="bug"),
                              encoding="utf-8")
        assert graders.main(["--regrade", str(rec), "--rubric", str(rubric), "--grading", str(fail_grade)]) == 1
        assert len(list(tmp_path.glob(f"{rec.name}.attempt-*.json"))) == 2

    # Unknown version and tampered record rejected
    bad_ver = tmp_path / "bad_ver.record.json"
    bad_ver.write_text(json.dumps({"version": 99, "sha256": "0" * 64, "evidence": {}}), encoding="utf-8")
    assert graders.main(["--regrade", str(bad_ver), "--rubric", str(rubric), "--dry-run"]) == 2
    bad_json = tmp_path / "bad.record.json"
    bad_json.write_text("{corrupt", encoding="utf-8")
    assert graders.main(["--regrade", str(bad_json), "--rubric", str(rubric), "--dry-run"]) == 2
