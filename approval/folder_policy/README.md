# Local folder permissions

This optional profile layer uses the autonomous-decision 2.2.1 policy engine. Hermes applies it to local file reads, writes, patch targets, local terminal commands, and structured clarification questions. It never overrides a native refusal or grants approval for a pending request.

## Enable for one profile

Use a trusted Node.js runtime on PATH (tested with Node 25). In the active Hermes profile directory, create `folder-permissions.json` using a trusted editor. Keep it outside the project being inspected. Replace the example paths with absolute paths for your machine.

```json
{
  "version": 2,
  "globalSecretProtection": true,
  "defaultUnregisteredBehavior": "ask",
  "folders": [
    {"path": "/srv/example", "mode": "full", "networkPolicy": "ask", "approvedByUser": true},
    {"path": "/srv/example/private", "mode": "deny", "approvedByUser": true}
  ]
}
```

Only set approvedByUser after the profile owner authorizes the scope. Modes are read, edit, read_edit, full, custom and deny. Full includes commands. A session entry requires scope set to session and conversationId equal to the Hermes session key. Use expiresAt with an ISO timestamp for a time limit. Secret grants also need a session or expiry. The most specific active folder wins. Expired or inactive entries fall back to another matching rule or the default.

For network commands the optional networkPolicy accepts deny, ask or allow. Recognized publishing commands still require review. Recognition is heuristic. Use an OS sandbox and network controls for isolation. Other routes such as remote terminal backends, MCP, and arbitrary program internals are outside this layer.

## Enforcement and recovery

- Missing registry disables this optional layer. Protect the registry and its parent with host permissions. An invalid registry, unavailable runtime, or timeout blocks guarded local operations.
- Allow continues into Hermes checks. Deny stops execution. Ask and force_ask stop the operation for review instead of displaying the AGY dialog. Review the profile outside the agent before retrying.
- Routine engineering questions may be suppressed. Uncertain or critical questions can still reach the user. An unavailable question classifier preserves the ordinary user prompt. No answer is fabricated.
- No AGY workspace permissions, login, session history, or audit logs are imported. The bridge sends requests over stdin without a shell and does not run command samples. AGY-only artifact exceptions and workspace routing do not apply.

For a read-only registry check, run `node approval/folder_policy/engine/manage-folder-permissions.js doctor --config /absolute/path/to/folder-permissions.json`. Always specify the profile file explicitly for the management CLI. A leftover lock after an interrupted write requires checking that its owner has stopped before manual recovery.

## Verification

Run `node --test tests-js/folder-policy.test.mjs` and `scripts/run_tests.sh tests/approval/test_folder_policy.py`. For cross-installation comparison set AGY_REFERENCE_SCRIPTS **only in the test process** to the absolute directory of the trusted AGY scripts. This loads code from that directory. Without a reference, the Node tests check the local adapter and question fixtures only.
