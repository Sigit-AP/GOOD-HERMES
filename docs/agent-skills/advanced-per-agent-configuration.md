# Advanced per-agent configuration in Hermes

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

Skills in this tree are intentionally portable. Every `SKILL.md` keeps its
frontmatter limited to shared fields, so the same file loads the same way
for any spec-conformant reader. Hermes also offers stronger runtime
controls — model routing for delegated work, turn limits, tool-surface
scoping, persona selection — but they are runtime configuration, not skill
content. This document states the boundary in Hermes terms: which vendor field
belongs where, and how to apply a control as an opt-in without breaking
portability. It replaces the source document's per-host sections; the
controls below are the ones this tree actually documents.

## Principles

1. **Keep `SKILL.md` portable.** The shared top level carries identification and routing fields only (the canonical field list is
   [SKILL.md Format](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format);
   the pack's hardline summary is the closing paragraph of
   [REGISTRY.md §1](../../skills/agent-skills/REGISTRY.md)). Vendor or
   client-specific properties do not belong at the top level.
2. **Unknown top-level fields are not guaranteed to be ignored.** Lax readers drop what they do not know; strict validators may flag or reject unrecognized keys. A vendor field at the top level is therefore a portability risk even when it "works here today".
3. **Opt-in, not global.** Runtime controls are something a user adds for their own agent and workflow (profile or delegation configuration), not a default baked into every skill in the repository.
4. **Prefer generation over hand-editing.** Where configuration is repetitive and mechanical, generate it from a single source of truth instead of maintaining copies by hand. See [Automating with scripts](#automating-with-scripts).

## Where vendor fields belong

| Field type | Example | Correct home in Hermes |
|---|---|---|
| Shared spec fields | `name`, `description`, `license`, `compatibility` | Top-level frontmatter in `SKILL.md` |
| Pack metadata | tags, category, related skills | Under `metadata.hermes.*` in `SKILL.md` (the pack's namespaced vendor metadata) |
| Runtime orchestration | model routing, turn limits, tool-surface scoping, persona choice | Delegation/profile configuration and call-time parameters — never `SKILL.md` frontmatter |

The middle row is the one legitimate home for a vendor-namespaced field:
`metadata.hermes.tags`, `metadata.hermes.category`, and
`metadata.hermes.related_skills` ride along inside the portable file
because they describe the skill, not how a runtime must execute it. The
moment a value starts steering execution (which model, how many turns,
which tools, which persona), it leaves the frontmatter per the third row.

## Hermes

### Model routing and turn limits live in delegation configuration

Delegated work is steered from configuration, not from the skill being
delegated to: [Model Override](../../apps/docs/content/en/user-guide/features/delegation.md#model-override)
documents per-child model choice in `config.yaml`, and
[Configuration](../../apps/docs/content/en/user-guide/features/delegation.md#configuration)
covers the delegation block (backend, concurrency, iteration ceilings)
where limits belong. A skill that needs a stronger model for a subtask
expresses that at the `delegate_task` call site, under the caller's
configured delegation policy — it does not stamp a model name into
frontmatter for every future reader to inherit.

### Tool-surface scoping is a session/profile property

Do not promise a frontmatter allowlist as enforcement here. The portable
`SKILL.md` documents a workflow; what tools a session or a delegated child
actually holds is governed by the profile's toolsets and the delegation
configuration above. If a workflow needs least-privilege execution, scope
the *invocation* (toolsets for the session, or a child spawned under a
narrower configuration) rather than annotating the skill file with a
restriction no loader in this tree enforces from frontmatter. The
[routing context](../../apps/docs/content/en/user-guide/features/delegation.md#inherited-tool-access)
for what a child inherits is documented with delegation.

### Persona and isolation are call-time choices

Two controls the source document describes as frontmatter-adjacent fields
have call-time forms in Hermes:

- **Persona** is a per-task `delegate_task` parameter: the runtime loads
  the registered persona body into that child's context and rejects
  unknown keys before spawning (see [Direct persona invocation](agents.md#direct-persona-invocation)).
  There is no persona field to set in `SKILL.md`.
- **Context isolation** comes from delegation itself: a child runs in its
  own context and reports back, which is the isolation property the
  frontmatter-style fork controls aim at. Depth limits on nested
  delegation are documented under
  [Depth Limit and Nested Orchestration](../../apps/docs/content/en/user-guide/features/delegation.md#depth-limit-and-nested-orchestration);
  a skill file cannot widen them.

### Command names are generated, not declared

User-facing entry points are produced by scanning installed skills
(`/<skill-name>` slugs, plus the short-alias map and its collision rules —
see [Using Commands](getting-started.md#using-commands) and
[Slash command (single skill behind it)](agents.md#slash-command-single-skill-behind-it)).
There is no command declaration file to edit per skill, and no frontmatter
field that renames a command; a name change is a directory/frontmatter
`name` change, which the authoring hardline ties to the directory name.

## Automating with scripts

Editing per-agent metadata skill by skill, by hand, is repetitive work
that drifts out of sync and invites mistakes. Keep a single source of truth
and generate the agent-specific output from it:

- A generator reads a per-skill configuration map (which model, tool surface, turn limit, and isolation each skill should use for a given runtime).
- For metadata-style fields, it writes them under `metadata` in each
  `SKILL.md`, keeping the file portable; for runtime controls it emits
  *configuration* (a delegation/profile block), leaving `SKILL.md`
  untouched — there is no adapter-file format in this tree to emit instead.
- Generation also lets the tooling validate **semantics, not just shape**:
  confirm a model name is a known model, a tool name is a real tool, and a
  turn limit is a positive integer. Shape-only checks let invalid values
  slip through and fail later, in someone else's session.

This tree's own mechanical sync example is the surface guard,
`scripts/ci/check_agent_skills_surface.py` — it checks that references,
docs, and the skill-gap form agree with the registry, which is the same
"generate/check from one source" discipline applied to drift detection
rather than file generation. It is cited as the pattern, not as a
per-agent configuration generator.

## Status

This is the single reference for where per-agent controls belong for the
pack in Hermes: shared fields in `SKILL.md`, descriptive vendor metadata
under `metadata.hermes.*`, and every execution-steering control in
delegation/profile configuration or at the call site. The script-based
automation described above is an approach for keeping those surfaces in
sync; no generator that emits per-agent configuration from skill files is
claimed as shipped in this tree, and none should be added against
undocumented surfaces — generate only against the configuration surfaces
linked above.
