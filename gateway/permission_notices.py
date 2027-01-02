"""Permission receipts for authorized gateway sessions, outside the transcript."""
import asyncio
import logging
from collections import OrderedDict

from approval.profile_permissions import notice
from gateway.bot_peer_notices import automatic_notices_allowed
from gateway.config import Platform
from hermes_constants import get_hermes_home

logger = logging.getLogger(__name__)
MODE_HEADER = "X-Hermes-Permission-Mode"


async def permission_response_headers(request, response):
    """aiohttp prepare signal also runs before the first streaming chunk."""
    if mode := request.get("hermes_permission_mode"):
        response.headers[MODE_HEADER] = mode


def can_notify(event):
    return (not getattr(event, "internal", False)
            and not getattr(event, "inherit_channel_pin", False)
            and automatic_notices_allowed(event.source)
            and event.source.platform not in (Platform.LOCAL, Platform.API_SERVER, Platform.WEBHOOK))


async def send_session_notice(runner, event, session_key, session_id, mode):
    """Return a plain receipt for final-response fallback only if direct delivery fails."""
    if not can_notify(event):
        return None
    source = event.source
    key = (get_hermes_home(), session_key, session_id, source.platform.value, source.chat_id,
           getattr(source, "thread_id", None))
    seen = vars(runner).setdefault("_permission_receipts", OrderedDict())
    if seen.get(key) == mode:
        seen.move_to_end(key)
        return None
    # Reserve before yielding so concurrent retries cannot double-send.
    seen[key] = mode
    seen.move_to_end(key)
    if len(seen) > 4096:
        seen.popitem(last=False)
    content = notice(mode)
    delivered = False
    try:
        adapter = runner._delivery_adapter_for(source)
        anchor = runner._reply_anchor_for_event(event)
        metadata = dict(runner._thread_metadata_for_source(source, anchor) or {}, _interim_send=True)
        result = await asyncio.wait_for(adapter._send_with_retry(
            chat_id=source.chat_id, content=content, reply_to=runner._busy_reply_to(event, anchor),
            metadata=metadata), timeout=15)
        delivered = bool(result and result.success)
    except Exception:
        # Transport exceptions can contain private URLs or credentials.
        pass
    finally:
        if not delivered and seen.get(key) == mode:
            seen.pop(key, None)
    if not delivered:
        logger.warning("Permission notice delivery failed; using reply fallback")
        return content
    return None
