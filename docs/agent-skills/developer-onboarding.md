# Developer Onboarding for the Skills Pack in Hermes

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

This guide is for people working **on** the agent-skills pack in this
repository: editing skills, fixing these docs, improving verification. To
*use* the pack in your own project, see [Getting Started](getting-started.md)
instead.

It is the pack-specific layer on top of the Hermes contribution rules, not a
replacement for them. The canonical Hermes rules live in
[Contributing](../../apps/docs/content/en/developer-guide/contributing.md):
where a topic is already covered there, this document links instead of
restating it. What stays here is the mental model of the pack, its
verification loop, and the contribution paths that only exist because there
is a pack inside a larger Hermes tree.

---

## 1. The mental model

The pack has five composable layers. Most contribution mistakes come from
putting a thing in the wrong layer (reference material inside a skill body,
a persona that tries to route to other personas, content duplicated across
skills instead of referenced).

| Layer | Location in this tree | Job | In one word |
|-------|----------------------|-----|-------------|
| **Skills** | `skills/agent-skills/<name>/SKILL.md` (plus the merged `test-driven-development` — see the [registry](../../skills/agent-skills/REGISTRY.md)) | Step-by-step workflows with verification criteria | *How* |
| **Personas** | `references/persona-<name>.md` inside the owning skill, registered in the `PERSONAS` dict (`agent/agent_skills_quality.py`) | Checker roles with one perspective and output format | *Who* |
| **Commands** | Auto-generated slash entries from the skill scan (`agent/skill_commands.py`), plus the short-alias map — there are no per-command declaration files to edit | User-facing entry points; the lifecycle surface | *When* |
| **References** | 8 canonical owner files (`skills/agent-skills/REGISTRY.md` §2), plus per-skill copies for citing skills | Checklists skills pull in on demand | *What to check* |
| **Verification** | Authoring-standards tests, the agent-skills surface guard, and the targeted tests under `tests/` | Proof that skills are well-formed, references resolve, and behavior stays put | *Does it hold* |

Two structural rules worth internalizing early:

- **The user (or the main agent) is the orchestrator.** Personas never invoke other personas; the only endorsed multi-persona pattern is a parallel fan-out merged by the main agent — see [Agent Personas](agents.md) for the decision matrix and the invalid-orchestration example.
- **Don't duplicate, reference.** Skills link to other skills and to the canonical `references/` owners instead of restating content, and docs under `docs/agent-skills/` link to their Hermes counterparts the same way (the headers of [Skill Anatomy](skill-anatomy.md) spell out the counterpart map). One mechanical consequence: a `references/<file>` citation only resolves inside its own skill directory, because there is no cross-skill fallback for a bare file name — see [Shared References](skill-anatomy.md#shared-references).

One scope caveat that trips people up: the repo-root agent-instructions
file configures agents working on *this* repository. It is not a reusable
pack asset; the reusable assets are the skills, personas, and references
above.

## 2. Local setup

