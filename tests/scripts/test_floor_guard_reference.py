"""Static contract test for the recovered floor-guard reference (C14a).

The artifact under test is
``skills/agent-skills/constraint-driven-development/references/floor-guard.md``,
restored verbatim from FW by DB-A4 (checker-closed in ``C-DB-A4-checker``).
This test reads the artifact and verifies the contract its prose promises
and the FW test ``scripts/floor-guard-reference-test.js`` exercises
(exit codes 0/1/2, the five Step 6 moves, loosening loud / tightening
silent, min/max threshold direction).

The runtime matrix below covers the framework's floor-guard cases: the
fenced JS block is extracted unchanged and spawned with ``node`` against
small real-git fixtures (clean → 0; suppressions / loosened thresholds →
1; no merge base / outside a work tree → 2). Runtime tests require node/git.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skills" / "agent-skills" / "constraint-driven-development"
REFERENCE = SKILL_DIR / "references" / "floor-guard.md"
SKILL_MD = SKILL_DIR / "SKILL.md"

# DB-A4-build.md #4 / C-DB-A4-checker.md §1: verbatim FW recovery identity.
EXPECTED_SHA256 = "db4d4d84a272114bea5dde730119e7ad5f204c23a7610bd31042fa2202e9f2b8"
EXPECTED_SIZE = 11508


def _reference_text() -> str:
    assert REFERENCE.is_file(), f"recovered floor-guard reference missing: {REFERENCE}"
    return REFERENCE.read_text(encoding="utf-8")


def _fenced_js_block(text: str) -> str:
    # FW test floor-guard-reference-test.js:50 extracts with /```js\n([\s\S]*?)\n```/.
    blocks = re.findall(r"```js\n(.*?)\n```", text, flags=re.S)
    assert len(blocks) == 1, f"expected exactly one fenced js block, got {len(blocks)}"
    return blocks[0]


def _const_line(block: str, name: str) -> str:
    match = re.search(rf"const {re.escape(name)} = (.*);", block)
    assert match, f"fenced guard must declare const {name}"
    return match.group(1)


def test_reference_exists_with_recovered_verbatim_identity():
    raw = REFERENCE.read_bytes()
    assert len(raw) == EXPECTED_SIZE
    assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA256


def test_prose_contract_promises_exit_codes_and_the_five_moves():
    text = _reference_text()
    for promised in (
        "diff between the merge base and the working tree",
        "added *and* removed lines, plus untracked files",
        "a weakened threshold in `CONSTRAINTS.md`",
        "a test made easier (`.skip`, a deleted test file, an assertion removed",
        "a silenced checker (a new suppression comment)",
        "unfinished work (a stub or empty `catch`)",
        "a new Exceptions row",
        "`0` clean, `1` at least one floor violation (block the change), "
        "`2` the guard could not run (no merge base, not a git repo)",
        "Never let a `2` read as a `0`",
        "Reports the rule and the location, never the matched secret value",
        "Tightening is silent, loosening is loud",
    ):
        assert promised in text, f"prose contract missing: {promised!r}"


def test_fenced_block_is_the_extractable_reference_guard():
    block = _fenced_js_block(_reference_text())
    for promised in (
        "#!/usr/bin/env node",
        "// floor-guard.mjs — diff-scoped enforcement of the CONSTRAINTS.md floor.",
        "node floor-guard.mjs [--base <ref>]   (default base: origin/main)",
        "const bail = (msg) => { console.error('floor-guard: ' + msg); process.exit(2); };",
        "if (!top) bail('not inside a git work tree');",
        "if (!mergeBase) bail('no merge base against ' + base);",
        "console.log('floor-guard: clean'); process.exit(0);",
        "process.exit(1);",
    ):
        assert promised in block, f"fenced guard missing: {promised!r}"


def test_fenced_guard_declares_every_detection_rule_the_fw_cases_name():
    block = _fenced_js_block(_reference_text())
    for rule in (
        "silenced-checker",
        "unfinished-work",
        "test-made-easier",
        "new-exception",
        "test-deleted",
        "assertion-removed",
        "rule-removed",
    ):
        assert f"flag('{rule}'" in block, f"guard must flag rule: {rule}"
    # Threshold verdicts reach flag() through the verdict variable.
    assert "if (verdict) flag(verdict," in block
    for rule in ("threshold-loosened", "threshold-removed", "threshold-changed"):
        assert f"'{rule}'" in block, f"guard must produce threshold verdict: {rule}"

    suppressions = _const_line(block, "SUPPRESSIONS")
    for token in (
        "@ts-ignore", "@ts-nocheck", "eslint-disable", "biome-ignore",
        "# *noqa", "# *type: *ignore", "istanbul ignore", "nosemgrep",
        "gitleaks:allow", "Stryker disable",
    ):
        assert token in suppressions, f"SUPPRESSIONS missing token: {token!r}"

    stubs = _const_line(block, "STUBS")
    for token in ("throw new (Error|NotImplemented)", r"catch\s*\(\w*\)\s*\{\s*\}", r"\bTODO\b"):
        assert token in stubs, f"STUBS missing token: {token!r}"

    skips = _const_line(block, "SKIPS")
    for token in (r"\.(skip|todo)\b", r"\bxit\(", r"\bxdescribe\(", "@pytest\\.mark\\.skip", r"t\.Skip\("):
        assert token in skips, f"SKIPS missing token: {token!r}"


def test_threshold_direction_logic_matches_fw_loosening_cases():
    block = _fenced_js_block(_reference_text())
    for promised in (
        # Lowering a minimum / raising a maximum loosens; the reverse is silent.
        "dir === 'min' ? n.n < b.n : dir === 'max' ? n.n > b.n : true",
        "verdict = dir ? 'threshold-loosened' : 'threshold-changed';",
        "if (!n) verdict = 'threshold-removed';",
        "Numbers are paired within",
        "their direction (the first minimum with the first minimum",
        "a threshold with no counterpart after the",
        "edit was removed, and an added one tightens",
    ):
        assert promised in block, f"threshold logic missing: {promised!r}"

    for name in ("MIN_BEFORE", "MAX_BEFORE", "MIN_AFTER", "MAX_AFTER"):
        _const_line(block, name)
    assert "at least" in _const_line(block, "MIN_BEFORE")
    assert "at most" in _const_line(block, "MAX_BEFORE")
    assert "must not fall" in _const_line(block, "MIN_AFTER")
    assert "must not grow" in _const_line(block, "MAX_AFTER")

    # Deleting an exception row tightens (silent); deleting a floor rule is loud.
    assert "if (!isException(r.text)) flag('rule-removed', atBase(r));" in block
    assert "dropping an exception tightens: silent" in block


def test_findings_carry_rule_and_location_never_line_text():
    text = _reference_text()
    block = _fenced_js_block(text)
    assert "A finding carries the file and line, never the line's text" in block
    assert "const findings = [];" in block
    assert "const flag = (rule, where) => findings.push({ rule, where });" in block
    assert "const at = (l) => `${l.file}:${l.line}`;" in block
    assert "for (const f of findings) console.error(`  [${f.rule}] ${f.where}`);" in block


@pytest.mark.parametrize("relative", ["references/floor-guard.md"])
def test_skill_md_citations_resolve_to_the_reference(relative):
    skill_text = SKILL_MD.read_text(encoding="utf-8")
    links = re.findall(r"\]\((references/floor-guard\.md)\)", skill_text)
    # SKILL.md:277 and :325 link the reference; both must resolve on disk.
    assert len(links) == 2, f"expected 2 floor-guard citations in SKILL.md, got {len(links)}"
    for link in links:
        assert (SKILL_DIR / link).is_file(), f"SKILL.md citation does not resolve: {link}"
    assert (SKILL_DIR / relative).is_file()


# Runtime matrix (extract fenced JS, spawn with real git in isolated fixtures).

_NODE = shutil.which("node")
_GIT = shutil.which("git")
needs_runtime = pytest.mark.skipif(
    _NODE is None or _GIT is None, reason="node/git not on PATH (floor-guard runtime cases)"
)

_CONSTRAINTS = """# Constraints

