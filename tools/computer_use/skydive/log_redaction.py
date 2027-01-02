"""Driver log password & secret redaction for GOOD-HERMES Skydive/openJiuwen logs.

Addresses the upstream openSkydive privacy caveat where `.computer-use/logs` stores typed
text (including passwords) in plain text. Provides:
- Deterministic in-memory scrubbing (JSON/quoted/multi-word passwords, Bearer/Basic/JWT/URL/AWS/API keys,
  plus longest-first compiled `extra_secrets` and JSON-escaped variants)
- Symlink-safe, containment-verified, durable (`fsync` + atomic `replace`) file redaction
- Incremental `(mtime_ns, size)` tracking so repeated `stop()` calls scale O(changed files), not O(all history).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Iterable

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Bearer / Basic auth headers
    (re.compile(r"\b((?:Bearer|Basic)\s+)[A-Za-z0-9._+/=-]{12,}", re.IGNORECASE), r"\1[REDACTED]"),
    # JWTs (three base64url segments starting with eyJ)
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{8,}\b"), "[REDACTED]"),
    # URL embedded credentials: scheme://user:pass@host
    (re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://[^/\s:@]+:)([^/\s@]+)(@)"), r"\1[REDACTED]\3"),
    # Common cloud/LLM/VCS API keys
    (re.compile(r"\b(sk-(?:or-v1-|ant-|proj-)?[A-Za-z0-9_\-]{12,})", re.IGNORECASE), "[REDACTED]"),
    (re.compile(r"\b(AIza[0-9A-Za-z\-_]{20,})"), "[REDACTED]"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,})"), "[REDACTED]"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "[REDACTED]"),
    # Password field arguments in Python/JSON driver logs: field="Password", text="..." or {"field":"Password","text":"..."}
    (
        re.compile(
            r'(["\']?field["\']?\s*[:=]\s*["\'][^"\']*(?:pass|pin|otp|secret|token|code)[^"\']*["\'][^\n]*?["\']?text["\']?\s*[:=]\s*["\'])((?:\\.|[^"\'\\])*)(["\'])',
            re.IGNORECASE,
        ),
        r"\1[REDACTED]\3",
    ),
    # Quoted key-value pairs (supports JSON `"password": "multi word"` and `password="a b c"`)
    (
        re.compile(
            r'(["\']?(?:password|passcode|passphrase|secret|api_key|access_token|refresh_token|token)["\']?\s*[:=]\s*)(["\'])((?:\\.|(?!\2)[^\\\n]){3,})\2',
            re.IGNORECASE,
        ),
        r"\1\2[REDACTED]\2",
    ),
    # Unquoted key=value / key:value pairs
    (
        re.compile(
            r'(["\']?(?:password|passcode|passphrase|secret|api_key|access_token|refresh_token|token)["\']?\s*[:=]\s*)([^\s"\',;}{\[\]]{3,})',
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
)

_SCRUB_CACHE: dict[Path, tuple[int, int]] = {}


def is_redaction_enabled() -> bool:
    """Redaction is ON by default in GOOD-HERMES; opt out only via HERMES_SKYDIVE_REDACT_LOGS=0."""
    raw = os.environ.get("HERMES_SKYDIVE_REDACT_LOGS", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _compile_extra_secrets(extra_secrets: Iterable[str]) -> re.Pattern[str] | None:
    variants: set[str] = set()
    for secret in extra_secrets:
        if secret and len(secret) >= 3:
            variants.add(secret)
            escaped = json.dumps(secret)[1:-1]
            if escaped != secret:
                variants.add(escaped)
    if not variants:
        return None
    ordered = sorted(variants, key=len, reverse=True)
    return re.compile("|".join(re.escape(s) for s in ordered))


def redact_driver_log_text(text: str, *, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub passwords, API keys, JWTs, URL creds, and explicit session secrets from driver log text."""
    out = text
    secret_re = _compile_extra_secrets(extra_secrets)
    if secret_re is not None:
        out = secret_re.sub("[REDACTED]", out)
    for pattern, repl in _PATTERNS:
        out = pattern.sub(repl, out)
    return out


def scrub_driver_log_file(
    path: Path,
    *,
    extra_secrets: Iterable[str] = (),
    root_dir: Path | None = None,
) -> bool:
    """Redact a single driver log file in place safely (no symlinks, containment check, fsync + atomic replace)."""
    if path.is_symlink() or not path.is_file():
        return False
    if root_dir is not None:
        try:
            if not path.resolve(strict=True).is_relative_to(root_dir.resolve(strict=True)):
                return False
        except OSError:
            return False

    original = path.read_text(encoding="utf-8", errors="replace")
    redacted = redact_driver_log_text(original, extra_secrets=extra_secrets)
    if redacted == original:
        return False

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".redacted.tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(redacted)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_path.replace(path)
        tmp_path = None
        return True
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def scrub_computer_use_logs_dir(
    logs_dir: Path | None = None,
    *,
    extra_secrets: Iterable[str] = (),
    force: bool = False,
) -> int:
    """Scrub `.log`/`.jsonl`/`.txt` files under `~/.computer-use/logs` without following symlinks.

    Skips files whose `(mtime_ns, size)` have not changed since the last clean scrub unless
    `extra_secrets` is non-empty or `force=True`.
    """
    if not is_redaction_enabled():
        return 0
    target = logs_dir or (Path.home() / ".computer-use" / "logs")
    if target.is_symlink() or not target.is_dir():
        return 0

    try:
        root_resolved = target.resolve(strict=True)
    except OSError:
        return 0

    secrets_tuple = tuple(s for s in extra_secrets if s and len(s) >= 3)
    modified = 0
    for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
        # Prune symlinked subdirectories so we never traverse outside logs_dir
        dirnames[:] = [d for d in dirnames if not (Path(dirpath) / d).is_symlink()]
        for fname in filenames:
            item = Path(dirpath) / fname
            if item.suffix.lower() not in (".log", ".jsonl", ".txt") or item.is_symlink():
                continue
            try:
                resolved = item.resolve(strict=True)
                if not resolved.is_relative_to(root_resolved):
                    continue
                st = item.stat()
            except OSError:
                continue
            sig = (st.st_mtime_ns, st.st_size)
            if not force and not secrets_tuple and _SCRUB_CACHE.get(resolved) == sig:
                continue
            if scrub_driver_log_file(item, extra_secrets=secrets_tuple, root_dir=root_resolved):
                modified += 1
            try:
                new_st = item.stat()
                _SCRUB_CACHE[resolved] = (new_st.st_mtime_ns, new_st.st_size)
            except OSError:
                pass
    return modified
