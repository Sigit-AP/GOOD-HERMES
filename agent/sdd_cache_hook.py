"""Native Hermes sdd-cache hook (Wave 2 / B4 I4 / GAS-H03..H05).

Cross-session HTTP resource cache keyed by URL for ``web_extract`` (and FW
``WebFetch`` payloads). Freshness is delegated strictly to the origin via
conditional ``HEAD`` (``If-None-Match`` / ``If-Modified-Since``); ``304 Not
Modified`` is the ONLY signal to serve from cache.

Design invariants (1:1 parity with FW ``hooks/sdd-cache-pre.sh`` & ``-post.sh``
plus Hermes multi-URL ``web_extract(urls=[...])`` per B4 D3):
- Cache key: ``sha256(url)[:32]`` hex, stored as ``<cache_dir>/<key>.json``.
- Schema: ``{url, prompt, etag, last_modified, content, fetched_at}``.
- Entries without ETag or Last-Modified are NEVER cached; stale entries are
  removed if the origin stops returning validators.
- SSRF guard: only public named ``https://`` hosts are ever probed or cached
  (rejects plain ``http://``, ``file://``, IPv4/IPv6/decimal/octal/hex literals,
  ``localhost``, ``*.localhost``, ``*.local``, ``*.internal``, ``metadata.*``,
  and ``user@internal`` authority tricks). Redirects are never followed.
- Atomic temp writes clean up ``*.tmp`` on every path (supports 2 MiB+ bodies).
- Multi-URL ``web_extract(urls=[...])`` handles hits per URL: full hit short-
  circuits with ``replace_result`` (``dispatch_count == 0``); partial hit
  modifies ``urls`` to fetch only misses and merges in original URL order in
  ``transform_tool_result``.
- Opt-in only: nothing registers this hook by default.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 5
_IPV4_OR_NUMERIC_RE = re.compile(r"^[0-9.]+$")
_HEX_SEGMENT_RE = re.compile(r"(^|\.)0x", re.IGNORECASE)
_RESPONSE_CONTENT_KEYS = ("result", "output", "text", "content", "body")


@dataclass(frozen=True)
class HeadResponse:
    """Result of an HTTP HEAD probe (status code + lowercase header map)."""

    status: int
    headers: dict[str, str]
    raw_headers: str = ""


HeadFetcher = Callable[[str, str, dict[str, str]], HeadResponse]


def cache_key(url: str) -> str:
    """Return first 32 hex chars of SHA-256(url), matching FW sdd-cache hooks."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]


def url_is_public_https(url: str) -> bool:
    """SSRF guard matching FW sdd-cache-pre.sh / -post.sh (#295)."""
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    rest = url[len("https://"):]
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if "@" in authority:
        authority = authority.rsplit("@", 1)[1]
    if not authority or authority.startswith("["):
        return False
    host = authority.split(":", 1)[0].lower()
    if not host:
        return False
    if _HEX_SEGMENT_RE.search(host):
        return False
    if _IPV4_OR_NUMERIC_RE.fullmatch(host):
        return False
    bare = host[:-1] if host.endswith(".") else host
    if not bare:
        return False
    if bare == "localhost" or bare.endswith(".localhost"):
        return False
    if bare.endswith(".local") or bare.endswith(".internal"):
        return False
    if bare == "metadata" or bare.startswith("metadata."):
        return False
    return True


def parse_final_response_headers(raw_headers: str) -> dict[str, str]:
    """Parse HTTP HEAD output and return headers from the FINAL response block."""
    if not isinstance(raw_headers, str) or not raw_headers.strip():
        return {}
    normalized = raw_headers.replace("\r\n", "\n").replace("\r", "")
    blocks = [blk.strip() for blk in re.split(r"\n\s*\n", normalized) if blk.strip()]
    if not blocks:
        return {}
    final_block = blocks[-1]
    parsed: dict[str, str] = {}
    for line in final_block.splitlines():
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        key = name.strip().lower()
        val = value.strip()
        if key and key not in parsed:
            parsed[key] = val
    return parsed


