"""Single source of truth for agentic quality in Hermes.

Replaces the scattered quality owners that previously lived inline in
``agent/background_review.py`` (post-turn review prompts),
``agent/review_engine.py`` (``_REVIEW_GOAL``), ``agent/curator.py``
(consolidation prompt addendum), ``agent/verification_stop.py``
(verify-on-stop nudge) and ``tools/delegate_task_tool.py`` (parent
verifies child self-reports).

Adapted professionally from addyosmani/agent-skills v0.6.19 (MIT):
the ``using-agent-skills`` router, the standing Definition of Done,
the five-axis review, doubt-driven verification and the maker/checker
persona split. Bundled skills live under ``skills/agent-skills/``.

Hermes invariants preserved: these prompts run only in forked /
subagent contexts or as turn-end nudges — they never mutate the main
conversation's cached system prompt prefix.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

from hermes_constants import get_hermes_home

# ---------------------------------------------------------------------------
# Lifecycle router (from using-agent-skills Skill Discovery tree)
# ---------------------------------------------------------------------------

LIFECYCLE: Dict[str, Tuple[str, ...]] = {
    "DEFINE": (
        "interview-me",
        "idea-refine",
        "spec-driven-development",
        "constraint-driven-development",
    ),
    "PLAN": ("planning-and-task-breakdown",),
    "BUILD": (
        "incremental-implementation",
        "context-engineering",
        "source-driven-development",
        "doubt-driven-development",
        "frontend-ui-engineering",
        "api-and-interface-design",
    ),
    "VERIFY": (
        "test-driven-development",
        "browser-testing-with-devtools",
        "debugging-and-error-recovery",
    ),
    "REVIEW": (
        "code-review-and-quality",
        "code-simplification",
        "security-and-hardening",
        "performance-optimization",
        "accessibility-engineering",
    ),
    "SHIP": (
        "git-workflow-and-versioning",
        "ci-cd-and-automation",
        "deprecation-and-migration",
        "documentation-and-adrs",
        "observability-and-instrumentation",
        "shipping-and-launch",
    ),
}

# Intent keywords -> skills, mirroring the discovery tree in
# skills/agent-skills/using-agent-skills/SKILL.md.
# DP-A10: front-inserted phrases are verbatim trigger fragments from each
# skill's own SKILL.md body (When-to-Use/intro/heading), compensating the
# <=60-char Tier-0 descriptions. The longest matching key wins within a skill.
# FIX-7 (GAS-P16): front-inserted phrases below are likewise verbatim fragments
# of each owner SKILL.md body (substring-verified) chosen so natural user phrasing
# routes to its owner; generic fragments were rejected after negative checks.
# The meta-skill gained an entry (three routing prompts were otherwise unroutable
# by design); "using agent skills" still routes nowhere (pinned in tests).
_INTENT_KEYWORDS: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("the right skill", "which skill", "applies to"), "using-agent-skills"),
    (("one question at a time", "underspecified", "are we sure", "dont know what", "don't know what", "unclear goal", "interview", "grill me"), "interview-me"),
    (("stress-test my plan", "rough idea", "ideate", "refine this idea", "rough concept", "vague idea", "brainstorm", "variants"), "idea-refine"),
    (("acceptance criteria", "new project", "new feature", "spec", "prd", "requirements"), "spec-driven-development"),
    (("sane defaults", "@ts-ignore", "coverage", "shipping junk", "quality bar", "constraints", "standards not written", "quality gate definition"), "constraint-driven-development"),
    (("small verifiable tasks", "task list", "implementable units", "have a spec", "break down", "breakdown", "tasks", "plan the work"), "planning-and-task-breakdown"),
    (("feature flag", "after each", "thin vertical slices", "implementing", "implement", "building the feature", "code the"), "incremental-implementation"),
    (("responsive", "mobile", "responsive layouts", "ui work", "frontend", "component", "interface design ui"), "frontend-ui-engineering"),
    (("define the contract", "public interface", "module boundaries", "api design", "interface design", "contract", "endpoint"), "api-and-interface-design"),
    (("hallucinated apis", "context", "rules file"), "context-engineering"),
    (("before implementing", "official documentation", "official docs", "documentation verified", "source-driven"), "source-driven-development"),
    (("cross-examine", "high-stakes", "non-trivial", "adversarial", "high stakes", "unfamiliar code", "risky decision", "doubt"), "doubt-driven-development"),
    (("red-green-refactor", "failing test", "tests", "testing", "tdd", "test-driven"), "test-driven-development"),
    (("network requests", "console errors", "browser", "devtools", "chrome"), "browser-testing-with-devtools"),
    (("stack trace", "root cause", "broke", "broken", "bug", "failing", "error", "debug"), "debugging-and-error-recovery"),
    (("review this", "correctness", "five-axis", "review", "code review", "before merge"), "code-review-and-quality"),
    (("hard to follow", "complexity of", "deeply nested", "too complex", "simplify", "simplification"), "code-simplification"),
    (("fetches user-supplied urls", "dependency audit", "session cookie", "supply chain", "gdpr", "security", "owasp", "hardening", "vulnerab"), "security-and-hardening"),
    (("fast", "bottleneck", "n+1", "performance", "slow", "core web vitals"), "performance-optimization"),
    (("contrast", "axe-core", "pa11y", "keyboard navigation", "screen reader", "accessibility", "a11y", "wcag"), "accessibility-engineering"),
    (("changelog entry", "merge conflict", "commit", "branching", "git workflow", "release"), "git-workflow-and-versioning"),
    (("quality gates", "github actions", "ci/cd", "pipeline", "ci cd"), "ci-cd-and-automation"),
    (("remove this", "rename a", "a column", "expand/contract", "sunset", "deprecat", "migrat"), "deprecation-and-migration"),
    (("docs", "architecture decision", "documentation", "adr", "writing docs"), "documentation-and-adrs"),
    (("new endpoint", "tracing", "logs", "metrics", "traces", "alerts", "observability"), "observability-and-instrumentation"),
    (("deploy", "launch", "shipping", "rollout"), "shipping-and-launch"),
)


# Explicit workflow requests outrank mentions of the subject of the work.
# Keep abbreviations bounded: e.g. "CI" is not an intent inside "specific".
_WORKFLOW_HINTS = {
    "interview-me": re.compile(r"\b(?:interview|grill) me\b"),
    "constraint-driven-development": re.compile(r"\b(?:enforced|mandatory|hard) constraints\b"),
    "planning-and-task-breakdown": re.compile(r"\b(?:ordered|implementation) tasks\b"),
    "source-driven-development": re.compile(r"\bsource[- ]cited\b"),
    "ci-cd-and-automation": re.compile(r"\b(?:ci|cd stage|continuous integration)\b"),
    "test-driven-development": re.compile(r"\bfix (?:this|the|a) bug\b"),
}

_SUBJECT_HINTS = {
    "code-simplification": re.compile(r"\b(?:easier to read|for clarity|readability)\b"),
    "observability-and-instrumentation": re.compile(r"\b(?:structured logging|trace (?:a|the|this) request)\b"),
    "security-and-hardening": re.compile(r"\b(?:harden|sql injection|brute force|xss)\b"),
    "frontend-ui-engineering": re.compile(r"\b(?:dark mode|modal)\b"),
    "test-driven-development": re.compile(r"\btest suite\b"),
    "idea-refine": re.compile(r"\brough (?:product|business|design) idea\b"),
}


def _intent_match(key: str, text: str) -> bool:
    if key not in text:
        return False
    # Only intentional stems (e.g. migration/migrate) take arbitrary suffixes.
    suffix = {
        "spec": r"(?:s|ifications?|ifiable|ced)?\b",
        "adversarial": r"(?:ly)?\b",
        "fast": r"(?:er|est)?\b",
        "vulnerab": "", "migrat": "", "deprecat": "",
    }.get(key, r"(?:s|ed|ing)?\b")
    return re.search(r"(?<!\w)" + re.escape(key) + suffix, text) is not None


def route_intent(text: str) -> List[str]:
    """Map free-form task text to ordered agent-skills to load (best match first)."""
    low = (text or "").lower()
    hits: List[Tuple[bool, int, int, str]] = []
    for order, (keys, skill) in enumerate(_INTENT_KEYWORDS):
        score = max((len(key) for key in keys if _intent_match(key, low)), default=0)
        subject = _SUBJECT_HINTS.get(skill)
        if subject and (match := subject.search(low)):
            score = max(score, len(match[0]))
        hint = _WORKFLOW_HINTS.get(skill)
        explicit = False
        if hint and (match := hint.search(low)):
            # A CI mention by itself is weaker than a specific request such
            # as investigating a contrast violation that happened in CI.
            explicit = skill != "ci-cd-and-automation"
            score = max(score, len(match[0]))
        if score:
            hits.append((not explicit, -score, order, skill))
    hits.sort()
    routed: List[str] = []
    for _implicit, _neglen, _order, skill in hits:
        if skill not in routed:
            routed.append(skill)
    return routed


def lifecycle_sequence() -> List[str]:
    """Canonical order: meta-router first, then DEFINE -> SHIP phases (26 total)."""
    sequenced = [skill for phase in LIFECYCLE.values() for skill in phase]
    return ["using-agent-skills"] + sequenced


# ---------------------------------------------------------------------------
# Persona split (maker / checker) — from agent-skills agents/
# ---------------------------------------------------------------------------

PERSONAS: Dict[str, str] = {
    "code-reviewer": "skills/agent-skills/code-review-and-quality/references/persona-code-reviewer.md",
    "test-engineer": "skills/software-development/test-driven-development/references/persona-test-engineer.md",
    "security-auditor": "skills/agent-skills/security-and-hardening/references/persona-security-auditor.md",
    "web-performance-auditor": "skills/agent-skills/performance-optimization/references/persona-web-performance-auditor.md",
    "accessibility-auditor": "skills/agent-skills/accessibility-engineering/references/persona-accessibility-auditor.md",
}


class LoadedPersona(NamedTuple):
    """Result of ``get_persona``: persona ``name``, resolved ``path``, full ``text``.

    Supports both attribute access (``result.text``) and mapping-style access
    (``result["text"]``) so callers can use whichever shape they expect.
    """

    name: str
    path: Path
    text: str

    def __getitem__(self, key):  # type: ignore[override]
        if isinstance(key, str):
            if key in ("name", "path", "text"):
                return getattr(self, key)
            raise KeyError(key)
        return tuple.__getitem__(self, key)

    def get(self, key, default=None):
        try:
            return self[key]  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            return default

    def keys(self):
        return ("name", "path", "text")


def _repo_root() -> Path:
    """Repository root derived from this module's location, never from cwd."""
    return Path(__file__).resolve().parent.parent


