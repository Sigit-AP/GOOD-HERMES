"""HybridComputerUseBackend: merges cua-driver (background-first/Wayland/sandbox) + openSkydive under ONE unified safety gate & redaction layer."""

from __future__ import annotations

from typing import Any, Optional

from plugins.computer_use.skydive.backend import SkydiveComputerUseBackend
from tools.computer_use.backend import ActionResult, CaptureResult, ComputerUseBackend
from tools.computer_use.cua_backend import CuaDriverBackend
from tools.computer_use.cua_backend_driver import cua_driver_binary_available
from tools.computer_use.skydive.hermes_gate_bridge import SafetyMode, evaluate_unified_step


class HybridComputerUseBackend(ComputerUseBackend):
    """Routes background-first / Wayland / sandbox actions to `cua-driver` while enforcing
    openSkydive's unified safety gate (Private Mode, AST code_check, passwords, chords) and
    log redaction on EVERY path, lazy-starting the secondary Skydive driver only when needed."""

    def __init__(
        self,
        permission_mode: str = "standard",
        *,
        safety_mode: SafetyMode = SafetyMode.NORMAL,
        private_app: Optional[str] = None,
        demo: bool = False,
    ) -> None:
        self.permission_mode = permission_mode
        self.safety_mode = safety_mode
        self.private_app = private_app
        self._active_app: str = private_app or ""
        self._cua: Optional[CuaDriverBackend] = None
        self._skydive = SkydiveComputerUseBackend(
            permission_mode=permission_mode,
            safety_mode=safety_mode,
            private_app=private_app,
            demo=demo,
        )
        self._skydive_started = False

    def _active_driver(self) -> ComputerUseBackend:
        if self._cua is not None:
            return self._cua
        if not self._skydive_started:
            self._skydive.start()
            self._skydive_started = True
        return self._skydive

    def _gate_cua_action(
        self,
        action: str,
        title: str,
        code: str,
        *,
        delivery_mode: Optional[str] = None,
        sensitive: bool = False,
    ) -> Optional[ActionResult]:
        """Enforce unified safety gate BEFORE dispatching to cua-driver so cua never bypasses hard boundaries."""
        verdict = evaluate_unified_step(
            title=title,
            code=code,
            safety_mode=self.safety_mode,
            private_app=self.private_app,
            sensitive=sensitive,
        )
        if verdict.decision == "refuse":
            return ActionResult(ok=False, action=action, code="gate_refused", message=verdict.reason, delivery_mode=delivery_mode)
        hard_boundary = (
            verdict.password_sensitive
            or bool(verdict.risky_chords)
            or self.safety_mode == SafetyMode.ASK_EVERY_CLICK
        )
        if verdict.decision == "confirm" and (hard_boundary or self.permission_mode != "unrestricted"):
            return ActionResult(ok=False, action=action, code="confirmation_required", message=verdict.reason, delivery_mode=delivery_mode)
        return None

    def start(self) -> None:
        if cua_driver_binary_available():
            self._cua = CuaDriverBackend(permission_mode=self.permission_mode)
            self._cua.start()
        else:
            self._skydive.start()
            self._skydive_started = True

    def stop(self) -> None:
        if self._cua is not None:
            try:
                self._cua.stop()
            finally:
                self._cua = None
        if self._skydive_started or self._skydive._session_secrets:
            self._skydive.stop()
            self._skydive_started = False

    def is_available(self) -> bool:
        return cua_driver_binary_available() or self._skydive.is_available()

    def describe_capabilities(self) -> dict[str, Any]:
        caps = self._skydive.describe_capabilities()
        caps.update({
            "provider": "hybrid",
            "cua_background_contract": True,
            "cua_binary_available": cua_driver_binary_available(),
            "dual_driver_routing": "cua_background_first_with_skydive_polyglot_unified_gate",
        })
        return caps

    def capture(self, mode: str = "som", app: Optional[str] = None, pid: Optional[int] = None,
                window_id: Optional[int] = None) -> CaptureResult:
        target_app = app or self._active_app or "desktop"
        if self._cua is not None:
            blocked = self._gate_cua_action("capture", f"Read {target_app}", f"computer.app({target_app!r}).read()")
            if blocked is not None:
                return CaptureResult(mode=mode, width=0, height=0, png_b64=None, app=target_app, note=blocked.message)
        return self._active_driver().capture(mode=mode, app=app, pid=pid, window_id=window_id)

    def click(self, *, element: Optional[int] = None, x: Optional[int] = None, y: Optional[int] = None,
              button: str = "left", click_count: int = 1, modifiers: Optional[list[str]] = None,
              delivery_mode: Optional[str] = None, bring_to_front: bool = False) -> ActionResult:
        if self._cua is not None:
            app = self._active_app or "desktop"
            code = f"computer.app({app!r}).element({element!r}).click()" if element is not None else f"computer.app({app!r}).click(at=({x!r}, {y!r}))"
            blocked = self._gate_cua_action("click", f"Click in {app}", code, delivery_mode=delivery_mode)
            if blocked is not None:
                return blocked
        return self._active_driver().click(
            element=element, x=x, y=y, button=button, click_count=click_count,
            modifiers=modifiers, delivery_mode=delivery_mode, bring_to_front=bring_to_front,
        )

    def drag(self, *, from_element: Optional[int] = None, to_element: Optional[int] = None,
             from_xy: Optional[tuple[int, int]] = None, to_xy: Optional[tuple[int, int]] = None,
             button: str = "left", modifiers: Optional[list[str]] = None,
             delivery_mode: Optional[str] = None, bring_to_front: bool = False) -> ActionResult:
        if self._cua is not None:
            app = self._active_app or "desktop"
            blocked = self._gate_cua_action("drag", f"Drag in {app}", f"computer.app({app!r}).drag(from_xy={from_xy!r}, to_xy={to_xy!r})", delivery_mode=delivery_mode)
            if blocked is not None:
                return blocked
        return self._active_driver().drag(
            from_element=from_element, to_element=to_element, from_xy=from_xy, to_xy=to_xy,
            button=button, modifiers=modifiers, delivery_mode=delivery_mode, bring_to_front=bring_to_front,
        )

    def scroll(self, *, direction: str, amount: int = 3, element: Optional[int] = None,
               x: Optional[int] = None, y: Optional[int] = None, modifiers: Optional[list[str]] = None,
               delivery_mode: Optional[str] = None, bring_to_front: bool = False) -> ActionResult:
        if self._cua is not None:
            app = self._active_app or "desktop"
            blocked = self._gate_cua_action("scroll", f"Scroll {direction} in {app}", f"computer.app({app!r}).scroll({direction!r}, amount={amount!r})", delivery_mode=delivery_mode)
            if blocked is not None:
                return blocked
        return self._active_driver().scroll(
            direction=direction, amount=amount, element=element, x=x, y=y,
            modifiers=modifiers, delivery_mode=delivery_mode, bring_to_front=bring_to_front,
        )

    def type_text(self, text: str, *, delivery_mode: Optional[str] = None,
                  bring_to_front: bool = False, sensitive: bool = False) -> ActionResult:
        if self._cua is not None:
            app = self._active_app or "desktop"
            title = f"Type password/secret in {app}" if sensitive else f"Type in {app}"
            blocked = self._gate_cua_action("type_text", title, f"computer.app({app!r}).type_text({text!r})", delivery_mode=delivery_mode, sensitive=sensitive)
            if blocked is not None:
                return blocked
            res = self._cua.type_text(text, delivery_mode=delivery_mode, bring_to_front=bring_to_front)
            self._skydive._record_secret_if_needed(text, sensitive=sensitive)
            return res
        return self._active_driver().type_text(text, delivery_mode=delivery_mode, bring_to_front=bring_to_front, sensitive=sensitive)

    def key(self, keys: str, *, delivery_mode: Optional[str] = None, bring_to_front: bool = False) -> ActionResult:
        if self._cua is not None:
            app = self._active_app or "desktop"
            blocked = self._gate_cua_action("key", f"Press {keys} in {app}", f"computer.app({app!r}).press_key({keys!r})", delivery_mode=delivery_mode)
            if blocked is not None:
                return blocked
        return self._active_driver().key(keys, delivery_mode=delivery_mode, bring_to_front=bring_to_front)

    def list_apps(self) -> list[dict[str, Any]]:
        return self._active_driver().list_apps()

    def list_windows(self) -> list[dict[str, Any]]:
        return self._active_driver().list_windows()

    def focus_app(self, app: str, raise_window: bool = False) -> ActionResult:
        if self.private_app and app != self.private_app:
            return ActionResult(
                ok=False,
                action="focus_app",
                code="gate_refused",
                message=f"Private Mode locks automation to {self.private_app!r}; cannot focus {app!r}.",
            )
        self._active_app = app
        return self._active_driver().focus_app(app, raise_window=raise_window)

    def set_value(self, value: str, element: Optional[int] = None, *, sensitive: bool = False) -> ActionResult:
        if self._cua is not None:
            app = self._active_app or "desktop"
            title = f"Set password/secret value in {app}" if sensitive else f"Set value in {app}"
            blocked = self._gate_cua_action("set_value", title, f"computer.app({app!r}).element({element!r}).set_value({value!r})", sensitive=sensitive)
            if blocked is not None:
                return blocked
            res = self._cua.set_value(value, element=element)
            self._skydive._record_secret_if_needed(value, sensitive=sensitive)
            return res
        return self._active_driver().set_value(value, element=element, sensitive=sensitive)