The Hermes toolchain itself (PM-pinned interpreter, activation, developer
commands) is canonical in
[Development Setup](../../apps/docs/content/en/developer-guide/contributing.md#development-setup)
and its [Prerequisites](../../apps/docs/content/en/developer-guide/contributing.md#prerequisites)
subsection — follow those steps verbatim; this document does not restate
them. The pack-specific delta is small:

- There is no separate pack install step: the skills already live in this
  tree under `skills/agent-skills/`. If a skill does not load, check the
  [registry](../../skills/agent-skills/REGISTRY.md) entry first, then the
  loading mechanics in [Getting Started](getting-started.md#how-skills-work).
- To try a pack change live, run Hermes from this checkout and load the
  touched skill by name or slash command; persona changes additionally need
  a delegated child carrying the `persona` parameter (see
  [When to use each](agents.md#when-to-use-each)).
- Run tests through the canonical runner described in
  [Run tests](../../apps/docs/content/en/developer-guide/contributing.md#run-tests);
  direct `python -m pytest` is for debugging outside the wrapper.

## 3. The verification loop

The pack eats its own cooking: verification is non-negotiable for skills,
and it is non-negotiable for contributions, too. The Hermes equivalents of
the source document's three tiers are:

```text
Tier 1, structural (mechanical, fast):
  - tests/skills/test_authoring_standards.py — frontmatter shape, section
    order, description budget, and the other mechanically checkable
    authoring rules over every skills/**/SKILL.md
  - scripts/ci/check_agent_skills_surface.py — references resolve 19/19
    with per-skill copies hash-identical to their canonical owners; the
    docs surface (this folder) and the skill-gap form stay in sync

Tier 2, routing (does the right skill fire):
  - short descriptions within the 60-character hardline (REGISTRY.md §1
    closes with the full frontmatter contract)
  - route_intent keyword routing in agent/agent_skills_quality.py — a
    description edit is a routing edit; expect first-match effects

Tier 3, behavioral (touched surface only):
  - targeted tests under tests/ for the area you changed (skill-command
    scan/aliases, persona loader, delegation schema, surface guard)
  - a live Hermes run exercising the changed skill or persona path
```

Run the relevant subset before every PR using the canonical test runner
(see [Run tests](../../apps/docs/content/en/developer-guide/contributing.md#run-tests)).
A pull request trapped by the framework is one whose Tier 1 or Tier 2 is
red; fix the skill (usually its description), not the check. The
authoring contract itself is spelled out in
[Skill Anatomy](skill-anatomy.md); this section is only about *when* to run
what.

## 4. Contribution paths

The general Hermes paths (plugin vs. core tool vs. skill vs. provider) are
canonical in
[Common contribution paths](../../apps/docs/content/en/developer-guide/contributing.md#common-contribution-paths).
Inside the pack there are three recurring shapes:

### Path 1: Fixing or improving an existing skill (most common, best first PR)

1. Keep changes focused and minimal; preserve the skill's structure and tone.
2. If you changed the frontmatter `description`, expect routing effects: descriptions are capped and scored by first-match keywords, so re-check Tier 2 above after any wording change.
3. If you touched a `references/` citation, confirm the copy in the citing skill still resolves and still matches its canonical owner (Tier 1 surface guard).

### Path 2: Proposing a new skill (higher bar, justify the gap)

Most of the lifecycle is already covered by the catalog, so a new skill
must prove its gap is real. Before writing anything: search the
[registry](../../skills/agent-skills/REGISTRY.md) (all 26 source skills),
check for a name collision with existing Hermes skills (the
`test-driven-development` entry is the merged precedent — one canonical
skill plus a pointer, not two same-name skills), and confirm the idea fits
[Skill Anatomy](skill-anatomy.md). Where an idea overlaps a skill that
already exists, sharpening that skill is preferable to adding a directory.

A new skill ships as a set, not a single file: the
`skills/agent-skills/<kebab-case-name>/SKILL.md`, a registry row in
`REGISTRY.md` §1, and reference material under the skill's own
`references/` when the body needs it (a shared checklist a second skill
must cite gets exactly one canonical owner in `REGISTRY.md` §2 plus
per-skill copies). The frontmatter rules and section anatomy live in
[Skill Anatomy](skill-anatomy.md) and the hardline summary in
`REGISTRY.md`; take them from there rather than restating them here, so the
two cannot drift.

### Path 3: Docs, references, harness

- This folder (`docs/agent-skills/`) holds pack-level docs; product-facing
  Hermes docs stay in `apps/docs/content/en/` and are canonical for their
  topics — link to them (as [Agent Personas](agents.md) does for
  personality) instead of copying their content into a second home.
- Changes to `scripts/ci/check_agent_skills_surface.py` are guard changes:
  keep its three subchecks (references, docs, skill-gap) in sync with the
  registry and the variant table in
  [adoption-decisions.md](adoption-decisions.md), and run the negative
  control (mutate a copy in a scratch tree, watch the guard go red) before
  trusting a green.
- Anything touching skill-command registration, alias handling, or menu
  collection has non-obvious second surfaces (gateway menus cap and filter
  alias copies); run the targeted tests for those areas, not only the
  authoring suite.

## 5. Pre-PR checklist

The general submission steps (tests, manual exercise, focused PR,
cross-platform impact) are canonical in
[Before Submitting](../../apps/docs/content/en/developer-guide/contributing.md#before-submitting).
Pack-specific items on top of those:

- [ ] Tier 1 green: authoring-standards tests for every touched `SKILL.md`; surface guard green if you touched `references/`, this docs folder, or the skill-gap form
- [ ] Routing considered: any `description` change re-checked against the 60-character hardline and first-match keyword effects
- [ ] New skill → registry row added (§1), canonical reference owner recorded (§2) when applicable, and name collisions with existing Hermes skills resolved by merge-or-rename, never by duplicate directories
- [ ] New persona → body under the owning skill's `references/` **and** an exact-key entry in the `PERSONAS` dict; no config-preset shortcut
- [ ] No duplicated content; cross-references (sibling docs, canonical references) used instead
- [ ] Change is small and focused — the pack's own change-sizing guidance applies to contributions here too

## 6. Suggested reading order

1. [Getting Started](getting-started.md): how skills load and route in Hermes (10 min)
2. `skills/agent-skills/using-agent-skills/SKILL.md`: the meta-router, from the agent's side
3. One well-established skill end to end (e.g. `test-driven-development`): internalize the anatomy by example
4. [Skill Anatomy](skill-anatomy.md): the format spec, now with context
5. [Agent Personas](agents.md) and [Adoption Guide](adoption-guide.md): who composes whom, and how the pack rolls out
6. [Contributing](../../apps/docs/content/en/developer-guide/contributing.md): the Hermes-wide rules this tour sits on top of
