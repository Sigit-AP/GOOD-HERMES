"""TDD tests for GOOD-HERMES Polyglot Device Runtime Registry, Protocol Contracts, and Doctor."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_protocol_contracts_load_and_validate():
    from tools.polyglot_runtime.contracts import load_all_contracts, validate_fixtures_jsonl

    contracts = load_all_contracts(REPO_ROOT)
    assert contracts["timers"]["version"] == 1
    assert len(contracts["timers"]["timers"]) == 3
    assert contracts["voice_intent_tool"]["name"] == "intent"
    assert len(contracts["voice_intent_tool"]["kinds"]) == 11
    assert len(contracts["voice_chat_addresses"]) == 19
    assert contracts["polyglot_manifest"]["schema_version"] == 1

    fixture_report = validate_fixtures_jsonl(REPO_ROOT / "protocol" / "device" / "fixtures.jsonl")
    assert fixture_report.ok is True
    assert fixture_report.total_lines == 126
    assert fixture_report.event_count > 0
    assert fixture_report.command_count > 0
    assert fixture_report.errors == []


def test_polyglot_registry_supports_multiple_languages_and_custom_registration():
    from tools.polyglot_runtime.registry import PolyglotRuntimeRegistry, RuntimeSpec

    reg = PolyglotRuntimeRegistry.from_manifest(REPO_ROOT)
    langs = reg.list_languages()
    for required in ("blood", "rust", "python", "typescript", "csharp", "swift", "c", "go"):
        assert required in langs

    # Extensibility: any future language (e.g., zig) can be registered first-class
    zig_spec = RuntimeSpec(
        id="zig-worker",
        language="zig",
        role="custom_low_level_worker",
        binary="zig",
        version_args=("version",),
        platforms=("windows", "macos", "linux"),
        project_path="",
        required_for=("custom",),
    )
    reg.register(zig_spec)
    assert reg.get("zig-worker") == zig_spec
    assert "zig" in reg.list_languages()


def test_polyglot_doctor_reports_installed_toolchains_and_ledger_integrity():
    from tools.polyglot_runtime.doctor import run_polyglot_doctor

    report = run_polyglot_doctor(REPO_ROOT)
    assert report["schema_version"] == 1
    assert report["contracts"]["ok"] is True
    assert report["contracts"]["fixture_count"] == 126
    assert report["ledger"]["ok"] is True
    assert report["ledger"]["total_files"] == 1487
    assert report["ledger"]["dropped_functional_count"] == 0
    assert report["ledger"]["path_1_verified"] == report["ledger"]["path_1_total"]
    assert report["ledger"]["path_1_total"] == 6

    # Verify host polyglot runtimes probe structure
    runtimes_by_id = {r["id"]: r for r in report["runtimes"]}
    assert "blood" in runtimes_by_id
    assert "rust" in runtimes_by_id
    assert "python" in runtimes_by_id
    assert "typescript" in runtimes_by_id
    assert runtimes_by_id["python"]["available"] is True


def test_cli_computer_use_parser_registers_polyglot_doctor_and_qc():
    import argparse
    from hermes_cli.subcommands.computer_use import build_computer_use_parser

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd")
    build_computer_use_parser(sub)

    args_doc = parser.parse_args(["computer-use", "polyglot-doctor", "--json"])
    assert args_doc.computer_use_action == "polyglot-doctor"
    assert args_doc.json is True

    args_qc = parser.parse_args(["computer-use", "qc", "--mode", "review-qc", "--path", "1"])
    assert args_qc.computer_use_action == "qc"
    assert args_qc.mode == "review-qc"
    assert args_qc.path == 1

    # Negative: invalid path outside 1..9 must be rejected by CLI parser
    with pytest.raises(SystemExit):
        parser.parse_args(["computer-use", "qc", "--mode", "review-qc", "--path", "-1"])
    with pytest.raises(SystemExit):
        parser.parse_args(["computer-use", "qc", "--mode", "review-qc", "--path", "10"])


def test_negative_malformed_fixtures_and_corrupt_ledger(tmp_path: Path):
    from tools.polyglot_runtime.contracts import validate_fixtures_jsonl
    from tools.polyglot_runtime.doctor import _check_contracts, _check_ledger, run_blood_qc

    bad_fx = tmp_path / "fixtures.jsonl"
    bad_fx.write_text('{"dir":"invalid","type":"x"}\nnot-json\n{"dir":"event"}\n', encoding="utf-8")
    fx_res = validate_fixtures_jsonl(bad_fx)
    assert fx_res.ok is False
    assert len(fx_res.errors) == 3

    # Corrupt / DROPPED entry in ledger must fail even if header claims 0
    ledger_dir = tmp_path / "docs" / "skydive-integration"
    ledger_dir.mkdir(parents=True)
    (ledger_dir / "PARITY_LEDGER.json").write_text(
        json.dumps({
            "total_files": 1,
            "dropped_functional_count": 0,
            "entries": [{"integration_mode": "DROPPED", "global_path": 1, "status": "VERIFIED_GREEN"}],
        }),
        encoding="utf-8",
    )
    ledger_res = _check_ledger(tmp_path)
    assert ledger_res["ok"] is False
    assert ledger_res["dropped_functional_count"] >= 1

    # Missing contracts dir returns structured ok=False instead of crashing
    contracts_res = _check_contracts(tmp_path)
    assert contracts_res["ok"] is False
    assert contracts_res["errors"]

    # Invalid mode/path rejected cleanly by run_blood_qc
    assert run_blood_qc(mode="bogus", path_num=1, repo_root=REPO_ROOT) == 2
    assert run_blood_qc(mode="review-qc", path_num=0, repo_root=REPO_ROOT) == 2


def test_probe_runtime_marks_failing_binary_unavailable(monkeypatch, tmp_path: Path):
    import subprocess
    from tools.polyglot_runtime.registry import PolyglotRuntimeRegistry, RuntimeSpec

    spec = RuntimeSpec(
        id="broken-tool",
        language="broken",
        role="test",
        binary="fake-broken-bin",
        version_args=("--version",),
        platforms=("windows", "macos", "linux"),
        project_path="",
        required_for=("test",),
    )
    reg = PolyglotRuntimeRegistry()
    reg.register(spec)
    monkeypatch.setattr("shutil.which", lambda _: "/usr/bin/fake-broken-bin")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], returncode=1, stdout="", stderr="broken"),
    )
    probed = reg.probe_runtime(spec, tmp_path)
    assert probed["binary_path"] == "/usr/bin/fake-broken-bin"
    assert probed["available"] is False
