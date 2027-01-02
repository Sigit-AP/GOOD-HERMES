"""Profile permission receipts, offline across the common adapter contract."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from gateway.config import Platform


def route(platform):
    source = NS(platform=platform, chat_id="origin", thread_id="topic", is_bot=False)
    adapter = NS(_send_with_retry=AsyncMock(return_value=NS(success=True)))
    runner = NS(_delivery_adapter_for=Mock(return_value=adapter),
                _reply_anchor_for_event=lambda event: "anchor",
                _busy_reply_to=lambda event, anchor: anchor,
                _thread_metadata_for_source=lambda source, anchor: {"thread_id": source.thread_id})
    return runner, NS(source=source, internal=False), adapter._send_with_retry


@pytest.mark.asyncio
async def test_chat_receipts_across_platforms():
    from approval.profile_permissions import notice
    from gateway.permission_notices import send_session_notice

    platforms = set(Platform) | {Platform(name) for name in Platform._bundled_plugin_platforms()[0]}
    for platform in platforms:
        runner, event, send = route(platform)
        for _ in range(2):
            assert await send_session_notice(runner, event, "key", "sid", "read") is None
        if platform in (Platform.LOCAL, Platform.API_SERVER, Platform.WEBHOOK):
            send.assert_not_awaited()
            continue
        send.assert_awaited_once_with(chat_id="origin", reply_to="anchor", content=notice("read"),
                                     metadata={"thread_id": "topic", "_interim_send": True})
        await send_session_notice(runner, event, "key", "new-id", "read")
        await send_session_notice(runner, event, "key", "new-id", "yolo")
        assert send.await_count == 3


@pytest.mark.asyncio
async def test_suppression_and_fallback(caplog):
    from approval.profile_permissions import notice
    from gateway.permission_notices import send_session_notice

    runner, event, send = route(NS(value="dynamic"))
    event.internal = True
    await send_session_notice(runner, event, "k", "s", "manual")
    event.internal, event.source.is_bot = False, True
    await send_session_notice(runner, event, "k", "s", "manual")
    send.assert_not_awaited()
    event.source.is_bot = False
    send.side_effect = [RuntimeError("private details"), NS(success=False), NS(success=True)]
    for _ in range(2):
        assert await send_session_notice(runner, event, "k", "s", "manual") == notice("manual")
    assert "private details" not in caplog.text
    assert await send_session_notice(runner, event, "k", "s", "manual") is None
    assert send.await_count == 3


@pytest.mark.asyncio
async def test_missing_profile_refuses_before_open(monkeypatch):
    from approval import profile_permissions
    from gateway.run_turn_prepare import GatewayTurnPrepareMixin

    monkeypatch.setattr(profile_permissions, "current_mode", lambda: None)
    runner, event, send = route(Platform.TELEGRAM)
    for bot in (False, True):
        event.source.is_bot = bot
        reply, tokens = await GatewayTurnPrepareMixin._hmwa_prepare_turn(
            runner, event, event.source, NS(), "k", "q", 1)
        assert reply == (None if bot else profile_permissions.SETUP_REQUIRED)
        assert tokens == []
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_permission_header_only_after_authentication(monkeypatch):
    from approval import profile_permissions
    from gateway.platforms import api_server as api
    from gateway.permission_notices import permission_response_headers

    monkeypatch.setattr(api._api_runs, "_uses_room_run_auth", lambda *_: False)
    runner = NS(_check_auth=Mock(return_value=api.web.Response(status=401)),
                _draining_response=lambda: None, _pending_agent_requests=0)
    request = {}
    handler = AsyncMock(return_value=api.web.Response())
    wrapped = api._admit_api_agent_request(handler)
    monkeypatch.setattr(profile_permissions, "current_mode", lambda: None)
    assert (await wrapped(runner, request)).status == 401
    runner._check_auth.return_value = None
    assert (await wrapped(runner, request)).status == 403
    assert not request
    handler.assert_not_awaited()
    monkeypatch.setattr(profile_permissions, "current_mode", lambda: "smart")
    response = await wrapped(runner, request)
    await permission_response_headers(request, response)
    assert response.headers["X-Hermes-Permission-Mode"] == "smart"
    assert runner._pending_agent_requests == 0
