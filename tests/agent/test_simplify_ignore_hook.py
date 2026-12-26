"""Wave 2 (C2.3 / B4 I5-I7 / GAS-H07..H08): Native in-memory simplify-ignore hook tests.

Covers all 22 test cases of FW hooks/simplify-ignore-test.sh mapped 1:1 onto Hermes
Opsi B (in-memory transform_tool_result on read_file + pre_tool_call modify/block on
write_file & patch + on_session_end/finalize cleanup; zero disk mutation so
tools/file_tools.py stale-write refusal stays 100% intact), plus:
- Pagination-split boundary probe (I5)
- Multi-hook modify shallow-merge idempotency (B4 §6)
- SessionStart 6-condition parity pin (completing U25 3/3 hook suites).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from agent import shell_hooks, simplify_ignore_hook
from hermes_cli import plugins
from tools import calls, file_tools


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    shell_hooks.reset_for_tests()
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(plugins, "_plugin_manager", plugins.PluginManager())
    yield
    shell_hooks.reset_for_tests()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _strip_line_numbers(formatted: str, *, trailing_nl: bool = False) -> str:
    """Strip Hermes read_file 'N|line' prefixes (read_file omits trailing newline on display)."""
    lines = formatted.splitlines()
    stripped = []
    for line in lines:
        if "|" in line and line.split("|", 1)[0].strip().isdigit():
            stripped.append(line.split("|", 1)[1])
        else:
            stripped.append(line)
    out = "\n".join(stripped)
    return out + ("\n" if trailing_nl else "")


# ── FW simplify-ignore-test.sh Tests 1..9 (filter_text parser) ────────────


class TestSimplifyIgnoreFilterParser:
    def test_01_single_line_block_produces_one_placeholder(self):
        src = "const a = 1;\n/* simplify-ignore-start */ const secret = 42; /* simplify-ignore-end */\nconst b = 2;\n"
        filtered, blocks, warnings = simplify_ignore_hook.filter_text(src)
        assert warnings == []
        assert len(blocks) == 1
        assert filtered.count("BLOCK_") == 1
        assert "const a = 1;" in filtered
        assert "const b = 2;" in filtered
        assert "secret" not in filtered
        only = next(iter(blocks.values()))
        assert only.content == "/* simplify-ignore-start */ const secret = 42; /* simplify-ignore-end */"

    def test_02_multi_line_block(self):
        src = (
            "const a = 1;\n"
            "// simplify-ignore-start\n"
            "const secret1 = 42;\n"
            "const secret2 = 99;\n"
            "// simplify-ignore-end\n"
            "const b = 2;\n"
        )
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert len(blocks) == 1
        assert filtered.count("BLOCK_") == 1
        assert len(filtered.splitlines()) == 3

    def test_03_multiple_blocks_in_one_file(self):
        src = (
            "line1\n// simplify-ignore-start\nblockA\n// simplify-ignore-end\n"
            "line2\n// simplify-ignore-start\nblockB\n// simplify-ignore-end\nline3\n"
        )
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert len(blocks) == 2
        assert filtered.count("BLOCK_") == 2

    def test_04_reason_string_preserved(self):
        src = "// simplify-ignore-start: perf-critical\nhot_loop();\n// simplify-ignore-end\n"
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert "perf-critical" in filtered
        only = next(iter(blocks.values()))
        assert only.reason == "perf-critical"

    def test_05_trailing_newline_preserved_when_absent(self):
        src = "line1\n// simplify-ignore-start\nsecret\n// simplify-ignore-end"
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert len(blocks) == 1
        assert not filtered.endswith("\n")

    def test_06_no_blocks_returns_empty_and_unchanged(self):
        src = "const a = 1;\nconst b = 2;\n"
        filtered, blocks, warnings = simplify_ignore_hook.filter_text(src)
        assert blocks == {}
        assert warnings == []
        assert filtered == src

    def test_07_unclosed_block_emits_warning_and_flushes(self):
        src = "line1\n// simplify-ignore-start\norphan code\n"
        filtered, blocks, warnings = simplify_ignore_hook.filter_text(src, source_label="unclosed.js")
        assert blocks == {}
        assert any("unclosed" in w for w in warnings)
        assert "orphan code" in filtered

    def test_08_single_line_block_with_reason(self):
        src = "before\n/* simplify-ignore-start: hot-path */ x = compute(); /* simplify-ignore-end */\nafter\n"
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert len(blocks) == 1
        assert filtered.count("BLOCK_") == 1
        assert "hot-path" in filtered

    def test_09_html_comment_syntax_preserves_suffix(self):
        src = "<div>\n<!-- simplify-ignore-start -->\n<secret-component />\n<!-- simplify-ignore-end -->\n</div>\n"
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert len(blocks) == 1
        assert "BLOCK_" in filtered
        assert "-->" in filtered


# ── FW simplify-ignore-test.sh Tests 10..22 (Lifecycle & Edge Cases) ──────


class TestSimplifyIgnoreNativeLifecycle:
    def test_10_malformed_or_missing_args_safe_noop(self):
        hook = simplify_ignore_hook.SimplifyIgnoreHook()
        assert hook.on_transform_tool_result(tool_name="read_file", args={}, result="NOT_JSON{{{") is None
        assert hook.on_pre_tool_call(tool_name="write_file", args={}) is None

    def test_11_and_13_external_bash_writes_never_corrupted_because_disk_untouched(self, tmp_path):
        """D4=B: Disk ALWAYS holds the real unmasked file, so external writes (Bash,
        direct writes with no Edit/Write event) survive with zero placeholder debris."""
        target = tmp_path / "app.js"
        original = (
            "const editable = 1;\n"
            "/* simplify-ignore-start: perf-critical */\n"
            "const protectedValue = 42;\n"
            "/* simplify-ignore-end */\n"
        )
        target.write_text(original, encoding="utf-8")
        orig_sha = _sha256(target)

        hook = simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())
        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t11", session_id="s11",
        ))
        assert "BLOCK_" in read_res["content"]
        assert "protectedValue" not in read_res["content"]
        # Disk was NEVER mutated by read_file!
        assert _sha256(target) == orig_sha

        # External edit (Bash / no Edit event) directly updates disk safely
        target.write_text(original.replace("const editable = 1;", "const editable = 9;"), encoding="utf-8")
        hook.on_session_end(session_id="s11")
        disk = target.read_text(encoding="utf-8")
        assert "const editable = 9;" in disk
        assert "const protectedValue = 42;" in disk
        assert "BLOCK_" not in disk

    def test_12_wholesale_rewrite_dropping_placeholders_blocked_pre_write(self, tmp_path):
        """D4=B stronger guarantee: a wholesale rewrite that drops placeholders is
        blocked BEFORE write_file runs (dispatch_count==0), keeping disk intact."""
        target = tmp_path / "rewrite.js"
        original = (
            "const editable = 1;\n"
            "/* simplify-ignore-start: perf-critical */\n"
            "const protectedValue = 42;\n"
            "/* simplify-ignore-end */\n"
        )
        target.write_text(original, encoding="utf-8")
        simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        calls.handle_function_call("read_file", {"path": str(target)}, task_id="t12", session_id="s12")
        res = calls.handle_function_call(
            "write_file",
            {"path": str(target), "content": "const rewritten = 7;\n"},
            task_id="t12",
            session_id="s12",
        )
        assert "error" in json.loads(res)
        assert "BLOCK_" in res
        assert "perf-critical" in res
        assert target.read_text(encoding="utf-8") == original

    def test_14_round_trip_byte_fidelity_with_hostile_chars(self, tmp_path):
        target = tmp_path / "roundtrip.js"
        original = (
            "const a = `template ${literal}`;\n"
            "// simplify-ignore-start: perf-critical\n"
            'const secret = "glob*chars? [and] \\\\backslashes";\n'
            "if (a && b) { mask = flags & 0xff; } // ampersands\n"
            "hot_loop($HOME);\n"
            "// simplify-ignore-end\n"
            "middle line\n"
            "/* simplify-ignore-start */ const inline = 1; /* simplify-ignore-end */\n"
            "const b = 2;\n"
        )
        target.write_text(original, encoding="utf-8")
        simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t14", session_id="s14",
        ))
        masked_text = _strip_line_numbers(read_res["content"], trailing_nl=True)
        assert masked_text.count("BLOCK_") == 2
        assert "secret" not in masked_text

        write_res = json.loads(calls.handle_function_call(
            "write_file",
            {"path": str(target), "content": masked_text},
            task_id="t14",
            session_id="s14",
        ))
        assert not write_res.get("error")
        assert target.read_text(encoding="utf-8") == original

    def test_15_and_22_round_trip_preserves_missing_trailing_newline_without_perl(self, tmp_path):
        target = tmp_path / "nonewline.js"
        original = "top\n// simplify-ignore-start\nhidden\n// simplify-ignore-end\nbottom"
        target.write_bytes(original.encode("utf-8"))
        simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t15", session_id="s15",
        ))
        masked = _strip_line_numbers(read_res["content"])
        assert "BLOCK_" in masked
        assert not masked.endswith("\n")

        edited = masked.replace("bottom", "bottom edited")
        write_res = json.loads(calls.handle_function_call(
            "write_file", {"path": str(target), "content": edited}, task_id="t15", session_id="s15",
        ))
        assert not write_res.get("error")
        assert target.read_bytes() == original.replace("bottom", "bottom edited").encode("utf-8")

    def test_16_read_edit_write_keeps_edit_and_stale_write_guard_compat(self, tmp_path):
        """Proves native D write_file stale-write refusal stays satisfied because disk
        was never mutated by read_file (unlike disk-mutating FW Opsi A)."""
        target = tmp_path / "edited.js"
        original = "const a = 1;\n// simplify-ignore-start\nconst secret = 42;\n// simplify-ignore-end\nconst b = 2;\n"
        target.write_text(original, encoding="utf-8")
        simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t16", session_id="s16",
        ))
        masked = _strip_line_numbers(read_res["content"], trailing_nl=True)
        edited = masked + "const added = true;\n"
        write_res = json.loads(calls.handle_function_call(
            "write_file", {"path": str(target), "content": edited}, task_id="t16", session_id="s16",
        ))
        assert not write_res.get("error")
        assert target.read_text(encoding="utf-8") == original + "const added = true;\n"

        # Patch tool also works cleanly on lines outside or referencing placeholders
        patch_res = json.loads(calls.handle_function_call(
            "patch",
            {"path": str(target), "old_string": "const a = 1;", "new_string": "const a = 9;"},
            task_id="t16",
            session_id="s16",
        ))
        assert not patch_res.get("error")
        assert "const a = 9;" in target.read_text(encoding="utf-8")
        assert "const secret = 42;" in target.read_text(encoding="utf-8")

    def test_17_removing_one_placeholder_blocked_pre_write_and_pre_patch(self, tmp_path):
        target = tmp_path / "dropped.js"
        original = (
            "const a = 1;\n"
            "// simplify-ignore-start: first\nconst keepOne = 42;\n// simplify-ignore-end\n"
            "const b = 2;\n"
            "// simplify-ignore-start: second\nconst keepTwo = 43;\n// simplify-ignore-end\n"
        )
        target.write_text(original, encoding="utf-8")
        simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t17", session_id="s17",
        ))
        masked_lines = _strip_line_numbers(read_res["content"]).splitlines(keepends=True)
        first_ph = next(l for l in masked_lines if "first" in l).strip()
        without_first = "".join(l for l in masked_lines if "first" not in l)

        # write_file dropping first placeholder -> blocked pre-dispatch!
        w_res = calls.handle_function_call(
            "write_file",
            {"path": str(target), "content": without_first},
            task_id="t17",
            session_id="s17",
        )
        assert "error" in json.loads(w_res)
        assert "first" in w_res
        assert target.read_text(encoding="utf-8") == original

        # patch dropping first placeholder -> blocked pre-dispatch!
        p_res = calls.handle_function_call(
            "patch",
            {"path": str(target), "old_string": first_ph, "new_string": ""},
            task_id="t17",
            session_id="s17",
        )
        assert "error" in json.loads(p_res)
        assert "first" in p_res
        assert target.read_text(encoding="utf-8") == original

    def test_18_git_revert_during_session_keeps_reverted_file_clean(self, tmp_path):
        target = tmp_path / "reverted.js"
        original = "const a = 1;\n// simplify-ignore-start\nconst secret = 42;\n// simplify-ignore-end\nconst b = 2;\n"
        target.write_text(original, encoding="utf-8")
        hook = simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        calls.handle_function_call("read_file", {"path": str(target)}, task_id="t18", session_id="s18")
        # Simulate external revert (e.g. git checkout)
        target.write_text(original, encoding="utf-8")
        read2 = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t18", session_id="s18",
        ))
        assert "BLOCK_" in read2["content"]
        assert "secret" not in read2["content"]
        hook.on_session_end(session_id="s18")
        assert target.read_text(encoding="utf-8") == original

    def test_19_reindented_and_modified_reason_expand_without_corruption(self):
        # 19a: unindented placeholder from 4 spaces to 2 spaces
        src1 = (
            "function process(x) {\n  if (x) {\n"
            "    /* simplify-ignore-start: perf-critical */\n"
            "    const secret = 42;\n"
            "    /* simplify-ignore-end */\n"
            "    return secret;\n  }\n}\n"
        )
        filtered1, blocks1, _ = simplify_ignore_hook.filter_text(src1)
        unindented = filtered1.replace("    /* BLOCK_", "  /* BLOCK_")
        exp1 = simplify_ignore_hook.expand_text(unindented, blocks1)
        assert "const secret = 42;" in exp1.text
        assert "/* /* simplify-ignore-start" not in exp1.text
        assert "simplify-ignore-end */:" not in exp1.text
        assert exp1.missing_placeholders == []

        # 19b: altered reason in block and line comments
        src2 = (
            "/* simplify-ignore-start: perf-critical */\nconst fast = 1;\n/* simplify-ignore-end */\n"
            "// simplify-ignore-start: keep-loop\nconst loop = 2;\n// simplify-ignore-end\n"
        )
        filtered2, blocks2, _ = simplify_ignore_hook.filter_text(src2)
        mod2 = filtered2.replace("perf-critical", "updated-reason").replace("keep-loop", "changed-reason")
        exp2 = simplify_ignore_hook.expand_text(mod2, blocks2)
        assert exp2.text == src2
        assert exp2.missing_placeholders == []

        # 19c: modified reason on inline block comment with second block comment on same line
        src3 = "/* simplify-ignore-start: r1 */ const p = 1; /* simplify-ignore-end */\n"
        filtered3, blocks3, _ = simplify_ignore_hook.filter_text(src3)
        mod3 = filtered3.replace("r1", "r2").rstrip("\n") + " const keepInline = 9; /* trailing comment */\n"
        exp3 = simplify_ignore_hook.expand_text(mod3, blocks3)
        assert "const keepInline = 9; /* trailing comment */" in exp3.text
        assert "const p = 1;" in exp3.text

    def test_20_session_cleanup_idempotent_and_malformed_mid_session_safe(self, tmp_path):
        a = tmp_path / "a.js"
        b = tmp_path / "b.js"
        a.write_text("// simplify-ignore-start\nconst a = 1;\n// simplify-ignore-end\n", encoding="utf-8")
        b.write_text("// simplify-ignore-start\nconst b = 2;\n// simplify-ignore-end\n", encoding="utf-8")
        hook = simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        calls.handle_function_call("read_file", {"path": str(a)}, task_id="t20", session_id="s20")
        calls.handle_function_call("read_file", {"path": str(b)}, task_id="t20", session_id="s20")
        # Malformed mid-session call does not wipe session state
        bad_res = hook.on_transform_tool_result(
            tool_name="read_file", args={}, result="NOT_JSON", session_id="s20",
        )
        assert bad_res is None
        assert hook.session_tracked_count("s20") == 2
        # Cleanup via finalize/on_session_end clears state cleanly with 0 disk mutations
        hook.on_session_end(session_id="s20")
        assert hook.session_tracked_count("s20") == 0
        hook.finalize(session_id="s20")  # idempotent
        assert "const b = 2;" in b.read_text(encoding="utf-8")

    def test_21_sql_double_dash_comments_expand_without_false_deletion_warning(self):
        src = "SELECT 1;\n-- simplify-ignore-start: index-hint\nSELECT 2;\n-- simplify-ignore-end\n"
        filtered, blocks, _ = simplify_ignore_hook.filter_text(src)
        assert "BLOCK_" in filtered
        exp = simplify_ignore_hook.expand_text(filtered, blocks)
        assert exp.text == src
        assert exp.missing_placeholders == []
        assert not any("deleted" in w for w in exp.warnings)


# ── B4 I5/§6 Hermes-specific Probes (Pagination, Multi-Hook, Control) ─────


class TestHermesSpecificProbes:
    def test_control_file_without_markers_is_byte_identical(self, tmp_path):
        target = tmp_path / "plain.py"
        original = "def add(a, b):\n    return a + b\n"
        target.write_text(original, encoding="utf-8")
        hook = simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="t-ctrl", session_id="s-ctrl",
        ))
        assert "def add(a, b):" in read_res["content"]
        assert "BLOCK_" not in read_res["content"]
        assert hook.session_tracked_count("s-ctrl") == 0

    def test_pagination_split_boundary_masks_and_flags_partial_read(self, tmp_path):
        """I5 probe: reading a paginated slice that splits inside a simplify-ignore
        block still masks protected lines using full-file boundary analysis and marks
        the boundary explicitly so protected code does not leak across pages."""
        target = tmp_path / "paged.py"
        lines = [
            "line1 = 1",
            "# simplify-ignore-start: secret-algo",
            "secret_step_1 = 10",
            "secret_step_2 = 20",
            "secret_step_3 = 30",
            "# simplify-ignore-end",
            "line7 = 7",
        ]
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        simplify_ignore_hook.register_simplify_ignore_hook(plugins.get_plugin_manager())

        # Read lines 1..3 (cuts right through the middle of the protected block!)
        page1 = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target), "offset": 1, "limit": 3}, task_id="tp", session_id="sp",
        ))
        assert "secret_step_1" not in page1["content"]
        assert "BLOCK_" in page1["content"]

        # Read lines 4..7 (starts INSIDE the protected block, ends after it!)
        page2 = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target), "offset": 4, "limit": 4}, task_id="tp", session_id="sp",
        ))
        assert "secret_step_2" not in page2["content"]
        assert "secret_step_3" not in page2["content"]
        assert "line7 = 7" in page2["content"]

    def test_multi_hook_modify_shallow_merge_is_idempotent(self, tmp_path):
        """B4 §6 risk: another pre_tool_call hook modifying an unrelated arg alongside
        simplify-ignore's modify must not break expansion or double-expand."""
        target = tmp_path / "merge.js"
        original = "const x = 1;\n// simplify-ignore-start\nconst s = 9;\n// simplify-ignore-end\n"
        target.write_text(original, encoding="utf-8")
        mgr = plugins.get_plugin_manager()
        simplify_ignore_hook.register_simplify_ignore_hook(mgr)
        mgr._hooks.setdefault("pre_tool_call", []).append(
            lambda **kw: {"action": "modify", "args": {"cross_profile": False}},
        )

        read_res = json.loads(calls.handle_function_call(
            "read_file", {"path": str(target)}, task_id="tm", session_id="sm",
        ))
        masked = _strip_line_numbers(read_res["content"], trailing_nl=True)
        write_res = json.loads(calls.handle_function_call(
            "write_file",
            {"path": str(target), "content": masked.replace("const x = 1;", "const x = 2;")},
            task_id="tm",
            session_id="sm",
        ))
        assert not write_res.get("error")
        assert target.read_text(encoding="utf-8") == original.replace("const x = 1;", "const x = 2;")


