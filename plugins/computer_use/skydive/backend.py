"""SkydiveComputerUseBackend: unified adapter over openSkydive's driver, hard safety gate, persistent loop & incremental log redaction."""

from __future__ import annotations

import asyncio
import functools
import re
import sys
import threading
from pathlib import Path
from typing import Any, Optional

from tools.computer_use.backend import ActionResult, CaptureResult, ComputerUseBackend
from tools.computer_use.skydive.fake_agent import DemoDesktop
from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step
from tools.computer_use.skydive.log_redaction import is_redaction_enabled, scrub_computer_use_logs_dir

_SECRET_LIKE_RE = re.compile(
    r"(?:sk-(?:or-v1-|ant-|proj-)?[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z\-_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._+/=-]{12,}|eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{8,})",
    re.IGNORECASE,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


@functools.lru_cache(maxsize=4)
def _static_capabilities(root: Path) -> dict[str, Any]:
    patches_dir = root / "scripts" / "device-polyglot" / "computer-use-patches"
    return {
        "skydive_patches_dir": patches_dir.is_dir(),
        "skydive_106_patches_dir": patches_dir.is_dir(),  # backward-compatible key
        "patch_count": len(list(patches_dir.glob("*.patch"))) if patches_dir.is_dir() else 0,
        "native_screen_stream": {
            "macos_swift": (root / "native" / "screen-stream-macos" / "Package.swift").is_file(),
            "linux_c": (root / "native" / "screen-stream-linux" / "screen_stream.c").is_file(),
            "windows_csharp": (root / "native" / "screen-stream-win" / "ScreenStream.cs").is_file(),
        },
    }


class _PersistentLoop:
    """One persistent daemon asyncio event loop per backend instance (avoids per-step ThreadPoolExecutor churn)."""

    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._lock = threading.Lock()

    def _ensure_started(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is not None and not self._loop.is_closed():
                return self._loop
            self._ready.clear()

            def _runner() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                self._loop = loop
                self._ready.set()
                try:
                    loop.run_forever()
                finally:
                    loop.close()

            self._thread = threading.Thread(target=_runner, name="hermes-skydive-loop", daemon=True)
            self._thread.start()
            self._ready.wait(timeout=5.0)
            assert self._loop is not None
            return self._loop

    def run(self, coro: Any) -> Any:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(coro)
        loop = self._ensure_started()
        return asyncio.run_coroutine_threadsafe(coro, loop).result()

    def close(self) -> None:
        with self._lock:
            loop = self._loop
            thread = self._thread
            self._loop = None
            self._thread = None
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(loop.stop)
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)


class SkydiveComputerUseBackend(ComputerUseBackend):
    """Unified adapter over openSkydive's patched openJiuwen driver, hard safety gate, and native screen-stream.

    Production `start()` does NOT silently default to `DemoDesktop`: pass `demo=True` or an
    explicit `desktop` double for offline/demo runs; otherwise actions fail closed with
    `driver_unavailable` when no patched openJiuwen desktop transport is attached.
    """

    def __init__(
        self,
        permission_mode: str = "standard",
        *,
        desktop: Any = None,
        demo: bool = False,
        safety_mode: SafetyMode = SafetyMode.NORMAL,
        private_app: Optional[str] = None,
    ) -> None:
        self.permission_mode = permission_mode
        self.safety_mode = safety_mode
        self.private_app = private_app
        self._demo = demo
        self._started = False
        self._had_input = False
        self._active_app: str = private_app or ""
        self._session_secrets: list[str] = []
        self._desktop = desktop
        self._loop = _PersistentLoop()

    def start(self) -> None:
        if self._desktop is None and self._demo:
            self._desktop = DemoDesktop(step_delay=0.0)
        self._started = True

    def stop(self) -> None:
        try:
            if self._desktop is not None:
                self._loop.run(self._desktop.close())
            if is_redaction_enabled() and (self._had_input or self._session_secrets):
                scrub_computer_use_logs_dir(extra_secrets=self._session_secrets)
        finally:
            self._session_secrets.clear()
            self._had_input = False
            self._started = False
            self._loop.close()

    def is_available(self) -> bool:
        return sys.platform in ("darwin", "win32", "linux") and (
            _repo_root() / "tools" / "computer_use" / "skydive" / "driver.py"
        ).is_file()

    def _record_secret_if_needed(self, text: str, *, sensitive: bool = False) -> None:
        if text and (sensitive or _SECRET_LIKE_RE.search(text)):
            if text not in self._session_secrets:
                self._session_secrets.append(text)
            if is_redaction_enabled():
                scrub_computer_use_logs_dir(extra_secrets=self._session_secrets)

    def _exec_step(
        self,
        action: str,
        title: str,
        code: str,
        *,
        delivery_mode: Optional[str] = None,
        sensitive: bool = False,
        risky: bool = False,
    ) -> ActionResult:
        if not self._started:
            self.start()
        verdict = evaluate_unified_step(
            title=title,
            code=code,
            safety_mode=self.safety_mode,
            private_app=self.private_app,
            sensitive=sensitive,
            risky=risky,
        )
        if verdict.decision == "refuse":
            return ActionResult(
                ok=False,
                action=action,
                code="gate_refused",
                message=verdict.reason,
                delivery_mode=delivery_mode,
            )
        hard_boundary = (
            verdict.password_sensitive
            or bool(verdict.risky_chords)
            or self.safety_mode == SafetyMode.ASK_EVERY_CLICK
        )
        if verdict.decision == "confirm" and (hard_boundary or self.permission_mode != "unrestricted"):
            return ActionResult(
                ok=False,
                action=action,
                code="confirmation_required",
                message=verdict.reason,
                delivery_mode=delivery_mode,
            )
        if self._desktop is None:
            return ActionResult(
                ok=False,
                action=action,
                code="driver_unavailable",
                message=(
                    "No live openSkydive/openJiuwen desktop transport attached "
                    "(pass demo=True or attach a real driver desktop)."
                ),
                delivery_mode=delivery_mode,
            )
        if verdict.is_input_action:
            self._had_input = True
        raw = self._loop.run(self._desktop.call(title, code))
        is_err = bool(raw.get("isError", False)) if isinstance(raw, dict) else False
        text = ""
        if isinstance(raw, dict):
            content = raw.get("content") or []
            if content and isinstance(content[0], dict):
                text = str(content[0].get("text", ""))
        return ActionResult(
            ok=not is_err,
            action=action,
            message=text or f"executed {action}",
            delivery_mode=delivery_mode,
            path="skydive_driver",
        )

    def describe_capabilities(self) -> dict[str, Any]:
        caps = dict(_static_capabilities(_repo_root()))
        caps.update({
            "provider": "skydive",
            "permission_mode": self.permission_mode,
            "safety_mode": self.safety_mode.value,
            "private_app": self.private_app,
            "demo_mode": self._demo,
            "live_desktop_attached": self._desktop is not None,
            "log_password_redaction": is_redaction_enabled(),
        })
        return caps

    def capture(
        self,
        mode: str = "som",
        app: Optional[str] = None,
        pid: Optional[int] = None,
        window_id: Optional[int] = None,
    ) -> CaptureResult:
        target_app = app or self._active_app or "desktop"
        res = self._exec_step("capture", f"Read {target_app}", f"computer.app({target_app!r}).read()")
        return CaptureResult(
            mode=mode,
            width=0,
            height=0,
            png_b64=None,
            app=target_app,
            note=res.message or ("ok" if res.ok else (res.code or "capture failed")),
        )

    def click(
        self,
        *,
        element: Optional[int] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        click_count: int = 1,
        modifiers: Optional[list[str]] = None,
        delivery_mode: Optional[str] = None,
        bring_to_front: bool = False,
    ) -> ActionResult:
        app = self._active_app or "desktop"
        if element is not None:
            code = f"computer.app({app!r}).element({element!r}).click()"
        else:
            code = f"computer.app({app!r}).click(at=({x!r}, {y!r}))"
        return self._exec_step("click", f"Click in {app}", code, delivery_mode=delivery_mode)

    def drag(
        self,
        *,
        from_element: Optional[int] = None,
        to_element: Optional[int] = None,
        from_xy: Optional[tuple[int, int]] = None,
        to_xy: Optional[tuple[int, int]] = None,
        button: str = "left",
        modifiers: Optional[list[str]] = None,
        delivery_mode: Optional[str] = None,
        bring_to_front: bool = False,
    ) -> ActionResult:
        app = self._active_app or "desktop"
        code = f"computer.app({app!r}).drag(from_xy={from_xy!r}, to_xy={to_xy!r})"
        return self._exec_step("drag", f"Drag in {app}", code, delivery_mode=delivery_mode)

    def scroll(
        self,
        *,
        direction: str,
        amount: int = 3,
        element: Optional[int] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
        modifiers: Optional[list[str]] = None,
        delivery_mode: Optional[str] = None,
        bring_to_front: bool = False,
    ) -> ActionResult:
        app = self._active_app or "desktop"
        code = f"computer.app({app!r}).scroll({direction!r}, amount={amount!r})"
        return self._exec_step("scroll", f"Scroll {direction} in {app}", code, delivery_mode=delivery_mode)

    def type_text(
        self,
        text: str,
        *,
        delivery_mode: Optional[str] = None,
        bring_to_front: bool = False,
        sensitive: bool = False,
    ) -> ActionResult:
        app = self._active_app or "desktop"
        code = f"computer.app({app!r}).type_text({text!r})"
        title = f"Type password/secret in {app}" if sensitive else f"Type in {app}"
        res = self._exec_step("type_text", title, code, delivery_mode=delivery_mode, sensitive=sensitive)
        self._record_secret_if_needed(text, sensitive=sensitive)
        return res

    def key(
        self,
        keys: str,
        *,
        delivery_mode: Optional[str] = None,
        bring_to_front: bool = False,
    ) -> ActionResult:
        app = self._active_app or "desktop"
        code = f"computer.app({app!r}).press_key({keys!r})"
        return self._exec_step("key", f"Press {keys} in {app}", code, delivery_mode=delivery_mode)

    def list_apps(self) -> list[dict[str, Any]]:
        return [{"name": self._active_app}] if self._active_app else []

    def list_windows(self) -> list[dict[str, Any]]:
        return [{"app": self._active_app}] if self._active_app else []

    def focus_app(self, app: str, raise_window: bool = False) -> ActionResult:
        if self.private_app and app != self.private_app:
            return ActionResult(
                ok=False,
                action="focus_app",
                code="gate_refused",
                message=f"Private Mode locks automation to {self.private_app!r}; cannot focus {app!r}.",
            )
        self._active_app = app
        return ActionResult(ok=True, action="focus_app", message=f"focused {app}", path="skydive_driver")

    def set_value(self, value: str, element: Optional[int] = None, *, sensitive: bool = False) -> ActionResult:
        app = self._active_app or "desktop"
        code = f"computer.app({app!r}).element({element!r}).set_value({value!r})"
        title = f"Set password/secret value in {app}" if sensitive else f"Set value in {app}"
        res = self._exec_step("set_value", title, code, sensitive=sensitive)
        self._record_secret_if_needed(value, sensitive=sensitive)
        return res
