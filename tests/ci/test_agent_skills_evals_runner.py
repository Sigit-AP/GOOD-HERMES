"""DP-D1: Tier-2 runner `scripts/ci/check_agent_skills_evals.py`.

Vectors are named adaptations of `agent-skills-main/scripts/run-evals-test.js`
(JsTest), picked before implementation (plan step-0):

- JsTest "names a positive prompt that passes top_k but does not rank first" (:599-618)
- JsTest "fails when a skill has no eval case file" (:620-628)
- JsTest "fails when an eval case is below the required minimums" (:630-646)
- JsTest "fails when a behavioral eval references a missing fixture" (:648-660)
- JsTest "requires fixtures for execution evals" (:662-674)
- JsTest "allows dialogue evals without fixtures" (:676-686)
- JsTest "rejects provisional execution evals" (:688-699)
- JsTest "allows dialogue evals with a legacy provisional marker" (:701-711)
- JsTest "rejects unknown behavioral eval kinds" (:713-724)
- JsTest "enforces the configured rank-1 floor" (:740-763)
- JsTest "rejects an invalid rank-1 floor" (:765-772)
- JsTest "routes clipped prompt forms to their long-form skill" (:774-799)
- JsTest "folds -ifications to their -ify verb" (:801-821)
- JsTest "strips -ations as well as -ation" (:823-844)
- JsTest deterministic part of "rejects duplicate behavioral IDs" (:1555-1569)
- JsTest "accepts distinct behavioral IDs including zero" (:1571-1581)
- JsTest "loads quoted YAML skill identities" (:1656-1668)

JS helpers `makeSandbox`/`writeSkill`/`completeCase` (JsTest:21-70) are
mirrored on a tmp root; the Python runner takes the three directories as
arguments instead of inheriting them from its own location.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import hermes_yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci" / "check_agent_skills_evals.py"
SCHEMA_SCRIPT = REPO / "scripts" / "ci" / "check_agent_skills_evals_schema.py"
IMPORTED_CASES = REPO / "evals" / "agent-skills" / "cases"
IMPORTED_FIXTURES = REPO / "evals" / "agent-skills" / "fixtures"
sys.path.insert(0, str(SCRIPT.parent))

import check_agent_skills_evals as runner


def _write_skill(root: Path, name: str, description: str) -> None:
    skill_dir = root / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n",
        encoding="utf-8",
    )


def _behavioral_eval(files=("project/context.txt",)) -> dict:
    return {
        "id": 1,
        "prompt": "Inspect the attached project and complete the requested work.",
        "expected_output": "A verified result grounded in the attached project",
        "files": list(files),
        "expectations": ["The attached project is inspected before reporting a result"],
    }


def _complete_case(skill_name: str, positive_prompt: str, top_k: int = 1, files=("project/context.txt",)) -> dict:
    return {
        "skill_name": skill_name,
        "trigger": {
            "positive": [{"prompt": positive_prompt, "top_k": top_k} for _ in range(3)],
            "negative": [
                {"prompt": "unrelated banana request"},
                {"prompt": "unrelated orange request"},
            ],
        },
        "evals": [_behavioral_eval(files)],
    }


def _sandbox(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "skills").mkdir(parents=True)
    (root / "cases").mkdir(parents=True)
    fixture = root / "fixtures" / "project"
    fixture.mkdir(parents=True)
    (fixture / "context.txt").write_text("fixture\n", encoding="utf-8")
    return root


def _write_case(root: Path, name: str, value) -> None:
    path = root / "cases" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--skills-dir", str(root / "skills"),
            "--cases-dir", str(root / "cases"),
            "--fixtures-dir", str(root / "fixtures"),
            *args,
        ],
        cwd=root,
        capture_output=True, check=False,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def _alpha_only(root: Path, case: dict | None = None) -> dict:
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")
    case = case if case is not None else _complete_case("alpha-skill", "change alpha widget")
    _write_case(root, "alpha-skill", case)
    return case


def test_positive_inside_topk_but_not_first_is_named(tmp_path):
    """JsTest:599 — passes top 3, counts against the rank-1 rate (3/6 = 50%)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")
    _write_skill(root, "beta-skill", "Tunes widget caches. Use when tuning the widget cache for alpha.")
    _write_case(root, "alpha-skill", _complete_case("alpha-skill", "tune the alpha widget cache", 3))
    _write_case(root, "beta-skill", _complete_case("beta-skill", "tune the widget cache", 1))

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "alpha-skill: positive prompt ranked #2, inside top 3 but not first" in result.stdout
    assert re.search(r"#1: beta-skill \(\d\.\d{3}\) vs \d\.\d{3}", result.stdout)
    assert "rank-1 rate: 50% (3/6" in result.stdout


def test_negative_prompt_ranking_skill_first_fails(tmp_path):
    """Plan gate / JS run-evals.js:385-390 — a negative must not rank its skill #1."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["trigger"]["negative"][0] = {"prompt": "change alpha widget"}
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "alpha-skill: ranked #1 for a negative prompt" in result.stdout
    assert '"change alpha widget"' in result.stdout


def test_negative_owner_must_outrank_its_skill(tmp_path):
    """JS run-evals.js:391-404 — declared owner must outrank the case skill."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["trigger"]["negative"][0] = {"prompt": "change alpha widget", "owner": "beta-skill"}
    _alpha_only(root, case)
    _write_skill(root, "beta-skill", "Tunes widget caches. Use when tuning the widget cache.")
    _write_case(root, "beta-skill", _complete_case("beta-skill", "tune the widget cache", 1))

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "declared owner beta-skill does not outrank it for negative prompt" in result.stdout


