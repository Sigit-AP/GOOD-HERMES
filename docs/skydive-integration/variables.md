# Configuration, Environment Variables & Secrets: GOOD-HERMES × openSkydive

## Environment Variable & Secret Inventory

| Name | Used By | Scope | Source | Rotation / Lifespan | Risk & Controls |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `HERMES_SKYDIVE_REDACT_LOGS` | `tools/computer_use/skydive/log_redaction.py` | Local host (Python) | Process env (default `"1"`, opt-out `"0"`) | Startup-frozen default; per-process | **High** if disabled: `~/.computer-use/logs` could retain typed secrets. Default ON; opt-out explicit only. |
| `HERMES_YOLO_MODE` | `approval/gate.py` | Local host (Python) | Process env (frozen at import `_YOLO_MODE_FROZEN`) | Process lifetime | **High**: skips routine confirmations; NEVER bypasses Private Mode, passwords, risky chords, or `ask_every_click`. |
| `HERMES_CUA_DRIVER_CMD` | `tools/computer_use/cua_backend_driver.py` | Local host (Python) | Process env | Operator config | **Medium**: overrides `cua-driver` binary path; keep operator-owned only. |
| `HERMES_COMPUTER_USE_PROVIDER` | `plugins/computer_use/` | Local host (Python) | Config / env (`hybrid`, `skydive`, `cua`) | Session / config | **Low**: selects computer-use provider plugin. |
| `HERMES_SKYDIVE_SAFETY_MODE` | `tools/computer_use_skydive_tools.py` | Local host (Python) | Host env/config (`normal`, `safe`, `ask_every_click`) | Session / config | **High**: server-authoritative minimum safety floor; model args cannot downgrade it. |
| `HERMES_SKYDIVE_PRIVATE_APP` | `tools/computer_use_skydive_tools.py`, `skydive/backend.py` | Local host (Python) | Host env/config | Session | **High**: pins `OneApp` Private Mode isolation. |
| `OPENSKYDIVE_AGENT` | `tools/computer_use/skydive/agent_choice.py` | Local host (Python) | Process env (`jiuwen`, `classic`, `demo`) | Process | **Low**: selects agent engine (`jiuwen` v2 default). |
| `OPENSKYDIVE_INSTANT` | `tools/computer_use/skydive/instant.py` | Local host (Python) | Process env (`1`/`0`) | Kill switch | **Low**: emergency kill switch for zero-LLM instant commands. |
| `OPENSKYDIVE_LOCATE` | `tools/computer_use/skydive/local_status.py` | Local host (Python) | Process env (`on`/`off`) | Kill switch | **Low**: enables/disables local System-1 vision model. |
| `OPENSKYDIVE_LOCATE_MIN_SCORE` | `tools/computer_use/skydive/locate.py` | Local host (Python) | Process env (default `0.1`) | Config | **Low**: minimum confidence floor for `locate`. |
| `OPENSKYDIVE_TEST_UPDATE` | `tools/computer_use/skydive/doctor.py` | Test-only | Test env | Never in prod | **Low**: test fixture switch. |
| `HERMES_VOICE_DEBUG` | `hermes_cli/voice.py` | Local host (Python) | Process env | Dev-only | **Low**: verbose voice diagnostics; ensure no audio PII exported. |
| Provider API Keys & OAuth Tokens (`OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `DASHSCOPE_API_KEY`, `providers.json`, `chatgpt_account.py`, OS keyring) | Model & Live Voice adapters (`tools/computer_use/skydive/`) | Local host / OS Keyring (Server-only) | OS keyring / user config (`~/.hermes/`, `~/.openskydive/`) | Rotate immediately on suspected log leak | **Critical**: scrubbed by `log_redaction.py` (Bearer, `sk-*`, `AIza*`, `gh*_*`, JWT `eyJ*`, URL creds, AWS keys, JSON/quoted passwords). |
| Loopback Bridge Token (`app_link.py`) | `native/device-helper` ↔ Python bridge | Local loopback only | Per-run ephemeral token file | Regenerated every launch | **Medium**: authenticates local IPC greeting handshake. |

## Client-Bundle & Renderer Secret Guarantee
- **Verified:** Zero API keys, OAuth tokens, or OS keyring credentials are bundled into `apps/desktop/src/overlay/` or exposed via `apps/desktop/electron/preload.ts`.
- `apps/desktop/electron/skydive-overlay.ts` explicitly strips `nativeRustHelperPath` from renderer-returned state objects so internal filesystem paths do not leak to renderer code.

## Pre-Go-Live Secrets & Logging Checklist
1. Confirm `HERMES_SKYDIVE_REDACT_LOGS` is unset or `"1"` (enabled).
2. Confirm `~/.computer-use/logs` contains no symlinks or junctions pointing outside the log directory (`log_redaction.py` refuses symlinks and checks `is_relative_to`).
3. Confirm `git status` shows zero untracked `.env*`, `*.key`, `*.pem`, or `build/` secrets.
4. Confirm `tools/computer_use/schema.py` and `pyproject.toml` have 0 unintended modifications.
