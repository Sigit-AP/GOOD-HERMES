"""Cross-language protocol contract loader and validator for GOOD-HERMES device OS."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_DIRS = frozenset({"event", "command"})


@dataclass(frozen=True)
class FixtureValidationReport:
    ok: bool
    total_lines: int
    event_count: int
    command_count: int
    event_types: tuple[str, ...] = ()
    command_types: tuple[str, ...] = ()
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "total_lines": self.total_lines,
            "event_count": self.event_count,
            "command_count": self.command_count,
            "event_types": list(self.event_types),
            "command_types": list(self.command_types),
            "errors": list(self.errors),
        }


def validate_fixtures_jsonl(path: Path) -> FixtureValidationReport:
    """Validate every line of ``protocol/device/fixtures.jsonl``."""
    errors: list[str] = []
    event_count = 0
    command_count = 0
    event_types: set[str] = set()
    command_types: set[str] = set()
    total_lines = 0

    if not path.is_file():
        return FixtureValidationReport(
            ok=False,
            total_lines=0,
            event_count=0,
            command_count=0,
            errors=[f"Missing fixtures file: {path}"],
        )

    raw_lines = path.read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(raw_lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        total_lines += 1
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            errors.append(f"line {idx}: invalid JSON ({exc})")
            continue
        if not isinstance(obj, dict):
            errors.append(f"line {idx}: expected JSON object")
            continue
        direction = obj.get("dir")
        msg_type = obj.get("type")
        if direction not in VALID_DIRS:
            errors.append(f"line {idx}: invalid dir={direction!r}")
            continue
        if not isinstance(msg_type, str) or not msg_type.strip():
            errors.append(f"line {idx}: missing non-empty 'type'")
            continue
        if direction == "event":
            event_count += 1
            event_types.add(msg_type)
        else:
            command_count += 1
            command_types.add(msg_type)

    return FixtureValidationReport(
        ok=len(errors) == 0 and total_lines > 0,
        total_lines=total_lines,
        event_count=event_count,
        command_count=command_count,
        event_types=tuple(sorted(event_types)),
        command_types=tuple(sorted(command_types)),
        errors=errors,
    )


def load_all_contracts(repo_root: Path) -> dict[str, Any]:
    """Load all cross-language device protocol contracts from ``protocol/device/``."""
    proto_dir = repo_root / "protocol" / "device"
    timers = json.loads((proto_dir / "timers.json").read_text(encoding="utf-8"))
    voice_intent_tool = json.loads((proto_dir / "voice_intent_tool.json").read_text(encoding="utf-8"))
    voice_chat_addresses = json.loads((proto_dir / "voice_chat_addresses.json").read_text(encoding="utf-8"))
    polyglot_manifest = json.loads((proto_dir / "polyglot_manifest.json").read_text(encoding="utf-8"))
    fixtures = validate_fixtures_jsonl(proto_dir / "fixtures.jsonl")
    return {
        "timers": timers,
        "voice_intent_tool": voice_intent_tool,
        "voice_chat_addresses": voice_chat_addresses,
        "polyglot_manifest": polyglot_manifest,
        "fixtures": fixtures.to_dict(),
    }