def test_negative_unknown_owner_fails(tmp_path):
    """JS run-evals.js:392-395."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["trigger"]["negative"][0] = {"prompt": "unrelated banana request", "owner": "ghost-skill"}
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert 'negative declares unknown owner "ghost-skill"' in result.stdout


def test_negative_owner_outranking_passes(tmp_path):
    """Positive control for the owner rule (JS :391-408 ok path)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")
    _write_skill(root, "beta-skill", "Tunes widget caches. Use when tuning the widget cache for alpha.")
    alpha = _complete_case("alpha-skill", "tune the alpha widget cache", 3)
    alpha["trigger"]["negative"][0] = {"prompt": "tune the widget cache", "owner": "beta-skill"}
    _write_case(root, "alpha-skill", alpha)
    _write_case(root, "beta-skill", _complete_case("beta-skill", "tune the widget cache", 1))

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASSED" in result.stdout


def test_missing_case_file_fails(tmp_path):
    """JsTest:620."""
    root = _sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "no eval case file" in result.stdout


def test_below_required_minimums_fails(tmp_path):
    """JsTest:630 — MIN_POSITIVE=3 / MIN_NEGATIVE=2 / MIN_EVALS=1 (JS:56-58)."""
    root = _sandbox(tmp_path)
    _alpha_only(root, {
        "skill_name": "alpha-skill",
        "trigger": {"positive": [{"prompt": "change alpha widget", "top_k": 1}], "negative": []},
        "evals": [_behavioral_eval()],
    })

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "below required minimums" in result.stdout


def test_missing_fixture_fails(tmp_path):
    """JsTest:648."""
    root = _sandbox(tmp_path)
    _alpha_only(root, _complete_case("alpha-skill", "change alpha widget", 1, ["missing/project.txt"]))

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "fixture not found" in result.stdout


def test_execution_eval_requires_fixtures(tmp_path):
    """JsTest:662."""
    root = _sandbox(tmp_path)
    _alpha_only(root, _complete_case("alpha-skill", "change alpha widget", 1, []))

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "needs a non-empty files[] fixture list" in result.stdout


def test_dialogue_eval_without_fixtures_allowed(tmp_path):
    """JsTest:676."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"] = [{**_behavioral_eval([]), "kind": "dialogue"}]
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr


def test_provisional_execution_eval_rejected(tmp_path):
    """JsTest:688."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"][0]["trust_level"] = "provisional"
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "is still provisional" in result.stdout


def test_dialogue_eval_with_provisional_marker_allowed(tmp_path):
    """JsTest:701."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"] = [{**_behavioral_eval([]), "kind": "dialogue", "trust_level": "provisional"}]
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr


def test_unknown_behavioral_kind_rejected(tmp_path):
    """JsTest:713."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"][0]["kind"] = "conversation"
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert 'unknown kind "conversation"' in result.stdout


def test_min_rank1_floor_enforced(tmp_path):
    """JsTest:740 — 50 passes, 60 fails. No baseline value is baked in (DP-D3)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles widget work. Use when implementing widget changes.")
    _write_skill(
        root, "beta-skill",
        "Diagnoses urgent widget failures in production. Use when repairing urgent widget failures.",
    )
    _write_case(root, "alpha-skill", _complete_case("alpha-skill", "urgent widget failure production", 2))
    _write_case(root, "beta-skill", _complete_case("beta-skill", "repair urgent widget failure", 1))

    passing = _run(root, "--min-rank1", "50")
    failing = _run(root, "--min-rank1", "60")

    assert passing.returncode == 0, passing.stdout + passing.stderr
    assert failing.returncode == 1, failing.stdout + failing.stderr
    assert "below required 60%" in failing.stdout


@pytest.mark.parametrize("value", ["101", "-1", "NaN", "Infinity", " "])
def test_invalid_min_rank1_rejected(tmp_path, value):
    """JsTest:765 + invalid-value table JsTest:306-311 (argparse exit 2, same phrase)."""
    root = _sandbox(tmp_path)

    result = _run(root, "--min-rank1", value)

    assert result.returncode == 2, result.stdout + result.stderr
    assert "--min-rank1 must be a number from 0 to 100" in result.stderr
    assert result.stdout == ""


def test_clipped_auth_routes_to_long_form(tmp_path):
    """JsTest:774 — TOKEN_ALIASES (JS:108-121)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "credential-skill", "Protects credential verification. Use when configuring authentication ceremonies.")
    _write_skill(root, "paint-skill", "Paints sheds. Use when choosing exterior paint colors.")
    _write_case(root, "credential-skill", _complete_case("credential-skill", "fix broken auth checks", 1))
    _write_case(root, "paint-skill", _complete_case("paint-skill", "choose exterior paint colors", 1))

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr


def test_ififications_fold_to_ify_verb(tmp_path):
    """JsTest:801 — stem() -ification rule (JS:84)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "spec-skill", "Agree on requirements up front. Use when you specify behaviour.")
    _write_skill(root, "specific-skill", "Narrow a choice down. Use when one target matters.")
    _write_case(root, "spec-skill", _complete_case("spec-skill", "document a specification for the billing rollout", 1))
    _write_case(root, "specific-skill", _complete_case("specific-skill", "narrow the choice down to one target", 1))

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr


def test_ations_stem_matches_singular(tmp_path):
    """JsTest:823 — stem() -ations/-ation rule (JS:85)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "migration-skill", "Move old data stores off production without downtime.")
    _write_skill(root, "recipe-skill", "Plan tonight dinner from what is already in the cupboard.")
    _write_case(root, "migration-skill", _complete_case("migration-skill", "plan the database migrations", 1))
    _write_case(root, "recipe-skill", _complete_case("recipe-skill", "plan tonight dinner from the cupboard", 1))

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr


