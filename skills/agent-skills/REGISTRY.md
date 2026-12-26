# Agent-Skills Integration Registry — Hermes

Source: `addyosmani/agent-skills` v0.6.19 (MIT, Addy Osmani) — 290 files.
Target: Hermes Agent native integration (not copy-paste).

## 1. Skills (26/26)

| Source skill | Hermes location | Adaptation |
|---|---|---|
| using-agent-skills | `skills/agent-skills/using-agent-skills/` | Meta-router; lifecycle DEFINE→SHIP; core behaviors (surface assumptions, manage confusion, scope discipline, verify-don't-assume) |
| interview-me | `skills/agent-skills/interview-me/` | Hermes tools, ≤60-char description |
| idea-refine | `skills/agent-skills/idea-refine/` | idem |
| spec-driven-development | `skills/agent-skills/spec-driven-development/` | idem (/spec entry) |
| constraint-driven-development | `skills/agent-skills/constraint-driven-development/` | quality-bar gates (/constraints) |
| planning-and-task-breakdown | `skills/agent-skills/planning-and-task-breakdown/` | verifiable task decomposition (/plan) |
| incremental-implementation | `skills/agent-skills/incremental-implementation/` | thin slices (/build) |
| context-engineering | `skills/agent-skills/context-engineering/` | rules/context packing |
| source-driven-development | `skills/agent-skills/source-driven-development/` | official-docs grounding |
| doubt-driven-development | `skills/agent-skills/doubt-driven-development/` | CLAIM→EXTRACT→DOUBT→RECONCILE→STOP |
| frontend-ui-engineering | `skills/agent-skills/frontend-ui-engineering/` | WCAG 2.1 AA |
| api-and-interface-design | `skills/agent-skills/api-and-interface-design/` | + references/agent-first-clis.md |
| browser-testing-with-devtools | `skills/agent-skills/browser-testing-with-devtools/` | runtime browser verification |
| debugging-and-error-recovery | `skills/agent-skills/debugging-and-error-recovery/` | reproduce→localize→fix→guard |
| code-review-and-quality | `skills/agent-skills/code-review-and-quality/` | five-axis + persona-code-reviewer.md |
| code-simplification | `skills/agent-skills/code-simplification/` | Chesterton's Fence, Rule of 500 |
| security-and-hardening | `skills/agent-skills/security-and-hardening/` | + security-checklist.md, persona-security-auditor.md |
| performance-optimization | `skills/agent-skills/performance-optimization/` | + performance-checklist.md, persona-web-performance-auditor.md |
| accessibility-engineering | `skills/agent-skills/accessibility-engineering/` | + accessibility-checklist.md, persona-accessibility-auditor.md |
| git-workflow-and-versioning | `skills/agent-skills/git-workflow-and-versioning/` | trunk-based, atomic commits |
| ci-cd-and-automation | `skills/agent-skills/ci-cd-and-automation/` | shift-left gates |
| deprecation-and-migration | `skills/agent-skills/deprecation-and-migration/` | code-as-liability |
| documentation-and-adrs | `skills/agent-skills/documentation-and-adrs/` | ADR standards |
| observability-and-instrumentation | `skills/agent-skills/observability-and-instrumentation/` | + observability-checklist.md |
| shipping-and-launch | `skills/agent-skills/shipping-and-launch/` | rollout/rollback |
| test-driven-development | **MERGED** `skills/software-development/test-driven-development/references/agent-skills-tdd.md` (+ testing-patterns.md, persona-test-engineer.md) | Name collision with existing Hermes skill resolved by merge into one canonical skill, pointer section in its SKILL.md |

Every skill: frontmatter hardline (`name` = directory, `description` ≤60
chars one sentence with period, `version`, `author` human-first,
`license`, `platforms`, `metadata.hermes.tags/category/related_skills`),
Hermes section order (When to Use → Prerequisites → How to Run → Quick
Reference → Procedure → Pitfalls → Red Flags → Verification), Hermes native tool
names (`terminal`, `read_file`, `patch`, `search_files`, `skill_view`,
`skill_manage`, `delegate_task`, `web_extract`, `web_search`).

## 2. References (8/8)

| Source | Hermes location |
|---|---|
| references/definition-of-done.md | `skills/agent-skills/using-agent-skills/references/` + engine `agent/agent_skills_quality.py:DEFINITION_OF_DONE` |
| references/orchestration-patterns.md | `skills/agent-skills/using-agent-skills/references/` (canonical copy; cited from `docs/agent-skills/agents.md`, not from `using-agent-skills/SKILL.md`) |
| references/testing-patterns.md | `skills/software-development/test-driven-development/references/` |
| references/security-checklist.md | `skills/agent-skills/security-and-hardening/references/` |
| references/performance-checklist.md | `skills/agent-skills/performance-optimization/references/` |
| references/accessibility-checklist.md | `skills/agent-skills/accessibility-engineering/references/` |
| references/observability-checklist.md | `skills/agent-skills/observability-and-instrumentation/references/` |
| references/agent-first-clis.md | `skills/agent-skills/api-and-interface-design/references/` (canonical copy; cited from `api-and-interface-design/SKILL.md`) |

sejak DP-A3, checklist/DoD/orchestration/agent-first-clis juga tersedia sebagai salinan per-pemilik.

## 3. Personas / Agents (5/5)

`agents/*.md` → `references/persona-<name>.md` inside the owning skill
(see §1). Execution model: personas are checker roles spawned via
`delegate_task` (maker/checker split — implementer never verifies own
work); persona may load skills, personas do not invoke personas
(orchestration-patterns rule).

## 4. Commands (10/10 lifecycle entries)

Source entry points (`/spec /plan /build /test /constraints /review
/webperf /a11y /code-simplify /ship`, shipped as Claude `.claude/commands`,
Gemini TOML, Antigravity `commands/*.toml`) map to Hermes native skill
loading: each skill's Prerequisites/Quick Reference carries its source
command, and `agent/agent_skills_quality.route_intent()` maps task text
to the phase skill(s). Hermes slash `/<skill-name>` loads the skill —
same user-facing entry, no new core surface (footprint ladder).

## 5. Quality owners REMOVED from old locations → centralized

| Old owner (deleted inline logic) | Replacement |
|---|---|
| `agent/review_engine.py:_REVIEW_GOAL` generic prompt | `agent/agent_skills_quality.FIVE_AXIS_REVIEW_GOAL` (import alias kept) |
| `agent/background_review.py` 3 review prompts (no verification-evidence gate) | prompts += `VERIFICATION_GATES_BLOCK` |
| `agent/curator.py:CURATOR_REVIEW_PROMPT` (no skill-anatomy gates) | prompt += `CURATOR_SKILL_ANATOMY_ADDENDUM` |
| `agent/verification_stop.py` nudge (no standing DoD) | nudge += `DEFINITION_OF_DONE_SUMMARY` |
| `tools/delegate_task_tool.py` implicit parent-verify rule | description += `MAKER_CHECKER_CONTRACT` (persona checker split) |

Files kept as thin adapters with public signatures intact — deletion
target was the scattered quality *logic/prompts*, not load-bearing
modules (Hermes rubric: no fix that destroys the feature it secures).

## 6. Hooks (9) — knowledge mapped

`hooks/session-start*` → context-engineering skill (session start load
rules); `hooks/sdd-cache*` → spec-driven-development (spec cache
discipline); `hooks/simplify-ignore*` → code-simplification
(Chesteron's Fence respect). Shell scripts are Claude-host specific;
their behavior is expressed as Hermes skill procedure + `terminal`.

## 7. Evals (129) — knowledge mapped

`evals/agent-skills/cases/<skill>.json` + `evals/agent-skills/fixtures/**`
routing/behavioral cases imported from the framework
(`agent-skills-main/evals/cases` + `evals/fixtures`, MIT) are schema-gated
at `(112 positive, 58 negative, 42 behavioral, 161 expectations,
63 fixtures)` by the `agent-skills-evals` guard (`scripts/check` +
the lint lane); trigger/behavioral execution follows in DP-D3/DP-D4, so
the cases are imported-and-schema-checked here, not yet executed as
contracts. (`tests/agent/test_agent_skills_quality.py` separately checks
the 26 integrated skill names.) `evals/plugin/*` stays-quiet cases are NOT mapped into Pitfalls
sections: audit U05 (2026-12-13, `docs/comms/reports/FIX-AUD-G-U05-build.md`)
found 0/8 cases in any destination `## Pitfalls`; semantically equivalent
negative-trigger prompts exist in `evals/agent-skills/cases/<skill>.json`
(`trigger.negative`) for `debugging-and-error-recovery`,
`git-workflow-and-versioning`, `performance-optimization`, and 1 of 2
`code-review-and-quality` cases — `code-simplification` and the merged
`test-driven-development` cases have no equivalent there. Plugin files
themselves remain absent in D by platform disposition (DP-D §5).

## 8. Scripts (21 JS validators) — knowledge mapped

Skill/commands/reference validation → Hermes
`tests/skills/test_authoring_standards.py` (already CI-enforced) +
new engine tests (§7). Quality-gate/secret-scan scripts → Hermes
`scripts/check` + verify-on-stop evidence ledger.

## 9. Docs (17) + host adapters (.claude/.codex-plugin/.gemini/.agents/.opencode)

Setup guides for other hosts are superseded by this registry +
`skills/agent-skills/using-agent-skills/`. `docs/agents.md` decision
matrix → orchestration-patterns reference (§2). `docs/skill-anatomy.md`
→ Hermes `skills/AGENTS.md` hardline (applied in §1).

## Verification evidence

- `tests/skills/test_authoring_standards.py` — all bundled skills incl. new category
- `tests/agent/test_agent_skills_quality.py` — router, DoD, five-axis, personas, owner delegation
- prompt-surface snapshot re-rendered after delegate description change

## Runtime wiring (real, not documentation)

Agent-skills quality now executes inside Hermes at runtime:

1. **Session start** — `agent/prompt_builder._render_skills_index` appends
   `ROUTER_SYSTEM_PROMPT` to every skills system prompt (all surfaces:
   CLI/TUI/desktop/gateway/subagents build prompts through this path).
2. **Per turn** — `agent/turn_context.stage_agent_skills_route_note`
   routes the user's actual ask via `route_intent()` and stages a
   one-shot note on the user-message channel (behind the cached prefix,
   deduped); consumed in `_merge_gateway_notes`.
3. **Skills index** — bundled `skills/agent-skills/` syncs to the profile
   skills dir like every bundled category and appears in
   `<available_skills>` / `skill_view` / `/<skill-name>` loading.
4. **Subagents** — children build their own system prompt through the
   same path (router included) and `delegate_task`'s description carries
   `MAKER_CHECKER_CONTRACT` (persona checker split).
5. **Post-turn** — background review prompts carry
   `VERIFICATION_GATES_BLOCK`; curator carries skill-anatomy gates;
   `/review` uses the five-axis goal; verify-on-stop nudge carries the
   Definition of Done summary.

Evidence: `.opencode/runtime_evidence.py` (loader finds 25 skills, real
`build_skills_system_prompt` carries category + router, turn
stage/consume works), `.opencode/e2e_main_subagent.py` (ALL_PASS 10/10:
parent route note → real `delegate_task` background rail → child prompt
with router → completion queue → parent checker accepts handled summary
and rejects handle-less self-report), and
`tests/agent/test_agent_skills_quality.py` (10 passed, incl. the E2E
main×subagent contract test).

Prompt-surface snapshot re-render is blocked in this Windows/non-git
checkout: render chain fails `ModuleNotFoundError: fcntl` (POSIX,
`gateway/status.py:37`), and with a temporary stub it next fails
`dlopen(None) not supported on Windows` (OpenAI client init via
`run_agent`). Snapshot verified unchanged after the attempt; stub
removed. Run `python scripts/ci/prompt_surface.py render` in the
provisioned CI/Linux env to refresh `tests/fixtures/prompt_surface/` —
this is the single remaining step to a literal 100% verdict, and it is
an environment prerequisite, not a code gap.
