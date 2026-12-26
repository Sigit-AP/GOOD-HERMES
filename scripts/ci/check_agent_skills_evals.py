#!/usr/bin/env python3
"""Tier-2 deterministic agent-skills eval runner (DP-D1, single owner).

Python port of the deterministic Tier-2 semantics of the framework runner
`agent-skills-main/scripts/run-evals.js:6-18` (read against FW source):

- positive prompts rank their skill within `top_k` (default 3);
- negative prompts must not rank their skill #1 (an `owner`, when declared,
  must outrank the case skill — JS:391-404);
- routing collisions: pairwise cosine similarity of skill descriptions
  (name tokens weighted 2x) at/above `COLLISION_ERROR` (0.75) fails,
  at/above `COLLISION_WARN` (0.5) warns (JS:61-62,420-435);
- coverage + schema: every skill has a case file, `skill_name` matches the
  filename, behavioral evals follow the evals.json shape, execution evals
  need resolvable fixtures, per-file minimums 3 positive / 2 negative /
  1 behavioral (JS:56-58);
- rank-1 ratchet: `--min-rank1 <pct>` fails below the given percentage
  (JS:439-442). DP-D1 sets **no** default baseline — the D baseline is
  measured in DP-D3 (commander decision); an unset flag imposes no floor.

Scoring is the FW TF-IDF description mode (`run-evals.js:73-189`): light
stemmer, `TOKEN_ALIASES`, `SHORT_TERMS`, stopwords, smoothed idf
`ln(1 + n/(1+df))`, cosine ranking. Frontmatter parsing mirrors
`scripts/lib/skill-lint.js:236-250` (`parseFrontmatter`).

`--mode route-intent` ranks prompts by
`agent.agent_skills_quality.route_intent()` order (imported lazily when
available). In DP-D1 (plan step 3) it was only the prepared interface and
was not registered as a CI gate; the gated mode and its baseline were
DP-D3 (description). Since FIX-7/GAS-P17 — after the P16 ranking fix
(own-run 105/112 rank-1, zero negative rank-1 violations) — route-intent
is registered as a CI gate in `.github/workflows/agent-skills-evals.yml`
(step "Route-intent rank-1 gate"). After reaching 112/112, that gate
requires `--min-rank1 100` with strict top_k and owner checks; it no longer
inherits the description ratchet. Description mode remains the DP-D3 gate.

Tier 3 (headless `claude` behavioral execution, `--behavioral`/`--dry-run`/
`--record`/`--regrade`) is intentionally absent — it is DP-D10 scope.
DP-D4 adds only `--behavioral-plan`: a dry-run that validates the behavioral
schema, materializes each eval's `files[]` fixtures into a temporary
workspace outside the checkout, verifies the copies, and prints the
per-skill execution plan. It never invokes a model or host executor.

Deterministic grader harness (FW-AUD-F/G): `--transcript FILE
--graders-dir DIR` evaluates FW-shaped `tool_used`/`regex` graders
(module `agent_skills_graders.py`, loaded lazily) over a provided
transcript fixture (tool calls + output text); `llm` graders are
reported `SKIPPED-MODEL`, never executed. Bound-less `tool_used`
fired-indicators FAIL as informational diagnostics, not gate errors
(the master owner-diagnostic decision, FW `evals/README.md:123`);
explicitly bounded `tool_used` and `regex` failures are errors.
`--classify-expectations` prints the explicit potential map of the
imported expectations (deterministic-tool / deterministic-text-key /
model-graded) — diagnostic-informational, output-only. Live model
execution stays out of scope (BLOCKED-PROBE env).

`--ratchet-gate` (DP-D7) is the promoted-lane classification decided for
the D3 baseline: a negative prompt ranking its skill #1 and a rank-1 rate
below `--min-rank1` fail; owner-annotation failures and individual
positive prompts missing `top_k` are diagnostics (counted, logged, never
gate errors), because the D3 harness measured them separately (owner
16/58, positives outside top-k 40/112 at the locked floor). Default mode
keeps the DP-D1 semantics, where both are errors. `--extra-skill-dir`
merges additional single-skill directories (each holding `SKILL.md`
directly) into the catalog — the D3 composite catalog (25 agent-skills
plus the merged test-driven-development skill) without a temp copy.

    python3 scripts/ci/check_agent_skills_evals.py --cases-dir DIR
        [--skills-dir DIR] [--extra-skill-dir DIR ...] [--fixtures-dir DIR]
        [--mode description|route-intent] [--min-rank1 PCT] [--ratchet-gate]
        [--behavioral-plan [--expected-behavioral N] [--expected-expectations N]]
        [--transcript FILE --graders-dir DIR] [--classify-expectations]

Exit codes: 0 = PASSED, 1 = FAILED (or load error), 2 = CLI parse error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]

MIN_POSITIVE = 3
MIN_NEGATIVE = 2
MIN_EVALS = 1
EVAL_KINDS = frozenset({"execution", "dialogue"})

COLLISION_WARN = 0.5
COLLISION_ERROR = 0.75

# STOP words, verbatim from run-evals.js:66-71.
STOP = frozenset(
    "a an and any are as at be before by for from in into is it its my need "
    "needs of on or our so that the them this to use want we when with you "
    "your help me i".split()
)

# TOKEN_ALIASES, verbatim from run-evals.js:108-121.
TOKEN_ALIASES = {
    "doc": "document",
    "docs": "document",
    "config": "configuration",
    "configs": "configuration",
    "auth": "authenticate",
    "authentication": "authenticate",
    "repo": "repository",
    "repos": "repository",
    "dep": "dependency",
    "deps": "dependency",
}

# SHORT_TERMS, verbatim from run-evals.js:127.
SHORT_TERMS = frozenset({"ui", "ux", "ci", "cd", "pr", "db", "qa"})


def stem(token: str) -> str:
    """Light suffix stripping, ported from run-evals.js:73-100."""
    t = token
    if len(t) > 10 and re.search(r"ifications?$", t):
        t = re.sub(r"ications?$", "i", t, count=1)
    for suffix in ("ally", "ing", "ations", "ation", "ed", "es", "al"):
        if len(t) > len(suffix) + 3 and t.endswith(suffix):
            t = t[: -len(suffix)]
            break
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        t = t[:-1]
    if len(t) > 4 and t.endswith("e"):
        t = t[:-1]
    if len(t) > 4 and t[-1] == t[-2] and t[-1] not in "aeiou":
        t = t[:-1]
    if len(t) > 3 and t.endswith("y"):
        t = t[:-1] + "i"
    return t


def tokenize(text: str) -> list[str]:
    """Ported from run-evals.js:129-135 (filter runs before TOKEN_ALIASES)."""
    cleaned = re.sub(r"[^a-z0-9\s-]", " ", (text or "").lower())
    tokens = re.split(r"[\s-]+", cleaned)
    return [
        stem(TOKEN_ALIASES.get(t, t))
        for t in tokens
        if (len(t) > 2 or t in SHORT_TERMS) and t not in STOP
    ]


def parse_frontmatter(content: str) -> dict[str, str] | None:
    """Ported from skill-lint.js:236-250.

    Splits each frontmatter line on its first colon; a leading and a
    trailing quote character are stripped independently (JS regex
    `/^['"]|['"]$/g`), so quoted YAML identities decode to their values.
    """
    match = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n", content, re.DOTALL)
    if not match:
        return None
    result: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if re.match(r"^\s*#", line):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            continue
        value = m.group(2).strip()
        if value[:1] in ("'", '"'):
            value = value[1:]
        if value[-1:] in ("'", '"'):
            value = value[:-1]
        result[m.group(1)] = value
    return result


@dataclass
class Skill:
    name: str
    description: str
    dir: str


@dataclass
class CaseFile:
    file: str
    data: object = None
    parse_error: str | None = None


@dataclass
class Corpus:
    docs: dict[str, Counter] = field(default_factory=dict)
    df: Counter = field(default_factory=Counter)

    def idf(self, term: str) -> float:
        # Smoothed idf, run-evals.js:157.
        return math.log(1 + len(self.docs) / (1 + self.df.get(term, 0)))


@dataclass
class Tier2Result:
    passed: int = 0
    errors: int = 0
    warnings: int = 0
    rank1: int = 0
    positives: int = 0
    # DP-D7 ratchet-gate classification: failures reclassified from errors
    # to informational diagnostics, and negative rank-1 violations counted
    # explicitly. Both stay 0/unused in the default DP-D1 semantics.
    diagnostics: int = 0
    neg_rank1_violations: int = 0


@dataclass
class BehavioralPlanResult:
    behavioral: int = 0
    expectations: int = 0
    fixtures_resolved: int = 0
    materialized_ok: int = 0
    materialized_failed: int = 0
    errors: int = 0


def build_corpus(skills: list[Skill]) -> Corpus:
    """Document per skill: name tokens weighted 2x + description tokens (JS:144-159)."""
    corpus = Corpus()
    for skill in skills:
        name_tokens = tokenize(skill.name.replace("-", " "))
        tokens = [*name_tokens, *name_tokens, *tokenize(skill.description)]
        corpus.docs[skill.name] = Counter(tokens)
    for tf in corpus.docs.values():
        for term in tf:
            corpus.df[term] += 1
    return corpus


def _vec(tf: Counter, idf: Callable[[str], float]) -> dict[str, float]:
    return {term: freq * idf(term) for term, freq in tf.items()}


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    """Ported from run-evals.js:167-179."""
    dot = 0.0
    norm_a = 0.0
    for term, weight in a.items():
        norm_a += weight * weight
        other = b.get(term)
        if other:
            dot += weight * other
    norm_b = sum(w * w for w in b.values())
    if not norm_a or not norm_b:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def rank_skills(prompt: str, corpus: Corpus) -> list[tuple[str, float]]:
    """TF-IDF cosine ranking over all skill docs (JS:181-189), score descending."""
    prompt_vec = _vec(Counter(tokenize(prompt if isinstance(prompt, str) else "")), corpus.idf)
    scores = [
        (name, cosine(prompt_vec, _vec(tf, corpus.idf)))
        for name, tf in corpus.docs.items()
    ]
    scores.sort(key=lambda item: item[1], reverse=True)
    return scores


def _default_route_fn() -> Callable[[str], list[str]]:
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from agent.agent_skills_quality import route_intent

    return route_intent


def rank_route_intent(
    prompt: str,
    route_fn: Callable[[str], list[str]] | None = None,
) -> list[tuple[str, float]]:
    """Route-intent ranking (DP-D1 step 3 interface; CI gate since FIX-7/GAS-P17).

    Returns the `route_intent()` order as strictly descending positive
    scores so the shared trigger loop can consume it. With no injected
    `route_fn`, `agent.agent_skills_quality.route_intent` is imported
    lazily; an unimportable route surface raises ImportError (fail-safe:
    the caller reports it instead of silently scoring zero).
    """
    if route_fn is None:
        route_fn = _default_route_fn()
    routed = route_fn(prompt if isinstance(prompt, str) else "") or []
    total = len(routed)
    return [(name, float(total - index)) for index, name in enumerate(routed)]


def load_skill_dir(skill_dir: Path) -> Skill | None:
    """One skill from a directory holding `SKILL.md` directly, or None."""
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        return None
    frontmatter = parse_frontmatter(skill_file.read_text(encoding="utf-8"))
    if not frontmatter:
        return None
    name = frontmatter.get("name", "").strip()
    description = frontmatter.get("description", "").strip()
    if name and description:
        return Skill(name=name, description=description, dir=skill_dir.name)
    return None


def load_skills(skills_dir: Path) -> list[Skill]:
    """Catalog of `<skills_dir>/*/SKILL.md` frontmatter (JS:193-205).

    Entries are visited in sorted directory order for determinism
    (JS `readdirSync` order is unspecified); ties in `rank_skills` keep
    this order because Python's sort is stable, as JS's is.
    """
    skills: list[Skill] = []
    for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        skill = load_skill_dir(entry)
        if skill is not None:
            skills.append(skill)
    return skills


def load_cases(cases_dir: Path) -> list[CaseFile]:
    """`*.json` case files; a missing directory yields no cases (JS:207-220)."""
    if not cases_dir.is_dir():
        return []
    cases: list[CaseFile] = []
    for path in sorted(cases_dir.glob("*.json"), key=lambda p: p.name):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # ValueError covers JSONDecodeError
            cases.append(CaseFile(file=path.name, parse_error=str(exc)))
        else:
            cases.append(CaseFile(file=path.name, data=data))
    return cases


def resolve_fixture_path(root: Path, rel: str) -> Path:
    """Workspace-escape guard, ported from JS:222-233."""
    if Path(rel).is_absolute():
        raise ValueError(f"fixture path must be relative: {rel}")
    resolved_root = root.resolve()
    resolved_path = (resolved_root / rel).resolve()
    if resolved_path == resolved_root or resolved_root not in resolved_path.parents:
        raise ValueError(f"fixture path escapes workspace: {rel}")
    return resolved_path


def _behavioral_kind(ev: dict) -> str:
    kind = ev.get("kind")
    if isinstance(kind, (dict, list)):
        return json.dumps(kind)
    return str(kind or "execution")


def _valid_behavioral_shape(ev: dict) -> bool:
    expectations = ev.get("expectations")
    return (
        type(ev.get("id")) is int
        and isinstance(ev.get("prompt"), str)
        and isinstance(ev.get("expected_output"), str)
        and isinstance(expectations, list)
        and bool(expectations)
        and all(isinstance(item, str) and item.strip() for item in expectations)
    )


def duplicate_eval_ids(evals: list) -> list:
    """Ported from JS:235-243 (order of first repeat)."""
    seen: set = set()
    duplicates: list = []
    for ev in evals:
        ev_id = ev.get("id") if isinstance(ev, dict) else None
        try:
            if ev_id in seen and ev_id not in duplicates:
                duplicates.append(ev_id)
            seen.add(ev_id)
        except TypeError:  # unhashable id value: schema check reports it
            continue
    return duplicates


def _js_str(value: object) -> str:
    return "undefined" if value is None else str(value)


def _index_of(ranking: list[tuple[str, float]], name: str) -> int:
    for index, (candidate, _score) in enumerate(ranking):
        if candidate == name:
            return index
    return -1


def _fmt_pct_number(value: float) -> str:
    # JS Number -> string for the values this CLI accepts (60.0 -> "60").
    return f"{value:g}"


def run_deterministic(
    skills: list[Skill],
    cases: list[CaseFile],
    fixtures_dir: Path,
    *,
    min_rank1: float | None = None,
    mode: str = "description",
    route_fn: Callable[[str], list[str]] | None = None,
    ratchet_gate: bool = False,
    log: Callable[[str], None] = print,
) -> Tier2Result:
    """Tier-2 gate (JS `runDeterministic`, :247-447). Pure except for `log`.

    `ratchet_gate` (DP-D7) reclassifies owner-annotation failures and
    individual positives missing `top_k` from errors to diagnostics; the
    rank-1 floor (`min_rank1`) and negative rank-1 violations stay errors.
    """
    result = Tier2Result()
    corpus = build_corpus(skills) if mode == "description" else Corpus()
    skill_names = {skill.name for skill in skills}

    def ranking_for(prompt: str) -> list[tuple[str, float]]:
        if mode == "route-intent":
            return rank_route_intent(prompt, route_fn=route_fn)
        return rank_skills(prompt, corpus)

    log(f"Running skill evals across {len(skills)} skills, {len(cases)} case files\n")

    # Coverage (JS:261-267).
    case_files = {case.file for case in cases}
    for skill in skills:
        if f"{skill.name}.json" not in case_files:
            log(f"  ✗  {skill.name}: no eval case file (evals/cases/{skill.name}.json)")
            result.errors += 1

    for case in cases:
        if case.parse_error is not None:
            log(f"  ✗  {case.file}: invalid JSON — {case.parse_error}")
            result.errors += 1
            continue
        data = case.data if isinstance(case.data, dict) else {}
        expected = case.file.removesuffix(".json")
        if data.get("skill_name") != expected:
            log(f'  ✗  {case.file}: skill_name "{_js_str(data.get("skill_name"))}" does not match filename')
            result.errors += 1
        if expected not in skill_names:
            log(f"  ✗  {case.file}: no such skill directory")
            result.errors += 1
            continue

        evals = data.get("evals") if isinstance(data.get("evals"), list) else []
        trigger = data.get("trigger") if isinstance(data.get("trigger"), dict) else {}
        positives_list = trigger.get("positive") if isinstance(trigger.get("positive"), list) else []
        negatives_list = trigger.get("negative") if isinstance(trigger.get("negative"), list) else []

        for dup_id in duplicate_eval_ids(evals):
            log(f"  ✗  {case.file}: duplicate behavioral eval id={_js_str(dup_id)}")
            result.errors += 1

        # Behavioral schema (JS:292-344).
        for raw_ev in evals:
            ev = raw_ev if isinstance(raw_ev, dict) else {}
            kind = _behavioral_kind(ev)
            fixture_required = kind != "dialogue"
            files_value = ev.get("files")
            has_files = (
                isinstance(files_value, list)
                and len(files_value) > 0
                and all(isinstance(item, str) for item in files_value)
            )
            ev_id = ev.get("id")
            if not _valid_behavioral_shape(ev):
                log(f"  ✗  {case.file}: eval id={_js_str(ev_id)} does not match evals.json schema")
                result.errors += 1
            if kind not in EVAL_KINDS:
                log(f'  ✗  {case.file}: eval id={_js_str(ev_id)} has unknown kind "{kind}"; use "execution" or "dialogue"')
                result.errors += 1
            if fixture_required and not has_files:
                log(f"  ✗  {case.file}: eval id={_js_str(ev_id)} needs a non-empty files[] fixture list")
                result.errors += 1
            elif "files" in ev and not isinstance(files_value, list):
                log(f"  ✗  {case.file}: eval id={_js_str(ev_id)} files must be an array of fixture paths")
                result.errors += 1
            elif isinstance(files_value, list) and not all(isinstance(item, str) for item in files_value):
                log(f"  ✗  {case.file}: eval id={_js_str(ev_id)} files must contain only string fixture paths")
                result.errors += 1
            elif has_files:
                for rel in files_value:
                    try:
                        fixture = resolve_fixture_path(fixtures_dir, rel)
                    except ValueError as exc:
                        log(f'  ✗  {case.file}: eval id={_js_str(ev_id)} has invalid fixture path "{rel}" — {exc}')
                        result.errors += 1
                        continue
                    if not fixture.exists():
                        log(f"  ✗  {case.file}: eval id={_js_str(ev_id)} fixture not found: {fixtures_dir}/{rel}")
                        result.errors += 1
            if fixture_required and ev.get("trust_level") == "provisional":
                log(f"  ✗  {case.file}: eval id={_js_str(ev_id)} is still provisional; add real fixtures before trusting it")
                result.errors += 1

        _check_positive_triggers(positives_list, expected, ranking_for, result, ratchet_gate, log)

        # Negative triggers (JS:378-408). Owner scoring needs the case
        # skill present in the ranking; in route-intent mode an unrouted
        # case skill (idx -1) can only fail via a zero-score owner.
        for raw_t in negatives_list:
            entry = raw_t if isinstance(raw_t, dict) else {}
            prompt = entry.get("prompt") if isinstance(entry.get("prompt"), str) else ""
            ranking = ranking_for(prompt)
            ok = True
            if ranking and ranking[0][0] == expected and ranking[0][1] > 0:
                log(f"  ✗  {expected}: ranked #1 for a negative prompt (over-broad description)")
                log(f'       "{prompt}"')
                result.errors += 1
                result.neg_rank1_violations += 1
                ok = False
            owner = entry.get("owner")
            if "owner" in entry and (not isinstance(owner, str) or not owner.strip()):
                log(f"  ✗  {case.file}: invalid owner (expected a nonempty skill name)")
                result.errors += 1
                continue
            if owner:
                if owner not in skill_names:
                    log(f'  ✗  {case.file}: negative declares unknown owner "{owner}"')
                    if ratchet_gate:
                        result.diagnostics += 1
                    else:
                        result.errors += 1
                        ok = False
                else:
                    owner_idx = _index_of(ranking, owner)
                    self_idx = _index_of(ranking, expected)
                    owner_score = ranking[owner_idx][1] if owner_idx >= 0 else 0.0
                    if owner_score == 0 or (self_idx >= 0 and owner_idx > self_idx):
                        log(f"  ✗  {expected}: declared owner {owner} does not outrank it for negative prompt")
                        log(f'       "{prompt}" (owner #{owner_idx + 1} @ {owner_score:.2f}, self #{self_idx + 1})')
                        if ratchet_gate:
                            result.diagnostics += 1
                        else:
                            result.errors += 1
                            ok = False
            if ok:
                result.passed += 1

        # Required minimums (JS:410-417).
        if len(positives_list) < MIN_POSITIVE or len(negatives_list) < MIN_NEGATIVE or len(evals) < MIN_EVALS:
            log(
                f"  ✗  {expected}: below required minimums "
                f"({len(positives_list)} positive/{len(negatives_list)} negative/{len(evals)} behavioral; "
                f"need {MIN_POSITIVE}/{MIN_NEGATIVE}/{MIN_EVALS})"
            )
            result.errors += 1

    # Routing collisions across the description catalog (JS:420-435).
    if mode == "description":
        names = list(corpus.docs)
        vectors = {name: _vec(corpus.docs[name], corpus.idf) for name in names}
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                sim = cosine(vectors[names[i]], vectors[names[j]])
                if sim >= COLLISION_ERROR:
                    log(f"  ✗  collision: {names[i]} ↔ {names[j]} descriptions {(sim * 100):.0f}% similar")
                    result.errors += 1
                elif sim >= COLLISION_WARN:
                    log(f"  ⚠  overlap: {names[i]} ↔ {names[j]} descriptions {(sim * 100):.0f}% similar")
                    result.warnings += 1

    # Rank-1 ratchet (JS:437-442). No floor unless the caller passes one.
    rank1_rate = (result.rank1 / result.positives) * 100 if result.positives else 0.0
    rate_display = f"{rank1_rate:.0f}" if result.positives else "n/a"
    if min_rank1 is not None and (not result.positives or rank1_rate < min_rank1):
        log(f"  ✗  trigger rank-1 rate {rate_display}% is below required {_fmt_pct_number(min_rank1)}%")
        result.errors += 1

    if ratchet_gate:
        floor = _fmt_pct_number(min_rank1) if min_rank1 is not None else "none"
        log(f"ratchet-gate (DP-D7): rank1={result.rank1}/{result.positives} floor_pct={floor} "
            f"neg_rank1_violations={result.neg_rank1_violations} diagnostics={result.diagnostics} "
            f"(owner/top_k diagnostics are informational, not gate errors)")

    log(f"\n{result.passed} checks passed — {result.errors} error(s), {result.warnings} warning(s)")
    log(f"trigger rank-1 rate: {rate_display}% ({result.rank1}/{result.positives} positive prompts rank their skill first)")
    log("FAILED" if result.errors else "PASSED")
    return result


def _check_positive_triggers(entries: list, skill: str, ranking_for: Callable,
                             result: Tier2Result, ratchet_gate: bool, log: Callable) -> None:
    for raw in entries:
        entry = raw if isinstance(raw, dict) else {}
        prompt = entry.get("prompt") if isinstance(entry.get("prompt"), str) else ""
        result.positives += 1
        top_k = entry.get("top_k", 3)
        if type(top_k) is not int or top_k < 1:
            log(f"  ✗  {skill}: invalid top_k (expected a positive integer)")
            result.errors += 1
            continue
        ranking = ranking_for(prompt)
        idx = _index_of(ranking, skill)
        hit_score = ranking[idx][1] if idx >= 0 else 0.0
        if 0 <= idx < top_k and hit_score > 0:
            result.passed += 1
            if idx == 0:
                result.rank1 += 1
            else:
                log(f"  ·  {skill}: positive prompt ranked #{idx + 1}, inside top {top_k} but not first, so it counts against the rank-1 rate")
                log(f'       "{prompt}"')
                log(f"       #1: {ranking[0][0]} ({ranking[0][1]:.3f}) vs {hit_score:.3f}")
            continue
        if idx < 0 or hit_score == 0:
            log(f"  ✗  {skill}: description shares no vocabulary with a prompt users would say")
            log(f'       "{prompt}"')
        else:
            top = [(name, score) for name, score in ranking if score > 0][:3]
            log(f"  ✗  {skill}: positive prompt ranked #{idx + 1} (need top {top_k})")
            log(f'       "{prompt}"')
            log(f"       top 3: {', '.join(f'{name} ({score:.2f})' for name, score in top)}")
        if ratchet_gate:
            result.diagnostics += 1
        else:
            result.errors += 1


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(64 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _entry_mode(path: Path) -> int:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"linked resource is not allowed: {path}")
    return info.st_mode


def _copy_verified_tree(source: Path, destination: Path) -> dict[str, str]:
    """Copy regular files only, preserving relative names and executable modes."""
    manifest = {}

    def copy(src: Path, dest: Path) -> None:
        mode = _entry_mode(src)
        if stat.S_ISDIR(mode):
            dest.mkdir()
            for entry in sorted(src.iterdir()):
                copy(entry, dest / entry.name)
            return
        if not stat.S_ISREG(mode):
            raise ValueError(f"unsupported resource type: {src}")
        digest = _sha256_file(src)
        shutil.copy(src, dest)
        if digest != _sha256_file(dest):
            raise OSError(f"copy differs from source: {src}")
        manifest[dest.relative_to(destination).as_posix()] = digest

    if _is_within(destination.resolve(), source.resolve()):
        raise ValueError("copy destination lies inside source")
    copy(source, destination)
    return manifest


@dataclass(frozen=True)
class ResourceCatalog:
    skills: Path
    extras: tuple[Path, ...] = ()

    def stage(self, name: str, root: Path) -> dict[str, str]:
        """Stage one Hermes skill, including its owner-local flattened references."""
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError(f"invalid skill name: {name}")
        _entry_mode(self.skills)
        candidates = [p for p in (self.skills / name, *self.extras) if p.name == name and p.exists()]
        if len(candidates) != 1:
            raise ValueError(f"expected exactly one skill directory for {name}")
        source = candidates[0]
        _entry_mode(source.parent)
        _entry_mode(source)
        prefix = f"skills/{name}"
        destination = root / prefix
        destination.parent.mkdir(parents=True)
        files = _copy_verified_tree(source, destination)
        if "SKILL.md" not in files:
            raise ValueError(f"missing SKILL.md for {name}")
        frontmatter = parse_frontmatter((destination / "SKILL.md").read_text(encoding="utf-8-sig"))
        if not frontmatter or frontmatter.get("name") != name:
            raise ValueError(f"skill identity mismatch for {name}")
        return {f"{prefix}/{rel}": digest for rel, digest in files.items()}


def _validate_eval_for_plan(
    ev: dict,
    fixtures_dir: Path,
) -> tuple[list[str], str, list[str], int, set[str]]:
    """DP-D4 schema/resolve checks for one evals[] entry.

    Mirrors the Tier-2 behavioral schema (JS:292-344): integer id (bool
    rejected), string prompt/expected_output, non-empty string
    expectations, kind in {execution, dialogue} with absent (or falsy, as
    in JS `ev.kind || 'execution'`) defaulting to execution, execution
    requiring a non-empty files[] list, files[] entries relative and
    resolvable under the fixtures root, provisional execution rejected.
    Returns (reasons, kind_label, valid_files, expectation_count, resolved).
    """
    reasons: list[str] = []
    kind_label = _behavioral_kind(ev)
    expectations = ev.get("expectations")
    expectation_count = len(expectations) if isinstance(expectations, list) else 0
    if not _valid_behavioral_shape(ev):
        reasons.append("does not match evals.json schema")
    if kind_label not in EVAL_KINDS:
        reasons.append(f'unknown kind "{kind_label}"; use "execution" or "dialogue"')
    files_value = ev.get("files")
    files_ok = isinstance(files_value, list) and all(
        isinstance(item, str) for item in files_value
    )
    files: list[str] = list(files_value) if files_ok else []
    if "files" in ev and not files_ok:
        reasons.append("files must be an array of string fixture paths")
    elif kind_label != "dialogue" and not files:
        reasons.append("needs a non-empty files[] fixture list")
    if kind_label != "dialogue" and ev.get("trust_level") == "provisional":
        reasons.append("is still provisional; add real fixtures before trusting it")
    resolved: set[str] = set()
    for rel in files:
        try:
            fixture = resolve_fixture_path(fixtures_dir, rel)
        except ValueError as exc:
            reasons.append(f'invalid fixture path "{rel}" — {exc}')
            continue
        if not fixture.exists():
            reasons.append(f"fixture not found: {rel}")
            continue
        resolved.add(rel)
    return reasons, str(kind_label), files, expectation_count, resolved


def _materialize_files(fixtures_dir: Path, workspace: Path, files: list[str]) -> int:
    """Copy each files[] entry (file or directory tree) into workspace.

    Every copied file is verified byte-identical to its fixture by
    SHA-256. Raises OSError/ValueError on the first failure; the caller
    reports the whole eval as failed and continues with the next case.
    """
    copied_files = 0
    for rel in files:
        src = resolve_fixture_path(fixtures_dir, rel)
        if not src.exists():
            raise FileNotFoundError(f"fixture not found: {rel}")
        dest = resolve_fixture_path(workspace, rel)
        if dest.exists():
            raise FileExistsError(f"fixture destination already exists in workspace: {rel}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            copied_files += len(_copy_verified_tree(src, dest))
        elif src.is_file():
            shutil.copyfile(src, dest)
            if _sha256_file(dest) != _sha256_file(src):
                raise OSError(f"materialized copy differs from fixture: {rel}")
            copied_files += 1
        else:
            raise OSError(f"fixture is neither file nor directory: {rel}")
    return copied_files


def initialize_fixture_git(workspace: Path, files: list[str]) -> None:
    """Prepare the disposable execution fixture before exposing it to a runner."""
    if _is_within(workspace.resolve(), REPO_ROOT) or any(workspace.rglob(".git")):
        raise ValueError("expected a fresh fixture workspace outside the checkout")
    setup_dirs = {}
    for rel in files:
        target = resolve_fixture_path(workspace, rel)
        project = target if target.is_dir() else target.parent
        setup_dirs[project / ".eval"] = None
    patches = []
    for setup in setup_dirs:
        if not setup.exists():
            continue
        patch = setup / "working-tree.patch"
        if patch.exists():
            patches.append(patch.read_bytes())
        shutil.rmtree(setup)

    # Do not inherit an index, repository, global hooks or filters from the caller.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")

    def git(*args: str, data: bytes = b"") -> None:
        try:
            result = subprocess.run(["git", *args], cwd=workspace, env=env, input=data,
                                    capture_output=True, check=False, timeout=30)
        except subprocess.TimeoutExpired as exc:
            raise OSError(f"git {args[0]} timed out") from exc
        if result.returncode:
            raise OSError(f"git {args[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")

    git("init", "--quiet", "--template=")
    for key, value in {
        "core.autocrlf": "false", "core.hooksPath": ".git/disabled-hooks",
        "commit.gpgsign": "false", "user.name": "Skill Eval",
        "user.email": "skill-eval@example.invalid",
    }.items():
        git("config", "--local", key, value)
    git("add", "--all")
    git("commit", "--quiet", "-m", "fixture baseline")
    for data in patches:
        git("apply", "--whitespace=nowarn", "-", data=data)


@dataclass(frozen=True)
class PreparedBehavioralCase:
    workspace: Path
    resource_root: Path | None
    staged: dict[str, str]
    copied_fixtures: int


def prepare_behavioral_case(
    root: Path, name: str, kind: str, files: list[str], fixtures_dir: Path,
    resources: ResourceCatalog | None,
) -> PreparedBehavioralCase:
    """Prepare one case in the caller-owned disposable directory."""
    workspace = root / "workspace"
    workspace.mkdir(parents=True)
    resource_root = root / "resources" if resources is not None else None
    staged = resources.stage(name, resource_root) if resources is not None else {}
    copied = _materialize_files(fixtures_dir, workspace, files)
    if resources is not None and kind == "execution":
        initialize_fixture_git(workspace, files)
    return PreparedBehavioralCase(workspace, resource_root, staged, copied)


@dataclass(frozen=True)
class BehavioralProcess:
    status: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    deadline_outcome: str | None = None


def _diagnostic_text(data: bytes | None) -> str:
    return (data or b"").decode("utf-8", errors="replace")


def run_behavioral_process(argv: list[str], workspace: Path, env: dict[str, str],
                           prompt: str, *, timeout: float, native_deadline: bool = False) -> BehavioralProcess:
    try:
        run = subprocess.run(argv, cwd=workspace, env=env, input=prompt.encode("utf-8"),
                             capture_output=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        return BehavioralProcess("timeout", _diagnostic_text(exc.output), _diagnostic_text(exc.stderr))
    except OSError as exc:
        return BehavioralProcess("start-error", stderr=str(exc))
    stderr = _diagnostic_text(run.stderr)
    if native_deadline and run.returncode == 124:
        try:
            stdout = run.stdout.decode("utf-8")
            outcome = _load_graders_module().native_deadline_outcome(stdout)
        except ValueError:  # invalid UTF-8 or JSONL: preserve diagnostics, not a native verdict
            pass
        else:
            if outcome is not None:
                return BehavioralProcess("turn-deadline", stdout, stderr, 124, outcome)
    if run.returncode:
        return BehavioralProcess("exit-error", _diagnostic_text(run.stdout), stderr, run.returncode)
    try:
        stdout = run.stdout.decode("utf-8")
    except UnicodeError:
        return BehavioralProcess("invalid-trace", _diagnostic_text(run.stdout), stderr, 0)
    return BehavioralProcess("exited", stdout, stderr, 0)


def _validate_native_executor_argv(argv: object) -> list[str]:
    """Validate custom/default native executor argv; unconditionally forbid --yolo."""
    if not isinstance(argv, list) or not argv or not all(isinstance(tok, str) and tok for tok in argv):
        raise ValueError("executor command must be a non-empty JSON list of strings")
    for tok in argv:
        if tok == "--yolo" or tok.startswith("--yolo="):
            raise ValueError("native behavioral executor forbids --yolo")
    return list(argv)


def _parse_allow_tools(raw: str | None) -> list[str]:
    """Parse explicit comma-separated toolset allowlist; refuse wildcards/unsafe tokens."""
    if raw is None or not raw.strip():
        return []
    allowed: list[str] = []
    for part in raw.split(","):
        token = part.strip()
        if not token or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", token):
            raise ValueError(f"invalid tool allowlist entry: {part!r}")
        if token not in allowed:
            allowed.append(token)
    return allowed


def _select_native_cases(
    cases_dir: Path,
    fixtures_dir: Path,
    skill_arg: str,
    eval_id: int | None,
) -> list[tuple[str, dict, str, list[str]]]:
    """Resolve one case, one skill's cases, or all behavioral cases with strict validation."""
    selected: list[tuple[str, dict, str, list[str]]] = []
    if skill_arg == "all":
        if eval_id is not None:
            raise ValueError("--native-eval cannot be combined with --native-skill all")
        loaded = load_cases(cases_dir)
        if not loaded:
            raise ValueError("no case files found in cases directory")
        for cf in loaded:
            if cf.parse_error is not None:
                raise ValueError(f"{cf.file}: invalid JSON — {cf.parse_error}")
            stem = cf.file.removesuffix(".json")
            data = cf.data if isinstance(cf.data, dict) else {}
            if data.get("skill_name") != stem:
                raise ValueError(f"{cf.file}: skill_name does not match filename")
            evals = data.get("evals")
            if not isinstance(evals, list):
                raise ValueError(f"{cf.file}: evals must be a list")
            dups = duplicate_eval_ids(evals)
            if dups:
                raise ValueError(f"{cf.file}: duplicate eval id(s): {dups}")
            for raw_ev in evals:
                ev = raw_ev if isinstance(raw_ev, dict) else {}
                errs, kind, files, _, _ = _validate_eval_for_plan(ev, fixtures_dir)
                if errs:
                    raise ValueError(f"{cf.file} eval {ev.get('id')}: {'; '.join(errs)}")
                selected.append((stem, ev, kind, files))
        if not selected:
            raise ValueError("no behavioral evals selected")
        return selected

    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill_arg):
        raise ValueError("invalid native skill name")
    case = json.loads((cases_dir / f"{skill_arg}.json").read_bytes())
    evals = case.get("evals")
    if case.get("skill_name") != skill_arg or not isinstance(evals, list):
        raise ValueError("invalid case file or skill_name mismatch")
    dups = duplicate_eval_ids(evals)
    if dups:
        raise ValueError(f"duplicate behavioral eval id(s): {', '.join(str(x) for x in dups)}")
    if eval_id is not None:
        matches = [ev for ev in evals if isinstance(ev, dict)
                   and type(ev.get("id")) is int and ev["id"] == eval_id]
        if len(matches) != 1:
            raise ValueError("expected exactly one matching behavioral case")
        candidates = matches
    else:
        candidates = [ev for ev in evals if isinstance(ev, dict)]
    for ev in candidates:
        errs, kind, files, _, _ = _validate_eval_for_plan(ev, fixtures_dir)
        if errs:
            raise ValueError("; ".join(errs))
        selected.append((skill_arg, ev, kind, files))
    if not selected:
        raise ValueError("no behavioral evals selected")
    return selected


