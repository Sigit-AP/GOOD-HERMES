---
name: accessibility-engineering
description: "Use when auditing WCAG contrast and screen reader access."
version: 1.0.0
author: Addy Osmani (@addyosmani), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [accessibility, wcag, a11y]
    category: agent-skills
    related_skills: [frontend-ui-engineering]
---

# Accessibility Engineering Skill

## Overview

Accessibility is not a polish step — it's a legal requirement in many jurisdictions, an engineering quality standard, and a prerequisite for shipping. This skill audits existing interfaces, triages the findings, and remediates verified violations. The goal is WCAG 2.2 AA compliance supported by automated tools and manual testing.

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT): same workflow
and verification gates, restructured to Hermes skill anatomy with Hermes
native tools (`terminal`, `read_file`, `patch`, `search_files`,
`skill_view`, `skill_manage`, `delegate_task`, `web_extract`).

## When to Use

- Before shipping a user-facing change that needs an accessibility audit
- When a11y issues are reported (e.g., "screen reader can't read this", "keyboard navigation broken")
- When auditing an existing interface for compliance
- When triaging axe-core or pa11y findings
- When remediating verified accessibility violations

**Do NOT use** for building new UI components from scratch; use `frontend-ui-engineering` for construction guidance. Do not use for backend-only changes, CLIs, or library code with no UI output.

## Prerequisites

- Load this skill fully with `skill_view` before acting; never skim-skip it.
- Use Hermes native tools in prose and execution: `terminal` for commands,
  `read_file`/`patch`/`write_file` for files, `search_files` for search,
  `web_extract`/`web_search` for docs, `delegate_task` for subagents.
- Phase: REVIEW. Lifecycle entry point: `/a11y` (Hermes: load by skill name; see `using-agent-skills`).

## How to Run

1. `skill_view(name="accessibility-engineering")` to load this workflow.
2. Apply the Procedure in order; do not skip its verification gates.
3. For parallel specialist review, spawn personas via `delegate_task` with
   the persona reference from this skill's `references/` (maker/checker:
   the implementer never verifies its own work).
4. Finish only when Verification passes with fresh evidence.

## Quick Reference

| Phase | Hermes entry | Source entry |
|---|---|---|
| REVIEW | `skill_view(name="accessibility-engineering")` | `/a11y` |

## Procedure

### /a11y Command Modes

`/a11y` runs a dedicated accessibility audit covering keyboard navigation, screen reader support, color contrast, form labeling, and structural WCAG 2.2 AA compliance.

#### Determine the mode

- **Deep mode** — activate when any of these is available:
  - An axe-core or pa11y JSON report file (generate a combined report via `scripts/audit-a11y.sh` as instructed in Phase 2 below)
  - A live URL — instruct the user to run `scripts/audit-a11y.sh`
  - Chrome DevTools MCP (for live DOM inspection, contrast checking, and rendering analysis)
- **Quick mode** — default when no tool output is available. Scan source code for structural anti-patterns (missing labels, `div`-as-button, no `alt` text, skipped heading levels).

#### Run the audit

Spawn the `accessibility-auditor` persona via `delegate_task` with `persona="accessibility-auditor"` (`references/persona-accessibility-auditor.md`). Pass it explicitly:

- The files, components, or diff under review
- Any artifact paths (axe-core JSON, pa11y JSON, audit script output)
- The target URL or component when known
- A note on which mode you expect (`Quick` or `Deep`), so the auditor surfaces missing inputs if `Deep` was intended

#### Output

Return the full audit report directly to the user (WCAG scorecard, severity-ranked findings, positive observations, and remediation guidance with code examples). No synthesis or merge step is needed — this is a single-persona command.

## Workflow



### Phase 1: Route New UI Work


For component construction, interaction patterns, and focus-management guidance, use `../frontend-ui-engineering/SKILL.md`. Do not restate that skill here. Return to this workflow once an interface exists and needs auditing or remediation.


### Phase 2: Run Automated Audit


Execute accessibility checks in this order:

```bash
# axe-core rules through pinned @axe-core/cli (the axe-core package ships no CLI)
npx --yes @axe-core/cli@4.13.0 http://localhost:3000 --exit

# Keep the JSON for the accessibility-auditor
npx --yes @axe-core/cli@4.13.0 http://localhost:3000 --dir ./a11y-reports --save axe.json

# Pinned pa11y for HTML validation (WCAG2AA rules via HTML_CodeSniffer)
npx --yes pa11y@9.1.1 http://localhost:3000
```

For a combined report, resolve [scripts/audit-a11y.sh](scripts/audit-a11y.sh) relative to this skill's directory, then run `bash "<absolute-skill-directory>/scripts/audit-a11y.sh" url <url> --json`. Replace `<absolute-skill-directory>` with the absolute path to the directory containing this loaded `SKILL.md`; a plugin or per-skill install may place it outside the project being audited. It runs both pinned tools, records their status and versions, and fails rather than reporting a clean result when either tool does not produce a valid report.

