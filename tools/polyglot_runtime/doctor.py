"""Polyglot runtime doctor, parity ledger checker, and Blood QC runner."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

from tools.polyglot_runtime.contracts import load_all_contracts
from tools.polyglot_runtime.registry import PolyglotRuntimeRegistry


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _check_ledger(repo_root: Path) -> dict[str, Any]:
    ledger_path = repo_root / "docs" / "skydive-integration" / "PARITY_LEDGER.json"
    if not ledger_path.is_file():
        return {"ok": False, "error": f"Missing ledger: {ledger_path}"}
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"Unreadable ledger JSON: {exc}"}
    if not isinstance(data, dict):
        return {"ok": False, "error": "Ledger root must be a JSON object"}
    entries = data.get("entries", [])
    if not isinstance(entries, list):
        return {"ok": False, "error": "Ledger 'entries' must be a list"}
    header_dropped = int(data.get("dropped_functional_count", -1))
    scanned_dropped = sum(1 for e in entries if isinstance(e, dict) and e.get("integration_mode") == "DROPPED")
    path_1 = [e for e in entries if isinstance(e, dict) and e.get("global_path") == 1]
    path_1_verified = sum(1 for e in path_1 if e.get("status") == "VERIFIED_GREEN")
    verified_total = sum(1 for e in entries if isinstance(e, dict) and e.get("status") == "VERIFIED_GREEN")
    ok = (
        header_dropped == 0
        and scanned_dropped == 0
        and len(entries) == int(data.get("total_files", 0))
        and len(entries) > 0
    )
    return {
        "ok": ok,
        "total_files": len(entries),
        "verified_total": verified_total,
        "dropped_functional_count": max(header_dropped, scanned_dropped),
        "path_1_total": len(path_1),
        "path_1_verified": path_1_verified,
        "counts_by_status": data.get("counts_by_status", {}),
        "counts_by_global_path": data.get("counts_by_global_path", {}),
    }


def _check_contracts(repo_root: Path) -> dict[str, Any]:
    try:
        loaded = load_all_contracts(repo_root)
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return {
            "ok": False,
            "fixture_count": 0,
            "event_count": 0,
            "command_count": 0,
            "errors": [f"Failed to load contracts: {exc}"],
        }
    fx = loaded["fixtures"]
    timers = loaded["timers"]
    intent = loaded["voice_intent_tool"]
    addrs = loaded["voice_chat_addresses"]
    manifest = loaded["polyglot_manifest"]
    manifest_langs = {
        r.get("language") for r in manifest.get("runtimes", []) if isinstance(r, dict)
    }
    errors = list(fx.get("errors", []))
    if timers.get("version") != 1 or len(timers.get("timers", [])) < 3:
        errors.append("timers.json failed schema validation")
    if intent.get("name") != "intent" or len(intent.get("kinds", [])) != 11 or len(intent.get("examples", [])) < 30:
        errors.append("voice_intent_tool.json failed schema validation")
    if not isinstance(addrs, list) or len(addrs) < 19:
        errors.append("voice_chat_addresses.json failed schema validation")
    if manifest.get("schema_version") != 1 or len(manifest.get("runtimes", [])) < 8:
        errors.append("polyglot_manifest.json failed schema validation")
    for req_lang in ("blood", "rust", "python", "typescript"):
        if req_lang not in manifest_langs:
            errors.append(f"polyglot_manifest.json missing required language '{req_lang}'")

    ok = bool(fx.get("ok")) and len(errors) == 0
    return {
        "ok": ok,
        "fixture_count": int(fx.get("total_lines", 0)),
        "event_count": int(fx.get("event_count", 0)),
        "command_count": int(fx.get("command_count", 0)),
        "errors": errors,
    }


def run_polyglot_doctor(repo_root: Optional[Path] = None) -> dict[str, Any]:
    """Run full polyglot toolchain, protocol contract, and parity ledger health check."""
    root = (repo_root or default_repo_root()).resolve()
    try:
        registry = PolyglotRuntimeRegistry.from_manifest(root)
        runtimes = registry.probe_all(root)
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        runtimes = [{
            "id": "manifest",
            "language": "json",
            "role": "manifest_load_error",
            "available": False,
            "applicable_on_host": True,
            "version": "",
            "error": str(exc),
        }]

    contracts = _check_contracts(root)
    ledger = _check_ledger(root)
    core_langs = {"blood", "rust", "python", "typescript"}
    runtimes_ok = not any(r.get("id") == "manifest" and not r.get("available") for r in runtimes) and all(
        r.get("available") is True
        for r in runtimes
        if r.get("language") in core_langs and r.get("applicable_on_host") is True
    )
    overall_ok = bool(contracts.get("ok") and ledger.get("ok") and runtimes_ok)
    return {
        "schema_version": 1,
        "platform": sys.platform,
        "overall": "ok" if overall_ok else "degraded",
        "contracts": contracts,
        "ledger": ledger,
        "runtimes_ok": runtimes_ok,
        "runtimes": runtimes,
    }


def run_blood_qc(
    *,
    mode: str = "review-qc",
    path_num: int = 1,
    repo_root: Optional[Path] = None,
    run_bench: bool = False,
) -> int:
    """Invoke the native Blood QC/Review/Benchmark harness under ``qc/skydive-qc``."""
    if mode not in ("review-qc", "final-bench"):
        print(f"Invalid QC mode: {mode!r}", file=sys.stderr)
        return 2
    if not (1 <= int(path_num) <= 9):
        print(f"Invalid Global Path: {path_num!r} (expected 1..9)", file=sys.stderr)
        return 2
    root = (repo_root or default_repo_root()).resolve()
    qc_dir = root / "qc" / "skydive-qc"
    blood = shutil.which("blood")
    if not blood:
        print("Blood compiler ('blood') not found on PATH.", file=sys.stderr)
        return 2
    if not qc_dir.is_dir():
        print(f"Blood QC package not found at {qc_dir}", file=sys.stderr)
        return 2

    steps: list[list[str]] = [
        [blood, "check"],
        [blood, "lint"],
        [blood, "test"],
        [
            blood,
            "run",
            "--",
            "--mode",
            mode,
            "--path",
            str(path_num),
            "--repo",
            str(root),
        ],
    ]
    if run_bench or mode == "final-bench":
        steps.append([blood, "bench", "--samples", "10"])

    for cmd in steps:
        proc = subprocess.run(cmd, cwd=str(qc_dir), check=False)
        if proc.returncode != 0:
            return proc.returncode
    return 0
