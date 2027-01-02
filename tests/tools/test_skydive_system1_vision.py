"""TDD tests for Global Path 6: System-1 Local Vision (`locate`, `watch_and_click`, GUI-Actor-2B SHA-256)."""

from __future__ import annotations


def test_system1_schemas_and_pinned_weight_manifest():
    from tools.computer_use.skydive import locate_weights
    from tools.computer_use.skydive.hermes_vision_bridge import (
        COMPUTER_USE_LOCATE_SCHEMA,
        COMPUTER_USE_WATCH_CLICK_SCHEMA,
        system1_status,
    )

    assert COMPUTER_USE_LOCATE_SCHEMA["name"] == "computer_use_locate"
    assert COMPUTER_USE_WATCH_CLICK_SCHEMA["name"] == "computer_use_watch_click"
    assert len(locate_weights.MANIFEST) == 11
    assert locate_weights.REVISION == "8f87b366d004425a9823502553e2097c71116ece"

    st_off = system1_status({"OPENSKYDIVE_LOCATE": "off"})
    assert st_off["available"] is False
    assert st_off["manifest_file_count"] == 11
    assert st_off["pinned_revision"] == locate_weights.REVISION
