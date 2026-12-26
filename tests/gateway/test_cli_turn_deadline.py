"""Native CLI deadline over the actual owner socket and durable ledger."""

from contextlib import closing
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
import threading

from scripts.ci.agent_skills_graders import native_transcript
from scripts.ci.check_agent_skills_evals import ResourceCatalog, run_behavioral_process
from tests.gateway.fixtures.local_recovery_probe import Model, child_env, daemon


def test_cli_cancels_just_its_queued_turn_on_the_real_owner(tmp_path):
    root = Path(__file__).resolve().parents[2]
    home, user, work = (tmp_path / name for name in ("profile", "user", "work"))
    for directory in (home, user, work):
        directory.mkdir(mode=0o700)
    catalog = tmp_path / "catalog"
    skill = catalog / "deadline-probe"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: deadline-probe\ndescription: Offline deadline fixture\n---\n\n"
        "STAGED_DEADLINE_SKILL_BODY\n", encoding="utf-8",
    )
    ResourceCatalog(catalog).stage("deadline-probe", home)
    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as model:
        model.requests = []
        url = f"http://127.0.0.1:{model.server_port}/v1"
        (home / "config.yaml").write_text(json.dumps({
            "gateway": {"multiplex_profiles": False},
            "model": {"provider": "custom", "default": "deadline-model", "base_url": url},
            "auxiliary": {"title_generation": {"enabled": False}},
            "platform_toolsets": {"cli": []},
        }), encoding="utf-8")
        env = child_env() | dict(HOME=str(user), USERPROFILE=str(user), HERMES_HOME=str(home),
                                 PYTHONPATH=str(root), PYTHONUTF8="1", OPENAI_API_KEY="loopback-only",
                                 OPENAI_BASE_URL=url)
        server = threading.Thread(target=model.serve_forever, daemon=True)
        server.start()

        def invoke(prompt, seconds):
            cmd = [sys.executable, "-m", "hermes_cli.main", "chat", "--query-file", "-",
                   "--format", "stream-json", "--turn-timeout", str(seconds), "--skills", "deadline-probe"]
            result = run_behavioral_process(cmd, work, env, prompt, timeout=70, native_deadline=True)
            events = [json.loads(line) for line in result.stdout.splitlines()]
            assert events and events[-1]["type"] == "result", result
            assert result.exit_code == events[-1]["exit_code"], result
            return result, events

        try:
            with daemon(root, home, env, barrier=True, fixture="turn_deadline_daemon.py") as (owner, _desc):
                timeout_process, deadline = invoke("DEADLINE_PROBE", 4)
                assert [event["type"] for event in deadline] == ["system", "result"], deadline
                expired = deadline[-1]
                assert (expired["exit_code"], expired["deadline_outcome"]) == (124, "cancelled"), expired
                assert (timeout_process.status, timeout_process.deadline_outcome) == ("turn-deadline", "cancelled")
                ok_process, events = invoke("CONTROL_PROMPT", 35)
                control = events[-1]
                assert control["exit_code"] == 0 and control["text"] == "RECOVERY_ACK_CONTROL_PROMPT", control
                assert ok_process.status == "exited"
                assert native_transcript(ok_process.stdout) == {"tool_calls": [], "output": control["text"]}
                assert control["session_id"] != expired["session_id"]
                assert owner.poll() is None, "client deadline must not kill the shared owner"
                with closing(sqlite3.connect((home / "state.db").as_uri() + "?mode=ro", uri=True)) as db:
                    rows = db.execute("SELECT target_session_id, status, outcome FROM session_admissions").fetchall()
                assert sorted(rows) == sorted([
                    (expired["session_id"], "terminal", "cancelled"),
                    (control["session_id"], "terminal", "completed"),
                ]), rows
            assert owner.poll() is not None
            requests = [msg["content"] for req in model.requests for msg in req["messages"] if msg["role"] == "user"]
            assert requests == ["CONTROL_PROMPT"], requests
            assert any("STAGED_DEADLINE_SKILL_BODY" in str(msg["content"])
                       for req in model.requests for msg in req["messages"] if msg["role"] == "system")
        finally:
            model.shutdown()
            server.join(timeout=5)
