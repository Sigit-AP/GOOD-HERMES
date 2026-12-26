"""Irisan C4 (DP-C): pin perilaku adaptasi C3 ``session-start`` pada kontrak D — TEST-ONLY.

Mengunci skrip hasil C3 ``hooks/agent-skills/session-start.sh`` terhadap
kontrak D yang sesungguhnya (bukan envelope Claude FW):

1. Payload **produksi** via ``_serialize_payload`` menaruh ``is_first_turn``
   di ``extra`` (bukan top-level) — premis yang dibaca skrip.
2. First-turn (``is_first_turn=True``) lewat jalur produksi ``run_once``
   (``agent/shell_hooks.py`` ``_spawn`` + ``_serialize_payload``) →
   ``parsed == {"context": …}`` yang memuat isi meta-skill fixture dan
   **tidak** memuat ``hookSpecificOutput`` (skrip adaptasi D memakai bentuk
   konteks D; adapter envelope FIX-AUD-L kini ada di parser, tetapi skrip ini
   tidak memproduksinya — di sini dipin sisi skrip, bukan sisi parser).
3. Non-first-turn → stdout ``{}`` ter-parse ``None`` (kontrol sensitivitas
   injeksi).
4. Meta-skill hilang → konteks fallback non-kosong.
5. Stdin JSON tak-valid / non-dict → aman: exit 0, ``{}`` → ``None``, dan
   skrip tidak menulis file apa pun.
6. Rantai encoder skrip sejauh yang bisa dieksekusi di environment ini:
   cabang python **wajib** terpin oleh kasus (2)–(4) (isi fixture hanya
   bisa keluar lewat encoder JSON nyata — cabang literal sengaja tidak
   menyambung isi meta); cabang ``jq`` hanya bila ``jq`` tersedia
   (dipaksa lewat PATH whitelist tanpa python di POSIX), bila tak ada
   test-nya **skip eksplisit** — bukan hijau semu; cabang tanpa-encoder
   (literal + deteksi grep) dipin lewat bash langsung dengan PATH
   terpaksa yang di-self-gate (skip eksplisit bila PATH itu masih
   menyelesaikan python/jq di platform ini).

Eksplisit **tidak** memport asersi FW
``hookSpecificOutput.hookEventName == "SessionStart"``
(``session-start-test.sh`` FW): asersi itu mengunci keluaran *skrip* ke bentuk
envelope, sedangkan skrip adaptasi D (keputusan C3) memilih bentuk
``{"context": …}`` — parser kini menerima envelope via adapter FIX-AUD-L,
tetapi skrip D tetap sengaja tidak memproduksinya.

``DB-C13-build.md`` §4: sel G14 (``session-start-test``) di-disposition ke
irisan C4 ini. Test ini tidak membaca profil hidup ``~/.hermes`` —
registrasi selalu di ``HERMES_HOME`` tmp.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent import shell_hooks

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_SRC = REPO_ROOT / "hooks" / "agent-skills" / "session-start.sh"

FIXTURE_MARKER = "C4-FIXTURE-META-MARKER-7f3a"
FAKE_META = (
    "# Fixture Meta Skill (C4)\n"
    f"\n{FIXTURE_MARKER}: isi fixture ini hanya ada di file meta tiruan.\n"
)
CONTEXT_PREFIX = "agent-skills loaded."
LITERAL_FALLBACK = (
    "agent-skills: meta-skill injection unavailable "
    "(no JSON encoder found). Skills remain available individually."
)


@pytest.fixture(autouse=True)
def _reset_registration_state():
    shell_hooks.reset_for_tests()
    yield
    shell_hooks.reset_for_tests()


@pytest.fixture(autouse=True)
def _isolated_hermes_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))


def _install_fixture(tmp_path: Path, meta_content: str | None) -> tuple[Path, Path]:
    """Salin skrip adaptasi C3 + meta-skill tiruan ke layout repo tiruan.

    Skrip menghitung repo-root dari lokasinya sendiri
    (``dirname(dirname(SCRIPT_DIR))``), jadi layout tmp wajib meniru
    ``hooks/agent-skills/`` + ``skills/agent-skills/using-agent-skills/``.
    ``meta_content=None`` menghasilkan layout tanpa meta-skill.
    """
    assert SCRIPT_SRC.is_file(), f"skrip adaptasi C3 tidak ada: {SCRIPT_SRC}"
    root = tmp_path / "repo"
    script_dir = root / "hooks" / "agent-skills"
    script_dir.mkdir(parents=True)
    script = script_dir / "session-start.sh"
    script.write_bytes(SCRIPT_SRC.read_bytes())
    script.chmod(0o755)
    if meta_content is not None:
        meta = root / "skills" / "agent-skills" / "using-agent-skills" / "SKILL.md"
        meta.parent.mkdir(parents=True)
        meta.write_text(meta_content, encoding="utf-8")
    return root, script


def _spec(script: Path) -> shell_hooks.ShellHookSpec:
    return shell_hooks.ShellHookSpec(event="pre_llm_call", command=f'"{script}"')


def _production_kwargs(is_first_turn: bool) -> dict:
    """Kwargs sintetis menyerupai pemanggil produksi / default ``hooks test``
    (``hermes_cli/hooks.py`` ``pre_llm_call``)."""
    return {
        "session_id": "sess-c4",
        "user_message": "halo",
        "is_first_turn": is_first_turn,
    }


def _tree_files(root: Path) -> set[str]:
    return {
        str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()
    }


# ── (1) premis payload produksi ────────────────────────────────────────────


class TestProductionPayloadShape:
    @pytest.mark.parametrize("is_first_turn", [True, False])
    def test_is_first_turn_lands_in_extra(self, is_first_turn):
        """``_serialize_payload`` (loader produksi) menaruh kwargs sisa di
        ``extra`` — jadi yang dibaca skrip adalah ``extra.is_first_turn``
        bool JSON, bukan medan top-level."""
        payload = json.loads(
            shell_hooks._serialize_payload(
                "pre_llm_call", _production_kwargs(is_first_turn),
            )
        )
        assert payload["hook_event_name"] == "pre_llm_call"
        assert payload["extra"]["is_first_turn"] is is_first_turn
        assert "is_first_turn" not in payload


# ── (2)–(5) adaptasi via jalur produksi run_once (cabang python) ───────────


class TestSessionStartAdaptationRunOnce:
    def test_first_turn_injects_fixture_meta_context(self, tmp_path):
        _root, script = _install_fixture(tmp_path, FAKE_META)
        result = shell_hooks.run_once(_spec(script), _production_kwargs(True))
        assert result["error"] is None
        assert result["returncode"] == 0
        assert result["timed_out"] is False
        parsed = result["parsed"]
        assert parsed is not None
        assert set(parsed) == {"context"}
        assert parsed["context"].startswith(CONTEXT_PREFIX)
        # Marker + isi fixture penuh: hanya bisa sampai ke stdout bila
        # skrip benar membaca file meta dan meng-encode-nya sebagai JSON
        # (cabang literal C3 sengaja tidak menyambung isi meta).
        assert FIXTURE_MARKER in parsed["context"]
        assert FAKE_META.strip() in parsed["context"]
        # Kontrak D, bukan envelope FW: tak ada hookSpecificOutput.
        assert "hookSpecificOutput" not in result["stdout"]
        assert LITERAL_FALLBACK not in parsed["context"]

    def test_non_first_turn_no_injection(self, tmp_path):
        """Kontrol sensitivitas: tanpa first-turn, injeksi (2) harus padam."""
        _root, script = _install_fixture(tmp_path, FAKE_META)
        result = shell_hooks.run_once(_spec(script), _production_kwargs(False))
        assert result["error"] is None
        assert result["returncode"] == 0
        assert result["stdout"].strip() == "{}"
        assert result["parsed"] is None

    def test_missing_meta_fallback_context_nonempty(self, tmp_path):
        _root, script = _install_fixture(tmp_path, None)
        result = shell_hooks.run_once(_spec(script), _production_kwargs(True))
        assert result["error"] is None
        assert result["returncode"] == 0
        parsed = result["parsed"]
        assert parsed is not None
        assert set(parsed) == {"context"}
        assert parsed["context"].strip()
        assert "meta-skill not found" in parsed["context"]

    @pytest.mark.parametrize("raw_stdin", ["not json{{{", "", "[1, 2, 3]", "null"])
    def test_invalid_stdin_safe_and_writes_nothing(self, tmp_path, raw_stdin):
        """``run_once`` selalu menserialisasi JSON valid, jadi stdin invalid
        disuplai lewat ``_spawn`` (situs subprocess produksi yang sama)
        untuk mem-pin cabang fail-safe skrip: exit 0, ``{}``, tanpa file
        ditulis skrip."""
        root, script = _install_fixture(tmp_path, FAKE_META)
        before = _tree_files(root)
        result = shell_hooks._spawn(_spec(script), raw_stdin)
        assert result["error"] is None, result["error"]
        assert result["returncode"] == 0
        assert result["stdout"].strip() == "{}"
        assert shell_hooks._parse_response("pre_llm_call", result["stdout"]) is None
        assert _tree_files(root) == before


# ── (6a) cabang encoder jq — hanya bila jq tersedia ────────────────────────


class TestJqEncoderBranch:
    """Cabang jq skrip hanya terjangkau bila tak ada python runnable.

    Di environment tanpa ``jq`` test ini **skip eksplisit** (cabang tetap
    UNVERIFIED-by-execution, dicatat di ``DB-C4-build.md`` — jangan dibaca
    sebagai hijau jq). Bila ``jq`` ada, cabang dipaksa secara konstruktif
    di POSIX: PATH diganti whitelist berisi jq+coreutils tanpa
    python/py sama sekali, lalu lewat ``run_once`` produksi.
    """

    def _jq_only_path(self, tmp_path: Path) -> str:
        if shutil.which("jq") is None:
            pytest.skip(
                "jq tidak tersedia di environment ini; cabang encoder jq "
                "tetap UNVERIFIED-by-execution (lihat DB-C4-build.md)"
            )
        if sys.platform.startswith("win"):
            pytest.skip(
                "jq tersedia tetapi pemaksaan cabang jq via PATH whitelist "
                "di test ini hanya diimplementasikan untuk POSIX; cabang "
                "jq di Windows tetap UNVERIFIED-by-execution"
            )
        bindir = tmp_path / "jq-bin"
        bindir.mkdir()
        for name in ("jq", "cat", "dirname"):
            src = shutil.which(name)
            if src is None:
                pytest.skip(f"{name} tidak tersedia; PATH whitelist tak bisa dibangun")
            os.symlink(src, bindir / name)
        grep = shutil.which("grep")
        if grep is not None:
            os.symlink(grep, bindir / "grep")
        return str(bindir)

    def test_jq_branch_first_turn_via_run_once(self, tmp_path, monkeypatch):
        path_value = self._jq_only_path(tmp_path)
        _root, script = _install_fixture(tmp_path, FAKE_META)
        monkeypatch.setenv("PATH", path_value)
        result = shell_hooks.run_once(_spec(script), _production_kwargs(True))
        assert result["error"] is None
        assert result["returncode"] == 0
        parsed = result["parsed"]
        assert parsed is not None
        assert FIXTURE_MARKER in parsed["context"]
        assert LITERAL_FALLBACK not in parsed["context"]

    def test_jq_branch_non_first_turn_via_run_once(self, tmp_path, monkeypatch):
        path_value = self._jq_only_path(tmp_path)
        _root, script = _install_fixture(tmp_path, FAKE_META)
        monkeypatch.setenv("PATH", path_value)
        result = shell_hooks.run_once(_spec(script), _production_kwargs(False))
        assert result["error"] is None
        assert result["returncode"] == 0
        assert result["stdout"].strip() == "{}"
        assert result["parsed"] is None


# ── (6b) cabang tanpa-encoder (literal + deteksi grep) ─────────────────────


def _bash_executable() -> str:
    try:
        from terminal_backends.local import _find_bash

        return _find_bash()
    except Exception:
        bash = shutil.which("bash")
        if bash is None:
            pytest.skip("tidak ada bash yang bisa ditemukan runner ini")
        return bash


def _no_encoder_env_or_skip() -> tuple[str, dict]:
    """Bash + env dengan PATH terpaksa ``/usr/bin:/bin`` yang **terbukti**
    tak menyelesaikan python3/python/py/jq (probe di dalam bash yang sama).
    Bila probe menemukan salah satunya (mis. ``/usr/bin/python3`` di CI
    Linux), skip eksplisit — cabang literal tidak dipaksa di platform itu.
    """
    bash = _bash_executable()
    env = {**os.environ, "PATH": "/usr/bin:/bin"}
    probe = subprocess.run(
        [
            bash, "-c",
            "for c in python3 python py jq; do "
            "command -v $c >/dev/null 2>&1 && echo FOUND_$c || echo NO_$c; done",
        ],
        env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    found = [
        name for name in ("python3", "python", "py", "jq")
        if f"FOUND_{name}" in probe.stdout
    ]
    if found:
        pytest.skip(
            f"PATH terpaksa /usr/bin:/bin masih menyelesaikan {found}; "
            "cabang literal tanpa-encoder tidak terpaksa di platform ini"
        )
    return bash, env


class TestNoEncoderLiteralBranch:
    """Jalur langsung via bash (bukan ``run_once``) karena yang dipaksa
    adalah env PATH anak; hasilnya tetap di-parse dengan parser produksi
    ``_parse_response`` agar terikat kontrak D. Loader-path sendiri sudah
    terpin di ``TestSessionStartAdaptationRunOnce``."""

    def _run_direct(self, tmp_path: Path, is_first_turn: bool):
        bash, env = _no_encoder_env_or_skip()
        _root, script = _install_fixture(tmp_path, FAKE_META)
        payload = shell_hooks._serialize_payload(
            "pre_llm_call", _production_kwargs(is_first_turn),
        )
        return subprocess.run(
            [bash, str(script)], input=payload, env=env,
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )

    def test_first_turn_literal_fallback_without_meta_splice(self, tmp_path):
        proc = self._run_direct(tmp_path, True)
        assert proc.returncode == 0
        assert shell_hooks._parse_response("pre_llm_call", proc.stdout) == {
            "context": LITERAL_FALLBACK,
        }
        # Isi meta sengaja TIDAK disambung mentah pada cabang ini.
        assert FIXTURE_MARKER not in proc.stdout

    def test_non_first_turn_literal_path_empty(self, tmp_path):
        proc = self._run_direct(tmp_path, False)
        assert proc.returncode == 0
        assert proc.stdout.strip() == "{}"
        assert shell_hooks._parse_response("pre_llm_call", proc.stdout) is None
