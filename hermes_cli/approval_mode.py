"""Inspect the effective native approval mode."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

VALID_APPROVAL_MODES = ("manual", "smart", "off")


@dataclass(frozen=True)
class ApprovalModeResult:
    ok: bool
    mode: str
    changed: bool
    message: str


def _effective_mode() -> str:
    """Return the exact mode enforced by the terminal approval guard."""
    from approval.context import _get_approval_mode
    return _get_approval_mode()


def run_approval_mode_command(requested_mode: Optional[str]) -> ApprovalModeResult:
    from approval.profile_permissions import WIZARD_ONLY, current_mode, notice

    current = _effective_mode()
    if (requested_mode or "").strip():
        return ApprovalModeResult(False, current, False, WIZARD_ONLY)
    return ApprovalModeResult(True, current, False, notice(current_mode()))
