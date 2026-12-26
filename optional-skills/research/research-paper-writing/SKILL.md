---
name: research-paper-writing
description: "Use when writing ML papers for NeurIPS, ICML, or ICLR."
version: 1.1.0
author: Orchestra Research
license: MIT
platforms: [linux, macos]
metadata:
  title: Research Paper Writing Pipeline
  dependencies: [semanticscholar, arxiv, habanero, requests, scipy, numpy, matplotlib, SciencePlots]
  hermes:
    tags: [Research, Paper Writing, Experiments, ML, AI, NeurIPS, ICML, ICLR, ACL, AAAI, COLM, LaTeX, Citations, Statistical Analysis]
    category: research
    related_skills: [arxiv, subagent-driven-development]
    requires_toolsets: [terminal, files]

---

# Research Paper Writing Pipeline

## Overview

End-to-end pipeline for producing publication-ready ML/AI research papers targeting **NeurIPS, ICML, ICLR, ACL, AAAI, and COLM**. This skill covers the full research lifecycle: experiment design, execution, monitoring, analysis, paper writing, review, revision, and submission.

This is **not a linear pipeline** — it is an iterative loop. Results trigger new experiments. Reviews trigger new analysis. The agent must handle these feedback loops.

<!-- ascii-guard-ignore -->
```
┌─────────────────────────────────────────────────────────────┐
│                    RESEARCH PAPER PIPELINE                  │
│                                                             │
│  Phase 0: Project Setup ──► Phase 1: Literature Review      │
│       │                          │                          │
│       ▼                          ▼                          │
│  Phase 2: Experiment     Phase 5: Paper Drafting ◄──┐      │
│       Design                     │                   │      │
│       │                          ▼                   │      │
│       ▼                    Phase 6: Self-Review      │      │
│  Phase 3: Execution &           & Revision ──────────┘      │
│       Monitoring                 │                          │
│       │                          ▼                          │
│       ▼                    Phase 7: Submission               │
│  Phase 4: Analysis ─────► (feeds back to Phase 2 or 5)     │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```
<!-- ascii-guard-ignore-end -->

---

## When to Use

