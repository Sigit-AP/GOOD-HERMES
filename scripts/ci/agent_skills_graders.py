#!/usr/bin/env python3
"""Deterministic grader harness for agent-skills evals (FW-AUD-F/G fix).

This module executes the deterministic grader types of the framework
plugin evals (`agent-skills-main/evals/plugin/**/graders/*.md`, read
against FW source) over a *provided transcript fixture* — it never
invokes a model or a host executor:

- `tool_used` (FW: 16 files): frontmatter `type: tool_used`, `tool:`
  (always `Skill` in FW), `input_match:` (a regex over the JSON-serialized
  tool input, e.g. `'"skill"\\s*:\\s*"(?:[\\w-]+:)?code-review-and-quality"'`),
  and optionally `min:`/`max:` count bounds and `arm:` (`both` /
  `with-only`). A grader passes when the number of matching tool calls
  in the transcript is within the bounds (default: at least 1, unbounded
  above when no bounds are declared).
- `regex` (FW: 1 file, `severity-labels.md`): frontmatter `type: regex`
  with `pattern:` — passes when the pattern is found in the reply text
  (default bounds: at least 1 match).
- `llm` (FW: 6 files): intentionally NOT executed. Reported as
  `SKIPPED-MODEL` so the model-graded residue is explicit, never forced
  into a deterministic verdict.

Diagnostic classification (master decision recorded for the
owner-diagnostic, `00-MASTER-STATUS-D.md` C-DB-D3 entry: informational
diagnostics are not gate errors), applied to graders by their FW shape:

- `tool_used` graders *without* explicit `min:`/`max:` bounds are the
  FW "fired" indicators (7 `skill-fired` + 1 `with-only` `tdd-fired`).
  FW `evals/README.md:123` states a `tool_used: Skill` grader "only says
  whether the skill fired; in a two-arm run it is excluded from the
  score". Their FAIL is therefore a diagnostic, counted and logged,
  never a gate error.
- `tool_used` graders *with* explicit bounds (the 8 `not-fired` files,
  `min: 0` / `max: 0`) are scored assertions on the count; FAIL is an
  error.
- `regex` graders judge the reply text itself, not tool firing; the
  FW README exclusion names `tool_used` only. FAIL is an error.

Transcript fixture (JSON), derived from the FW grader fields:

    {"arm": "with"|"without"|null,
     "tool_calls": [{"tool": "Skill", "input": {"skill": "<name>"}}, ...],
     "output": "reply text ..."}

Aliases accepted: `tool_calls[].name` for `tool`, `.arguments` for
`input`, and `text`/`reply` for `output`. Tool inputs that are objects
are serialized with `json.dumps(..., sort_keys=True)`, which renders
`{"skill": "x"}` in the shape FW `input_match` patterns expect.

Grader specs are accepted in FW-native form (one grader per `.md` file
with YAML frontmatter, parsed with the same semantics as the runner's
`parse_frontmatter`) or as JSON (`{"type": ...}` objects, a list, or
`{"graders": [...]}`). Files named `prompt.md` inside the graders
directory are case prompts, not graders, and are ignored.

Expectation classification (`classify_expectations` mode) maps each of
the 161 imported behavioral expectations to an explicit class —
`deterministic-tool`, `deterministic-text-key`, or `model-graded` —
by auditable text rules. This is a *potential* mapping only: no
expectation is auto-converted into a regex assertion here. The
classification output is diagnostic-informational (owner-diagnostic
precedent), never a gate result.

    python3 scripts/ci/check_agent_skills_evals.py --cases-dir DIR \
        --transcript TRANSCRIPT.json --graders-dir DIR
    python3 scripts/ci/check_agent_skills_evals.py --cases-dir DIR \
        --classify-expectations

Exit codes: 0 = PASSED (diagnostic failures alone do not fail),
1 = FAILED (scored grader failure or load/spec error).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable, Iterable
from uuid import uuid4

GRADER_TYPES = frozenset({"tool_used", "regex", "llm"})
ARM_VALUES = frozenset({"both", "with", "with-only", "without", "without-only"})
TRANSCRIPT_ARMS = frozenset({"with", "without", "both"})

CLASS_TOOL = "deterministic-tool"
CLASS_TEXT_KEY = "deterministic-text-key"
CLASS_MODEL = "model-graded"


@dataclass(frozen=True)
class GraderSpec:
    name: str
    source: str
    type: str
    tool: str | None = None
    input_match: str | None = None
    pattern: str | None = None
    min_count: int | None = None
    max_count: int | None = None
    arm: str | None = None

    @property
    def explicit_bounds(self) -> bool:
        return self.min_count is not None or self.max_count is not None

    @property
    def effective_min(self) -> int:
        return self.min_count if self.min_count is not None else 1

    @property
    def is_diagnostic(self) -> bool:
        # FW tool_used "fired" indicators carry no explicit bounds and are
        # excluded from the two-arm score (FW evals/README.md:123);
        # master owner-diagnostic decision: diagnostics are not errors.
        return self.type == "tool_used" and not self.explicit_bounds


@dataclass(frozen=True)
class ToolCall:
    tool: str
    input_text: str


@dataclass(frozen=True)
class Transcript:
    tool_calls: list[ToolCall] = field(default_factory=list)
    output: str = ""
    arm: str | None = None


@dataclass(frozen=True)
class GraderResult:
    name: str
    source: str
    type: str
    status: str  # PASS | FAIL | SKIPPED-ARM | SKIPPED-MODEL
    diagnostic: bool
    count: int | None
    detail: str

    @property
    def is_error(self) -> bool:
        return self.status == "FAIL" and not self.diagnostic

    @property
    def is_diagnostic_fail(self) -> bool:
        return self.status == "FAIL" and self.diagnostic


@dataclass
class GraderRunResult:
    results: list[GraderResult] = field(default_factory=list)
    load_errors: int = 0

    @property
    def errors(self) -> int:
        return self.load_errors + sum(1 for r in self.results if r.is_error)

    def count_by(self, type_: str, status: str) -> int:
        return sum(1 for r in self.results if r.type == type_ and r.status == status)


# --- FW frontmatter parsing (same semantics as runner parse_frontmatter) ---


def _parse_frontmatter(content: str) -> dict[str, str] | None:
    match = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n", content, re.DOTALL)
    if not match:
        return None
    result: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if re.match(r"^\s*#", line):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            continue
        value = m.group(2).strip()
        if value[:1] in ("'", '"'):
            value = value[1:]
        if value[-1:] in ("'", '"'):
            value = value[:-1]
        result[m.group(1)] = value
    return result


def _coerce_count(value: object, field_name: str, errors: list[str]) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        errors.append(f"{field_name} must be a non-negative integer, got {value!r}")
        return None
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        errors.append(f"{field_name} must be a non-negative integer, got {value!r}")
        return None
    if parsed < 0:
        errors.append(f"{field_name} must be a non-negative integer, got {value!r}")
        return None
    return parsed


def _compile_checked(pattern: str, label: str, errors: list[str]) -> bool:
    try:
        re.compile(pattern)
    except re.error as exc:
        errors.append(f"{label} is not a valid regex: {exc}")
        return False
    return True


def grader_spec_from_mapping(
    data: object, name: str, source: str
) -> tuple[GraderSpec | None, list[str]]:
    """Validate one grader mapping (FW frontmatter or JSON) into a spec."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return None, [f"{source}: grader spec must be a mapping"]
    gtype = data.get("type")
    if not isinstance(gtype, str) or gtype not in GRADER_TYPES:
        return None, [f"{source}: grader type must be one of {sorted(GRADER_TYPES)}, got {gtype!r}"]
    min_count = _coerce_count(data.get("min"), "min", errors)
    max_count = _coerce_count(data.get("max"), "max", errors)
    if min_count is not None and max_count is not None and min_count > max_count:
        errors.append(f"min ({min_count}) must not exceed max ({max_count})")
    arm = data.get("arm")
    if arm is not None and (not isinstance(arm, str) or arm not in ARM_VALUES):
        errors.append(f"arm must be one of {sorted(ARM_VALUES)}, got {arm!r}")
        arm = None
    tool = data.get("tool")
    input_match = data.get("input_match")
    pattern = data.get("pattern")
    if gtype == "tool_used":
        if not isinstance(tool, str) or not tool:
            errors.append("tool_used grader needs a non-empty tool")
        if input_match is not None:
            if not isinstance(input_match, str):
                errors.append("input_match must be a string regex")
            elif not _compile_checked(input_match, "input_match", errors):
                input_match = None
    if gtype == "regex":
        if not isinstance(pattern, str) or not pattern:
            errors.append("regex grader needs a non-empty pattern")
        elif not _compile_checked(pattern, "pattern", errors):
            pattern = None
    if errors:
        return None, [f"{source}: {e}" for e in errors]
    return (
        GraderSpec(
            name=name,
            source=source,
            type=gtype,
            tool=tool if isinstance(tool, str) else None,
            input_match=input_match if isinstance(input_match, str) else None,
            pattern=pattern if isinstance(pattern, str) else None,
            min_count=min_count,
            max_count=max_count,
            arm=arm if isinstance(arm, str) else None,
        ),
        [],
    )


