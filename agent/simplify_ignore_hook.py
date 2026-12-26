"""Native in-memory Hermes simplify-ignore hook (Wave 2 / B4 I5-I6 / GAS-H07..H08).

Block-level code protection for ``/code-simplify`` using Hermes Opsi B (B4 D4/D5):
- ``transform_tool_result(read_file)`` masks ``simplify-ignore-start`` ..
  ``simplify-ignore-end`` blocks with ``BLOCK_<sha1_8>[: <reason>]`` in the
  result returned to the model, storing the real blocks per ``(session_id,
  resolved_path)`` in memory. Disk is NEVER mutated on read, preserving
  ``tools/file_tools.py`` stale-write refusal 100%.
- ``pre_tool_call(write_file | patch)`` expands ``BLOCK_<hash>`` placeholders
  back to byte-exact original code via ``{"action": "modify", "args": ...}``,
  and blocks pre-dispatch (``{"action": "block", ...}``, ``dispatch_count == 0``)
  if the model deletes a protected placeholder.
- ``on_session_end`` / ``finalize`` clears per-session memory (``Stop`` is
  superseded by-design because zero placeholder debris ever touches disk).
- Pagination-split boundary helper (B4 I5): when a paginated ``read_file``
  slice starts or ends inside a protected block, full-file boundary analysis
  prevents protected lines from leaking across page boundaries.
- Opt-in only: nothing registers this hook by default.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

_LINE_PREFIX_RE = re.compile(r"^(\s*\d+\|)(.*)$")
_REASON_RE = re.compile(r"simplify-ignore-start:\s*(.*)$")


@dataclass(frozen=True)
class ProtectedBlock:
    """One captured simplify-ignore block with exact original bytes and metadata."""

    hash_id: str
    content: str
    prefix: str
    suffix: str
    reason: str
    start_line: int = 1
    end_line: int = 1

    @property
    def placeholder(self) -> str:
        if self.reason:
            return f"{self.prefix}BLOCK_{self.hash_id}: {self.reason}{self.suffix}"
        return f"{self.prefix}BLOCK_{self.hash_id}{self.suffix}"


@dataclass
class ExpandResult:
    """Result of expanding BLOCK_<hash> placeholders back to protected code."""

    text: str
    warnings: list[str] = field(default_factory=list)
    missing_placeholders: list[str] = field(default_factory=list)


def block_hash(content: str) -> str:
    """8-hex SHA-1 block identifier matching FW hooks/simplify-ignore.sh."""
    return hashlib.sha1(content.encode("utf-8")).hexdigest()[:8]


def _extract_reason(line: str) -> str:
    m = _REASON_RE.search(line)
    if not m:
        return ""
    reason = m.group(1)
    reason = re.sub(r"\s*\*/.*$", "", reason)
    reason = re.sub(r"\s*-->.*$", "", reason)
    return reason.strip()


def _extract_prefix_suffix(line: str) -> tuple[str, str]:
    idx = line.find("simplify-ignore-start")
    prefix = line[:idx] if idx >= 0 else ""
    suffix = ""
    if "*/" in line:
        suffix = " */"
    elif "-->" in line:
        suffix = " -->"
    return prefix, suffix


def filter_text(
    content: str,
    *,
    source_label: str = "<input>",
) -> tuple[str, dict[str, ProtectedBlock], list[str]]:
    """Replace simplify-ignore blocks with BLOCK_<hash> placeholders.

    Returns ``(filtered_text, blocks_by_hash, warnings)`` preserving trailing
    newline status byte-for-byte.
    """
    if not content:
        return content, {}, []
    has_trailing_nl = content.endswith("\n")
    raw_lines = content.splitlines()
    out_lines: list[str] = []
    blocks: dict[str, ProtectedBlock] = {}
    warnings: list[str] = []

    in_block = False
    buf_lines: list[str] = []
    prefix = ""
    suffix = ""
    reason = ""
    start_lineno = 1

    for lineno, line in enumerate(raw_lines, start=1):
        if not in_block and "simplify-ignore-start" in line:
            prefix, suffix = _extract_prefix_suffix(line)
            reason = _extract_reason(line)
            start_lineno = lineno
            if "simplify-ignore-end" in line:
                h = block_hash(line)
                blk = ProtectedBlock(
                    hash_id=h, content=line, prefix=prefix, suffix=suffix,
                    reason=reason, start_line=lineno, end_line=lineno,
                )
                blocks[h] = blk
                out_lines.append(blk.placeholder)
                prefix = suffix = reason = ""
                continue
            in_block = True
            buf_lines = [line]
            continue

        if in_block:
            buf_lines.append(line)
            if "simplify-ignore-end" in line:
                block_body = "\n".join(buf_lines)
                h = block_hash(block_body)
                blk = ProtectedBlock(
                    hash_id=h, content=block_body, prefix=prefix, suffix=suffix,
                    reason=reason, start_line=start_lineno, end_line=lineno,
                )
                blocks[h] = blk
                out_lines.append(blk.placeholder)
                in_block = False
                buf_lines = []
                prefix = suffix = reason = ""
            continue

        out_lines.append(line)

    if in_block and buf_lines:
        warnings.append(f"Warning: unclosed simplify-ignore-start in {source_label} (block not hidden)")
        out_lines.extend(buf_lines)

    if not blocks:
        return content, {}, warnings

    filtered = "\n".join(out_lines)
    if has_trailing_nl:
        filtered += "\n"
    return filtered, blocks, warnings


def _expand_line_block(line: str, blk: ProtectedBlock, warnings: list[str]) -> str:
    """Expand one ProtectedBlock occurrence on *line* (exact then 4-tier fuzzy fallback)."""
    token = f"BLOCK_{blk.hash_id}"
    if token not in line:
        return line

    exact = blk.placeholder
    if exact in line:
        line = line.replace(exact, blk.content)
        if token not in line or token in blk.content:
            return line

    if token in blk.content:
        return line

    bp_marker = blk.prefix.lstrip(" \t")
    line_indent = line[: len(line) - len(line.lstrip(" \t"))]
    trimmed_ph = (
        f"{bp_marker}{token}: {blk.reason}{blk.suffix}"
        if blk.reason
        else f"{bp_marker}{token}{blk.suffix}"
    )
    reindented = f"{line_indent}{trimmed_ph}"
    if reindented in line:
        line = line.replace(reindented, blk.content, 1)
        if token not in line:
            return line

    # Fuzzy fallback (re-indented + altered reason / altered prefix)
    warnings.append(f"Warning: placeholder {token} was modified by model, using fuzzy match")
    cur_bp = f"{line_indent}{bp_marker}" if line.startswith(f"{line_indent}{bp_marker}") else blk.prefix

    colon_marker = f"{token}:"
    if colon_marker in line:
        after_hash = line.split(colon_marker, 1)[1]
        if blk.suffix and blk.suffix in after_hash:
            mod_reason = after_hash.split(blk.suffix, 1)[0]
        else:
            mod_reason = after_hash
        candidate = f"{cur_bp}{token}:{mod_reason}{blk.suffix}"
        if candidate in line:
            line = line.replace(candidate, blk.content, 1)

    if token in line:
        cand_no_reason = f"{cur_bp}{token}{blk.suffix}"
        if cand_no_reason in line:
            line = line.replace(cand_no_reason, blk.content)

    if token in line:
        line = line.replace(token, blk.content)
    return line


def expand_text(content: str, blocks: dict[str, ProtectedBlock]) -> ExpandResult:
    """Expand all cached ``BLOCK_<hash>`` placeholders back into *content*."""
    if not blocks:
        return ExpandResult(text=content)
    has_trailing_nl = content.endswith("\n")
    lines = content.splitlines()
    warnings: list[str] = []
    out_lines: list[str] = []

    for line in lines:
        if "BLOCK_" in line:
            for blk in blocks.values():
                line = _expand_line_block(line, blk, warnings)
        out_lines.append(line)

    expanded = "\n".join(out_lines)
    if has_trailing_nl:
        expanded += "\n"

    missing: list[str] = []
    for blk in blocks.values():
        first_line = blk.content.splitlines()[0] if blk.content else ""
        token = f"BLOCK_{blk.hash_id}"
        if token not in expanded and (not first_line or first_line not in expanded):
            missing.append(blk.placeholder)
            warnings.append(f"Warning: protected block {token} was deleted by model")

    return ExpandResult(text=expanded, warnings=warnings, missing_placeholders=missing)


def _normalize_path(raw_path: str) -> str:
    try:
        return str(Path(raw_path).expanduser().resolve())
    except OSError:
        return raw_path


def _mask_numbered_read_content(
    formatted: str,
    full_blocks: dict[str, ProtectedBlock],
) -> tuple[str, bool]:
    """Mask line-numbered Hermes ``read_file`` content using full-file block spans.

    Handles both whole-file reads and paginated slices that cut across a
    ``simplify-ignore`` block boundary so protected lines never leak.
    """
    if not full_blocks:
        return formatted, False
    has_trailing_nl = formatted.endswith("\n")
    blocks_by_line: dict[int, ProtectedBlock] = {}
    for blk in full_blocks.values():
        for ln in range(blk.start_line, blk.end_line + 1):
            blocks_by_line[ln] = blk

    out_lines: list[str] = []
    emitted_blocks: set[str] = set()
    changed = False

    for raw_line in formatted.splitlines():
        m = _LINE_PREFIX_RE.match(raw_line)
        if not m:
            out_lines.append(raw_line)
            continue
        num_prefix, body = m.group(1), m.group(2)
        lineno = int(num_prefix[:-1].strip())
        blk = blocks_by_line.get(lineno)
        if blk is None:
            out_lines.append(raw_line)
            continue
        changed = True
        if blk.hash_id not in emitted_blocks:
            emitted_blocks.add(blk.hash_id)
            out_lines.append(f"{num_prefix}{blk.placeholder}")
        # Subsequent lines inside the same protected block are omitted from model view.

    masked = "\n".join(out_lines)
    if has_trailing_nl:
        masked += "\n"
    return masked, changed


class SimplifyIgnoreHook:
    """In-memory Hermes simplify-ignore lifecycle hook (B4 I5-I6)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # (session_id, normalized_path) -> dict[block_hash, ProtectedBlock]
        self._store: dict[tuple[str, str], dict[str, ProtectedBlock]] = {}

    def session_tracked_count(self, session_id: str) -> int:
        sid = session_id or ""
        with self._lock:
            return sum(1 for (s, _) in self._store if s == sid)

    def _get_blocks(self, session_id: str, path: str) -> Optional[dict[str, ProtectedBlock]]:
        key = (session_id or "", _normalize_path(path))
        with self._lock:
            blocks = self._store.get(key)
            return dict(blocks) if blocks else None

    def _set_blocks(self, session_id: str, path: str, blocks: dict[str, ProtectedBlock]) -> None:
        key = (session_id or "", _normalize_path(path))
        with self._lock:
            if blocks:
                self._store[key] = dict(blocks)
            else:
                self._store.pop(key, None)

    def on_transform_tool_result(
        self,
        *,
        tool_name: str = "",
        args: Any = None,
        result: Any = None,
        session_id: str = "",
        **kwargs: Any,
    ) -> Optional[str]:
        if tool_name != "read_file" or not isinstance(args, dict) or not isinstance(result, str):
            return None
        raw_path = args.get("path") or args.get("file_path")
        if not isinstance(raw_path, str) or not raw_path:
            return None
        try:
            payload = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(payload, dict):
            return None
        content = payload.get("content")
        if not isinstance(content, str) or not content:
            return None

        # Prefer full-file read-only boundary analysis when file exists on disk so
        # paginated slices that cut across a simplify-ignore block never leak lines.
        resolved = Path(_normalize_path(raw_path))
        full_blocks: dict[str, ProtectedBlock] = {}
        if resolved.is_file():
            try:
                disk_text = resolved.read_text(encoding="utf-8", errors="replace")
                _, full_blocks, _ = filter_text(disk_text, source_label=str(resolved))
            except OSError:
                full_blocks = {}

        if full_blocks:
            masked, changed = _mask_numbered_read_content(content, full_blocks)
            self._set_blocks(session_id, raw_path, full_blocks)
            if changed:
                payload["content"] = masked
                return json.dumps(payload, ensure_ascii=False)
            return None

        # Fallback if file isn't readable locally: parse directly from content.
        filtered, inline_blocks, _ = filter_text(content, source_label=raw_path)
        if not inline_blocks:
            return None
        self._set_blocks(session_id, raw_path, inline_blocks)
        payload["content"] = filtered
        return json.dumps(payload, ensure_ascii=False)

    def on_pre_tool_call(
        self,
        *,
        tool_name: str = "",
        args: Any = None,
        session_id: str = "",
        **kwargs: Any,
    ) -> Optional[dict[str, Any]]:
        if tool_name not in {"write_file", "patch"} or not isinstance(args, dict):
            return None
        raw_path = args.get("path") or args.get("file_path")
        if not isinstance(raw_path, str) or not raw_path:
            return None
        blocks = self._get_blocks(session_id, raw_path)
        if not blocks:
            return None

        if tool_name == "write_file":
            content = args.get("content")
            if not isinstance(content, str):
                return None
            exp = expand_text(content, blocks)
            if exp.missing_placeholders:
                names = ", ".join(exp.missing_placeholders)
                return {
                    "action": "block",
                    "message": (
                        f"Protected simplify-ignore placeholder(s) missing: {names}. "
                        "Restore the placeholder(s) before writing."
                    ),
                }
            if exp.text != content:
                return {"action": "modify", "args": {"content": exp.text}}
            return None

        # patch (replace mode: old_string / new_string)
        old_str = args.get("old_string")
        new_str = args.get("new_string")
        if isinstance(old_str, str) and isinstance(new_str, str):
            # Block if a placeholder present in old_string is dropped from new_string
            dropped: list[str] = []
            for blk in blocks.values():
                token = f"BLOCK_{blk.hash_id}"
                if token in old_str and token not in new_str:
                    first_line = blk.content.splitlines()[0] if blk.content else ""
                    if not first_line or first_line not in new_str:
                        dropped.append(blk.placeholder)
            if dropped:
                names = ", ".join(dropped)
                return {
                    "action": "block",
                    "message": (
                        f"Protected simplify-ignore placeholder(s) removed by patch: {names}. "
                        "Restore the placeholder(s) in new_string."
                    ),
                }
            if "BLOCK_" in old_str or "BLOCK_" in new_str:
                exp_old = expand_text(old_str, blocks).text
                exp_new = expand_text(new_str, blocks).text
                return {"action": "modify", "args": {"old_string": exp_old, "new_string": exp_new}}
        return None

    def on_session_end(self, *, session_id: str = "", **kwargs: Any) -> None:
        sid = session_id or ""
        with self._lock:
            if sid:
                stale = [k for k in self._store if k[0] == sid]
                for k in stale:
                    self._store.pop(k, None)
            else:
                self._store.clear()

    def finalize(self, *, session_id: str = "", **kwargs: Any) -> None:
        self.on_session_end(session_id=session_id)


def register_simplify_ignore_hook(manager: Any) -> SimplifyIgnoreHook:
    """Opt-in registration helper wiring SimplifyIgnoreHook onto a Hermes PluginManager."""
    hook = SimplifyIgnoreHook()
    manager._hooks.setdefault("transform_tool_result", []).append(hook.on_transform_tool_result)
    manager._hooks.setdefault("pre_tool_call", []).append(hook.on_pre_tool_call)
    manager._hooks.setdefault("on_session_end", []).append(hook.on_session_end)
    manager._hooks.setdefault("on_session_finalize", []).append(hook.finalize)
    return hook
