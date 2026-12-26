"""Static contract test for the recovered quality-gate script (C14b).

The artifact under test is
``skills/agent-skills/constraint-driven-development/scripts/quality-gate.mjs``,
restored verbatim from FW by DB-A4 (checker-closed in ``C-DB-A4-checker``).
This test reads the artifact, parses the severity lists it declares, and
checks them against the classifications the FW test
``scripts/quality-gate-test.js`` asserts (below-threshold pass, blocking
severities fail, unusable reports fail closed with exit 2).

FIX-9/GAS-G11 adds runtime execution cases at the bottom: the recovered
``.mjs`` is spawned with ``node`` against fixture reports (blocking → 1,
below-threshold → 0, unusable/usage → 2), skipped with reason when node
is unavailable.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skills" / "agent-skills" / "constraint-driven-development"
GATE = SKILL_DIR / "scripts" / "quality-gate.mjs"
SKILL_MD = SKILL_DIR / "SKILL.md"

# DB-A4-build.md #5 / C-DB-A4-checker.md §1: verbatim FW recovery identity.
EXPECTED_SHA256 = "460decdd1365c8bedb2538e9e4b7b248693bd78ea662268b314df4f5907d5fc2"
EXPECTED_SIZE = 1927


def _gate_text() -> str:
    assert GATE.is_file(), f"recovered quality-gate script missing: {GATE}"
    return GATE.read_text(encoding="utf-8")


def _declared_lists(text: str, name: str) -> list[list[str]]:
    """Return every ``name = [...]`` string list in declaration order."""
    lists = []
    for body in re.findall(rf"{name} = \[([^\]]*)\]", text):
        lists.append(re.findall(r"'([^']+)'", body))
    assert len(lists) == 2, f"expected semgrep+axe {name} lists, got {len(lists)}: {lists}"
    return lists


def test_gate_exists_with_recovered_verbatim_identity():
    raw = GATE.read_bytes()
    assert len(raw) == EXPECTED_SIZE
    assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA256


def test_exit_code_contract_and_usage_guard():
    text = _gate_text()
    lines = text.splitlines()
    assert lines[0] == "#!/usr/bin/env node"
    # Header promises 0 below threshold / 1 blocking / 2 unusable.
    assert lines[1] == "// Exit 0: below threshold; 1: blocking findings; 2: unusable report or invocation."
    for promised in (
        "if (!['semgrep', 'axe'].includes(tool) || !file || extra.length) {",
        "console.error('quality-gate: usage: node quality-gate.mjs <semgrep|axe> <report.json>');",
        "process.exitCode = count ? 1 : 0;",
        "console.error('quality-gate: unreadable, incomplete, or unsupported report; check the scanner output');",
        "process.exitCode = 2;",
    ):
        assert promised in text, f"quality-gate contract missing: {promised!r}"
    # Usage failure exits 2, never 0.
    assert "process.exit(2);" in text


def test_semgrep_severity_contract_matches_fw_classifications():
    (allowed, axe_allowed), (blocking, axe_blocking) = (
        _declared_lists(_gate_text(), "allowed"),
        _declared_lists(_gate_text(), "blocking"),
    )
    assert allowed == ["INFO", "WARNING", "ERROR", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    assert blocking == ["ERROR", "HIGH", "CRITICAL"]
    # FW quality-gate-test.js: INFO/WARNING/LOW/MEDIUM pass; UNKNOWN is unusable.
    for severity in ("INFO", "WARNING", "LOW", "MEDIUM"):
        assert severity in allowed and severity not in blocking
    for severity in ("ERROR", "HIGH", "CRITICAL"):
        assert severity in blocking
    assert "UNKNOWN" not in allowed
    # Axe lists parsed alongside must not be confused with the semgrep ones.
    assert axe_allowed == ["minor", "moderate", "serious", "critical"]
    assert axe_blocking == ["serious", "critical"]


def test_axe_impact_contract_matches_fw_classifications():
    allowed = _declared_lists(_gate_text(), "allowed")[1]
    assert allowed == ["minor", "moderate", "serious", "critical"]
    blocking = _declared_lists(_gate_text(), "blocking")[1]
    assert blocking == ["serious", "critical"]
    # FW quality-gate-test.js: minor/moderate pass; serious/critical block.
    for impact in ("minor", "moderate"):
        assert impact in allowed and impact not in blocking
    assert "UNKNOWN" not in allowed


def test_semgrep_branch_fail_closed_guards():
    text = _gate_text()
    for promised in (
        "if (!Array.isArray(report?.results) || !Array.isArray(report.errors)",
        "|| report.errors.length || !Array.isArray(report.paths?.scanned)",
        "|| !report.paths.scanned.length) {",
        "throw new Error('Incomplete scan');",
        "levels = report.results.map(finding => finding?.extra?.severity);",
    ):
        assert promised in text, f"semgrep guard missing: {promised!r}"


def test_axe_branch_fail_closed_guards():
    text = _gate_text()
    for promised in (
        "if (!Array.isArray(report) || !report.length",
        "|| report.some(page => !Array.isArray(page?.violations)",
        "|| typeof page.url !== 'string' || !['http:', 'https:'].includes(new URL(page.url).protocol))) {",
        "throw new Error('Incomplete scan');",
        "levels = report.flatMap(page => page.violations.map(finding => finding?.impact));",
    ):
        assert promised in text, f"axe guard missing: {promised!r}"


def test_unknown_severity_and_blocking_count_contract():
    text = _gate_text()
    for promised in (
        "if (levels.some(level => !allowed.includes(level))) {",
        "throw new Error('Unknown severity');",
        "const count = levels.filter(level => blocking.includes(level)).length;",
        "console.log(`${tool}: ${levels.length} findings, ${count} blocking`);",
    ):
        assert promised in text, f"counting contract missing: {promised!r}"


def test_skill_md_citation_resolves_and_teaches_copy_then_run():
    skill_text = SKILL_MD.read_text(encoding="utf-8")
    links = re.findall(r"\]\((scripts/quality-gate\.mjs)\)", skill_text)
    # SKILL.md:220 links the shipped copy; :230-231 show it copied into the
    # user project's scripts/ and invoked as `node scripts/quality-gate.mjs ...`.
    assert len(links) == 1, f"expected 1 quality-gate link in SKILL.md, got {len(links)}"
    for link in links:
        assert (SKILL_DIR / link).is_file(), f"SKILL.md citation does not resolve: {link}"
    assert "copy [scripts/quality-gate.mjs](scripts/quality-gate.mjs) into the project's `scripts/` directory" in skill_text
    assert "node scripts/quality-gate.mjs semgrep semgrep-results.json" in skill_text
    assert "node scripts/quality-gate.mjs axe axe-results.json" in skill_text


# ── FIX-9 / GAS-G11: runtime execution (spawn node on the recovered .mjs) ──

_NODE = shutil.which("node")
needs_node = pytest.mark.skipif(_NODE is None, reason="node not on PATH (runtime gate cases)")


def _run_gate(tmp_path: Path, tool: str, report) -> subprocess.CompletedProcess:
    report_path = tmp_path / "report.json"
    if isinstance(report, str):
        report_path.write_text(report, encoding="utf-8")
    else:
        report_path.write_text(json.dumps(report), encoding="utf-8")
    return subprocess.run(
        [_NODE, str(GATE), tool, str(report_path)],
        capture_output=True, text=True, timeout=60,
    )


def _semgrep_report(*severities: str) -> dict:
    return {
        "results": [{"extra": {"severity": s}} for s in severities],
        "errors": [],
        "paths": {"scanned": ["src/app.py"]},
    }


def _axe_report(*impacts: str) -> list:
    return [{
        "url": "https://example.invalid/",
        "violations": [{"impact": i} for i in impacts],
    }]


@needs_node
def test_runtime_semgrep_blocking_severity_exits_1(tmp_path):
    result = _run_gate(tmp_path, "semgrep", _semgrep_report("ERROR"))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "1 blocking" in result.stdout  # FW quality-gate-test.js message assert (C-FIX-9 F4)


@needs_node
def test_runtime_semgrep_below_threshold_exits_0(tmp_path):
    result = _run_gate(tmp_path, "semgrep", _semgrep_report("INFO", "WARNING"))
    assert result.returncode == 0, result.stdout + result.stderr


@needs_node
def test_runtime_semgrep_unknown_severity_exits_2(tmp_path):
    result = _run_gate(tmp_path, "semgrep", _semgrep_report("UNKNOWN"))
    assert result.returncode == 2, result.stdout + result.stderr


@needs_node
def test_runtime_semgrep_incomplete_report_exits_2(tmp_path):
    result = _run_gate(tmp_path, "semgrep", {"results": [], "errors": []})
    assert result.returncode == 2, result.stdout + result.stderr


@needs_node
def test_runtime_axe_blocking_impact_exits_1(tmp_path):
    result = _run_gate(tmp_path, "axe", _axe_report("serious"))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "1 blocking" in result.stdout  # FW quality-gate-test.js message assert (C-FIX-9 F4)


@needs_node
def test_runtime_axe_below_threshold_exits_0(tmp_path):
    result = _run_gate(tmp_path, "axe", _axe_report("minor", "moderate"))
    assert result.returncode == 0, result.stdout + result.stderr


@needs_node
def test_runtime_usage_failure_exits_2(tmp_path):
    result = subprocess.run([_NODE, str(GATE)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "usage:" in result.stderr  # FW quality-gate-test.js message assert (C-FIX-9 F4)