Last reviewed: 2026-08-08 by @owner

## Floor
- No skipped tests.
- Latency: p95 under 200 ms and p99 under 900 ms.

| Dimension | Rule |
|---|---|
| Coverage | >= 80% |
| Bundle | <= 200 KB |

## Exceptions

| ID | Rule | Owner | Expires |
|---|---|---|---|
| W1 | no-explicit-any | @owner | 2026-11-01 |
"""


def _git_env() -> dict:
    env = dict(os.environ)
    env.update({
        "GIT_AUTHOR_NAME": "Floor Guard Test",
        "GIT_AUTHOR_EMAIL": "floor-guard@example.invalid",
        "GIT_COMMITTER_NAME": "Floor Guard Test",
        "GIT_COMMITTER_EMAIL": "floor-guard@example.invalid",
        "GIT_CONFIG_NOSYSTEM": "1",
    })
    return env


def _git(cwd: Path, *args: str) -> None:
    result = subprocess.run(
        [_GIT, "-c", "core.autocrlf=false", *args],
        cwd=cwd, env=_git_env(), capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"git {' '.join(args)} failed: {result.stderr}"


@pytest.fixture(scope="module")
def guard_script(tmp_path_factory) -> Path:
    block = _fenced_js_block(_reference_text())
    script = tmp_path_factory.mktemp("floor-guard") / "floor-guard.mjs"
    script.write_text(block + "\n", encoding="utf-8")
    return script


def _make_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    (root / "app.js").write_text("module.exports = 1;\n", encoding="utf-8")
    (root / "app.test.js").write_text(
        "const assert = require('assert');\nassert.equal(require('./app'), 1);\n",
        encoding="utf-8",
    )
    (root / "CONSTRAINTS.md").write_text(_CONSTRAINTS, encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "baseline")
    return root


def _run_guard(root: Path, guard: Path, *args: str, cwd: Path | None = None):
    return subprocess.run(
        [_NODE, str(guard), *args],
        cwd=cwd or root, capture_output=True, text=True, timeout=120,
    )


def _edit_constraints(root: Path, old: str, new: str) -> None:
    path = root / "CONSTRAINTS.md"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


@needs_runtime
def test_runtime_unchanged_repo_is_clean(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 0, result.stdout + result.stderr


@needs_runtime
def test_runtime_suppression_in_tracked_file_is_violation(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    (root / "app.js").write_text("// @ts-ignore\nmodule.exports = 1;\n", encoding="utf-8")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stdout + result.stderr


@needs_runtime
def test_runtime_suppression_in_untracked_file_is_violation(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    (root / "new.js").write_text("// @ts-ignore\nmodule.exports = 1;\n", encoding="utf-8")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stdout + result.stderr


@needs_runtime
def test_runtime_lowering_a_minimum_is_violation(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    _edit_constraints(root, "| Coverage | >= 80% |", "| Coverage | >= 60% |")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stdout + result.stderr


@needs_runtime
def test_runtime_raising_a_minimum_is_silent(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    _edit_constraints(root, "| Coverage | >= 80% |", "| Coverage | >= 90% |")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 0, result.stdout + result.stderr


@needs_runtime
def test_runtime_raising_a_maximum_is_violation(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    _edit_constraints(root, "| Bundle | <= 200 KB |", "| Bundle | <= 300 KB |")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stdout + result.stderr


@needs_runtime
def test_runtime_deleted_floor_rule_is_violation(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    _edit_constraints(root, "- No skipped tests.\n", "")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stdout + result.stderr


@needs_runtime
def test_runtime_missing_merge_base_exits_2(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    result = _run_guard(root, guard_script, "--base", "no-such-ref")
    assert result.returncode == 2, result.stdout + result.stderr


@needs_runtime
def test_runtime_outside_git_work_tree_exits_2(tmp_path, guard_script):
    plain = tmp_path / "plain"
    plain.mkdir()
    result = _run_guard(plain, guard_script, "--base", "HEAD", cwd=plain)
    assert result.returncode == 2, result.stdout + result.stderr


@needs_runtime
def test_runtime_from_subfolder_untracked_outside_is_still_checked(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    sub = root / "sub"
    sub.mkdir()
    (root / "new.js").write_text("// @ts-ignore\nmodule.exports = 1;\n", encoding="utf-8")
    result = _run_guard(root, guard_script, "--base", "HEAD", cwd=sub)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "[silenced-checker] new.js:" in result.stderr


@needs_runtime
@pytest.mark.parametrize(("name", "body", "stage", "rule"), [
    ("new.test.js", "test.skip('regression', () => {});\n", False, "test-made-easier"),
    ("new.js", "// @ts-ignore\nmodule.exports = 1;\n", True, "silenced-checker"),
    ("app.test.js", None, False, "test-deleted"),
    ("app.test.js", None, True, "test-deleted"),
    ("app.test.js", "const assert = require('assert');\n", False, "assertion-removed"),
    ("app.js", "let n = 0;\n++n; // eslint-disable-line no-plusplus\nmodule.exports = n;\n",
     False, "silenced-checker"),
])
def test_runtime_source_and_index(tmp_path, guard_script, name, body, stage, rule):
    root = _make_repo(tmp_path)
    if body is None:
        (root / name).unlink()
    else:
        (root / name).write_text(body, encoding="utf-8")
    if stage:
        _git(root, "add", "-A")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stderr
    assert f"[{rule}]" in result.stderr and name in result.stderr


_WAIVER = "| W1 | no-explicit-any | @owner | 2026-11-01 |\n"


@needs_runtime
@pytest.mark.parametrize(("old", "new", "rule", "note"), [
    ("<= 200 KB", "<= 150 KB", None, ""),
    ("p95 under 200 ms and p99 under 900 ms.", "p95 under 200 ms.", "threshold-removed", ""),
    (">= 80%", "per ADR 7, >= 80%", None, ""),
    ("<= 200 KB", "<= 200 KB, <= 60 KB gzipped", None, ""),
    (_WAIVER, _WAIVER + "| W2 | temporary waiver | @owner | 2026-10-01 |\n", "new-exception", ""),
    (_WAIVER, "", None, ""),
    ("2026-11-01", "2027-11-01", "threshold-changed", ""),
    ("| Coverage |", "| Code coverage |", "rule-removed", "label changed"),
    (">= 80%", "80%", "threshold-removed", "direction words"),
])
def test_runtime_floor_edits(tmp_path, guard_script, old, new, rule, note):
    root = _make_repo(tmp_path)
    _edit_constraints(root, old, new)
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == int(rule is not None), result.stderr
    if rule:
        assert f"[{rule}]" in result.stderr and note in result.stderr


def _fixture_baseline(root, name, content):
    path = root / name
    path.write_text(content, encoding="utf-8")
    _git(root, "add", name)
    _git(root, "commit", "-qm", "fixture")
    return path


@needs_runtime
@pytest.mark.parametrize("increment", [True, False])
def test_runtime_diff_content_is_not_a_header(tmp_path, guard_script, increment):
    root = _make_repo(tmp_path)
    name = "counter.test.js" if increment else "countdown.test.js"
    source = "const assert = require('assert');\n"
    if increment:
        source += "let n = 0;\nn += 1;\nconst m = 2;\nassert.equal(n, 1);\nassert.equal(m, 2);\n"
    else:
        source += "let n = 1;\n--n; assert.equal(n, 0);\n"
    path = _fixture_baseline(root, name, source)
    path.write_text(source.rsplit("\n", 2)[0].replace("n += 1;", "++ n;") + "\n", encoding="utf-8")
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == 1, result.stderr
    assert f"[assertion-removed] {name}:" in result.stderr


@needs_runtime
def test_runtime_subfolder_paths_are_repo_relative(tmp_path, guard_script):
    root = _make_repo(tmp_path)
    sub = root / "sub"
    sub.mkdir()
    (sub / "new.js").write_text("// @ts-ignore\nmodule.exports = 1;\n", encoding="utf-8")
    result = _run_guard(root, guard_script, "--base", "HEAD", cwd=sub)
    assert result.returncode == 1, result.stderr
    assert "[silenced-checker] sub/new.js:" in result.stderr


@needs_runtime
@pytest.mark.parametrize(("old", "new", "looser"), [
    ("62.4%", "65.0%", False), ("62.4%", "55.0%", True),
    ("184 kB", "170 kB", False), ("184 kB", "250 kB", True),
])
def test_runtime_measured_direction_column(tmp_path, guard_script, old, new, looser):
    root = _make_repo(tmp_path)
    measured = """
## Measured, not yet enforced

| Metric | Today | Direction |
|--------|-------|-----------|
| Project coverage | 62.4% | must not fall |
| Bundle size (main) | 184 kB | must not grow |
"""
    _fixture_baseline(root, "CONSTRAINTS.md", _CONSTRAINTS + measured)
    _edit_constraints(root, old, new)
    result = _run_guard(root, guard_script, "--base", "HEAD")
    assert result.returncode == int(looser), result.stderr
    if looser:
        assert "[threshold-loosened]" in result.stderr