def _save_native_outcome(
    base: Path,
    name: str,
    ev: dict,
    skill_text: str,
    staged: dict[str, str],
    allow_tools: list[str],
    process: BehavioralProcess,
) -> str:
    """Save append-only receipt for every outcome; write .record.json ONLY on complete."""
    graders = _load_graders_module()
    receipt: dict[str, object] = {
        "status": process.status,
        "stdout": process.stdout,
        "stderr": process.stderr,
        "exit_code": process.exit_code,
        "skill_name": name,
        "eval_id": ev["id"],
        "mode": "native-executor",
        "allow_tools": list(allow_tools),
    }
    if process.deadline_outcome is not None:
        receipt["deadline_outcome"] = process.deadline_outcome
    if process.status == "exited":
        try:
            transcript = graders.native_transcript(process.stdout)
        except ValueError as exc:
            receipt.update(status="invalid-trace", detail=str(exc))
        else:
            model = graders.extract_model_from_trace(process.stdout) or "native-executor"
            try:
                record = graders.save_record(base, {
                    "skill_name": name,
                    "skill_text": skill_text,
                    "eval": ev,
                    "trace": process.stdout,
                    "run": {"executor_model": model, "allow_tools": list(allow_tools)},
                    "staged": [{"path": p, "sha256": d} for p, d in staged.items()],
                })
            except (OSError, ValueError) as exc:
                receipt.update(status="record-error", detail=str(exc))
            else:
                receipt.update(status="complete", transcript=transcript, record=record.name)
    path = graders.save_execution_receipt(base, receipt)
    status = str(receipt["status"])
    print(f"{status}: {path}")
    return status


