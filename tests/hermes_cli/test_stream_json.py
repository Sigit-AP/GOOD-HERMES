"""``hermes chat -q … --format stream-json`` emits a parseable JSONL event stream and nothing else on stdout."""

import json
from io import StringIO

import pytest

from hermes_cli.stream_json import StreamJsonEmitter


def _events(capsys):
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line]


def test_emitter_event_stream_is_valid_jsonl(capsys):
    emitter = StreamJsonEmitter(model="test-model", session_id="s-1")
    emitter.on_text_delta("hel")
    emitter.on_text_delta("\n  ")  # whitespace deltas are part of the answer and must be forwarded verbatim
    emitter.on_text_delta("lo")
    emitter.on_text_delta(None)  # the turn-end sentinel the agent sends
    emitter.on_text_delta("")
    emitter.on_tool_progress("tool.started", "read_file", "preview", {"path": "x"}, tool_call_id="call-a")
    emitter.on_tool_progress("tool.started", "read_file", "preview", {"path": "y"}, tool_call_id="call-b")
    emitter.on_tool_progress("reasoning.available", "_thinking", "hmm", None)  # not part of the protocol
    emitter.on_tool_progress("tool.completed", "read_file", None, None, tool_call_id="call-b", result="y")
    emitter.on_tool_progress("tool.completed", "read_file", None, None, tool_call_id="call-a", duration=0.5,
                             is_error=False, result="x" * 6000)
    code = emitter.emit_result({"final_response": "", "failed": True, "error": "boom", "input_tokens": 3}, exit_code=0)

    events = _events(capsys)
    assert [e["type"] for e in events] == ["system", "text", "text", "text", "tool_use", "tool_use", "tool_result",
                                           "tool_result", "result"]
    assert "".join(e["text"] for e in events if e["type"] == "text") == "hel\n  lo"
    assert events[0]["subtype"] == "init" and events[0]["model"] == "test-model"
    assert events[4]["input"] == {"path": "x"} and events[4]["tool_call_id"] == "call-a"
    # concurrent same-name calls: each result pairs with its own start, not the last-started one
    assert [e["tool_call_id"] for e in events if e["type"] == "tool_result"] == ["call-b", "call-a"]
    assert events[6]["duration_ms"] < 500
    assert events[7]["duration_ms"] == 500 and events[7]["output"].endswith("...") and len(events[7]["output"]) == 5003
    assert code == 1 and events[-1] == {**events[-1], "exit_code": 1, "error": "boom", "session_id": "s-1"}
    assert events[-1]["tokens"]["input"] == 3
    assert all("timestamp" in e for e in events)


def _run_stream_json_chat(monkeypatch, capsys, run_turn, credentials_ok=True, *,
                          argv=None, on_create=None, on_submit=None, voice_stopped=False,
                          deadline_peer=None, on_disconnect=None):
    """parser → cmd_chat → gateway transport with a deterministic fake authority peer.

    ``run_turn(peer)`` plays the authority: it queues the execution events a turn would publish and
    returns the terminal ``message.complete`` payload (or raises ``KeyboardInterrupt`` for Ctrl-C).
    """
    import asyncio
    from contextlib import asynccontextmanager

    import hermes_cli.main as cli_entry
    from hermes_cli import gateway_chat, gateway_chat_startup
    from hermes_cli._parser import build_top_level_parser

    class Peer:
        def __init__(self):
            self.events = asyncio.Queue()

        def emit(self, kind, payload, admission="adm-1"):
            self.events.put_nowait({"method": "event", "params": {
                "type": kind, "session_id": "session-123", "admission_id": admission, "payload": payload}})

        async def rpc(self, method, **params):
            if deadline_peer is not None and method.startswith("prompt."):
                return await deadline_peer(method, params)
            if method == "runtime.describe":
                return {"session_create": {"sources": ["cli"],
                                           "parameters": ["cwd", "model", "request_id", "source", "skills"]}}
            if method == "session.create":
                if on_create:
                    on_create(params)
                return {"stored_session_id": "session-123", "info": {"model": "test-model"}}
            if method == "prompt.receipt":  # the settled result the exit code is judged from
                return {"status": "terminal", "result": {"completed": True, "final_response": "hello"}}
            assert method == "prompt.submit"
            if on_submit:
                on_submit(params)
            if voice_stopped:
                return {"voice_stopped": True}
            self.emit("message.complete", {**run_turn(self), "admission_id": "adm-1"})
            return {"admission_id": "adm-1"}

    @asynccontextmanager
    async def connected():
        try:
            yield Peer()
        finally:
            if on_disconnect:
                on_disconnect()

    monkeypatch.setattr(gateway_chat, "connect_gateway", connected)
    monkeypatch.setattr(gateway_chat_startup, "ensure_launch_provider", lambda _args: credentials_ok)
    monkeypatch.setattr(cli_entry, "_resolve_use_tui", lambda _args: pytest.fail("TUI resolution consulted"))
    monkeypatch.setattr(cli_entry, "_confirm_startup_expensive_model_override", lambda _a: None)
    monkeypatch.setattr(cli_entry, "_warn_retired_xai_models", lambda: None)
    monkeypatch.setattr("hermes_cli.quiet_single_query.continue_quiet_notify_completions", lambda *_a, **_k: None)

    parser, _, _ = build_top_level_parser()
    args = parser.parse_args(argv or ["chat", "-q", "hello", "--format", "stream-json"])
    with pytest.raises(SystemExit) as exc_info:
        cli_entry.cmd_chat(args)
    return exc_info.value.code, _events(capsys)


