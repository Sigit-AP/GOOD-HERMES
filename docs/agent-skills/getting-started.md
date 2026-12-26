# Getting Started with Agent-Skills in Hermes

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

This guide covers the agent-skills pack inside Hermes. It is not the Hermes
installation guide: installing Hermes, choosing a provider, and running a
first chat are covered canonically by the
[Hermes Quickstart](../../apps/docs/content/en/getting-started/quickstart.mdx),
and this document links there instead of repeating setup steps. What stays
here is everything specific to the skills pack: how skills work, how to load
them, the recommended starting set, agents (personas), commands, references,
and spec/task artifacts.

## How Skills Work

Each skill is a Markdown file, `SKILL.md`, that describes a specific
engineering workflow. When a skill is activated, its full text enters the
agent's context and the agent follows the workflow — verification steps,
anti-patterns to avoid, and exit criteria included. Until activation, only
the skill's name and short description are visible for routing; the Hermes
[Skills section](../../apps/docs/content/en/getting-started/quickstart.mdx#skills)
of the Quickstart states the same loading bargain in one paragraph.

**Skills are not reference docs.** They are step-by-step processes the agent
follows, which is why this pack's skills each carry triggers
(`When to Use`), a process, verification criteria, rationalizations to
resist, and red flags — see [Skill Anatomy](skill-anatomy.md) for the full
structure. The loader presents the text; it does not execute the steps for
the agent, so following a skill is an instruction-following obligation that
an independent checker verifies from evidence.

## Quick Start

### 1. Get a working Hermes first

Install, choose a provider, and confirm a normal chat works, following the
[Hermes Quickstart](../../apps/docs/content/en/getting-started/quickstart.mdx#1-install-hermes-agent):
[the fastest path](../../apps/docs/content/en/getting-started/quickstart.mdx#the-fastest-path)
picks the row that matches your goal. Do not debug skill loading against a
Hermes that cannot complete a plain conversation.

### 2. Choose a skill

Browse the pack in this repository under `skills/agent-skills/` (25
directories) plus the merged `test-driven-development` skill; the
[registry](../../skills/agent-skills/REGISTRY.md) lists all 26 source skills
with their Hermes locations. Each `SKILL.md` tells you when to use it, the
process, and how completion is verified. In a running Hermes, the catalog
also surfaces through the skills commands summarized in the Quickstart's
[Skills section](../../apps/docs/content/en/getting-started/quickstart.mdx#skills).

### 3. Load the skill into the conversation

Every installed skill becomes a slash command (`/<skill-name>`) that loads
it, and the agent can also load one by name when the task matches. Invoke
the exact skill for the task — "follow the `spec-driven-development` skill
for this change" — rather than pasting skill text into a system prompt or
rules file. Skills activate one at a time for the current task; loading the
whole pack up front only spends context.

### 4. Let the host route; avoid a second router

If your Hermes prompt already routes skills for you (the installed Hermes
runtime appends its skills router to the system prompt and stages a route
note per turn), do not also pin the `using-agent-skills` meta-skill into an
always-on prompt. Two routers for the same task disagree silently. Load
`using-agent-skills` explicitly only when working prose-first, without the
runtime router, and then let it be the single discovery flowchart.

### 5. Existing projects need no migration

Keep working in your existing project root. Skills activate for matching
tasks; they do not require a new repository layout or a one-time conversion
of existing code. Do not copy this repository's root instruction files into
your project — they configure contributors to the Hermes repository itself.
Add only the skills (or confirm they are already installed) and whatever
project-specific instructions your agent normally reads.

## Recommended Setup

A real rollout has two shapes. The minimal start loads three skills for the
critical gaps:

1. **spec-driven-development** — define what to build before building it.
2. **test-driven-development** — prove it works while writing it.
3. **code-review-and-quality** — verify quality before merge.

For full lifecycle coverage, load skills by phase:

```text
Starting a project:  spec-driven-development → planning-and-task-breakdown
During development:  incremental-implementation + test-driven-development
Before merge:        code-review-and-quality + security-and-hardening
Before deploy:       shipping-and-launch
```

Load contextually after that: UI work calls `frontend-ui-engineering`,
debugging calls `debugging-and-error-recovery`, CI setup calls
`ci-cd-and-automation`. The registry records each skill's Hermes location
and entry points ([REGISTRY.md](../../skills/agent-skills/REGISTRY.md)).

## Skill Anatomy

Every skill in the pack follows the same skeleton: frontmatter (`name`,
`description`), then Overview, When to Use, core process, specific
techniques, common rationalizations, red flags, and verification. The
authoring contract behind that skeleton — including the Hermes loader
limits on supporting files and shared references — is specified in
[Skill Anatomy](skill-anatomy.md); the field-by-field format lives in
[Creating Skills](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format).
Read those two when writing a skill; skim this section when using one.

## Using Agents

In Hermes these are **personas**: named checker/reviewer roles whose bodies
live at `references/persona-<name>.md` inside the owning skill. Five are
registered (`agent/agent_skills_quality.py`, `PERSONAS`):

| Persona | Owning skill | Purpose |
|---------|--------------|---------|
| `code-reviewer` | code-review-and-quality | Five-axis code review |
| `test-engineer` | test-driven-development (merged canonical) | Test strategy and writing |
| `security-auditor` | security-and-hardening | Vulnerability detection |
| `web-performance-auditor` | performance-optimization | Web performance audit |
| `accessibility-auditor` | accessibility-engineering | Accessibility audit |

Use one by delegating with the `persona` parameter set to its name
(`tools/delegate_task_tool.py`): the runtime loads that persona's body into
the child's context before the child starts. Loading is fail-closed — an
unknown persona name is an error, never a silent fallback
(`get_persona` in `agent/agent_skills_quality.py`). The execution model is
maker/checker split: the agent that implements never verifies its own work,
personas may load skills, and personas do not invoke other personas (see
[REGISTRY.md §3](../../skills/agent-skills/REGISTRY.md)).

Do not confuse personas with Hermes personalities (`SOUL.md` presets),
which shape a whole session's voice: those are documented in
[Personality & SOUL.md](../../apps/docs/content/en/user-guide/features/personality.md)
and are a different mechanism from the per-task checker personas above.

## Using Commands

Hermes has no command-template directory to install. Instead, every
installed skill auto-registers a slash command from its slug
(`/spec-driven-development`), unless the slug collides with a core Hermes
command, in which case the skill stays loadable by name (`/skill <name>`).
Nine short aliases are registered on top of the long slugs
(`agent/skill_commands.py`, `_SHORT_SKILL_ALIASES`; eight added by B-PC-03,
`ship` added by B-PC-04):

| Command | Loads skill |
|---------|-------------|
| `/spec` | spec-driven-development |
| `/constraints` | constraint-driven-development |
| `/planning` | planning-and-task-breakdown |
| `/build` | incremental-implementation |
| `/test` | test-driven-development |
| `/code-simplify` | code-simplification |
| `/webperf` | performance-optimization |
| `/a11y` | accessibility-engineering |
| `/ship` | shipping-and-launch |

Deliberately not aliases: `/review` and `/plan` are core Hermes commands
with their own behavior and are left untouched. `/ship` **is** registered
as a short name (since B-PC-04) and loads `shipping-and-launch`; the
fan-out procedure itself — Phase A as one `delegate_task` call with three
`persona` tasks in parallel, Phase B merge, Phase C GO/NO-GO decision
template, and Rules 1–5 — lives in that skill's body
(`skills/agent-skills/shipping-and-launch/SKILL.md`), restored by B-PC-04
after the B-PC-00 probe found it absent (verdict then: TIDAK-SETARA). The
alias only loads the skill; whether a live model issues the single-call
fan-out exactly as written remains unverified runtime behavior. Aliases
are added only when the canonical skill is present, the short key is
unclaimed (first-wins), and the short name is collision-free against
core/retired commands; the alias entry is a `dict(...)` copy of the
canonical entry with `alias_of` set only on the copy, so the canonical
command is never mutated or tagged. Natural task
text also routes to phase skills through the runtime router (see
[REGISTRY.md §4](../../skills/agent-skills/REGISTRY.md)), so a plain
request often needs no slash command at all.

## Using References

Eight shared checklists have one canonical owner each in Hermes (recorded
in [REGISTRY.md §2](../../skills/agent-skills/REGISTRY.md)):

| Reference | Canonical owner | Use with |
|-----------|-----------------|----------|
| `definition-of-done.md` | using-agent-skills (+ engine in `agent/agent_skills_quality.py`) | All skills / every change |
| `orchestration-patterns.md` | using-agent-skills | doubt-driven-development |
| `testing-patterns.md` | test-driven-development (merged canonical) | test-driven-development |
| `security-checklist.md` | security-and-hardening | security-and-hardening |
| `performance-checklist.md` | performance-optimization | performance-optimization |
| `accessibility-checklist.md` | accessibility-engineering | accessibility-engineering |
| `observability-checklist.md` | observability-and-instrumentation | observability-and-instrumentation |
| `agent-first-clis.md` | api-and-interface-design | api-and-interface-design |

Load resolution is local: `skill_view` serves a `references/` file only
inside the named skill's own directory, and a bare reference filename never
falls back to the owner skill. Since DP-A3 the checklist bodies are also
copied into each referencing skill's own `references/` directory, so cite
the copy inside the skill you activated, or read the canonical file by its
explicit repository path in a checkout. Load a reference when you need
detailed patterns beyond what the skill body covers; see
[Shared References](skill-anatomy.md#shared-references) for why copies
exist.

## Spec and task artifacts

Spec/plan work produces working artifacts (`SPEC.md`, `tasks/plan.md`,
`tasks/todo.md`). Treat them as **living documents** while work is in
progress:

- Keep them in version control during development so human and agent share
  one source of truth.
- Update them when scope or decisions change.
- If your repository does not want these files long-term, delete them
  before merge or add the folder to `.gitignore`; the workflow does not
  require them to be permanent.

### Working across sessions

The artifacts are the handoff between sessions. Small tasks run the whole
lifecycle in one session; for anything non-trivial, a fresh session per
phase (spec → plan → build → review) keeps context focused, and approved
files — not conversation memory — carry the work forward:

- the spec: `SPEC.md`, or wherever your spec actually lives;
- `tasks/plan.md` and `tasks/todo.md`, or the external tracker the plan
  identifies.

**Before switching**, make sure those files record the decisions that still
apply, the approved scope, open questions, the next task, and the current
verification state (which tests ran, against what baseline).

**In the new session**, read the actual files and check `git status` before
doing anything. Do not assume approvals you cannot see in the artifacts.
Treat a recorded "tests pass" as a claim about a specific baseline: re-run
the checks it covers if the code has moved since, if it does not say what
was run against what, or if you are about to touch the covered area. If the
baseline still holds, take it and move on — the point is a check
proportional to what changed, not a full suite at every handoff.

This practice needs no command wrapper; plain requests work:

> Read SPEC.md, then break it into small verifiable tasks with acceptance
> criteria and dependency order. Save them to tasks/plan.md and
> tasks/todo.md. No product code yet — show me the plan first.

> Read SPEC.md, tasks/plan.md and tasks/todo.md, then check where things
> actually stand — `git status`, plus re-running whatever checks the
> recorded verification state no longer covers. Tell me the next unchecked
> task and anything still open, then stop: I'll confirm the scope before
> you start it. If the plan looks incomplete, say what's missing rather
> than rewriting it.

A harness may restart a session at a task boundary — after the current task
reaches a recorded verification state — and resume from the artifacts.
Restart only at such a recorded boundary, re-read the durable files and
repository state before selecting the next task, and never let a restart
bypass an approval gate: a process exit is not evidence that a task passed.

## Tips

1. **Start with spec-driven-development** for any non-trivial work.
2. **Always load test-driven-development** when writing code.
3. **Don't skip verification steps** — they are the point of the skill, and
   their evidence is what an independent checker re-runs.
4. **Load skills selectively** — more context is not always better; the
   right skill is the one whose `When to Use` matches this task.
5. **Use personas for review** — delegate verification to a checker persona
   instead of self-certifying the change.
