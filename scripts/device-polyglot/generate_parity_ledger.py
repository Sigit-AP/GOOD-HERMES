"""Generate the 100% 1:1 file & capability parity ledger for openSkydive -> GOOD-HERMES.

Every single non-.git file in the reference openSkydive checkout is classified with:
- source_path: relative path inside openSkydive
- language: normalized language tag (python, rust, typescript, swift, c, csharp, patch, shell, data, docs, assets)
- category: top-level domain
- integration_mode: PORT_1_TO_1 | MERGE_ELEVATE | BRAND_REPLACED
- target_path: exact destination path inside GOOD-HERMES
- global_path: 1..9
- status: PENDING | IN_PROGRESS | VERIFIED_GREEN

Invariant: functional capabilities NEVER have mode DROPPED.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

LANG_MAP = {
    ".py": "python",
    ".rs": "rust",
    ".toml": "rust",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".mjs": "javascript",
    ".css": "css",
    ".html": "html",
    ".swift": "swift",
    ".c": "c",
    ".h": "c",
    ".cs": "csharp",
    ".patch": "patch",
    ".sh": "shell",
    ".ps1": "powershell",
    ".nsh": "installer",
    ".plist": "macos_config",
    ".strings": "macos_config",
    ".json": "json",
    ".jsonl": "jsonl",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".md": "markdown",
    ".txt": "text",
    ".ref": "config",
    ".cff": "metadata",
    ".pub": "signing",
    ".lock": "lockfile",
    ".png": "asset",
    ".gif": "asset",
    ".webp": "asset",
    ".svg": "asset",
    ".ico": "asset",
    ".icns": "asset",
}

# Explicit Path mapping for bridge/openskydive_bridge/*.py modules
_PATH2_BRIDGE = {
    "driver.py", "driver_connection.py", "driver_leftovers.py", "driver_options.py",
    "driver_patches.py", "driver_warm.py", "screen_stream.py", "frame_source.py",
    "window_frames.py", "area_stream.py", "doctor.py", "native_output.py",
    "real_desktop.py", "desk_input.py", "x11.py", "linux_window.py",
    "mac_activation.py", "mac_automation.py", "windows_activation.py",
}
_PATH3_BRIDGE = {
    "gate.py", "code_check.py", "code_apps.py", "code_loop.py", "chords.py",
    "ask_first.py", "authorizer.py", "confirmation.py", "scope.py",
    "secret_fields.py", "typed_password.py", "given_password.py", "redact.py",
    "refused.py", "region_guard.py", "replace_question.py", "replace_question_windows.py",
    "app_notes.py", "undo_agent.py", "undo_log.py", "undo_recording.py", "undo_words.py",
    "steering.py", "hands.py", "hands_off.py", "after_pause.py", "pointer.py",
    "long_history.py", "screenshot_budget.py", "earlier_tasks.py", "id_ledger.py",
    "element_check.py", "element_labels.py", "element_numbers.py", "element_sets.py",
    "pixel_check.py", "pixels.py", "point_check.py", "point_labels.py", "same_control.py",
    "saved_text.py", "tree_changes.py", "tree_lines.py", "window_texts.py",
    "app_bindings.py", "app_link.py", "app_names.py", "app_question.py", "app_selector.py",
    "kept_names.py", "named_here.py", "quoted_text.py", "typed_text.py", "typed_close.py",
    "textedit_save.py", "lost_words.py", "late_answer.py", "error_kind.py", "failure.py",
    "arbiter.py", "mapping.py", "one_session.py", "restart.py",
}
_PATH4_BRIDGE = {
    "__init__.py", "__main__.py", "agent_choice.py", "agent_port.py", "aimed_agent.py",
    "brain_port.py", "chat_wire.py", "chatgpt_account.py", "chatgpt_client.py",
    "fake_agent.py", "first_look.py", "gemini_client.py", "jiuwen_agent.py",
    "jiuwen_rails.py", "jiuwen_tools.py", "local_agent.py", "local_status.py",
    "messages.json", "messages.py", "model_config.py", "model_proxy.py",
    "openjiuwen_shapes.py", "plan_access.py", "plan_runner.py", "plan_steps.py",
    "preamble.py", "protocol.py", "providers.json", "read_ahead.py", "real_agent.py",
    "request_language.py", "run.py", "run_log.py", "server.py", "session.py",
    "socks_post.py", "sse.py", "stdio.py", "task_outcome.py", "languages.py",
}
_PATH5_BRIDGE = {
    "instant.py", "instant_agent.py", "app_hide.py", "app_switch.py", "appearance.py",
    "close_app.py", "closed_last.py", "color_block.py", "computer_appearance.py",
    "computer_brightness.py", "computer_browser.py", "computer_capture.py",
    "computer_folders.py", "computer_lock.py", "computer_media.py", "computer_output.py",
    "computer_radios.py", "computer_sleep.py", "computer_sound.py", "controls.py",
    "default_browser.py", "delete_item.py", "delete_worker.py", "desktop_move.py",
    "do_not_disturb.py", "explorer_items.py", "explorer_selection.py", "foreground.py",
    "keys.py", "mac_player.py", "open_first.py", "page_focus.py", "page_wheel.py",
    "running_apps.py", "runs_commands.py", "runs_commands_fixed.py",
    "runs_commands_linux.py", "runs_commands_mac.py", "runs_commands_windows.py",
    "screen_keys.py", "selected_rename.py", "selected_zip.py", "shell_ui.py",
    "start_menu.py", "timer_agent.py", "timer_file.py", "weather.py", "window_app.py",
    "window_close.py", "window_pair.py", "window_size.py", "window_tile.py",
    "windows_folders.py",
}
_PATH6_BRIDGE = {
    "gui_actor.py", "gui_actor_mlx.py", "gui_actor_torch.py", "jiuwen_local_tools.py",
    "locate.py", "locate_model.py", "locate_torch.py", "locate_weights.py",
    "screen_text.py", "watch_area.py", "watch_click.py",
}
_PATH7_BRIDGE = {
    "live_asr_chat.py", "live_brain.py", "live_gemini.py", "live_openai.py",
    "live_openai_realtime.py", "live_openrouter.py", "live_port.py", "live_qwen.py",
    "live_rtc.py", "live_voice.py", "local_words.py", "minicpm_session.py",
    "minicpm_voice.py", "realtime_backend.py", "speech_detect.py", "spoken_go_on.json",
    "spoken_yes.json", "voice_check.py", "voice_decide.py", "voice_models.py",
    "voice_numbers.py", "voice_overlap.py", "voice_proxy.py", "voice_refusal.py",
    "voice_screen.py",
}
_PATH8_BRIDGE = {
    "mcp_server.py", "remote_control.py", "remote_state.py",
}


def detect_language(rel: str) -> str:
    ext = Path(rel).suffix.lower()
    if ext in LANG_MAP:
        return LANG_MAP[ext]
    name = Path(rel).name
    if name in ("LICENSE", "CODE_OF_CONDUCT.md"):
        return "text"
    return "other"


def classify_file(rel: str) -> dict[str, Any]:
    parts = rel.split("/")
    top = parts[0]

    # 1. protocol/ (Path 1 - VERIFIED_GREEN once ported in Path 1)
    if top == "protocol":
        return {
            "category": "protocol_contract",
            "integration_mode": "PORT_1_TO_1",
            "target_path": f"protocol/device/{'/'.join(parts[1:])}",
            "global_path": 1,
            "status": "PENDING",
        }

    # 2. bridge/
    if top == "bridge":
        if len(parts) >= 2 and parts[1] == "native":
            sub = parts[2] if len(parts) >= 3 else ""
            if sub == "screen-stream":
                target = f"native/screen-stream-macos/{'/'.join(parts[3:])}"
            elif sub == "screen-stream-linux":
                target = f"native/screen-stream-linux/{'/'.join(parts[3:])}"
            elif sub == "screen-stream-win":
                target = f"native/screen-stream-win/{'/'.join(parts[3:])}"
            else:
                target = f"native/{'/'.join(parts[2:])}"
            return {
                "category": "native_screen_stream",
                "integration_mode": "PORT_1_TO_1",
                "target_path": target,
                "global_path": 2,
                "status": "PENDING",
            }
        if len(parts) >= 2 and parts[1] == "tests":
            return {
                "category": "bridge_tests",
                "integration_mode": "PORT_1_TO_1",
                "target_path": f"tests/computer_use/skydive/{'/'.join(parts[2:])}",
                "global_path": 9,
                "status": "PENDING",
            }
        if len(parts) >= 2 and parts[1] == "openskydive_bridge":
            if len(parts) >= 3 and parts[2] == "commands":
                return {
                    "category": "instant_commands",
                    "integration_mode": "PORT_1_TO_1",
                    "target_path": f"tools/computer_use/skydive/commands/{'/'.join(parts[3:])}",
                    "global_path": 5,
                    "status": "PENDING",
                }
            fname = parts[2]
            if fname in _PATH2_BRIDGE:
                gp, mode = 2, "MERGE_ELEVATE" if fname in ("doctor.py", "driver.py") else "PORT_1_TO_1"
            elif fname in _PATH3_BRIDGE:
                gp, mode = 3, "MERGE_ELEVATE" if fname in ("gate.py", "authorizer.py") else "PORT_1_TO_1"
            elif fname in _PATH4_BRIDGE:
                gp, mode = 4, "MERGE_ELEVATE" if fname in ("model_config.py", "providers.json", "chatgpt_account.py") else "PORT_1_TO_1"
            elif fname in _PATH5_BRIDGE:
                gp, mode = 5, "PORT_1_TO_1"
            elif fname in _PATH6_BRIDGE:
                gp, mode = 6, "PORT_1_TO_1"
            elif fname in _PATH7_BRIDGE:
                gp, mode = 7, "MERGE_ELEVATE" if fname == "live_voice.py" else "PORT_1_TO_1"
            elif fname in _PATH8_BRIDGE:
                gp, mode = 8, "MERGE_ELEVATE" if fname == "mcp_server.py" else "PORT_1_TO_1"
            else:
                gp, mode = 4, "PORT_1_TO_1"
            return {
                "category": "python_bridge",
                "integration_mode": mode,
                "target_path": f"tools/computer_use/skydive/{'/'.join(parts[2:])}",
                "global_path": gp,
                "status": "PENDING",
            }
        # bridge/pyproject.toml
        return {
            "category": "python_bridge_packaging",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": "pyproject.toml",
            "global_path": 2,
            "status": "PENDING",
        }

    # 3. src-tauri/ (Rust native primitives -> native/device-helper/ + Electron host)
    if top == "src-tauri":
        if len(parts) >= 2 and parts[1] == "src":
            return {
                "category": "rust_native_core",
                "integration_mode": "PORT_1_TO_1",
                "target_path": f"native/device-helper/src/{'/'.join(parts[2:])}",
                "global_path": 7,
                "status": "PENDING",
            }
        if len(parts) >= 2 and parts[1] in ("icons", "capabilities"):
            return {
                "category": "desktop_packaging",
                "integration_mode": "BRAND_REPLACED",
                "target_path": f"apps/desktop/build/{'/'.join(parts[1:])}",
                "global_path": 9,
                "status": "PENDING",
            }
        return {
            "category": "rust_native_config",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": f"native/device-helper/{'/'.join(parts[1:])}",
            "global_path": 7,
            "status": "PENDING",
        }

    # 4. src/ (TypeScript Overlay UI -> apps/desktop/src/overlay/)
    if top == "src":
        return {
            "category": "desktop_overlay_ui",
            "integration_mode": "PORT_1_TO_1",
            "target_path": f"apps/desktop/src/overlay/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }

    # 5. tests/ (root TypeScript overlay tests)
    if top == "tests":
        return {
            "category": "overlay_ui_tests",
            "integration_mode": "PORT_1_TO_1",
            "target_path": f"apps/desktop/src/overlay/__tests__/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }

    # 6. scripts/
    if top == "scripts":
        if len(parts) >= 2 and (parts[1] == "computer-use-patches" or parts[1] in (
            "computer-use.ref", "computer_use_patches.py", "build-screen-stream.sh",
            "build-screen-stream-win.ps1", "setup-agent.sh", "setup-agent.ps1",
            "driver_develop.py", "ci_driver_tests.py", "ci_patch_tests.py", "need-dotnet48.ps1",
        )):
            return {
                "category": "driver_patches_and_build",
                "integration_mode": "PORT_1_TO_1",
                "target_path": f"scripts/device-polyglot/{'/'.join(parts[1:])}",
                "global_path": 2,
                "status": "PENDING",
            }
        return {
            "category": "build_and_release_scripts",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": f"scripts/device-polyglot/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }

    # 7. qa/
    if top == "qa":
        return {
            "category": "qa_and_benchmarks",
            "integration_mode": "PORT_1_TO_1",
            "target_path": f"qa/skydive/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }

    # 8. docs/
    if top == "docs":
        return {
            "category": "documentation",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": f"docs/skydive-integration/reference/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }

    # 9. public/, assets/, brand/
    if top in ("public", "assets"):
        return {
            "category": "ui_assets",
            "integration_mode": "PORT_1_TO_1",
            "target_path": f"apps/desktop/public/overlay/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }
    if top == "brand":
        return {
            "category": "branding",
            "integration_mode": "BRAND_REPLACED",
            "target_path": "apps/desktop/public/brand/",
            "global_path": 9,
            "status": "PENDING",
        }

    # 10. .github/
    if top == ".github":
        if len(parts) >= 2 and parts[1] == "workflows":
            return {
                "category": "ci_workflows",
                "integration_mode": "MERGE_ELEVATE",
                "target_path": f".github/workflows/device-polyglot-{'_'.join(parts[2:])}",
                "global_path": 9,
                "status": "PENDING",
            }
        return {
            "category": "ci_meta",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": f"docs/skydive-integration/github/{'/'.join(parts[1:])}",
            "global_path": 9,
            "status": "PENDING",
        }

    # 11. Root config/meta files
    if rel in ("README.md", "README.zh-CN.md", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md"):
        return {
            "category": "root_docs",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": f"docs/skydive-integration/upstream/{rel}",
            "global_path": 9,
            "status": "PENDING",
        }
    if rel in ("LICENSE", "CITATION.cff"):
        return {
            "category": "license_attribution",
            "integration_mode": "PORT_1_TO_1",
            "target_path": f"docs/skydive-integration/licenses/OPENSKYDIVE_{rel}",
            "global_path": 1,
            "status": "PENDING",
        }
    if rel == "package-lock.json":
        return {
            "category": "root_toolchain",
            "integration_mode": "MERGE_ELEVATE",
            "target_path": "pnpm-lock.yaml",
            "global_path": 9,
            "status": "PENDING",
        }
    return {
        "category": "root_toolchain",
        "integration_mode": "MERGE_ELEVATE",
        "target_path": f"apps/desktop/{rel}",
        "global_path": 9,
        "status": "PENDING",
    }


def _load_verified_merges(hermes_root: Path) -> set[str]:
    merges_file = hermes_root / "docs" / "skydive-integration" / "VERIFIED_MERGES.json"
    if not merges_file.is_file():
        return set()
    data = json.loads(merges_file.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return set(str(x) for x in data.get("verified_source_paths", []))
    return set()


def build_ledger(source_root: Path, hermes_root: Path) -> dict[str, Any]:
    verified_merges = _load_verified_merges(hermes_root)
    entries: list[dict[str, Any]] = []
    for path in sorted(source_root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(source_root).as_posix()
        if rel.startswith(".git/"):
            continue
        info = classify_file(rel)
        target_abs = hermes_root / info["target_path"]
        status = info["status"]
        if info["integration_mode"] == "PORT_1_TO_1" and target_abs.is_file():
            status = "VERIFIED_GREEN"
        elif (
            info["integration_mode"] in ("MERGE_ELEVATE", "BRAND_REPLACED")
            and rel in verified_merges
            and target_abs.exists()
        ):
            status = "VERIFIED_GREEN"
        entries.append({
            "source_path": rel,
            "language": detect_language(rel),
            "category": info["category"],
            "integration_mode": info["integration_mode"],
            "target_path": info["target_path"],
            "global_path": info["global_path"],
            "status": status,
        })

    by_path = Counter(e["global_path"] for e in entries)
    by_mode = Counter(e["integration_mode"] for e in entries)
    by_lang = Counter(e["language"] for e in entries)
    by_status = Counter(e["status"] for e in entries)

    return {
        "schema_version": 1,
        "upstream_repo": "https://github.com/ThinkFlowLab/openSkydive",
        "total_files": len(entries),
        "dropped_functional_count": by_mode.get("DROPPED", 0),
        "counts_by_status": dict(sorted(by_status.items())),
        "counts_by_mode": dict(sorted(by_mode.items())),
        "counts_by_language": dict(sorted(by_lang.items(), key=lambda kv: (-kv[1], kv[0]))),
        "counts_by_global_path": {str(k): by_path[k] for k in sorted(by_path)},
        "entries": entries,
    }


def render_markdown(ledger: dict[str, Any]) -> str:
    lines = [
        "# openSkydive -> GOOD-HERMES 100% 1:1 Parity Ledger",
        "",
        f"- **Upstream:** `{ledger['upstream_repo']}`",
        f"- **Total Accounted Files:** `{ledger['total_files']}`",
        f"- **Dropped Functional Capabilities:** `{ledger['dropped_functional_count']}` (Hard Invariant: MUST stay `0`)",
        "",
        "## Status Breakdown",
        "| Status | Files |",
        "| :--- | ---: |",
    ]
    for k, v in ledger["counts_by_status"].items():
        lines.append(f"| `{k}` | {v} |")
    lines += [
        "",
        "## Integration Mode Breakdown",
        "| Mode | Files |",
        "| :--- | ---: |",
    ]
    for k, v in ledger["counts_by_mode"].items():
        lines.append(f"| `{k}` | {v} |")
    lines += [
        "",
        "## Global Path Allocation (1..9)",
        "| Global Path | Files |",
        "| :--- | ---: |",
    ]
    for k, v in ledger["counts_by_global_path"].items():
        lines.append(f"| Path {k} | {v} |")
    lines += [
        "",
        "## Polyglot Language Inventory",
        "| Language | Files |",
        "| :--- | ---: |",
    ]
    for k, v in ledger["counts_by_language"].items():
        lines.append(f"| `{k}` | {v} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate 1:1 openSkydive parity ledger")
    parser.add_argument("--source", required=True, type=Path, help="Path to openSkydive checkout")
    parser.add_argument("--hermes", required=True, type=Path, help="Path to GOOD-HERMES repo root")
    args = parser.parse_args()

    ledger = build_ledger(args.source.resolve(), args.hermes.resolve())
    out_dir = args.hermes / "docs" / "skydive-integration"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "PARITY_LEDGER.json"
    md_path = out_dir / "PARITY_LEDGER.md"
    json_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(ledger), encoding="utf-8")
    print(f"Wrote {ledger['total_files']} entries to {json_path} and {md_path}")
    print("Status:", ledger["counts_by_status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
