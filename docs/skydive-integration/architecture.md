# Unified Device Architecture: GOOD-HERMES × openSkydive

## Product Overview & Key Assumptions
GOOD-HERMES integrates 100% of `ThinkFlowLab/openSkydive` (1,487 files, Apache-2.0) directly into GOOD-HERMES's native device-control subsystem as **one unified polyglot codebase** rather than a separate sidecar product:
- Existing GOOD-HERMES surfaces (`cua-driver`, `approval/gate.py`, `tools/user_device/`, `hermes_cli/voice.py`, `apps/desktop` Electron host) are **merged and elevated**.
- Capabilities absent from GOOD-HERMES (`run_plan`, 104 `openJiuwen` driver patches, Swift/C/C# screen-stream, 40+ zero-LLM instant commands, stateful `undo`, System-1 `locate`/`watch_and_click`, full-duplex live voice, Rust native OS helper, Electron overlay UX, Blood QC/Benchmark harness) are **ported 1:1** with `0` dropped functional capabilities.
- Frozen contracts (`tools/computer_use/schema.py` prompt-cache schema and `pyproject.toml` metadata) remain untouched; new tools register under toolset `computer_use_skydive`.

## Polyglot Tech Stack (`protocol/device/polyglot_manifest.json`)

| Language | Role in Unified Device OS | Key Repo Locations |
| :--- | :--- | :--- |
| **Blood** (`blood 0.0.28`) | Native QC gate, contract validator, all-mode disk parity auditor, `-O3` benchmark suite | `qc/skydive-qc/{package,main,contracts,ledger,scorer,qc_tests,qc_bench}.blood` |
| **Rust** | Native OS helper primitives (`esc_esc`, `pointer`, `tracker`, `timers`, `voice/{macos,windows}`, `mcp_mode`) & `cua-driver` | `native/device-helper/` |
| **Python** | Agent orchestration, `run_plan`, 40+ instant commands, safety gate, log redaction, System-1 vision, live voice, MCP server, polyglot doctor | `tools/computer_use/skydive/`, `tools/computer_use_skydive_tools.py`, `tools/polyglot_runtime/`, `plugins/computer_use/{skydive,hybrid}/` |
| **TypeScript / Electron** | Desktop overlay host IPC, preload allowlist bridge, overlay UI views, `user-device` descriptor | `apps/desktop/electron/skydive-overlay.ts`, `apps/desktop/electron/preload.ts`, `apps/desktop/src/overlay/`, `apps/desktop/electron/user-device/` |
| **C#** (.NET) | Windows native `GraphicsCapture` screen-stream binary | `native/screen-stream-win/` → `build/native/screen-stream-win/openskydive-screen-stream.exe` |
| **Swift + C** | macOS `ScreenCaptureKit` screen-stream & hide-app shims | `native/screen-stream-macos/` |
| **C** | Linux X11 screen-stream binary | `native/screen-stream-linux/` |
| **Shell / PowerShell** | Patch application, cross-OS native builds, bundling | `scripts/device-polyglot/` |
| **Extensible Slot (Go/future)** | Pluggable polyglot worker contract | `protocol/device/polyglot_manifest.json`, `tools/polyglot_runtime/registry.py` |

## Topology & Data Flow
```
User / Gateway / Remote Agent
   │
   ├─► tools/registry.py (toolset: computer_use + computer_use_skydive)
   │      ├─► computer_use (frozen schema) ─► HybridComputerUseBackend
   │      │       ├─► Unified Safety Gate (hermes_gate_bridge + approval/gate.py)
   │      │       ├─► CuaDriverBackend (background-first / Wayland / sandbox)
   │      │       └─► SkydiveComputerUseBackend (openJiuwen driver + log_redaction)
   │      ├─► computer_use_plan   ─► hermes_plan_bridge ─► evaluate_skydive_step ─► plan execution
   │      ├─► computer_use_instant ─► hermes_instant_bridge ─► instant / answers / timers / undo / open_first
   │      ├─► computer_use_locate / computer_use_watch_click ─► hermes_vision_bridge ─► locate / watch_click
   │      └─► device="user" ─► tools/user_device/{descriptor,schema,dispatch}.py ─► Electron Desktop
   │
   ├─► hermes computer-use mcp ─► hermes_mcp_bridge ─► mcp_server (drive / handoff / shared control)
   ├─► hermes computer-use polyglot-doctor / qc ─► tools/polyglot_runtime ─► qc/skydive-qc (Blood)
   └─► apps/desktop Electron Main (skydive-overlay.ts + preload allowlist) ─► apps/desktop/src/overlay/
```

## Trust Boundaries
1. **Untrusted LLM / Remote Prompt → Tool Handlers & Unified Safety Gate**: Model arguments (`app`, `steps`, `code`, `title`, `utterance`, `region`) are untrusted. Host policy (`safety_mode`, `private_app`, `permission_mode`, `code_check.check`, `OneApp`, password/chord guards) is strictly server-side and non-downgradeable by model arguments.
2. **Typed User Secrets → Local Driver Logs (`~/.computer-use/logs`)**: Sensitive inputs and secret-like tokens must be redacted before persisting and scrubbed atomically without following symlinks/junctions.
3. **Electron Renderer / Webviews → Main Process Overlay State (`skydive-overlay.ts`)**: Renderer IPC calls are untrusted until verified against trusted main/overlay window sender + mainFrame, strict type/enum allowlists, running-task locks, and explicit confirmation to escalate out of `dry_run`/`guide` or clear Private Mode.
4. **External MCP Client → Local Desktop (`hermes computer-use mcp`)**: Loopback/stdio MCP clients are scoped strictly by requested toolsets (`drive`, `handoff`) with documented shared control boundaries.
5. **Remote Agent → User's Desktop (`device="user"`)**: Every remote action requires explicit desktop declaration (`mode != off`), fingerprint binding (`_FINGERPRINT_FIELDS`), and `device.authorize` (`once` or `session`) consent.

## Known Risks & Assumptions (Code-Backed)
- **Optional External Runtime Binaries / Weights**: Patched `openJiuwen` driver (`scripts/device-polyglot/computer-use.ref`), `GUI-Actor-2B` (~4.5 GB pinned SHA-256 weights in `locate_weights.py`), and macOS/Linux screen-stream compilers are environment-dependent. When absent, backends and tools fail closed with explicit `driver_unavailable` / `system1_unavailable` payloads instead of silently faking success.
- **Rust Helper Crate Build**: `native/device-helper/Cargo.toml` requires online crates.io resolution (e.g., `dirs ^7`) for full `cargo test` builds; `cargo metadata --no-deps` validates offline.
- **Cross-OS Coverage on Windows Host**: Swift (`native/screen-stream-macos/`) and Linux X11 C (`native/screen-stream-linux/`) cannot compile natively on Windows (`polyglot-doctor` marks them `[SKIP]`).
- **Not Applicable Conditional Docs**:
  - No public/indexable SEO web routes — no `seo.md`.
  - No transactional/automated email sending — no `emails.md`.

## Related Documents
- [flows.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/flows.md) — Load-bearing runtime flows, trust crossings, and deny cases.
- [permissions.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/permissions.md) — Unified role/mode matrix and non-bypassable hard invariants.
- [variables.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/variables.md) — Configuration, environment variables, secrets, and rotation checklist.
- [automation.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/automation.md) — Embedded agent surfaces, prompt vs hard guardrails, and kill switches.
- [cron.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/cron.md) — Local timers/alarms, bounded click-watchers, and CI polyglot workflows.
- [tests.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/tests.md) — Derived test-coverage map (Existing / Proposed / Gaps + CI gate).
- [PARITY_LEDGER.md](file:///D:/SIGIT/2%20GITHUB/GOOD-HERMES/docs/skydive-integration/PARITY_LEDGER.md) — File-by-file 1,487-file 1:1 accounting ledger.