def _profile_root() -> Path:
    """Hermes profile home (``HERMES_HOME``), used as the primary root."""
    return Path(get_hermes_home())


# Generic persona resolution (GAS-P03): a persona need not be registered in
# ``PERSONAS`` — any name matching the kebab-case shape below resolves from
# a persona file on disk: per root (profile first, then repo), either
# ``agents/<name>.md`` or ``skills/agent-skills/*/references/persona-<name>.md``
# (deterministic: sorted glob). Anything else stays fail-closed.
_GENERIC_PERSONA_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")


def _generic_persona_candidates(name: str) -> List[Path]:
    candidates: List[Path] = []
    for root in (_profile_root(), _repo_root()):
        candidates.append(root / "agents" / f"{name}.md")
        candidates.extend(
            sorted((root / "skills" / "agent-skills").glob(f"*/references/persona-{name}.md"))
        )
    return candidates


def get_persona(name: str) -> LoadedPersona:
    """Load a persona body by its ``PERSONAS`` key — fail-closed.

    Contract (B-PC-01):
    (a) ``name`` must be either an exact key of ``PERSONAS`` or a
        kebab-case name resolving to a persona file on disk (generic
        resolution, GAS-P03: ``agents/<name>.md`` or
        ``skills/agent-skills/*/references/persona-<name>.md``, profile
        root first). No free-path input: traversal (``/``, ``..``,
        absolute paths) can never match either shape, so it is impossible
        by construction.
    (b) Resolution order: the profile root (``get_hermes_home()``) first —
        a user-defined persona in the profile wins over the bundled copy —
        then the repository root derived from this file's location (never
        the process cwd). Profile path: ``skills/<path after the ``skills/``
        prefix>``.
    (c) The file body is returned intact, attribution header included.
    (d) Unknown names raise ``ValueError``; a known name whose file exists in
        neither root raises ``FileNotFoundError`` naming the persona and both
        candidate paths tried. Nothing falls back silently.
    """
    if not isinstance(name, str) or not name:
        known = ", ".join(sorted(PERSONAS))
        raise ValueError(f"unknown persona: {name!r} (known personas: {known})")
    if name not in PERSONAS:
        # Generic resolution (GAS-P03): kebab-case name → persona file on
        # disk, no dict entry required. Non-matching shapes and misses
        # stay fail-closed with the same ValueError contract.
        if _GENERIC_PERSONA_NAME.match(name):
            for candidate in _generic_persona_candidates(name):
                if candidate.is_file():
                    return LoadedPersona(
                        name=name,
                        path=candidate,
                        text=candidate.read_text(encoding="utf-8"),
                    )
        known = ", ".join(sorted(PERSONAS))
        raise ValueError(f"unknown persona: {name!r} (known personas: {known})")
    rel = PERSONAS[name]
    remainder = rel[len("skills/") :] if rel.startswith("skills/") else rel
    candidates = (_profile_root() / "skills" / remainder, _repo_root() / rel)
    for candidate in candidates:
        if candidate.is_file():
            return LoadedPersona(
                name=name,
                path=candidate,
                text=candidate.read_text(encoding="utf-8"),
            )
    tried = "; ".join(str(c) for c in candidates)
    raise FileNotFoundError(f"persona {name!r} not found; tried: {tried}")