def extract_response_content(tool_response: Any) -> Optional[str]:
    """Extract cached body string from a tool_response dict or string."""
    if isinstance(tool_response, dict):
        for key in _RESPONSE_CONTENT_KEYS:
            val = tool_response.get(key)
            if isinstance(val, str) and val:
                return val
        return None
    if isinstance(tool_response, str) and tool_response:
        return tool_response
    return None


def build_curl_revalidate_argv(url: str, *, etag: str = "", last_modified: str = "") -> list[str]:
    """Build curl argv matching FW sdd-cache-pre.sh (https-only, zero redirects)."""
    argv = [
        "curl", "-sI", "-o", os.devnull, "-w", "%{http_code}",
        "--max-time", str(_DEFAULT_TIMEOUT),
        "--proto", "=https",
        "--max-redirs", "0",
    ]
    if etag:
        argv.extend(["-H", f"If-None-Match: {etag}"])
    if last_modified:
        argv.extend(["-H", f"If-Modified-Since: {last_modified}"])
    argv.append(url)
    return argv


def build_curl_capture_argv(url: str) -> list[str]:
    """Build curl argv matching FW sdd-cache-post.sh (https-only, zero redirects)."""
    return [
        "curl", "-sI",
        "--proto", "=https",
        "--max-redirs", "0",
        "--max-time", str(_DEFAULT_TIMEOUT),
        url,
    ]


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse every HTTP redirect so HEAD probes never chase redirects to internal hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def default_head_fetcher(mode: str, url: str, req_headers: dict[str, str]) -> HeadResponse:
    """Native stdlib HTTPS-only, no-redirect HEAD prober."""
    if not url_is_public_https(url):
        return HeadResponse(status=0, headers={})
    opener = urllib.request.build_opener(_NoRedirectHandler())
    request = urllib.request.Request(url, headers=dict(req_headers), method="HEAD")
    try:
        with opener.open(request, timeout=_DEFAULT_TIMEOUT) as resp:
            hdrs = {k.lower(): v.strip() for k, v in resp.headers.items()}
            return HeadResponse(status=int(resp.status), headers=hdrs)
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v.strip() for k, v in (exc.headers.items() if exc.headers else [])}
        return HeadResponse(status=int(exc.code), headers=hdrs)
    except Exception:
        return HeadResponse(status=0, headers={})


def format_cache_hit_message(url: str, entry: dict[str, Any]) -> str:
    """Render the exact FW sdd-cache hit envelope with byte-exact content."""
    fetched_at = entry.get("fetched_at")
    try:
        verified_iso = datetime.fromtimestamp(int(fetched_at), tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OSError, OverflowError):
        verified_iso = "unknown"
    original_prompt = entry.get("prompt") or ""
    content = str(entry.get("content") or "")
    lines = [
        f"[sdd-cache] Cache hit for {url}",
        "",
        f"Revalidated via HTTP 304; unchanged since {verified_iso}. Use the cached",
        "content below as if WebFetch had just returned it.",
        "",
    ]
    if original_prompt:
        lines.extend([
            f'Original WebFetch prompt: "{original_prompt}". If your angle differs, judge',
            "whether this reading still covers it.",
            "",
        ])
    lines.extend([
        "----- BEGIN CACHED CONTENT -----",
        content,
        "----- END CACHED CONTENT -----",
    ])
    return "\n".join(lines)