def _run_native_executor(args: argparse.Namespace) -> int:
    """Run one or all behavioral cases in isolated temp homes with strict outcome accounting."""
    if not math.isfinite(args.turn_timeout) or args.turn_timeout <= 0:
        raise ValueError("--turn-timeout must be a positive finite number")
    if not math.isfinite(args.watchdog_headroom) or args.watchdog_headroom < 1.0:
        raise ValueError("--watchdog-headroom must be >= 1.0")
    output = args.native_output.resolve(strict=True)
    if not output.is_dir() or _is_within(output, REPO_ROOT):
        raise ValueError("--native-output must be an existing directory outside the checkout")
    allow_tools = _parse_allow_tools(args.allow_tools)
    custom_cmd: list[str] | None = None
    if args.executor_cmd is not None:
        custom_cmd = _validate_native_executor_argv(json.loads(args.executor_cmd))

    selected = _select_native_cases(args.cases_dir, args.fixtures_dir, args.native_skill, args.native_eval)
    catalog = ResourceCatalog(args.skills_dir, tuple(args.extra_skill_dir))
    counts: Counter = Counter()
    watchdog_timeout = float(args.turn_timeout + args.watchdog_headroom)

    for name, ev, kind, files in selected:
        base = output / f"{name}.eval-{ev['id']}"
        with tempfile.TemporaryDirectory(prefix="agent-skills-native-") as tmp:
            root = Path(tmp).resolve()
            if _is_within(root, REPO_ROOT):
                raise ValueError("temporary directory must be outside the checkout")
            prepared = prepare_behavioral_case(root / "case", name, kind, files, args.fixtures_dir, catalog)
            skill_path = prepared.resource_root / "skills" / name / "SKILL.md"
            skill_text = skill_path.read_bytes().decode("utf-8")
            home = root / "home"
            home.mkdir(mode=0o700)
            catalog.stage(name, home)
            (home / "config.yaml").write_text(
                json.dumps({
                    "gateway": {"multiplex_profiles": False},
                    "auxiliary": {"title_generation": {"enabled": False}},
                    "platform_toolsets": {"cli": allow_tools},
                }),
                encoding="utf-8",
            )
            env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "PATHEXT") if k in os.environ}
            env.update(
                HOME=str(home), USERPROFILE=str(home), HERMES_HOME=str(home),
                PYTHONPATH=str(REPO_ROOT), PYTHONUTF8="1",
                TEMP=tmp, TMP=tmp, TMPDIR=tmp, HERMES_DISABLE_LAZY_INSTALLS="1",
            )
            if custom_cmd is not None:
                argv = _validate_native_executor_argv([
                    tok.format(skill=name, skill_path=str(skill_path), turn_timeout=str(args.turn_timeout))
                    for tok in custom_cmd
                ])
            else:
                argv = _validate_native_executor_argv([
                    sys.executable, "-m", "hermes_cli.main", "chat",
                    "--query-file", "-", "--format", "stream-json",
                    "--turn-timeout", str(args.turn_timeout), "--skills", name,
                ])
            process = run_behavioral_process(
                argv, prepared.workspace, env, ev["prompt"],
                timeout=watchdog_timeout, native_deadline=True,
            )
            status = _save_native_outcome(base, name, ev, skill_text, prepared.staged, allow_tools, process)
            counts[status] += 1

    print(json.dumps({"total": len(selected), "outcomes": dict(sorted(counts.items()))}))
    return 0 if counts.get("complete", 0) == len(selected) else 1