MAKER_CHECKER_CONTRACT = (
    "Maker/checker split (agent-skills): the agent or subagent that implements "
    "work never verifies its own work. Verification is done by an independent "
    "checker — the parent agent re-checking a child's handles, or a delegated "
    "reviewer persona (code-reviewer, test-engineer, security-auditor, "
    "web-performance-auditor, accessibility-auditor) spawned via delegate_task "
    "with the `persona` parameter set to the persona name (the runtime loads "
    "the persona body into that child's context). Child summaries are self-reports, not "
    "verified facts: require verifiable handles (URL, ID, absolute path, test "
    "output) and re-check them before reporting success."
)


# ---------------------------------------------------------------------------
# Definition of Done (adapted from references/definition-of-done.md)
# ---------------------------------------------------------------------------

DEFINITION_OF_DONE = (
    "DEFINITION OF DONE (standing bar for every change — a task is done only "
    "when its acceptance criteria AND this bar are met):\n"
    "Correctness: acceptance criteria met; behavior verified at runtime (not "
    "just compiled/typechecked); new behavior covered by tests that fail "
    "without the change and pass with it; existing tests pass with no "
    "regressions; edge cases and error paths handled.\n"
    "Quality: intent revealed by naming/structure; no duplicated business "
    "logic; no dead code or debug leftovers; change scoped to the task; "
    "lint/format pass.\n"
    "Integration: works with the rest of the system; migrations/config/flags "
    "accounted for; backward compatibility considered for public interfaces.\n"
    "Documentation: public interfaces and behavior documented; durable "
    "decisions recorded; docs describe current state in timeless language.\n"
    "Ship-readiness: security reviewed for untrusted input/auth/data; "
    "observability in place for new critical paths; rollback exists for "
    "risky changes; human approval where the change needs it.\n"
    "Red flags: 'done' before running anything; 'tests pass' as a synonym "
    "for done while regressions/docs/runtime checks were skipped; a "
    "different bar under deadline pressure."
)

