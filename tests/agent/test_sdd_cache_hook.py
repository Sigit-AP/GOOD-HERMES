"""Wave 2 (C2.2 / B4 I4 & I7 / GAS-H03..H05): Native Hermes sdd-cache hook tests.

Covers all 18 test groups of FW hooks/sdd-cache-test.sh 1:1 with deterministic
offline HTTP stubbing (zero live network), plus Hermes multi-URL web_extract(urls=[...])
per-URL caching (D3) through tools.calls.handle_function_call.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from agent import sdd_cache_hook
from hermes_cli import plugins
from tools import calls

URL = "https://docs.example.com/guide"
URL2 = "https://docs.example.com/api"


class FakeFetcher:
    """Deterministic offline HEAD prober (analogous to FW sdd-cache-test.sh curl stub)."""

    def __init__(self, *, status: int = 0, raw_headers: str = ""):
        self.status = status
        self.raw_headers = raw_headers
        self.calls: list[dict[str, Any]] = []

    def __call__(self, mode: str, url: str, req_headers: dict[str, str]) -> sdd_cache_hook.HeadResponse:
        self.calls.append({"mode": mode, "url": url, "headers": dict(req_headers)})
        if mode == "revalidate":
            return sdd_cache_hook.HeadResponse(status=self.status, headers={}, raw_headers="")
        parsed = sdd_cache_hook.parse_final_response_headers(self.raw_headers)
        return sdd_cache_hook.HeadResponse(status=200, headers=parsed, raw_headers=self.raw_headers)


def _seed(
    cache_dir: Path,
    url: str,
    content: str,
    etag: str = '"seed-etag"',
    last_modified: str = "",
    prompt: str = "original prompt",
) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{sdd_cache_hook.cache_key(url)}.json"
    entry = {
        "url": url,
        "prompt": prompt,
        "etag": etag,
        "last_modified": last_modified,
        "content": content,
        "fetched_at": int(time.time()),
    }
    path.write_text(json.dumps(entry), encoding="utf-8")
    return path


def _extract_served_body(payload: str) -> str:
    start_marker = "----- BEGIN CACHED CONTENT -----\n"
    end_marker = "\n----- END CACHED CONTENT -----"
    assert start_marker in payload
    assert end_marker in payload
    return payload.split(start_marker, 1)[1].rsplit(end_marker, 1)[0]


@pytest.fixture(autouse=True)
def _isolated_plugin_manager(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(plugins, "_plugin_manager", plugins.PluginManager())
    yield


# ── FW sdd-cache-test.sh Test 1..8 (Pre hook) ─────────────────────────────


class TestSddCachePreParity:
    def test_01_no_url_in_input_lets_fetch_proceed(self, tmp_path):
        fetcher = FakeFetcher(status=304)
        hook = sdd_cache_hook.SddCacheHook(tmp_path / "cache", fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args={}) is None
        assert fetcher.calls == []

    def test_02_malformed_input_is_not_fatal(self, tmp_path):
        fetcher = FakeFetcher(status=304)
        hook = sdd_cache_hook.SddCacheHook(tmp_path / "cache", fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args=None) is None
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": "not-a-list"}) is None
        assert fetcher.calls == []

    def test_03_cache_miss_lets_fetch_proceed(self, tmp_path):
        fetcher = FakeFetcher(status=304)
        hook = sdd_cache_hook.SddCacheHook(tmp_path / "cache", fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]}) is None
        assert fetcher.calls == []

    def test_04_entry_without_validators_bypasses_even_on_304(self, tmp_path):
        cache_dir = tmp_path / "cache"
        _seed(cache_dir, URL, "cached body", etag="", last_modified="")
        fetcher = FakeFetcher(status=304)
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]}) is None
        assert fetcher.calls == []

    def test_05_non_304_status_200_lets_fetch_proceed(self, tmp_path):
        cache_dir = tmp_path / "cache"
        _seed(cache_dir, URL, "cached body")
        fetcher = FakeFetcher(status=200)
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]}) is None
        assert len(fetcher.calls) == 1
        assert fetcher.calls[0]["headers"]["If-None-Match"] == '"seed-etag"'

    def test_06_network_failure_000_lets_fetch_proceed(self, tmp_path):
        cache_dir = tmp_path / "cache"
        _seed(cache_dir, URL, "cached body")
        fetcher = FakeFetcher(status=0)
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]}) is None

    def test_07_304_serves_cached_content_byte_exactly(self, tmp_path):
        cache_dir = tmp_path / "cache"
        tricky = (
            "Line with `backticks` and $HOME and \\backslash\n"
            'second line: *glob* [brackets] and a "quote"\n'
            "$(this must not execute)"
        )
        _seed(cache_dir, URL, tricky)
        fetcher = FakeFetcher(status=304)
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        directive = hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]})
        assert directive is not None
        assert directive["action"] == "replace_result"
        served_msg = directive["result"]
        assert URL in served_msg
        assert "Revalidated" in served_msg
        assert "original prompt" in served_msg
        assert _extract_served_body(served_msg) == tricky

    def test_08_empty_content_bypasses_even_on_304(self, tmp_path):
        cache_dir = tmp_path / "cache"
        _seed(cache_dir, URL, "")
        fetcher = FakeFetcher(status=304)
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]}) is None


# ── FW sdd-cache-test.sh Test 9..16 (Post hook & round-trip) ──────────────


class TestSddCachePostAndRoundTripParity:
    def test_09_post_no_url_writes_nothing(self, tmp_path):
        cache_dir = tmp_path / "cache"
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=FakeFetcher())
        hook.on_post_tool_call(tool_name="web_extract", args={}, result="body")
        assert not cache_dir.exists()

    def test_10_post_unextractable_response_writes_nothing(self, tmp_path):
        cache_dir = tmp_path / "cache"
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=FakeFetcher())
        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [URL]}, result=42)
        assert not cache_dir.exists()

    def test_11_post_caches_when_origin_provides_etag_and_last_modified(self, tmp_path):
        cache_dir = tmp_path / "cache"
        fetcher = FakeFetcher(
            raw_headers='HTTP/2 200\netag: "abc123"\nlast-modified: Wed, 01 Jan 2026 00:00:00 GMT\n'
        )
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        hook.on_post_tool_call(
            tool_name="web_extract",
            args={"url": URL, "prompt": "test prompt"},
            result={"result": "fetched body", "code": 200},
        )
        cf = cache_dir / f"{sdd_cache_hook.cache_key(URL)}.json"
        assert cf.is_file()
        data = json.loads(cf.read_text(encoding="utf-8"))
        assert data["url"] == URL
        assert data["etag"] == '"abc123"'
        assert data["last_modified"] == "Wed, 01 Jan 2026 00:00:00 GMT"
        assert data["content"] == "fetched body"
        assert data["prompt"] == "test prompt"
        assert isinstance(data["fetched_at"], int)

    def test_12_post_accepts_plain_string_response(self, tmp_path):
        cache_dir = tmp_path / "cache"
        fetcher = FakeFetcher(raw_headers='HTTP/2 200\netag: "str-etag"\n')
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [URL]}, result="plain string body")
        cf = cache_dir / f"{sdd_cache_hook.cache_key(URL)}.json"
        assert json.loads(cf.read_text(encoding="utf-8"))["content"] == "plain string body"

    def test_13_post_origin_without_validators_removes_stale_entry(self, tmp_path):
        cache_dir = tmp_path / "cache"
        cf = _seed(cache_dir, URL, "stale body")
        assert cf.is_file()
        fetcher = FakeFetcher(raw_headers="HTTP/2 200\ncontent-type: text/html\n")
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [URL]}, result="new body")
        assert not cf.exists()

    def test_14_post_multi_block_head_uses_final_block(self, tmp_path):
        cache_dir = tmp_path / "cache"
        raw = (
            'HTTP/1.1 301 Moved Permanently\r\nlocation: https://docs.example.com/new\r\n'
            'etag: "redirect-etag"\r\n\r\n'
            'HTTP/1.1 200 OK\r\netag: "final-etag"\r\n'
        )
        fetcher = FakeFetcher(raw_headers=raw)
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [URL]}, result="body")
        cf = cache_dir / f"{sdd_cache_hook.cache_key(URL)}.json"
        assert json.loads(cf.read_text(encoding="utf-8"))["etag"] == '"final-etag"'

    def test_15_round_trip_post_then_pre_byte_exact(self, tmp_path):
        cache_dir = tmp_path / "cache"
        body = "Round-trip body with `ticks`, $vars and\na second line \\ with a backslash"
        fetcher = FakeFetcher(status=304, raw_headers='HTTP/2 200\netag: "rt-etag"\n')
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [URL]}, result=body)
        directive = hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [URL]})
        assert directive is not None and directive["action"] == "replace_result"
        assert _extract_served_body(directive["result"]) == body

    def test_16_post_caches_2_mib_response_atomically_no_tmp_residue(self, tmp_path):
        cache_dir = tmp_path / "cache"
        big_body = ("x" * (2 * 1024 * 1024)) + '\nquotes: " \\ $ ` ü end'
        fetcher = FakeFetcher(raw_headers='HTTP/2 200\netag: "large-etag"\n')
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [URL]}, result=big_body)
        cf = cache_dir / f"{sdd_cache_hook.cache_key(URL)}.json"
        assert cf.is_file()
        data = json.loads(cf.read_text(encoding="utf-8"))
        assert data["content"] == big_body
        assert data["etag"] == '"large-etag"'
        assert list(cache_dir.glob("*.tmp")) == []


# ── FW sdd-cache-test.sh Test 17..18 (SSRF guard & no-redirect pinning) ───


class TestSddCacheSecurityGuards:
    @pytest.mark.parametrize("bad_url", [
        "http://docs.example.com/guide",
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1:8080/admin",
        "https://2130706433/",
        "https://0x7f000001/",
        "https://0177.0.0.1/",
        "https://[::1]/",
        "https://LocalHost./",
        "https://api.localhost/",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://printer.local/",
        "https://docs.example.com@10.0.0.1/",
        "file:///etc/passwd",
    ])
    def test_17_ssrf_non_public_urls_never_probed_or_cached(self, tmp_path, bad_url):
        cache_dir = tmp_path / "cache"
        fetcher = FakeFetcher(status=304, raw_headers='HTTP/2 200\netag: "e"\n')
        hook = sdd_cache_hook.SddCacheHook(cache_dir, fetcher=fetcher)
        assert not sdd_cache_hook.url_is_public_https(bad_url)

        hook.on_post_tool_call(tool_name="web_extract", args={"urls": [bad_url]}, result="body")
        assert fetcher.calls == []
        _seed(cache_dir, bad_url, "poisoned")
        assert hook.on_pre_tool_call(tool_name="web_extract", args={"urls": [bad_url]}) is None
        assert fetcher.calls == []

    def test_18_curl_and_urllib_transport_pin_https_and_disable_redirects(self):
        pre_argv = sdd_cache_hook.build_curl_revalidate_argv(URL, etag='"e"', last_modified="")
        post_argv = sdd_cache_hook.build_curl_capture_argv(URL)
        for argv in (pre_argv, post_argv):
            joined = " ".join(argv)
            assert "--proto =https" in joined
            assert "--max-redirs 0" in joined
            assert "-L" not in argv
            assert "--location" not in argv
        # Verify native NoRedirectHandler refuses 301/302/307/308 redirects
        handler = sdd_cache_hook._NoRedirectHandler()
        assert handler.redirect_request(None, None, 301, "Moved", {}, "https://evil.internal/") is None
        assert handler.redirect_request(None, None, 302, "Found", {}, "https://127.0.0.1/") is None


# ── Hermes D3 Multi-URL Integration via handle_function_call ──────────────


class TestHermesMultiUrlIntegration:
    def test_full_single_url_hit_via_handle_function_call_zero_dispatch(self, tmp_path, monkeypatch):
        cache_dir = tmp_path / "cache"
        fetcher = FakeFetcher(status=304, raw_headers='HTTP/2 200\netag: "v1"\n')
        sdd_cache_hook.register_sdd_cache_hook(plugins.get_plugin_manager(), cache_dir, fetcher=fetcher)

        dispatch_count = 0

        def fake_execute(fn, args, *a, **kw):
            nonlocal dispatch_count
            dispatch_count += 1
            return json.dumps({"results": [{"url": args["urls"][0], "content": "fresh guide body"}]})

        monkeypatch.setattr(calls, "_execute_tool", fake_execute)

        # First call: miss -> dispatches -> caches via post_tool_call
        r1 = calls.handle_function_call("web_extract", {"urls": [URL]}, session_id="s-m1", tool_call_id="c1")
        assert dispatch_count == 1
        assert "fresh guide body" in r1

        # Second call: 304 hit -> dispatch_count stays 1
        r2 = calls.handle_function_call("web_extract", {"urls": [URL]}, session_id="s-m1", tool_call_id="c2")
        assert dispatch_count == 1
        assert "Revalidated" in r2
        assert "fresh guide body" in r2

    def test_partial_multi_url_hit_fetches_only_miss_and_merges_in_order(self, tmp_path, monkeypatch):
        cache_dir = tmp_path / "cache"
        _seed(cache_dir, URL, "cached-guide-1")
        fetcher = FakeFetcher(status=304, raw_headers='HTTP/2 200\netag: "v2"\n')
        sdd_cache_hook.register_sdd_cache_hook(plugins.get_plugin_manager(), cache_dir, fetcher=fetcher)

        seen_urls: list[list[str]] = []

        def fake_execute(fn, args, *a, **kw):
            seen_urls.append(list(args["urls"]))
            return json.dumps({
                "results": [{"url": u, "content": f"fresh-{u}"} for u in args["urls"]],
            })

        monkeypatch.setattr(calls, "_execute_tool", fake_execute)

        merged = calls.handle_function_call(
            "web_extract",
            {"urls": [URL, URL2]},
            session_id="s-m2",
            tool_call_id="c-partial",
        )
        # Only URL2 was fetched; URL was served from cache
        assert seen_urls == [[URL2]]
        data = json.loads(merged)
        assert [r["url"] for r in data["results"]] == [URL, URL2]
        assert "cached-guide-1" in data["results"][0]["content"]
        assert data["results"][0]["cached"] is True
        assert data["results"][1]["content"] == f"fresh-{URL2}"
        # URL2 was also cached by post_tool_call -> next call hits both with 0 dispatches!
        merged2 = calls.handle_function_call(
            "web_extract",
            {"urls": [URL, URL2]},
            session_id="s-m2",
            tool_call_id="c-all-hit",
        )
        assert seen_urls == [[URL2]]
        data2 = json.loads(merged2)
        assert [r["url"] for r in data2["results"]] == [URL, URL2]
        assert data2["results"][0]["cached"] is True
        assert data2["results"][1]["cached"] is True