class SddCacheStore:
    """Disk-backed per-URL JSON cache enforcing HTTP 304 validation & SSRF safety."""

    def __init__(self, cache_dir: Path | str, *, fetcher: Optional[HeadFetcher] = None) -> None:
        self.cache_dir = Path(cache_dir)
        self._fetcher: HeadFetcher = fetcher or default_head_fetcher

    def entry_path(self, url: str) -> Path:
        return self.cache_dir / f"{cache_key(url)}.json"

    def read_entry(self, url: str) -> Optional[dict[str, Any]]:
        path = self.entry_path(url)
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def pre_check_url(self, url: str) -> Optional[str]:
        """Revalidate cached entry for *url*; return formatted cache hit or None."""
        if not url_is_public_https(url):
            return None
        entry = self.read_entry(url)
        if not entry:
            return None
        etag = str(entry.get("etag") or "").strip()
        last_mod = str(entry.get("last_modified") or "").strip()
        if not etag and not last_mod:
            return None
        content = entry.get("content")
        if not isinstance(content, str) or not content:
            return None
        req_headers: dict[str, str] = {}
        if etag:
            req_headers["If-None-Match"] = etag
        if last_mod:
            req_headers["If-Modified-Since"] = last_mod
        resp = self._fetcher("revalidate", url, req_headers)
        if resp.status != 304:
            return None
        return format_cache_hit_message(url, entry)

    def post_store_url(self, url: str, content: str, *, prompt: str = "") -> bool:
        """Capture HEAD validators and atomically cache *content*, or remove stale entry."""
        if not url_is_public_https(url) or not isinstance(content, str) or not content:
            return False
        resp = self._fetcher("capture", url, {})
        headers = resp.headers or parse_final_response_headers(resp.raw_headers)
        etag = str(headers.get("etag") or "").strip()
        last_mod = str(headers.get("last-modified") or "").strip()
        path = self.entry_path(url)
        if not etag and not last_mod:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            return False
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "url": url,
            "prompt": prompt or "",
            "etag": etag,
            "last_modified": last_mod,
            "content": content,
            "fetched_at": int(time.time()),
        }
        tmp_path: Optional[Path] = None
        try:
            fd, tmp_name = tempfile.mkstemp(prefix=f"{cache_key(url)}.", suffix=".tmp", dir=str(self.cache_dir))
            tmp_path = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(entry, fh, ensure_ascii=False)
            os.replace(tmp_path, path)
            tmp_path = None
            return True
        except Exception as exc:
            logger.debug("sdd-cache atomic write failed for %s: %s", url, exc)
            return False
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass


def _extract_urls_from_args(args: Any) -> list[str]:
    if not isinstance(args, dict):
        return []
    urls = args.get("urls")
    if isinstance(urls, list):
        return [u for u in urls if isinstance(u, str) and u]
    single = args.get("url")
    if isinstance(single, str) and single:
        return [single]
    return []


def _parse_web_extract_results(result: Any) -> Optional[list[dict[str, Any]]]:
    """If *result* is a Hermes web_extract JSON string with ``results`` list, return it."""
    if not isinstance(result, str):
        return None
    try:
        parsed = json.loads(result)
    except (json.JSONDecodeError, TypeError):
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("results"), list):
        return [item for item in parsed["results"] if isinstance(item, dict)]
    return None


