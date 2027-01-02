"""TDD tests for Global Path 5: Zero-Model Instant Commands Engine (40+ Commands + 36 Windows Places)."""

from __future__ import annotations

from datetime import datetime


def test_instant_local_answers_zero_model_call():
    from tools.computer_use.skydive.hermes_instant_bridge import (
        COMPUTER_USE_INSTANT_SCHEMA,
        try_local_answer,
    )

    assert COMPUTER_USE_INSTANT_SCHEMA["name"] == "computer_use_instant"
    fixed_now = datetime(2027, 1, 2, 10, 30, 0)

    math_res = try_local_answer("what is 12 times 7?", now=fixed_now)
    assert math_res["matched"] is True
    assert "84" in math_res["text"]

    pct_res = try_local_answer("15% of 80", now=fixed_now)
    assert pct_res["matched"] is True
    assert "12" in pct_res["text"]

    conv_res = try_local_answer("20 celsius in fahrenheit", now=fixed_now)
    assert conv_res["matched"] is True
    assert "68" in conv_res["text"]

    unmatched = try_local_answer("refactor the entire database schema", now=fixed_now)
    assert unmatched["matched"] is False


def test_open_first_recognizes_36_windows_places_and_folders():
    from tools.computer_use.skydive import open_first

    assert open_first.new_folder('make a folder named "Travel Plans" in Downloads') is not None
    assert open_first.zip_selected("zip the selected file") is True
    assert open_first.selected_name('rename the selected file to "Trip Notes"') == "Trip Notes"
    hint = open_first.typed("open the Downloads folder", first=True)
    assert hint is not None
    assert hint.only is True
    assert open_first.known_folder("open the Downloads folder") == "downloads"
    assert open_first.is_place("place:downloads") is True
