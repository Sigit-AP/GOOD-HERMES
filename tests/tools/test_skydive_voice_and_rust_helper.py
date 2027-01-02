"""TDD tests for Global Path 7: Native Rust OS Helper (`native/device-helper`) + Full-Duplex Live Voice."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_native_rust_device_helper_crate_contains_all_os_primitives():
    rust_root = REPO_ROOT / "native" / "device-helper"
    assert (rust_root / "Cargo.toml").is_file()
    assert (rust_root / "Cargo.lock").is_file()
    assert (rust_root / "build.rs").is_file()
    for rel in (
        "src/esc_esc.rs",
        "src/pointer.rs",
        "src/tracker.rs",
        "src/shortcuts.rs",
        "src/ring.rs",
        "src/mcp_mode.rs",
        "src/timers.rs",
        "src/voice/duplex.rs",
        "src/voice/macos.rs",
        "src/voice/windows.rs",
        "src/focus/linux.rs",
    ):
        assert (rust_root / rel).is_file(), f"Missing Rust OS primitive: {rel}"


def test_full_duplex_voice_bridge_and_undo_words_work_end_to_end():
    from tools.computer_use.skydive import undo_words
    from tools.computer_use.skydive.hermes_voice_bridge import (
        SUPPORTED_LIVE_VOICE_PROVIDERS,
        check_dual_hearing_numbers,
        live_voice_capabilities,
    )

    caps = live_voice_capabilities()
    assert caps["providers"] == list(SUPPORTED_LIVE_VOICE_PROVIDERS)
    assert len(caps["providers"]) == 6
    assert caps["voice_decide_loaded"] is True
    assert caps["dual_hearing_number_guard"] is True

    # Dual-hearing number comparison
    same = check_dual_hearing_numbers("transfer 500", "transfer 500")
    assert same["consistent"] is True
    diff = check_dual_hearing_numbers("transfer 500", "transfer 5000")
    assert diff["consistent"] is False

    # Undo words (depends on live_voice)
    assert undo_words.asks_undo("undo that") is True
    assert undo_words.asks_undo("撤销") is True
    assert undo_words.asks_undo("undo that and send it") is False
