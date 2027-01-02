"""Bundled ``hybrid`` computer-use provider: unifies cua-driver + openSkydive patched driver."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from tools.computer_use.backend import ComputerUseBackend, ComputerUseProvider


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


class HybridComputerUseProvider(ComputerUseProvider):
    name = "hybrid"
    display_name = "Hybrid Dual-Driver (cua-driver + openSkydive polyglot)"

    def create_backend(self, *, permission_mode: str) -> ComputerUseBackend:
        import os
        from plugins.computer_use.hybrid.backend import HybridComputerUseBackend
        from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, parse_safety_mode

        raw_safety = (os.environ.get("HERMES_SKYDIVE_SAFETY_MODE") or "").strip()
        safety_mode = parse_safety_mode(raw_safety, default=SafetyMode.SAFE) if raw_safety else SafetyMode.NORMAL
        private_app = (os.environ.get("HERMES_SKYDIVE_PRIVATE_APP") or "").strip() or None
        return HybridComputerUseBackend(
            permission_mode=permission_mode,
            safety_mode=safety_mode,
            private_app=private_app,
        )

    def is_available(self) -> bool:
        if sys.platform not in ("darwin", "win32", "linux"):
            return False
        from plugins.computer_use.cua import CuaDriverProvider
        from plugins.computer_use.skydive import SkydiveDriverProvider

        return CuaDriverProvider().is_available() or SkydiveDriverProvider().is_available()

    def doctor(self) -> Optional[int]:
        from tools.polyglot_runtime.doctor import run_polyglot_doctor

        report = run_polyglot_doctor(_repo_root())
        return 0 if report.get("overall") == "ok" else 1


def register(ctx):
    ctx.register_computer_use_provider(HybridComputerUseProvider())
