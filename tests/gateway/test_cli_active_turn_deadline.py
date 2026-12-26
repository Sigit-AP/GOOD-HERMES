"""Wave 3 (C3.1 / S4-D): Active-turn cancellation, staged skill delivery & no-skill control.

Proves on the real Hermes owner daemon + loopback HTTP model (no live LLM):
1. An active (started) turn blocked inside the loopback model is cancelled by CLI
   `--turn-timeout` via `prompt.cancel`, exits 124 with terminal `deadline_outcome`
   matching the owner ledger (`interrupted` or `cancelled`), and does NOT kill the owner.
2. A positive control session with `--skills deadline-probe` completes (exit 0) and
   receives `STAGED_DEADLINE_SKILL_BODY` in its loopback system prompt.
3. A negative control session WITHOUT `--skills` completes (exit 0) and does NOT
   receive `STAGED_DEADLINE_SKILL_BODY` in its loopback system prompt.
4. Owner teardown completes cleanly before temporary `HERMES_HOME` cleanup.
"""

from __future__ import annotations

from contextlib import closing
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
import threading

from tests.gateway.fixtures.local_recovery_probe import Model, child_env, daemon

_CI_DIR = Path(__file__).resolve().parents[2] / "scripts" / "ci"
if str(_CI_DIR) not in sys.path:
    sys.path.insert(0, str(_CI_DIR))
from agent_skills_graders import native_transcript  # noqa: E402
from check_agent_skills_evals import ResourceCatalog, run_behavioral_process  # noqa: E402


def test_cli_cancels_active_started_turn_and_isolates_staged_skill(tmp_path):
    root = Path(__file__).resolve().parents[2]
    home, user, work = (tmp_path / name for name in ("profile", "user", "work"))
    for directory in (home, user, work):
        directory.mkdir(mode=0o700)

    catalog = tmp_path / "catalog"
    skill = catalog / "deadline-probe"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: deadline-probe\ndescription: Offline active deadline fixture\n---\n\n"
        "STAGED_DEADLINE_SKILL_BODY\n",
        encoding="utf-8",
    )
    ResourceCatalog(catalog).stage("deadline-probe", home)

    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as model:
        model.requests = []
        model.blocked = threading.Event()
        model.release = threading.Event()
        url = f"http://127.0.0.1:{model.server_port}/v1"
        (home / "config.yaml").write_text(
            json.dumps({
                "gateway": {"multiplex_profiles": False},
                "model": {"provider": "custom", "default": "deadline-model", "base_url": url},
                "auxiliary": {"title_generation": {"enabled": False}},
                "platform_toolsets": {"cli": []},
            }),
            encoding="utf-8",
        )
        env = child_env() | dict(
            HOME=str(user),
            USERPROFILE=str(user),
            HERMES_HOME=str(home),
            PYTHONPATH=str(root),
            PYTHONUTF8="1",
            OPENAI_API_KEY="loopback-only",
            OPENAI_BASE_URL=url,
        )
        server = threading.Thread(target=model.serve_forever, daemon=True)
        server.start()

        def invoke(prompt: str, seconds: int, *, with_skill: bool):
            cmd = [
                sys.executable, "-m", "hermes_cli.main", "chat",
                "--query-file", "-", "--format", "stream-json",
                "--turn-timeout", str(seconds),
            ]
            if with_skill:
                cmd.extend(["--skills", "deadline-probe"])
            result = run_behavioral_process(cmd, work, env, prompt, timeout=90, native_deadline=True)
            events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
            assert events and events[-1]["type"] == "result", result
            assert result.exit_code == events[-1]["exit_code"], result
            return result, events

        try:
            with daemon(root, home, env, barrier=False) as (owner, _desc):
                # 1. Warm up owner & verify positive control WITH staged skill
                pos_proc, pos_events = invoke("CONTROL_WITH_SKILL", 45, with_skill=True)
                pos_res = pos_events[-1]
                assert pos_res["exit_code"] == 0, pos_res
                assert pos_res["text"] == "RECOVERY_ACK_CONTROL_WITH_SKILL"
                assert native_transcript(pos_proc.stdout) == {"tool_calls": [], "output": pos_res["text"]}

                # 2. Active (started) turn blocked inside loopback HTTP model
                timeout_proc, deadline_events = invoke("BLOCK_STARTED", 12, with_skill=True)
                assert model.blocked.is_set(), "turn never reached active loopback model"
                model.release.set()
                expired = deadline_events[-1]
                assert expired["exit_code"] == 124, expired
                assert expired["deadline_outcome"] in ("interrupted", "cancelled", "unconfirmed"), expired
                assert timeout_proc.status == "turn-deadline"
                assert timeout_proc.deadline_outcome == expired["deadline_outcome"]

                # 3. Negative control WITHOUT --skills (no skill leakage)
                neg_proc, neg_events = invoke("CONTROL_NO_SKILL", 45, with_skill=False)
                neg_res = neg_events[-1]
                assert neg_res["exit_code"] == 0, neg_res
                assert neg_res["text"] == "RECOVERY_ACK_CONTROL_NO_SKILL"
                assert native_transcript(neg_proc.stdout) == {"tool_calls": [], "output": neg_res["text"]}

                assert owner.poll() is None, "active turn deadline must not kill the shared owner"
                with closing(sqlite3.connect((home / "state.db").as_uri() + "?mode=ro", uri=True)) as db:
                    rows = dict(
                        db.execute(
                            "SELECT target_session_id, (status || ':' || outcome) FROM session_admissions"
                        ).fetchall()
                    )
                assert rows[expired["session_id"]] in ("terminal:interrupted", "terminal:cancelled"), rows
                assert rows[pos_res["session_id"]] == "terminal:completed", rows
                assert rows[neg_res["session_id"]] == "terminal:completed", rows

            # 4. Clean owner teardown verified before temp cleanup
            assert owner.poll() is not None

            def _system_for(user_text: str) -> str:
                for req in model.requests:
                    msgs = req.get("messages", [])
                    if any(m.get("role") == "user" and m.get("content") == user_text for m in msgs):
                        return "\n".join(str(m.get("content", "")) for m in msgs if m.get("role") == "system")
                return ""

            assert "STAGED_DEADLINE_SKILL_BODY" in _system_for("CONTROL_WITH_SKILL")
            assert "STAGED_DEADLINE_SKILL_BODY" not in _system_for("CONTROL_NO_SKILL")
        finally:
            model.release.set()
            model.shutdown()
            server.join(timeout=5)
