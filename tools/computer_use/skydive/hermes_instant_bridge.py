"""GOOD-HERMES tool bridge for openSkydive's Zero-Model-Call Instant Commands (40+ OS/Window/File/Browser/Timer actions)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

COMPUTER_USE_INSTANT_SCHEMA: dict[str, Any] = {
    "name": "computer_use_instant",
    "description": (
        "Execute zero-LLM-cost instant desktop commands (OS volume/mute/output, brightness, "
        "dark mode, Wi-Fi/Bluetooth, Do Not Disturb, lock/sleep, media playback, window tiling/"
        "snap/multi-monitor/undo-move, Explorer zip/rename/delete/latest-download/screenshot, "
        "36 Windows folders & Settings, browser tabs/scroll/zoom/bookmark, local timers/alarms/"
        "reminders, time/date/math/unit conversions, and `undo that`)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "utterance": {
                "type": "string",
                "description": "Natural-language instant command (e.g. 'volume to 30', 'left half', 'what is 12 times 7?').",
            },
            "dry_run": {
                "type": "boolean",
                "default": False,
                "description": "Preview what the instant command would do without side effects.",
            },
        },
        "required": ["utterance"],
    },
}


def try_local_answer(utterance: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Evaluate pure-local instant question/math/conversion/date commands without calling any LLM.

    Case-folds input so capitalized utterances (e.g. 'What is 12 times 7?') hit the zero-LLM path.
    """
    from tools.computer_use.skydive.commands import answers

    ts = now or datetime.now()
    raw = utterance.strip()
    if not raw:
        return {"matched": False, "action": None, "text": ""}
    candidates = (raw, raw.casefold()) if raw != raw.casefold() else (raw,)
    for candidate in candidates:
        for q in answers.QUESTIONS:
            m = q.words.fullmatch(candidate)
            if m is not None:
                reply = q.reply(m, ts)
                if reply is not None:
                    return {
                        "matched": True,
                        "action": q.action,
                        "text": str(reply.message),
                        "chinese": reply.chinese,
                    }
    return {"matched": False, "action": None, "text": ""}


def resolve_instant_command(utterance: str, *, dry_run: bool = False, now: datetime | None = None) -> dict[str, Any]:
    """Route a zero-LLM instant utterance across undo, local answers, timers, file/place helpers, and OS/browser/media matchers."""
    from tools.computer_use.skydive import instant, open_first, undo_words
    from tools.computer_use.skydive.commands import timers

    text = utterance.strip()
    if not text:
        return {"matched": False, "error": "empty utterance", "dry_run": dry_run}

    if undo_words.asks_undo(text):
        return {"matched": True, "action": "undo_that", "utterance": text, "dry_run": dry_run}

    local_ans = try_local_answer(text, now=now)
    if local_ans.get("matched"):
        return {**local_ans, "dry_run": dry_run}

    timer_req = timers.parse(text)
    if timer_req is not None:
        return {
            "matched": True,
            "action": f"timer:{timer_req.kind}",
            "request": timer_req.model_dump(mode="json"),
            "dry_run": dry_run,
        }

    if open_first.zip_selected(text):
        return {"matched": True, "action": "zip_selected", "dry_run": dry_run}
    if rename_to := open_first.selected_name(text):
        return {"matched": True, "action": "rename_selected", "target": rename_to, "dry_run": dry_run}
    if folder_name := open_first.new_folder(text):
        return {"matched": True, "action": "new_folder", "name": folder_name, "dry_run": dry_run}
    if hint := open_first.typed(text, first=True):
        return {"matched": True, "action": "open_first", "app": hint.app, "only": hint.only, "dry_run": dry_run}

    # Extended instant OS / browser / media / brightness / theme / website / lock / screenshot intents
    if sound := instant.sound_change(text, None):
        return {"matched": True, "action": "sound", "change": repr(sound[0]), "dry_run": dry_run}
    if bright := instant.brightness_wish(text):
        return {"matched": True, "action": "brightness", "wish": repr(bright), "dry_run": dry_run}
    if theme := instant.theme_request(text, None):
        return {"matched": True, "action": "theme", "dark": bool(theme[0]), "dry_run": dry_run}
    if media := instant.media_request(text, None):
        return {"matched": True, "action": "media", "request": repr(media), "dry_run": dry_run}
    if page := instant.website(text, None):
        return {"matched": True, "action": "website", "url": getattr(page, "url", str(page)), "dry_run": dry_run}
    if (lock := instant.lock_request(text, None)) is not None:
        return {"matched": True, "action": "lock", "chinese": bool(lock), "dry_run": dry_run}
    if instant.wants_screenshot(text):
        return {"matched": True, "action": "screenshot", "dry_run": dry_run}
    if intent := instant.match(text):
        return {"matched": True, "action": f"instant:{intent.action}", "intent": repr(intent), "dry_run": dry_run}

    return {"matched": False, "action": None, "utterance": text, "dry_run": dry_run}
