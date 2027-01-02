"""Optional per-profile restriction layer. Native Hermes approvals still run."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .core import canonicalize_path

_ENGINE = Path(__file__).resolve().parent / "engine" / "hermes.js"
_FAILURE = "Folder policy unavailable. Operation blocked."


def _node_binary(search):
    node = shutil.which("node.exe" if os.name == "nt" else "node", path=search)
    if node is None:
        # A portable payload ships Node in the PM store, outside the system PATH.
        # This lookup only reads installed facts and never installs dependencies.
        from pm import installed_package

        installed = installed_package("node")
        node = str(installed.binary) if installed and installed.binary else None
    if node and Path(node).is_absolute() and Path(node).resolve().parent != Path.cwd():
        return node
    return None


def check(tool, targets, command="", *, host=None, questions=None):
    """Return a refusal or None. Defer target resolution until the profile opts in."""
    from hermes_constants import get_hermes_home

    try:
        from approval.device_control import (
            DEVICE_WIZARD_ONLY,
            FILE as DEVICE_FILE,
            location as device_control_location,
        )
        from approval.profile_permissions import (
            FILE, SETUP_REQUIRED, WIZARD_ONLY, current_mode, selection_revoked,
        )
        # Unconditional tamper guard: models can NEVER modify device-control.json or invoke
        # `hermes setup device`, even when folder-permissions.json / permission-mode.json are absent.
        device_control_path = device_control_location().resolve()
        if tool in {"edit_file", "write_file", "patch"}:
            raw_targets = [str(p) for p in (targets() if callable(targets) else targets)]
            for raw_p in raw_targets:
                if not raw_p:
                    continue
                if Path(raw_p).name.lower() == DEVICE_FILE or Path(raw_p).resolve() == device_control_path:
                    return DEVICE_WIZARD_ONLY
        if tool == "run_command":
            cmd_low = (command or "").lower()
            if DEVICE_FILE in cmd_low or "setup device" in cmd_low:
                return DEVICE_WIZARD_ONLY

        mode = current_mode()
        if mode is None and selection_revoked():
            return SETUP_REQUIRED
        if mode == "read" and tool not in {"read_file", "ask_question"}:
            return "Read mode does not allow commands or edits."
        if mode in {"read", "manual", "smart"} and tool == "ask_question":
            return None
        config = get_hermes_home() / "folder-permissions.json"
        try:
            config.lstat()
            present = True
        except FileNotFoundError:
            present = False
        if not present and not mode:
            return None
        if present and (not config.is_file() or config.is_symlink()):
            return _FAILURE
        if host and not host():
            return None
        from approval.context import get_current_session_key

        paths = [str(p) for p in (targets() if callable(targets) else targets)]
        if tool != "ask_question" and (not paths or any(not canonicalize_path(p) for p in paths)):
            return _FAILURE
        # Ignore the current directory and relative PATH entries on Windows.
        search = os.pathsep.join(
            part for part in os.get_exec_path()
            if os.path.isabs(part) and Path(part).resolve() != Path.cwd()
        )
        if tool in {"edit_file", "write_file"}:
            controls = {config.resolve(), (config.parent / FILE).resolve()}
            if any(Path(p).resolve() in controls for p in paths):
                return WIZARD_ONLY
        if tool == "run_command" and any(name in command.lower() for name in (FILE, config.name)):
            return WIZARD_ONLY
        node = _node_binary(search)
        if not node:
            return _FAILURE
        request = dict(configPath=str(config), session=get_current_session_key(default=""),
                       tool=tool, targets=paths, command=command, questions=questions, builtin=not present)
        # No shell, inherited NODE_OPTIONS or secrets. Keep host path variables for native resolution.
        env = {k: v for k, v in os.environ.items() if k.upper() in {
            "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE",
        }}
        result = subprocess.run(
            [node, str(_ENGINE)], cwd=_ENGINE.parent, env=env, input=json.dumps(request),
            capture_output=True, text=True, encoding="utf-8", timeout=4, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        if result == "routine" and tool == "ask_question":
            return "Decide this routine choice within existing permissions. No consent was granted."
        if result == "allow":
            return None
        if result == "approval-required":
            return "Folder policy requires explicit approval. Review folder-permissions.json."
        if result == "deny":
            return "Folder policy denied this operation."
        return _FAILURE
    except Exception:
        return _FAILURE
