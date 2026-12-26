"""scripts/ci/check_reference_links.py: references/*.md resolution, GitHub
heading anchors, and canonical shared/ spellings.

Behavioral port of the framework sandbox cases (broken link, broken anchor,
non-canonical shared spelling, valid link) against the Python checker,
including CommonMark fence handling and the D layout
(``skills/agent-skills/<skill>/`` with colocated reference copies).
"""

import importlib.util
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[2] / "scripts" / "ci" / "check_reference_links.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("check_reference_links", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses resolve annotations via sys.modules
    spec.loader.exec_module(mod)
    return mod


def _write(root: Path, rel: str, content: str, newline: str = "\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.replace("\n", newline).encode("utf-8"))
    return path


def _copy_shared(root: Path, skill: str, name: str) -> None:
    source = root / "references" / name
    copy = root / "skills" / skill / "references" / "shared" / name
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_bytes(source.read_bytes())


def _run(root: Path, *extra: str) -> tuple[int, str]:
    mod = _load()
    out = io.StringIO()
    with redirect_stdout(out):
        code = mod.main(
            ["--skills-dir", str(root / "skills"), "--root", str(root), *extra]
        )
    return code, out.getvalue()


def _kinds(root: Path) -> dict[str, int]:
    mod = _load()
    return mod.collect_violations(root, root / "skills").by_kind()


def _sandbox(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "skills").mkdir(parents=True)
    return root


# --- resolution: the core rule -------------------------------------------------


def test_passes_when_skill_reaches_shared_checklist_through_local_copy(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/definition-of-done.md", "# Definition of Done\n")
    _copy_shared(root, "using-agent-skills", "definition-of-done.md")
    _write(
        root,
        "skills/using-agent-skills/SKILL.md",
        "See `references/shared/definition-of-done.md`.\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out
    assert _kinds(root) == {"missing": 0, "outside": 0, "anchor": 0, "spelling": 0}


def test_fails_when_link_escapes_the_skill(tmp_path):
    # The file exists at the root, but a per-skill install copies only the skill.
    root = _sandbox(tmp_path)
    _write(root, "references/definition-of-done.md", "# Definition of Done\n")
    _write(
        root,
        "skills/using-agent-skills/SKILL.md",
        "See `../../references/definition-of-done.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert (
        "L1: ../../references/definition-of-done.md — resolves to references/definition-of-done.md, outside the skill"
        in out
    )
    assert _kinds(root)["outside"] == 1


def test_fails_when_shared_checklist_linked_as_if_colocated(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/definition-of-done.md", "# Definition of Done\n")
    _write(
        root,
        "skills/using-agent-skills/SKILL.md",
        "See `references/definition-of-done.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "1 skills checked — 1 error(s) — FAILED" in out
    assert (
        "resolves to skills/using-agent-skills/references/definition-of-done.md" in out
    )
    assert _kinds(root)["missing"] == 1


def test_checks_markdown_link_syntax_not_just_backticks(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/definition-of-done.md", "# Definition of Done\n")
    _write(
        root,
        "skills/using-agent-skills/SKILL.md",
        "See [DoD](references/definition-of-done.md).\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "L1: references/definition-of-done.md" in out


def test_passes_when_skill_colocates_its_own_references(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "skills/dataviz/references/palette.md", "# Palette\n")
    _write(root, "skills/dataviz/SKILL.md", "See `references/palette.md`.\n")

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


def test_reference_file_links_shared_copy_next_to_it(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    _copy_shared(root, "hardening", "security-checklist.md")
    _write(
        root, "skills/hardening/SKILL.md", "See [patterns](references/patterns.md).\n"
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "Shared checklists live in `../references/shared/security-checklist.md`.\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "✓  skills/hardening/references/patterns.md" in out


def test_reference_file_three_levels_up_escapes_the_skill(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    _write(
        root, "skills/hardening/SKILL.md", "See [patterns](references/patterns.md).\n"
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "Shared checklists live in `../../../references/security-checklist.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "✗  skills/hardening/references/patterns.md" in out
    assert "outside the skill" in out
    assert _kinds(root)["outside"] == 1


def test_reference_file_with_skill_md_prefix_misses(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    _write(
        root, "skills/hardening/SKILL.md", "See [patterns](references/patterns.md).\n"
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "# Patterns\n\nSee `../../references/security-checklist.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "✓  skills/hardening/SKILL.md" in out
    assert (
        "L3: ../../references/security-checklist.md — resolves to skills/references/security-checklist.md"
        in out
    )
    assert "1 skills checked — 1 error(s) — FAILED" in out


def test_narrow_rule_inside_reference_file(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root, "skills/hardening/SKILL.md", "See [patterns](references/patterns.md).\n"
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "Record findings in `SECURITY.md` or `docs/threat-model.md`. See also `other-patterns.md`.\n"
        "\n```markdown\n[wrong on purpose](../../references/security-checklist.md)\n```\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


def test_counts_errors_from_skill_and_reference_files_together(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root, "skills/hardening/SKILL.md", "See `references/security-checklist.md`.\n"
    )
    _write(
        root,
        "skills/hardening/references/a.md",
        "See `../../references/security-checklist.md`.\n",
    )
    _write(root, "skills/hardening/references/b.md", "See `../references/a.md`.\n")
    _write(
        root,
        "skills/hardening/references/notes.txt",
        "See ../../references/security-checklist.md\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "✗  skills/hardening/references/a.md" in out
    assert "✓  skills/hardening/references/b.md" in out
    assert "notes.txt" not in out
    assert "1 skills checked — 2 error(s) — FAILED" in out


def test_missing_target_reported_per_link(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    _write(root, "references/performance-checklist.md", "# Performance\n")
    _write(
        root,
        "skills/code-review-and-quality/SKILL.md",
        "See `references/security-checklist.md`.\nAnd `references/performance-checklist.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "1 skills checked — 2 error(s) — FAILED" in out


def test_fails_when_outside_link_points_at_missing_checklist(tmp_path):
    # FW case 11: the path leaves the skill AND the named file does not exist.
    # D classifies it as missing (the target cannot be read) rather than
    # outside, because existence is checked first; the run still fails and
    # names the link.
    root = _sandbox(tmp_path)
    _write(root, "references/definition-of-done.md", "# Definition of Done\n")
    _write(
        root,
        "skills/shipping-and-launch/SKILL.md",
        "See `../../references/renamed.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "L1: ../../references/renamed.md" in out
    assert "which does not exist" in out
    assert "1 skills checked — 1 error(s) — FAILED" in out
    assert _kinds(root)["missing"] == 1


def test_ignores_paths_that_are_not_reference_links(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/definition-of-done.md", "# Definition of Done\n")
    _copy_shared(root, "planning-and-task-breakdown", "definition-of-done.md")
    _write(
        root,
        "skills/planning-and-task-breakdown/SKILL.md",
        "Save the task list to `tasks/todo.md` and the plan to `tasks/plan.md`.\n"
        "Record findings in `PERF.md` or `docs/ideas/[idea-name].md`.\n"
        "Related: `skills/incremental-implementation/SKILL.md`.\n"
        "See `references/shared/definition-of-done.md`.\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


# --- fenced blocks are examples, not links --------------------------------------


def test_fenced_example_exempt_but_real_link_after_fence_reported(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/using-agent-skills/SKILL.md",
        "```markdown\n[shown as an example](references/example-only.md)\n```\n"
        "\nSee `references/definition-of-done.md`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "1 skills checked — 1 error(s) — FAILED" in out
    assert "L5: references/definition-of-done.md" in out


def test_fence_exemption_follows_commonmark(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/using-agent-skills/SKILL.md",
        "~~~markdown\n[a](references/missing-a.md)\n```\n[b](references/missing-b.md)\n~~~\n"
        "\n   ```markdown\n[c](references/missing-c.md)\n   `````\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "0 error(s) — PASSED" in out


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_inline_backticks_do_not_hide_subsequent_links(tmp_path, newline):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/example/SKILL.md",
        "```js``` is inline code, not a fence opener.\nSee [missing](references/missing.md).\n",
        newline=newline,
    )

    code, out = _run(root)
    assert code == 1, out
    assert "L2: references/missing.md" in out
    assert "1 skills checked — 1 error(s) — FAILED" in out


@pytest.mark.parametrize("marker", ["```", "~~~"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_trailing_text_does_not_close_fence(tmp_path, marker, newline):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/example/SKILL.md",
        f"{marker}markdown\n{marker} still part of the example\n"
        "[example](references/example-only.md)\n"
        f"{marker} \t\n[real link](references/missing.md)\n",
        newline=newline,
    )

    code, out = _run(root)
    assert code == 1, out
    assert "L5: references/missing.md" in out
    assert "1 skills checked — 1 error(s) — FAILED" in out
    assert "example-only.md" not in out


def test_tilde_fence_info_may_contain_backticks(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/example/SKILL.md",
        "~~~example `code`\n[example](references/example-only.md)\n~~~\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


# --- anchors --------------------------------------------------------------------


def _hardening_skill(root: Path, link: str) -> None:
    _write(root, "skills/hardening/SKILL.md", f"See [patterns]({link}).\n")


def test_anchor_matching_a_heading_passes(tmp_path):
    root = _sandbox(tmp_path)
    _hardening_skill(root, "references/patterns.md#cross-site-scripting-xss")
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "# Patterns\n\n## Cross-Site Scripting (XSS)\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


def test_anchor_matching_no_heading_fails(tmp_path):
    root = _sandbox(tmp_path)
    _hardening_skill(root, "references/patterns.md#injection")
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "# Patterns\n\n## Injection attacks\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert (
        "L1: references/patterns.md#injection — no heading in "
        "skills/hardening/references/patterns.md produces #injection" in out
    )
    assert "1 skills checked — 1 error(s) — FAILED" in out
    assert "GitHub's heading slugs" in out
    # The path was right, so the path hint would only mislead.
    assert "Link a shared checklist" not in out
    assert _kinds(root)["anchor"] == 1


def test_repeated_heading_gets_minus_1_suffix(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/hardening/SKILL.md",
        "See [first](references/patterns.md#example).\n"
        "See [second](references/patterns.md#example-1).\n"
        "See [third](references/patterns.md#example-2).\n",
    )
    _write(
        root, "skills/hardening/references/patterns.md", "## Example\n\n## Example\n"
    )

    code, out = _run(root)
    assert code == 1, out
    assert "L3: references/patterns.md#example-2 — no heading" in out
    assert "L1:" not in out and "L2:" not in out
    assert "1 skills checked — 1 error(s) — FAILED" in out


def test_slugs_come_from_rendered_heading_text(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/hardening/SKILL.md",
        "See [a](references/patterns.md#why-this-is-not-a-ship-job).\n"
        "See [b](references/patterns.md#owasp-top-10).\n"
        "See [c](references/patterns.md#snake_case-names-stay).\n"
        "See [d](references/patterns.md#closing-hashes).\n",
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "### Why this is *not* a `/ship` job\n"
        "## [OWASP](https://owasp.org/Top10/) Top 10\n"
        "## snake_case names stay\n"
        "## Closing hashes ##\n",
    )

    code, out = _run(root)
    assert code == 0, out


def test_markup_inside_code_span_stays_in_slug(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/hardening/SKILL.md",
        "See [a](references/patterns.md#use-dialog-for-modals).\n"
        "See [b](references/patterns.md#the-docsurl-link-form).\n",
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "## Use `<dialog>` for modals\n## The `[docs](url)` link form\n",
    )

    code, out = _run(root)
    assert code == 0, out


def test_heading_like_line_inside_fence_is_not_an_anchor(tmp_path):
    root = _sandbox(tmp_path)
    _hardening_skill(root, "references/patterns.md#chrome-devtools")
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "# Patterns\n\n```bash\n# Chrome DevTools\n```\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "#chrome-devtools — no heading" in out


def test_anchors_resolve_from_reference_file_to_shared_checklist(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "references/security-checklist.md",
        "# Security\n\n## OWASP Top 10 Quick Reference\n",
    )
    _copy_shared(root, "hardening", "security-checklist.md")
    _hardening_skill(root, "references/patterns.md")
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "See `../references/shared/security-checklist.md#owasp-top-10-quick-reference`.\n"
        "See `../references/shared/security-checklist.md#destructive-path-operations`.\n",
    )

    code, out = _run(root)
    assert code == 1, out
    assert "✗  skills/hardening/references/patterns.md" in out
    assert (
        "L2: ../references/shared/security-checklist.md#destructive-path-operations — no heading in "
        "skills/hardening/references/shared/security-checklist.md" in out
    )
    assert "L1:" not in out


def test_missing_file_reported_once_not_again_for_its_anchor(tmp_path):
    root = _sandbox(tmp_path)
    _hardening_skill(root, "references/renamed.md#injection")

    code, out = _run(root)
    assert code == 1, out
    assert (
        "L1: references/renamed.md — resolves to skills/hardening/references/renamed.md, "
        "which does not exist" in out
    )
    assert "1 skills checked — 1 error(s) — FAILED" in out


def test_slug_collision_with_literal_suffix_heading(tmp_path):
    root = _sandbox(tmp_path)
    _hardening_skill(root, "references/patterns.md#example-1-1")
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "## Example\n\n## Example\n\n## Example-1\n",
    )

    code, out = _run(root)
    assert code == 0, out


def test_duplicate_skips_slug_occupied_by_earlier_literal_heading(tmp_path):
    root = _sandbox(tmp_path)
    _hardening_skill(root, "references/patterns.md#example-2")
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "## Example\n\n## Example-1\n\n## Example\n",
    )

    code, out = _run(root)
    assert code == 0, out


def test_slugify_unicode_and_punctuation():
    mod = _load()
    assert mod.slugify("Cross-Site Scripting (XSS)") == "cross-site-scripting-xss"
    assert mod.slugify("Über Café: Menü!") == "über-café-menü"
    assert mod.slugify("snake_case names stay") == "snake_case-names-stay"
    assert (
        mod.slugify("Why *this* is not a `/ship` job") == "why-this-is-not-a-ship-job"
    )


# --- canonical shared/ spellings --------------------------------------------------


_SPELLING_CASES = [
    (
        "SKILL.md",
        "./references/shared/security-checklist.md",
        "write `references/shared/security-checklist.md`",
    ),
    (
        "SKILL.md",
        "./references/shared/renamed.md",
        "write `references/shared/renamed.md`; references/renamed.md does not exist either",
    ),
    (
        "references/patterns.md",
        "shared/security-checklist.md",
        "write `../references/shared/security-checklist.md`",
    ),
    (
        "references/patterns.md",
        "./shared/security-checklist.md",
        "write `../references/shared/security-checklist.md`",
    ),
]


@pytest.mark.parametrize("file,link,advice", _SPELLING_CASES)
@pytest.mark.parametrize("copied", [False, True], ids=["without-copy", "with-copy"])
def test_noncanonical_shared_spelling_fails(tmp_path, file, link, advice, copied):
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    if copied:
        _copy_shared(root, "hardening", "security-checklist.md")
    _write(
        root,
        "skills/hardening/SKILL.md",
        "# Hardening\n" if file != "SKILL.md" else "# Title\n",
    )
    if file == "SKILL.md":
        _write(
            root,
            "skills/hardening/SKILL.md",
            f"# Title\n\nSee `{link}`.\nSee [it]({link}#security).\n",
        )
    else:
        _write(
            root,
            f"skills/hardening/{file}",
            f"# Title\n\nSee `{link}`.\nSee [it]({link}#security).\n",
        )

    code, out = _run(root)
    assert code == 1, out
    for line in (3, 4):
        expected = (
            f"L{line}: {link} — the sync script does not see this spelling, {advice}"
        )
        assert expected in out, out
    assert "1 skills checked — 2 error(s) — FAILED" in out
    assert _kinds(root)["spelling"] == 2


def test_uncounted_spellings_inside_fence_are_ignored(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    _write(
        root,
        "skills/hardening/SKILL.md",
        "```markdown\n[a](./references/shared/security-checklist.md)\n```\n",
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "```markdown\n[a](shared/security-checklist.md)\n```\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


def test_shared_paths_that_name_no_checklist_are_left_alone(tmp_path):
    # `shared/x.md` may be a path in the user's own project.
    root = _sandbox(tmp_path)
    _write(root, "references/security-checklist.md", "# Security\n")
    _write(
        root,
        "skills/hardening/SKILL.md",
        "See `shared/security-checklist.md` and `./references/own.md`.\n",
    )
    _write(
        root,
        "skills/hardening/references/patterns.md",
        "See `shared/x.md`, `./shared/x.md`, "
        "`docs/shared/security-checklist.md` and "
        "`~/shared/security-checklist.md`.\n",
    )

    code, out = _run(root)
    assert code == 0, out
    assert "1 skills checked — 0 error(s) — PASSED" in out


# --- modes, JSON, D layout --------------------------------------------------------


def test_report_mode_exits_zero_over_violations(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "skills/demo/SKILL.md", "See `references/gone.md`.\n")

    code, out = _run(root)
    assert code == 1, out
    assert "1 error(s) — FAILED" in out

    code, out = _run(root, "--report")
    assert code == 0, out
    assert "1 error(s) — FAILED" in out
    assert "L1: references/gone.md" in out


def test_json_report_shape(tmp_path):
    root = _sandbox(tmp_path)
    _write(
        root,
        "skills/demo/SKILL.md",
        "See `references/gone.md`.\nSee [x](references/there.md#nope).\n",
    )
    _write(root, "skills/demo/references/there.md", "# There\n")
    json_path = tmp_path / "report.json"

    code, out = _run(root, "--json", str(json_path))
    assert code == 1, out
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["skills_checked"] == 1
    assert data["files_checked"] == 2
    assert data["total_violations"] == 2
    assert data["by_kind"] == {"anchor": 1, "missing": 1, "outside": 0, "spelling": 0}
    missing, anchor = data["violations"]
    assert missing["kind"] == "missing"
    assert missing["file"] == "skills/demo/SKILL.md"
    assert missing["line"] == 1
    assert missing["link"] == "references/gone.md"
    assert missing["target"] == "skills/demo/references/gone.md"
    assert anchor["kind"] == "anchor"
    assert anchor["anchor"] == "nope"


def test_d_layout_colocated_copies_and_agent_skills_root(tmp_path):
    root = _sandbox(tmp_path)
    _write(root, "skills/agent-skills/demo/SKILL.md", "See `references/local.md`.\n")
    _write(root, "skills/agent-skills/demo/references/local.md", "# Local\n")
    _write(
        root,
        "skills/agent-skills/escapee/SKILL.md",
        "See `../../references/local.md`.\n",
    )

    mod = _load()
    out = io.StringIO()
    with redirect_stdout(out):
        code = mod.main(
            [
                "--skills-dir",
                str(root / "skills" / "agent-skills"),
                "--root",
                str(root),
                "--report",
            ]
        )
    text = out.getvalue()
    assert code == 0, text  # --report: shadow mode, violations still listed
    assert "2 skills checked — 1 error(s) — FAILED" in text
    assert "resolves to skills/references/local.md" in text
    assert "✓  skills/agent-skills/demo/SKILL.md" in text


def test_missing_skills_dir_is_nothing_to_check(tmp_path):
    mod = _load()
    json_path = tmp_path / "empty.json"
    out = io.StringIO()
    with redirect_stdout(out):
        code = mod.main(
            [
                "--skills-dir",
                str(tmp_path / "absent-skills"),
                "--root",
                str(tmp_path),
                "--json",
                str(json_path),
            ]
        )
    assert code == 0, out.getvalue()
    assert "nothing to check" in out.getvalue()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["skills_checked"] == 0
    assert data["total_violations"] == 0
    assert data["violations"] == []


def test_default_skills_dir_is_the_d_layout():
    mod = _load()
    assert mod.DEFAULT_SKILLS_DIR.name == "agent-skills"
    assert mod.DEFAULT_SKILLS_DIR.parent.name == "skills"
