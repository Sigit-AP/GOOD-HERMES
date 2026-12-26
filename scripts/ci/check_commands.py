#!/usr/bin/env python3
"""Command-surface guard -- D-form of FW ``validate-commands``.

FW original (``agent-skills-main/scripts/validate-commands.js:5-21``, read
own, not executed): guards silent drift across three slash-command
directories -- ``.claude/commands/`` (``.md``), ``.gemini/commands/``
(``.toml``) and ``commands/`` (``.toml``) (``:38-42``). It checks (a) every
command exists in all three directories, ballooning the Claude stem
``plan`` to the TOML stem ``planning`` via ``NAME_MAP`` (``:44-51``,
``:116-136``); (b) the ``description`` field is identical across the three
equivalents (``:12``, ``:165-205``); and (c) Claude command frontmatter is
valid YAML (``:13``, ``:138-163``). FW explicitly does not put the TOML
directories through the YAML rules (``:139-141``; TOML parsing lives in a
separate workflow step there) and does not check prompt bodies (``:15-17``).
Exit codes there: 0 = all clear, 1 = errors (``:19,210``).

D-form mapping (this validator; disposition C12 replaced for the 3-dir FW
shape by commander order -- see ``docs/comms/reports/FIX-AUD-H-commands-build.md``
and its F1 extension section). Snapshot note: at the first builder
snapshot only ``commands/*.toml`` was inspected; the full PRES-1 trio
(``.claude/commands/*.md``, ``.gemini/commands/*.toml``,
``commands/*.toml``, 10/10/10, present since 22:58 that day) is in this
tree now and is validated as described below. Only relationships that
exist in this tree are validated:

- Command names are read from the ten ``commands/*.toml`` presence copies
  now in this tree (PRES-1); a name with no D surface below is reported
  per name, like FW's missing-twin parity errors (FW ``:122-123,133-134``).
- Presence-file metadata (extension per checker F1): every file present
  in the three PRES-1 surfaces must carry a parseable structure with a
  non-empty ``description`` -- TOML ``description = "..."`` in
  ``commands/*.toml`` and ``.gemini/commands/*.toml`` (parsed with
  ``tomllib``), YAML frontmatter ``description:`` in
  ``.claude/commands/*.md`` (parsed with a real YAML parser when one is
  importable; a conservative flat-mapping extractor that fails closed on
  anything it cannot verify is the documented fallback).
  For the same command present on two or more surfaces, the parsed
  descriptions must be exactly equal (FW description-sync, ``:165-205``),
  with Claude stem ``plan`` grouped with TOML stem ``planning`` per FW
  ``NAME_MAP`` (``:46-48``).
- Presence-parity twin requirement (added after checker recheck residu):
  for every command name in the trio union (canonical TOML stem, Claude
  ``plan`` folded to ``planning``), the file must be present on all
  three surfaces -- ``commands/<nama>.toml``,
  ``.gemini/commands/<nama>.toml``, ``.claude/commands/<claude-stem>.md``
  (extensions verified from this tree's listing; Claude stem via the
  reverse ``NAME_MAP``). A name missing on any one surface is an error
  naming the missing file(s) and the command. Presence on a fourth or
  later surface is not judged. Deleting a single trio file therefore
  turns this guard red.
- Each name must have exactly one recognised D surface, in this priority:
  (1) a short alias in ``_SHORT_SKILL_ALIASES``
  (``agent/skill_commands.py:423-433``; that table deliberately excludes
  ``review``/``plan`` because they are core commands, ``:419-422``, and
  the alias pass skips core-colliding shorts, ``:453``); (2) a core
  ``CommandDef`` name or alias in ``COMMAND_REGISTRY``
  (``hermes_cli/commands.py:86-336``; ``/review`` at ``:159``, ``/plan``
  at ``:165``); (3) a skill-command slug -- ``slugify_skill_name``
  (``agent/skill_commands.py:79-83``) of a skill dir / SKILL.md
  frontmatter ``name:`` under ``skills/agent-skills/``.
- Every alias target (canonical skill name, ``agent/skill_commands.py``)
  must resolve to a slug whose skill directory exists in this tree. An
  alias whose target dir is gone is an orphan alias and fails, whether
  or not a ``commands/<short>.toml`` presence copy exists. Eight of the
  nine current targets live under ``skills/agent-skills/``; the ninth,
  ``test`` -> ``test-driven-development``, is D's native skill at
  ``skills/software-development/test-driven-development/`` (frontmatter
  ``name: test-driven-development``), not a vendored copy. Target
  resolution therefore follows D's real scan semantics -- the alias pass
  registers a short name only when the canonical skill is present in
  the scanned map (``agent/skill_commands.py:448-449``), and that scan
  walks the whole skill catalog, not only ``skills/agent-skills/``.
  This deviation from a strict ``skills/agent-skills/``-only reading is
  recorded in ``docs/comms/reports/FIX-AUD-H-commands-build.md``.

FW checks that remain WITHOUT a D counterpart -- deliberately not
validated here, and no replacement rule is invented for them:

- Full byte identity / prompt-body equality across surfaces (FW
  ``:15-17``): twin *presence* is now required (above), but the three
  host formats differ by syntax and prompt prefixes, so byte-for-byte
  equality of whole files is not a meaningful rule and is not forced;
  prompt bodies are likewise not compared. Substantive agreement is
  judged exactly where it is comparable: the parsed ``description``.
- Claude YAML validity beyond parse + description (FW ``:13,138-163``):
  mapped insofar as present ``.claude/commands/*.md`` frontmatter must
  parse as YAML and yield a non-empty top-level ``description``. Extra
  host keys (e.g. ``disable-model-invocation``) are not judged. FW
  itself never applies YAML rules to TOML dirs (``:139-141``); TOML
  prompt-field parsing stays with that separate step FW names, not
  this guard.

Surfaces are read from this tree's text (AST/litmus-free literals), not
by importing the runtime modules, so the guard judges the files as
committed and runs on a bare temp tree.

    python3 scripts/ci/check_commands.py [--root DIR]

Exit codes: 0 = PASSED, 1 = FAILED (unmapped name / orphan alias /
missing source / presence metadata parse / description-sync drift /
missing twin file), 2 = CLI parse error.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT = REPO_ROOT

COMMANDS_DIR_REL = "commands"
CLAUDE_COMMANDS_DIR_REL = ".claude/commands"
GEMINI_COMMANDS_DIR_REL = ".gemini/commands"
# FW ``NAME_MAP`` (validate-commands.js:46-48): Claude stem -> TOML stem.
FW_NAME_MAP = {"plan": "planning"}
_FW_NAME_MAP_REVERSE = {v: k for k, v in FW_NAME_MAP.items()}
SKILL_COMMANDS_REL = "agent/skill_commands.py"
CORE_COMMANDS_REL = "hermes_cli/commands.py"
SKILLS_ROOT_REL = "skills"
# Mirror ``_SCAN_SKIP_PARTS`` (agent/skill_commands.py:363).
_SCAN_SKIP_PARTS = frozenset({".git", ".github", ".hub", ".archive", ".locks"})

UNMAPPED_FW_CHECKS = (
    "Full byte identity / prompt-body equality across the three host"
    " formats: twin presence is required (see twin section above), but"
    " whole-file byte equality across TOML-vs-Markdown syntax is not a"
    " meaningful rule and is not forced (FW :15-17); only the parsed"
    " description is compared for equality.",
    "Claude YAML validity beyond parse + non-empty description: extra"
    " host frontmatter keys are not judged; TOML prompt-field parsing"
    " stays with the separate step FW names (validate-commands.js:139-141).",
)

_INVALID_CHARS_RE = re.compile(r"[^\w-]")
_MULTI_HYPHEN_RE = re.compile(r"-{2,}")
_FRONTMATTER_NAME_RE = re.compile(r"^name:\s*(.+?)\s*$", re.MULTILINE)
_FRONTMATTER_BLOCK_RE = re.compile(
    r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL
)
_YAML_TOP_LEVEL_KEY_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
# Values starting with these YAML indicators are flow collections, block
# scalars, anchors/aliases or tags: valid YAML the flat extractor cannot
# resolve to a scalar, so it fails closed.
_YAML_OPAQUE_VALUE_PREFIXES = ("[", "{", "|", ">", "&", "*", "!", "%", "@", "`", "?")


def slugify_skill_name(name: str) -> str:
    """Mirror ``agent/skill_commands.py:79-83`` (``Foo Bar`` -> ``foo-bar``)."""
    cmd = _INVALID_CHARS_RE.sub("", name.lower().replace(" ", "-").replace("_", "-"))
    return _MULTI_HYPHEN_RE.sub("-", cmd).strip("-")


def _normalize(name: str) -> str:
    """Mirror ``hermes_cli/commands.py:415-418`` lookup normalisation."""
    return name.strip().lstrip("/").lower().replace("_", "-")


def parse_short_skill_aliases(path: Path) -> dict[str, str] | None:
    """Literal ``_SHORT_SKILL_ALIASES`` mapping from ``agent/skill_commands.py``.

    ``None`` when the file is missing/unparseable or the assignment is not
    a plain ``str -> str`` dict literal.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return None
    for node in ast.walk(tree):
        # The D declaration is annotated: ``_SHORT_SKILL_ALIASES: dict[...] = {...}``.
        if isinstance(node, ast.AnnAssign):
            targets = [node.target]
            value_node_root = node.value
        elif isinstance(node, ast.Assign):
            targets = node.targets
            value_node_root = node.value
        else:
            continue
        if value_node_root is None:
            continue
        if not any(isinstance(t, ast.Name) and t.id == "_SHORT_SKILL_ALIASES" for t in targets):
            continue
        if not isinstance(value_node_root, ast.Dict):
            return None
        aliases: dict[str, str] = {}
        for key_node, value_node in zip(value_node_root.keys, value_node_root.values, strict=True):
            if not (isinstance(key_node, ast.Constant) and isinstance(key_node.value, str)):
                return None
            if not (isinstance(value_node, ast.Constant) and isinstance(value_node.value, str)):
                return None
            aliases[key_node.value] = value_node.value
        return aliases
    return None