def test_stem_and_alias_units():
    """Direct pure-function counterparts of JsTest:774/801/823."""
    assert runner.stem("specifications") == runner.stem("specify")
    assert runner.stem("migrations") == runner.stem("migration")
    assert set(runner.tokenize("auth")) == set(runner.tokenize("authentication"))
    assert set(runner.tokenize("docs")) == set(runner.tokenize("documentation"))
    assert set(runner.tokenize("config")) == set(runner.tokenize("configuration"))


def test_collision_above_error_threshold_fails(tmp_path):
    """Plan gate / JS run-evals.js:61-62,427-429 — cosine >= COLLISION_ERROR (0.75)."""
    root = _sandbox(tmp_path)
    description = (
        "Handles alpha widgets and beta gadgets for warehouse teams. "
        "Use when changing alpha widgets, tuning beta gadgets, or reviewing warehouse workflows."
    )
    _write_skill(root, "alpha-skill", description)
    _write_skill(root, "beta-skill", description)
    _write_case(root, "alpha-skill", _complete_case("alpha-skill", "alpha widget", 1))
    _write_case(root, "beta-skill", _complete_case("beta-skill", "beta gadget", 1))

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert re.search(r"collision: alpha-skill ↔ beta-skill descriptions \d+% similar", result.stdout)


def test_duplicate_behavioral_id_rejected(tmp_path):
    """JsTest:1555 deterministic part (JS run-evals.js:287-290)."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"].append({**_behavioral_eval(), "prompt": "A different evaluation"})
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "duplicate behavioral eval id=1" in result.stdout


def test_distinct_behavioral_ids_including_zero_allowed(tmp_path):
    """JsTest:1571 deterministic part."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"].append({**_behavioral_eval(), "id": 0})
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr


def test_invalid_json_case_fails(tmp_path):
    """JS loadCases parse-error path (run-evals.js:214-218,270-273)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "alpha-skill", "Handles alpha widgets. Use when changing alpha widgets.")
    (root / "cases" / "alpha-skill.json").write_text("{not json\n", encoding="utf-8")

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "alpha-skill.json: invalid JSON" in result.stdout


def test_skill_name_mismatch_fails(tmp_path):
    """JS run-evals.js:277-280."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["skill_name"] = "other-skill"
    _alpha_only(root, case)

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert 'skill_name "other-skill" does not match filename' in result.stdout


def test_case_without_matching_skill_fails(tmp_path):
    """JS run-evals.js:281-285."""
    root = _sandbox(tmp_path)
    _alpha_only(root)
    _write_case(root, "ghost-skill", _complete_case("ghost-skill", "change alpha widget"))

    result = _run(root)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "ghost-skill.json: no such skill directory" in result.stdout


def test_quoted_yaml_skill_identities(tmp_path):
    """JsTest:1656 — parseFrontmatter strips surrounding quotes (skill-lint.js:246)."""
    root = _sandbox(tmp_path)
    _write_skill(root, "alpha", "code unit tests")
    skill = root / "skills" / "alpha" / "SKILL.md"
    skill.write_text(
        skill.read_text(encoding="utf-8")
        .replace("name: alpha", "name: 'alpha'")
        .replace("description: code unit tests", 'description: "code unit tests"'),
        encoding="utf-8",
    )
    _write_case(root, "alpha", _complete_case("alpha", "code unit tests", 1))

    result = _run(root)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASSED" in result.stdout


def test_route_intent_ranker_uses_injected_route_fn():
    """DP-D1 step (3): route-intent is an interface, injected fn honoured."""
    ranked = runner.rank_route_intent(
        "do a thing", route_fn=lambda prompt: ["beta-skill", "alpha-skill"]
    )

    assert [name for name, _score in ranked] == ["beta-skill", "alpha-skill"]
    assert ranked[0][1] > ranked[1][1] > 0


def test_route_intent_ranker_defaults_to_hermes_route_intent():
    """Default route_fn imports agent.agent_skills_quality.route_intent lazily."""
    ranked = runner.rank_route_intent("please review this code before merge")

    assert ranked, "route_intent returned no skills"
    assert ranked[0][0] == "code-review-and-quality"


def test_route_intent_mode_cli(tmp_path):
    """--mode route-intent scores positives by route_intent() order, not TF-IDF."""
    root = _sandbox(tmp_path)
    _write_skill(root, "code-review-and-quality", "Reviews changes across five quality axes.")
    _write_case(
        root,
        "code-review-and-quality",
        _complete_case("code-review-and-quality", "please review this code before merge", 1),
    )

    result = _run(root, "--mode", "route-intent")

    assert result.returncode == 0, result.stdout + result.stderr


def test_help_exits_zero_and_documents_contract():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )

    assert result.returncode == 0, result.stderr
    for flag in ("--cases-dir", "--skills-dir", "--fixtures-dir", "--min-rank1", "--mode",
                 "--behavioral-plan", "--extra-skill-dir", "--ratchet-gate"):
        assert flag in result.stdout


def test_unknown_option_rejected():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--cases-dir", "x", "--nope"],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )

    assert result.returncode == 2
    assert "unrecognized arguments" in result.stderr


# --- DP-D2: imported tree counts + schema guard registration (plan gate) ---


