"""QA slot pattern contract (DP-E E-Q1): registered lanes/guards must match the pattern doc.

Reads the real structure of `.github/workflows/ci.yaml`,
`scripts/ci/required_results.py`, `scripts/check` and `.github/workflows/lint.yml`,
and asserts the slot-registration contract that `docs/agent-skills/qa-slot-pattern.md`
documents. It never tests another cluster's lane/guard/test content — only that
registrations present in code conform to the pattern.

Plan E-Q1 acceptance, verbatim scope:
(a) every job in `all-checks-pass`' `needs` has a `uses:` block, or a written exception;
(b) every `_UPDATE_CONSUMER_LANES` key is a job that really exists — one-directional
    only (a missing S1 registration there is E-Q3's reverse audit, not this test);
(c) the check name in `ci.yaml` equals the version string documented in the pattern doc.
"""

import ast
import importlib.util
import re
from pathlib import Path

from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[2]
CI_YAML = ROOT / ".github/workflows/ci.yaml"
LINT_YML = ROOT / ".github/workflows/lint.yml"
PATTERN_DOC = ROOT / "docs/agent-skills/qa-slot-pattern.md"
SCRIPTS_CHECK = ROOT / "scripts/check"
REQUIRED_RESULTS = ROOT / "scripts/ci/required_results.py"

# The 12 existing aggregate lanes (needs of all-checks-pass minus the classifier job),
# counted own from ci.yaml at pattern-freeze time. A later S1 registration must keep
# every name here and add its own `uses:` caller; dropping one is a contract break.
EXPECTED_EXISTING_LANES = frozenset({
    "tests",
    "tests-os",
    "lint",
    "js-tests",
    "rust-tests",
    "remote-backends",
    "catalog-tests",
    "bootstrap-installer",
    "e2e-desktop-core",
    "e2e-desktop-update",
    "docs-site",
    "repo-guards",
})

DOCUMENTED_NAME = re.compile(
    r"Nama check wajib \(versi terdokumentasi pola ini\):\s*`([^`]+)`"
)


def _jobs():
    workflow = YAML(typ="base").load(CI_YAML.read_text(encoding="utf-8"))
    return (workflow or {}).get("jobs") or {}


def _aggregate_needs():
    job = _jobs()["all-checks-pass"]
    needs = job.get("needs") or []
    return [needs] if isinstance(needs, str) else list(needs)


def _pattern_text():
    return PATTERN_DOC.read_text(encoding="utf-8")


def _required_results_module():
    spec = importlib.util.spec_from_file_location("required_results", REQUIRED_RESULTS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _registered_guards():
    """`_GUARDS` from scripts/check, via AST literal eval (no execution of the script)."""
    tree = ast.parse(SCRIPTS_CHECK.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", None) == "_GUARDS"
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("scripts/check: _GUARDS assignment not found")


def test_aggregate_needs_carry_existing_lanes_each_by_uses():
    # (a) every needs entry has a `uses:` caller block; the single written exception
    # is `detect`, the classifier job itself (runs-on, publishes lane outputs).
    jobs = _jobs()
    needs = _aggregate_needs()
    lanes = [name for name in needs if name != "detect"]
    assert "detect" in needs, "aggregate needs must keep the detect exception"
    assert jobs["detect"].get("runs-on") and not jobs["detect"].get("uses")
    missing = sorted(EXPECTED_EXISTING_LANES - set(lanes))
    assert not missing, f"existing aggregate lane(s) dropped from needs: {missing}"
    assert len(lanes) == len(set(lanes)), f"duplicate needs entries: {lanes}"
    violations = [
        lane
        for lane in lanes
        if lane not in jobs
        or not isinstance(jobs[lane], dict)
        or not jobs[lane].get("uses")
    ]
    assert not violations, (
        "aggregate lane(s) without a defined `uses:` caller job: "
        + ", ".join(sorted(violations))
    )


def test_update_consumer_lane_keys_are_real_jobs():
    # (b) one-directional: every _UPDATE_CONSUMER_LANES key is a real aggregate job,
    # and every detect output it references is really published by `detect`.
    jobs = _jobs()
    needs = set(_aggregate_needs())
    lanes_map = _required_results_module()._UPDATE_CONSUMER_LANES
    detect_outputs = set((jobs["detect"].get("outputs") or {}))
    violations = []
    for job, keys in lanes_map.items():
        if job not in jobs or job not in needs:
            violations.append(f"{job}: not a defined aggregate job")
        unknown = sorted(set(keys) - detect_outputs)
        if unknown:
            violations.append(f"{job}: unknown detect output(s) {unknown}")
    assert not violations, "slot contract (b):\n" + "\n".join(violations)


def test_documented_check_name_matches_ci_yaml():
    # (c) ci.yaml's check name equals the version string anchored in the pattern doc.
    ci_name = _jobs()["all-checks-pass"].get("name")
    assert ci_name and re.fullmatch(r"All required checks pass \(v\d+\)", ci_name), ci_name
    documented = DOCUMENTED_NAME.findall(_pattern_text())
    assert documented == [ci_name], (
        f"pattern doc anchor {documented!r} != ci.yaml check name {[ci_name]!r}; "
        "a version bump must update both in the same slice (E-Q3)"
    )


def test_pattern_documents_all_six_slots_and_bump_step():
    doc = _pattern_text()
    for slot in ("S1", "S2", "S3", "S4", "S5", "S6"):
        assert re.search(rf"^##+ .*\{slot}\b", doc, re.MULTILINE), (
            f"pattern doc missing slot section {slot}"
        )
    # The S1 six-step contract core: skip-selected registration + deferred single bump.
    assert "_UPDATE_CONSUMER_LANES" in doc
    assert "E-Q3" in doc


def test_registered_guards_exist_and_lint_only_list_is_registered():
    # S2 structure: every guard registered in scripts/check points at a real script,
    # and every name in lint.yml's `--only` guard list is a registered guard
    # (scripts/check rejects unknown --only names, so drift must fail here first).
    guards = _registered_guards()
    missing = [name for name, argv in guards.items() if not (ROOT / argv[0]).exists()]
    assert not missing, f"registered guard(s) without a script file: {missing}"
    lint_text = LINT_YML.read_text(encoding="utf-8")
    match = re.search(r"'((?:[a-z0-9-]+,)*footguns(?:,[a-z0-9-]+)*)'", lint_text)
    assert match, "lint.yml: python-lane --only guard list not found"
    unregistered = sorted(set(match.group(1).split(",")) - set(guards))
    assert not unregistered, f"lint --only name(s) not in _GUARDS: {unregistered}"
