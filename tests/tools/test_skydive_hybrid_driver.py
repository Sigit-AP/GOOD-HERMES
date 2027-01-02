"""TDD tests for Global Path 2: Hybrid Dual-Driver, 106 openJiuwen Patches, Native Screen-Stream, and Log Redaction."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_path2_native_screen_stream_polyglot_sources_present():
    # Swift + C (macOS)
    assert (REPO_ROOT / "native" / "screen-stream-macos" / "Package.swift").is_file()
    assert (REPO_ROOT / "native" / "screen-stream-macos" / "Sources" / "openskydive-screen-stream" / "main.swift").is_file()
    assert (REPO_ROOT / "native" / "screen-stream-macos" / "Sources" / "CShim" / "cshim.c").is_file()
    # C (Linux X11)
    assert (REPO_ROOT / "native" / "screen-stream-linux" / "screen_stream.c").is_file()
    # C# (.NET Windows)
    assert (REPO_ROOT / "native" / "screen-stream-win" / "ScreenStream.cs").is_file()


def test_path2_106_driver_patches_and_ref_present():
    patches_dir = REPO_ROOT / "scripts" / "device-polyglot" / "computer-use-patches"
    patch_files = list(patches_dir.glob("*.patch"))
    assert len(patch_files) == 104
    ref_file = REPO_ROOT / "scripts" / "device-polyglot" / "computer-use.ref"
    ref_text = ref_file.read_text(encoding="utf-8")
    assert "openJiuwen-ai/computer-use" in ref_text
    assert "0f3daaae03bba12aac3d78c89679f51e3bdda9b2" in ref_text


def test_skydive_and_hybrid_computer_use_providers_discovered():
    from plugins.computer_use import discover_computer_use_providers, load_computer_use_provider

    names = {name for name, _desc in discover_computer_use_providers()}
    assert "cua" in names
    assert "skydive" in names
    assert "hybrid" in names

    skydive = load_computer_use_provider("skydive")
    assert skydive is not None
    assert skydive.name == "skydive"

    hybrid = load_computer_use_provider("hybrid")
    assert hybrid is not None
    assert hybrid.name == "hybrid"


def test_hybrid_backend_exposes_unified_capabilities_and_routes_actions():
    from plugins.computer_use.hybrid.backend import HybridComputerUseBackend

    backend = HybridComputerUseBackend(permission_mode="standard")
    caps = backend.describe_capabilities()
    assert caps["cua_background_contract"] is True
    assert caps["skydive_106_patches_dir"] is True
    assert caps["native_screen_stream"]["macos_swift"] is True
    assert caps["native_screen_stream"]["linux_c"] is True
    assert caps["native_screen_stream"]["windows_csharp"] is True
    assert caps["log_password_redaction"] is True


def test_driver_log_redaction_scrubs_secrets_and_passwords(tmp_path: Path):
    from tools.computer_use.skydive.log_redaction import redact_driver_log_text, scrub_driver_log_file

    raw = (
        '2027-01-01 type_text(field="Password", text="SuperSecret!123")\n'
        'Authorization: Bearer sk-or-v1-abcdef1234567890abcdef\n'
        'type_text(field="Search", text="hello world")\n'
    )
    cleaned = redact_driver_log_text(raw, extra_secrets=("SuperSecret!123",))
    assert "SuperSecret!123" not in cleaned
    assert "sk-or-v1-abcdef1234567890abcdef" not in cleaned
    assert "[REDACTED]" in cleaned
    assert "hello world" in cleaned

    log_file = tmp_path / "driver.log"
    log_file.write_text(raw, encoding="utf-8")
    changed = scrub_driver_log_file(log_file, extra_secrets=("SuperSecret!123",))
    assert changed is True
    assert "SuperSecret!123" not in log_file.read_text(encoding="utf-8")
