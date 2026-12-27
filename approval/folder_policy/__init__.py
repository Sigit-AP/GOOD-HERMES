"""Optional per-profile restriction layer. Native Hermes approvals still run."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .core import canonicalize_path

_ENGINE = Path(__file__).resolve().parent / "engine" / "hermes.js"
_FAILURE = "Folder policy unavailable. Operation blocked."


def check(tool, targets, command="", *, host=None, questions=None):
    """Return a refusal or None. Defer target resolution until the profile opts in."""
    from hermes_constants import get_hermes_home

    try:
        config = get_hermes_home() / "folder-permissions.json"
        try:
            config.lstat()
        except FileNotFoundError:
            return None
        if not config.is_file() or config.is_symlink():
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
        node = shutil.which("node.exe" if os.name == "nt" else "node", path=search)
        if not node or not Path(node).is_absolute() or Path(node).resolve().parent == Path.cwd():
            return _FAILURE
        request = dict(configPath=str(config), session=get_current_session_key(default=""),
                       tool=tool, targets=paths, command=command, questions=questions)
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
