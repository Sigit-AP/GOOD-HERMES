# Unified Permissions & Safety Matrix: GOOD-HERMES × openSkydive

## Modes & Roles
- **GOOD-HERMES Execution Modes:** `standard` (default confirmation policy), `unrestricted` / `--yolo` / `/yolo` (frozen at startup via `approval/gate.py:_YOLO_MODE_FROZEN`).
- **openSkydive Safety Modes (`SafetyMode`):** `normal`, `safe`, `ask_every_click`.
- **Privacy Scope:** `EveryApp` (default) vs `OneApp(private_app)` (AST-enforced single-app isolation).
- **Remote Desktop Mode (`apps/shared/src/user-device.ts`):** `off` (default deny), `ask` (consent card per call or session), `always` (auto-authorize while connected).

## Resource × Operation × Mode Matrix

| Resource / Action | `normal` + `standard` | `safe` + `standard` | `ask_every_click` | `unrestricted` / YOLO | `OneApp(private_app)` | Enforcement Point (`file:line`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Read-only safe `computer.app(X).read()` | Allow | Allow | Confirm (if input) / Allow (read) | Allow | Allow iff `X == private_app`; else **Refuse** | `scope.py:57`, `hermes_gate_bridge.py` |
| Arbitrary Python (`import os`, `eval`, `open`, syntax error, NUL byte) | **Refuse** | **Refuse** | **Refuse** | **Refuse** | **Refuse** | `code_check.py`, `scope.py:80`, `hermes_gate_bridge.py` |
| Routine UI click / type / `set_value` | Allow | Allow (unless risky word/global input) | **Confirm** | Allow (except `ask_every_click`) | Allow iff `X == private_app`; else **Refuse** | `hermes_gate_bridge.py`, `skydive/backend.py`, `hybrid/backend.py` |
| Risky words (`delete`, `send`, `pay`, `step["risky"]=True`) | Confirm (if `risky=True`) / Allow | **Confirm** | **Confirm** | Allow (routine only) | Refused if cross-app | `hermes_gate_bridge.py`, `approval/gate.py` |
| Destructive / Unreadable Key Chords (`shift+delete`, `super+shift+delete`, `alt+f4`, `super+shift+q`, `ctrl+alt+delete`, `win+l`, computed/Finder chords) | **Confirm** | **Confirm** | **Confirm** | **Confirm (HARD BOUNDARY)** | Refused if cross-app | `chords.py`, `hermes_gate_bridge.py`, `approval/gate.py`, `skydive/backend.py` |
| Password / Credential Fields (EN + multilingual `gate._PASSWORD_ELSEWHERE`/`_PASSWORD_HINDI` + `sensitive=True`) | **Confirm** | **Confirm** | **Confirm** | **Confirm (HARD BOUNDARY)** | Refused if cross-app | `hermes_gate_bridge.py`, `approval/gate.py`, `skydive/backend.py` |
| Electron Overlay Mode Escalation (`dry_run`/`guide` → `act`) or Clearing `privateApp` | Requires `userConfirmed: true` & `ring != 'working'` | Requires `userConfirmed: true` & `ring != 'working'` | Requires `userConfirmed: true` & `ring != 'working'` | Requires `userConfirmed: true` & `ring != 'working'` | Refused on non-string / while working | `apps/desktop/electron/skydive-overlay.ts` |
| Remote `device="user"` Tool Call | Requires Desktop connected + `device.authorize` grant | Same | Same | Same (Desktop owns consent) | Same | `tools/user_device/{descriptor,schema,dispatch}.py` |

## Non-Bypassable Hard Invariants (Never Overridden by YOLO / `unrestricted` / Model Args)
0. **Owner-Only Setup Wizard Gate (`approval/device_control.py`):** Device control (`computer_use`, `computer_use_plan`, `computer_use_instant`, `computer_use_locate`, `computer_use_watch_click`, and live `hermes computer-use mcp`) is **DISABLED by default (fail-closed)**. ONLY the local owner running the interactive Setup Wizard (`hermes setup device` or `hermes setup`) can enable or disable `device-control.json`. AI models, `config.set` RPCs, file/patch/terminal tools, and env vars are strictly blocked from enabling, disabling, or tampering with `device-control.json` (`DEVICE_WIZARD_ONLY`).
1. **Private Mode (`OneApp`)**: AST-verified single-app isolation (`scope.py`) cannot be bypassed by YOLO, `unrestricted`, or `focus_app(other)`.
2. **Code Safety (`code_check.check`)**: Arbitrary Python imports, builtins (`eval`/`exec`/`getattr`), file I/O, syntax errors, and NUL bytes are always refused.
3. **Password & Secret Field Guard**: Multilingual password inputs and `sensitive=True` calls always require confirmation — never downgraded by YOLO or `permission_mode="unrestricted"`.
4. **Destructive & Unreadable Chords**: `DELETE_FOR_GOOD`, logout/lock chords, Finder permanent delete, and computed/unreadable chords always require confirmation.
5. **Server-Authoritative Policy**: Unknown `safety_mode` strings fail closed to `SafetyMode.SAFE`; LLM tool arguments cannot downgrade host `safety_mode`; `hermes_approver` returning non-`True` fails closed to `refuse`.
6. **Hardware / Physical Stop**: `Esc Esc` double-tap and `HandsOff` pointer/keyboard activity halt automated loops immediately.

## OS-Level Permissions
- **macOS**: Accessibility (UIA/input), Screen Recording (ScreenCaptureKit), Microphone (Live Voice).
- **Windows**: UI Automation (same integrity level; admin windows require elevated host), Windows Graphics Capture (`openskydive-screen-stream.exe`), WASAPI Microphone.
- **Linux**: X11 (`XTest`/MIT-SHM) or Wayland (`cua-driver` background path), PulseAudio/PipeWire Microphone.