class SddCacheHook:
    """Hermes PluginManager adapter for sdd-cache (pre_tool_call + post_tool_call + transform)."""

    def __init__(self, cache_dir: Path | str, *, fetcher: Optional[HeadFetcher] = None) -> None:
        self.store = SddCacheStore(cache_dir, fetcher=fetcher)
        self._lock = threading.Lock()
        self._pending_partial: dict[str, tuple[list[str], dict[str, str]]] = {}

    def on_pre_tool_call(
        self,
        *,
        tool_name: str = "",
        args: Any = None,
        tool_call_id: str = "",
        session_id: str = "",
        **kwargs: Any,
    ) -> Optional[dict[str, Any]]:
        if tool_name not in {"web_extract", "WebFetch"}:
            return None
        urls = _extract_urls_from_args(args)
        if not urls:
            return None

        hits: dict[str, str] = {}
        misses: list[str] = []
        for url in urls:
            cached = self.store.pre_check_url(url)
            if cached is not None:
                hits[url] = cached
            else:
                misses.append(url)

        if not hits:
            return None

        # Single URL hit: return FW-exact formatted cache-hit message on replace_result.
        if len(urls) == 1:
            return {"action": "replace_result", "result": hits[urls[0]]}

        # Multi-URL all-hit (D3): return JSON results list in original order, dispatch_count==0.
        if not misses:
            merged = [{"url": u, "content": hits[u], "cached": True} for u in urls]
            return {"action": "replace_result", "result": json.dumps({"results": merged}, ensure_ascii=False)}

        # Multi-URL partial hit (D3): fetch only misses and merge cached entries in transform_tool_result.
        call_key = tool_call_id or f"{session_id}:{','.join(urls)}"
        with self._lock:
            self._pending_partial[call_key] = (list(urls), hits)
        return {"action": "modify", "args": {"urls": misses}}

    def on_post_tool_call(
        self,
        *,
        tool_name: str = "",
        args: Any = None,
        result: Any = None,
        **kwargs: Any,
    ) -> None:
        if tool_name not in {"web_extract", "WebFetch"}:
            return
        urls = _extract_urls_from_args(args)
        if not urls:
            return
        prompt = str(args.get("prompt") or "") if isinstance(args, dict) else ""

        # Hermes web_extract JSON output with per-URL results
        structured = _parse_web_extract_results(result)
        if structured is not None:
            for item in structured:
                item_url = item.get("url")
                item_content = extract_response_content(item)
                if isinstance(item_url, str) and item_url and item_content and not item.get("cached"):
                    self.store.post_store_url(item_url, item_content, prompt=prompt)
            return

        # Single-URL plain string or FW dict tool_response
        content = extract_response_content(result)
        if content is not None and len(urls) == 1:
            self.store.post_store_url(urls[0], content, prompt=prompt)

    def on_transform_tool_result(
        self,
        *,
        tool_name: str = "",
        args: Any = None,
        result: Any = None,
        tool_call_id: str = "",
        session_id: str = "",
        **kwargs: Any,
    ) -> Optional[str]:
        if tool_name not in {"web_extract", "WebFetch"}:
            return None
        call_key = tool_call_id or ""
        with self._lock:
            pending = self._pending_partial.pop(call_key, None)
            if pending is None and not call_key:
                for key in list(self._pending_partial):
                    if key.startswith(f"{session_id}:"):
                        pending = self._pending_partial.pop(key)
                        break
        if pending is None:
            return None
        original_urls, hits = pending
        fresh_items = _parse_web_extract_results(result)
        fresh_by_url: dict[str, dict[str, Any]] = {}
        if fresh_items is not None:
            for item in fresh_items:
                u = item.get("url")
                if isinstance(u, str):
                    fresh_by_url[u] = item
        merged: list[dict[str, Any]] = []
        for url in original_urls:
            if url in hits:
                merged.append({"url": url, "content": hits[url], "cached": True})
            elif url in fresh_by_url:
                merged.append(fresh_by_url[url])
            else:
                merged.append({"url": url, "content": str(result or "")})
        return json.dumps({"results": merged}, ensure_ascii=False)


def register_sdd_cache_hook(
    manager: Any,
    cache_dir: Path | str,
    *,
    fetcher: Optional[HeadFetcher] = None,
) -> SddCacheHook:
    """Opt-in registration helper wiring SddCacheHook onto a Hermes PluginManager."""
    hook = SddCacheHook(cache_dir, fetcher=fetcher)
    manager._hooks.setdefault("pre_tool_call", []).append(hook.on_pre_tool_call)
    manager._hooks.setdefault("post_tool_call", []).append(hook.on_post_tool_call)
    manager._hooks.setdefault("transform_tool_result", []).append(hook.on_transform_tool_result)
    return hook