Review the violations grouped by severity:
- **Critical** — Blocks screen reader access entirely (missing alt text on info images, empty buttons)
- **Serious** — Makes content difficult or impossible to access (low contrast, missing labels)
- **Moderate** — Causes confusion or extra effort (heading level skips, redundant ARIA)
- **Minor** — Cosmetic or progressive enhancement (missing lang attribute on inner elements)

For each violation, verify it's a real issue (not a false positive) by inspecting the element in the browser.


### Phase 3: Manual Testing


Automated checks are a smoke test, not proof of conformance. Complete the audit manually.

**Keyboard audit:**
1. Tab through every interactive element — can you see where you are?
2. Activate buttons and links with Enter/Space
3. Close modals with Escape
4. Navigate lists with Arrow keys
5. Verify no keyboard traps exist

**Screen reader audit (VoiceOver on macOS, NVDA on Windows):**
1. Navigate by heading (VoiceOver: Ctrl+Option+Cmd+H) — is the structure logical?
2. Navigate by landmark (open the rotor with Ctrl+Option+U, choose Landmarks) — are regions labeled?
3. Navigate by link (open the rotor with Ctrl+Option+U, choose Links) — do link descriptions make sense out of context?
4. Interact with a form — are labels announced? Are error messages read?
5. Navigate a dynamic update — are changes announced?

**Visual audit:**
1. Verify color contrast (4.5:1 text, 3:1 large text, 3:1 UI components)
2. Zoom to 200% — does layout break or overlap?
3. Test with forced colors / high contrast mode (Windows High Contrast)
4. Reduce motion (prefers-reduced-motion) — are animations disabled?
5. Test focus visibility — is the focus ring visible against all backgrounds?


### Phase 4: Fix Violations


For each finding, apply the remediation in order:

1. **Fix the root cause** — Replace a `<div>` with `<button>`, add `<label>`, set `alt` text
2. **Add ARIA as bridge** — If native HTML can't express the pattern, add ARIA attributes
3. **Test the fix** — Re-run the automated check and manual verification

Apply the accessibility checklist (`references/accessibility-checklist.md`) as a minimal baseline.


## See Also


- `references/accessibility-checklist.md` — Quick reference for WCAG 2.2 AA
- `../frontend-ui-engineering/SKILL.md` — Building accessible components from the start
- `references/persona-accessibility-auditor.md` — Dedicated a11y audit persona for deep reviews

## Common Rationalizations

| Rationalization | Reality |
|---|---|
| "We'll fix a11y later" | Delayed remediation compounds across components and can create legal liability. Audit before shipping. |
| "Automated tools caught everything" | Automated checks cannot prove keyboard or screen reader behavior. Manual testing is mandatory. |
| "Screen reader users are a tiny minority" | Accessibility is a requirement, not a usage-share calculation. Keyboard navigation, captions, and clear structure also help users across contexts. |
| "This is an internal tool, it doesn't need a11y" | Internal tools are subject to the same regulations. Disabled employees and contractors need access. |
| "I'll just use aria-label everywhere" | ARIA is a bridge, not a foundation. Semantic HTML first. Overusing ARIA creates maintenance burden and can make things worse. |
| "The design system handles accessibility" | Design systems provide accessible primitives. How you compose them determines whether the result is accessible. |
| "The audit passed axe-core, so we're done" | Pass axe-core as a smoke test, then test with screen readers and keyboard. A green lighthouse score is not a clean bill of health. |

## Red Flags

- Elements that look clickable but aren't keyboard-focusable
- Color as the sole indicator of state (red for error, green for success)
- Focus outline removed without a visible replacement
- Missing labels on form inputs
- No heading hierarchy or skipped heading levels
- Empty or unlabeled buttons and links
- Modals that don't trap focus or restore focus on close
- No `alt` text on meaningful images (or `alt=""` missing on decorative ones)
- Touch targets that fail SC 2.5.8's 24x24 CSS px size-or-spacing requirement and do not qualify for an exception (AA; 44x44 is the AAA target, SC 2.5.5)
- Autoplaying video or audio without controls
- Low contrast text (especially on hover, disabled states, placeholders)

## Verification

After completing the accessibility workflow:

- [ ] Automated audit passes with no Critical or Serious violations
- [ ] All interactive elements are keyboard accessible (Tab, Enter, Escape, Arrow keys)
- [ ] Screen reader navigation by heading, landmark, and link verified with a named browser + AT pair (or recorded as `manual` and untested — never reported as verified)
- [ ] Focus order matches visual order
- [ ] Color contrast passes 4.5:1 text / 3:1 large text / 3:1 UI components
- [ ] All form inputs have associated labels
- [ ] All images have appropriate `alt` text
- [ ] Dynamic content changes are announced (aria-live)
- [ ] Page is usable at 200% zoom with no content loss
- [ ] Touch targets satisfy SC 2.5.8's 24x24 CSS px size-or-spacing requirement or a normative exception (AA); 44x44 is the enhanced AAA target (SC 2.5.5)

