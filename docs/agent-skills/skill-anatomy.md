# Skill Anatomy

Adapted for Hermes from addyosmani/agent-skills v0.6.19 (MIT).
Tool names mapped to Hermes: `terminal`, `read_file`, `patch`, `search_files`, `skill_view`, `delegate_task`, `web_extract`.

This document is the anatomy extension for skills in this repository. It does
not replace the Hermes skill-authoring guide: where a topic is already covered
there, this document links to that coverage instead of restating it. The
sections below keep the source document's nineteen-part structure so a reader
can map every obligation to either a linked counterpart section or to new
material written here.

The canonical counterpart for the covered topics is
[Creating Skills](../../apps/docs/content/en/developer-guide/creating-skills.md).
Its load-bearing coverage for this document is: skill-versus-tool choice,
[Skill Directory Structure](../../apps/docs/content/en/developer-guide/creating-skills.md#skill-directory-structure),
the full Hermes `SKILL.md` field list in
[SKILL.md Format](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format),
[Where Should the Skill Live?](../../apps/docs/content/en/developer-guide/creating-skills.md#where-should-the-skill-live),
and [Publishing Skills](../../apps/docs/content/en/developer-guide/creating-skills.md#publishing-skills).
Read those sections for the field-by-field format; this document adds the
anatomy obligations they do not cover. Neither document claims runtime
step-by-step enforcement: the loader presents skill text to the agent, and
the judgment sections below are authoring obligations, not a stepper.

## File Location

Covered by the counterpart's
[Skill Directory Structure](../../apps/docs/content/en/developer-guide/creating-skills.md#skill-directory-structure)
and [Where Should the Skill Live?](../../apps/docs/content/en/developer-guide/creating-skills.md#where-should-the-skill-live).
Hermes delta that matters for anatomy: the loader only exposes four
support subdirectories of a skill directory — `references/`, `templates/`,
`assets/`, and `scripts/` (`tools/skills_tool.py`, `_LINKED_FILE_SPECS`).
Within that contract `references/` and `scripts/` are scanned flat
(non-recursive), while `templates/` and `assets/` are recursive. A loose
supporting file at the skill root is therefore not a linked file: reference
material that must be reachable from the skill belongs in
`skills/<category>/<skill-name>/references/` (flat `*.md`), and runnable
helpers belong in `skills/<category>/<skill-name>/scripts/`. The vendored
agent-skills pack lives at `skills/agent-skills/<skill-name>/` (25
directories), with `test-driven-development` merged into the canonical
Hermes skill of that name; see the
[registry](../../skills/agent-skills/REGISTRY.md).

## SKILL.md Format

Covered, field by field, by the counterpart's
[SKILL.md Format](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format)
section, including Hermes-only fields (`version`, `author`, `platforms`,
`metadata.hermes.*`, `required_environment_variables`). Do not copy that
field list from here. Two Hermes rules bound the format and are stricter
than the source pack's upstream format:

- Bundled-skill frontmatter is mechanically checked by
  `tests/skills/test_authoring_standards.py`: `name`, `description`,
  `version`, `author`, `license`, and `platforms` are required, tags are
  required, `name` must equal the directory name, and `related_skills`
  entries must resolve to real skill names.
- `description` is hard-limited to 60 characters, one sentence ending in a
  period (`agent/skill_utils.py`, `SKILL_PROMPT_DESC_LIMIT`). Put trigger
  detail in the body `When to Use` section instead of lengthening the
  description, and never summarize the workflow inside the description: an
  agent that follows the summary instead of the body defeats the skill.

Vendor or runtime controls belong under `metadata` (Hermes: `metadata.hermes`),
not as new top-level keys.

## Overview

New here (no counterpart section). Open the body with one or two sentences:
what this skill does, and why an agent should follow it. This is the
elevator pitch, not a second copy of the workflow. A short intro paragraph
before `When to Use` serves the same purpose in the Hermes template; the
obligation is the content, not the heading text.

## When to Use

The counterpart template includes a `When to Use` section (see
[SKILL.md Format](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format)).
Write both halves: positive triggers (symptoms, task types, phrases that
mean this skill applies) and negative exclusions ("NOT for …") so humans and
agents can route work away from the wrong skill. Because the Hermes
description is capped at 60 characters, this section is where trigger
conditions must be spelled out.

## Core Process

Covered in Hermes form as `Procedure` in the counterpart template ("Step-by-step
instructions the agent follows"). The heart of the skill is this workflow:
specific, actionable, numbered steps or phases, using Hermes-native tool
names (`terminal`, `read_file`, `patch`, `search_files`, `skill_view`,
`delegate_task`). Good: "Run the focused test command and record its output."
Bad: "Make sure the tests work." Requirements, commands, and file paths in
steps must be ones that exist in the target checkout; a step naming a harness
operation the environment does not have is a defect, not guidance.

## Specific Techniques

New here. After the core process, add detailed guidance for specific
scenarios the workflow branches into: code examples, templates,
configuration, and decision rules. Keep scenario material that would bloat
the entry file in supporting files (below) and reference it from the step
that needs it.

## Common Rationalizations

New here — the counterpart has no equivalent section. This table is the
most distinctive part of a well-crafted skill:

| Rationalization | Reality |
|---|---|
| Excuse an agent uses to skip a step | Why the excuse is wrong, factually |

Harvest rows from real skips: every time an agent (or a reviewer) has said
"I'll add tests later", "This is simple enough to skip the spec", or "The
check is obviously fine", that excuse belongs here with its counter-argument.
Every skip-worthy step in the core process needs a row. Keep rebuttals
factual (what breaks, what evidence is lost), not motivational. A `Pitfalls`
section (known failure modes, per the counterpart template) is not a
substitute: pitfalls describe how the task fails; rationalizations describe
how the agent talks itself out of following the process.

## Red Flags

New here. List observable behavioral signs that the skill is being violated,
usable in review and in self-monitoring:

- A verification step was skipped, or its evidence is missing, paraphrased,
  or produced by the same agent that claims the result.
- A step was replaced by a summary, a plausible-sounding claim, or a
  different procedure without naming the deviation.
- Scope grew beyond the stated task (extra files, extra phases) with no
  recorded decision.

Each flag should name the core-process step it protects. If a flag cannot be
observed from the outside, rewrite it until it can.

## Verification

Covered in Hermes form by the template's `Verification` section and the
counterpart's [Test It](../../apps/docs/content/en/developer-guide/creating-skills.md#test-it)
guidance. The standing bar is the shared
[definition-of-done reference](../../skills/agent-skills/using-agent-skills/references/definition-of-done.md):
run the relevant checks, keep their output as evidence, and compare scope
before declaring the work done. Every checkbox written into a skill must be
checkable with evidence (test output, build result, screenshot, file
listing). Verification is the author's obligation to state; whether the
agent actually ran it is verified by an independent checker, never by the
implementing agent's own summary.

## Section Purposes

New here. One line per section, so contributors stop repeating content
across sections:

| Section | Purpose |
|---|---|
| Overview | What the skill does and why it matters, in one or two sentences |
| When to Use | Positive triggers and explicit exclusions for routing |
| Core Process / Procedure | The step-by-step workflow the agent executes |
| Specific Techniques | Scenario guidance, examples, templates, configuration |
| Common Rationalizations | Excuses for skipping steps, each with a factual rebuttal |
| Red Flags | Observable signs the skill is being violated |
| Verification | Exit criteria and the evidence each one requires |

Hermes template sections `Quick Reference` and `Pitfalls` (counterpart,
[SKILL.md Format](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format))
fit alongside: `Quick Reference` is the command/API table the workflow
reuses, and `Pitfalls` is task failure modes — neither replaces
Rationalizations or Red Flags.

## Supporting Files

Partially covered by the counterpart's directory-structure and
[Include Helper Scripts](../../apps/docs/content/en/developer-guide/creating-skills.md#include-helper-scripts)
sections. Create a supporting file only when:

- Reference material exceeds roughly 100 lines (keep `SKILL.md` focused).
- Runnable helpers are needed (see Script Requirements below).
- A checklist is long enough to justify its own file.

Keep patterns and principles inline while they are short. Do not create an
empty `scripts/` or `references/` directory to mirror another skill: an
empty directory exposes no linked files and adds only noise. Placement is
constrained by the loader contract above — `references/*.md` flat for
documents, `scripts/` flat for helpers — so a supporting document at the
skill root is invisible to `skill_view` unless the skill body tells the
agent to read that exact path.

## Shared References

New here, and Hermes differs from the source pack's layout. There is no
repository-root shared-references directory and no sync script in Hermes.
Instead, eight checklists have a single canonical owner skill, recorded in
[REGISTRY.md §2](../../skills/agent-skills/REGISTRY.md) (definition-of-done,
orchestration-patterns, testing-patterns, security-checklist,
performance-checklist, accessibility-checklist, observability-checklist,
agent-first-clis). Since DP-A3 the same bodies are also available as
per-skill copies inside each referencing skill's `references/` directory;
the registry notes this explicitly.

That duplication is forced by the loader, not a style choice:
`skill_view(name, file_path)` serves files only within that one skill's
directory, and resolving a bare reference filename never falls back to the
owner skill's directory. So a cross-skill citation is written one of two
ways:

1. A byte-identical per-skill copy in the citing skill's own `references/`
   (the DP-A3 pattern) — `skill_view(<citing-skill>, "references/<file>.md")`
   then resolves locally.
2. An explicit repository path read with `read_file` in a repo checkout,
   when the citing context is a checkout rather than an installed skill.

Material used by exactly one skill is its supporting file. Material shared
across skills gets one canonical owner plus per-skill copies; never edit a
copy without its canonical owner, and never cite a bare reference filename
as if the loader would find it.

## Context Efficiency

Partially covered by the counterpart's
[Progressive Disclosure](../../apps/docs/content/en/developer-guide/creating-skills.md#progressive-disclosure)
guideline. The Hermes bounds:

- Only skill name and short description sit in context at startup; the full
  `SKILL.md` loads only when the agent activates the skill. Write the
  description for that routing job (60-character hardline above).
- Keep `SKILL.md` focused: move detailed reference material into
  `references/` files loaded on demand; the mechanical size ceiling for
  bundled skills is 100k characters (`test_authoring_standards.py`,
  `test_size_limit`), and far less is the practical target.
- Prefer scripts over inline code: executing a helper costs only its
  output, while inline code is paid on every load.
- Keep file references one level deep: link directly from `SKILL.md` to
  supporting files instead of chaining through intermediate documents.
- Every section must justify its load. If deleting it would not change
  agent behavior, delete it.

## Script Requirements

Partially covered by [Include Helper Scripts](../../apps/docs/content/en/developer-guide/creating-skills.md#include-helper-scripts)
in the counterpart and by its bundled-script referencing rules
(`${HERMES_SKILL_DIR}`). Helpers live flat in the skill's `scripts/`
directory; the loader recognizes `*.py`, `*.sh`, `*.bash`, `*.js`, `*.mjs`,
`*.ts`, and `*.rb` there. Conventions:

- Shell helpers: `#!/bin/bash` shebang, `set -e` fail-fast, status messages
  to stderr, machine-readable (JSON) output to stdout, exit non-zero on
  failure, and a cleanup trap for temporary files.
- Other interpreters: same contract — diagnostics to stderr, data to
  stdout, non-zero exit on failure, no secret values in output.
- Reference helpers from the skill body by the bundled path form the
  counterpart documents (`${HERMES_SKILL_DIR}/scripts/<name>`), never by a
  machine-local absolute path.

## Writing Principles

New here. Seven principles govern the sections above:

1. **Process over knowledge.** Skills are workflows, not reference docs:
   steps, not facts.
2. **Specific over general.** Name the command, the file, the evidence.
3. **Evidence over assumption.** Every verification item requires proof.
4. **Anti-rationalization.** Every skip-worthy step gets a counter-argument
   row.
5. **Progressive disclosure.** `SKILL.md` is the entry point; supporting
   files load only when reached.
6. **Token-conscious.** Every section earns its context cost.
7. **Model-neutral.** Write the procedure, not the workaround (next section).

## Write the Procedure, Not the Workaround

New here. Skills in this pack run across models and harnesses. A step that
exists because one model made a specific mistake is a liability for every
other model: it constrains agents that would have solved the task directly
and spends turns stronger models need for the actual work. The rule: if a
step cannot be justified without naming a model, a model version, or one
runtime's private tool name, it belongs in an issue, not in a skill.
Describe the capability ("run the focused test command", "write the file"),
not the mechanism one runtime happens to expose. Two smells to check before
proposing content:

- **Over-specified mechanics.** Prescribing an exact command form or
  serialization where stating the goal would do, justified only by "some
  model gets this wrong otherwise."
- **Fragmented diagnostics.** A multi-step inspection sequence where one
  step confirms the same thing; every extra step spends a finite turn
  budget.

Portability of `references/` paths is separate (see Shared References).

## Naming Conventions

Partially covered by the counterpart format rules. Conventions:

- Skill directories: `lowercase-hyphen-separated`; frontmatter `name` must
  match the directory exactly (mechanically enforced for bundled skills).
- Skill file: `SKILL.md`, always uppercase.
- Supporting files: `lowercase-hyphen-separated.md`, in `references/`.
- Shared references: canonical filename at its owner skill (see
  Shared References); per-skill copies keep the same filename.
- Published names are compatibility identifiers. For example,
  `browser-testing-with-devtools` is cited by name from other skills, so a
  rename must carry its alias/migration mapping in the catalog that owns
  the rename.

## Cross-Skill References

New here. Reference other skills by name ("Follow the
`test-driven-development` skill for writing tests") and link instead of
copying content. Hermes carries the machine-readable form in frontmatter:
`metadata.hermes.related_skills` (counterpart,
[SKILL.md Format](../../apps/docs/content/en/developer-guide/creating-skills.md#skillmd-format)),
whose entries must resolve to real skill names. Mind the loader limit from
Shared References: naming another skill is fine, but citing that skill's
`references/<file>.md` by bare filename does not resolve from the citing
skill — use a per-skill copy or an explicit repository path.

## Required vs Recommended

New here in Hermes terms. **Required** (mechanically checked for bundled
skills by `tests/skills/test_authoring_standards.py`):

- A `SKILL.md` with valid frontmatter: `name`, `description`, `version`,
  `author`, `license`, `platforms`, and tags.
- `name` equal to the directory name; `description` within the
  60-character hardline, one sentence ending in a period, no marketing
  vocabulary.
- `related_skills` entries that resolve; file size within the 100k limit.
- Linked files only inside `references/`, `templates/`, `assets/`,
  `scripts/` with their recognized globs.

**Recommended** (authoring obligations; judgment stays with review):

- The section flow above, or equivalent headings that serve the same
  purpose (`How It Works`, `Procedure`, `Workflow`).
- Rationalizations and Red Flags sections for any skill with skippable
  steps.
- Supporting files only when they keep the entry file focused, placed per
  the loader contract.

The mechanical subset is enforced in CI; prose quality, tier placement,
and whether the standard sections are present where they matter are
review judgments. No part of this section claims the runtime enforces
steps while a skill is being followed.
