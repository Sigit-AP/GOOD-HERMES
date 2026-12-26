"""Contract test for the documented staged-secret scan (plan DP-C C10).

The scan surface in D is not a scanner script: it is the git command
documented verbatim in the agent-skills docs —

    git diff --staged -i -G'password|secret|api_key|token' --name-only
    git diff --cached -i -G'password|secret|api_key|token' --name-only

(``--staged`` / ``--cached`` are synonyms.) The framework contract this pins
(``staged-secret-scan-test.js`` FW:5-13,31) is: the staged file must be
*named* in the output while the secret *value* never reaches stdout/stderr —
only a ``--name-only`` pickaxe scan can satisfy that, because any form that
prints matched diff lines leaks the value it was meant to flag.

Plan C10 pins two documents
(``git-workflow-and-versioning/SKILL.md``,
``security-and-hardening/references/security-checklist.md``). An own sweep
of ``skills/agent-skills/**`` found three further copies of the same
documented command (``security-and-hardening/references/hardening-patterns.md``,
``shipping-and-launch/references/security-checklist.md``,
``code-review-and-quality/references/security-checklist.md``); this test
pins the full real surface (exactly those five, one scan each) so a drift
in any copy — including dropping ``--name-only`` — fails here instead of
silently un-pinning a leaking instruction. Changing the surface requires
updating ``PINNED_DOCS`` deliberately.

Test-only per plan: the documented command is executed verbatim (tokenised
with ``shlex`` and run as argv, no shell) against a throwaway git fixture
holding a synthetic sentinel. No scanner is built and no real secret is
ever used.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Framework regex (staged-secret-scan-test.js:31): only a --name-only
# pickaxe scan can satisfy the contract.
SCAN_RE = re.compile(r"git diff --(?:staged|cached) [^`\n]*--name-only")
# Broader negative pin: any staged pickaxe scan (-G) in the skill docs must
# be the --name-only form; a printing variant is exactly the leak.
STAGED_PICKAXE_RE = re.compile(r"git diff --(?:staged|cached) [^\n]*-G")

SENTINEL = "FAKE_SENTINEL_FOR_TEST_ONLY_4b8d2f1a"

# Plan C10 pins (DP-C-plan-scripts-hooks.md:130).
PLAN_PINNED_DOCS = (
    "skills/agent-skills/git-workflow-and-versioning/SKILL.md",
    "skills/agent-skills/security-and-hardening/references/security-checklist.md",
)
# Same documented command found by own sweep of skills/agent-skills/**;
# pinning them too keeps every copy of the instruction under the contract.
EXTRA_PINNED_DOCS = (
    "skills/agent-skills/security-and-hardening/references/hardening-patterns.md",
    "skills/agent-skills/shipping-and-launch/references/security-checklist.md",
    "skills/agent-skills/code-review-and-quality/references/security-checklist.md",
)
PINNED_DOCS = PLAN_PINNED_DOCS + EXTRA_PINNED_DOCS

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="git not installed")

_GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Staged Secret Scan Test",
    "GIT_AUTHOR_EMAIL": "secret-scan@example.invalid",
    "GIT_COMMITTER_NAME": "Staged Secret Scan Test",
    "GIT_COMMITTER_EMAIL": "secret-scan@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [GIT, "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_GIT_ENV,
        check=True,
    )


def _fixture_repo(tmp_path: Path, name: str, filename: str, contents: str) -> Path:
    repo = tmp_path / name
    repo.mkdir()
    subprocess.run(
        [GIT, "init", "-q", str(repo)],
        capture_output=True, text=True, env=_GIT_ENV, check=True,
    )
    (repo / filename).write_text(contents, encoding="utf-8")
    _git(repo, "add", filename)
    return repo


@pytest.fixture()
def secret_repo(tmp_path: Path) -> Path:
    """Staged file whose diff line matches the pickaxe and carries the sentinel."""
    return _fixture_repo(tmp_path, "secret", "config.env", f"API_KEY={SENTINEL}\n")


@pytest.fixture()
def clean_repo(tmp_path: Path) -> Path:
    return _fixture_repo(tmp_path, "clean", "notes.txt", "nothing sensitive here\n")


def _documented_scan(rel: str) -> str:
    path = REPO_ROOT / rel
    assert path.is_file(), f"pinned doc vanished (update PINNED_DOCS deliberately): {rel}"
    matches = SCAN_RE.findall(path.read_text(encoding="utf-8"))
    assert len(matches) == 1, (
        f"{rel} must document exactly one --name-only staged-secret scan, "
        f"found {len(matches)}"
    )
    return matches[0]


def _run_documented(command: str, repo: Path) -> subprocess.CompletedProcess:
    argv = shlex.split(command, posix=True)
    assert argv[0] == "git" and "--name-only" in argv, argv
    return subprocess.run(
        [GIT, "-C", str(repo), *argv[1:]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_GIT_ENV,
        check=False,
    )


def test_pinned_docs_each_document_exactly_one_name_only_scan():
    for rel in PINNED_DOCS:
        command = _documented_scan(rel)
        assert command.startswith("git diff --"), command


def test_documented_surface_is_exactly_the_pinned_set():
    """No unpinned copy of the instruction may exist under skills/agent-skills.

    Reports/changelogs elsewhere quoting the command are not instructions
    and are out of this sweep's scope by design.
    """
    found = set()
    for path in (REPO_ROOT / "skills" / "agent-skills").rglob("*.md"):
        if SCAN_RE.search(path.read_text(encoding="utf-8", errors="replace")):
            found.add(path.relative_to(REPO_ROOT).as_posix())
    assert found == set(PINNED_DOCS), (
        f"staged-scan surface drifted: extra={sorted(found - set(PINNED_DOCS))} "
        f"missing={sorted(set(PINNED_DOCS) - found)}"
    )


def test_no_staged_pickaxe_without_name_only_in_skill_docs():
    offenders = []
    for path in (REPO_ROOT / "skills" / "agent-skills").rglob("*.md"):
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
        ):
            if STAGED_PICKAXE_RE.search(line) and "--name-only" not in line:
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}: {line.strip()}")
    assert offenders == [], "staged -G scan without --name-only would leak values:\n" + "\n".join(offenders)


@pytest.mark.parametrize("rel", PINNED_DOCS)
def test_documented_scan_names_file_never_secret(rel, secret_repo, clean_repo):
    command = _documented_scan(rel)

    hit = _run_documented(command, secret_repo)
    assert hit.returncode == 0, hit.stderr
    assert "config.env" in hit.stdout, f"{rel}: the staged file must be named"
    assert SENTINEL not in hit.stdout + hit.stderr, (
        f"{rel}: the secret value must never be printed"
    )

    miss = _run_documented(command, clean_repo)
    assert miss.returncode == 0, miss.stderr
    assert (miss.stdout + miss.stderr).strip() == "", (
        f"{rel}: a clean diff must print nothing"
    )


def test_control_without_name_only_would_leak(secret_repo):
    """Sensitivity control: the same fixture DOES leak without --name-only,
    proving the assertions above can distinguish the safe form."""
    leaked = _git(
        secret_repo, "diff", "--staged", "-i",
        "-Gpassword|secret|api_key|token",
    )
    assert SENTINEL in leaked.stdout
    safe = _git(
        secret_repo, "diff", "--staged", "-i",
        "-Gpassword|secret|api_key|token", "--name-only",
    )
    assert "config.env" in safe.stdout and SENTINEL not in safe.stdout