def test_imported_evals_tree_counts_match_canonical_tuple():
    """DM7/C-DM7 frozen counts on the imported tree: (112, 58, 42, 161, 63)."""
    case_files = sorted(IMPORTED_CASES.glob("*.json"))
    assert len(case_files) == 26

    positive = negative = behavioral = expectations = 0
    refs: list[str] = []
    for path in case_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["skill_name"] == path.stem
        positive += len(data["trigger"]["positive"])
        negative += len(data["trigger"]["negative"])
        behavioral += len(data["evals"])
        for ev in data["evals"]:
            expectations += len(ev["expectations"])
            refs.extend(ev.get("files") or [])

    fixtures = sum(1 for item in IMPORTED_FIXTURES.rglob("*") if item.is_file())
    assert (positive, negative, behavioral, expectations, fixtures) == (112, 58, 42, 161, 63)
    assert len(refs) == 44
    assert len(set(refs)) == 34
    for ref in refs:
        assert (IMPORTED_FIXTURES / ref).exists(), ref


def test_agent_skills_evals_guard_registered_in_check_and_promoted_lane():
    """F4 (C-DP-D-checker) + DP-D7: guard stays in _GUARDS (local mirror),
    leaves the lint --only list, and runs in the promoted lane instead."""
    check_text = (REPO / "scripts" / "check").read_text(encoding="utf-8")
    assert '"agent-skills-evals"' in check_text
    assert "check_agent_skills_evals_schema.py" in check_text
    assert "evals/agent-skills/cases" in check_text

    lint_text = (REPO / ".github" / "workflows" / "lint.yml").read_text(encoding="utf-8")
    assert "agent-skills-evals" not in lint_text

    lane_text = (REPO / ".github" / "workflows" / "agent-skills-evals.yml").read_text(encoding="utf-8")
    assert "just check --only agent-skills-evals\n" in lane_text
    ci_text = (REPO / ".github" / "workflows" / "ci.yaml").read_text(encoding="utf-8")
    assert "agent_skills_evals" in ci_text


def test_schema_guard_passes_on_imported_tree():
    result = subprocess.run(
        [
            sys.executable, str(SCHEMA_SCRIPT),
            "--cases-dir", str(IMPORTED_CASES),
            "--fixtures-dir", str(IMPORTED_FIXTURES),
        ],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "cases=26 pos=112 neg=58 beh=42 exp=161 fixtures=63" in result.stdout
    assert "PASSED" in result.stdout


@pytest.mark.parametrize(("bucket", "field", "value"), [
    ("positive", "top_k", "3"),
    ("positive", "top_k", False),
    ("negative", "owner", ["alpha-skill"]),
    ("negative", "owner", {}),
])
def test_trigger_field_errors_are_not_ratchet_diagnostics(tmp_path, bucket, field, value):
    root = _sandbox(tmp_path)
    case = _alpha_only(root)
    case["trigger"][bucket][0][field] = value
    _write_case(root, "alpha-skill", case)
    result = _run(root, "--ratchet-gate")
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"invalid {field}" in result.stdout
    assert "Traceback" not in result.stderr


def test_schema_guard_rejects_deviating_tree(tmp_path):
    """Negative control: removing one positive prompt must turn the guard red."""
    cases_copy = tmp_path / "cases"
    shutil.copytree(IMPORTED_CASES, cases_copy)
    first = min(cases_copy.glob("*.json"))
    data = json.loads(first.read_text(encoding="utf-8"))
    data["trigger"]["positive"] = data["trigger"]["positive"][1:]
    first.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable, str(SCHEMA_SCRIPT),
            "--cases-dir", str(cases_copy),
            "--fixtures-dir", str(IMPORTED_FIXTURES),
        ],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAILED" in result.stdout
    assert "pos=111" in result.stdout