def _run_offline_fixture(args: argparse.Namespace) -> int:
    """Run one explicitly selected case with a trusted, local Python fixture."""
    name = args.fixture_skill
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError("invalid fixture skill name")
    script = args.fixture_executor.resolve(strict=True)
    output = args.fixture_output.resolve(strict=True)
    if not script.is_file() or not output.is_dir() or _is_within(output, REPO_ROOT):
        raise ValueError("fixture requires a Python script and an evidence directory outside the checkout")
    case = json.loads((args.cases_dir / f"{name}.json").read_bytes())
    evals = case.get("evals")
    if not isinstance(evals, list):
        raise ValueError("case evals must be a list")
    dups = duplicate_eval_ids(evals)
    if dups:
        raise ValueError(f"duplicate behavioral eval id(s): {', '.join(str(x) for x in dups)}")
    matches = [ev for ev in evals if isinstance(ev, dict)
               and type(ev.get("id")) is int and ev["id"] == args.fixture_eval]
    if case.get("skill_name") != name or len(matches) != 1:
        raise ValueError("expected exactly one matching fixture case")
    ev = matches[0]
    errors, kind, files, _, _ = _validate_eval_for_plan(ev, args.fixtures_dir)
    if errors:
        raise ValueError("; ".join(errors))
    catalog = ResourceCatalog(args.skills_dir, tuple(args.extra_skill_dir))
    base = output / f"{name}.eval-{ev['id']}"
    with tempfile.TemporaryDirectory(prefix="agent-skills-fixture-") as tmp:
        root = Path(tmp).resolve()
        if _is_within(root, REPO_ROOT):
            raise ValueError("fixture temporary directory must be outside the checkout")
        prepared = prepare_behavioral_case(root / "case", name, kind, files, args.fixtures_dir, catalog)
        skill = prepared.resource_root / "skills" / name / "SKILL.md"
        skill_text = skill.read_bytes().decode("utf-8")
        home = root / "home"
        home.mkdir()
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        env.update(HOME=str(home), USERPROFILE=str(home), HERMES_HOME=str(home),
                   TEMP=tmp, TMP=tmp, TMPDIR=tmp, HERMES_DISABLE_LAZY_INSTALLS="1")
        process = run_behavioral_process([sys.executable, "-I", "-X", "utf8", str(script), str(skill)],
                                         prepared.workspace, env, ev["prompt"], timeout=30)
        return _save_fixture_outcome(base, name, ev, skill_text, prepared.staged, process)


