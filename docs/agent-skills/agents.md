# Agent Personas in Hermes

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

This document covers the five agent-skills checker personas inside Hermes.
It does not replace the Hermes personality documentation: `SOUL.md`,
`/personality` presets, and custom personalities in config are a different
mechanism (session voice) and stay canonical in
[Personality & SOUL.md](../../apps/docs/content/en/user-guide/features/personality.md).
The relation to skills and commands spelled out below is the part that page
does not cover: here a *persona* is a task-scoped checker role loaded into a
delegated child, not a voice preset for the main session.

## How personas relate to skills and commands

Three layers, three different jobs:

| Layer | What it is | Hermes example | Composition role |
|-------|-----------|----------------|------------------|
| **Skill** | A workflow with steps and exit criteria | `code-review-and-quality` | The *how* — loaded into a session or a child |
| **Persona** | A role with one perspective and one output format | `code-reviewer` | The *who* — the checker viewpoint for one delegated child |
| **Command** | A user-facing entry point | `/spec`, `/ship`, `/webperf` | The *when* — loads a skill, or (for `/ship`) triggers the fan-out pattern in the skill body |

Composition is done by the user or the main agent. Personas do not invoke
other personas; a persona may load skills, because skills are the *how* it
works through. The five registered personas live as
`references/persona-<name>.md` files inside their owning skill (see the
[registry](../../skills/agent-skills/REGISTRY.md)) and are resolved by exact
key through the loader described under
[Hermes interop](#hermes-interop) below.

## When to use each

### Direct persona invocation

In Hermes there is no user-typed persona call. The direct form is a
delegated child whose task sets the `persona` parameter
(`tools/delegate_task_tool.py`, persona entry in the task schema): the
runtime loads that persona's body and prepends it, labelled
`PERSONA: <name>`, to that child's context, while the child's system prompt
stays generic. An unknown persona name fails the whole call before any child
spawns. How context reaches a child is covered by
[How Subagent Context Works](../../apps/docs/content/en/user-guide/features/delegation.md#how-subagent-context-works);
this document adds only the persona delta: the perspective comes from the
registered persona file, not from a SOUL preset.

| Persona | Owning skill | Best for |
|---------|-------------|----------|
| `code-reviewer` | `code-review-and-quality` | Five-axis review of a change before merge |
| `security-auditor` | `security-and-hardening` | Vulnerability spotting and hardening review |
| `test-engineer` | `test-driven-development` | Test strategy and coverage gaps |
| `web-performance-auditor` | `performance-optimization` | Loading, rendering, and network performance |
| `accessibility-auditor` | `accessibility-engineering` | Keyboard, screen-reader, and contrast review |

### Slash command (single skill behind it)

Every installed skill is reachable as `/<skill-name>`, and nine short aliases
are registered on top of the long slugs in `agent/skill_commands.py`
(`/spec`, `/constraints`, `/planning`, `/build`, `/test`, `/code-simplify`,
`/webperf`, `/a11y`, `/ship`). Loading one runs the skill in the main
session — the persona body is **not** loaded. `/review` and `/plan` are not
skill aliases: those names belong to core Hermes commands, so the aliases
deliberately skip them (a skill whose slug collides with a core command
stays loadable through `/skill <name>` instead of auto-registering). For the
full alias table and its copy semantics see
[Using Commands](getting-started.md#using-commands).

One menu consequence worth knowing: gateway command menus list canonical
skill entries only — alias copies are filtered out of the menus so they do
not burn slots twice, while typed `/<short>` dispatch still resolves. The
Telegram menu is capped (60 slots by default), so palette space goes to
canonical names first; typed short names are not affected by the cap.

### Slash command (orchestrator — fan-out)

Pick this only when independent investigations can run in parallel and one
agent merges their reports. The endorsed pattern in this tree is `/ship`: its
skill body instructs the main agent to issue **one** `delegate_task` call
whose three tasks each set `persona` (`code-reviewer`, `security-auditor`,
`test-engineer`), then synthesize a go/no-go decision. See the
[shipping-and-launch skill](../../skills/agent-skills/shipping-and-launch/SKILL.md)
for the procedure itself; the shared pattern catalog lives in
[orchestration-patterns.md](../../skills/agent-skills/using-agent-skills/references/orchestration-patterns.md).

## Decision matrix

```
One perspective on one artifact?
└── Yes → delegate one child with persona=<role>
    └── No → Are the sub-tasks independent (no shared mutable state, no ordering)?
             ├── Yes → one delegate_task call, tasks[] in parallel (per persona), main agent merges
             └── No  → run the lifecycle steps sequentially in the main session (/spec → /plan → /build → /test → /review)
```

## Worked example: valid orchestration

`/ship` is the canonical fan-out in this tree:

```
one delegate_task call
  ├── persona=code-reviewer        → review report
  ├── persona=security-auditor     → security report
  └── persona=test-engineer        → coverage report
                  ↓
        merge in the main agent (never in a child)
                  ↓
        go / no-go decision + rollback plan
```

Why this shape works here:

- Each child reads the same change but reports a different perspective, so the parallel batch buys wall-clock time instead of duplicated effort.
- Fresh child contexts keep the main session free of three long review transcripts.
- The merge sits with the agent that holds the full conversation, so the decision step stays small.

## Worked example: invalid orchestration (do not build this)

A `meta-orchestrator` persona whose only job is deciding which other persona
to call is an anti-pattern in Hermes too:

```
meta-orchestrator persona → paraphrases it picked "needs review" → code-reviewer child → paraphrase back → user
```

Why it fails:

- A pure routing layer adds hops without adding domain judgment.
- Each paraphrase hop loses detail and spends tokens on restating the child instead of reading the change.
- The user or main agent already knows which perspective is wanted; invoking it directly is one step, not three.
- Intent routing already exists one layer up (the `using-agent-skills` router), so a persona-level router duplicates it in the wrong place.

## Rules for personas

1. One persona, one role, one output format. When a second role appears, register a second persona instead of widening the first.
2. **Personas do not invoke personas.** Delegation composition belongs to the user or the main agent (a parallel `tasks[]` batch is main-agent composition, not persona-to-persona calls); nested delegation is bounded by the depth rules in [Depth Limit and Nested Orchestration](../../apps/docs/content/en/user-guide/features/delegation.md#depth-limit-and-nested-orchestration).
3. A persona may load skills — skills are the *how* inside its workflow.
4. A persona body lives in its owning skill's `references/` directory and is registered by exact key (see [Adding a new persona](#adding-a-new-persona)); it is not a config personality preset. For what makes *SOUL.md* content good or bad, the guidance in [Good SOUL.md content](../../apps/docs/content/en/user-guide/features/personality.md#good-soulmd-content) applies to the other mechanism, not this one.

## Hermes interop

This section replaces the source document's host-specific interop section:
in Hermes a persona is consumed through exactly one path, and no other
discovery or messaging surface is claimed for it.

- **Loading is fail-closed and exact-key.** `get_persona` in
  `agent/agent_skills_quality.py` accepts only a key of the `PERSONAS` dict
  (no free-path input, so traversal-shaped names are simply unknown keys).
  Resolution tries the repository root derived from the module's own
  location, then the profile-home fallback; an unknown name raises, and a
  known name with no file in either root raises naming both paths tried.
  Nothing upstream silently falls back to a different persona.
- **Injection is additive, not a replacement system prompt.** The delegating
  runtime prepends the loaded body, labelled `PERSONA: <name>`, to that
  child's context; the child's system prompt and its depth-derived role stay
  generic. Other children in the same batch are unaffected.
- **Reporting stays parent-bound.** A persona child returns its result to the
  calling agent like any delegated task; there is no persona-to-persona
  messaging channel in this mechanism, and none is needed for the endorsed
  fan-out-plus-merge shape above.

## Adding a new persona

Adding a persona — a checker role — to this pack is a registration task,
not a config edit:

1. Write the body as `references/persona-<role>.md` inside the skill that owns the role, keeping the adaptation header the other persona files carry (adaptation line plus Hermes tool mapping at the top). The [security-auditor persona](../../skills/agent-skills/security-and-hardening/references/persona-security-auditor.md) is a working example of the shape.
2. Define the single role, its scope, its output format, and its rules; keep orchestration patterns out of the file — a new pattern belongs in [orchestration-patterns.md](../../skills/agent-skills/using-agent-skills/references/orchestration-patterns.md), referenced from the owning skill.
3. Register the exact key → repo-relative path in the `PERSONAS` dict in `agent/agent_skills_quality.py`. Callers then pass that key as `delegate_task`'s per-task `persona`; unknown keys fail closed before any child spawns.
4. Do not add the persona through the SOUL-personality config instead: [Custom personalities in config](../../apps/docs/content/en/user-guide/features/personality.md#custom-personalities-in-config) creates session voice presets selected with `/personality`, which never load into a delegated child as a checker role. The two registries answer different questions and are not interchangeable.
