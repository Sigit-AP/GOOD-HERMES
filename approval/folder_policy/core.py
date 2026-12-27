"""Path validation for the host adapter. The bundled JS engine owns authorization."""
from __future__ import annotations

import ntpath
import os
import posixpath
import re
import sys
from typing import Any, Callable, Optional

_EXT_UNC_RE = re.compile(r"^(\\\\\?\\UNC\\|//\?/UNC/)", re.IGNORECASE)
_EXT_RE = re.compile(r"^(\\\\\?\\|//\?/|\\\\\.\\|//\./)")
_WIN_RE = re.compile(r"^[a-zA-Z]:([\\/]|$)")

RealpathFn = Callable[[str], str]


def strip_extended_prefix(raw: Any) -> str:
    """Drop surrounding quotes and Windows ``\\\\?\\`` / ``\\\\.\\`` / ``//?/UNC/`` prefixes."""
    s = str(raw or "").strip()
    s = re.sub(r"^[\"']|[\"']$", "", s)
    if not s:
        return ""
    if _EXT_UNC_RE.match(s):
        return "\\\\" + s[8:]
    if _EXT_RE.match(s):
        return s[4:]
    return s


def is_windows_style_path(p: str) -> bool:
    return bool(_WIN_RE.match(p or "")) or (p or "").startswith("\\\\")


def _realpath_safe(abs_path: str, is_win: bool, realpath_fn: RealpathFn) -> str:
    """Resolve symlinks/junctions; for a missing leaf, resolve the nearest existing ancestor."""
    mod = ntpath if is_win else posixpath
    try:
        return realpath_fn(abs_path)
    except Exception:
        pass
    tail: list[str] = []
    cur = abs_path
    for _ in range(64):
        parent = mod.dirname(cur)
        if not parent or parent == cur:
            break
        tail.insert(0, mod.basename(cur))
        cur = parent
        try:
            return mod.join(realpath_fn(cur), *tail)
        except Exception:
            continue
    return abs_path


def _strict_realpath(p: str) -> str:
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return os.path.realpath(p)


def canonicalize_path(raw_path: Any, *, resolve_symlinks: bool = False, home_dir: Optional[str] = None,
                      realpath_fn: Optional[RealpathFn] = None) -> str:
    """Return an absolute, normalized path ('' when the input is relative or empty).

    ``..`` is resolved lexically; with ``resolve_symlinks`` the host's realpath is applied only when the
    path style matches the host OS (or a custom ``realpath_fn`` is injected, e.g. in tests).
    """
    cleaned = strip_extended_prefix(raw_path)
    if not cleaned:
        return ""
    if cleaned == "~" or cleaned.startswith("~/") or cleaned.startswith("~\\"):
        home = home_dir or os.path.expanduser("~")
        if home and home != "~":
            rest = re.sub(r"^[\\/]+", "", cleaned[1:])
            if is_windows_style_path(home):
                cleaned = ntpath.join(home, rest) if rest else home
            else:
                cleaned = posixpath.join(home, rest) if rest else home
    fn = realpath_fn or _strict_realpath
    if is_windows_style_path(cleaned):
        win = cleaned.replace("/", "\\")
        if re.match(r"^[a-zA-Z]:$", win):
            win += "\\"
        resolved = ntpath.normpath(win)
        if re.match(r"^[a-zA-Z]:$", resolved):
            resolved += "\\"
        if resolve_symlinks and (realpath_fn is not None or sys.platform == "win32"):
            resolved = strip_extended_prefix(_realpath_safe(resolved, True, fn))
        if len(resolved) > 3 and resolved.endswith("\\"):
            resolved = resolved[:-1]
        return resolved.lower()
    if cleaned.startswith("/"):
        resolved = posixpath.normpath(cleaned)
        if resolved.startswith("//"):
            resolved = "/" + resolved.lstrip("/")
        if resolve_symlinks and (realpath_fn is not None or sys.platform != "win32"):
            resolved = _realpath_safe(resolved, False, fn)
        if len(resolved) > 1 and resolved.endswith("/"):
            resolved = resolved[:-1]
        return resolved
    return ""