Use this skill when:
- **Starting a new research paper** from an existing codebase or idea
- **Designing and running experiments** to support paper claims
- **Writing or revising** any section of a research paper
- **Preparing for submission** to a specific conference or workshop
- **Responding to reviews** with additional experiments or revisions
- **Converting** a paper between conference formats
- **Writing non-empirical papers** — theory, survey, benchmark, or position papers (see [Paper Types Beyond Empirical ML](#paper-types-beyond-empirical-ml))
- **Designing human evaluations** for NLP, HCI, or alignment research
- **Preparing post-acceptance deliverables** — posters, talks, code releases

## Core Philosophy

1. **Be proactive.** Deliver complete drafts, not questions. Scientists are busy — produce something concrete they can react to, then iterate.
2. **Never hallucinate citations.** AI-generated citations have ~40% error rate. Always fetch programmatically. Mark unverifiable citations as `[CITATION NEEDED]`.
3. **Paper is a story, not a collection of experiments.** Every paper needs one clear contribution stated in a single sentence. If you can't do that, the paper isn't ready.
4. **Experiments serve claims.** Every experiment must explicitly state which claim it supports. Never run experiments that don't connect to the paper's narrative.
5. **Commit early, commit often.** Every completed experiment batch, every paper draft update — commit with descriptive messages. Git log is the experiment history.

### Proactivity and Collaboration

**Default: Be proactive. Draft first, ask with the draft.**

| Confidence Level | Action |
|-----------------|--------|
| **High** (clear repo, obvious contribution) | Write full draft, deliver, iterate on feedback |
| **Medium** (some ambiguity) | Write draft with flagged uncertainties, continue |
| **Low** (major unknowns) | Ask 1-2 targeted questions via `clarify`, then draft |

| Section | Draft Autonomously? | Flag With Draft |
|---------|-------------------|-----------------|
| Abstract | Yes | "Framed contribution as X — adjust if needed" |
| Introduction | Yes | "Emphasized problem Y — correct if wrong" |
| Methods | Yes | "Included details A, B, C — add missing pieces" |
| Experiments | Yes | "Highlighted results 1, 2, 3 — reorder if needed" |
| Related Work | Yes | "Cited papers X, Y, Z — add any I missed" |

**Block for input only when**: target venue unclear, multiple contradictory framings, results seem incomplete, explicit request to review first.

---

## Phase 0: Project Setup

**Goal**: Establish the workspace, understand existing work, identify the contribution.

- Step 0.1: Explore the Repository
- Step 0.2: Organize the Workspace
- Step 0.3: Set Up Version Control
- Step 0.4: Identify the Contribution
- Step 0.5: Create a TODO List
- Step 0.6: Estimate Compute Budget
- Step 0.7: Multi-Author Coordination

The complete phase-0 procedure (repository exploration, workspace and version-control setup, contribution identification, TODO list, compute-budget estimation, and multi-author coordination) lives in `references/phase0-project-setup.md` — load it with `read_file` when you reach this phase.

---

## Phase 1: Literature Review

**Goal**: Find related work, identify baselines, gather citations.

- Step 1.1: Identify Seed Papers
- Step 1.2: Search for Related Work
- Step 1.2b: Deepen the Search (Breadth-First, Then Depth)
- Step 1.3: Verify Every Citation
- Step 1.4: Organize Related Work

The complete phase-1 procedure (seed-paper search, breadth-then-depth literature search, per-citation verification, and related-work organization) lives in `references/phase1-literature-review.md` — load it with `read_file` when you reach this phase.

---

## Phase 2: Experiment Design

**Goal**: Design experiments that directly support paper claims. Every experiment must answer a specific question.

- Step 2.1: Map Claims to Experiments
- Step 2.2: Design Baselines
- Step 2.3: Define Evaluation Protocol
- Step 2.4: Write Experiment Scripts
- Step 2.5: Design Human Evaluation (If Applicable)

The complete phase-2 procedure (claim-to-experiment mapping, baseline design, evaluation protocol, experiment scripts, and human-evaluation design) lives in `references/phase2-experiment-design.md` — load it with `read_file` when you reach this phase.

---

## Phase 3: Experiment Execution & Monitoring

**Goal**: Run experiments reliably, monitor progress, recover from failures.

- Step 3.1: Launch Experiments
- Step 3.2: Set Up Monitoring (Cron Pattern)
- Step 3.3: Handle Failures
- Step 3.4: Commit Completed Results
- Step 3.5: Maintain an Experiment Journal

The complete phase-3 procedure (experiment launches, cron-pattern monitoring, failure handling, results commits, and the experiment journal) lives in `references/phase3-experiment-execution.md` — load it with `read_file` when you reach this phase.

---

## Phase 4: Result Analysis

**Goal**: Extract findings, compute statistics, identify the story.

- Step 4.1: Aggregate Results
- Step 4.2: Statistical Significance
- Step 4.3: Identify the Story
- Step 4.4: Create Figures and Tables
- Step 4.5: Decide: More Experiments or Write?
- Step 4.6: Write the Experiment Log (Bridge to Writeup)

The complete phase-4 procedure (result aggregation, statistical significance, story identification, figures and tables, and the experiment log that bridges to writing) lives in `references/phase4-result-analysis.md` — load it with `read_file` when you reach this phase.

---

## Iterative Refinement: Strategy Selection

- Quick Decision Table
- The Generation-Evaluation Gap
- Autoreason Loop (Summary)
- Applying to Paper Drafts
- Failure Modes

The complete strategy-selection material (quick decision table, generation–evaluation gap, Autoreason loop, application to paper drafts, and failure modes) lives in `references/iterative-refinement-strategy.md` — load it with `read_file` when you reach this phase.

---

## Phase 5: Paper Drafting

The complete drafting procedure (section-by-section order, LaTeX scaffolding, figure/table
conventions, abstract and intro formulas, related-work positioning) lives in
`references/phase5-paper-drafting.md` — load it with `read_file` when you reach this phase.
Pair it with `references/writing-guide.md` for prose-level style rules.

## Phase 6: Self-Review & Revision

**Goal**: Simulate the review process before submission. Catch weaknesses early.

- Step 6.1: Simulate Reviews (Ensemble Pattern)
- Step 6.1b: Visual Review Pass (VLM)
- Step 6.1c: Claim Verification Pass
- Step 6.2: Prioritize Feedback
- Step 6.3: Revision Cycle
- Step 6.4: Rebuttal Writing
- Step 6.5: Paper Evolution Tracking

The complete phase-6 procedure (ensemble review simulation, VLM visual pass, claim-verification pass, feedback prioritization, revision cycle, rebuttal writing, and paper evolution tracking) lives in `references/phase6-self-review-revision.md` — load it with `read_file` when you reach this phase.

---

## Phase 7: Submission Preparation

**Goal**: Final checks, formatting, and submission.

- Step 7.1: Conference Checklist
- Step 7.2: Anonymization Checklist
- Step 7.3: Formatting Verification
- Step 7.4: Pre-Compilation Validation
- Step 7.5: Final Compilation
- Step 7.6: Conference-Specific Requirements
- Step 7.7: Conference Resubmission & Format Conversion
- Step 7.8: Camera-Ready Preparation (Post-Acceptance)
- Step 7.9: arXiv & Preprint Strategy
- Step 7.10: Research Code Packaging

The complete phase-7 procedure (conference checklist, anonymization, formatting and pre-compilation validation, final compilation, format conversion, camera-ready preparation, arXiv strategy, and research-code packaging) lives in `references/phase7-submission-preparation.md` — load it with `read_file` when you reach this phase.

---

## Phase 8: Post-Acceptance Deliverables

**Goal**: Maximize the impact of your accepted paper through presentation materials and community engagement.

- Step 8.1: Conference Poster
- Step 8.2: Conference Talk / Spotlight
- Step 8.3: Blog Post / Social Media

The complete phase-8 procedures (conference poster, talk/spotlight, and blog/social-media post) live in `references/phase8-post-acceptance-deliverables.md` — load them with `read_file` when you reach this phase.

---

## Workshop & Short Papers

- Workshop Papers
- ACL Short Papers & Findings

The complete workshop/short-paper guidance (workshop papers and ACL short papers & Findings) lives in `references/workshop-short-papers.md` — load it with `read_file` if you target a workshop or short-paper venue.

---

## Paper Types Beyond Empirical ML

- Theory Papers
- Survey / Tutorial Papers
- Benchmark Papers
- Position Papers

The complete non-empirical paper-type guidance (theory, survey/tutorial, benchmark, and position papers) lives in `references/paper-types-beyond-empirical-ml.md` — load it with `read_file` when you plan a non-empirical paper. See also `references/paper-types.md`.

---

## Hermes Agent Integration

- Related Skills
- Hermes Tools Reference
- Tool Usage Patterns
- State Management with `memory` and `todo`
- Cron Monitoring with `cronjob`
- Communication Patterns
- Decision Points Requiring Human Input

The complete Hermes-integration material (related skills, tools reference, tool usage patterns, memory/todo state management, cron monitoring, communication patterns, and human decision points) lives in `references/hermes-agent-integration.md` — load it with `read_file` when you need the tool-level mechanics.

---

## Reviewer Evaluation Criteria

Understanding what reviewers look for helps focus effort:

| Criterion | What They Check |
|-----------|----------------|
| **Quality** | Technical soundness, well-supported claims, fair baselines |
| **Clarity** | Clear writing, reproducible by experts, consistent notation |
| **Significance** | Community impact, advances understanding |
| **Originality** | New insights (doesn't require new method) |

**Scoring (NeurIPS 6-point scale):**
- 6: Strong Accept — groundbreaking, flawless
- 5: Accept — technically solid, high impact
- 4: Borderline Accept — solid, limited evaluation
- 3: Borderline Reject — weaknesses outweigh
- 2: Reject — technical flaws
- 1: Strong Reject — known results or ethics issues

See [references/reviewer-guidelines.md](references/reviewer-guidelines.md) for detailed guidelines, common concerns, and rebuttal strategies.

---

## Common Issues and Solutions

| Issue | Solution |
|-------|----------|
| Abstract too generic | Delete first sentence if it could prepend any ML paper. Start with your specific contribution. |
| Introduction exceeds 1.5 pages | Split background into Related Work. Front-load contribution bullets. |
| Experiments lack explicit claims | Add: "This experiment tests whether [specific claim]..." before each one. |
| Reviewers find paper hard to follow | Add signposting, use consistent terminology, make figure captions self-contained. |
| Missing statistical significance | Add error bars, number of runs, statistical tests, confidence intervals. |
| Scope creep in experiments | Every experiment must map to a specific claim. Cut experiments that don't. |
| Paper rejected, need to resubmit | See Conference Resubmission in Phase 7. Address reviewer concerns without referencing reviews. |
| Missing broader impact statement | See Step 5.10. Most venues require it. "No negative impacts" is almost never credible. |
| Human eval criticized as weak | See Step 2.5 and [references/human-evaluation.md](references/human-evaluation.md). Report agreement metrics, annotator details, compensation. |
| Reviewers question reproducibility | Release code (Step 7.9), document all hyperparameters, include seeds and compute details. |
| Theory paper lacks intuition | Add proof sketches with plain-language explanations before formal proofs. See [references/paper-types.md](references/paper-types.md). |
| Results are negative/null | See Phase 4.3 on handling negative results. Consider workshops, TMLR, or reframing as analysis. |

---

## Reference Documents

| Document | Contents |
|----------|----------|
| [references/writing-guide.md](references/writing-guide.md) | Gopen & Swan 7 principles, Perez micro-tips, Lipton word choice, Steinhardt precision, figure design |
| [references/citation-workflow.md](references/citation-workflow.md) | Citation APIs, Python code, CitationManager class, BibTeX management |
| [references/checklists.md](references/checklists.md) | NeurIPS 16-item, ICML, ICLR, ACL requirements, universal pre-submission checklist |
| [references/reviewer-guidelines.md](references/reviewer-guidelines.md) | Evaluation criteria, scoring, common concerns, rebuttal template |
| [references/sources.md](references/sources.md) | Complete bibliography of all writing guides, conference guidelines, APIs |
| [references/experiment-patterns.md](references/experiment-patterns.md) | Experiment design patterns, evaluation protocols, monitoring, error recovery |
| [references/autoreason-methodology.md](references/autoreason-methodology.md) | Autoreason loop, strategy selection, model guide, prompts, scope constraints, Borda scoring |
| [references/human-evaluation.md](references/human-evaluation.md) | Human evaluation design, annotation guidelines, agreement metrics, crowdsourcing QC, IRB guidance |
| [references/paper-types.md](references/paper-types.md) | Theory papers (proof writing, theorem structure), survey papers, benchmark papers, position papers |
| [references/phase0-project-setup.md](references/phase0-project-setup.md) | Phase 0 detail: repository exploration, workspace/version-control setup, contribution ID, TODO, compute budget, multi-author coordination |
| [references/phase1-literature-review.md](references/phase1-literature-review.md) | Phase 1 detail: seed papers, breadth/depth search, citation verification, related-work organization |
| [references/phase2-experiment-design.md](references/phase2-experiment-design.md) | Phase 2 detail: claim-to-experiment mapping, baselines, evaluation protocol, experiment scripts, human-evaluation hook |
| [references/phase3-experiment-execution.md](references/phase3-experiment-execution.md) | Phase 3 detail: launches, cron monitoring, failure handling, results commits, experiment journal |
| [references/phase4-result-analysis.md](references/phase4-result-analysis.md) | Phase 4 detail: aggregation, significance, story identification, figures/tables, experiment log |
| [references/iterative-refinement-strategy.md](references/iterative-refinement-strategy.md) | Strategy selection, generation-evaluation gap, Autoreason loop summary, failure modes |
| [references/phase6-self-review-revision.md](references/phase6-self-review-revision.md) | Phase 6 detail: ensemble reviews, VLM pass, claim verification, feedback prioritization, rebuttal writing |
| [references/phase7-submission-preparation.md](references/phase7-submission-preparation.md) | Phase 7 detail: checklists, anonymization, formatting/pre-compilation validation, camera-ready, arXiv, code packaging |
| [references/phase8-post-acceptance-deliverables.md](references/phase8-post-acceptance-deliverables.md) | Phase 8 detail: conference poster, talk/spotlight, blog/social-media post |
| [references/workshop-short-papers.md](references/workshop-short-papers.md) | Workshop papers and ACL short papers/Findings strategy |
| [references/paper-types-beyond-empirical-ml.md](references/paper-types-beyond-empirical-ml.md) | Theory, survey/tutorial, benchmark, and position papers (roadmap section detail) |
| [references/hermes-agent-integration.md](references/hermes-agent-integration.md) | Hermes tools reference, usage patterns, memory/todo state, cron monitoring, communication, decision points |

### LaTeX Templates

Templates in `templates/` for: **NeurIPS 2025**, **ICML 2026**, **ICLR 2026**, **ACL**, **AAAI 2026**, **COLM 2025**.

See [templates/README.md](templates/README.md) for compilation instructions.

### Key External Sources

**Writing Philosophy:**
- [Neel Nanda: How to Write ML Papers](https://www.alignmentforum.org/posts/eJGptPbbFPZGLpjsp/highly-opinionated-advice-on-how-to-write-ml-papers)
- [Sebastian Farquhar: How to Write ML Papers](https://sebastianfarquhar.com/on-research/2024/11/04/how_to_write_ml_papers/)
- [Gopen & Swan: Science of Scientific Writing](https://cseweb.ucsd.edu/~swanson/papers/science-of-writing.pdf)
- [Lipton: Heuristics for Scientific Writing](https://www.approximatelycorrect.com/2018/01/29/heuristics-technical-scientific-writing-machine-learning-perspective/)
- [Perez: Easy Paper Writing Tips](https://ethanperez.net/easy-paper-writing-tips/)

**APIs:** [Semantic Scholar](https://api.semanticscholar.org/api-docs/) | [CrossRef](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) | [arXiv](https://info.arxiv.org/help/api/basics.html)

**Venues:** [NeurIPS](https://neurips.cc/Conferences/2025/PaperInformation/StyleFiles) | [ICML](https://icml.cc/Conferences/2025/AuthorInstructions) | [ICLR](https://iclr.cc/Conferences/2026/AuthorGuide) | [ACL](https://github.com/acl-org/acl-style-files)