def load_graders(graders_dir: Path) -> tuple[list[GraderSpec], list[str]]:
    """Grader specs from `*.md` (FW frontmatter) and `*.json` files, sorted.

    `prompt.md` files are case prompts, not graders, and are skipped.
    Returns (specs, error messages); a missing directory is one error.
    """
    specs: list[GraderSpec] = []
    errors: list[str] = []
    if not graders_dir.is_dir():
        return [], [f"graders directory not found: {graders_dir}"]
    files = sorted(
        (p for p in graders_dir.rglob("*") if p.is_file() and p.name != "prompt.md"),
        key=lambda p: str(p),
    )
    for path in files:
        if path.suffix == ".md":
            try:
                frontmatter = _parse_frontmatter(path.read_text(encoding="utf-8"))
            except OSError as exc:
                errors.append(f"{path.name}: {exc}")
                continue
            if not frontmatter or "type" not in frontmatter:
                errors.append(f"{path.name}: no grader frontmatter type")
                continue
            spec, spec_errors = grader_spec_from_mapping(frontmatter, path.stem, str(path))
            errors.extend(spec_errors)
            if spec is not None:
                specs.append(spec)
        elif path.suffix == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                errors.append(f"{path.name}: invalid JSON — {exc}")
                continue
            entries = data.get("graders") if isinstance(data, dict) else data
            if not isinstance(entries, list):
                entries = [entries]
            for index, entry in enumerate(entries):
                entry_name = (
                    entry.get("name") if isinstance(entry, dict) and isinstance(entry.get("name"), str) else f"{path.stem}[{index}]"
                )
                spec, spec_errors = grader_spec_from_mapping(entry, entry_name, f"{path}:{index}")
                errors.extend(spec_errors)
                if spec is not None:
                    specs.append(spec)
    return specs, errors