DEFINITION_OF_DONE_SUMMARY = (
    "Apply the Definition of Done (agent/agent_skills_quality.py): runtime-"
    "verified behavior, fail-without/pass-with tests, no regressions, scoped "
    "change, docs updated — 'tests pass' alone is not done."
)


# ---------------------------------------------------------------------------
# Verification gates block — appended to background-review prompts and
# referenced by the verify-on-stop nudge.
# ---------------------------------------------------------------------------

VERIFICATION_GATES_BLOCK = (
    "\n\nVerification discipline (agent-skills): before treating any outcome in "
    "this conversation as a durable lesson, check it actually passed — did "
    "tests/builds run and what did they output? Save the WORKING method and "
    "its evidence, never an untested sequence: an unresolved failure is "
    "'Nothing to save', not guidance. Prefer capturing the verification "
    "command itself (in scripts/ where re-runnable) over narrating results. "
    + DEFINITION_OF_DONE_SUMMARY
)


# ---------------------------------------------------------------------------
# Five-axis review goal — replaces review_engine._REVIEW_GOAL inline text.
# ---------------------------------------------------------------------------

FIVE_AXIS_REVIEW_GOAL = (
    "Act as an independent senior reviewer applying the five-axis review "
    "(agent-skills code-review-and-quality): (1) Correctness — matches its "
    "spec/task, edge cases and error paths handled, tests actually test the "
    "right things; (2) Readability & simplicity — intent clear without the "
    "author, no clever tricks, abstractions earning their complexity, no "
    "dead code; (3) Architecture — follows existing patterns, clean module "
    "boundaries, dependencies flow one way, no feature logic leaking into "
    "shared modules, explicit type boundaries; (4) Security — input "
    "validated at boundaries, secrets out of code/logs, auth checked, "
    "queries parameterized, outputs encoded; (5) Performance — no N+1, no "
    "unbounded fetching, no sync work that belongs async. "
    "Thoroughly review the work presented in the conversation excerpt: "
    "investigate any code, pull request, branch, commit, documentation, "
    "design, or other artifact it references (open the PR, read the diff, "
    "run the code or tests where feasible) rather than judging from the "
    "excerpt alone. Name the structural remedy for each defect (replace "
    "conditionals with a dispatcher, reuse the canonical helper, extract "
    "or split — prefer moves that remove moving pieces). Judge change "
    "size (~100 lines good, ~300 acceptable, ~1000 split it). Produce a "
    "full, structured review: what the work does, whether it is correct "
    "and complete on each axis, concrete defects or risks (file/line "
    "where possible), what was verified vs. only read, severity "
    "(Nit/Optional/FYI blocking vs non-blocking), and a clear final "
    "verdict with recommended next steps. Approve when the change "
    "definitely improves overall code health even if imperfect."
)


