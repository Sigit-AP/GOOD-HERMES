"""GOOD-HERMES tool bridge for openSkydive's System-1 Local Vision (`locate` & `watch_and_click`)."""

from __future__ import annotations

import os
from typing import Any, Mapping

COMPUTER_USE_LOCATE_SCHEMA: dict[str, Any] = {
    "name": "computer_use_locate",
    "description": (
        "Locate a described UI target on screen using local System-1 vision model "
        "(microsoft/GUI-Actor-2B-Qwen2-VL via MLX on Apple Silicon or PyTorch CUDA/MPS/CPU)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "app": {"type": "string", "description": "Target application name."},
            "target": {"type": "string", "description": "Visual description of target UI element."},
        },
        "required": ["app", "target"],
    },
}

COMPUTER_USE_WATCH_CLICK_SCHEMA: dict[str, Any] = {
    "name": "computer_use_watch_click",
    "description": (
        "Repeated high-speed clicking on a UI control or bounded window region using local "
        "System-1 vision + native screen-stream + OCR verification with pointer/Esc hard-stop."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "app": {"type": "string"},
            "target": {"type": "string"},
            "max_clicks": {"type": "integer", "default": 600, "maximum": 1000},
            "max_seconds": {"type": "number", "default": 30.0, "maximum": 120.0},
            "region": {
                "type": "array",
                "items": {"type": "number"},
                "minItems": 4,
                "maxItems": 4,
            },
        },
        "required": ["app", "target"],
    },
}


def system1_status(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Report System-1 local vision availability, pinned weight manifest, and reason if inactive."""
    from tools.computer_use.skydive import locate_model, locate_weights

    effective_env = dict(os.environ) if env is None else dict(env)
    choice = locate_model.choose(effective_env)
    unavailable = isinstance(choice, locate_model.Unavailable)
    return {
        "available": not unavailable,
        "reason": choice.reason if unavailable else "ready",
        "pinned_revision": locate_weights.REVISION,
        "manifest_file_count": len(locate_weights.MANIFEST),
    }