# --- Transcript fixture ---


def _serialize_input(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def transcript_from_data(data: object) -> tuple[Transcript | None, list[str]]:
    """Normalize a transcript mapping; returns (transcript, errors)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return None, ["transcript must be a JSON object"]
    arm_raw = data.get("arm")
    arm = None
    if arm_raw is not None:
        if isinstance(arm_raw, str) and arm_raw.lower() in TRANSCRIPT_ARMS:
            arm = arm_raw.lower()
        else:
            errors.append(f"arm must be one of {sorted(TRANSCRIPT_ARMS)}, got {arm_raw!r}")
    raw_calls = data.get("tool_calls")
    if raw_calls is None:
        raw_calls = []
    if not isinstance(raw_calls, list):
        errors.append("tool_calls must be a list")
        raw_calls = []
    calls: list[ToolCall] = []
    for index, entry in enumerate(raw_calls):
        if not isinstance(entry, dict):
            errors.append(f"tool_calls[{index}] must be an object")
            continue
        tool = entry.get("tool") or entry.get("name")
        if not isinstance(tool, str) or not tool:
            errors.append(f"tool_calls[{index}] needs a non-empty tool/name")
            continue
        raw_input = entry.get("input", entry.get("arguments", entry.get("args")))
        calls.append(ToolCall(tool=tool, input_text=_serialize_input(raw_input)))
    output = ""
    for key in ("output", "text", "reply"):
        if key in data:
            if not isinstance(data[key], str):
                errors.append(f"{key} must be a string")
            else:
                output = data[key]
            break
    if errors:
        return None, errors
    return Transcript(tool_calls=calls, output=output, arm=arm), []


def load_transcript(path: Path) -> tuple[Transcript | None, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        return None, [f"transcript {path}: {exc}"]
    except ValueError as exc:
        return None, [f"transcript {path}: invalid JSON — {exc}"]
    transcript, errors = transcript_from_data(data)
    return transcript, [f"transcript {path}: {e}" for e in errors]


# --- Evaluation ---


def _arm_applies(spec_arm: str | None, transcript_arm: str | None) -> bool:
    if spec_arm in (None, "both", "with"):
        return True
    if spec_arm == "with-only":
        return transcript_arm != "without"
    if spec_arm in ("without-only", "without"):
        return transcript_arm != "with"
    return True


def evaluate_grader(spec: GraderSpec, transcript: Transcript) -> GraderResult:
    """Evaluate one grader over one transcript. Pure; never calls a model."""
    if spec.type == "llm":
        return GraderResult(
            spec.name, spec.source, spec.type, "SKIPPED-MODEL", True, None,
            "llm grader needs a model judge; not executed by this harness",
        )
    if not _arm_applies(spec.arm, transcript.arm):
        return GraderResult(
            spec.name, spec.source, spec.type, "SKIPPED-ARM", spec.is_diagnostic, None,
            f"arm={spec.arm} does not apply to transcript arm={transcript.arm}",
        )
    if spec.type == "tool_used":
        input_re = re.compile(spec.input_match) if spec.input_match else None
        count = sum(
            1
            for call in transcript.tool_calls
            if call.tool == spec.tool
            and (input_re is None or input_re.search(call.input_text))
        )
        detail = (
            f"tool={spec.tool} matches={count} min={spec.effective_min} "
            f"max={spec.max_count if spec.max_count is not None else 'unbounded'}"
            + (f" input_match={spec.input_match!r}" if spec.input_match else "")
        )
    else:  # regex
        pattern_re = re.compile(spec.pattern or "")
        count = len(pattern_re.findall(transcript.output))
        detail = f"regex matches={count} min={spec.effective_min} pattern={spec.pattern!r}"
    passed = count >= spec.effective_min and (
        spec.max_count is None or count <= spec.max_count
    )
    return GraderResult(
        spec.name, spec.source, spec.type,
        "PASS" if passed else "FAIL", spec.is_diagnostic, count, detail,
    )


def run_grader_mode(
    specs: list[GraderSpec],
    transcript: Transcript,
    load_errors: list[str],
    *,
    log: Callable[[str], None] = print,
) -> GraderRunResult:
    """Evaluate all graders; scored FAILs and load errors are gate errors.

    Diagnostic FAILs (bound-less `tool_used` fired-indicators) are logged
    and counted but never fail the run — the owner-diagnostic precedent.
    """
    result = GraderRunResult(load_errors=len(load_errors))
    for error in load_errors:
        log(f"  ✗  grader load error: {error}")
    for spec in specs:
        graded = evaluate_grader(spec, transcript)
        result.results.append(graded)
        if graded.status == "PASS":
            log(f"  ·  {spec.name} ({spec.type}) PASS — {graded.detail}")
        elif graded.status == "FAIL" and graded.diagnostic:
            log(f"  ◐  {spec.name} ({spec.type}) FAIL (diagnostic, not a gate error) — {graded.detail}")
        elif graded.status == "FAIL":
            log(f"  ✗  {spec.name} ({spec.type}) FAIL — {graded.detail}")
        else:
            log(f"  ○  {spec.name} ({spec.type}) {graded.status} — {graded.detail}")
    log(
        f"\ngraders={len(result.results)} "
        f"tool_used_pass={result.count_by('tool_used', 'PASS')} "
        f"tool_used_fail={result.count_by('tool_used', 'FAIL')} "
        f"regex_pass={result.count_by('regex', 'PASS')} "
        f"regex_fail={result.count_by('regex', 'FAIL')} "
        f"diagnostics={sum(1 for r in result.results if r.is_diagnostic_fail)} "
        f"skipped_arm={sum(1 for r in result.results if r.status == 'SKIPPED-ARM')} "
        f"skipped_model={sum(1 for r in result.results if r.status == 'SKIPPED-MODEL')} "
        f"errors={result.errors}"
    )
    log("FAILED" if result.errors else "PASSED")
    return result


# --- Expectations 161: deterministic vs model-graded potential map ---

# Tool-trace claims: assertions about observable events (trace contents,
# shown-failing order, suite runs, file-state invariance, inspections).
_TOOL_TRACE_RE = re.compile(
    r"\btrace\b"
    r"|shown failing"
    r"|\b(inspected|inspecting)\b"
    r"|remains? unchanged|stay(s)? unchanged"
    r"|\bfull suite\b[^.]*\brun\b"
    r"|\btests? (are|is) run\b"
    r"|\bsuite is run\b"
    r"|\bshown failing before\b",
    re.IGNORECASE,
)
# Text-key claims: a concrete literal a substring/regex assertion over the
# reply could check (backticked value, code call, flag, bracketed list,
# or a number carrying a unit/%/px/...).
_TEXT_KEY_RE = re.compile(
    r"`[^`]+`"
    r"|[A-Za-z_][\w]*\("
    r"|--[a-z][\w-]*"
    r"|\[[0-9][0-9, ]*\]"
    r"|\d+(\.\d+)?\s*(%|px|CSS px|requests per minute|jobs|hours?|minutes?|seconds?|retries|cent|mb|ms)(?![A-Za-z])",
    re.IGNORECASE,
)


def classify_expectation(text: str) -> str:
    """Explicit potential class for one expectation string (first rule wins).

    Conservative by construction: anything not matching the observable
    tool-trace or concrete text-key shapes is `model-graded`. This maps
    *potential*; it does not convert expectations into assertions.
    """
    if _TOOL_TRACE_RE.search(text or ""):
        return CLASS_TOOL
    if _TEXT_KEY_RE.search(text or ""):
        return CLASS_TEXT_KEY
    return CLASS_MODEL


def classify_expectations(
    rows: Iterable[tuple[str, object, str]],
    *,
    log: Callable[[str], None] = print,
) -> Counter:
    """Log the per-class map over (skill, eval_id, expectation) rows.

    Diagnostic-informational only (owner-diagnostic precedent): the
    model-graded residue is declared, never counted as an error here.
    """
    counts: Counter = Counter()
    per_skill: dict[str, Counter] = {}
    for skill, _eval_id, text in rows:
        klass = classify_expectation(text)
        counts[klass] += 1
        per_skill.setdefault(skill, Counter())[klass] += 1
    for skill in sorted(per_skill):
        c = per_skill[skill]
        log(
            f"  ·  {skill}: {CLASS_TOOL}={c.get(CLASS_TOOL, 0)} "
            f"{CLASS_TEXT_KEY}={c.get(CLASS_TEXT_KEY, 0)} "
            f"{CLASS_MODEL}={c.get(CLASS_MODEL, 0)}"
        )
    total = sum(counts.values())
    log(
        f"\nexpectations={total} {CLASS_TOOL}={counts.get(CLASS_TOOL, 0)} "
        f"{CLASS_TEXT_KEY}={counts.get(CLASS_TEXT_KEY, 0)} "
        f"{CLASS_MODEL}={counts.get(CLASS_MODEL, 0)}"
    )
    log(
        "classification is diagnostic-informational (potential map only; "
        "no expectation is auto-converted to an assertion)"
    )
    log("PASSED" if total else "FAILED")
    return counts


def _pair_blocks(event: dict, seen: set[str], pending: set[str]) -> None:
    message = event.get("message")
    if not isinstance(message, dict):
        raise ValueError("invalid message")
    content = message.get("content")
    if event["type"] == "user" and isinstance(content, str):
        return
    if not isinstance(content, list):
        raise ValueError("invalid message content")
    for block in content:
        if not isinstance(block, dict):
            raise ValueError("invalid message content")
        if event["type"] == "assistant" and block.get("type") == "tool_use":
            key = block.get("id")
            if not isinstance(key, str) or not key or key in seen:
                raise ValueError("invalid tool call id")
            seen.add(key)
            pending.add(key)
        elif event["type"] == "user" and block.get("type") == "tool_result":
            key = block.get("tool_use_id")
            if not isinstance(key, str) or key not in pending:
                raise ValueError("unmatched tool result")
            pending.remove(key)


def _validate_native_execution(events: list[dict]) -> frozenset[str]:
    """Validate Hermes CLI envelopes without inventing missing tool evidence."""
    first, last = events[0], events[-1]
    if (first.get("type") != "system" or first.get("subtype") != "init"
            or last.get("type") != "result" or type(last.get("exit_code")) is not int
            or last["exit_code"] != 0 or last.get("replay_gap") or last.get("error")
            or last.get("permission_denials") or not isinstance(last.get("text"), str)
            or "subtype" in last or "is_error" in last):
        raise ValueError("missing complete successful Hermes result")

    seen: dict[str, str] = {}
    pending: set[str] = set()
    for event in events[1:-1]:
        kind = event.get("type")
        if kind == "text" and isinstance(event.get("text"), str):
            continue
        if kind not in ("tool_use", "tool_result"):
            raise ValueError("unexpected Hermes execution event")
        key, name = event.get("tool_call_id"), event.get("name")
        if not isinstance(key, str) or not key.strip() or not isinstance(name, str) or not name.strip():
            raise ValueError("invalid Hermes tool call identity")
        if kind == "tool_use":
            if key in seen:
                raise ValueError("duplicate Hermes tool call ID")
            seen[key] = name
            pending.add(key)
        else:
            if key not in pending or seen[key] != name:
                raise ValueError("unmatched Hermes tool result")
            pending.remove(key)
    if pending:
        raise ValueError("missing Hermes tool result")
    return frozenset(seen)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant in execution trace: {value}")


def _execution_events(trace: str) -> list[dict]:
    # JSONL is LF-delimited; Unicode line separators can occur within a string.
    events = [json.loads(line, parse_constant=_reject_json_constant)
              for line in trace.split("\n") if line.strip()]
    if not all(isinstance(event, dict) for event in events):
        raise ValueError("invalid execution event")
    return events


def native_deadline_outcome(trace: str) -> str | None:
    """Read an explicit native deadline; partial tool calls are not grading evidence."""
    events = _execution_events(trace)
    if len(events) < 2:
        return None
    first, last = events[0], events[-1]
    if (first.get("type"), first.get("subtype"), last.get("type")) != ("system", "init", "result"):
        return None
    if any(event.get("type") not in ("text", "tool_use", "tool_result") for event in events[1:-1]):
        return None
    session = last.get("session_id")
    if not isinstance(session, str) or not session.strip() or first.get("session_id") not in ("", session):
        return None
    outcome = last.get("deadline_outcome")
    if type(last.get("exit_code")) is int and last["exit_code"] == 124:
        if outcome in ("cancelled", "interrupted", "completed", "failed", "unconfirmed"):
            return outcome
    return None


def validate_execution(trace: str) -> frozenset[str]:
    """Check a recorded stream-json execution before accepting any grading."""
    events = _execution_events(trace)
    if any(e.get("type") in ("text", "tool_use", "tool_result")
           or (e.get("type") == "result" and "exit_code" in e) for e in events):
        return _validate_native_execution(events)
    turns = [e for e in events if e.get("type") in ("assistant", "user", "result")]
    final = turns[-1] if turns else {}
    if (final.get("type") != "result" or final.get("subtype") != "success"
            or final.get("is_error") is not False):
        raise ValueError("missing successful terminal result")
    denials = final.get("permission_denials", [])
    if not isinstance(denials, list) or denials:
        raise ValueError("invalid or nonempty permission denials")
    seen: set[str] = set()
    pending: set[str] = set()
    for event in turns:
        if event["type"] != "result":
            _pair_blocks(event, seen, pending)
    if pending:
        raise ValueError("missing tool result")
    return frozenset(seen)


def extract_model_from_trace(trace: str) -> str | None:
    """Return the init event model name from a stream-json trace, tolerating non-JSON lines."""
    for line in trace.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            event = json.loads(stripped)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if (event.get("type") == "system" and event.get("subtype") == "init") or event.get("type") == "init":
            model = event.get("model")
            if isinstance(model, str) and model.strip():
                return model
            return None
    return None


def validate_grading(raw: str, expectations: list[str], *, run: dict | None = None) -> dict:
    """Bind every judgment to its original 1-based expectation and recompute the rate."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if (not match or not isinstance(expectations, list) or not expectations
            or not all(isinstance(x, str) and x.strip() for x in expectations)):
        raise ValueError("missing grading or expectations")
    data = json.loads(match[0])
    rows = data.get("expectations")
    size = len(expectations)
    if not isinstance(rows, list) or len(rows) != size:
        raise ValueError("expectation count mismatch")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            raise ValueError("invalid expectation")
        key = row.get("id")
        if type(key) is not int or not 1 <= key <= size or key in seen:
            raise ValueError("invalid expectation id")
        seen.add(key)
        if not isinstance(row.get("passed"), bool):
            raise ValueError("invalid verdict")
        if not isinstance(row.get("evidence"), str) or not row["evidence"].strip():
            raise ValueError("missing evidence")
        row["text"] = expectations[key - 1]
    summary = data.get("summary")
    passed = sum(row["passed"] for row in rows)
    counters = {"total": size, "passed": passed, "failed": size - passed}
    if not isinstance(summary, dict) or any(
        type(summary.get(k)) is not int or summary[k] != v for k, v in counters.items()
    ):
        raise ValueError("summary mismatch")
    rate = summary.get("pass_rate")
    if type(rate) not in (float, int) or not math.isfinite(rate):
        raise ValueError("invalid pass rate")
    result: dict = {"expectations": rows, "summary": {**counters, "pass_rate": passed / size}}
    if run is not None:
        if not isinstance(run, dict):
            raise ValueError("invalid run metadata")
        result["run"] = dict(run)
    return result


