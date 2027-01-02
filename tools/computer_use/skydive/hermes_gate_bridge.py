"""Unified Safety Gate Bridge: merges GOOD-HERMES approvals with openSkydive's full AST, code_check, Private, Chord, Multilingual Password, and Normal/Safe gate."""

from __future__ import annotations

import ast
import re
import unicodedata
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional

from tools.computer_use.skydive import chords, code_check, gate
from tools.computer_use.skydive.scope import EveryApp, OneApp


class SafetyMode(str, Enum):
    NORMAL = "normal"
    SAFE = "safe"
    ASK_EVERY_CLICK = "ask_every_click"


SAFETY_MODE_VALUES: frozenset[str] = frozenset(m.value for m in SafetyMode)
_MODE_STRICTNESS: dict[SafetyMode, int] = {
    SafetyMode.NORMAL: 0,
    SafetyMode.SAFE: 1,
    SafetyMode.ASK_EVERY_CLICK: 2,
}


def parse_safety_mode(raw: str | SafetyMode | None, *, default: SafetyMode = SafetyMode.SAFE) -> SafetyMode:
    """Normalize a safety mode string; fail closed to *default* (`SAFE`) on unrecognized input."""
    if isinstance(raw, SafetyMode):
        return raw
    if raw is None:
        return default
    cleaned = str(raw).strip().lower()
    if cleaned in SAFETY_MODE_VALUES:
        return SafetyMode(cleaned)
    return default


def strictest_safety_mode(a: SafetyMode, b: SafetyMode) -> SafetyMode:
    return a if _MODE_STRICTNESS[a] >= _MODE_STRICTNESS[b] else b


@dataclass(frozen=True)
class UnifiedGateResult:
    decision: str  # "allow" | "confirm" | "refuse"
    reason: str = ""
    private_refusal: Optional[str] = None
    is_input_action: bool = False
    risky_chords: tuple[str, ...] = ()
    password_sensitive: bool = False


_PASSWORD_HINTS_RE = re.compile(
    r"\b(?:password|passcode|passphrase|pin|otp|secret|cvv|2fa|credential|api[_\s-]?key)\b",
    re.IGNORECASE,
)
_SECRET_TOKEN_RE = re.compile(
    r"(?:sk-(?:or-v1-|ant-|proj-)?[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z\-_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._+/=-]{12,})",
    re.IGNORECASE,
)
_EXTRA_INPUT_CALLS = (".type_text(", ".type(", ".set_value(", ".press_key(", ".key(")
_ALWAYS_CONFIRM_CHORDS = frozenset({
    "shift+delete",
    "super+shift+delete",
    "super+shift+backspace",
    "super+alt+delete",
    "super+alt+backspace",
    "super+shift+q",
    "super+alt+shift+q",
    "super+ctrl+q",
    "super+alt+escape",
    "super+alt+shift+escape",
    "super+ctrl+f4",
    "alt+f4",
    "ctrl+alt+delete",
    "super+l",
    "win+l",
})
_RAW_CHORD_RE = re.compile(
    r"\b(?:ctrl|control|alt|option|shift|super|cmd|command|win|meta)(?:[+\-](?:ctrl|control|alt|option|shift|super|cmd|command|win|meta|delete|del|backspace|f4|q|w|l|esc|escape))+\b",
    re.IGNORECASE,
)


def _detect_password_sensitive(title: str, code: str, *, sensitive: bool = False) -> bool:
    if sensitive:
        return True
    combined = unicodedata.normalize("NFKC", f"{title}\n{gate._ESCAPED.sub(' ', code)}")
    if _PASSWORD_HINTS_RE.search(combined) or _SECRET_TOKEN_RE.search(combined):
        return True
    if gate._PASSWORD_ELSEWHERE.search(combined):
        return True
    hindi = getattr(gate, "_PASSWORD_HINDI", None)
    if hindi is not None and hindi.search(combined):
        return True
    return False


def _detect_chords(code: str) -> tuple[tuple[str, ...], bool]:
    """Return (flagged_chords, always_confirm_chord)."""
    pressed = chords.read_keys(code)
    flagged: list[str] = []
    always_confirm = False

    for c in pressed.known:
        if chords.risky_chord(c) is not None or c in _ALWAYS_CONFIRM_CHORDS:
            flagged.append(c)
            if c in _ALWAYS_CONFIRM_CHORDS or "delete" in c or "backspace" in c:
                always_confirm = True

    if pressed.in_finder:
        flagged.append("finder:delete_for_good")
        always_confirm = True
    if pressed.unread:
        flagged.append("unread_computed_chord")
        always_confirm = True
    if pressed.stored:
        flagged.append("stored_press_key_ref")
        always_confirm = True

    # Catch hyphenated, alias (`del`/`esc`/`option`), or raw `.key(...)` combos missed by `.press_key`-only parsers
    for match in _RAW_CHORD_RE.finditer(code):
        raw_combo = (
            match.group(0)
            .lower()
            .replace("-", "+")
            .replace("control", "ctrl")
            .replace("option", "alt")
            .replace("command", "super")
            .replace("cmd", "super")
        )
        raw_parts = [
            "delete" if p == "del" else ("escape" if p == "esc" else p)
            for p in raw_combo.split("+")
        ]
        normalized_combo = "+".join(raw_parts)
        try:
            normalized_combo = chords.normalize_chord(normalized_combo)
        except ValueError:
            if normalized_combo not in flagged:
                flagged.append(normalized_combo)
            always_confirm = True
            continue
        if normalized_combo in _ALWAYS_CONFIRM_CHORDS or chords.risky_chord(normalized_combo) is not None:
            if normalized_combo not in flagged:
                flagged.append(normalized_combo)
            if normalized_combo in _ALWAYS_CONFIRM_CHORDS or "delete" in normalized_combo or "backspace" in normalized_combo:
                always_confirm = True

    return tuple(dict.fromkeys(flagged)), always_confirm