def _save_fixture_outcome(base: Path, name: str, ev: dict, skill_text: str, staged: dict[str, str],
                          process: BehavioralProcess) -> int:
    graders = _load_graders_module()
    receipt = {"status": process.status, "stdout": process.stdout,
               "stderr": process.stderr, "exit_code": process.exit_code,
               "skill_name": name, "eval_id": ev["id"], "mode": "offline-fixture"}
    if process.status == "exited":
        try:
            transcript = graders.native_transcript(process.stdout)
        except ValueError as exc:
            receipt.update(status="invalid-trace", detail=str(exc))
        else:
            try:
                record = graders.save_record(base, {
                    "skill_name": name, "skill_text": skill_text, "eval": ev,
                    "trace": process.stdout, "run": {"executor_model": "offline-fixture"},
                    "staged": [{"path": path, "sha256": digest} for path, digest in staged.items()],
                })
            except (OSError, ValueError) as exc:
                receipt.update(status="record-error", detail=str(exc))
            else:
                receipt.update(status="complete", transcript=transcript, record=record.name)
    path = graders.save_execution_receipt(base, receipt)
    print(f"{receipt['status']}: {path}")
    return int(receipt["status"] != "complete")


def run_behavioral_plan(
    cases: list[CaseFile],
    fixtures_dir: Path,
    *,
    expected_behavioral: int | None = None,
    expected_expectations: int | None = None,
    resources: ResourceCatalog | None = None,
    log: Callable[[str], None] = print,
) -> BehavioralPlanResult:
    """DP-D4 dry-run: schema + fixture materialization, no execution.

    For every behavioral eval (in case-file order), validates the schema,
    resolves files[] under fixtures_dir, and materializes the fixtures
    into a fresh per-eval workspace inside one TemporaryDirectory outside
    the checkout (removed on exit, so the checkout stays clean). Prints
    the per-skill plan (prompt + expectation count) per case and a
    `behavioral=<n> expectations=<n> fixtures_resolved=<unique>` summary.
    A case that fails validation or materialization is reported with its
    reason and counted in materialized_failed; the run continues.
    `expected_behavioral`/`expected_expectations` optionally lock the
    counts (the registered guard passes the canonical 42/161); the bare
    runner stays generic, like --min-rank1 carries no default baseline.
    """
    result = BehavioralPlanResult()
    resolved_refs: set[str] = set()
    log(f"Running behavioral plan (dry-run, no model execution) across {len(cases)} case files\n")

    with tempfile.TemporaryDirectory(prefix="agent-skills-behavioral-plan-") as tmp:
        temp_root = Path(tmp).resolve()
        if _is_within(temp_root, REPO_ROOT):
            log(f"  ✗  temporary workspace {temp_root} is inside the checkout; refusing to materialize there")
            result.errors += 1
        else:
            for case in cases:
                if case.parse_error is not None:
                    log(f"  ✗  {case.file}: invalid JSON — {case.parse_error}")
                    result.errors += 1
                    continue
                data = case.data if isinstance(case.data, dict) else {}
                stem = case.file.removesuffix(".json")
                skill_name_ok = data.get("skill_name") == stem
                if not skill_name_ok:
                    log(f'  ✗  {case.file}: skill_name "{_js_str(data.get("skill_name"))}" does not match filename')
                    result.errors += 1
                evals = data.get("evals")
                if not isinstance(evals, list):
                    log(f"  ✗  {case.file}: evals is not a list")
                    result.errors += 1
                    continue
                duplicate_ids = set(duplicate_eval_ids(evals))
                for raw_ev in evals:
                    ev = raw_ev if isinstance(raw_ev, dict) else {}
                    reasons, kind_label, files, exp_count, resolved = _validate_eval_for_plan(
                        ev, fixtures_dir
                    )
                    resolved_refs.update(resolved)
                    result.behavioral += 1
                    result.expectations += exp_count
                    ev_id = ev.get("id")
                    if not skill_name_ok:
                        reasons.insert(0, "skill_name does not match filename")
                    try:
                        is_duplicate = ev_id in duplicate_ids
                    except TypeError:  # unhashable id: schema check already reported it
                        is_duplicate = False
                    if is_duplicate:
                        reasons.append(f"duplicate behavioral eval id={_js_str(ev_id)}")
                    prompt = ev.get("prompt") if isinstance(ev.get("prompt"), str) else ""
                    prompt_line = " ".join(prompt.splitlines())
                    header = (
                        f"{stem} eval id={_js_str(ev_id)} kind={kind_label} "
                        f"expectations={exp_count} files={len(files)}"
                    )
                    if reasons:
                        log(f"  ✗  {header} materialized=FAILED — {'; '.join(reasons)}")
                        log(f'       "{prompt_line}"')
                        result.materialized_failed += 1
                        result.errors += len(reasons)
                        continue
                    try:
                        prepared = prepare_behavioral_case(
                            temp_root / str(result.behavioral), stem, kind_label, files,
                            fixtures_dir, resources,
                        )
                    except (OSError, ValueError) as exc:
                        log(f"  ✗  {header} materialized=FAILED — materialization failed: {exc}")
                        log(f'       "{prompt_line}"')
                        result.materialized_failed += 1
                        result.errors += 1
                        continue
                    result.materialized_ok += 1
                    resource_note = f" resources={len(prepared.staged)}" if resources is not None else ""
                    log(f"  ·  {header} materialized=ok ({prepared.copied_fixtures} file(s) copied+verified){resource_note}")
                    log(f'       "{prompt_line}"')

    result.fixtures_resolved = len(resolved_refs)
    if result.behavioral == 0:
        log("  ✗  no behavioral evals found in cases directory")
        result.errors += 1
    if expected_behavioral is not None and result.behavioral != expected_behavioral:
        log(f"  ✗  behavioral count {result.behavioral} != expected {expected_behavioral}")
        result.errors += 1
    if expected_expectations is not None and result.expectations != expected_expectations:
        log(f"  ✗  expectations count {result.expectations} != expected {expected_expectations}")
        result.errors += 1

    log(
        f"\nbehavioral={result.behavioral} expectations={result.expectations} "
        f"fixtures_resolved={result.fixtures_resolved} "
        f"materialized_ok={result.materialized_ok} materialized_failed={result.materialized_failed}"
    )
    log(f"{result.materialized_ok} behavioral case(s) materialized — {result.errors} error(s)")
    log("FAILED" if result.errors else "PASSED")
    return result


