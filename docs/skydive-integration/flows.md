# Load-Bearing Flows & Trust Crossings: GOOD-HERMES × openSkydive

Only flows that touch permissions, OS side effects, privacy, credentials, or operational safety are documented here.

## Flow 1: Multi-Step Desktop Plan (`computer_use_plan`)
- **Actor & Precondition:** LLM agent with `computer_use_skydive` toolset enabled; host session holds authoritative `safety_mode` and optional `private_app`.
- **Sequence & Trust Crossings:**
  1. `LLM -> tools/computer_use_skydive_tools.py:handle_computer_use_plan` (Untrusted JSON args).
  2. `hermes_plan_bridge.py:parse_and_validate_plan_payload` validates `app`, `mode` allowlist (`act|background|dry_run|guide`), `1 <= len(steps) <= 24`, allowed `kind`, non-empty `title`. **Deny:** returns `{ok: false, error}`.
  3. Server clamps `safety_mode` (model cannot downgrade host policy; unknown mode fails closed to `safe`).
  4. Each step is compiled to real SDK syntax (`key -> .press_key`, `type -> .element(el).type_text(text)` without dropping `text`, `click -> .element(el).click()`) and checked via `approval/gate.py:evaluate_skydive_step` → `hermes_gate_bridge.py:evaluate_unified_step`:
     - `scope.OneApp.refusal(code)` (Private Mode AST isolation).
     - `code_check.check(code)` (AST import/builtin/syntax allowlist).
     - `chords.read_keys` (known risky, unread/computed, stored, Finder delete, hyphenated destructive combos).
     - Multilingual password sensitivity + `gate.needs_confirmation` + `step["risky"]`.
     - **Deny:** first `refuse` or `confirm` immediately halts remaining steps (`break`).
  5. Side effects: in `dry_run`/`guide`, returns gated preview with zero OS mutation; in `act`/`background`, dispatches approved steps to the active backend (`SkydiveComputerUseBackend` / `plan_runner`), failing closed with `driver_unavailable` if no live driver is connected.

## Flow 2: Zero-LLM Instant Command (`computer_use_instant`)
- **Actor & Precondition:** User utterance or agent calling `computer_use_instant` before paying LLM latency.
- **Sequence & Trust Crossings:**
  1. `User/LLM -> handle_computer_use_instant` (untrusted text).
  2. Checks deterministic pure-local paths first (`undo_words.asks_undo`, case-insensitive `try_local_answer` using `Decimal` with zero `eval`, `timers.parse` with 160-char/printable/7-day caps, `open_first` strict `[\w -]+` regexes, and `instant.match` browser/media/window intents).
  3. **Deny:** empty text, division by zero, incompatible units, >160 chars, or ambiguous utterances return `matched: false` (fall back safely to planner; prefer false negatives over wrong actions).
  4. Side effects: local answers return pure text; action intents respect `dry_run` and target-window binding/recheck before sending any OS input.

## Flow 3: System-1 Vision Locate & Watch-and-Click (`computer_use_locate`, `computer_use_watch_click`)
- **Actor & Precondition:** Agent needing pixel targeting (`locate`) or repeated bounded clicks (`watch_and_click`) via local `GUI-Actor-2B`.
- **Sequence & Trust Crossings:**
  1. `LLM -> handle_computer_use_locate / handle_computer_use_watch_click`.
  2. Server validates `app`, `target`, optional 4-number `region` (`>= 112 px` each dimension), and clamps/rejects out-of-range `max_clicks` (`1..1000`) and `max_seconds` (`0 < s <= 120.0`). **Deny:** invalid bounds return `{ok: false, code: "invalid_arguments"}`.
  3. Checks `system1_status()` (pinned 11-file SHA-256 manifest in `locate_weights.py`, `OPENSKYDIVE_LOCATE`, GPU/runtime readiness). **Deny:** returns `{ok: false, code: "system1_unavailable", system1: ...}` instead of silently claiming success.
  4. Live execution (`watch_click.py`): enforces Private Mode refusal before reading, `always_ask` confirmation in Safe mode, same-control drift stop, `HandsOff` pointer/keyboard stop, and `Esc Esc` hard abort.

## Flow 4: Unified Dual-Driver Action & Log Redaction (`HybridComputerUseBackend` / `SkydiveComputerUseBackend`)
- **Actor & Precondition:** `computer_use` tool invoking `click`, `type_text`, `key`, `set_value`, `focus_app`, `capture`.
- **Sequence & Trust Crossings:**
  1. `HybridComputerUseBackend` enforces `evaluate_unified_step` (Private Mode, `code_check`, password/chord guards) **before** delegating to either `CuaDriverBackend` or `SkydiveComputerUseBackend`.
  2. `SkydiveComputerUseBackend` enforces hard boundaries even when `permission_mode == "unrestricted"` (password fields, risky chords, `ASK_EVERY_CLICK`, and `private_app` lock are NEVER bypassed).
  3. `type_text` / `set_value` detect `sensitive=True` or secret-like patterns, scrub active driver logs immediately (plus on `stop()`), using symlink-safe containment + atomic `fsync` + `replace`.
  4. **Deny:** if no real desktop driver is attached and `demo=False`, fails closed with `ActionResult(ok=False, code="driver_unavailable")`.

## Flow 5: External MCP Server (`hermes computer-use mcp`)
- **Actor & Precondition:** External MCP client launching `hermes computer-use mcp --tools <drive|handoff|all>`.
- **Sequence & Trust Crossings:**
  1. `hermes_mcp_bridge.py:parse_mcp_tool_sets` normalizes case and rejects unknown/empty toolsets (`ValueError`).
  2. `mcp_server.py` exposes requested tools (`drive`: `begin`, `observe`, `act`, `finish`; `handoff`: `do_task`, `guide_task`) plus documented shared control tools (`task_status`, `stop`).
  3. All desktop actions still traverse the bridge's `Authorizer` / safety gate; `sys.argv` is always restored in `finally`.

## Flow 6: Electron Desktop Overlay & Remote `device="user"`
- **Actor & Precondition:** Desktop renderer calling overlay IPC, or remote Hermes agent targeting `device="user"`.
- **Sequence & Trust Crossings:**
  1. **Electron Overlay (`skydive-overlay.ts` + `preload.ts`):** Preload exposes only allowlisted methods (`ALLOWED_OVERLAY_COMMANDS`), never a raw generic `ipcRenderer.invoke`. Main verifies trusted sender/mainFrame, rejects malformed `privateApp` without clearing Private Mode, blocks mode/private-app changes while `edgeRingState === 'working'`, requires `userConfirmed: true` to escalate out of `dry_run`/`guide` or clear Private Mode, and omits `nativeRustHelperPath` from renderer responses.
  2. **Remote `device="user"` (`tools/user_device/`):** `skydive_device` is part of `_FINGERPRINT_FIELDS` so toggling rebuilds agent tools; `schema.py` attaches/strips `device` across `DEVICE_TOOL_NAMES`, `computer_use`, and `SKYDIVE_DEVICE_TOOL_NAMES`; `dispatch.py` formats consent cards via `_DESCRIBE` and requires `device.authorize` grant before execution.
