<!--
  This document is for developers evaluating the pack. It is NOT a skill and
  is not meant to be loaded into an agent's context. It lives in docs/ so it
  stays out of the agent's working set.
-->

# How agent-skills compares

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

People often ask how **agent-skills** relates to the two other "skills for
coding agents" collections they hear about most: **Superpowers** and
**Matt Pocock's skills**. All three are good, share a lot of DNA, and are
worth learning from. What follows is a straightforward map of their
differing *shapes*, to help you choose what fits your way of working — or
borrow across all three. Descriptions of the other two are a snapshot from the
source document — check the [sources](#sources) for their current state.

> **In short** — they optimize for different moments. **agent-skills**
> organizes the *whole product lifecycle* (Define, Plan, Build, Verify,
> Review, Ship) with review personas, anti-rationalization guards, and an
> in-repo verification surface. **Superpowers** leans into *autonomous,
> reasoning-heavy* runs with subagents, a strict pipeline, and worktree
> isolation. **Matt Pocock's skills** are a *sharp, opinionated toolkit*
> distilled from one expert's daily workflow, with a signature "grill me"
> interrogation loop. None is "best" in the abstract; it depends on the
> work in front of you.

---

## At a glance

| | **agent-skills** | **Superpowers** | **Matt Pocock's skills** |
|---|---|---|---|
| **Core idea** | Encode the full senior-engineering lifecycle as skills | A complete development *methodology* built on composable skills | One expert's daily workflow, open-sourced and evolving |
| **Organizing principle** | SDLC **phases** (Define to Ship) behind a meta-skill router | A single disciplined loop: brainstorm, plan, execute, review | A curated toolbox of focused, composable commands |
| **Catalog size** | 26 skills spanning the whole lifecycle | ~14 skills, deep on the inner build loop | ~30 skills, grouped by maturity |
| **Lifecycle coverage** | Broad: idea refinement, API and UI design, security, performance, CI/CD, observability, deprecation, ADRs, launch | Deep but narrow: TDD, debugging, planning, review, skill authoring | Define and Build heavy: grilling, PRDs, issues, TDD, architecture, bug triage |
| **Entry points** | Slash commands mapped to phases, plus specialist short names (`/spec` `/plan` `/build` `/test` `/review` `/ship`, `/webperf`, `/a11y`) | Skill-chained pipeline (brainstorming, writing-plans, subagent-driven development) | Slash commands (`/grill-me`, `/tdd`, `/to-prd`, `/diagnosing-bugs`) |
| **Distinctive mechanisms** | Anti-rationalization tables and Red Flags in every skill; parallel review **personas** behind `/ship`; shared reference checklists | Subagent-driven development with a task reviewer and a fix loop; git-worktree isolation; skills written test-first | The **grilling** primitive (one question at a time, design-tree walking); seam-based TDD; explicit user-invoked vs model-invoked split |
| **Quality measurement** | Structural, routing, and behavioral checks in-repo (authoring tests, surface guard, targeted tests) | Pressure-testing methodology is core to its philosophy | None shipped in-repo |
| **Best for** | Driving a feature through every phase with a human checkpoint at each | Long, autonomous, reasoning-heavy or exploratory work | A pragmatic, battle-tested daily loop, strongest at requirements and TDD |

---

## The three projects, in their own terms

### Superpowers

A full software-development *methodology* built on composable skills. It
bets on **autonomy and upfront reasoning**: a deliberately linear pipeline
runs from Socratic brainstorming (which writes a spec and permits exactly
one handoff) through detailed plans, then subagent-driven execution where a
fresh subagent implements each task and a task reviewer signs off on spec
compliance and code quality before it closes. Git worktrees keep parallel
work isolated, and its skill-authoring discipline applies TDD to
documentation itself: no skill ships without a failing test first.

The strengths are real — hand off a sizable chunk and come back to a
reviewed result, with strong guardrails against an agent rationalizing its
way past the process. The flip side is discipline's usual cost: coverage is
narrow (an inner-loop build methodology, not a security-to-launch
lifecycle), the single pipeline can feel heavy on small changes, and the
loudest community request — multi-agent team execution — is not yet in the
box.

**Repo:** <https://github.com/obra/superpowers>

### Matt Pocock's skills

These are the skills one practitioner actually uses daily, grown into a
broad, opinionated toolbox organized in public — complete with visible
in-progress and deprecated areas that model the discipline the skills
preach. The center of gravity is not TDD, it is **grilling**: a reusable
interrogation loop that asks one question at a time, walks each branch of
the design tree resolving dependencies in order, offers a recommended
answer per question, prefers reading the codebase over asking, and refuses
to proceed until the shared understanding is confirmed. Its TDD skill is
distinctive and deliberately heterodox (refactoring belongs to code review,
not the TDD loop), and a deliberate split between user-invoked and
model-invoked skills treats agent context as a scarce budget.

The strengths are authenticity and sharpness: this is how one very good
engineer ships, not a committee's framework, and the
requirements-grilling loop is genuinely excellent. The trade-offs: it is
built around one host's CLI workflow first (other environments surface
rough edges), there are no in-repo evals to catch regressions, lifecycle
coverage past Build is thin, and some skills couple to a personal setup
wizard and tracker conventions.