def _expected_count(value: str) -> int:
    """Non-negative integer domain check for the DP-D4 count locks."""
    text = value.strip()
    if not text.isdigit():
        raise argparse.ArgumentTypeError("--expected counts must be non-negative integers")
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("--expected counts must be non-negative integers") from None


def _min_rank1(value: str) -> float:
    """Domain check for --min-rank1; phrase kept from JS:848-849 (JS tests:765)."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("--min-rank1 must be a number from 0 to 100") from None
    if not value.strip() or not math.isfinite(parsed) or parsed < 0 or parsed > 100:
        raise argparse.ArgumentTypeError("--min-rank1 must be a number from 0 to 100")
    return parsed


def _configure_utf8_stdio() -> None:
    """Keep JS diagnostic glyphs (✗, ·, ⚠, ↔, —) printable on cp1252 consoles.

    Without this, printing a failure line to a piped Windows stdout raises
    UnicodeEncodeError mid-run and truncates the report. No-op where the
    stream cannot be reconfigured (e.g. replaced by a test double).
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass


def _load_graders_module():
    """Lazy import of the sibling grader harness (FW-AUD-F/G).

    Mirrors `_default_route_fn`: the script directory goes on sys.path,
    then `agent_skills_graders` is imported. Old modes never touch it,
    so a grader-module import failure cannot break them.
    """
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import agent_skills_graders

    return agent_skills_graders


