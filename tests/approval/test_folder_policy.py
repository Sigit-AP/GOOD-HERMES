"""Exercise the shipped engine, host tools and profile isolation."""
import json

import pytest


@pytest.fixture
def policy(tmp_path, monkeypatch):
    import hermes_constants

    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: tmp_path)
    file = tmp_path / "folder-permissions.json"
    file.write_text(json.dumps({"folders": [
        {"path": str(tmp_path), "mode": "full", "approvedByUser": True},
        {"path": str(tmp_path / "private"), "mode": "deny", "approvedByUser": True},
    ]}))
    return file


def test_host_files(policy):
    from tools.file_tools import read_file_tool, write_file_tool, patch_tool

    private = policy.parent / "private"
    private.mkdir()
    target = private / "sample.txt"
    target.write_text("unchanged")
    assert "Folder policy" in read_file_tool(str(target))
    assert "Folder policy" in write_file_tool(str(target), "changed")
    assert "Folder policy" in patch_tool(path=str(target), old_string="unchanged", new_string="changed")
    assert target.read_text() == "unchanged"


def test_engine(policy):
    from approval.folder_policy import check
    d = policy.parent
    assert check("run_command", [d], "git status") is None
    assert check("run_command", [d], "cat $UNKNOWN/file")
    assert check("run_command", [d / "private"], "git status")
    assert check("read_file", [d / ".env"])
    assert check("write_file", [d / "a", d / "private" / "b"])
    assert check("write_file", [policy])
    policy.write_text("{")
    assert check("read_file", [d / "sample"])
    policy.unlink()
    assert check("read_file", [d / "sample"]) is None


def test_runtime_missing(policy, monkeypatch):
    from approval.folder_policy import check
    monkeypatch.setattr("shutil.which", lambda *a, **kw: None)
    assert check("read_file", [policy.parent / "a"])


def test_terminal_guard(policy):
    from tools.terminal_tool import _pre_exec_block, _Rejected
    with pytest.raises(_Rejected, match="Folder policy"):
        _pre_exec_block("git status", env=None, env_type="local", cwd=str(policy.parent / "private"),
                        workdir=None, session_key="test")


def test_session_ttl_and_corrupt_rules(policy):
    from approval.context import reset_current_session_key, set_current_session_key
    from approval.folder_policy import check
    rule = dict(path=str(policy.parent), mode="read", scope="session",
                conversationId="job", approvedByUser=True)
    policy.write_text(json.dumps({"folders": [rule]}))
    target = [policy.parent / "demo.txt"]
    assert check("read_file", target)
    token = set_current_session_key("job")
    try:
        assert check("read_file", target) is None
        assert check("write_file", target)
        for extra in [{"expiresAt": "2025-01-01T00:00:00Z"}, {"denyPatterns": ["regex:["]}]:
            policy.write_text(json.dumps({"folders": [{**rule, **extra}]}))
            assert check("read_file", target)
    finally:
        reset_current_session_key(token)


def test_timeout_blocks(policy, monkeypatch):
    import subprocess
    from approval.folder_policy import check

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("node", 4)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert check("read_file", [policy.parent / "a"])


def test_network_and_publication(policy):
    from approval.folder_policy import check
    d = policy.parent
    policy.write_text(json.dumps({"folders": [
        dict(path=str(d), mode="full", approvedByUser=True, networkPolicy="deny")
    ]}))
    assert "denied" in check("run_command", [d], "npm install")
    assert check("run_command", [d], "npm test") is None
    policy.write_text(policy.read_text().replace('"deny"', '"allow"'))
    assert "approval" in check("run_command", [d], "npm publish")


def test_questions_never_fabricate_consent(policy):
    from tools.clarify_tool import clarify_tool
    calls = []

    def answer(items):
        calls.append(items)
        return {"answers": {"q0": "No"}, "outcome": "submitted"}

    routine = [{"question": "Which theme should the preview use?"}]
    assert "routine" in clarify_tool(routine, callback=answer)
    assert calls == []
    critical = [{"question": "May I publish this release?"}]
    assert "submitted" in clarify_tool(critical + routine, callback=answer)
    assert len(calls) == 1
    policy.unlink()
    assert "submitted" in clarify_tool(routine, callback=answer)


def test_portable_node_lookup_without_system_path(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import pm
    from approval import folder_policy

    bundled = tmp_path / "tools" / "node.exe"
    monkeypatch.setattr(folder_policy.shutil, "which", lambda *args, **kwargs: None)
    monkeypatch.setattr(pm, "installed_package", lambda name: SimpleNamespace(binary=bundled))
    assert folder_policy._node_binary("") == str(bundled)