@pytest.mark.parametrize("change", [{"kind": ["execution"]}, {"kind": {}}, {"expectations": [" "]}])
def test_schema_guard_rejects_invalid_fields_with_unchanged_counts(tmp_path, change):
    cases = tmp_path / "cases"
    shutil.copytree(IMPORTED_CASES, cases)
    path = min(cases.glob("*.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    ev = data["evals"][0]
    if "expectations" in change:
        ev["expectations"][0] = change["expectations"][0]
    else:
        ev.update(change)
    path.write_text(json.dumps(data), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCHEMA_SCRIPT), "--cases-dir", str(cases),
         "--fixtures-dir", str(IMPORTED_FIXTURES)],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAILED" in result.stdout and path.name in result.stdout
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(("bucket", "field", "value"), [
    ("positive", "top_k", True),
    ("negative", "owner", []),
])
def test_schema_guard_checks_trigger_fields_without_recount_changes(tmp_path, bucket, field, value):
    cases = tmp_path / "cases"
    shutil.copytree(IMPORTED_CASES, cases)
    path = min(cases.glob("*.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["trigger"][bucket][0][field] = value
    path.write_text(json.dumps(data), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCHEMA_SCRIPT), "--cases-dir", str(cases),
         "--fixtures-dir", str(IMPORTED_FIXTURES)],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"invalid {field}" in result.stdout


# --- DP-D4: behavioral-plan dry-run (schema + fixture materialization) ---


def _plan_case(skill_name: str, evals: list) -> dict:
    return {
        "skill_name": skill_name,
        "trigger": {"positive": [], "negative": []},
        "evals": evals,
    }


def _tree_files(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def test_plan_stages_only_selected_skill_with_verified_nested_files(tmp_path):
    root = _sandbox(tmp_path)
    _alpha_only(root)
    extra = root / "extra" / "alpha-skill"
    extra.parent.mkdir()
    (root / "skills/alpha-skill").rename(extra)
    (extra / "references").mkdir()
    (extra / "references/note.md").write_bytes(b"binary\r\n\x00")
    _write_skill(root, "beta-skill", "Unrelated skill.")
    before = _tree_files(root)
    result = _run(root, "--behavioral-plan", "--stage-resources", "--extra-skill-dir", str(extra))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "resources=2" in result.stdout
    assert "1 file(s) copied+verified" in result.stdout
    assert _tree_files(root) == before
    missing = _run(root, "--behavioral-plan", "--stage-resources")
    assert missing.returncode == 1 and "alpha-skill" in missing.stdout


def test_staging_rejects_invalid_names_before_copy(tmp_path):
    root = _sandbox(tmp_path)
    _write_case(root, "bad_name", _plan_case("bad_name", [_behavioral_eval()]))
    _write_skill(root, "bad_name", "Invalid skill name.")
    result = _run(root, "--behavioral-plan", "--stage-resources")
    assert result.returncode == 1 and "invalid skill name" in result.stdout


def test_resource_manifest_matches_bytes_and_rejects_ambiguous_owner(tmp_path):
    root = _sandbox(tmp_path)
    _alpha_only(root)
    skill = root / "skills/alpha-skill"
    (skill / "references").mkdir()
    entry = skill / "references/a.txt"
    entry.write_bytes(b"fixture\r\n")
    staged = tmp_path / "resources"
    manifest = runner.ResourceCatalog(root / "skills").stage("alpha-skill", staged)
    assert manifest == {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (skill / "SKILL.md", entry)
    }
    with pytest.raises(ValueError, match="exactly one"):
        runner.ResourceCatalog(root / "skills", (skill,)).stage("alpha-skill", tmp_path / "second")


def test_prepared_case_passes_verified_resources_to_record_store(tmp_path, capsys):
    from hermes_cli.stream_json import StreamJsonEmitter

    import agent_skills_graders as graders

    root = _sandbox(tmp_path)
    ev = _alpha_only(root)["evals"][0]
    prepared = runner.prepare_behavioral_case(
        tmp_path / "case", "alpha-skill", "execution", ev["files"],
        root / "fixtures", runner.ResourceCatalog(root / "skills"),
    )
    assert (prepared.workspace / "project/context.txt").read_text(encoding="utf-8") == "fixture\n"
    assert (prepared.workspace / ".git").is_dir()
    assert not (prepared.workspace / "skills").exists()
    assert not (prepared.resource_root / "project").exists()
    emitter = StreamJsonEmitter(model="offline")
    emitter.emit_result({"final_response": "Fixture prepared"})
    raw = capsys.readouterr().out
    skill_path = "skills/alpha-skill/SKILL.md"
    record = graders.save_record(tmp_path / "record", {
        "skill_name": "alpha-skill",
        "skill_text": (prepared.resource_root / skill_path).read_bytes().decode("utf-8"),
        "eval": ev, "trace": raw, "run": {"executor_model": "offline-fixture"},
        "staged": [{"path": path, "sha256": digest} for path, digest in prepared.staged.items()],
    })
    assert json.loads(record.read_bytes())["evidence"]["trace"] == raw


@pytest.mark.parametrize(("mode", "status"), [
    ("valid", "complete"), ("nonzero", "exit-error"), ("partial", "invalid-trace"),
    ("invalid-utf8", "invalid-trace"), ("invalid-json-number", "invalid-trace"),
])
def test_offline_fixture_executor_archives_only_complete_processes(tmp_path, monkeypatch, mode, status):
    root = _sandbox(tmp_path)
    _alpha_only(root)
    script = tmp_path / "fixture.py"
    script.write_text(
        "import json, os, pathlib, sys\n"
        "resource = pathlib.Path(sys.argv[1])\n"
        "assert resource.is_file() and pathlib.Path('project/context.txt').is_file()\n"
        "assert sys.stdin.read() == 'Inspect the attached project and complete the requested work.'\n"
        "assert 'UNRELATED_PARENT_SECRET' not in os.environ\n"
        "print(json.dumps(dict(type='system', subtype='init')))\n"
        + (
            "print(json.dumps(dict(type='tool_use', name='read_file', tool_call_id='c', "
            "input={'score': float('nan')})))\n"
            if mode == "invalid-json-number"
            else "print(json.dumps(dict(type='tool_use', name='read_file', tool_call_id='c')))\n"
        )
        + (
            "print(json.dumps(dict(type='tool_result', name='read_file', tool_call_id='c')))\n"
            "print(json.dumps(dict(type='result', exit_code=0, text='Done')))\n"
            if mode != "partial" else ""
        )
        + ("sys.exit(7)\n" if mode == "nonzero" else "")
        + ("sys.stdout.flush(); sys.stdout.buffer.write(bytes([255]))\n" if mode == "invalid-utf8" else ""),
        encoding="utf-8",
    )
    output = tmp_path / "evidence"
    output.mkdir()
    monkeypatch.setenv("UNRELATED_PARENT_SECRET", "fixture-sentinel")
    result = _run(root, "--fixture-executor", str(script), "--fixture-skill", "alpha-skill",
                  "--fixture-eval", "1", "--fixture-output", str(output))
    assert result.returncode == int(status != "complete"), result.stdout + result.stderr
    receipt, = output.glob("*.execution.json")
    data = json.loads(receipt.read_bytes())
    assert data["status"] == status
    assert '"tool_use"' in data["stdout"]
    records = list(output.glob("*.record.json"))
    if status == "complete":
        record, = records
        assert json.loads(record.read_bytes())["evidence"]["trace"] == data["stdout"]
        assert data["transcript"] == {
            "output": "Done", "tool_calls": [{"tool": "read_file"}],
        }
    else:
        assert records == []
        assert "transcript" not in data


def test_executor_keeps_timeout_output_and_start_failure(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 2, output=b"partial", stderr=b"diagnostic")

    monkeypatch.setattr(runner.subprocess, "run", timeout)
    result = runner.run_behavioral_process([sys.executable], tmp_path, {}, "prompt", timeout=2)
    assert (result.status, result.stdout, result.stderr) == ("timeout", "partial", "diagnostic")

    def missing(*args, **kwargs):
        raise FileNotFoundError("missing interpreter")

    monkeypatch.setattr(runner.subprocess, "run", missing)
    result = runner.run_behavioral_process([sys.executable], tmp_path, {}, "prompt", timeout=2)
    assert result.status == "start-error"
    assert "missing interpreter" in result.stderr


@pytest.mark.parametrize(("native", "mutation", "status", "outcome"), [
    (True, "cancelled", "turn-deadline", "cancelled"),
    (True, "unconfirmed", "turn-deadline", "unconfirmed"),
    (True, "wrong-code", "exit-error", None),
    (True, "duplicate-result", "exit-error", None),
    (True, "unknown-outcome", "exit-error", None),
    (True, "invalid-utf8", "exit-error", None),
    (True, "wrong-session", "exit-error", None),
    (True, "watchdog", "timeout", None),
    (False, "cancelled", "exit-error", None),
])
def test_executor_keeps_native_deadline_distinct_from_process_failure(
    tmp_path, monkeypatch, native, mutation, status, outcome,
):
    terminal = {"type": "result", "exit_code": 124, "session_id": "s", "error": "deadline",
                "text": "", "deadline_outcome": mutation if mutation == "unconfirmed" else "cancelled"}
    if mutation == "wrong-code":
        terminal["exit_code"] = 1
    elif mutation == "unknown-outcome":
        terminal["deadline_outcome"] = "maybe"
    elif mutation == "wrong-session":
        terminal["session_id"] = "different"
    rows = [{"type": "system", "subtype": "init", "session_id": "s"},
            {"type": "tool_use", "name": "read_file", "tool_call_id": "c"}, terminal]
    if mutation == "duplicate-result":
        rows.insert(-1, terminal)
    trace = ("\n".join(map(json.dumps, rows)) + "\n").encode()
    if mutation == "invalid-utf8":
        trace = trace.replace(b"deadline\"", b"deadline\xff\"")

    def child(argv, **_kwargs):
        if mutation == "watchdog":
            raise subprocess.TimeoutExpired(argv, 2, output=trace)
        return subprocess.CompletedProcess(argv, 124, trace, b"diagnostic")

    monkeypatch.setattr(runner.subprocess, "run", child)
    result = runner.run_behavioral_process([sys.executable], tmp_path, {}, "prompt",
                                           timeout=2, native_deadline=native)
    assert result.status == status
    assert result.deadline_outcome == outcome
    assert result.stdout == trace.decode("utf-8", errors="replace")


def test_fixture_keeps_raw_diagnostics_when_record_validation_fails(tmp_path):
    trace = (
        '{"type":"system","subtype":"init"}\n'
        '{"type":"result","exit_code":0,"text":"Done"}\n'
    )
    assert runner._save_fixture_outcome(
        tmp_path / "run", "alpha-skill", _behavioral_eval(), "Fixture", {},
        runner.BehavioralProcess("exited", trace, exit_code=0),
    ) == 1
    receipt, = tmp_path.glob("*.execution.json")
    data = json.loads(receipt.read_bytes())
    assert data["status"] == "record-error"
    assert data["stdout"] == trace
    assert not list(tmp_path.glob("*.record.json"))


@pytest.mark.platforms("posix")
def test_resource_staging_rejects_nested_symlinks(tmp_path):
    root = _sandbox(tmp_path)
    _alpha_only(root)
    refs = root / "skills/alpha-skill/references"
    refs.mkdir()
    (refs / "link").symlink_to(root / "fixtures/project/context.txt")
    with pytest.raises(ValueError, match="linked resource"):
        runner.ResourceCatalog(root / "skills").stage("alpha-skill", tmp_path / "resources")


def test_fixture_baseline_applies_changes_only_after_snapshot(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    project = "git-workflow-and-versioning"
    runner._materialize_files(IMPORTED_FIXTURES, workspace, [project])
    with monkeypatch.context() as local:
        local.setenv("GIT_DIR", str(tmp_path / "unrelated.git"))
        runner.initialize_fixture_git(workspace, [project])
    assert not (tmp_path / "unrelated.git").exists()
    assert not (workspace / project / ".eval").exists()
    diff = subprocess.run(
        ["git", "diff", "HEAD", "--", f"{project}/app.js"], cwd=workspace,
        capture_output=True, text=True, check=True, timeout=20,
    )
    assert "+function exportCsv" in diff.stdout
    assert "-function total(items)" in diff.stdout


def test_staging_fails_on_broken_working_tree_patch(tmp_path):
    root = _sandbox(tmp_path)
    _alpha_only(root, _complete_case("alpha-skill", "change alpha widget", files=["project"]))
    setup = root / "fixtures/project/.eval"
    setup.mkdir()
    (setup / "working-tree.patch").write_text("not a patch", encoding="utf-8")
    result = _run(root, "--behavioral-plan", "--stage-resources")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "materialized=FAILED" in result.stdout and "git apply" in result.stdout


def test_behavioral_plan_materializes_imported_tree():
    """DP-D4 gate on the imported tree: 42/42 materialized, token counts locked."""
    result = subprocess.run(
        [
            sys.executable, str(SCRIPT),
            "--cases-dir", str(IMPORTED_CASES),
            "--fixtures-dir", str(IMPORTED_FIXTURES),
            "--behavioral-plan",
            "--expected-behavioral", "42",
            "--expected-expectations", "161",
        ],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "behavioral=42 expectations=161 fixtures_resolved=34" in result.stdout
    assert "materialized_ok=42 materialized_failed=0" in result.stdout
    assert result.stdout.count("materialized=ok") == 42
    assert "materialized=FAILED" not in result.stdout
    assert result.stdout.count("kind=dialogue") == 5
    assert result.stdout.count("kind=execution") == 37
    assert "PASSED" in result.stdout


def test_behavioral_plan_count_lock_rejects_deviating_tree(tmp_path):
    """Negative control for the lock: dropping one eval must turn the plan red."""
    cases_copy = tmp_path / "cases"
    shutil.copytree(IMPORTED_CASES, cases_copy)
    first = min(cases_copy.glob("*.json"))
    data = json.loads(first.read_text(encoding="utf-8"))
    data["evals"] = data["evals"][1:]
    first.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable, str(SCRIPT),
            "--cases-dir", str(cases_copy),
            "--fixtures-dir", str(IMPORTED_FIXTURES),
            "--behavioral-plan",
            "--expected-behavioral", "42",
            "--expected-expectations", "161",
        ],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False,
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert "behavioral=41" in result.stdout
    assert "behavioral count 41 != expected 42" in result.stdout
    assert "FAILED" in result.stdout


def test_behavioral_plan_execution_eval_materializes_and_leaves_tree_untouched(tmp_path):
    """Positive control: present fixture copies+verifies; checkout tree unchanged."""
    root = _sandbox(tmp_path)
    _write_case(root, "alpha-skill", _plan_case("alpha-skill", [_behavioral_eval()]))
    before = _tree_files(root)

    result = _run(root, "--behavioral-plan")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "behavioral=1 expectations=1 fixtures_resolved=1" in result.stdout
    assert "materialized_ok=1 materialized_failed=0" in result.stdout
    assert "materialized=ok (1 file(s) copied+verified)" in result.stdout
    assert _tree_files(root) == before


def test_behavioral_plan_dialogue_without_files_materializes_empty(tmp_path):
    """Dialogue control (5 imported cases): no files[] is a successful empty plan."""
    root = _sandbox(tmp_path)
    ev = {**_behavioral_eval([]), "kind": "dialogue"}
    _write_case(root, "alpha-skill", _plan_case("alpha-skill", [ev]))

    result = _run(root, "--behavioral-plan")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "kind=dialogue" in result.stdout
    assert "behavioral=1 expectations=1 fixtures_resolved=0" in result.stdout
    assert "materialized_ok=1 materialized_failed=0" in result.stdout


def test_behavioral_plan_missing_fixture_fails_per_case(tmp_path):
    """A missing fixture is reported per case, not hidden behind the summary."""
    root = _sandbox(tmp_path)
    _write_case(root, "alpha-skill", _plan_case("alpha-skill", [_behavioral_eval(["missing/project.txt"])]))

    result = _run(root, "--behavioral-plan")

    assert result.returncode == 1, result.stdout + result.stderr
    assert "materialized=FAILED" in result.stdout
    assert "fixture not found: missing/project.txt" in result.stdout
    assert "materialized_ok=0 materialized_failed=1" in result.stdout
    assert "FAILED" in result.stdout


def test_behavioral_plan_execution_requires_files(tmp_path):
    """Absent-kind execution without files[] must fail (mirrors Tier-2 schema)."""
    root = _sandbox(tmp_path)
    _write_case(root, "alpha-skill", _plan_case("alpha-skill", [_behavioral_eval([])]))

    result = _run(root, "--behavioral-plan")

    assert result.returncode == 1, result.stdout + result.stderr
    assert "needs a non-empty files[] fixture list" in result.stdout
    assert "materialized_ok=0 materialized_failed=1" in result.stdout


@pytest.mark.parametrize("change", [
    {"kind": ["execution"]}, {"kind": {}}, {"expectations": ["   "]},
])
@pytest.mark.parametrize("mode", [(), ("--behavioral-plan",)])
def test_invalid_behavioral_fields_are_reported_without_crashing(tmp_path, change, mode):
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["evals"][0].update(change)
    _alpha_only(root, case)
    result = _run(root, *mode)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "Traceback" not in result.stderr
    assert "FAILED" in result.stdout


def test_behavioral_plan_rejects_bad_schema_variants(tmp_path):
    """Each schema mutation (kind/expectations/prompt/provisional/duplicate) fails its case."""
    mutations = []

    ev = _behavioral_eval()
    ev["kind"] = "conversation"
    mutations.append(("unknown kind", [ev], 'unknown kind "conversation"'))

    ev = _behavioral_eval()
    ev["expectations"] = []
    mutations.append(("empty expectations", [ev], "does not match evals.json schema"))

    ev = _behavioral_eval()
    ev["expectations"] = [123]
    mutations.append(("non-string expectation", [ev], "does not match evals.json schema"))

    ev = _behavioral_eval()
    del ev["prompt"]
    mutations.append(("missing prompt", [ev], "does not match evals.json schema"))

    ev = _behavioral_eval()
    ev["trust_level"] = "provisional"
    mutations.append(("provisional execution", [ev], "is still provisional"))

    mutations.append((
        "duplicate id",
        [_behavioral_eval(), _behavioral_eval()],
        "duplicate behavioral eval id=1",
    ))

    for index, (label, evals, needle) in enumerate(mutations):
        root = _sandbox(tmp_path / f"v{index}")
        _write_case(root, "alpha-skill", _plan_case("alpha-skill", evals))

        result = _run(root, "--behavioral-plan")

        assert result.returncode == 1, (label, result.stdout + result.stderr)
        assert "materialized=FAILED" in result.stdout, label
        assert needle in result.stdout, label
        assert "FAILED" in result.stdout, label


def test_behavioral_plan_guard_registered_in_check_and_promoted_lane():
    """DP-D4 registration + DP-D7 promotion: guard second in _GUARDS (local
    mirror), out of lint --only, running in the promoted lane."""
    check_text = (REPO / "scripts" / "check").read_text(encoding="utf-8")
    assert '"agent-skills-evals-plan"' in check_text
    assert "--behavioral-plan" in check_text
    assert '"--expected-behavioral", "42"' in check_text
    assert '"--expected-expectations", "161"' in check_text
    assert "check_agent_skills_evals.py" in check_text

    lint_text = (REPO / ".github" / "workflows" / "lint.yml").read_text(encoding="utf-8")
    assert "agent-skills-evals-plan" not in lint_text

    lane_text = (REPO / ".github" / "workflows" / "agent-skills-evals.yml").read_text(encoding="utf-8")
    assert "just check --only agent-skills-evals-plan" in lane_text


def test_workflow_route_gate_rejects_a_single_lost_route(tmp_path):
    """Execute the configured gate: a lost route must not hide above an old floor."""
    workflow = hermes_yaml.safe_load(
        (REPO / ".github/workflows/agent-skills-evals.yml").read_text(encoding="utf-8")
    )
    steps = workflow["jobs"]["agent-skills-evals"]["steps"]
    route = next(step for step in steps if step["name"].startswith("Route-intent rank-1"))
    command = shlex.split(route["run"])
    command[0] = sys.executable
    cases = tmp_path / "cases"
    shutil.copytree(IMPORTED_CASES, cases)
    command[command.index("--cases-dir") + 1] = str(cases)

    def run_gate():
        return subprocess.run(
            command, cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60,
            check=False,
        )

    baseline = run_gate()
    assert baseline.returncode == 0, baseline.stdout + baseline.stderr
    case = cases / "accessibility-engineering.json"
    data = json.loads(case.read_text(encoding="utf-8"))
    data["trigger"]["positive"][0]["prompt"] = "unrelated banana request"
    case.write_text(json.dumps(data), encoding="utf-8")
    regression = run_gate()
    assert regression.returncode == 1, regression.stdout + regression.stderr


def test_behavioral_plan_rejects_invalid_expected_count():
    result = subprocess.run(
        [
            sys.executable, str(SCRIPT),
            "--cases-dir", "x", "--behavioral-plan", "--expected-behavioral", "-1",
        ],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )

    assert result.returncode == 2
    assert "--expected counts must be non-negative integers" in result.stderr


# --- DP-D7: ratchet-gate classification + composite catalog ---


def test_ratchet_gate_owner_and_topk_diagnostics_do_not_fail(tmp_path):
    """D3 classification: owner failures and a positive missing top_k are
    diagnostics under --ratchet-gate; the same tree fails by default."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["trigger"]["positive"][0] = {"prompt": "zzzqqq unrelated words", "top_k": 1}
    case["trigger"]["negative"][0] = {"prompt": "unrelated banana request", "owner": "ghost-skill"}
    _alpha_only(root, case)

    default = _run(root)
    assert default.returncode == 1, default.stdout + default.stderr

    gated = _run(root, "--ratchet-gate", "--min-rank1", "50")
    assert gated.returncode == 0, gated.stdout + gated.stderr
    assert "ratchet-gate (DP-D7): rank1=2/3 floor_pct=50 neg_rank1_violations=0 diagnostics=2" in gated.stdout
    assert "PASSED" in gated.stdout

    floored = _run(root, "--ratchet-gate", "--min-rank1", "67")
    assert floored.returncode == 1, floored.stdout + floored.stderr
    assert "below required 67%" in floored.stdout


def test_ratchet_gate_negative_rank1_still_fails(tmp_path):
    """The ratchet reclassifies diagnostics only: a negative prompt ranking
    its skill #1 stays a gate error under --ratchet-gate."""
    root = _sandbox(tmp_path)
    case = _complete_case("alpha-skill", "change alpha widget")
    case["trigger"]["negative"][0] = {"prompt": "change alpha widget"}
    _alpha_only(root, case)

    result = _run(root, "--ratchet-gate", "--min-rank1", "50")

    assert result.returncode == 1, result.stdout + result.stderr
    assert "neg_rank1_violations=1" in result.stdout
    assert "ranked #1 for a negative prompt" in result.stdout


def test_extra_skill_dir_merges_single_skill_into_catalog(tmp_path):
    """Composite catalog (DP-D3/D-1): a skill outside --skills-dir joins via
    --extra-skill-dir (a directory holding SKILL.md directly)."""
    root = _sandbox(tmp_path)
    _alpha_only(root)
    beta_dir = root / "extra" / "beta-skill"
    beta_dir.mkdir(parents=True)
    (beta_dir / "SKILL.md").write_text(
        "---\nname: beta-skill\ndescription: Tunes widget caches. Use when tuning widgets.\n---\n\n# beta-skill\n",
        encoding="utf-8",
    )
    _write_case(root, "beta-skill", _complete_case("beta-skill", "tune the widget cache", 1))

    missing = _run(root)
    assert missing.returncode == 1, missing.stdout + missing.stderr
    assert "no such skill directory" in missing.stdout

    merged = _run(root, "--extra-skill-dir", str(beta_dir))
    assert merged.returncode == 0, merged.stdout + merged.stderr

    duplicate = _run(root, "--extra-skill-dir", str(root / "skills" / "alpha-skill"))
    assert duplicate.returncode == 1, duplicate.stdout + duplicate.stderr
    assert "duplicate skill name" in duplicate.stderr