def _ok_turn(peer):
    peer.emit("message.delta", {"text": "hello"})
    peer.emit("tool.start", {"tool_call_id": "c1", "tool_name": "read_file", "args": {"path": "f"}})
    peer.emit("tool.complete", {"tool_call_id": "c1", "tool_name": "read_file", "args": {"path": "f"},
                                "is_error": False, "result": "contents"})
    return {"text": "hello", "outcome": "completed"}


def _interrupted_turn(_peer):
    raise KeyboardInterrupt


def test_query_file_stdin_reaches_gateway_with_skills_and_cwd(tmp_path, monkeypatch, capsys):
    prompt = "Review café.\nPreserve this line.\n"
    monkeypatch.setattr("sys.stdin", StringIO(prompt))
    created, submitted = [], []
    code, events = _run_stream_json_chat(
        monkeypatch, capsys, _ok_turn, on_create=created.append, on_submit=submitted.append,
        argv=["chat", "--query-file", "-", "--format", "stream-json",
              "--skills", "code-review-and-quality", "--in", str(tmp_path)],
    )
    assert code == events[-1]["exit_code"] == 0
    assert len(created) == len(submitted) == 1
    assert created[0]["cwd"] == str(tmp_path.resolve())
    assert created[0]["skills"] == ["code-review-and-quality"]
    assert submitted[0]["text"] == prompt and submitted[0]["finite"] is True


def test_stream_json_closes_when_voice_stop_admits_no_turn(monkeypatch, capsys):
    def unexpected_turn(_peer):
        pytest.fail("voice stop admitted a model turn")

    code, events = _run_stream_json_chat(monkeypatch, capsys, unexpected_turn, voice_stopped=True)
    assert [event["type"] for event in events] == ["system", "result"]
    assert code == events[-1]["exit_code"] == 3
    assert "admitted" in events[-1]["error"]


@pytest.mark.parametrize(("receipt", "expected"), [
    ({"status": "terminal", "outcome": "cancelled"}, "cancelled"),
    ({"status": "terminal", "outcome": "interrupted"}, "interrupted"),
    ({"status": "terminal", "outcome": "completed"}, "completed"),
    ({"status": "started"}, "unconfirmed"),
    (None, "unconfirmed"),
])
def test_turn_deadline_only_reports_a_confirmed_terminal_outcome(monkeypatch, capsys, receipt, expected):
    import asyncio

    calls = []

    async def peer(method, params):
        calls.append((method, params))
        if method == "prompt.submit":
            if receipt is None:
                await asyncio.Event().wait()
            return {"admission_id": "adm-1"}
        if method == "prompt.cancel":
            # The cancellation acknowledgement alone is deliberately not authoritative here.
            return {"admission_id": "adm-1", "status": "terminal", "outcome": "cancelled"}
        assert method == "prompt.receipt"
        return {"admission_id": "adm-1", **receipt}

    code, events = _run_stream_json_chat(
        monkeypatch, capsys, _ok_turn, deadline_peer=peer,
        argv=["chat", "-q", "hello", "--format", "stream-json", "--turn-timeout", "2"],
    )
    assert code == events[-1]["exit_code"] == 124
    assert events[-1]["deadline_outcome"] == expected
    assert [event["type"] for event in events] == ["system", "result"]
    assert [method for method, _ in calls] == (
        ["prompt.submit"] if receipt is None else ["prompt.submit", "prompt.cancel", "prompt.receipt"]
    )
    for _, params in calls[1:]:
        assert params == {"session_id": "session-123", "admission_id": "adm-1"}


