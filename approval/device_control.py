"""Owner-only Setup Wizard gate for GOOD-HERMES device control (`computer_use` + openSkydive polyglot).

Security invariant:
- Device control is DISABLED by default (fail-closed) on every profile.
- ONLY the local owner running the interactive Setup Wizard (`hermes setup device` or `hermes setup`)
  may enable or disable device control.
- AI models, slash commands, config.set RPCs, environment variables, and file/terminal tools
  MUST NEVER enable, disable, or self-authorize device control.
- Never cache across profile changes (`get_hermes_home()` is resolved per call).
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

FILE = "device-control.json"
DEVICE_SETUP_REQUIRED = (
    "Device control is disabled for this profile. Ask the local owner to enable it via "
    "the interactive setup wizard: hermes setup device"
)
DEVICE_WIZARD_ONLY = (
    "Only the local owner can enable or disable device control via the interactive setup wizard "
    "(hermes setup device). Models cannot enable, disable, or self-authorize device control."
)

DEVICE_CONTROL_TOOLS: frozenset[str] = frozenset({
    "computer_use",
    "computer_use_plan",
    "computer_use_instant",
    "computer_use_locate",
    "computer_use_watch_click",
})

_enrolled_profiles: set[Path] = set()


def location(profile_home: Optional[Path] = None) -> Path:
    from hermes_constants import get_hermes_home

    base = get_hermes_home() if profile_home is None else profile_home
    return Path(base) / FILE


def current_state(profile_home: Optional[Path] = None) -> Optional[bool]:
    """Return True/False when a valid wizard-saved choice exists, else None (treated as disabled)."""
    try:
        path = location(profile_home)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if (
            isinstance(data, dict)
            and data.get("version") == 1
            and data.get("source") == "wizard"
            and isinstance(data.get("enabled"), bool)
        ):
            _enrolled_profiles.add(path)
            return data["enabled"]
    except (OSError, ValueError, TypeError):
        pass
    return None


def is_enabled(profile_home: Optional[Path] = None) -> bool:
    """Fail-closed: True ONLY when explicitly enabled by the local owner through the setup wizard."""
    return current_state(profile_home) is True


def state_revoked(profile_home: Optional[Path] = None) -> bool:
    """Detect tampering, symlink replacement, or corruption after profile enrollment."""
    path = location(profile_home)
    return (path in _enrolled_profiles or path.exists() or path.is_symlink()) and current_state(profile_home) is None


def save_choice(enabled: bool, *, profile_home: Optional[Path] = None) -> bool:
    """Persist an owner-confirmed wizard choice atomically (fsync + atomic replace)."""
    if not isinstance(enabled, bool):
        raise ValueError("Device control choice must be a boolean (True or False)")
    path = location(profile_home)
    if path.is_symlink():
        raise ValueError("Refusing to write through symlinked device-control.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".device-control-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "enabled": enabled, "source": "wizard"}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return enabled


def notice(enabled: Optional[bool] = None) -> str:
    state = is_enabled() if enabled is None else bool(enabled)
    if state:
        return (
            "[Device Control: Enabled] Desktop & openSkydive polyglot device tools are enabled "
            "(owner wizard opt-in; toggle only via 'hermes setup device')."
        )
    return (
        "[Device Control: Disabled] Desktop & openSkydive polyglot device tools are OFF by default. "
        "Only the local owner can enable or disable them via 'hermes setup device'."
    )


def tool_refusal(name: str, *, profile_home: Optional[Path] = None) -> Optional[str]:
    """Refuse any device-control tool unless explicitly enabled via the setup wizard."""
    if name in DEVICE_CONTROL_TOOLS and not is_enabled(profile_home):
        return DEVICE_SETUP_REQUIRED
    return None
