# Profile permission wizard and session notices

## Owner decision

Each Hermes profile has one permission selection shared by its CLI, TUI and all messaging platforms. The local profile owner chooses through the built-in Hermes setup wizard. Add Permissions to full and quick setup before gateway launch, and expose the same step as `hermes setup permissions`. Never accept a permission change from conversation text, an agent tool, or a remote chat button.

Store the explicit selection in a versioned, atomically replaced file under the active Hermes home, separate from folder-permissions.json. Store only mode and custom capabilities. Protect both files from direct agent edits. Resolve the active profile at use time. Never inherit a different profile's selection or infer consent from existing folder rules. Cancel leaves a previous valid selection unchanged. Missing, unreadable, malformed or unknown choices require setup. Do not default to autonomous mode.

## Scope and enforcement

The mode caps the existing local file and terminal tools. Deny permits conversation only for this tool group. Read permits file reads. Edit permits writes and patches. Read + Edit permits both. Custom selects a nonempty subset of read, edit and command. Autonomous permits all three subject to normal controls. Explain each level and show a confirmation before saving. An allowed capability must still pass folder policy, secret protection and Hermes approvals. Retain existing folder restrictions and evaluate built-in safety rules even without a folder registry. Never elevate a denial, enable YOLO, grant unsandboxed execution or copy a previous session grant. The scope does not claim OS sandboxing of arbitrary programs or remote hosts.

## Session lifecycle

Check selection before a user session runs its first agent turn and on subsequent tool access. Cover CLI interactive and one-shot, TUI creation, resumed sessions and new/reset sessions, and authorized inbound gateway turns. When unset, offer the wizard in an interactive local terminal. In noninteractive environments block the turn with instructions for the owner. Keep setup and help reachable. Legacy profiles require one explicit selection. Reuse valid choices across restarts. Recheck before each turn so a revoked selection cannot keep working.

Display a concise mode and custom capability summary once on each session opening, including after reset. Use a visible CLI banner on stderr, a TUI notification, and the shared gateway delivery layer after authorization. Use each channel's native notice if available, otherwise send plain text to the originating chat and thread. For response-only API or webhook transports use response metadata or the response body. Include dynamic adapters. Never send notices to unrelated recipients. Avoid duplicate notices on retries and keep notices out of model history. If delivery fails, use a response fallback and log the error without sensitive paths or credentials. Never assume platform-specific OS popups can be forced.

## Acceptance

Exercise all modes, custom validation, first use, cancellation, profile isolation, restart, invalid storage, and precedence of stricter rules. Check CLI and TUI new/resume/reset, unauthorized gateway traffic, duplicate delivery, thread routing and adapter failure. Enumerate built-in and bundled platforms and exercise representative dynamic and response-only transports with offline doubles. Report tested coverage separately from real delivery. Run affected Python and TUI suites, build checks, and review the diff. No live messages to third parties.
