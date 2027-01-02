"""Polyglot Device Runtime package for GOOD-HERMES.

Provides language-agnostic native runtime discovery, cross-language protocol contract
validation, parity ledger auditing, and Blood QC/benchmark runner integration so that
GOOD-HERMES treats Python, Rust, Blood, TypeScript, Swift, C, C#, Go, and future
languages as first-class citizens.
"""

from tools.polyglot_runtime.contracts import (
    FixtureValidationReport,
    load_all_contracts,
    validate_fixtures_jsonl,
)
from tools.polyglot_runtime.doctor import run_blood_qc, run_polyglot_doctor
from tools.polyglot_runtime.registry import PolyglotRuntimeRegistry, RuntimeSpec

__all__ = [
    "FixtureValidationReport",
    "PolyglotRuntimeRegistry",
    "RuntimeSpec",
    "load_all_contracts",
    "run_blood_qc",
    "run_polyglot_doctor",
    "validate_fixtures_jsonl",
]