**Repo:** <https://github.com/mattpocock/skills>

### agent-skills (this pack, in Hermes)

Inside Hermes the pack keeps the source project's shape: the entire product
lifecycle as skills, a meta-skill (`using-agent-skills`) that routes a task
to the right one, and a canonical phase order (DEFINE → SHIP) recorded in
`agent/agent_skills_quality.py`. Every skill carries a **Common
Rationalizations** table and **Red Flags**; slash entries map to lifecycle
phases, with nine short aliases registered on top of the long skill slugs
(see [Using Commands](getting-started.md#using-commands)); `/ship` fans out
three checker **personas** (`code-reviewer`, `security-auditor`,
`test-engineer`) in parallel through `delegate_task` and merges them into
a go/no-go decision (see [Agent Personas](agents.md)). Shared checklists
live in eight canonical `references/` owners with per-skill copies for
citing skills (see [Shared References](skill-anatomy.md#shared-references)),
and the catalog is indexed by the
[registry](../../skills/agent-skills/REGISTRY.md) — 26 of 26 source skills,
including the merged `test-driven-development`.

The current point of difference is verification tied to the tree: the
authoring-standards tests check every bundled skill's shape mechanically,
the surface guard keeps references, docs, and the skill-gap form in sync
with the registry, and targeted tests cover the alias, persona, and menu
surfaces. The honest trade-off in the other direction: this pack has less
of a single opinionated "run the whole thing hands-off" mode than
Superpowers, and none of the three has yet solved durable cross-session
memory well.

---

## A real head-to-head: Superpowers vs. agent-skills

Om Mishra ran a controlled experiment — same model, same repo, same prompt,
changing only the skill framework — and wrote it up:

**["Superpowers vs Agent-Skills: Faster Shipping, Safer Reasoning"](https://www.linkedin.com/pulse/superpowers-vs-agent-skills-faster-shipping-safer-reasoning-om-mishra-dzakf/)** by Om Mishra

In brief:

- **agent-skills** moved to code faster and ran **more validation passes** (including the full test suite); the broader validation caught a compatibility issue *outside* the immediate feature that the feature-specific tests missed.
- **Superpowers** invested more **upfront architectural reasoning**, which the author still prefers as a daily driver for evolving production systems and exploratory work with no established pattern to follow.
- Token efficiency was effectively identical; both replanned once.

It is one developer's single-task experiment, not a benchmark — but it is a
concrete illustration of the core trade-off: **broad disciplined validation
versus heavy upfront reasoning**. Pick the tool to the task.

---

## How to decide what to use

Shape alone does not settle the choice; use these weights next.

### Start with the shape of your work

- **A whole feature, front to back?** agent-skills — the sole option here that follows a change all the way from spec to launch, checkpointing at each phase so review and pre-flight never quietly fall away.
- **A big, ambiguous chunk you want to hand off and walk away from?** Superpowers — its pipeline is designed for long unattended runs that return work already reviewed against the spec.
- **A tight daily loop where requirements come first?** Matt Pocock's skills — its grilling loop remains the keenest requirements-sharpening tool on offer, in a toolkit that otherwise stays out of your way.

### Then weight what you actually care about

- **Breadth of coverage** (security, performance, CI/CD, observability, launch): agent-skills, by a wide margin; the other two concentrate on the inner loop.
- **Autonomy over a long run**: Superpowers, by design.
- **Low ceremony on small changes**: Pocock's toolkit is lightest; agent-skills offers a middle gear (a small change can go straight to testing and review); Superpowers is the most process-heavy.
- **Confidence that the skills themselves work**: agent-skills is the only one with catalog-wide checks in the repo, so a description or routing regression fails a test rather than surfacing as a mysterious "why didn't the skill fire" later.
- **Requirements interrogation**: for sustained questioning, Pocock's grilling remains the benchmark; `interview-me` in agent-skills pursues a similar spirit.
- **Platform spread**: agent-skills (as shipped here, inside Hermes) and Superpowers both run in many environments; Pocock's toolkit is happiest on its home host.
- **A human gate at each step vs. a hands-off run**: agent-skills pauses at gates by default, while Superpowers deliberately reduces mid-run interruptions.

### Concrete scenarios

- *"Ship a new endpoint with auth, tests, and a security pass before merge."* agent-skills — `/spec` through `/ship`, closing with the review-persona fan-out.
- *"Refactor a gnarly subsystem overnight and review it in the morning."* Superpowers — give it the plan and let its subagent execution plus task review run.
- *"I have a vague idea and keep letting the agent guess the requirements."* Start with a grilling loop (Pocock's, or agent-skills' `interview-me`) to pin intent before any code.
- *"Fix one clear bug, test-first."* Any of the three — choose whichever is already installed.
- *"Standardize how a team uses agents across a repo."* agent-skills — shared phase names, personas, and checklists give everyone one vocabulary, and its checks keep custom skills honest.
- *"Roll my own skills and know they trigger correctly."* agent-skills for the measurement surface; borrow Superpowers' pressure-test discipline for the high-stakes ones.

### Solo vs. team

For a solo developer, taste and momentum win: pick the defaults that match
how you already work, and the lowest-ceremony option is often the
most-used one. For a team, the calculus shifts toward shared structure and
guardrails you can enforce: named phases, review personas, checklists, and
checks that fail in CI are what keep five people (and their agents)
converging on the same standard rather than five private workflows.
agent-skills is designed for exactly that team setting — while still
leaving room to adopt Superpowers' review discipline or Pocock's grilling
loop inside it.

### The shared frontier (true of all three)

None of the three handles **durable cross-session memory** convincingly
yet — lessons from one session seldom survive intact into the next. Each
project is experimenting around that gap — learnings files, handoff
artifacts, tracker-backed planning maps — without a settled answer. If
cross-session continuity is your bottleneck, that remains at the edge of
what any of them ships today; plan to stitch part of it yourself.

---

## Combining them

Exclusive choice is not required — but mixing needs care. These are
Markdown skills, not runtimes, so cherry-picking *individual* skills works
well: pull in a grilling loop, an isolation pattern, or a specific
checklist alongside your main setup.

Running two at once as the **active router** is the combination that
fails. Stacked meta-skills fight over command names, compete on
routing logic, and pull in different TDD philosophies, so behavior gets
unpredictable. Designate a single framework as the primary router, then
borrow individual pieces from the others as needed.

---

## Sources

- Om Mishra's head-to-head write-up: <https://www.linkedin.com/pulse/superpowers-vs-agent-skills-faster-shipping-safer-reasoning-om-mishra-dzakf/>
- Superpowers repository: <https://github.com/obra/superpowers>
- Matt Pocock's skills repository: <https://github.com/mattpocock/skills>

*Something here reads unfair to another project? Open an issue or PR —
fairness over flattery.*
