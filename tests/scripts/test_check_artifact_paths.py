"""scripts/ci/check_artifact_paths.py (C11): FW validate-artifact-paths padanan.

Cases port the FW companion test ``validate-artifact-paths-test.js`` (read
own) onto the D contract: canonical paths pass, drifted producer/consumer
paths fail with file+line, absent guarded files are skipped, unrelated
markdown and filename tails are not false positives, and every command
surface is guarded. Two deliberate D deviations from the FW test are pinned
explicitly: the skills live under ``skills/agent-skills/`` and the
``docs/SPEC.md`` alternate is outside ``ARTIFACT_ALLOWLIST_D`` (narrowest
allowlist consistent with DM8 + probe C1; see DB-C11-build.md). Sole
``docs/SPEC.md`` mentions remain violations; only a /build consumer line
enumerating it as fallback alongside ``SPEC.md`` is exempt (PRES-1 trio).
"""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci" / "check_artifact_paths.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_artifact_paths", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@pytest.fixture()
def guarded(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    return mod, tmp_path


def test_passes_when_producers_and_consumers_use_canonical_paths(guarded, capsys):
    mod, root = guarded
    _write(root, ".claude/commands/spec.md", "Save the spec as `SPEC.md` in the project root.\n")
    _write(root, ".claude/commands/plan.md", "Save the plan to `tasks/plan.md` and task list to `tasks/todo.md`.\n")
    _write(root, ".claude/commands/build.md", "Look for a spec at `SPEC.md`. Require `tasks/plan.md`.\n")
    _write(
        root,
        "skills/agent-skills/spec-driven-development/SKILL.md",
        "Save the plan to `tasks/plan.md` and the task list to `tasks/todo.md`.\n",
    )
    _write(
        root,
        "skills/agent-skills/planning-and-task-breakdown/SKILL.md",
        "Save to `tasks/plan.md` and `tasks/todo.md`.\n",
    )

    assert mod.main([]) == 0
    out = capsys.readouterr().out
    assert "5 files checked \u2014 0 error(s) \u2014 PASSED" in out


def test_fails_when_a_producer_drifts_to_an_unapproved_path(guarded, capsys):
    mod, root = guarded
    _write(root, ".claude/commands/spec.md", "Save the spec to `docs/features/[feature-name]/spec.md`.\n")
    _write(root, ".claude/commands/plan.md", "Save the plan to `docs/features/[feature-name]/plan.md`.\n")
    _write(root, ".claude/commands/build.md", "Require a spec at `SPEC.md` and a plan at `tasks/plan.md`.\n")

    assert mod.main([]) == 1
    out = capsys.readouterr().out
    assert "docs/features/[feature-name]/spec.md" in out
    assert "docs/features/[feature-name]/plan.md" in out
    assert "error(s) \u2014 FAILED" in out


def test_reports_the_offending_file_and_line_number(guarded, capsys):
    mod, root = guarded
    _write(root, ".claude/commands/plan.md", "Intro line.\nSave the plan to `plan.md` in the root.\n")

    assert mod.main([]) == 1
    out = capsys.readouterr().out
    assert ".claude/commands/plan.md" in out
    assert "L2:" in out


def test_docs_spec_alternate_is_outside_the_narrow_d_allowlist(guarded, capsys):
    # FW accepts docs/SPEC.md (validate-artifact-paths.js:37, FW test :83-91).
    # D's ARTIFACT_ALLOWLIST_D deliberately excludes it: DM8:90 names only the
    # 3 canonical paths and no D pipeline file references docs/SPEC.md.
    mod, root = guarded
    _write(root, ".claude/commands/build.md", "Look for the spec at `docs/SPEC.md`.\n")

    assert mod.main([]) == 1
    out = capsys.readouterr().out
    assert "L1: docs/SPEC.md" in out
    assert "1 error(s) \u2014 FAILED" in out


def test_build_consumer_fallback_alternate_alongside_canonical_passes(guarded, capsys):
    # PRES-1 trio (byte-identical FW copies): each /build consumer enumerates
    # docs/SPEC.md only as a fallback next to canonical SPEC.md on the same
    # line (FW: alternate accepted by /build). Not a canonical claim.
    mod, root = guarded
    body = (
        "Look only for a spec at a known path: `SPEC.md` at the repo root, "
        "`docs/SPEC.md`, or a file under `spec/`.\n"
        "Outside expected planning artifacts (`SPEC.md`, `docs/SPEC.md`, "
        "`tasks/plan.md`, `tasks/todo.md`), stop.\n"
    )
    for rel in (".claude/commands/build.md", ".gemini/commands/build.toml", "commands/build.toml"):
        _write(root, rel, body)
        assert mod.find_violations(rel) == []

    assert mod.main([]) == 0
    assert "3 files checked \u2014 0 error(s) \u2014 PASSED" in capsys.readouterr().out


def test_docs_spec_alternate_in_producer_still_fails(guarded, capsys):
    # The fallback exemption is build-consumer only: a producer line naming
    # both paths still claims docs/SPEC.md as an output location.
    mod, root = guarded
    _write(root, ".claude/commands/spec.md", "Save the spec as `SPEC.md` or `docs/SPEC.md`.\n")

    assert mod.find_violations(".claude/commands/spec.md") == [(1, "docs/SPEC.md")]
    assert mod.main([]) == 1
    assert "1 error(s) \u2014 FAILED" in capsys.readouterr().out


def test_allowlist_comparison_is_case_sensitive(guarded):
    mod, root = guarded
    _write(
        root,
        ".claude/commands/spec.md",
        "Lower `spec.md`, mixed `Tasks/Plan.md`, canonical `SPEC.md` and `tasks/plan.md`.\n",
    )

    violations = mod.find_violations(".claude/commands/spec.md")
    assert violations == [(1, "spec.md"), (1, "Tasks/Plan.md")]


def test_ignores_non_artifact_markdown_references(guarded, capsys):
    mod, root = guarded
    _write(
        root,
        "skills/agent-skills/spec-driven-development/SKILL.md",
        "See `SKILL.md` and `references/testing-patterns.md`. Save the plan to `tasks/plan.md`.\n",
    )

    assert mod.main([]) == 0
    assert "1 files checked \u2014 0 error(s) \u2014 PASSED" in capsys.readouterr().out


def test_does_not_mistake_the_tail_of_an_unrelated_filename(guarded, capsys):
    mod, root = guarded
    _write(
        root,
        "skills/agent-skills/planning-and-task-breakdown/SKILL.md",
        "Attach `test-plan.md` and `release_todo.md`. Save the plan to `tasks/plan.md`.\n",
    )

    assert mod.main([]) == 0
    assert "1 files checked \u2014 0 error(s) \u2014 PASSED" in capsys.readouterr().out


def test_skips_guarded_files_that_do_not_exist(guarded, capsys):
    mod, root = guarded
    _write(root, ".claude/commands/spec.md", "Save the spec as `SPEC.md`.\n")

    assert mod.main([]) == 0
    out = capsys.readouterr().out
    assert "1 files checked \u2014 0 error(s) \u2014 PASSED" in out
    assert mod.find_violations(".claude/commands/build.md") is None


def test_fails_when_a_gemini_command_drifts(guarded, capsys):
    mod, root = guarded
    _write(root, ".claude/commands/spec.md", "Save the spec as `SPEC.md` in the project root.\n")
    _write(
        root,
        ".gemini/commands/spec.toml",
        'description = "Start spec-driven development"\n\nprompt = """\n'
        "Save the spec to `docs/features/[feature-name]/spec.md`.\n"
        '"""\n',
    )

    assert mod.main([]) == 1
    out = capsys.readouterr().out
    assert ".gemini/commands/spec.toml" in out
    assert "L4: docs/features/[feature-name]/spec.md" in out
    assert "1 error(s) \u2014 FAILED" in out


def test_fails_when_a_root_toml_consumer_drifts(guarded, capsys):
    mod, root = guarded
    _write(
        root,
        "commands/planning.toml",
        'prompt = """\nSave the plan to `tasks/plan.md` and '
        'the task list to `tasks/todo.md`.\n"""\n',
    )
    _write(root, "commands/build.toml", 'prompt = """\nRead the plan from `planning/plan.md` before starting.\n"""\n')

    assert mod.main([]) == 1
    out = capsys.readouterr().out
    assert "commands/build.toml" in out
    assert "planning/plan.md" in out


def test_passes_when_all_three_command_surfaces_agree(guarded, capsys):
    mod, root = guarded
    for directory in (".claude/commands", ".gemini/commands", "commands"):
        ext = "md" if directory == ".claude/commands" else "toml"
        plan_stem = "plan" if directory == ".claude/commands" else "planning"
        _write(root, f"{directory}/spec.{ext}", "Save the spec as `SPEC.md`.\n")
        _write(root, f"{directory}/{plan_stem}.{ext}", "Save to `tasks/plan.md` and `tasks/todo.md`.\n")
        _write(root, f"{directory}/build.{ext}", "Require `SPEC.md`, and `tasks/plan.md`.\n")

    assert mod.main([]) == 0
    assert "9 files checked \u2014 0 error(s) \u2014 PASSED" in capsys.readouterr().out


def test_guards_the_copilot_setup_doc(guarded, capsys):
    mod, root = guarded
    _write(root, "docs/copilot-setup.md", "Read `tasks/plan.md`, then write the spec to `specs/[name]/spec.md`.\n")

    assert mod.main([]) == 1
    out = capsys.readouterr().out
    assert "docs/copilot-setup.md" in out
    assert "specs/[name]/spec.md" in out


def test_subprocess_sandbox_matches_fw_spawn_contract(tmp_path):
    # FW test copies the validator into a sandbox and spawns it with no args;
    # the D padanan keeps that contract (root derived from __file__).
    sandbox = tmp_path / "sandbox"
    dest = sandbox / "scripts" / "ci" / "check_artifact_paths.py"
    dest.parent.mkdir(parents=True)
    shutil.copyfile(SCRIPT, dest)

    _write(sandbox, ".claude/commands/plan.md", "Intro line.\nSave the plan to `plan.md` in the root.\n")
    bad = subprocess.run(
        [sys.executable, str(dest)], cwd=sandbox, capture_output=True,
        text=True, encoding="utf-8", check=False,
    )
    assert bad.returncode == 1
    assert "L2: plan.md" in bad.stdout

    _write(sandbox, ".claude/commands/plan.md", "Save the plan to `tasks/plan.md`.\n")
    good = subprocess.run(
        [sys.executable, str(dest)], cwd=sandbox, capture_output=True,
        text=True, encoding="utf-8", check=False,
    )
    assert good.returncode == 0
    assert "1 files checked \u2014 0 error(s) \u2014 PASSED" in good.stdout


def test_real_tree_pipeline_files_are_clean():
    mod = _load()
    present = {
        rel: mod.find_violations(rel, root=REPO)
        for rel in mod.GUARDED_FILES
    }
    checked = {rel: v for rel, v in present.items() if v is not None}
    # The two D-located skill files exist in the real tree and must be guarded.
    assert "skills/agent-skills/spec-driven-development/SKILL.md" in checked
    assert "skills/agent-skills/planning-and-task-breakdown/SKILL.md" in checked
    assert all(v == [] for v in checked.values()), checked
    assert mod.main([]) == 0


def test_spec_driven_development_module_specs_live_under_spec_dir():
    # FW validate-artifact-paths-test.js:195-201 pins the skill's own text:
    # the capability map and per-module specs live under ``spec/``, not at
    # the project root. The D vendored path is ``skills/agent-skills/``.
    skill = (
        REPO
        / "skills"
        / "agent-skills"
        / "spec-driven-development"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "spec/capability-map.md" in skill
    assert "spec/SPEC-identity.md" in skill
    assert "at the project root and each module" not in skill
