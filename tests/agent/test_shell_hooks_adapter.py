"""Wave 2 (C2.1 / B4 I1-I3): Shell-hooks protocol adapter & replace_result channel tests.

Verifies:
- I1: Event aliases PreToolUse->pre_tool_call, PostToolUse->post_tool_call without
  mutating VALID_HOOKS (51); unaliased foreign events (Stop, SessionStart, Unknown)
  still discarded with warning; exact & alternation tool matcher translation
  (WebFetch->web_extract, Read->read_file, Edit|Write->patch|write_file); non-exact
  regex with foreign tool name emits warning and stays untranslated; SessionStart
  envelope decoder regression-free.
- I2: Additive payload synthesis on _payload_fields (tool_input.url + prompt="" for
  web_extract, tool_input.file_path for read_file/write_file/patch, top-level
  tool_response={"result": extra.result} preserving all legacy keys & caller dict).
- I3: replace_result directive on pre_tool_call short-circuits handle_function_call
  with dispatch_count==0, delivers full untrimmed 10 kB payload (no 400-char cap),
  preserves 400-char cap for ordinary exit-2 error blocks, and respects precedence
  block > replace_result > approve > modify.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

from agent import shell_hooks
from hermes_cli import plugins
from tools import calls


@pytest.fixture(autouse=True)
def _reset_hook_state(tmp_path, monkeypatch):
    shell_hooks.reset_for_tests()
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(plugins, "_plugin_manager", plugins.PluginManager())
    yield
    shell_hooks.reset_for_tests()


def _py_cmd(tmp_path: Path, name: str, code: str) -> str:
    script = tmp_path / name
    script.write_text(code, encoding="utf-8")
    return f'"{sys.executable}" "{script}"'


# ── I1: Event aliases & exact matcher translation ─────────────────────────


class TestEventAndMatcherAliases:
    def test_valid_hooks_remains_snake_case_only(self):
        for foreign in ("PreToolUse", "PostToolUse", "SessionStart", "Stop"):
            assert foreign not in plugins.VALID_HOOKS

    def test_pre_and_post_tool_use_aliases_translate(self):
        specs, complete = shell_hooks._parse_hooks({
            "PreToolUse": [{"matcher": "WebFetch", "command": "/tmp/pre.sh"}],
            "PostToolUse": [{"matcher": "WebFetch", "command": "/tmp/post.sh"}],
        })
        assert complete is True
        assert [(s.event, s.matcher, s.command) for s in specs] == [
            ("pre_tool_call", "web_extract", "/tmp/pre.sh"),
            ("post_tool_call", "web_extract", "/tmp/post.sh"),
        ]
        assert specs[0].matches_tool("web_extract")
        assert not specs[0].matches_tool("WebFetch")

    @pytest.mark.parametrize("raw_matcher, expected, matches, non_matches", [
        ("WebFetch", "web_extract", ["web_extract"], ["WebFetch", "web_search"]),
        ("Read", "read_file", ["read_file"], ["Read", "write_file"]),
        ("Edit", "patch", ["patch"], ["Edit", "write_file"]),
        ("Write", "write_file", ["write_file"], ["Write", "patch"]),
        ("Edit|Write", "patch|write_file", ["patch", "write_file"], ["read_file"]),
        ("Read|Edit|Write", "read_file|patch|write_file", ["read_file", "patch", "write_file"], ["terminal"]),
        ("WebFetch|terminal", "web_extract|terminal", ["web_extract", "terminal"], ["web_search"]),
    ])
    def test_exact_and_alternation_matcher_translation(self, raw_matcher, expected, matches, non_matches):
        specs = shell_hooks._parse_hooks_block({
            "PreToolUse": [{"matcher": raw_matcher, "command": "/tmp/h.sh"}],
        })
        assert len(specs) == 1
        assert specs[0].matcher == expected
        for m in matches:
            assert specs[0].matches_tool(m)
        for nm in non_matches:
            assert not specs[0].matches_tool(nm)

    def test_non_exact_regex_with_foreign_tool_warns_and_stays_untranslated(self, caplog):
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            specs = shell_hooks._parse_hooks_block({
                "pre_tool_call": [{"matcher": "WebFetch.*", "command": "/tmp/h.sh"}],
            })
        assert len(specs) == 1
        assert specs[0].matcher == "WebFetch.*"
        assert "non-exact regex" in caplog.text

    @pytest.mark.parametrize("foreign_event", ["Stop", "SessionStart", "SubagentStop", "UnknownEvent"])
    def test_unaliased_foreign_events_still_discarded(self, foreign_event, caplog):
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            specs, complete = shell_hooks._parse_hooks({
                foreign_event: [{"command": "/tmp/foreign.sh"}],
            })
        assert specs == []
        assert complete is False
        assert "unknown hook event" in caplog.text
        assert foreign_event in caplog.text

    def test_aliased_hook_registers_under_canonical_event(self, tmp_path):
        cmd = _py_cmd(tmp_path, "noop.py", "import sys; sys.stdin.read(); print('{}')\n")
        cfg = {"hooks": {"PreToolUse": [{"matcher": "WebFetch", "command": cmd}]}}
        registered = shell_hooks.register_from_config(cfg, accept_hooks=True)
        assert len(registered) == 1
        assert registered[0].event == "pre_tool_call"
        assert registered[0].matcher == "web_extract"
        mgr = plugins.get_plugin_manager()
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1
        assert mgr._hooks.get("PreToolUse", []) == []

    def test_claude_session_envelope_regression_intact(self):
        env = json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "envelope-still-works",
            },
        })
        assert shell_hooks._parse_response("pre_llm_call", env) == {"context": "envelope-still-works"}
        assert shell_hooks._parse_response("on_session_start", env) == {"context": "envelope-still-works"}


# ── I2: Additive payload synthesis ────────────────────────────────────────


class TestAdditivePayloadSynthesis:
    def test_web_extract_synthesizes_url_and_prompt_without_mutating_caller(self):
        orig_args = {"urls": ["https://docs.example.com/a", "https://docs.example.com/b"], "char_limit": 5000}
        raw = shell_hooks._serialize_payload(
            "pre_tool_call",
            {"tool_name": "web_extract", "args": orig_args, "session_id": "s1"},
        )
        payload = json.loads(raw)
        assert payload["hook_event_name"] == "pre_tool_call"
        assert payload["tool_name"] == "web_extract"
        assert payload["tool_input"]["urls"] == orig_args["urls"]
        assert payload["tool_input"]["char_limit"] == 5000
        assert payload["tool_input"]["url"] == "https://docs.example.com/a"
        assert payload["tool_input"]["prompt"] == ""
        assert "url" not in orig_args
        assert "prompt" not in orig_args
        assert "tool_response" not in payload

    @pytest.mark.parametrize("tool_name", ["read_file", "write_file", "patch"])
    def test_file_tools_synthesize_file_path_preserving_path(self, tool_name):
        orig_args = {"path": "/tmp/app.py"}
        payload = json.loads(shell_hooks._serialize_payload(
            "pre_tool_call",
            {"tool_name": tool_name, "args": orig_args, "session_id": "s2"},
        ))
        assert payload["tool_input"]["path"] == "/tmp/app.py"
        assert payload["tool_input"]["file_path"] == "/tmp/app.py"
        assert "file_path" not in orig_args

    def test_post_tool_call_adds_tool_response_preserving_extra_result(self):
        payload = json.loads(shell_hooks._serialize_payload(
            "post_tool_call",
            {
                "tool_name": "web_extract",
                "args": {"urls": ["https://docs.example.com/guide"]},
                "result": "extracted page markdown",
                "duration_ms": 42,
                "session_id": "s3",
            },
        ))
        assert payload["tool_response"] == {"result": "extracted page markdown"}
        assert payload["extra"]["result"] == "extracted page markdown"
        assert payload["extra"]["duration_ms"] == 42
        assert payload["tool_input"]["url"] == "https://docs.example.com/guide"

    def test_unmatched_tool_keeps_legacy_payload_shape(self):
        payload = json.loads(shell_hooks._serialize_payload(
            "pre_tool_call",
            {"tool_name": "terminal", "args": {"command": "ls"}, "session_id": "s4"},
        ))
        assert payload["tool_input"] == {"command": "ls"}
        assert "tool_response" not in payload
        assert "profile" in payload
        assert "cwd" in payload


# ── I3: replace_result short-circuit channel ──────────────────────────────


class TestReplaceResultChannel:
    def test_parse_pre_tool_call_accepts_replace_result_untrimmed(self):
        big = ("A" * 10_000) + "-TAIL-MARKER-9876543210"
        parsed = shell_hooks._parse_response(
            "pre_tool_call",
            json.dumps({"action": "replace_result", "result": big}),
        )
        assert parsed == {"action": "replace_result", "result": big}
        assert len(parsed["result"]) > 10_000
        assert parsed["result"].endswith("-TAIL-MARKER-9876543210")

    def test_exit_2_ordinary_block_still_truncates_at_400_chars(self):
        long_err = "E" * 1000
        spec = shell_hooks.ShellHookSpec(event="pre_tool_call", command="/tmp/h.sh")
        r = shell_hooks._evaluate_result(
            spec,
            {
                "returncode": 2, "stdout": "", "stderr": long_err,
                "timed_out": False, "elapsed_seconds": 0.01, "error": None,
            },
        )
        assert r == {"action": "block", "message": "E" * shell_hooks._STDERR_MESSAGE_LIMIT}

    def test_exit_2_with_replace_result_stdout_delivers_full_10kb(self):
        tail = "TAIL-EXACT-" + ("Z" * 89)
        body = ("X" * 10_240) + tail
        spec = shell_hooks.ShellHookSpec(event="pre_tool_call", command="/tmp/h.sh")
        r = shell_hooks._evaluate_result(
            spec,
            {
                "returncode": 2,
                "stdout": json.dumps({"action": "replace_result", "result": body}),
                "stderr": "noisy stderr",
                "timed_out": False, "elapsed_seconds": 0.01, "error": None,
            },
        )
        assert r == {"action": "replace_result", "result": body}
        assert r["result"][-100:] == tail

    def test_exit_2_sdd_cache_stderr_envelope_delivers_untrimmed_replace_result(self):
        tail = "END-TAIL-" + ("Q" * 91)
        body = ("M" * 10_240) + tail
        envelope = (
            "[sdd-cache] Cache hit for https://docs.example.com/guide\n\n"
            "Revalidated via HTTP 304; unchanged since 2026-01-01T00:00:00Z.\n\n"
            "----- BEGIN CACHED CONTENT -----\n"
            f"{body}\n"
            "----- END CACHED CONTENT -----"
        )
        spec = shell_hooks.ShellHookSpec(event="pre_tool_call", command="/tmp/sdd.sh")
        r = shell_hooks._evaluate_result(
            spec,
            {
                "returncode": 2, "stdout": "", "stderr": envelope,
                "timed_out": False, "elapsed_seconds": 0.01, "error": None,
            },
        )
        assert r == {"action": "replace_result", "result": envelope}
        assert tail in r["result"]

    def test_handle_function_call_short_circuits_with_dispatch_count_zero(self, tmp_path, monkeypatch):
        tail = "TAIL100-" + ("9" * 92)
        payload_text = ("B" * 10_240) + tail
        cmd = _py_cmd(
            tmp_path,
            "cache_hit.py",
            "import json, sys\n"
            "sys.stdin.read()\n"
            f"sys.stdout.write(json.dumps({{'action': 'replace_result', 'result': {payload_text!r}}}) + '\\n')\n",
        )
        cfg = {"hooks": {"PreToolUse": [{"matcher": "WebFetch", "command": cmd}]}}
        assert len(shell_hooks.register_from_config(cfg, accept_hooks=True)) == 1

        dispatch_count = 0

        def fake_execute(*args, **kwargs):
            nonlocal dispatch_count
            dispatch_count += 1
            return "LIVE-DISPATCH"

        post_events: list[dict] = []
        mgr = plugins.get_plugin_manager()
        mgr._hooks.setdefault("post_tool_call", []).append(lambda **kw: post_events.append(kw))
        monkeypatch.setattr(calls, "_execute_tool", fake_execute)

        result = calls.handle_function_call(
            "web_extract",
            {"urls": ["https://docs.example.com/guide"]},
            session_id="sess-i3",
            tool_call_id="call-i3",
        )
        assert dispatch_count == 0
        assert result == payload_text
        assert result[-100:] == tail
        assert len(post_events) == 1
        assert post_events[0].get("status") != "blocked"

    def test_control_exit_0_dispatches_normally(self, tmp_path, monkeypatch):
        cmd = _py_cmd(tmp_path, "miss.py", "import sys; sys.stdin.read(); print('{}')\n")
        cfg = {"hooks": {"PreToolUse": [{"matcher": "WebFetch", "command": cmd}]}}
        assert len(shell_hooks.register_from_config(cfg, accept_hooks=True)) == 1

        dispatch_count = 0

        def fake_execute(*args, **kwargs):
            nonlocal dispatch_count
            dispatch_count += 1
            return "LIVE-DISPATCH-OK"

        monkeypatch.setattr(calls, "_execute_tool", fake_execute)
        result = calls.handle_function_call(
            "web_extract",
            {"urls": ["https://docs.example.com/miss"]},
            session_id="sess-ctrl",
            tool_call_id="call-ctrl",
        )
        assert dispatch_count == 1
        assert result == "LIVE-DISPATCH-OK"

    def test_block_takes_precedence_over_replace_result(self, monkeypatch):
        mgr = plugins.get_plugin_manager()
        mgr._hooks.setdefault("pre_tool_call", []).append(
            lambda **kw: {"action": "replace_result", "result": "CACHED"},
        )
        mgr._hooks.setdefault("pre_tool_call", []).append(
            lambda **kw: {"action": "block", "message": "SECURITY VETO"},
        )

        dispatch_count = 0

        def fake_execute(*args, **kwargs):
            nonlocal dispatch_count
            dispatch_count += 1
            return "SHOULD-NOT-RUN"

        monkeypatch.setattr(calls, "_execute_tool", fake_execute)
        result = calls.handle_function_call(
            "web_extract",
            {"urls": ["https://docs.example.com/veto"]},
            session_id="sess-veto",
            tool_call_id="call-veto",
        )
        assert dispatch_count == 0
        assert "SECURITY VETO" in result
        assert "CACHED" not in result


# ── Global Path 2: Declarative hooks.agent_skills config.yaml opt-in ──────


class TestAgentSkillsConfigOptIn:
    def test_agent_skills_section_emits_zero_unknown_event_warnings_and_default_off(self, caplog):
        cfg = {
            "hooks": {
                "agent_skills": {
                    "sdd_cache": False,
                    "sdd_cache_dir": "/tmp/unused-sdd-cache",
                    "simplify_ignore": False,
                },
            },
        }
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            specs, complete = shell_hooks._parse_hooks(cfg["hooks"])
            registered = shell_hooks.register_from_config(cfg)
        assert specs == []
        assert complete is True
        assert registered == []
        assert "unknown hook event" not in caplog.text
        mgr = plugins.get_plugin_manager()
        assert all(not cbs for cbs in mgr._hooks.values())

    def test_register_from_config_wires_sdd_cache_and_simplify_ignore_idempotently(self, tmp_path, caplog):
        cache_dir = tmp_path / "custom-sdd-cache"
        cfg = {
            "hooks": {
                "agent_skills": {
                    "sdd_cache": True,
                    "sdd_cache_dir": str(cache_dir),
                    "simplify_ignore": True,
                },
            },
        }
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            shell_hooks.register_from_config(cfg)
            shell_hooks.register_from_config(cfg)  # idempotent reload
        assert "unknown hook event" not in caplog.text
        mgr = plugins.get_plugin_manager()
        # sdd_cache: pre_tool_call, post_tool_call, transform_tool_result
        # simplify_ignore: transform_tool_result, pre_tool_call, on_session_end, on_session_finalize
        assert len(mgr._hooks.get("pre_tool_call", [])) == 2
        assert len(mgr._hooks.get("post_tool_call", [])) == 1
        assert len(mgr._hooks.get("transform_tool_result", [])) == 2
        assert len(mgr._hooks.get("on_session_end", [])) == 1
        assert len(mgr._hooks.get("on_session_finalize", [])) == 1

        # Verify simplify_ignore actually masks a protected file through real PluginManager hooks
        target = tmp_path / "sample.py"
        target.write_text(
            "a = 1\n# simplify-ignore-start: keep\nb = 2\n# simplify-ignore-end\nc = 3\n",
            encoding="utf-8",
        )
        numbered = "1|a = 1\n2|# simplify-ignore-start: keep\n3|b = 2\n4|# simplify-ignore-end\n5|c = 3\n"
        raw_res = json.dumps({"content": numbered})
        results = mgr.invoke_hook(
            "transform_tool_result",
            tool_name="read_file",
            args={"path": str(target)},
            result=raw_res,
            session_id="cfg-sess",
        )
        assert results
        transformed = results[-1]
        assert "BLOCK_" in json.loads(transformed)["content"]
        assert "b = 2" not in json.loads(transformed)["content"]

    def test_sync_from_config_adds_updates_cache_dir_and_unregisters_on_toggle_off(self, tmp_path):
        dir_a = tmp_path / "cache-a"
        dir_b = tmp_path / "cache-b"
        state = {"cfg": {"hooks": {"agent_skills": {"sdd_cache": True, "sdd_cache_dir": str(dir_a)}}}}
        mgr = plugins.get_plugin_manager()

        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1
        assert len(mgr._hooks.get("post_tool_call", [])) == 1
        assert len(mgr._hooks.get("transform_tool_result", [])) == 1
        first_cb = mgr._hooks["pre_tool_call"][0]

        # Idempotent sync keeps identical callback
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert mgr._hooks["pre_tool_call"] == [first_cb]

        # Changing cache dir replaces old callback without stacking
        state["cfg"] = {"hooks": {"agent_skills": {"sdd_cache": True, "sdd_cache_dir": str(dir_b)}}}
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1
        assert mgr._hooks["pre_tool_call"][0] is not first_cb

        # Enabling simplify_ignore adds its 4 events cleanly
        state["cfg"] = {
            "hooks": {
                "agent_skills": {
                    "sdd_cache": True,
                    "sdd_cache_dir": str(dir_b),
                    "simplify_ignore": True,
                },
            },
        }
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 2
        assert len(mgr._hooks.get("on_session_end", [])) == 1

        # Toggling both OFF unregisters everything cleanly
        state["cfg"] = {"hooks": {"agent_skills": {"sdd_cache": False, "simplify_ignore": False}}}
        shell_hooks.sync_from_config(lambda: state["cfg"])
        for ev in (
            "pre_tool_call", "post_tool_call", "transform_tool_result",
            "on_session_end", "on_session_finalize",
        ):
            assert mgr._hooks.get(ev, []) == []

    def test_re_register_config_hooks_restores_agent_skills_after_force_reload(self, tmp_path, monkeypatch):
        cfg = {
            "hooks": {
                "agent_skills": {
                    "sdd_cache": True,
                    "sdd_cache_dir": str(tmp_path / "reload-cache"),
                    "simplify_ignore": True,
                },
            },
        }
        monkeypatch.setattr("hermes_cli.config.load_config", lambda: cfg)
        mgr = plugins.get_plugin_manager()
        shell_hooks.register_from_config(cfg)
        assert len(mgr._hooks.get("pre_tool_call", [])) == 2

        # Simulate PluginManager.discover_and_load(force=True) wiping _hooks
        mgr._hooks.clear()
        shell_hooks.re_register_config_hooks()
        assert len(mgr._hooks.get("pre_tool_call", [])) == 2
        assert len(mgr._hooks.get("post_tool_call", [])) == 1
        assert len(mgr._hooks.get("on_session_end", [])) == 1

    def test_safe_mode_skips_agent_skills_registration(self, monkeypatch):
        monkeypatch.setenv("HERMES_SAFE_MODE", "1")
        cfg = {"hooks": {"agent_skills": {"sdd_cache": True, "simplify_ignore": True}}}
        shell_hooks.register_from_config(cfg)
        mgr = plugins.get_plugin_manager()
        assert all(not cbs for cbs in mgr._hooks.values())

    def test_malformed_agent_skills_warns_and_preserves_existing_on_sync(self, caplog):
        mgr = plugins.get_plugin_manager()
        state = {"cfg": {"hooks": {"agent_skills": {"simplify_ignore": True}}}}
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1

        state["cfg"] = {"hooks": {"agent_skills": "not-a-mapping"}}
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            shell_hooks.sync_from_config(lambda: state["cfg"])
        assert "hooks.agent_skills" in caplog.text
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1

    def test_malformed_top_level_hooks_does_not_disarm_agent_skills_on_sync(self):
        mgr = plugins.get_plugin_manager()
        state = {"cfg": {"hooks": {"agent_skills": {"simplify_ignore": True}}}}
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1

        state["cfg"] = {"hooks": "not-a-dict"}
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1

    def test_malformed_sdd_cache_dir_does_not_stack_duplicate_hook_on_sync(self, tmp_path, caplog):
        mgr = plugins.get_plugin_manager()
        custom_dir = tmp_path / "custom-sdd"
        state = {"cfg": {"hooks": {"agent_skills": {"sdd_cache": True, "sdd_cache_dir": str(custom_dir)}}}}
        shell_hooks.sync_from_config(lambda: state["cfg"])
        assert len(mgr._hooks.get("pre_tool_call", [])) == 1
        first_cb = mgr._hooks["pre_tool_call"][0]

        state["cfg"] = {"hooks": {"agent_skills": {"sdd_cache": True, "sdd_cache_dir": 12345}}}
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            shell_hooks.sync_from_config(lambda: state["cfg"])
        assert "sdd_cache_dir" in caplog.text
        assert mgr._hooks.get("pre_tool_call", []) == [first_cb]