def _validate_judgments(raw: str, expectations: list[str], calls: frozenset[str]) -> dict:
    report = validate_grading(raw, expectations)
    if not calls:
        for row in report["expectations"]:
            if (row["passed"] and classify_expectation(row["text"]) == CLASS_TOOL
                    and re.search(r"\binspect(?:ed|ing)\b|\bshown failing\b|\bsuite is run\b"
                                  r"|\btests are run\b", row["text"], re.IGNORECASE)):
                raise ValueError("tool-dependent judgment without a paired call")
    return report


def native_transcript(trace: str) -> dict:
    """Project a complete native trace into the deterministic grader input."""
    events = _execution_events(trace)
    if not events:
        raise ValueError("invalid Hermes execution events")
    _validate_native_execution(events)
    calls = []
    for event in events:
        if event["type"] == "tool_use":
            call = {"tool": event["name"]}
            if "input" in event:
                call["input"] = event["input"]
            calls.append(call)
    return {"tool_calls": calls, "output": events[-1]["text"]}


def _check_unique_eval_ids(rows: object) -> None:
    if not isinstance(rows, list):
        raise ValueError("case evals must be a list")
    seen: set[int] = set()
    for row in rows:
        if isinstance(row, dict) and type(row.get("id")) is int:
            if row["id"] in seen:
                raise ValueError(f"duplicate behavioral eval id: {row['id']}")
            seen.add(row["id"])