def parse_core_command_names(path: Path) -> dict[str, str] | None:
    """Normalised name/alias -> canonical name, from ``CommandDef(...)`` calls.

    Reads ``COMMAND_REGISTRY`` entries in ``hermes_cli/commands.py`` at
    text level: first positional string argument is the canonical name,
    the ``aliases=(...)`` keyword holds alternative names. ``None`` when
    the file is missing/unparseable or no registry entry is found.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return None
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        if called != "CommandDef" or not node.args:
            continue
        first = node.args[0]
        if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
            continue
        canonical = first.value
        names[_normalize(canonical)] = canonical
        for keyword in node.keywords:
            if keyword.arg != "aliases" or not isinstance(keyword.value, (ast.Tuple, ast.List)):
                continue
            for elt in keyword.value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    names[_normalize(elt.value)] = canonical
    return names or None


def _frontmatter_name(skill_md: Path) -> str | None:
    try:
        text = skill_md.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    # Frontmatter is the leading --- ... --- block; without one there is
    # no authoritative name: line to read.
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    block = text[3:end] if end != -1 else text[3:]
    match = _FRONTMATTER_NAME_RE.search(block)
    if match is None:
        return None
    return match.group(1).strip().strip("'\"") or None


def skill_command_slugs(root: Path) -> dict[str, str]:
    """Skill-command slug -> skill dir (POSIX rel. to ``root``), tree-wide.

    D registers ``/<slug>`` from the SKILL.md frontmatter ``name:``
    (``agent/skill_commands.py:391,399``) and the scan walks the whole
    skill catalog (``skills/**``), so both the vendored
    ``skills/agent-skills/<slug>`` dirs and native dirs such as
    ``skills/software-development/test-driven-development/`` resolve.
    The directory-name slug is accepted as a fallback spelling.
    """
    slugs: dict[str, str] = {}
    skills_root = root / SKILLS_ROOT_REL
    if not skills_root.is_dir():
        return slugs
    for skill_md in sorted(skills_root.rglob("SKILL.md")):
        skill_dir = skill_md.parent
        rel_parts = skill_dir.relative_to(root).parts
        if any(part in _SCAN_SKIP_PARTS for part in rel_parts):
            continue
        rel = skill_dir.relative_to(root).as_posix()
        slugs.setdefault(slugify_skill_name(skill_dir.name), rel)
        name = _frontmatter_name(skill_md)
        if name:
            slugs.setdefault(slugify_skill_name(name), rel)
    return slugs


def _description_problem(value: object) -> str | None:
    """``None`` iff *value* is a non-empty string description."""
    if value is None:
        return "missing description"
    if not isinstance(value, str):
        return f"description is not a string ({type(value).__name__})"
    if not value.strip():
        return "description is empty"
    return None


def _toml_description(path: Path) -> tuple[str | None, str | None]:
    """Parsed top-level ``description`` of a TOML command file.

    Returns ``(description, None)`` on success, ``(None, problem)``
    otherwise. Only ``description`` is judged; the ``prompt`` body is
    not (FW ``validate-commands.js:15-17,139-141``).
    """
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError, ValueError) as exc:
        return None, f"malformed TOML ({type(exc).__name__})"
    value = data.get("description") if isinstance(data, dict) else None
    problem = _description_problem(value)
    if problem is not None:
        return None, problem
    assert isinstance(value, str)
    return value, None


def _yaml_block_mapping(block: str) -> tuple[dict | None, str | None]:
    """Parse a frontmatter block as a mapping with a real YAML parser.

    Tries PyYAML, then ruamel.yaml (both present in the project env);
    falls back to a conservative flat-mapping extractor that accepts only
    top-level scalar entries it can check exactly and fails closed on
    anything else (nested blocks, unquoted ``: `` values, opaque
    indicators) instead of guessing.
    """
    try:
        import yaml  # noqa: PLC0415 -- optional parser, probed at runtime
    except ImportError:
        yaml = None  # type: ignore[assignment]
    if yaml is not None:
        try:
            data = yaml.safe_load(block)
        except Exception as exc:  # yaml.YAMLError and friends
            first = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            return None, f"frontmatter is not valid YAML ({first})"
        if data is None:
            return {}, None
        if not isinstance(data, dict):
            return None, "frontmatter is not a mapping"
        return data, None
    try:
        from ruamel.yaml import YAML  # noqa: PLC0415
    except ImportError:
        ruamel_yaml = None  # type: ignore[assignment]
    else:
        ruamel_yaml = YAML(typ="safe")  # type: ignore[assignment]
    if ruamel_yaml is not None:
        try:
            data = ruamel_yaml.load(block)
        except Exception as exc:  # ruamel.yaml.error.YAMLError and friends
            first = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            return None, f"frontmatter is not valid YAML ({first})"
        if data is None:
            return {}, None
        if not isinstance(data, dict):
            return None, "frontmatter is not a mapping"
        return dict(data), None
    # Bare-stdlib fallback: shape checks only, never a schema invention.
    return _stdlib_block_mapping(block)


def _stdlib_block_mapping(block: str) -> tuple[dict | None, str | None]:
    """Conservative flat ``key: value`` extractor for the bare-stdlib path.

    Without a YAML parser the guard cannot prove arbitrary YAML valid, so
    this fallback accepts only what it can check exactly: flat top-level
    scalar entries. Indented (nested/folded) lines, unquoted ``: `` in a
    value, and opaque indicators (flow collections, block scalars, anchors)
    are rejected rather than silently misread -- the previous line-based
    extractor accepted ``description: Review the thing: quickly``, which
    every real YAML parser rejects.
    """
    data: dict[str, str | None] = {}
    for lineno, line in enumerate(block.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in (" ", "\t"):
            return None, (
                "frontmatter is not valid YAML (line "
                f"{lineno} is indented; the fallback parser only accepts flat top-level keys)"
            )
        key, sep, raw = line.partition(":")
        if not sep or not _YAML_TOP_LEVEL_KEY_RE.fullmatch(key):
            return None, (
                f"frontmatter is not valid YAML (line {lineno} is not a"
                " top-level 'key: value' entry)"
            )
        value = raw.strip()
        if value.startswith(("'", '"')):
            quote = value[0]
            if len(value) < 2 or value[-1] != quote:
                return None, (
                    f"frontmatter is not valid YAML (line {lineno} has an"
                    " unterminated quoted value)"
                )
            data[key] = value[1:-1]
            continue
        if value.startswith("#"):
            data[key] = None
            continue
        if value.startswith(_YAML_OPAQUE_VALUE_PREFIXES) or value == "-" or value.startswith("- "):
            return None, (
                f"frontmatter is not valid YAML (line {lineno} uses YAML"
                " syntax the fallback parser cannot validate)"
            )
        if value.endswith(":") or ": " in value:
            return None, (
                f"frontmatter is not valid YAML (line {lineno} has an"
                " unquoted ':' in its value)"
            )
        if " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        data[key] = value or None
    return data, None


def _md_description(path: Path) -> tuple[str | None, str | None]:
    """Parsed frontmatter ``description`` of a Claude ``.md`` command file."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        return None, f"cannot read file ({type(exc).__name__})"
    match = _FRONTMATTER_BLOCK_RE.match(text)
    if match is None:
        return None, "missing or unterminated YAML frontmatter"
    data, problem = _yaml_block_mapping(match.group(1))
    if problem is not None:
        return None, problem
    assert data is not None
    value = data.get("description")
    problem = _description_problem(value)
    if problem is not None:
        return None, problem
    assert isinstance(value, str)
    return value, None


def presence_description_groups(
    root: Path,
) -> tuple[dict[str, list[tuple[str, str]]], list[str]]:
    """Group present presence-copy files by command, with descriptions.

    Scans whichever of the three PRES-1 surfaces exist under ``root``.
    Returns ``(groups, errors)``: ``groups`` maps canonical TOML stem
    (Claude ``plan`` folded to ``planning`` per FW ``NAME_MAP``) to
    ``(rel_path, description)`` pairs for files that parsed cleanly;
    ``errors`` names every present file that did not.
    """
    groups: dict[str, list[tuple[str, str]]] = {}
    errors: list[str] = []
    surfaces = (
        (COMMANDS_DIR_REL, "*.toml", _toml_description, False),
        (GEMINI_COMMANDS_DIR_REL, "*.toml", _toml_description, False),
        (CLAUDE_COMMANDS_DIR_REL, "*.md", _md_description, True),
    )
    for dir_rel, pattern, parser, is_claude in surfaces:
        surface_dir = root / dir_rel
        if not surface_dir.is_dir():
            continue
        for path in sorted(surface_dir.glob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            description, problem = parser(path)
            if problem is not None:
                errors.append(f"{rel}: {problem}")
                continue
            assert description is not None
            canonical = FW_NAME_MAP.get(path.stem, path.stem) if is_claude else path.stem
            groups.setdefault(canonical, []).append((rel, description))
    return groups, errors


def _expected_twin_rels(canonical: str) -> tuple[str, str, str]:
    """The three PRES-1 surface paths a canonical command must occupy.

    Extensions are those verified in this tree's listing:
    ``commands/<nama>.toml``, ``.gemini/commands/<nama>.toml``,
    ``.claude/commands/<claude-stem>.md`` (Claude stem via reverse
    ``NAME_MAP``: ``planning`` -> ``plan``).
    """
    claude_stem = _FW_NAME_MAP_REVERSE.get(canonical, canonical)
    return (
        f"{COMMANDS_DIR_REL}/{canonical}.toml",
        f"{GEMINI_COMMANDS_DIR_REL}/{canonical}.toml",
        f"{CLAUDE_COMMANDS_DIR_REL}/{claude_stem}.md",
    )


def presence_twin_check(
    root: Path,
) -> tuple[list[tuple[str, bool, str]], int]:
    """Presence-parity twin rows for every canonical name in the trio union.

    The union is taken from files actually on disk across the three
    surfaces (Claude stems folded through ``NAME_MAP``); existence is
    judged by file presence, independent of metadata parse success.
    Returns ``(rows, missing_count)`` -- one row per canonical name,
    ``missing_count`` counting missing files individually.
    """
    canonicals: set[str] = set()
    for dir_rel, pattern, is_claude in (
        (COMMANDS_DIR_REL, "*.toml", False),
        (GEMINI_COMMANDS_DIR_REL, "*.toml", False),
        (CLAUDE_COMMANDS_DIR_REL, "*.md", True),
    ):
        surface_dir = root / dir_rel
        if not surface_dir.is_dir():
            continue
        for path in surface_dir.glob(pattern):
            if path.is_file():
                canonicals.add(FW_NAME_MAP.get(path.stem, path.stem) if is_claude else path.stem)

    rows: list[tuple[str, bool, str]] = []
    missing_count = 0
    for canonical in sorted(canonicals):
        expected = _expected_twin_rels(canonical)
        missing = [rel for rel in expected if not (root / rel).is_file()]
        missing_count += len(missing)
        if missing:
            rows.append(
                (canonical, False, f"missing twin file(s) for '{canonical}': {', '.join(missing)}")
            )
        else:
            rows.append(
                (canonical, True, f"present on all 3 surfaces: {', '.join(expected)}")
            )
    return rows, missing_count


def validate_commands(
    root: Path,
) -> tuple[list[tuple[str, bool, str]], int, list[str], list[tuple[str, bool, str]], list[tuple[str, bool, str]], int]:
    """Map every ``commands/*.toml`` name to its D surface under ``root``.

    Returns ``(rows, checked, errors, sync_rows, twin_rows,
    twin_missing)`` where each row is ``(name, ok, surface_detail)``,
    ``checked`` counts the TOML names, ``errors`` carries
    mapping/orphan/metadata-parse failures, ``sync_rows`` carries one
    row per presence group (``ok`` = exact description agreement
    across the surfaces present for that name), and ``twin_rows`` /
    ``twin_missing`` carry the presence-parity twin verdict per
    canonical trio name (``twin_missing`` = missing files, counted).
    """
    errors: list[str] = []
    rows: list[tuple[str, bool, str]] = []

    commands_dir = root / COMMANDS_DIR_REL
    if not commands_dir.is_dir():
        errors.append(f"{COMMANDS_DIR_REL}: missing directory (no commands/*.toml presence copies)")
        toml_names: list[str] = []
    else:
        toml_names = sorted(p.stem for p in commands_dir.glob("*.toml") if p.is_file())
        if not toml_names:
            errors.append(f"{COMMANDS_DIR_REL}/*.toml: no command files found")

    aliases = parse_short_skill_aliases(root / SKILL_COMMANDS_REL)
    if aliases is None:
        errors.append(f"{SKILL_COMMANDS_REL}: _SHORT_SKILL_ALIASES not found as a str->str literal")
        aliases = {}

    core_names = parse_core_command_names(root / CORE_COMMANDS_REL)
    if core_names is None:
        errors.append(f"{CORE_COMMANDS_REL}: no CommandDef registry entries found")
        core_names = {}

    skills_root = root / SKILLS_ROOT_REL
    skills_present = skills_root.is_dir()
    if not skills_present:
        errors.append(f"{SKILLS_ROOT_REL}: missing directory (no skill targets to resolve against)")
    slugs = skill_command_slugs(root) if skills_present else {}

    # Normalised lookup views (D names are already normalised, but the
    # guard judges spellings as written, like D's own lookup does).
    alias_by_norm = {_normalize(short): (short, target) for short, target in aliases.items()}

    for name in toml_names:
        rel = f"{COMMANDS_DIR_REL}/{name}.toml"
        norm = _normalize(name)
        if norm in alias_by_norm:
            short, target = alias_by_norm[norm]
            target_slug = slugify_skill_name(target)
            target_rel = slugs.get(target_slug)
            if skills_present and target_rel is not None:
                rows.append((name, True, f"alias /{short} -> {target} ({target_rel})"))
            else:
                rows.append((name, False, f"alias /{short} -> {target} (no skill dir for slug '{target_slug}')"))
        elif norm in core_names:
            rows.append((name, True, f"core CommandDef /{core_names[norm]} ({CORE_COMMANDS_REL})"))
        elif norm in slugs:
            rows.append((name, True, f"skill slug /{name} ({slugs[norm]})"))
        else:
            errors.append(
                f"{rel}: no D surface for '{name}' -- not in _SHORT_SKILL_ALIASES"
                f" ({SKILL_COMMANDS_REL}), not a core CommandDef ({CORE_COMMANDS_REL}),"
                f" and not a skill slug under {SKILLS_ROOT_REL}/"
            )

    # Orphan aliases: every alias in the table, mapped to a name or not,
    # must still resolve to a present skill dir.
    if skills_present:
        for short, target in sorted(aliases.items()):
            target_slug = slugify_skill_name(target)
            if target_slug not in slugs:
                errors.append(
                    f"{SKILL_COMMANDS_REL}: alias '{short}' -> '{target}' -- orphan alias,"
                    f" target slug '{target_slug}' has no skill dir under {SKILLS_ROOT_REL}/"
                )

    # Presence metadata: every present trio file must parse with a
    # non-empty description, and the same command's descriptions must
    # agree exactly across whichever surfaces carry it (F1 extension).
    groups, presence_errors = presence_description_groups(root)
    errors.extend(presence_errors)
    sync_rows: list[tuple[str, bool, str]] = []
    for canonical in sorted(groups):
        entries = groups[canonical]
        rels = ", ".join(rel for rel, _ in entries)
        descriptions = {description for _, description in entries}
        if len(descriptions) == 1:
            sync_rows.append(
                (canonical, True, f"descriptions match across {len(entries)} surface(s): {rels}")
            )
        else:
            detail = "; ".join(f"{rel}={description!r}" for rel, description in entries)
            sync_rows.append(
                (canonical, False, f"description-sync drift for '{canonical}': {detail}")
            )

    twin_rows, twin_missing = presence_twin_check(root)

    return rows, len(toml_names), errors, sync_rows, twin_rows, twin_missing


def main(argv: list[str] | None = None) -> int:
    # Output uses FW-style markers; force UTF-8 so a cp1252 Windows pipe
    # cannot crash the guard before it reports (CI lanes are UTF-8 already).
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(
        prog="check_commands",
        description=(
            "D-form command-surface guard: every commands/*.toml presence-copy "
            "name must resolve to a D alias/core/slug surface, no short alias "
            "may be orphaned from its skill dir, and present PRES-1 trio files "
            "must parse with descriptions in sync."
        ),
    )
    parser.add_argument(
        "--root",
        help="tree root to scan (default: repo root derived from this file)",
    )
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else ROOT

    print("Checking command surfaces (D-form of FW validate-commands)...\n")

    rows, checked, errors, sync_rows, twin_rows, twin_missing = validate_commands(root)
    for name, ok, detail in rows:
        mark = "\u2713" if ok else "\u2717"
        print(f"  {mark}  {name} \u2014 {detail}")

    total_errors = (
        len(errors)
        + sum(1 for _, ok, _ in sync_rows if not ok)
        + twin_missing
    )
    if twin_rows:
        print("\nChecking presence-parity twins (all 3 surfaces)...")
        for name, ok, detail in twin_rows:
            mark = "\u2713" if ok else "\u2717"
            print(f"  {mark}  {name} \u2014 {detail}")
    if sync_rows:
        print("\nChecking description sync across present surfaces...")
        for name, ok, detail in sync_rows:
            mark = "\u2713" if ok else "\u2717"
            print(f"  {mark}  {name} \u2014 {detail}")
    for error in errors:
        print(f"  \u2717  {error}")

    print("\nFW checks with no D counterpart (not validated here):")
    for line in UNMAPPED_FW_CHECKS:
        print(f"  - {line}")

    status = "FAILED" if total_errors else "PASSED"
    print(f"\n{checked} commands checked \u2014 {total_errors} error(s) \u2014 {status}")

    if total_errors:
        print("\nEvery commands/*.toml presence copy needs a D surface (short alias,"
              " core CommandDef, or skill slug), every _SHORT_SKILL_ALIASES target"
              " needs its skill dir under skills/, every trio command needs its"
              " twin file on all three surfaces, and every present presence"
              " file must parse with a description matching its equivalents."
              " Fix the name, the alias, the registry entry, or the skill dir"
              " -- in the same change.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