@pytest.mark.parametrize(("failure", "expected"), [
    ("cancel-refused", "completed"),
    ("foreign-receipt", "unconfirmed"),
    ("disconnected", "unconfirmed"),
    ("cancel-stalled", "unconfirmed"),
])
def test_turn_deadline_partial_rpc_failure(monkeypatch, capsys, failure, expected):
    import asyncio

    from hermes_cli.gateway_client import GatewayRPCError

    calls, cleanup = [], []

    async def peer(method, _params):
        calls.append(method)
        if method == "prompt.submit":
            return {"admission_id": "adm-1"}
        if method == "prompt.cancel":
            if failure == "cancel-refused":
                raise GatewayRPCError("stale_generation")
            if failure == "cancel-stalled":
                try:
                    await asyncio.Event().wait()
                finally:
                    cleanup.append("cancel wait unwound")
            return {"admission_id": "adm-1", "status": "terminal", "outcome": "cancelled"}
        assert method == "prompt.receipt"
        if failure == "disconnected":
            raise OSError("peer disconnected")
        return {"admission_id": "foreign" if failure == "foreign-receipt" else "adm-1",
                "status": "terminal", "outcome": "completed"}

    code, events = _run_stream_json_chat(
        monkeypatch, capsys, _ok_turn, deadline_peer=peer,
        on_disconnect=lambda: cleanup.append("disconnected"),
        argv=["chat", "-q", "hello", "--format", "stream-json", "--turn-timeout", "0.01"],
    )
    assert [event["type"] for event in events] == ["system", "result"]
    assert code == events[-1]["exit_code"] == 124
    assert events[-1]["deadline_outcome"] == expected
    if failure == "cancel-stalled":
        assert calls == ["prompt.submit", "prompt.cancel"]
        assert cleanup == ["cancel wait unwound", "disconnected"]
    else:
        assert calls == ["prompt.submit", "prompt.cancel", "prompt.receipt"]
        assert cleanup == ["disconnected"]


@pytest.mark.parametrize("turn, credentials_ok, exit_code, types", [
    (_ok_turn, True, 0, ["system", "text", "tool_use", "tool_result", "result"]),
    (_interrupted_turn, True, 130, ["system", "result"]),
    (_ok_turn, False, 1, ["system", "result"]),  # credentials fail before any session exists
])
def test_chat_stream_json_implies_quiet_and_closes_with_result(monkeypatch, capsys, turn, credentials_ok, exit_code,
                                                                types):
    """No ``-Q`` needed; stdout is only JSONL; the stream always ends in a ``result`` carrying the exit code."""
    code, events = _run_stream_json_chat(monkeypatch, capsys, turn, credentials_ok=credentials_ok)
    assert code == exit_code
    assert [e["type"] for e in events] == types
    assert events[-1]["exit_code"] == exit_code
    # A launch refused before the gateway created a session has none to report.
    assert events[-1]["session_id"] == ("session-123" if credentials_ok else "")


@pytest.mark.parametrize("argv, message", [
    (["chat", "--format", "stream-json"], "requires -q/--query"),
    (["chat", "-q", "hi", "--format", "stream-json", "--tui"], "cannot be used with --tui"),
    (["--tui", "chat", "-q", "hi", "--format", "stream-json"], "cannot be used with --tui"),
])
def test_chat_stream_json_rejects_interactive_combinations(monkeypatch, capsys, argv, message):
    import hermes_cli.main as cli_entry
    from hermes_cli._parser import build_top_level_parser

    monkeypatch.setattr(cli_entry, "_launch_tui", lambda *_a, **_k: pytest.fail("TUI launched"))
    parser, _, _ = build_top_level_parser()
    with pytest.raises(SystemExit) as exc_info:
        cli_entry.cmd_chat(parser.parse_args(argv))
    assert exc_info.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(("output_format", "seconds"), [
    ("text", "2"), ("stream-json", "0"), ("stream-json", "-1"),
    ("stream-json", "nan"), ("stream-json", "inf"),
])
def test_turn_timeout_rejects_invalid_options_before_gateway(monkeypatch, capsys, output_format, seconds):
    from hermes_cli import gateway_chat_startup, main
    from hermes_cli._parser import build_top_level_parser

    monkeypatch.setattr(gateway_chat_startup, "launch_gateway_chat",
                        lambda _args: pytest.fail("gateway launched"))
    monkeypatch.setattr(main, "_apply_safe_mode", lambda _args: pytest.fail("text chat launched"))
    parser, _, _ = build_top_level_parser()
    args = parser.parse_args(["chat", "-q", "hello", "--format", output_format, "--turn-timeout", seconds])
    with pytest.raises(SystemExit) as exc_info:
        main.cmd_chat(args)
    assert exc_info.value.code == 2
    assert "--turn-timeout requires" in capsys.readouterr().err
