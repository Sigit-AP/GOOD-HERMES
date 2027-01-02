import json

import pytest


@pytest.fixture
def profile(tmp_path, monkeypatch):
    import hermes_constants
    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: tmp_path)
    return tmp_path


def test_required_cancel_and_isolation(profile, monkeypatch):
    import hermes_constants
    from approval import profile_permissions as pp
    from hermes_cli import setup
    assert pp.current_mode() is None
    monkeypatch.setattr(setup, "prompt_choice", lambda *a, **k: 4)
    monkeypatch.setattr(setup, "prompt_yes_no", lambda *a, **k: False)
    assert setup.setup_permissions({}) is None
    assert pp.current_mode() is None
    monkeypatch.setattr(setup, "prompt_yes_no", lambda *a, **k: True)
    assert setup.setup_permissions({}) == "yolo"
    assert pp.current_mode() == "yolo"
    monkeypatch.setattr(hermes_constants, "get_hermes_home", lambda: profile / "second")
    assert pp.current_mode() is None


@pytest.mark.parametrize("mode,native", [
    ("read", "manual"), ("manual", "manual"), ("smart", "smart"),
    ("autonomous", "smart"), ("yolo", "off"),
])
def test_effective_mode(profile, mode, native, monkeypatch):
    from approval import profile_permissions as pp, context, gate
    pp.save_choice(mode)
    monkeypatch.setattr(gate, "_YOLO_MODE_FROZEN", True)
    assert context._get_approval_mode() == native
    assert gate.is_approval_bypass_active() == (mode == "yolo")
    assert pp.current_mode() == mode
    assert bool(pp.tool_refusal("terminal")) == (mode == "read")
    assert pp.tool_refusal("read_file") is None
    assert mode.lower() in pp.notice(mode).lower()


def test_invalid_and_protected(profile):
    from approval import profile_permissions as pp
    from approval.folder_policy import check
    for raw in ["{", "[]", json.dumps({"version": 1, "mode": "off"})]:
        (profile / pp.FILE).write_text(raw)
        assert pp.current_mode() is None
    with pytest.raises(ValueError):
        pp.save_choice("other")
    pp.save_choice("read")
    assert check("write_file", [profile / "file"])
    pp.save_choice("yolo")
    assert check("write_file", [profile / pp.FILE])
    assert check("write_file", [profile / "folder-permissions.json"])
    assert check("run_command", [profile], "npm publish")
    assert check("read_file", [profile / ".env"])


def test_local_entry_refuses_missing_then_announces_saved_choice(profile, capsys):
    from approval import profile_permissions as pp

    with pytest.raises(SystemExit) as blocked:
        pp.require_local(interactive=False)
    assert blocked.value.code == 2
    assert pp.SETUP_REQUIRED in capsys.readouterr().err
    pp.save_choice("smart")
    assert pp.require_local(interactive=False) == "smart"
    assert pp.notice("smart") in capsys.readouterr().err


def test_removal_during_turn_cannot_restore_legacy_yolo(profile, monkeypatch):
    from approval import gate, profile_permissions as pp
    from approval.folder_policy import check

    monkeypatch.setattr(gate, "_YOLO_MODE_FROZEN", True)
    pp.save_choice("read")
    assert pp.current_mode() == "read"
    (profile / pp.FILE).unlink()
    assert pp.tool_refusal("terminal") == pp.SETUP_REQUIRED
    assert check("run_command", [profile], "git status") == pp.SETUP_REQUIRED
    assert not gate.is_approval_bypass_active()
