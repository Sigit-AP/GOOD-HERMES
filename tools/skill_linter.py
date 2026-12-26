"""Structural + convention linter for SKILL.md files.

The hard validator (``skill_manager_tool._validate_frontmatter``) blocks the
non-negotiables; this is the advisory companion encoding the CONTRIBUTING.md
"Skill authoring standards" a human reviewer would otherwise catch. Findings
never block by themselves — ``lint_skill`` returns ``LintFinding`` rows and the
caller decides. Frontmatter parsing is delegated to ``agent.skill_utils`` so
BOM handling and the prompt description budget stay in one place.
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import hermes_yaml
from ruamel.yaml.constructor import DuplicateKeyError

from agent.skill_utils import parse_frontmatter

# v0.23.3 and earlier gateways cache agent.skill_utils at boot without get_skill_desc_limit.
_skill_utils = importlib.import_module("agent.skill_utils")


def _default_skill_desc_limit() -> int:
    return getattr(_skill_utils, "SKILL_PROMPT_DESC_LIMIT", 60)


get_skill_desc_limit = getattr(_skill_utils, "get_skill_desc_limit", _default_skill_desc_limit)

# Shell utilities already wrapped as native tools; naming them in prose steers
# the model to a raw shell call. banned token -> native tool to name instead.
_SHELL_UTIL_TO_TOOL: dict[str, str] = {
    "grep": "search_files", "rg": "search_files", "cat": "read_file", "head": "read_file",
    "tail": "read_file", "sed": "patch", "awk": "patch",
    "find": "search_files (target='files')", "ls": "search_files (target='files')"}
_MARKETING_WORDS = (
    "powerful", "comprehensive", "seamless", "advanced", "cutting-edge", "state-of-the-art",
    "revolutionary", "robust")
# POSIX-only primitives that require ``platforms:`` when a bundled script uses
# them. Detected in scripts/, not in prose.
_POSIX_PRIMITIVES = (
    "fcntl",
    "termios",
    "os.setsid",  # windows-footgun: ok  (search-pattern string, not a call)
    "signal.SIGKILL",  # windows-footgun: ok  (search-pattern string, not a call)
    "osascript",
    "/proc/",
    "apt-get",
    "systemctl")
# Scaffolding files a skill should not ship (noise, not skill content).
_FORBIDDEN_FILES = ("README.md", "CHANGELOG.md", "install.sh", ".env", ".env.example", ".gitignore")
# --- Framework parity rules (C5 shadow; advisory WARNINGs only) ---
# Adapted from frameworks/agent-skills scripts/lib/skill-lint.js. These are
# measured in shadow mode first; promotion to a blocking walker is a separate
# slice (C6) and imports the rule ids defined here as the single source.
RULE_DESCRIPTION_TRIGGER = "description-trigger"
RULE_MISSING_REQUIRED_SECTION = "missing-required-section"
RULE_NON_SPEC_FRONTMATTER_KEY = "non-spec-frontmatter-key"
RULE_NON_KEBAB_CASE = "non-kebab-case"
RULE_EMPTY_SUBDIRECTORY = "empty-subdirectory"
RULE_SKILL_LINE_BUDGET = "skill-line-budget"
# Frontmatter/YAML and workflow-step parity with FW skill-lint.js.
RULE_MISSING_FRONTMATTER = "missing-frontmatter"
RULE_FRONTMATTER_YAML = "frontmatter-yaml"
RULE_WORKFLOW_STEP = "workflow-step-missing"
RULE_EXEMPTION_REFUSED = "exemption-refused"
# Persona shape (FIX-8, GAS-G15): D counterpart of FW ``lintPersona``
# (skill-lint.js:640-668) over ``persona-<name>.md`` files — frontmatter
# name must equal the persona name (file stem minus the ``persona-``
# prefix) with a description present, and ``## Composition`` must be the
# last section. Measured 0 violations over the 5 bundled personas, so
# the authoring walker promotes both rules to blocking (C6 pattern).
RULE_PERSONA_FRONTMATTER = "persona-frontmatter"
RULE_PERSONA_COMPOSITION = "persona-composition"

# FW skill-lint.js:37 — warning (not error) over the 500-line context budget.
_FW_MAX_SKILL_LINES = 500
# FW skill-lint.js:45-52 — the Agent Skills spec top-level keys.
FW_SPEC_FRONTMATTER_KEYS = frozenset({
    "name", "description", "license", "compatibility", "metadata", "allowed-tools"})
# D reconciliation: keys the D authoring walker hard-requires or accepts at top
# level (tests/skills/test_authoring_standards.py:84-91 requires name/description/
# version/author/license/platforms and accepts top-level tags). Flagging them
# would fire on 210/210 bundled skills by construction, so they are allowed
# alongside the FW spec keys; genuinely foreign keys still warn.
_D_TOP_LEVEL_FRONTMATTER_KEYS = frozenset({"version", "author", "platforms", "tags"})
_ALLOWED_TOP_LEVEL_FRONTMATTER_KEYS = FW_SPEC_FRONTMATTER_KEYS | _D_TOP_LEVEL_FRONTMATTER_KEYS
# FW skill-lint.js:56 — lowercase-hyphen-separated names.
_KEBAB_CASE_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# FW skill-lint.js:63-70 — a "use when/before/after/during" trigger, with
# negated clauses ("do not/don't/never use when ...") stripped before testing
# whether a positive trigger remains.
_DESCRIPTION_TRIGGER_RE = re.compile(
    r"\buse (?:this )?when\b|\buse (?:before|after|during)\b", re.IGNORECASE)
_DESCRIPTION_TRIGGER_NEGATE_RE = re.compile(
    r"\b(?:do not|don't|never) use (?:this )?(?:when|before|after|during)\b", re.IGNORECASE)
# FW skill-lint.js:75-81 — sections every standard SKILL.md must contain.
REQUIRED_SECTIONS = (
    "Overview", "When to Use", "Common Rationalizations", "Red Flags", "Verification")
# FW skill-lint.js:530-549 — a workflow advertising numbered steps must
# document each one in a ``### Step N:`` section. Same regex semantics as the
# source (\s spans newlines, so diagrams after a declared step may match).
_WORKFLOW_SECTION_RE = re.compile(
    r"^## The [^\n]+ Workflow\s*\r?\n([\s\S]*?)(?=^## |(?![\s\S]))", re.MULTILINE)
_WORKFLOW_DECLARED_RE = re.compile(
    r"^\s*(\d+)\.\s+[A-Z][A-Z -]*\s+\u2192", re.MULTILINE)
_WORKFLOW_DOCUMENTED_RE = re.compile(r"^### Step\s+(\d+):", re.MULTILINE)
# Skills intentionally exempt from required-section checks. Exemptions live
# HERE, not in skill frontmatter, so contributors cannot bypass the validator
# by editing their own skill file. Every entry must have a documented reason.
# (FW skill-lint.js:83-89, applied :512-528.)
SECTION_EXEMPT_SKILLS: dict[str, str] = {
    "using-agent-skills": (
        "Meta-skill — orchestrates other skills; When-to-Use and Verification are not applicable "
        "to a routing document."),
}
# incident-log-shape: at least this many PR/issue refs AND this density (per 1k chars of prose).
# Bare ``#`` refs are capped at 5 digits: a bare 6-digit token is indistinguishable
# from a numeric hex color (``#085041``) and palette tables false-positived
# (concept-diagrams). Explicit ``PR #``/``issue #`` forms keep the 6-digit range.
_INCIDENT_REF_MIN = 4
_INCIDENT_REF_PER_KCHAR = 0.5  # the 100k incident-log SKILL.md this targets sat at ~0.7
# references-sprawl: a skill carrying more reference files than this is hoarding per-session notes.
# Calibration: a deliberately curated large workflow skill sits near 50 topical files; the hoarding
# shape this catches was 443 one-per-session files.
_MAX_REFERENCE_FILES = 60
# oversized-body: SKILL.md is loaded whole by skill_view and then rides in context for every later
# call of the session, so body size is paid per turn, not once. The authoring standard is ~200 lines;
# this budget is ~3x that (bundled skills average ~20k chars). The hard cap in skill_manager_tool
# (100k) is a safety stop, not a target — agent-authored skills grew to sit right under it.
_BODY_SOFT_BUDGET_CHARS = 24_000

ERROR = "error"
WARNING = "warning"


@dataclass
class LintFinding:
    """A single lint result. ``severity`` is advisory metadata for the caller."""

    severity: str  # ERROR | WARNING
    rule: str
    message: str


def _err(rule: str, message: str) -> LintFinding:
    return LintFinding(ERROR, rule, message)


def _warn(rule: str, message: str) -> LintFinding:
    return LintFinding(WARNING, rule, message)

def _list_column(line: str, indent: int, items: list[int], previous_blank: bool) -> int:
    """Track list content columns, where a fence may start beyond column three."""
    if line.strip():
        item = re.match(r"^ *([-*+]|\d{1,9}[.)])( +|$)", line)
        if item and indent <= items[-1] + 3:
            while items[-1] > indent:
                items.pop()
            padding = len(item[2])
            if not 1 <= padding <= 4 or not line[item.end():].strip():
                padding = 1
            items.append(indent + len(item[1]) + padding)
        elif not indent or previous_blank:
            while items[-1] > indent:
                items.pop()
    return items[-1]


def _strip_code_blocks(content: str) -> str:
    """Preserve line positions; strip matching fences including nested list examples."""
    out: list[str] = []
    open_marker: Optional[str] = None
    open_len = 0
    items = [0]
    previous_blank = False
    column = 0
    for line in content.splitlines():
        expanded = line.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip(" "))
        if open_marker is not None:
            close = re.fullmatch(r" *(`{3,}|~{3,}) *", expanded)
            if close and indent <= column + 3 and close[1].startswith(open_marker * open_len):
                open_marker = None
            out.append("")
            continue
        column = _list_column(expanded, indent, items, previous_blank)
        previous_blank = not line.strip()
        start = re.match(r"^ *(`{3,}|~{3,})(.*)$", expanded)
        # CommonMark (as in FW): a backtick fence's info string may not
        # contain backticks — such a line is prose, not an opener.
        if start and indent <= column + 3 and not (start[1][0] == "`" and "`" in start[2]):
            open_marker = start.group(1)[0]
            open_len = len(start.group(1))
            out.append("")
            continue
        out.append(line)
    return "\n".join(out)


def _frontmatter_block(content: str) -> Optional[str]:
    """Return the YAML text of the leading frontmatter block, or None."""
    lines = content.removeprefix("\ufeff").splitlines()
    if not lines or lines[0].rstrip(" \t") != "---":
        return None
    for idx in range(1, len(lines)):
        if lines[idx].rstrip(" \t") == "---":
            return "\n".join(lines[1:idx])
    return None


def _frontmatter_yaml_finding(block: str) -> Optional[LintFinding]:
    """Validate the block with the shared safe YAML loader (FW #494 class)."""
    try:
        hermes_yaml.safe_load(block)
    except DuplicateKeyError:
        # FW deliberately does not report duplicate keys: YAML hosts accepted
        # them in the source measurement, and Hermes' permissive frontmatter
        # parser loads such skills via its line-split fallback.
        return None
    except hermes_yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        block_lines = block.splitlines()
        line_no = 2 + (mark.line if mark is not None else 0)
        line_no = max(2, min(line_no, 1 + len(block_lines)))
        problem = getattr(exc, "problem", None) or str(exc).splitlines()[0]
        return _err(
            RULE_FRONTMATTER_YAML,
            f"Frontmatter line {line_no} has invalid YAML: {problem} — a host parsing this "
            f"frontmatter rejects the whole file.")
    return None


def _workflow_findings(content: str) -> Iterator[LintFinding]:
    for section_match in _WORKFLOW_SECTION_RE.finditer(content):
        section = section_match.group(1)
        declared = [m.group(1) for m in _WORKFLOW_DECLARED_RE.finditer(section)]
        if len(declared) < 2:
            continue
        documented = {m.group(1) for m in _WORKFLOW_DOCUMENTED_RE.finditer(section)}
        for step in declared:
            if step not in documented:
                yield _warn(RULE_WORKFLOW_STEP,
                            f"Workflow declares Step {step} but has no matching process section.")


def _check_frontmatter(frontmatter: dict[str, Any], skill_dir: Optional[Path]) -> Iterator[LintFinding]:
    raw_name = frontmatter.get("name")
    name = str(raw_name).strip() if raw_name is not None else ""
    if not name:
        yield _err("missing-name", "Frontmatter missing required field: 'name'.")
    else:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
            yield _err("name-format", f"name '{name}' must be lowercase letters, digits, hyphens, "
                       f"and underscores only.")
        if skill_dir is not None and name != skill_dir.name:
            yield _err("name-dir-mismatch", f"frontmatter name '{name}' does not match directory "
                       f"'{skill_dir.name}'; they must be identical.")
    # Measure the raw authored value: extract_skill_description() already
    # truncates to the prompt budget, so it can never exceed the limit.
    raw_desc = frontmatter.get("description")
    desc = str(raw_desc).strip().strip("'\"") if raw_desc is not None else ""
    if not desc:
        yield _err("missing-description", "Frontmatter missing required field: 'description'.")
    else:
        limit = get_skill_desc_limit()
        if len(desc) > limit:
            yield _warn("description-length",
                        f"description is {len(desc)} chars; the skill index shows "
                        f"{limit} and clips the rest, losing routing "
                        f"signal. Keep it to one sentence.")
        hits = [w for w in _MARKETING_WORDS if re.search(rf"\b{re.escape(w)}\b", desc.lower())]
        if hits:
            yield _warn("description-marketing",
                        f"description contains marketing words {hits}; state the capability, not adjectives.")
        # C5(a): a description must say WHEN to use the skill. Negated clauses are
        # stripped first, so "Do not use when ..." alone does not count as a
        # trigger. Separate from the length cap above (D's 60-char prompt budget,
        # not the FW 1024 cap).
        if not _DESCRIPTION_TRIGGER_RE.search(_DESCRIPTION_TRIGGER_NEGATE_RE.sub("", desc)):
            yield _warn(RULE_DESCRIPTION_TRIGGER,
                        "description has no 'use when/before/after/during' trigger; "
                        "state when to use the skill, not only what it does.")
    # FW exemption guard: a skill cannot exempt itself in frontmatter. Only the
    # validator-owned allowlist grants the exemption; a self-claim fails loud
    # so a bypass attempt is visible even when the allowlist ignores it.
    identity = skill_dir.name if skill_dir is not None else name
    if frontmatter.get("type") == "meta" or frontmatter.get("exempt") == "sections":
        if identity not in SECTION_EXEMPT_SKILLS:
            yield _err(RULE_EXEMPTION_REFUSED,
                       f"frontmatter declares 'type: meta' or 'exempt: sections' but "
                       f"'{identity}' is not in the validator's SECTION_EXEMPT_SKILLS allowlist.")
    for key in ("version", "author", "license"):
        if key not in frontmatter:
            yield _warn("missing-metadata", f"frontmatter is missing '{key}'; every peer skill has it.")
    meta = frontmatter.get("metadata")
    hermes_meta = meta.get("hermes") if isinstance(meta, dict) else None
    if not isinstance(hermes_meta, dict):
        yield _warn("missing-metadata", "frontmatter is missing metadata.hermes.{tags, related_skills}.")
    elif "tags" not in hermes_meta:
        yield _warn("missing-metadata", "metadata.hermes.tags is missing.")
    author = str(frontmatter.get("author", ""))
    if author and author.strip().lower() in ("hermes", "agent", "hermes agent") and (
        author != "Hermes Agent"):
        yield _warn("author-caps", f"author '{author}' should be 'Hermes Agent' (proper caps) "
                    f"or a real contributor name.")
    platforms = frontmatter.get("platforms")
    if platforms:
        valid = {"linux", "macos", "windows", "darwin"}
        items = platforms if isinstance(platforms, list) else [platforms]
        bad = [p for p in items if str(p).lower() not in valid]
        if bad:
            yield _warn("platforms-value", f"platforms contains unrecognized value(s) {bad}; "
                        f"expected a subset of {sorted(valid)}.")
    # C5(c): only spec keys (FW list, plus D-required walker keys above) may
    # sit at the top level; vendor/runtime fields belong under metadata.
    for key in frontmatter:
        if key not in _ALLOWED_TOP_LEVEL_FRONTMATTER_KEYS:
            yield _warn(RULE_NON_SPEC_FRONTMATTER_KEY,
                        f"frontmatter key '{key}' is not an allowed top-level key "
                        f"({', '.join(sorted(_ALLOWED_TOP_LEVEL_FRONTMATTER_KEYS))}); "
                        f"put vendor or runtime fields under 'metadata'.")


def _check_body(body: str, skill_dir: Optional[Path], *, skill_name: Optional[str] = None,
                total_lines: Optional[int] = None) -> Iterator[LintFinding]:
    if len(body) > _BODY_SOFT_BUDGET_CHARS:
        yield _warn("oversized-body",
                    f"SKILL.md body is {len(body):,} chars (~{len(body) // 4:,} tokens); skill_view loads "
                    f"all of it and it stays in context for every later call of the session. Keep the "
                    f"always-on rules here (~200 lines) and move topic depth into references/<topic>.md, "
                    f"linked from the body.")
    # Only backtick-wrapped mentions in PROSE (not fenced code): bare words are too noisy.
    prose = _strip_code_blocks(body)
    for util, tool in _SHELL_UTIL_TO_TOOL.items():
        if re.search(rf"`{re.escape(util)}`", prose):
            yield _warn("shell-utility-reference",
                        f"prose references `{util}`; name the native tool `{tool}` instead.")
    # C5(b): FW required sections, one warning per missing section. The skill
    # identity is the directory name when known (FW dirName), else the
    # frontmatter name (create path before the file exists). Exempt skills
    # (SECTION_EXEMPT_SKILLS, validator-owned) skip the check entirely.
    # Supersedes the legacy single 'missing-section' check for When to Use.
    identity = skill_dir.name if skill_dir is not None else skill_name
    if identity not in SECTION_EXEMPT_SKILLS:
        for section in REQUIRED_SECTIONS:
            if not re.search(rf"^##\s+{re.escape(section)}\s*$", prose, re.MULTILINE):
                yield _warn(RULE_MISSING_REQUIRED_SECTION,
                            f"missing required section '## {section}'.")
    # C5(f): whole-file line budget (FW counts newlines in the full content).
    if total_lines is not None and total_lines > _FW_MAX_SKILL_LINES:
        yield _warn(RULE_SKILL_LINE_BUDGET,
                    f"SKILL.md is {total_lines} lines, over the {_FW_MAX_SKILL_LINES}-line "
                    f"context budget; move detail into a supporting file.")
    # Incident-log shape: a skill body dense in PR/issue numbers is narrating history instead of
    # stating rules. Threshold is per 1k chars so a long body with one citation is fine.
    refs = len(re.findall(r"(?<![\w/])#\d{3,5}\b|\b(?:PR|issue)\s*#?\d{3,6}\b", prose))
    if refs >= _INCIDENT_REF_MIN and refs / max(len(prose), 1) * 1000 >= _INCIDENT_REF_PER_KCHAR:
        yield _warn("incident-log-shape", f"{refs} PR/issue references in prose; write the generalizable "
                    "rule + why and drop the incident numbers — the rule must stand without the story.")
    if skill_dir is None:
        return
    # Dangling links. Only references/, templates/, assets/ are reliably skill-owned;
    # `scripts/` is excluded because dev skills legitimately cite repo-root scripts.
    # Two non-skill-owned shapes are skipped: cwd-relative runtime paths
    # (``./assets/…`` — user inputs/outputs, not bundle files) and write
    # templates whose placeholder continues past the token (``NN-ref-{slug}``).
    seen: set[str] = set()
    for match in re.finditer(r"(references|templates|assets)/[\w./-]+", body):
        rel = match.group(0)
        if rel in seen or "*" in rel or rel.endswith("/"):  # dupes, placeholders, globs
            continue
        # cwd-relative only when `./` starts the path token: the char before
        # the dot must not be a word char or another dot (``x./assets/…`` and
        # ``../assets/…`` are not plain cwd-relative spellings — checker
        # C-dangling F1).
        before_dot = body[match.start() - 3] if match.start() >= 3 else ""
        if (match.start() >= 2 and body[match.start() - 2:match.start()] == "./"
                and not (before_dot.isalnum() or before_dot in "_.")):
            continue  # cwd-relative runtime path, not a skill-owned reference
        if match.end() < len(body) and body[match.end()] == "{":
            continue  # write-template placeholder (file to be created), not a read reference
        seen.add(rel)
        if not (skill_dir / rel).exists():
            yield _warn("dangling-reference", f"body references '{rel}' but that file "
                        f"does not exist in the skill directory.")


class _MissingPersonaBlock(ValueError):
    """No complete block to separate persona metadata from the body."""


def _persona_frontmatter(content: str) -> dict[str, Any]:
    """Parse the first YAML block after the optional adaptation header."""
    lines = content.splitlines()
    boundaries = (i for i, line in enumerate(lines) if line.strip() == "---")
    start = next(boundaries, None)
    if start is None:
        raise _MissingPersonaBlock("has no frontmatter block (--- … ---)")
    end = next(boundaries, None)
    if end is None:
        raise _MissingPersonaBlock("has an unclosed frontmatter block (opening '---' without a closing '---')")
    try:
        data = hermes_yaml.safe_load("\n".join(lines[start + 1:end]))
    except hermes_yaml.YAMLError as exc:
        raise ValueError(f"has invalid frontmatter YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("frontmatter must be a YAML mapping")
    return data


def _check_persona_file(path: Path, skill_dir: Path) -> Iterator[LintFinding]:
    """FW ``lintPersona`` shape for D ``persona-<name>.md`` files (GAS-G15).

    Expected persona name = file stem without the ``persona-`` prefix.
    The frontmatter block may follow the D adaptation header lines, so it
    is located as the first ``---``…``---`` block rather than required at
    byte 0. ``## Composition`` must exist and be the last ``##`` heading
    outside fenced code (FW semantics).

    Persona and skill headings use the same list-aware fence boundaries.
    Unclosed frontmatter (C-FIX-8 F3a): an opening ``---`` with no closing
    ``---`` yields an explicit ``persona-frontmatter`` finding instead of
    sweeping ``name``/``description`` reads to EOF.

    Use Hermes' YAML parser so invalid YAML is reported before loading.
    Unlike the source's narrow scalar checks, valid multiline YAML is accepted.
    """
    rel = path.relative_to(skill_dir).as_posix()
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        yield _warn(RULE_PERSONA_FRONTMATTER, f"cannot read persona file '{rel}': {exc}")
        return
    stem = path.name[:-len(".md")]
    expected = stem.removeprefix("persona-")
    try:
        fm = _persona_frontmatter(content)
    except ValueError as exc:
        yield _warn(RULE_PERSONA_FRONTMATTER, f"persona file '{rel}' {exc}.")
        if isinstance(exc, _MissingPersonaBlock):
            return
    else:
        if fm.get("name") != expected:
            yield _warn(RULE_PERSONA_FRONTMATTER,
                        f"persona file '{rel}' frontmatter name {fm.get('name')!r} "
                        f"does not match persona name {expected!r}.")
        description = fm.get("description")
        if not isinstance(description, str) or not description.strip():
            yield _warn(RULE_PERSONA_FRONTMATTER,
                        f"persona file '{rel}' frontmatter needs a nonempty string 'description'.")
    headings = re.findall(r"^## +(.+?)\s*$", _strip_code_blocks(content), re.MULTILINE)
    composition_at = next(
        (i for i, h in enumerate(headings) if re.fullmatch(r"Composition", h, re.IGNORECASE)),
        -1,
    )
    if composition_at == -1:
        yield _warn(RULE_PERSONA_COMPOSITION,
                    f"persona file '{rel}' is missing a '## Composition' section.")
    elif composition_at != len(headings) - 1:
        yield _warn(RULE_PERSONA_COMPOSITION,
                    f"persona file '{rel}': '## Composition' must be the last section, "
                    f"but '## {headings[-1]}' follows it.")


def _is_effectively_empty(path: Path) -> bool:
    """True when ``path`` contains no regular file at any depth (FW layout)."""
    try:
        entries = list(path.iterdir())
    except OSError:
        return False
    for entry in entries:
        if entry.is_dir() and not entry.is_symlink():
            if not _is_effectively_empty(entry):
                return False
        else:
            return False
    return True


def _check_files(frontmatter: dict[str, Any], skill_dir: Path) -> Iterator[LintFinding]:
    # C5(d): skill directory name must be lowercase-hyphen-separated.
    if not _KEBAB_CASE_RE.fullmatch(skill_dir.name):
        yield _warn(RULE_NON_KEBAB_CASE,
                    f"skill directory '{skill_dir.name}' is not lowercase-hyphen-separated.")
    # C5(d): supporting .md filenames likewise (root SKILL.md itself exempt).
    for md in sorted(skill_dir.rglob("*.md")):
        if md.parent == skill_dir and md.name == "SKILL.md":
            continue
        if not _KEBAB_CASE_RE.fullmatch(md.name[:-len(".md")]):
            rel = md.relative_to(skill_dir).as_posix()
            yield _warn(RULE_NON_KEBAB_CASE,
                        f"supporting file '{rel}' is not lowercase-hyphen-separated.")
    # C5(e): any effectively-empty subdirectory is noise; do not recurse into
    # an empty dir (its parent finding already covers it, as in FW).
    def _empty_subdirs(current: Path) -> Iterator[Path]:
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError:
            return
        for entry in entries:
            if not entry.is_dir() or entry.is_symlink():
                continue
            if _is_effectively_empty(entry):
                yield entry
            else:
                yield from _empty_subdirs(entry)

    for entry in _empty_subdirs(skill_dir):
        rel = entry.relative_to(skill_dir).as_posix()
        yield _warn(RULE_EMPTY_SUBDIRECTORY,
                    f"empty subdirectory '{rel}/' — remove it rather than "
                    f"mirroring another skill's layout.")
    # Persona shape (FIX-8/GAS-G15): every persona-<name>.md under this skill.
    for md in sorted(skill_dir.rglob("persona-*.md")):
        yield from _check_persona_file(md, skill_dir)
    # Bundled scripts using POSIX-only primitives require a platforms: declaration.
    scripts_dir = skill_dir / "scripts"
    offenders: dict[str, list[str]] = {}
    if not frontmatter.get("platforms") and scripts_dir.is_dir():
        for script in scripts_dir.rglob("*"):
            if not script.is_file() or script.suffix not in (".py", ".sh", ".bash"):
                continue
            try:
                text = script.read_text(encoding="utf-8-sig", errors="ignore")
            except OSError:
                continue
            hit = [p for p in _POSIX_PRIMITIVES if p in text]
            if hit:
                offenders[script.name] = hit
    if offenders:
        detail = "; ".join(f"{k}: {v}" for k, v in offenders.items())
        yield _warn("platforms-gating",
                    f"scripts use POSIX-only primitives ({detail}) but no 'platforms:' frontmatter is "
                    f"declared. Fix cross-platform or gate with platforms: [linux, macos].")
    for fname in _FORBIDDEN_FILES:
        if (skill_dir / fname).exists():
            yield _warn("forbidden-file",
                        f"skill ships '{fname}'; skills should not include scaffolding/config files.")
    refs_dir = skill_dir / "references"
    if refs_dir.is_dir():
        n_refs = sum(1 for p in refs_dir.rglob("*.md") if not any(part.startswith("_") for part in p.parts))
        if n_refs > _MAX_REFERENCE_FILES:
            yield _warn("references-sprawl",
                        f"{n_refs} files under references/; that is a per-session log, not topical depth. "
                        "Merge same-topic files into one rule set and drop incident narration.")


def lint_content(content: str, *, skill_dir: Optional[Path] = None) -> list[LintFinding]:
    """Lint raw SKILL.md *content*.

    ``skill_dir`` enables on-disk checks (name/dir match, dangling links, POSIX
    gating, forbidden files); without it only content checks run, which is what
    the create path needs before the file exists.
    """
    frontmatter, body = parse_frontmatter(content)
    findings: list[LintFinding] = []
    block = _frontmatter_block(content)
    if block is None:
        findings.append(_err(
            RULE_MISSING_FRONTMATTER,
            "Missing or malformed YAML frontmatter (expected --- block at top of file)."))
    else:
        yaml_finding = _frontmatter_yaml_finding(block)
        if yaml_finding is not None:
            findings.append(yaml_finding)
        skill_name = str(frontmatter.get("name", "")).strip() or None
        findings += list(_check_frontmatter(frontmatter, skill_dir))
        findings += list(_check_body(body, skill_dir, skill_name=skill_name,
                                     total_lines=content.count("\n")))
        findings += list(_workflow_findings(content))
    if skill_dir is not None:
        findings += list(_check_files(frontmatter, skill_dir))
    return findings


def lint_skill(skill_md_path: Path) -> list[LintFinding]:
    """Lint a SKILL.md file on disk, with all on-disk checks enabled."""
    skill_md_path = Path(skill_md_path)
    content = skill_md_path.read_text(encoding="utf-8-sig", errors="ignore")
    return lint_content(content, skill_dir=skill_md_path.parent)


def walker_skill_paths(root: Path) -> list[Path]:
    """The authoring-walker population: skills/** + optional-skills/** SKILL.md."""
    root = Path(root)
    return sorted(list(root.glob("skills/**/SKILL.md"))
                  + list(root.glob("optional-skills/**/SKILL.md")))


def build_shadow_report(root: Path) -> dict[str, Any]:
    """Shadow report over the walker population (C5).

    Returns ``{"population": <discovered SKILL.md count>, "by_rule": {rule_id:
    {"count": <total findings>, "files": [<rel path>, ...]}}}``. Counts are
    finding counts (section/spec-key rules emit per missing item); ``files``
    are the distinct population files where the rule fired, repo-relative
    POSIX paths. The six C5 rule ids are always present (0 findings when
    clean). Pure measurement: findings are advisory and never gate.
    """
    root = Path(root)
    paths = walker_skill_paths(root)
    # The six C5 families always appear (count 0 / no files when clean), so a
    # promotion decision (C6) can read 0 directly instead of inferring absence.
    _c5_rules = (RULE_DESCRIPTION_TRIGGER, RULE_MISSING_REQUIRED_SECTION,
                 RULE_NON_SPEC_FRONTMATTER_KEY, RULE_NON_KEBAB_CASE,
                 RULE_EMPTY_SUBDIRECTORY, RULE_SKILL_LINE_BUDGET,
                 RULE_PERSONA_FRONTMATTER, RULE_PERSONA_COMPOSITION,
                 RULE_MISSING_FRONTMATTER, RULE_FRONTMATTER_YAML, RULE_WORKFLOW_STEP,
                 RULE_EXEMPTION_REFUSED)
    counts: dict[str, int] = {rule: 0 for rule in _c5_rules}
    files: dict[str, set[str]] = {rule: set() for rule in _c5_rules}
    for path in paths:
        try:
            findings = lint_skill(path)
        except OSError:
            continue
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            rel = path.as_posix()
        for finding in findings:
            counts[finding.rule] = counts.get(finding.rule, 0) + 1
            files.setdefault(finding.rule, set()).add(rel)
    return {
        "population": len(paths),
        "by_rule": {
            rule: {"count": counts[rule], "files": sorted(files[rule])}
            for rule in sorted(counts)
        },
    }


def main(argv: Optional[list[str]] = None) -> int:
    """Shadow harness: ``python -m tools.skill_linter --report-json <path>``.

    Writes the JSON report and always exits 0 — this mode measures, it does
    not gate (promotion is C6, a separate slice).
    """
    parser = argparse.ArgumentParser(
        prog="python -m tools.skill_linter",
        description="Shadow lint report over skills/**/SKILL.md + "
                    "optional-skills/**/SKILL.md (advisory; exit 0).")
    parser.add_argument("--report-json", required=True,
                        help="path to write the {population, by_rule} JSON report")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parent.parent
    report = build_shadow_report(root)
    out = Path(args.report_json)
    if str(out.parent):
        out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
