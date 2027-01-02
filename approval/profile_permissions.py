"""Owner-selected behavior for the active profile. Never cache across profile changes."""
import json
import os
import sys
import tempfile
from pathlib import Path

FILE = "permission-mode.json"
SETUP_REQUIRED = "Permission selection required. Ask the profile owner to run hermes setup permissions locally."
WIZARD_ONLY = "Only the local owner can change permissions. Run hermes setup permissions."
MODES = {
    "read": ("Read", "Inspect files only. No writes, commands or external tools."),
    "manual": ("Manual", "Ask before risky actions using standard Hermes approvals."),
    "smart": ("Smart", "Hermes reviews risky actions and escalates uncertainty."),
    "autonomous": ("Autonomous", "Smart approvals plus autonomous routine choices and folder safeguards."),
    "yolo": ("YOLO", "Skip normal approval prompts across this profile. Hard blocks and folder rules remain."),
}
NATIVE = {"read": "manual", "manual": "manual", "smart": "smart", "autonomous": "smart", "yolo": "off"}
_enrolled_profiles: set[Path] = set()

READ_TOOLS = frozenset({"read_file", "search_files", "clarify", "tool_search", "tool_describe"})


def location(profile_home=None):
    from hermes_constants import get_hermes_home
    return Path(get_hermes_home() if profile_home is None else profile_home) / FILE


def current_mode(profile_home=None):
    try:
        path = location(profile_home)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("version") == 1 and data.get("mode") in MODES:
            _enrolled_profiles.add(path)
            return data["mode"]
    except (OSError, ValueError, TypeError):
        pass
    return None


def selection_revoked():
    """Detect invalid choices and removal after this process enrolled the profile."""
    path = location()
    return (path in _enrolled_profiles or path.exists() or path.is_symlink()) and current_mode() is None


def save_choice(mode):
    if mode not in MODES:
        raise ValueError("Invalid permission mode")
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".permission-mode-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"version": 1, "mode": mode}, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def notice(mode):
    if mode not in MODES:
        return SETUP_REQUIRED
    label, summary = MODES[mode]
    return f"[Permissions: {label}] {summary}"


def tool_refusal(name):
    mode = current_mode()
    if mode is None and selection_revoked():
        return SETUP_REQUIRED
    if mode == "read" and name not in READ_TOOLS:
        return "Read mode only permits file inspection and clarification."
    from approval.device_control import tool_refusal as device_tool_refusal
    if refusal := device_tool_refusal(name):
        return refusal
    return None


def require_local(*, interactive=True, announce=True):
    mode = current_mode()
    if not mode and interactive and sys.stdin.isatty() and sys.stdout.isatty():
        from hermes_cli.setup import setup_permissions, is_noninteractive
        if not is_noninteractive():
            setup_permissions({})
            mode = current_mode()
    if not mode:
        print(SETUP_REQUIRED, file=sys.stderr)
        raise SystemExit(2)
    if announce:
        print(notice(mode), file=sys.stderr)
    return mode
