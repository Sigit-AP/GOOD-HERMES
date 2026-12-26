#!/usr/bin/env python3
"""Version-consistency guard -- D-form of FW ``validate-versions``.

FW original (``agent-skills-main/scripts/validate-versions.js:7-34``): the one
plugin ``agent-skills`` declares its version in five JSON manifests --
``plugin.json`` (canonical), ``.codex-plugin/plugin.json``,
``.claude-plugin/plugin.json``, ``.claude-plugin/marketplace.json`` and
``.agents/plugins/marketplace.json`` (the last two via ``plugins[0].version``).
The canonical version is the expected value; a missing canonical version, a
missing file, malformed JSON, or any downstream version that differs
(including invalid values such as ``""``, ``null``, ``123``, ``{}`` or
``"not-a-version"``) fails the check.

D-form mapping (full evidence in
``docs/comms/reports/FIX-AUD-E-versions-build.md``). Only relationships that
exist in this tree are validated.

- ``hermes-agent`` group: ``pyproject.toml`` ``[project].version`` is the
  canonical expected value; the ``hermes-agent`` package in ``uv.lock`` must
  equal it.
- ``package.json`` group (split out per checker adjudication F2 in
  ``docs/comms/reports/C-FIX-versions-checker.md`` §3): the root
  ``package.json`` declares ``"private": true`` (``package.json:5``), so it is
  an unpublished workspace root, not a downstream member of the published
  ``hermes-agent`` product group. Its own group therefore validates only its
  shape: valid JSON object, ``private`` must be ``true``, and ``version`` --
  when present -- must be a valid version string. It is never compared
  against ``pyproject.toml``.
- ``agent-skills`` plugin group (added per checker finding F1): the five FW
  manifest locations above are probed in this tree at runtime. ``plugin.json``
  is canonical; every *present* downstream manifest must carry the same
  version (marketplaces via ``plugins[0].version``, FW ``:17``). A location
  that is absent is recorded as having no counterpart here, not failed --
  the plugin is not an active D product, so its presence files are read as
  data only.
- ``hermes-pm-runtime`` group: ``pm/pyproject.toml`` ``[project].version`` is
  canonical; the ``hermes-pm-runtime`` package in ``pm/uv.lock`` must equal it.
  A different product name, so it is never compared against ``hermes-agent``.
- Upstream ``agent-skills`` claim: every ``addyosmani/agent-skills vX.Y.Z``
  occurrence in ``skills/agent-skills/REGISTRY.md`` (canonical),
  ``docs/agent-skills/*.md``, ``skills/agent-skills/**/*.md`` and the merged
  TDD references must be identical. Historical reports under ``docs/comms/``
  are records, not claims, and are excluded.
- ``plugins/**/plugin.yaml|yml``: each file is a *distinct* plugin, so there
  is no cross-plugin equality to check (FW's five manifests are one plugin).
  The residual FW rule is per-manifest: every plugin manifest must carry a
  valid version.

A valid version is a non-empty string of three numeric components with an
optional pre/build suffix (``1.2.3``, ``0.0.0``, ``2026.9.24``). Anything else
(non-string, empty, ``"not-a-version"``) fails, mirroring the FW test cases.

    python3 scripts/ci/check_versions.py [--repo-root DIR]

Exit codes: 0 = PASSED, 1 = FAILED (missing/malformed/inconsistent manifest),
2 = CLI parse error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

VERSION_RE = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?")
CLAIM_RE = re.compile(r"addyosmani/agent-skills`?\s+v(\d+\.\d+\.\d+)")
PLUGIN_VERSION_RE = re.compile(r"^version:\s*([^\s#]+)", re.MULTILINE)

PLUGIN_MANIFEST_PATHS = (
    "plugin.json",
    ".codex-plugin/plugin.json",
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
)
PLUGIN_CANONICAL_REL = PLUGIN_MANIFEST_PATHS[0]

REGISTRY_REL = "skills/agent-skills/REGISTRY.md"
CLAIM_GLOBS = (
    "docs/agent-skills/*.md",
    "skills/agent-skills/**/*.md",
    "skills/software-development/test-driven-development/references/*.md",
)


def _display(version: object) -> str:
    """FW formats ``${version ?? "<missing>"}``; mirror that for None/missing."""
    if version is None:
        return "<missing>"
    if isinstance(version, str) and version:
        return version
    return repr(version)


def _is_valid(version: object) -> bool:
    return isinstance(version, str) and VERSION_RE.fullmatch(version) is not None


def _check_downstream(
    rel: str, version: object, expected: str, errors: list[str]
) -> None:
    if not _is_valid(version) or version != expected:
        errors.append(f"{rel} has version {_display(version)}; expected {expected}")


def _read_toml(path: Path, rel: str, errors: list[str]) -> dict | None:
    if not path.is_file():
        errors.append(f"{rel}: missing file")
        return None
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        errors.append(f"{rel}: malformed TOML -- {type(exc).__name__}: {exc}")
        return None
    return data if isinstance(data, dict) else {}


def _canonical_from_pyproject(
    root: Path, rel: str, expected_name: str, errors: list[str]
) -> str | None:
    """Canonical version for one product group (FW: read from ``plugin.json``)."""
    data = _read_toml(root / rel, rel, errors)
    if data is None:
        return None
    project = data.get("project")
    project = project if isinstance(project, dict) else {}
    if project.get("name") != expected_name:
        errors.append(
            f"{rel}: project name {project.get('name')!r} != {expected_name!r}"
        )
        return None
    version = project.get("version")
    if version is None:
        errors.append(f"{rel} is missing a version field")
        return None
    if not _is_valid(version):
        errors.append(
            f"{rel} has version {_display(version)}; expected a valid version"
        )
        return None
    return version


def _check_uv_lock(
    root: Path, rel: str, package_name: str, expected: str | None, errors: list[str]
) -> None:
    if expected is None:
        return
    data = _read_toml(root / rel, rel, errors)
    if data is None:
        return
    packages = data.get("package")
    matches = [
        pkg
        for pkg in (packages if isinstance(packages, list) else [])
        if isinstance(pkg, dict) and pkg.get("name") == package_name
    ]
    if not matches:
        errors.append(f"{rel} has version <missing>; expected {expected}")
        return
    for pkg in matches:
        _check_downstream(rel, pkg.get("version"), expected, errors)


def _check_package_json(root: Path, errors: list[str]) -> str | None:
    """Root ``package.json`` is its own group (F2: ``private: true`` workspace
    root, never published -- see module docstring). Validates shape only:
    JSON object, ``private`` is true, and ``version`` valid when present.
    Returns the version string for the summary line (None when absent/invalid).
    """
    rel = "package.json"
    path = root / rel
    if not path.is_file():
        errors.append(f"{rel}: missing file")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:  # ValueError covers JSONDecodeError
        errors.append(f"{rel}: malformed JSON -- {type(exc).__name__}: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append(f"{rel}: expected a JSON object")
        return None
    if data.get("private") is not True:
        errors.append(f"{rel}: private {data.get('private')!r} != True")
        return None
    if "version" not in data:
        return None
    version = data.get("version")
    if not _is_valid(version):
        errors.append(
            f"{rel} has version {_display(version)}; expected a valid version"
        )
        return None
    return version


def _manifest_version(data: object) -> object:
    """FW ``manifest.version ?? manifest.plugins?.[0]?.version`` (``:17``)."""
    if not isinstance(data, dict):
        return None
    version = data.get("version")
    if version is not None:
        return version
    plugins = data.get("plugins")
    if isinstance(plugins, list) and plugins and isinstance(plugins[0], dict):
        return plugins[0].get("version")
    return None


def _read_json_manifest(
    root: Path, rel: str, errors: list[str]
) -> tuple[bool, object]:
    """Return (present, parsed-manifest-or-None); malformed JSON is an error."""
    path = root / rel
    if not path.is_file():
        return False, None
    try:
        return True, json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:  # ValueError covers JSONDecodeError
        errors.append(f"{rel}: malformed JSON -- {type(exc).__name__}: {exc}")
        return True, None


def _check_agent_skills_plugin_group(
    root: Path, errors: list[str]
) -> tuple[str | None, int]:
    """FW five-manifest equality, adapted: probe the FW location list at
    runtime; absent locations are recorded counterparts-missing, not errors.
    Canonical ``plugin.json`` absent while a downstream manifest is present
    is an error (FW throws on the missing canonical, ``:20-23``).
    Returns (canonical version, present-manifest count).
    """
    present: dict[str, object] = {}
    for rel in PLUGIN_MANIFEST_PATHS:
        is_present, data = _read_json_manifest(root, rel, errors)
        if is_present:
            present[rel] = data
    if not present:
        return None, 0
    if PLUGIN_CANONICAL_REL not in present:
        errors.append(f"{PLUGIN_CANONICAL_REL}: missing file")
        return None, len(present)
    canonical_data = present[PLUGIN_CANONICAL_REL]
    canonical = _manifest_version(canonical_data)
    if canonical is None:
        errors.append(f"{PLUGIN_CANONICAL_REL} is missing a version field")
        return None, len(present)
    if not _is_valid(canonical):
        errors.append(
            f"{PLUGIN_CANONICAL_REL} has version {_display(canonical)}; "
            "expected a valid version"
        )
        return None, len(present)
    assert isinstance(canonical, str)
    for rel in PLUGIN_MANIFEST_PATHS[1:]:
        if rel not in present:
            continue
        _check_downstream(rel, _manifest_version(present[rel]), canonical, errors)
    return canonical, len(present)


def _claim_files(root: Path) -> list[Path]:
    seen: dict[str, Path] = {}
    candidates = [root / REGISTRY_REL]
    for pattern in CLAIM_GLOBS:
        candidates.extend(sorted(root.glob(pattern)))
    for path in candidates:
        if path.is_file():
            seen[path.relative_to(root).as_posix()] = path
    return [seen[rel] for rel in sorted(seen)]


def _check_agent_skills_claims(
    root: Path, errors: list[str]
) -> tuple[str | None, int]:
    """Every upstream claim must equal the REGISTRY.md canonical claim."""
    registry = root / REGISTRY_REL
    if not registry.is_file():
        errors.append(f"{REGISTRY_REL}: missing file")
        return None, 0
    files = _claim_files(root)
    texts = {
        path.relative_to(root).as_posix(): (
            path,
            path.read_text(encoding="utf-8-sig", errors="replace"),
        )
        for path in files
    }
    # Canonical first (FW: expected comes from plugin.json): the claim is read
    # from REGISTRY.md before any other file is judged, whatever sort order.
    canonical: str | None = None
    registry_text = texts.get(REGISTRY_REL, (None, ""))[1]
    registry_match = CLAIM_RE.search(registry_text)
    if registry_match is not None:
        canonical = registry_match.group(1)
    total = 0
    for rel in sorted(texts):
        for match in CLAIM_RE.finditer(texts[rel][1]):
            total += 1
            claimed = match.group(1)
            if canonical is not None and claimed != canonical:
                errors.append(f"{rel} has version {claimed}; expected {canonical}")
    if canonical is None:
        errors.append(f"{REGISTRY_REL}: no agent-skills version claim found")
    return canonical, total


def _check_plugin_manifests(root: Path, errors: list[str]) -> int:
    files = sorted(root.glob("plugins/**/plugin.yaml")) + sorted(
        root.glob("plugins/**/plugin.yml")
    )
    if not files:
        errors.append("plugins/**/plugin.yaml: no plugin manifests found")
        return 0
    for path in files:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        match = PLUGIN_VERSION_RE.search(text)
        if match is None:
            errors.append(f"{rel}: missing a version field")
            continue
        version = match.group(1).strip("'\"")
        if not _is_valid(version):
            errors.append(
                f"{rel} has version {_display(version)}; expected a valid version"
            )
    return len(files)


def validate_versions(
    root: Path,
) -> tuple[dict[str, str | None], int, int, int, list[str]]:
    """Validate every D-form group under ``root``.

    Returns ``(versions, claim_count, plugin_count, plugin_manifest_count,
    errors)`` where ``versions`` maps group name to its canonical version
    (or None) and ``plugin_manifest_count`` counts present FW plugin
    manifests (of ``len(PLUGIN_MANIFEST_PATHS)``).
    """
    errors: list[str] = []
    versions: dict[str, str | None] = {}

    versions["hermes-agent"] = _canonical_from_pyproject(
        root, "pyproject.toml", "hermes-agent", errors
    )
    _check_uv_lock(root, "uv.lock", "hermes-agent", versions["hermes-agent"], errors)

    versions["package-json"] = _check_package_json(root, errors)

    versions["hermes-pm-runtime"] = _canonical_from_pyproject(
        root, "pm/pyproject.toml", "hermes-pm-runtime", errors
    )
    _check_uv_lock(
        root, "pm/uv.lock", "hermes-pm-runtime", versions["hermes-pm-runtime"], errors
    )

    claim, claim_count = _check_agent_skills_claims(root, errors)
    versions["agent-skills-claim"] = claim
    plugin_version, plugin_manifest_count = _check_agent_skills_plugin_group(
        root, errors
    )
    versions["agent-skills-plugin"] = plugin_version
    plugin_count = _check_plugin_manifests(root, errors)
    return versions, claim_count, plugin_count, plugin_manifest_count, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "D-form version-consistency guard: hermes-agent (pyproject.toml/"
            "uv.lock), root package.json shape (private workspace root), "
            "hermes-pm-runtime (pm/pyproject.toml/pm/uv.lock), the upstream "
            "agent-skills claim and plugin manifests in REGISTRY/docs/skills/D "
            "presence files, and a valid version in every "
            "plugins/**/plugin.yaml."
        )
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="Tree holding the manifests (default: repo root, parents[2] of this script).",
    )
    args = parser.parse_args(argv)
    root: Path = args.repo_root.resolve()

    versions, claim_count, plugin_count, plugin_manifest_count, errors = (
        validate_versions(root)
    )
    print(
        f"versions: hermes-agent={_display(versions['hermes-agent'])} "
        f"package-json={_display(versions['package-json'])} "
        f"hermes-pm-runtime={_display(versions['hermes-pm-runtime'])} "
        f"agent-skills-claim={_display(versions['agent-skills-claim'])} "
        f"agent-skills-plugin={_display(versions['agent-skills-plugin'])} "
        f"claims={claim_count} plugins={plugin_count} "
        f"plugin-manifests={plugin_manifest_count}/{len(PLUGIN_MANIFEST_PATHS)}"
    )
    for error in errors:
        print(f"ERROR: {error}")
    print("FAILED" if errors else "PASSED")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
