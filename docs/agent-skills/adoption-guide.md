# Adoption Guide: New Projects vs. Established Codebases

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

How to roll out the agent-skills pack depends heavily on where your codebase
is in its life. A greenfield project can adopt the full lifecycle from commit
one. A codebase with years of history needs an incremental path that respects
what already exists, its conventions, its undocumented decisions, and its
lack of test coverage in places you would rather not touch blind.

This guide covers both paths for **using the pack inside Hermes**. For
installation mechanics see [Getting Started](getting-started.md). For what
each skill does, see the [registry](../../skills/agent-skills/REGISTRY.md),
which lists all 26 source skills with their Hermes locations.

---

## Which path are you on?

| Signal | Greenfield | Brownfield |
|--------|-----------|------------|
| Age of codebase | Days to weeks | Months to years |
| Test coverage | You control it from day one | Uneven; some areas untested |
| Conventions | Defined as you go | Established, often undocumented |
| Team habits | Forming | Entrenched (for better or worse) |
| Risk of a bad agent change | Low blast radius | Can break things nobody remembers how to fix |
| Adoption strategy | **Full lifecycle, immediately** | **Incremental, verification-first** |

If you are somewhere in between (a young project that already shipped to
production), start with the brownfield path and accelerate: it converges on
the same end state.

---

## Path A | Greenfield: full lifecycle from day one

A new project is the best case: there is no legacy behavior to preserve, so
the skills' quality gates cost almost nothing and compound from the first
commit.

### Day 0 | Install and wire up