def _classify_saved_expectations(cases_dir: Path) -> int:
    cases = load_cases(cases_dir)
    load_errors = [case for case in cases if case.parse_error is not None]
    if load_errors or not cases:
        for case in load_errors:
            print(f"  ✗  {case.file}: invalid JSON — {case.parse_error}")
        if not cases:
            print("  ✗  no case files found in cases directory")
        print("FAILED")
        return 1
    rows: list[tuple[str, object, str]] = []
    for case in cases:
        data = case.data if isinstance(case.data, dict) else {}
        stem = case.file.removesuffix(".json")
        evals = data.get("evals") if isinstance(data.get("evals"), list) else []
        for raw_ev in evals:
            ev = raw_ev if isinstance(raw_ev, dict) else {}
            expectations = ev.get("expectations") if isinstance(ev.get("expectations"), list) else []
            rows.extend((stem, ev.get("id"), text) for text in expectations if isinstance(text, str))
    _load_graders_module().classify_expectations(rows)
    return 0


def _reject_duplicate_options(
    argv: list[str] | None,
    parser: argparse.ArgumentParser,
    repeatable: frozenset[str] = frozenset(),
) -> None:
    """Reject repeated singleton CLI options before parsing/loading (U25 K1)."""
    raw = sys.argv[1:] if argv is None else list(argv)
    seen: set[str] = set()
    idx = 0
    while idx < len(raw):
        tok = raw[idx]
        if tok == "--":
            break
        if tok.startswith("--"):
            flag, sep, _ = tok.partition("=")
            action = parser._option_string_actions.get(flag)
            if action is not None:
                if flag not in repeatable and flag in seen:
                    parser.error(f"Duplicate option: {flag}")
                seen.add(flag)
                if not sep and action.nargs != 0:
                    idx += 2
                    continue
        idx += 1


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description=(
            "Tier-2 deterministic agent-skills eval runner (DP-D1): positive prompts "
            "must rank their skill within top_k, negatives must not rank it #1, "
            "description collisions at/above 0.75 cosine fail, and --min-rank1 "
            "ratchets the rank-1 rate. No default baseline in DP-D1. "
            "DP-D4 --behavioral-plan dry-runs behavioral fixture materialization "
            "without any model execution."
        )
    )
    parser.add_argument(
        "--cases-dir",
        required=True,
        type=Path,
        help="Directory of <skill>.json case files (given as argument per DP-D1).",
    )
    parser.add_argument(
        "--skills-dir",
        type=Path,
        default=REPO_ROOT / "skills" / "agent-skills",
        help="Skill catalog root holding <name>/SKILL.md (default: skills/agent-skills).",
    )
    parser.add_argument(
        "--extra-skill-dir",
        type=Path,
        action="append",
        default=[],
        metavar="DIR",
        help="Additional single-skill directory holding SKILL.md directly, merged "
             "into the catalog after --skills-dir (repeatable; DP-D7 composite "
             "catalog: the merged test-driven-development skill). A directory "
             "without a readable SKILL.md name/description, or a duplicate "
             "skill name, fails the run.",
    )
    parser.add_argument(
        "--ratchet-gate",
        action="store_true",
        help="DP-D7 promoted-lane classification: owner-annotation failures and "
             "positives missing top_k are diagnostics, not errors; negative "
             "rank-1 violations and the --min-rank1 floor stay errors. "
             "Ignored with --behavioral-plan.",
    )
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=REPO_ROOT / "evals" / "agent-skills" / "fixtures",
        help="Root that behavioral files[] entries resolve under (default: evals/agent-skills/fixtures).",
    )
    parser.add_argument(
        "--mode",
        choices=("description", "route-intent"),
        default="description",
        help="description = TF-IDF over descriptions (gated semantics); "
             "route-intent = route_intent() order (CI gate since FIX-7/GAS-P17; "
             "interface only in DP-D1).",
    )
    parser.add_argument(
        "--min-rank1",
        type=_min_rank1,
        default=None,
        metavar="PCT",
        help="Fail when the rank-1 rate is below PCT (0-100). Unset = no floor (DP-D3 measures the D baseline).",
    )
    parser.add_argument(
        "--behavioral-plan",
        action="store_true",
        help="DP-D4 dry-run: validate behavioral schema, materialize files[] into a "
             "temporary workspace outside the checkout, verify copies, print the "
             "per-skill plan. No model/host execution; ignores --mode/--min-rank1 "
              "and only loads skill resources if --stage-resources is supplied.",
    )
    parser.add_argument("--stage-resources", action="store_true",
                        help="With --behavioral-plan, isolate and hash each case's skill resources.")
    parser.add_argument("--fixture-executor", type=Path, help="Run a trusted local Python fixture, not a model.")
    parser.add_argument("--fixture-skill")
    parser.add_argument("--fixture-eval", type=int)
    parser.add_argument("--fixture-output", type=Path, help="Existing private evidence directory outside checkout.")
    parser.add_argument(
        "--native-executor",
        action="store_true",
        help="Run isolated native behavioral execution (opt-in; never passes --yolo).",
    )
    parser.add_argument("--native-skill", help="Skill name or 'all' for --native-executor.")
    parser.add_argument("--native-eval", type=int, help="Optional single eval id for --native-executor.")
    parser.add_argument("--native-output", type=Path, help="Private evidence directory outside checkout.")
    parser.add_argument("--turn-timeout", type=float, default=30.0, help="Native turn timeout in seconds.")
    parser.add_argument("--watchdog-headroom", type=float, default=15.0, help="Watchdog headroom in seconds.")
    parser.add_argument("--allow-tools", default="", help="Comma-separated toolset allowlist (default: empty).")
    parser.add_argument("--executor-cmd", help="Optional JSON argv list overriding default hermes chat command.")
    parser.add_argument(
        "--expected-behavioral",
        type=_expected_count,
        default=None,
        metavar="N",
        help="With --behavioral-plan: fail unless exactly N behavioral evals are found "
             "(registered guard passes the canonical 42). Unset = no lock.",
    )
    parser.add_argument(
        "--expected-expectations",
        type=_expected_count,
        default=None,
        metavar="N",
        help="With --behavioral-plan: fail unless exactly N expectations are found "
             "(registered guard passes the canonical 161). Unset = no lock.",
    )
    parser.add_argument(
        "--transcript",
        type=Path,
        default=None,
        metavar="FILE",
        help="FW-AUD-F/G grader harness: JSON transcript fixture "
             "({arm, tool_calls[{tool,input}], output}) to grade. Requires "
             "--graders-dir; cannot combine with --behavioral-plan or "
             "--classify-expectations. No model execution.",
    )
    parser.add_argument(
        "--graders-dir",
        type=Path,
        default=None,
        metavar="DIR",
        help="Directory of grader specs (.md FW frontmatter or .json) for "
             "--transcript mode. tool_used/regex are executed; llm graders "
             "are reported SKIPPED-MODEL.",
    )
    parser.add_argument(
        "--classify-expectations",
        action="store_true",
        help="Print the explicit potential map of --cases-dir expectations: "
             "deterministic-tool vs deterministic-text-key vs model-graded "
             "(161 on the imported tree). Diagnostic-informational; no "
             "expectation is auto-converted. Cannot combine with "
             "--behavioral-plan or --transcript.",
    )
    _reject_duplicate_options(argv, parser, repeatable=frozenset({"--extra-skill-dir"}))
    args = parser.parse_args(argv)

    fixture = (args.fixture_executor, args.fixture_skill, args.fixture_eval, args.fixture_output)
    native_flags = (args.native_executor, args.native_skill, args.native_eval, args.native_output, args.executor_cmd)
    if any(value not in (None, False) for value in native_flags):
        if (
            not args.native_executor or not args.native_skill or args.native_output is None
            or any(value is not None for value in fixture)
            or args.behavioral_plan or args.transcript or args.classify_expectations
        ):
            parser.error("--native-executor requires --native-skill and --native-output with no other mode")
        try:
            return _run_native_executor(args)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"Native behavioral execution could not be prepared: {exc}", file=sys.stderr)
            return 1
    if any(value is not None for value in fixture):
        if None in fixture or args.behavioral_plan or args.transcript or args.classify_expectations:
            parser.error("fixture execution needs all four fixture arguments and no other execution mode")
        try:
            return _run_offline_fixture(args)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"Fixture execution could not be prepared: {exc}", file=sys.stderr)
            return 1
    if args.behavioral_plan and args.min_rank1 is not None:
        parser.error("--behavioral-plan cannot be combined with --min-rank1")
    if args.stage_resources and not args.behavioral_plan:
        parser.error("--stage-resources requires --behavioral-plan")
    if args.transcript and args.behavioral_plan:
        parser.error("--transcript cannot be combined with --behavioral-plan")
    if args.transcript and args.classify_expectations:
        parser.error("--transcript cannot be combined with --classify-expectations")
    if args.classify_expectations and args.behavioral_plan:
        parser.error("--classify-expectations cannot be combined with --behavioral-plan")
    if args.transcript and not args.graders_dir:
        parser.error("--transcript requires --graders-dir")

    if args.classify_expectations:
        return _classify_saved_expectations(args.cases_dir)

    if args.transcript:
        graders = _load_graders_module()
        transcript, t_errors = graders.load_transcript(args.transcript)
        specs, g_errors = graders.load_graders(args.graders_dir)
        if transcript is None:
            for error in t_errors:
                print(f"  ✗  {error}", file=sys.stderr)
            return 1
        result = graders.run_grader_mode(specs, transcript, g_errors + t_errors)
        return 1 if result.errors else 0

    if args.behavioral_plan:
        cases = load_cases(args.cases_dir)
        result = run_behavioral_plan(
            cases,
            args.fixtures_dir,
            expected_behavioral=args.expected_behavioral,
            expected_expectations=args.expected_expectations,
            resources=ResourceCatalog(args.skills_dir, tuple(args.extra_skill_dir)) if args.stage_resources else None,
        )
        return 1 if result.errors else 0

    try:
        skills = load_skills(args.skills_dir)
    except OSError as exc:
        print(f"--skills-dir {args.skills_dir}: {exc}", file=sys.stderr)
        return 1
    for extra_dir in args.extra_skill_dir:
        try:
            extra = load_skill_dir(extra_dir)
        except OSError as exc:
            print(f"--extra-skill-dir {extra_dir}: {exc}", file=sys.stderr)
            return 1
        if extra is None:
            print(f"--extra-skill-dir {extra_dir}: no readable SKILL.md with name/description",
                  file=sys.stderr)
            return 1
        if any(skill.name == extra.name for skill in skills):
            print(f"--extra-skill-dir {extra_dir}: duplicate skill name {extra.name!r}", file=sys.stderr)
            return 1
        skills.append(extra)
    cases = load_cases(args.cases_dir)
    try:
        result = run_deterministic(
            skills,
            cases,
            args.fixtures_dir,
            min_rank1=args.min_rank1,
            mode=args.mode,
            ratchet_gate=args.ratchet_gate,
        )
    except ImportError as exc:  # route-intent surface unavailable: fail loud, never vacuous-pass
        print(f"--mode route-intent: {exc}", file=sys.stderr)
        return 1
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
