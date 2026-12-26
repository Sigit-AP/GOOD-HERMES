"""scripts/ci/check_versions.py on temp manifest trees (D-form of FW validate-versions).

The sandbox mirrors FW ``validate-versions-test.js``: every manifest starts
consistent at one version, then each case breaks exactly one thing -- a
mismatched or missing downstream version, a missing file, malformed JSON/TOML,
or an invalid version value (``""``, ``null``, ``123``, ``{}``,
``"not-a-version"``). Each break must turn the guard red and name the file.

Post-checker adjustments (C-FIX F1/F2): root ``package.json`` is its own
shape group (``private: true`` workspace root -- a version differing from
``pyproject.toml`` must pass; missing ``private`` must fail), and the FW
``agent-skills`` plugin manifests form their own equality group keyed to
``plugin.json`` (absent locations are no-counterpart, not failures).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci" / "check_versions.py"
sys.path.insert(0, str(SCRIPT.parent))

import check_versions as cv

VERSION = "1.2.3"
PM_VERSION = "0.0.0"
CLAIM = "0.6.19"
PLUGIN_VERSION = "2.3.4"


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _sandbox(tmp_path: Path) -> Path:
    """A minimal tree where every D-form group is internally consistent."""
    root = tmp_path / "repo"
    _write(
        root,
        "pyproject.toml",
        f'[project]\nname = "hermes-agent"\nversion = "{VERSION}"\n',
    )
    _write(
        root,
        "uv.lock",
        "[[package]]\n"
        'name = "hermes-agent"\n'
        f'version = "{VERSION}"\n'
        'source = { editable = "." }\n',
    )
    _write(
        root,
        "package.json",
        json.dumps({"name": "hermes-agent", "version": VERSION, "private": True}),
    )
    _write(
        root,
        "plugin.json",
        json.dumps({"name": "agent-skills", "version": PLUGIN_VERSION}),
    )
    _write(
        root,
        ".claude-plugin/plugin.json",
        json.dumps({"name": "agent-skills", "version": PLUGIN_VERSION}),
    )
    _write(
        root,
        ".claude-plugin/marketplace.json",
        json.dumps(
            {"plugins": [{"name": "agent-skills", "version": PLUGIN_VERSION}]}
        ),
    )
    _write(
        root,
        "pm/pyproject.toml",
        f'[project]\nname = "hermes-pm-runtime"\nversion = "{PM_VERSION}"\n',
    )
    _write(
        root,
        "pm/uv.lock",
        "[[package]]\n"
        'name = "hermes-pm-runtime"\n'
        f'version = "{PM_VERSION}"\n',
    )
    _write(
        root,
        "skills/agent-skills/REGISTRY.md",
        f"# Registry\n\nSource: `addyosmani/agent-skills` v{CLAIM} (MIT) -- 290 files.\n",
    )
    _write(
        root,
        "docs/agent-skills/example.md",
        f"# Example\n\nAdapted for Hermes from addyosmani/agent-skills v{CLAIM} (MIT).\n",
    )
    _write(
        root,
        "skills/agent-skills/example-skill/SKILL.md",
        f"Adapted for Hermes from addyosmani/agent-skills v{CLAIM} (MIT): same workflow\n",
    )
    _write(root, "plugins/demo/plugin.yaml", "name: demo\nversion: 1.0.0\n")
    return root


def _run(root: Path, capsys) -> tuple[int, str]:
    rc = cv.main(["--repo-root", str(root)])
    return rc, capsys.readouterr().out


def test_consistent_tree_passes(tmp_path, capsys):
    rc, out = _run(_sandbox(tmp_path), capsys)
    assert rc == 0
    assert f"hermes-agent={VERSION}" in out
    assert f"package-json={VERSION}" in out
    assert f"agent-skills-claim={CLAIM}" in out
    assert f"agent-skills-plugin={PLUGIN_VERSION}" in out
    assert "plugin-manifests=3/5" in out
    assert "PASSED" in out and "ERROR" not in out


def test_cli_validates_a_consistent_tree(tmp_path):
    root = _sandbox(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo-root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASSED" in proc.stdout
    assert proc.stderr == ""


def test_distinct_plugin_versions_are_not_cross_checked(tmp_path, capsys):
    # FW's five manifests are ONE plugin; D plugin.yaml files are distinct
    # plugins, so differing plugin versions must not fail the guard.
    root = _sandbox(tmp_path)
    _write(root, "plugins/other/plugin.yaml", "name: other\nversion: 2.0.0\n")
    rc, out = _run(root, capsys)
    assert rc == 0, out


@pytest.mark.parametrize(
    ("rel", "text"),
    [
        (
            "uv.lock",
            '[[package]]\nname = "hermes-agent"\nversion = "9.9.9"\n'
            'source = { editable = "." }\n',
        ),
        (
            "pm/uv.lock",
            '[[package]]\nname = "hermes-pm-runtime"\nversion = "9.9.9"\n',
        ),
    ],
)
def test_mismatched_downstream_version_fails(tmp_path, capsys, rel, text):
    root = _sandbox(tmp_path)
    _write(root, rel, text)
    rc, out = _run(root, capsys)
    expected = PM_VERSION if rel == "pm/uv.lock" else VERSION
    assert rc == 1
    assert f"{rel} has version 9.9.9; expected {expected}" in out
    assert "FAILED" in out


def test_missing_canonical_version_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, "pyproject.toml", '[project]\nname = "hermes-agent"\n')
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "pyproject.toml is missing a version field" in out


def test_package_json_private_version_differs_from_pyproject_passes(tmp_path, capsys):
    # F2 adjudication: root package.json is a private workspace root, not a
    # hermes-agent downstream -- its version must not trigger a mismatch.
    root = _sandbox(tmp_path)
    _write(
        root,
        "package.json",
        json.dumps({"name": "hermes-agent", "version": "9.9.9", "private": True}),
    )
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert f"hermes-agent={VERSION}" in out
    assert "package-json=9.9.9" in out
    assert "PASSED" in out and "ERROR" not in out


def test_package_json_without_version_passes_when_private(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        "package.json",
        json.dumps({"name": "hermes-agent", "private": True}),
    )
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "package-json=<missing>" in out


@pytest.mark.parametrize(
    ("rel", "data"),
    [
        (
            ".codex-plugin/plugin.json",
            {"name": "agent-skills", "version": "9.9.9"},
        ),
        (
            ".claude-plugin/marketplace.json",
            {"plugins": [{"name": "agent-skills", "version": "9.9.9"}]},
        ),
    ],
)
def test_plugin_manifest_mismatch_fails(tmp_path, capsys, rel, data):
    root = _sandbox(tmp_path)
    _write(root, rel, json.dumps(data))
    rc, out = _run(root, capsys)
    assert rc == 1
    assert f"{rel} has version 9.9.9; expected {PLUGIN_VERSION}" in out
    assert "FAILED" in out


def test_missing_lockfile_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    (root / "uv.lock").unlink()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "uv.lock: missing file" in out


def test_malformed_json_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, "package.json", '{"version":')
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "malformed JSON" in out and "JSONDecodeError" in out


def test_malformed_toml_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, "pyproject.toml", '[project]\nname = "hermes-agent"\nversion = ')
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "malformed TOML" in out


@pytest.mark.parametrize("bad", ["", None, 123, {}, "not-a-version"])
def test_invalid_package_json_version_fails(tmp_path, capsys, bad):
    # package.json now has its own shape group: a present-but-invalid version
    # fails its own validation ("expected a valid version"), not group equality.
    root = _sandbox(tmp_path)
    _write(
        root,
        "package.json",
        json.dumps({"name": "hermes-agent", "version": bad, "private": True}),
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "package.json has version" in out and "expected a valid version" in out


def test_package_json_not_private_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        "package.json",
        json.dumps({"name": "hermes-agent", "version": VERSION}),
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "package.json: private None != True" in out


def test_agent_skills_claim_drift_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(
        root,
        "docs/agent-skills/example.md",
        "# Example\n\nAdapted for Hermes from addyosmani/agent-skills v9.9.9 (MIT).\n",
    )
    rc, out = _run(root, capsys)
    assert rc == 1
    assert f"docs/agent-skills/example.md has version 9.9.9; expected {CLAIM}" in out


def test_missing_registry_claim_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write(root, "skills/agent-skills/REGISTRY.md", "# Registry\n\nNo claim here.\n")
    rc, out = _run(root, capsys)
    assert rc == 1
    needle = "skills/agent-skills/REGISTRY.md: no agent-skills version claim found"
    assert needle in out


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("name: demo\n", "plugins/demo/plugin.yaml: missing a version field"),
        (
            "name: demo\nversion: not-a-version\n",
            (
                "plugins/demo/plugin.yaml has version not-a-version; "
                "expected a valid version"
            ),
        ),
    ],
)
def test_plugin_manifest_without_valid_version_fails(tmp_path, capsys, text, needle):
    root = _sandbox(tmp_path)
    _write(root, "plugins/demo/plugin.yaml", text)
    rc, out = _run(root, capsys)
    assert rc == 1
    assert needle in out


# --- FW validate-versions parity matrix ---------------------------------------
#
# The FW companion test pins five plugin manifests (one canonical + four
# downstream) x four failure modes, plus invalid downstream version values and
# a real-repository run. D keeps the same five paths (PLUGIN_MANIFEST_PATHS) but
# deliberately treats an absent downstream location as no-counterpart; the
# matrix below pins both the shared contract and that adaptation.

FW_PLUGIN_MANIFESTS = (
    "plugin.json",
    ".codex-plugin/plugin.json",
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
)
FW_DOWNSTREAM_MANIFESTS = FW_PLUGIN_MANIFESTS[1:]


def _manifest_payload(rel: str, version: object) -> dict:
    if rel.endswith("marketplace.json"):
        entry: dict = {"name": "agent-skills"}
        if version is not _OMIT:
            entry["version"] = version
        return {"plugins": [entry]}
    payload: dict = {"name": "agent-skills"}
    if version is not _OMIT:
        payload["version"] = version
    return payload


_OMIT = object()


def _write_all_five_plugin_manifests(root: Path) -> None:
    for rel in FW_PLUGIN_MANIFESTS:
        _write(root, rel, json.dumps(_manifest_payload(rel, PLUGIN_VERSION)))


def test_real_repository_manifests_pass():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "plugin-manifests=5/5" in proc.stdout
    assert proc.stdout.rstrip().endswith("PASSED")
    assert proc.stderr == ""


def test_five_matching_plugin_manifests_pass(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert f"agent-skills-plugin={PLUGIN_VERSION}" in out
    assert "plugin-manifests=5/5" in out
    assert "ERROR" not in out
    assert out.rstrip().endswith("PASSED")


@pytest.mark.parametrize("rel", FW_PLUGIN_MANIFESTS)
def test_all_five_manifests_reject_mismatched_version(tmp_path, capsys, rel):
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    _write(root, rel, json.dumps(_manifest_payload(rel, "9.9.9")))
    rc, out = _run(root, capsys)
    assert rc == 1
    if rel == "plugin.json":
        # Canonical moves to 9.9.9; the first downstream reports the drift.
        assert (
            f".codex-plugin/plugin.json has version {PLUGIN_VERSION}; expected 9.9.9"
            in out
        )
    else:
        assert f"{rel} has version 9.9.9; expected {PLUGIN_VERSION}" in out
    assert "FAILED" in out


@pytest.mark.parametrize("rel", FW_PLUGIN_MANIFESTS)
def test_all_five_manifests_reject_missing_version(tmp_path, capsys, rel):
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    _write(root, rel, json.dumps(_manifest_payload(rel, _OMIT)))
    rc, out = _run(root, capsys)
    assert rc == 1
    if rel == "plugin.json":
        assert "plugin.json is missing a version field" in out
    else:
        assert f"{rel} has version <missing>; expected {PLUGIN_VERSION}" in out
    assert "FAILED" in out


def test_plugin_canonical_missing_file_with_downstream_fails(tmp_path, capsys):
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    (root / "plugin.json").unlink()
    rc, out = _run(root, capsys)
    assert rc == 1
    assert "plugin.json: missing file" in out
    assert "FAILED" in out


@pytest.mark.parametrize("rel", FW_DOWNSTREAM_MANIFESTS)
def test_plugin_downstream_missing_file_is_no_counterpart(tmp_path, capsys, rel):
    # D adaptation: downstream FW locations are probed, not required; only an
    # absent canonical ``plugin.json`` while a downstream exists is an error.
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    (root / rel).unlink()
    rc, out = _run(root, capsys)
    assert rc == 0, out
    assert "plugin-manifests=4/5" in out
    assert out.rstrip().endswith("PASSED")


@pytest.mark.parametrize("rel", FW_PLUGIN_MANIFESTS)
def test_all_five_manifests_reject_malformed_json(tmp_path, capsys, rel):
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    _write(root, rel, '{"version":')
    rc, out = _run(root, capsys)
    assert rc == 1
    assert f"{rel}: malformed JSON" in out
    assert "JSONDecodeError" in out
    assert "FAILED" in out


@pytest.mark.parametrize(
    ("bad", "display"),
    [("", "''"), (None, "<missing>"), (123, "123"), ({}, "{}"),
     ("not-a-version", "not-a-version")],
)
def test_invalid_downstream_plugin_version_fails(tmp_path, capsys, bad, display):
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    rel = ".codex-plugin/plugin.json"
    _write(root, rel, json.dumps(_manifest_payload(rel, bad)))
    rc, out = _run(root, capsys)
    assert rc == 1
    assert f"{rel} has version {display}; expected {PLUGIN_VERSION}" in out
    assert "FAILED" in out


def test_cli_reports_version_errors_on_stdout_with_empty_stderr(tmp_path):
    # D adaptation of FW: validate-versions.js throws to stderr; the D guard
    # prints errors on stdout and leaves stderr empty.
    root = _sandbox(tmp_path)
    _write_all_five_plugin_manifests(root)
    rel = ".claude-plugin/plugin.json"
    _write(root, rel, json.dumps(_manifest_payload(rel, "9.9.9")))
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo-root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert proc.stderr == ""
    assert f"{rel} has version 9.9.9; expected {PLUGIN_VERSION}" in proc.stdout
    assert "FAILED" in proc.stdout