1. Make sure the pack is present in this tree (`skills/agent-skills/`, 25
   directories plus the merged `test-driven-development` skill — the
   [registry](../../skills/agent-skills/REGISTRY.md) is the index) and that a
   plain Hermes chat works; see
   [Getting Started](getting-started.md#quick-start) for the load-by-name
   and slash-command mechanics.
2. Let routing happen in one place only. Either load the
   `using-agent-skills` meta-skill so the agent routes work to the right
   skill itself, or invoke skills directly by name/slash command and skip
   preloading the meta-skill as always-on context. Running both routers at
   once makes two components compete over the same task.
3. Add a short project rules file (the repo-root agent instructions file is
   the Hermes example) recording your stack, commands, and boundaries —
   [context-engineering](../../skills/agent-skills/context-engineering/SKILL.md)
   describes what belongs in it.

### Day 0 | Define before you build

Run the lifecycle phases in order for the project's first real feature
(DEFINE → PLAN → BUILD → VERIFY → REVIEW → SHIP, per the phase map in
`agent/agent_skills_quality.py`):

```
/spec   →  SPEC.md            (spec-driven-development)
/plan   →  tasks/plan.md      (planning-and-task-breakdown)
/build  →  one slice at a time (incremental-implementation + test-driven-development)
/review →  before every merge  (code-review-and-quality)
/ship   →  when going live     (shipping-and-launch)
```

Approve the plan once, then still run each task test-driven and commit
individually — approving the plan is not a license to skip the per-slice
checks. Keep the spec and plan artifacts in version control while the work
is in flight; if the feature spans more than one session, those files are
also the handoff (see
[Spec and task artifacts](getting-started.md#spec-and-task-artifacts)).

### From the start, treat these as always-on

- **test-driven-development** — coverage debt is cheapest to avoid at zero.
- **git-workflow-and-versioning** — atomic commits and ~100-line changes are habits, not retrofits.
- **security-and-hardening** — auth, input validation, and secrets handling are structural; bolting them on later is a migration project.
- **documentation-and-adrs** — the first architectural decisions are exactly the ones nobody will remember the *why* of in two years. An ADR now prevents the brownfield archaeology described in Path B.

### Add as the project grows

| When | Load |
|------|------|
| First public API or module boundary | `api-and-interface-design` |
| First UI work | `frontend-ui-engineering` (+ `browser-testing-with-devtools`) |
| First CI pipeline | `ci-cd-and-automation` |
| First production deploy | `observability-and-instrumentation`, `shipping-and-launch` |
| Performance requirements appear | `performance-optimization` |

### Greenfield anti-patterns

- **Skipping `/spec` because "it's just a prototype."** Prototypes become products. The spec is the cheapest artifact you will ever write for this codebase.
- **Loading all 26 skills into every session.** It spends context and dilutes the skills that matter. Load by phase; let one router route.
- **Deferring observability until "there's something to observe."** Instrument as you build; retrofitting structured logging later is a Path B problem you chose to create.

---

## Path B | Brownfield: incremental, verification-first

In an established codebase the risk profile inverts: the danger is not
building the wrong thing, it is *changing* something whose behavior nobody
fully specified. The order therefore starts with skills that **read and
protect** the codebase, and only later moves to skills that **change** it.

### Phase 1 | Context and read-only skills

Goal: build an accurate picture of how this codebase works before any edit is made.

1. **`context-engineering` first.** Write the project rules file describing the real conventions — the ones in the code, not the ones in the wiki. Include build/test commands, directory meaning, and known landmines ("don't touch `legacy/billing`; it has no tests and three known workarounds").
2. **`code-review-and-quality` on incoming changes.** Reviewing is zero-risk and immediately valuable: the five-axis review and its severity labels (which separate what blocks a merge from what does not) work on any change regardless of codebase state.
3. **`debugging-and-error-recovery` for the bugs you were fixing anyway.** The reproduce → localize → fix → guard triage shines in unfamiliar code, and the guard step starts building the regression suite you do not have.
4. **`doubt-driven-development` as a safety net.** Legacy code is exactly the "unfamiliar code, high cost of being wrong" scenario this skill targets; adversarial fresh-context review catches confident claims about how the legacy system works before they become commits.

### Phase 2 | Tests before change

Goal: put a safety net under every area development is about to touch.

- **`test-driven-development`, applied selectively.** Do not aim for global coverage; aim for coverage *where change is planned*. For untested legacy behavior, write characterization tests that pin down what the code currently does, right or wrong, before any modification.
- **`code-simplification` on the worst hotspots.** Understand *why* code exists before removing it: behavior-preserving simplification plus characterization tests is the lowest-risk way to make legacy code changeable.
- **`git-workflow-and-versioning` everywhere.** Small atomic commits matter *more* in brownfield: when a change to old code breaks something subtle, a ~100-line commit is bisectable; a 2,000-line "modernization" commit is not.

### Phase 3 | New work runs the full lifecycle

Goal: two-speed adoption — legacy code stays under the Phase 1–2 regime;
**new features get the greenfield treatment**.

- New feature in the old codebase? `/spec → /plan → /build → /review`. Use the spec's boundaries section to declare which parts of the legacy surface the feature may touch — and which it must leave alone.
- **`api-and-interface-design` at the seams.** Wherever new code meets old, settle the boundary contract before writing either side. In a years-old codebase someone depends on every observable behavior, including the bugs.
- **`security-and-hardening` as an audit, then a gate.** Run it once across the existing attack surface (auth, input handling, dependencies), file what you find, then enforce it on new changes.

### Phase 4 | Pay down, deprecate, observe

- **`deprecation-and-migration`** is the brownfield skill par excellence: code-as-liability thinking and disciplined removal give you a way to shrink the legacy surface instead of only wrapping it.
- **`observability-and-instrumentation`** retrofitted where incidents actually hurt: start with structured logs and RED metrics on your worst sources of pain.
- **`performance-optimization`** when regressions matter; its measure-first rule prevents the classic legacy trap of optimizing code that was never the bottleneck.

### Brownfield anti-patterns

- **"Big bang" adoption.** Rolling the whole lifecycle out across a legacy codebase on day one yields specs describing code that already exists, plus refactors with no safety net. Sequence the phases instead.
- **Letting the agent refactor code that has no tests.** Without characterization tests pinning current behavior, there is no refactor. This is the single most expensive shortcut in brownfield adoption.
- **Skipping `context-engineering` because "the code is the documentation."** Left to itself, the agent infers your conventions from whichever file it reads first — possibly the worst one. Tell it the real ones.
- **Treating the legacy system's behavior as wrong by default.** The weird retry loop may be load-bearing. Understand, then change.
- **Ratcheting nothing.** Adoption should make quality monotonically better: each phase adds a gate that does not come back off. If a month in you cannot name what is now enforced that was not before, the rollout has stalled.

---

## The two paths converge

Both paths land in the same steady state: new work runs
`/spec → /plan → /build → /review → /ship`, TDD and git discipline stay
always-on, merges keep a review gate, and skills load by phase instead of
in bulk. Greenfield arrives there within days; brownfield takes roughly a
quarter — the gap is precisely the safety nets (context, characterization
tests, boundaries) the old codebase never had.

| | Greenfield | Brownfield |
|---|-----------|------------|
| First skill loaded | Direct load or `using-agent-skills`, then `/spec` | `context-engineering` |
| First value delivered | Spec'd, tested first feature | Zero-risk reviews and safer bug fixes |
| TDD posture | Universal from commit one | Selective: tests where change is planned |
| Refactoring rule | Rare (little to refactor) | Characterization tests first, always |
| Riskiest anti-pattern | Skipping the spec | Refactoring untested code |
| Time to full lifecycle | Day one | ~One quarter, two-speed in between |