def evaluate_unified_step(
    *,
    title: str,
    code: str,
    safety_mode: SafetyMode = SafetyMode.NORMAL,
    private_app: Optional[str] = None,
    risky: bool = False,
    sensitive: bool = False,
    hermes_approver: Optional[Callable[[str, str], Optional[bool]]] = None,
) -> UnifiedGateResult:
    """Evaluate a desktop automation step through:
    1. Private Mode AST single-app isolation (`scope.OneApp`)
    2. Python syntax + AST allowlist (`code_check.check`) — blocks `import os`, `eval`, `open`, syntax/NUL
    3. Risky / unread / stored / Finder / hyphenated keyboard chord inspection
    4. Multilingual password / secret field sensitivity check
    5. Input vs observation detection (including `set_value`, `press_key`, `key`, `type_text`, global takeover)
    6. Normal / Safe / Ask-Every-Click policies (`gate.needs_confirmation` + explicit `risky=True`)
    7. Fail-closed GOOD-HERMES approval callback (`hermes_approver`)
    """
    scope = OneApp(private_app) if private_app else EveryApp()
    refusal = scope.refusal(code)
    if refusal is not None:
        return UnifiedGateResult(
            decision="refuse",
            reason=refusal,
            private_refusal=refusal,
            is_input_action=gate.is_input(code),
        )

    # Always parse & enforce upstream AST allowlist (`code_check.check`) so arbitrary Python never slips past.
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return UnifiedGateResult(
            decision="refuse",
            reason="Refused: invalid or unparseable step code",
            is_input_action=True,
        )

    code_violation = code_check.check(code)
    if code_violation is not None:
        return UnifiedGateResult(
            decision="refuse",
            reason=f"Refused by AST code safety check: {code_violation}",
            is_input_action=True,
        )

    input_action = gate.is_input(code) or any(tok in code for tok in _EXTRA_INPUT_CALLS)
    flagged_chords, always_confirm_chord = _detect_chords(code)
    password_sensitive = _detect_password_sensitive(title, code, sensitive=sensitive)

    # Fail-closed GOOD-HERMES approver runs for EVERY step (never bypassed by read-only short-circuit)
    if hermes_approver is not None:
        approved = hermes_approver(title, code)
        if approved is not True:
            return UnifiedGateResult(
                decision="refuse",
                reason="Refused by GOOD-HERMES approval gate",
                is_input_action=input_action,
                risky_chords=flagged_chords,
                password_sensitive=password_sensitive,
            )

    if not input_action and not flagged_chords:
        return UnifiedGateResult(
            decision="allow",
            reason="read-only observation",
            is_input_action=False,
        )

    if password_sensitive and input_action:
        return UnifiedGateResult(
            decision="confirm",
            reason="Password/secret field input requires explicit user confirmation",
            is_input_action=True,
            risky_chords=flagged_chords,
            password_sensitive=True,
        )

    if safety_mode == SafetyMode.ASK_EVERY_CLICK:
        return UnifiedGateResult(
            decision="confirm",
            reason="Ask-before-every-click mode requires explicit user confirmation",
            is_input_action=input_action,
            risky_chords=flagged_chords,
            password_sensitive=password_sensitive,
        )

    if flagged_chords and (always_confirm_chord or safety_mode == SafetyMode.SAFE):
        return UnifiedGateResult(
            decision="confirm",
            reason=f"Risky keyboard chord detected: {', '.join(flagged_chords)}",
            is_input_action=True,
            risky_chords=flagged_chords,
            password_sensitive=password_sensitive,
        )

    if risky:
        return UnifiedGateResult(
            decision="confirm",
            reason=f"Step explicitly marked risky: {title}",
            is_input_action=True,
            risky_chords=flagged_chords,
            password_sensitive=password_sensitive,
        )

    if safety_mode == SafetyMode.SAFE and (
        gate.needs_confirmation(title, code)
        or gate.risky_words(title)
        or gate.risky_words(code)
        or gate.takes_over_input(code)
    ):
        return UnifiedGateResult(
            decision="confirm",
            reason=f"Safe mode flagged risky step: {title}",
            is_input_action=True,
            risky_chords=flagged_chords,
            password_sensitive=password_sensitive,
        )

    return UnifiedGateResult(
        decision="allow",
        reason="allowed by unified gate",
        is_input_action=input_action,
        risky_chords=flagged_chords,
        password_sensitive=password_sensitive,
    )
