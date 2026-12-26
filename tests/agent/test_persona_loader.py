"""B-PC-01: persona loader (``get_persona``) — fail-closed, two-root resolution.

Covers agent/agent_skills_quality.py ``PERSONAS`` lookup: the five known
names load their exact repo-copy bodies; unknown/traversal-shaped names
raise instead of falling back; resolution tries the profile root (user
definitions win, GAS-P11c) before the repo root (derived from the module
file, not cwd).
"""

from pathlib import Path

import pytest

import agent.agent_skills_quality as quality
from agent.agent_skills_quality import PERSONAS, get_persona

REPO = Path(__file__).resolve().parents[2]

# Characteristic heading(s) proving each body really loaded (plan gate 1).
EXPECTED_MARKERS = {
    "code-reviewer": ("## Review Framework",),
    "test-engineer": ("# Test Engineer", "## Approach"),
    "security-auditor": ("# Security Auditor", "### 1. Input Handling"),
    "web-performance-auditor": ("# Web Performance Auditor", "## Operating Modes"),
    "accessibility-auditor": ("# Accessibility Auditor", "### 1. Keyboard Navigation"),
}


def test_personas_key_set_unchanged():
    assert set(PERSONAS) == set(EXPECTED_MARKERS)


def test_all_five_known_personas_load_exact_repo_text(tmp_path, monkeypatch):
    # Profile-first resolution (GAS-P11c): pin the profile empty so the
    # bundled repo copies are the ones that must load, deterministically.
    empty_profile = tmp_path / "empty-profile"
    empty_profile.mkdir()
    monkeypatch.setattr(quality, "_profile_root", lambda: empty_profile)
    for name, rel in PERSONAS.items():
        result = get_persona(name)
        assert result.name == name
        assert result.text.strip(), f"{name}: empty persona text"
        assert result.text == (REPO / rel).read_text(encoding="utf-8"), (
            f"{name}: loaded text differs from repo copy at {rel}"
        )
        assert result.path.resolve() == (REPO / rel).resolve()
        # Mapping-style access mirrors the plan's {name, path, text} shape.
        assert result["name"] == name
        assert result["text"] == result.text
        for marker in EXPECTED_MARKERS[name]:
            assert marker in result.text, f"{name}: missing heading {marker!r}"


@pytest.mark.parametrize(
    "bad",
    [
        "no-such-persona",
        "code-reviewer/extra",
        "../code-reviewer",
        "..",
        "code-reviewer/../test-engineer",
        "/etc/passwd",
        "skills/agent-skills/code-review-and-quality/references/persona-code-reviewer.md",
        "",
        "CODE-REVIEWER",
        " code-reviewer",
        "code-reviewer ",
        None,
        ["code-reviewer", "code-reviewer"],
    ],
)
def test_unknown_or_traversal_persona_fails_closed(bad):
    with pytest.raises(ValueError):
        get_persona(bad)


def test_profile_root_preferred_over_repo(tmp_path, monkeypatch):
    # GAS-P11c: a user-defined persona in the profile wins over the bundled
    # repo copy (framework "user-level definitions win by design"). Pin
    # changed explicitly from B-PC-01's repo-first; see FIX-3 report.
    profile = tmp_path / "profile"
    rel = PERSONAS["code-reviewer"]
    remainder = rel[len("skills/") :]
    profile_file = profile / "skills" / remainder
    profile_file.parent.mkdir(parents=True)
    sentinel = "# code-reviewer.md\n\nPROFILE-WINS SENTINEL\n## Review Framework\n"
    profile_file.write_text(sentinel, encoding="utf-8")
    monkeypatch.setattr(quality, "_profile_root", lambda: profile)
    result = get_persona("code-reviewer")
    assert result.path.resolve() == profile_file.resolve()
    assert result.text == sentinel


def test_profile_fallback_when_repo_file_absent(tmp_path, monkeypatch):
    empty_repo = tmp_path / "repo"
    empty_repo.mkdir()
    profile = tmp_path / "profile"
    rel = PERSONAS["code-reviewer"]
    remainder = rel[len("skills/") :]
    profile_file = profile / "skills" / remainder
    profile_file.parent.mkdir(parents=True)
    sentinel = "# code-reviewer.md\n\nPROFILE-ONLY SENTINEL\n## Review Framework\n"
    profile_file.write_text(sentinel, encoding="utf-8")

    monkeypatch.setattr(quality, "_repo_root", lambda: empty_repo)
    monkeypatch.setattr(quality, "_profile_root", lambda: profile)

    result = get_persona("code-reviewer")
    assert result.name == "code-reviewer"
    assert result.text == sentinel
    assert result.path == profile_file


def test_missing_in_both_roots_fails_naming_persona_and_roots(tmp_path, monkeypatch):
    empty_repo = tmp_path / "repo"
    empty_profile = tmp_path / "profile"
    empty_repo.mkdir()
    empty_profile.mkdir()
    monkeypatch.setattr(quality, "_repo_root", lambda: empty_repo)
    monkeypatch.setattr(quality, "_profile_root", lambda: empty_profile)

    with pytest.raises(FileNotFoundError) as excinfo:
        get_persona("test-engineer")
    message = str(excinfo.value)
    assert "test-engineer" in message
    assert str(empty_repo / PERSONAS["test-engineer"]) in message
    remainder = PERSONAS["test-engineer"][len("skills/") :]
    assert str(empty_profile / "skills" / remainder) in message


# ── GAS-P03: generic persona resolution (no PERSONAS dict entry) ──


def test_generic_persona_resolves_from_profile_file_without_dict_entry(tmp_path, monkeypatch):
    assert "contract-reviewer" not in PERSONAS
    profile = tmp_path / "profile"
    persona_file = (
        profile / "skills" / "agent-skills" / "dummy-skill" / "references" / "persona-contract-reviewer.md"
    )
    persona_file.parent.mkdir(parents=True)
    sentinel = "# Contract Reviewer\n\nGENERIC PROFILE SENTINEL\n"
    persona_file.write_text(sentinel, encoding="utf-8")
    monkeypatch.setattr(quality, "_profile_root", lambda: profile)
    result = get_persona("contract-reviewer")
    assert result.name == "contract-reviewer"
    assert result.path == persona_file
    assert result.text == sentinel


def test_generic_persona_resolves_from_repo_agents_file(tmp_path, monkeypatch):
    assert "release-engineer" not in PERSONAS
    repo = tmp_path / "repo"
    persona_file = repo / "agents" / "release-engineer.md"
    persona_file.parent.mkdir(parents=True)
    sentinel = "# Release Engineer\n\nGENERIC REPO SENTINEL\n"
    persona_file.write_text(sentinel, encoding="utf-8")
    empty_profile = tmp_path / "profile"
    empty_profile.mkdir()
    monkeypatch.setattr(quality, "_repo_root", lambda: repo)
    monkeypatch.setattr(quality, "_profile_root", lambda: empty_profile)
    result = get_persona("release-engineer")
    assert result.name == "release-engineer"
    assert result.path == persona_file
    assert result.text == sentinel


def test_generic_unknown_safe_name_still_fails_closed(tmp_path, monkeypatch):
    empty_repo = tmp_path / "repo"
    empty_profile = tmp_path / "profile"
    empty_repo.mkdir()
    empty_profile.mkdir()
    monkeypatch.setattr(quality, "_repo_root", lambda: empty_repo)
    monkeypatch.setattr(quality, "_profile_root", lambda: empty_profile)
    with pytest.raises(ValueError, match="unknown persona"):
        get_persona("ghost-reviewer")
