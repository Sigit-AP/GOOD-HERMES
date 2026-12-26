"""Irisan C2 (DP-C): pin kontrak registrasi hook D apa adanya — TEST-ONLY.

Mengunci perilaku kini loader D (``agent/shell_hooks.py``) sebelum hook
framework mana pun disentuh oleh C3/C4:

1. ``pre_llm_call`` menerima ``{"context": "<str>"}`` → parsed ``{"context": ...}``.
2. Envelope Claude ``{"hookSpecificOutput": {...}}`` (bentuk ``session-start.sh``
   framework) → ``{"context": ...}`` lewat adapter ``_claude_session_envelope``
   (FIX-AUD-L; **pin lama envelope→None dicabut eksplisit** — fakta
   CONTRADICTED baris 1 DM9 / C-DM9-checker kini diperbaiki di loader).
   Payload setara ``{"context": ...}`` menghasilkan result sama persis;
   envelope asing/rusak tetap ``None`` (tak pernah ditebak).
3. ``transform_tool_result`` via shell → fallback ``_parse_context``
   (dict/None, **bukan** string pengganti) = F2 ``C-DM9-checker.md:56``;
   pemanggil ``tools/calls.py:377`` hanya mengambil string pertama.
4. Event asing (``PreToolUse``) di config → dibuang dengan warning.

Presisi F4 C-DP-C (*ter-parse* ≠ *efektif*): bentuk ``{"context": …}``
*ter-parse* untuk event mana pun lewat fallback ``_parse_response``
(``agent/shell_hooks.py:703``), bukan khusus ``pre_llm_call`` — yang membuat
hanya ``pre_llm_call`` efektif adalah sisi pemanggil (konteks dijahit ke
pesan pengguna, ``hooks.md:461``; ``agent/turn_context.py``), sedangkan event
observer return-ignored. Test di sini sengaja mem-pin parsing generik itu dan
**tidak** mengklaim injeksi untuk event observer.

Scope: mekanisme repo saja (U27 profil hidup tetap di C1, BLOCKED-PROBE di
``DB-C1-build.md``); test tidak membaca/menyentuh profil hidup ``~/.hermes`` —
registrasi selalu di ``HERMES_HOME`` tmp.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

from agent import shell_hooks


@pytest.fixture(autouse=True)
def _reset_registration_state():
    shell_hooks.reset_for_tests()
    yield
    shell_hooks.reset_for_tests()


def _py_hook_command(tmp_path: Path, name: str, stdout_text: str) -> str:
    """Real python hook script (cross-platform, no bash): drains stdin, emits
    ``stdout_text`` verbatim. Command quoted like
    ``tests/agent/test_shell_hooks.py`` fail-closed end-to-end tests."""
    path = tmp_path / name
    path.write_text(
        "import sys\n"
        "_payload = sys.stdin.read()\n"
        f"sys.stdout.write({stdout_text!r} + '\\n')\n",
        encoding="utf-8",
    )
    return f'"{sys.executable}" "{path}"'


CLAUDE_ENVELOPE = json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": "agent-skills loaded",
    },
})


# ── (1) pre_llm_call context diterima ─────────────────────────────────────


class TestPreLlmCallContextContract:
    def test_context_dict_parsed(self):
        r = shell_hooks._parse_response("pre_llm_call", '{"context": "hello ctx"}')
        assert r == {"context": "hello ctx"}

    def test_context_end_to_end_run_once(self, tmp_path):
        """Real subprocess through the production path (``run_once`` →
        ``_spawn`` → ``_evaluate_result``), not a mocked parser."""
        spec = shell_hooks.ShellHookSpec(
            event="pre_llm_call",
            command=_py_hook_command(tmp_path, "ctx.py", '{"context": "injected-ctx"}'),
        )
        result = shell_hooks.run_once(spec, {"session_id": "sess-c2"})
        assert result["error"] is None
        assert result["returncode"] == 0
        assert result["parsed"] == {"context": "injected-ctx"}

    @pytest.mark.parametrize("stdout", [
        '{"context": "   "}',   # whitespace-only: _parse_context requires non-empty
        '{"context": 123}',     # non-string context
        '{"other": "x"}',       # no context key at all
    ])
    def test_context_unusable_values_parse_to_none(self, stdout):
        assert shell_hooks._parse_response("pre_llm_call", stdout) is None


# ── (2) envelope Claude diterjemahkan (FIX-AUD-L; pin lama →None dicabut) ──


class TestClaudeEnvelopeTranslated:
    """Adapter protokol envelope Claude (FIX-AUD-L): ``hookSpecificOutput``
    SessionStart → ``{"context": …}``, identik dengan payload setara.

    Pin lama ``TestClaudeEnvelopeRejected`` (envelope → ``None``) dicabut
    eksplisit oleh perbaikan loader ini — bukti sebelum→sesudah di
    ``docs/comms/reports/FIX-AUD-L-envelope-build.md``. Sisi skrip adaptasi D
    tetap tidak memproduksi envelope (dipin di
    ``test_shell_hooks_session_start.py``); yang berubah hanya sisi parser.
    """

    @pytest.mark.parametrize("event", ["pre_llm_call", "on_session_start"])
    def test_session_start_envelope_translates_to_context(self, event):
        """Bentuk ``session-start.sh`` framework ter-``None``-kan kini
        diterjemahkan ke kanal konteks D pada event yang relevan."""
        assert shell_hooks._parse_response(event, CLAUDE_ENVELOPE) == {
            "context": "agent-skills loaded",
        }

    @pytest.mark.parametrize("event", ["pre_llm_call", "on_session_start"])
    def test_equivalent_context_payload_same_result(self, event):
        """Payload setara ``{"context": …}`` → result sama persis
        (klaim "result identik untuk payload setara")."""
        assert shell_hooks._parse_response(event, CLAUDE_ENVELOPE) == (
            shell_hooks._parse_response(event, '{"context": "agent-skills loaded"}')
        )

    def test_envelope_wins_over_top_level_context(self):
        """Payload membawa KEDUA encoding (top-level ``context`` + envelope)
        → envelope menang, sesuai docstring helper ``_claude_session_envelope``
        ("both present reads the envelope") — dipin di sini sebagai temuan
        minor checker C-FIX-envelope (precedence sebelumnya tak terpin)."""
        both = json.dumps({
            "context": "top-level",
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "envelope",
            },
        })
        assert shell_hooks._parse_response("on_session_start", both) == {
            "context": "envelope",
        }

    def test_envelope_end_to_end_run_once(self, tmp_path):
        spec = shell_hooks.ShellHookSpec(
            event="pre_llm_call",
            command=_py_hook_command(tmp_path, "envelope.py", CLAUDE_ENVELOPE),
        )
        result = shell_hooks.run_once(spec, {"session_id": "sess-c2"})
        assert result["returncode"] == 0
        assert result["parsed"] == {"context": "agent-skills loaded"}

    @pytest.mark.parametrize("stdout", [
        # envelope asing: hookEventName bukan SessionStart → tak diterjemahkan
        '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "x"}}',
        # additionalContext kosong / whitespace / non-string → tak diterjemahkan
        '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ""}}',
        '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "   "}}',
        '{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": 123}}',
        # holder non-dict / medan tambahan hilang → tak diterjemahkan
        '{"hookSpecificOutput": "not a dict"}',
        '{"hookSpecificOutput": {"hookEventName": "SessionStart"}}',
    ])
    def test_unknown_or_malformed_envelope_stays_none(self, stdout):
        """Envelope asing/rusak tak pernah ditebak ke pemetaan — aman ``None``."""
        assert shell_hooks._parse_response("on_session_start", stdout) is None

    def test_envelope_on_blocking_event_without_context_channel_stays_none(self):
        """``pre_tool_call`` berparser blokir tanpa kanal konteks: envelope
        terdekode lalu ditolak parser event-nya → tetap ``None`` — tak
        dipaksa masuk jalur yang salah (konsisten payload setara)."""
        assert shell_hooks._parse_response("pre_tool_call", CLAUDE_ENVELOPE) is None


# ── (3) transform via shell bukan string pengganti (F2) ───────────────────


class TestTransformShellCannotReplace:
    def test_context_fallback_is_dict_not_string(self):
        r = shell_hooks._parse_response(
            "transform_tool_result", '{"context": "replacement text"}',
        )
        assert r == {"context": "replacement text"}
        assert isinstance(r, dict)
        assert not isinstance(r, str)

    def test_bare_json_string_stdout_parses_to_none(self):
        """Shell pun tak bisa mengembalikan string pengganti sebagai JSON
        string telanjang: ``_parse_response`` hanya menerima objek JSON."""
        assert shell_hooks._parse_response(
            "transform_tool_result", json.dumps("replacement text"),
        ) is None

    def test_context_end_to_end_run_once_is_dict(self, tmp_path):
        spec = shell_hooks.ShellHookSpec(
            event="transform_tool_result",
            command=_py_hook_command(tmp_path, "transform.py", '{"context": "replacement text"}'),
        )
        result = shell_hooks.run_once(spec, {
            "tool_name": "terminal", "args": {"command": "ls"}, "result": "ORIGINAL",
        })
        assert result["returncode"] == 0
        assert result["parsed"] == {"context": "replacement text"}
        assert isinstance(result["parsed"], dict)

    def test_shell_callback_returns_dict_not_string(self, tmp_path):
        """F2 at the production firing boundary: the callback ``invoke_hook``
        actually calls (``_make_callback`` → ``_spawn`` →
        ``_evaluate_result``) yields a dict for a shell
        ``transform_tool_result`` hook — never the replacement string the
        Python-plugin contract expects (``tools/calls.py:377`` takes the
        first *string* return; read, not executed here — see report §Deviasi).
        Bila parser shell kelak diubah mengembalikan string, test ini harus
        gagal dan kontraknya diperbarui eksplisit."""
        spec = shell_hooks.ShellHookSpec(
            event="transform_tool_result",
            command=_py_hook_command(
                tmp_path, "transform.py", '{"context": "replacement text"}',
            ),
        )
        cb = shell_hooks._make_callback(spec)
        result = cb(tool_name="terminal", args={"command": "ls"}, result="ORIGINAL")
        assert result == {"context": "replacement text"}
        assert isinstance(result, dict)
        assert not isinstance(result, str)


# ── F4: parsing generik, efektivitas sisi pemanggil ───────────────────────


class TestContextParsingIsGenericParseNotEffective:
    @pytest.mark.parametrize("event", [
        "pre_llm_call", "on_session_start", "post_tool_call", "transform_tool_result",
    ])
    def test_context_parses_for_every_event(self, event):
        """``{"context": …}`` ter-parse untuk event mana pun (fallback
        ``_parse_context``, ``shell_hooks.py:703``) — termasuk observer yang
        return-nya diabaikan pemanggil. Test ini mem-pin PARSING, bukan
        efektivitas; efektivitas ``pre_llm_call`` adalah klaim sisi
        pemanggil (``hooks.md:461``), bukan klaim parser."""
        assert shell_hooks._parse_response(event, '{"context": "x"}') == {"context": "x"}


# ── (4) event asing tak-beralias dibuang (B4 I1: PreToolUse/PostToolUse beralias) ──


class TestForeignEventDiscarded:
    def test_valid_hooks_surface(self):
        from hermes_cli.plugins import VALID_HOOKS

        assert "pre_llm_call" in VALID_HOOKS
        assert "transform_tool_result" in VALID_HOOKS
        assert "on_session_start" in VALID_HOOKS
        # Nama event host Claude tidak pernah ditambahkan ke VALID_HOOKS (tetap 51 snake_case).
        for foreign in ("PreToolUse", "PostToolUse", "SessionStart", "Stop"):
            assert foreign not in VALID_HOOKS

    def test_unknown_event_dropped_with_warning(self, caplog):
        # B4 I1: PreToolUse/PostToolUse diterjemahkan oleh adapter; event asing
        # tak-beralias (Stop, SessionStart, dsb.) tetap dibuang dengan warning.
        hooks_cfg = {"Stop": [{"command": "/tmp/hook.sh"}]}
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            specs, complete = shell_hooks._parse_hooks(hooks_cfg)
        assert specs == []
        assert complete is False
        assert "unknown hook event" in caplog.text
        assert "Stop" in caplog.text

    def test_mixed_config_keeps_valid_drops_foreign(self, caplog):
        cfg = {
            "Stop": [{"command": "/tmp/foreign.sh"}],
            "pre_llm_call": [{"command": "/tmp/valid.sh"}],
        }
        with caplog.at_level(logging.WARNING, logger="agent.shell_hooks"):
            specs = shell_hooks._parse_hooks_block(cfg)
        assert [s.event for s in specs] == ["pre_llm_call"]
        assert specs[0].command == "/tmp/valid.sh"
        assert "Stop" in caplog.text

    def test_unknown_event_never_registered(self, tmp_path, monkeypatch):
        from hermes_cli import plugins

        monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
        monkeypatch.setenv("HERMES_ACCEPT_HOOKS", "1")
        plugins._plugin_manager = plugins.PluginManager()

        cfg = {"hooks": {"Stop": [{"command": "/tmp/foreign.sh"}]}}
        assert shell_hooks.register_from_config(cfg, accept_hooks=True) == []
        mgr = plugins.get_plugin_manager()
        assert mgr._hooks.get("Stop", []) == []