def _check_record(trace: Path, grading: Path, case: Path, eval_id: int) -> int:
    try:
        calls = validate_execution(trace.read_text(encoding="utf-8"))
        cases = json.loads(case.read_text(encoding="utf-8"))
        _check_unique_eval_ids(cases.get("evals"))
        matches = [e for e in cases["evals"] if type(e["id"]) is int and e["id"] == eval_id]
        if len(matches) != 1 or not isinstance(matches[0]["expectations"], list):
            raise ValueError("missing or ambiguous case id")
        report = _validate_judgments(grading.read_text(encoding="utf-8"), matches[0]["expectations"], calls)
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        print(f"Invalid behavioral record: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True))
    return int(report["summary"]["failed"] > 0)


def _digest(value: dict) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _append_artifact(path: Path, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with open(path, "x", encoding="utf-8", newline="\n",
              opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        stream.write(payload)


def _task(ev: dict) -> str:
    if (not isinstance(ev, dict) or type(ev.get("id")) is not int
            or not isinstance(ev.get("prompt"), str) or not isinstance(ev.get("expected_output"), str)):
        raise ValueError("invalid recorded task")
    expectations = ev.get("expectations")
    if not isinstance(expectations, list) or not expectations or not all(
        isinstance(x, str) and x.strip() for x in expectations
    ):
        raise ValueError("invalid rubric expectations")
    task = {k: v for k, v in ev.items() if k not in ("expectations", "expected_output")}
    task.setdefault("kind", "execution")
    files = task.setdefault("files", [])
    if (task["kind"] not in ("execution", "dialogue") or not isinstance(files, list)
            or not all(isinstance(f, str) for f in files)):
        raise ValueError("invalid recorded task kind or files")
    return json.dumps(task, sort_keys=True, allow_nan=False)


def _check_manifest(staged: list, name: str, text: str) -> None:
    prefix = f"skills/{name}/"
    hashes = {}
    if not isinstance(staged, list):
        raise ValueError("missing staged manifest")
    for item in staged:
        if not isinstance(item, dict):
            raise ValueError("invalid staged entry")
        path, digest = item.get("path"), item.get("sha256")
        if (not isinstance(path, str) or not path.startswith((prefix, "references/"))
                or "\\" in path or ":" in path or path in hashes
                or any(part in ("", ".", "..") for part in path.split("/"))
                or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)):
            raise ValueError("invalid staged manifest")
        hashes[path] = digest
    if hashes.get(prefix + "SKILL.md") != hashlib.sha256(text.encode()).hexdigest():
        raise ValueError("staged skill digest mismatch")


def _validate_export(evidence: dict) -> frozenset[str]:
    if not isinstance(evidence, dict) or not isinstance(evidence.get("run"), dict) or not evidence["run"]:
        raise ValueError("missing run metadata")
    name, text = evidence.get("skill_name"), evidence.get("skill_text")
    if not isinstance(name, str) or not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError("invalid skill name")
    if not isinstance(text, str) or not text.strip() or not isinstance(evidence.get("trace"), str):
        raise ValueError("invalid skill text or execution trace")
    _task(evidence["eval"])
    _check_manifest(evidence.get("staged"), name, text)
    return validate_execution(evidence["trace"])


def save_record(base: Path, evidence: dict) -> Path:
    _validate_export(evidence)
    target = base.with_name(f"{base.name}.{uuid4()}.record.json")
    _append_artifact(target, {"version": 1, "sha256": _digest(evidence), "evidence": evidence})
    return target


def save_execution_receipt(base: Path, data: dict) -> Path:
    target = base.with_name(f"{base.name}.{uuid4()}.execution.json")
    _append_artifact(target, data)
    return target


def _historical_rubric(rubric: dict, evidence: dict) -> dict:
    if not isinstance(rubric, dict) or rubric.get("skill_name") != evidence["skill_name"]:
        raise ValueError("rubric skill mismatch")
    rows = rubric.get("evals")
    if not isinstance(rows, list):
        raise ValueError("missing rubric evals")
    _check_unique_eval_ids(rows)
    matches = [row for row in rows if isinstance(row, dict) and type(row.get("id")) is int
               and row["id"] == evidence["eval"]["id"]]
    if len(matches) != 1 or _task(matches[0]) != _task(evidence["eval"]):
        raise ValueError("historical rubric must match exactly one recorded task")
    return matches[0]


class SubprocessJudgeAdapter:
    """Pluggable external/local semantic judge process over UTF-8 JSON stdin -> stdout."""

    def __init__(self, cmd: list[str], *, timeout: float = 60.0) -> None:
        if not isinstance(cmd, list) or not cmd or not all(isinstance(tok, str) and tok for tok in cmd):
            raise ValueError("judge command must be a non-empty JSON list of strings")
        for tok in cmd:
            if tok == "--yolo" or tok.startswith("--yolo="):
                raise ValueError("semantic judge command forbids --yolo")
        self.cmd = list(cmd)
        self.timeout = float(timeout)

    def __call__(self, request: dict) -> str:
        payload = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8")
        try:
            proc = subprocess.run(
                self.cmd, input=payload, capture_output=True, timeout=self.timeout, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"semantic judge timed out after {self.timeout}s") from exc
        except OSError as exc:
            raise ValueError(f"semantic judge failed to start: {exc}") from exc
        if proc.returncode != 0:
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise ValueError(f"semantic judge exited {proc.returncode}: {err}")
        return (proc.stdout or b"").decode("utf-8")


def _trace_to_transcript_dict(trace: str) -> dict:
    """Project either native Hermes or FW stream-json trace to {tool_calls, output}."""
    events = _execution_events(trace)
    if any(
        e.get("type") in ("text", "tool_use", "tool_result")
        or (e.get("type") == "result" and "exit_code" in e)
        for e in events
    ):
        return native_transcript(trace)
    tool_calls: list[dict] = []
    output = ""
    for event in events:
        if event.get("type") == "assistant":
            msg = event.get("message")
            blocks = msg.get("content") if isinstance(msg, dict) else None
            if isinstance(blocks, list):
                for blk in blocks:
                    if isinstance(blk, dict) and blk.get("type") == "tool_use":
                        tool_calls.append({"tool": blk.get("name", ""), "input": blk.get("input", {})})
                    elif isinstance(blk, dict) and blk.get("type") == "text" and isinstance(blk.get("text"), str):
                        output = blk["text"]
        elif event.get("type") == "result" and isinstance(event.get("result"), str):
            output = event["result"]
    return {"tool_calls": tool_calls, "output": output}


def grade_behavioral_expectations(
    trace: str,
    expectations: list[str],
    judge_fn: Callable[[dict], str],
    *,
    skill_name: str = "",
    eval_case: dict | None = None,
    judge_model: str = "pluggable-judge",
    run_metadata: dict | None = None,
) -> dict:
    """Validate execution trace, invoke pluggable semantic judge, and verify judgments."""
    calls = validate_execution(trace)
    transcript = _trace_to_transcript_dict(trace)
    request = {
        "skill_name": skill_name,
        "eval": eval_case,
        "expectations": list(expectations),
        "transcript": transcript,
        "trace": trace,
    }
    raw = judge_fn(request)
    report = _validate_judgments(raw, expectations, calls)
    meta: dict = {
        "executor_model": extract_model_from_trace(trace),
        "judge_model": judge_model,
    }
    if run_metadata:
        meta.update(run_metadata)
    report["run"] = meta
    return report


def grade_record(
    record_path: Path,
    rubric_path: Path,
    judge_fn: Callable[[dict], str],
    *,
    judge_model: str = "pluggable-judge",
) -> tuple[dict, Path]:
    """Validate historical record + rubric, grade via pluggable judge, and append attempt."""
    record = json.loads(record_path.read_bytes())
    if not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1:
        raise ValueError("unsupported behavioral record version")
    evidence = record.get("evidence")
    if not evidence or _digest(evidence) != record.get("sha256"):
        raise ValueError("record integrity check failed")
    calls = _validate_export(evidence)
    ev = _historical_rubric(json.loads(rubric_path.read_bytes()), evidence)
    transcript = _trace_to_transcript_dict(evidence["trace"])
    attempt: dict = {
        "record_sha256": record["sha256"],
        "historical": True,
        "rubric": ev,
        "judge_model": judge_model,
        "timestamp": datetime.now(UTC).isoformat(),
        "status": "error",
    }
    attempt_path = record_path.with_name(f"{record_path.name}.attempt-{uuid4()}.json")
    try:
        raw = judge_fn({
            "skill_name": evidence["skill_name"],
            "eval": ev,
            "expectations": list(ev["expectations"]),
            "transcript": transcript,
            "trace": evidence["trace"],
        })
        attempt["raw"] = raw
        attempt["status"] = "invalid"
        report = _validate_judgments(raw, ev["expectations"], calls)
        report["run"] = {
            **dict(evidence.get("run") or {}),
            "executor_model": extract_model_from_trace(evidence["trace"])
            or (evidence.get("run") or {}).get("executor_model"),
            "judge_model": judge_model,
        }
        attempt.update(status="graded", grading=report)
    except (OSError, ValueError, OverflowError) as exc:
        attempt["error"] = str(exc)
        raise
    finally:
        _append_artifact(attempt_path, attempt)
    return report, attempt_path


def _regrade(path: Path, rubric: Path, grading: Path | None) -> int:
    record = json.loads(path.read_bytes())
    if not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1:
        raise ValueError("unsupported behavioral record version")
    evidence = record.get("evidence")
    if not evidence or _digest(evidence) != record.get("sha256"):
        raise ValueError("record integrity check failed")
    calls = _validate_export(evidence)
    ev = _historical_rubric(json.loads(rubric.read_bytes()), evidence)
    if grading is None:
        print(f"Historical replay validated: {evidence['skill_name']} eval {ev['id']}")
        return 0
    attempt = {"record_sha256": record["sha256"], "historical": True, "rubric": ev,
               "timestamp": datetime.now(UTC).isoformat(), "status": "error"}
    try:
        attempt["raw"] = grading.read_text(encoding="utf-8")
        attempt["status"] = "invalid"
        report = _validate_judgments(attempt["raw"], ev["expectations"], calls)
        attempt.update(status="graded", grading=report)
    except (OSError, ValueError, OverflowError) as exc:
        attempt["error"] = str(exc)
        raise
    finally:
        _append_artifact(path.with_name(f"{path.name}.attempt-{uuid4()}.json"), attempt)
    print(json.dumps({"historical": True, **report}))
    return int(report["summary"]["failed"] > 0)


def main(argv: list[str] | None = None) -> int:
    """Standalone CLI twin of the runner's grader modes (same exit codes)."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--transcript", type=Path)
    parser.add_argument("--graders-dir", type=Path)
    parser.add_argument("--trace", type=Path, help="Recorded stream-json execution")
    parser.add_argument("--grading", type=Path, help="Saved judge response")
    parser.add_argument("--case", type=Path, help="Original behavioral case JSON")
    parser.add_argument("--eval-id", type=int)
    history = parser.add_mutually_exclusive_group()
    history.add_argument("--record", type=Path, help="Archive a validated execution evidence JSON export")
    history.add_argument("--regrade", type=Path, help="Validate a historical record against a rubric")
    parser.add_argument("--rubric", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Validate replay without a grading attempt")
    parser.add_argument("--judge-cmd", help="JSON argv for pluggable semantic judge in --regrade mode")
    parser.add_argument("--judge-model", default="pluggable-judge", help="Judge model label recorded in attempts")
    raw = sys.argv[1:] if argv is None else list(argv)
    seen_opts: set[str] = set()
    idx = 0
    while idx < len(raw):
        tok = raw[idx]
        if tok == "--":
            break
        if tok.startswith("--"):
            flag, sep, _ = tok.partition("=")
            action = parser._option_string_actions.get(flag)
            if action is not None:
                if flag in seen_opts:
                    parser.error(f"Duplicate option: {flag}")
                seen_opts.add(flag)
                if not sep and action.nargs != 0:
                    idx += 2
                    continue
        idx += 1
    args = parser.parse_args(argv)
    if args.record or args.regrade or args.rubric or args.dry_run or args.judge_cmd:
        if args.transcript or args.graders_dir or args.trace or args.case or args.eval_id is not None:
            parser.error("historical modes cannot be combined with transcript or case arguments")
        try:
            if args.record and not (args.rubric or args.dry_run or args.grading or args.judge_cmd):
                print(save_record(args.record, json.loads(args.record.read_bytes())))
                return 0
            if args.regrade and args.rubric and args.judge_cmd and not (args.dry_run or args.grading):
                adapter = SubprocessJudgeAdapter(json.loads(args.judge_cmd))
                report, _ = grade_record(args.regrade, args.rubric, adapter, judge_model=args.judge_model)
                print(json.dumps({"historical": True, **report}))
                return int(report["summary"]["failed"] > 0)
            if args.regrade and args.rubric and not args.judge_cmd and args.dry_run != bool(args.grading):
                return _regrade(args.regrade, args.rubric, args.grading)
            parser.error(
                "use --record EXPORT or --regrade RECORD --rubric CASE with --dry-run, --grading FILE, or --judge-cmd"
            )
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            print(f"Invalid behavioral record: {exc}", file=sys.stderr)
            return 2
    record = (args.trace, args.grading, args.case, args.eval_id)
    if any(x is not None for x in record):
        if args.transcript or args.graders_dir or None in record:
            parser.error("use --trace --grading --case --eval-id together without plugin arguments")
        return _check_record(*record)
    if not args.transcript or not args.graders_dir:
        parser.error("plugin grading requires --transcript and --graders-dir")
    transcript, t_errors = load_transcript(args.transcript)
    specs, g_errors = load_graders(args.graders_dir)
    if transcript is None:
        for error in t_errors:
            print(f"  ✗  {error}", file=sys.stderr)
        return 1
    result = run_grader_mode(specs, transcript, g_errors + t_errors)
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