# ---------------------------------------------------------------------------
# Curator addendum — skill-anatomy gates appended to the curator prompt.
# ---------------------------------------------------------------------------

CURATOR_SKILL_ANATOMY_ADDENDUM = (
    "\n\nSkill-anatomy gates (agent-skills): skills are workflows with steps "
    "and exit criteria, not reference prose. A consolidated skill must keep "
    "a verifiable Verification section (evidence commands), anti-"
    "rationalization pitfalls ('I'll add tests later' is a documented "
    "excuse to reject), and trigger descriptions an agent can match on. "
    "When absorbing siblings, preserve their verification gates — distill "
    "narration into imperative rules with one clause of why, and move "
    "depth into references/ by topic. A skill whose procedure cannot be "
    "checked is prose, not a skill: fix or demote it."
)


# ---------------------------------------------------------------------------
# Runtime blocks actually injected by Hermes (not just documentation)
# ---------------------------------------------------------------------------

ROUTER_SYSTEM_PROMPT = (
    "Agent-Skills lifecycle (DEFINE -> PLAN -> BUILD -> VERIFY -> REVIEW -> "
    "SHIP), category `agent-skills`: for engineering work, load "
    "`using-agent-skills` first, then the phase skill(s) its routing selects "
    "with `skill_view(name)` and follow them in order — spec before code, "
    "small verifiable tasks, thin slices, tests first, five-axis review "
    "before merge, ship with rollback. Skills are workflows with "
    "verification gates, not suggestions: surface assumptions before "
    "implementing, stop on confusion instead of guessing, keep scope "
    "surgical, and never call work done without fresh evidence (Definition "
    "of Done). Maker/checker split: whoever implements never verifies "
    "their own work — child/subagent summaries are self-reports; re-check "
    "their handles before reporting success."
)


def build_route_note(text: str) -> str:
    """Per-turn routing note for the user-message injection channel.

    Returns "" when no engineering intent matches, so non-coding turns pay
    nothing. Rendered from route_intent(); staged by turn_context behind
    the cached system prompt prefix (same channel as skills-index deltas).
    """
    routed = route_intent(text or "")
    if not routed:
        return ""
    names = ", ".join(f"`{skill}`" for skill in routed[:3])
    return (
        "[System: Agent-Skills routing for this task — load "
        f"{names} with skill_view(name) before acting and follow their "
        "verification gates. "
        + DEFINITION_OF_DONE_SUMMARY
        + "]"
    )


def skill_names() -> List[str]:
    names = lifecycle_sequence()
    return names if "test-driven-development" in names else names + ["test-driven-development"]


__all__ = [
    "LIFECYCLE",
    "PERSONAS",
    "LoadedPersona",
    "get_persona",
    "MAKER_CHECKER_CONTRACT",
    "DEFINITION_OF_DONE",
    "DEFINITION_OF_DONE_SUMMARY",
    "VERIFICATION_GATES_BLOCK",
    "FIVE_AXIS_REVIEW_GOAL",
    "CURATOR_SKILL_ANATOMY_ADDENDUM",
    "ROUTER_SYSTEM_PROMPT",
    "build_route_note",
    "route_intent",
    "lifecycle_sequence",
    "skill_names",
]

# Keep re referenced for downstream importers that pattern-match prompts.
_PATTERN = re.compile(r"five-axis|Definition of Done", re.IGNORECASE)