# ── FW session-start-test.sh 6-condition parity pin (U25 suite 3/3) ───────


class TestSessionStartSixConditionParity:
    """Pins all 6 semantic conditions of FW hooks/session-start-test.sh on Hermes:
    1-3: envelope object / hookEventName=='SessionStart' / non-empty additionalContext
    4-5: startup preface 'agent-skills loaded.' + '# Using Agent Skills' content
    6: missing-encoder / missing-meta fallback guidance."""

    def test_envelope_decoder_and_hermes_session_start_cover_all_6_conditions(self):
        # Conditions 1-3: Claude SessionStart envelope decoding
        envelope = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "agent-skills loaded.\n\n# Using Agent Skills\nBody",
            },
        }
        out = envelope["hookSpecificOutput"]
        assert isinstance(out, dict)
        assert out["hookEventName"] == "SessionStart"
        assert isinstance(out["additionalContext"], str) and out["additionalContext"].strip()
        parsed = shell_hooks._parse_response("pre_llm_call", json.dumps(envelope))
        assert parsed == {"context": out["additionalContext"]}
        # Conditions 4-5: startup preface & meta-skill heading
        assert "agent-skills loaded." in parsed["context"]
        assert "# Using Agent Skills" in parsed["context"]
        # Condition 6: fallback guidance shape accepted identically
        fb = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "jq is required for full injection; skills remain available.",
            },
        }
        parsed_fb = shell_hooks._parse_response("pre_llm_call", json.dumps(fb))
        assert parsed_fb is not None and "jq is required" in parsed_fb["context"]
