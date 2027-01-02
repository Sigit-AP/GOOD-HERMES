"""GOOD-HERMES Unified Full-Duplex Live Voice Bridge.

Merges GOOD-HERMES's existing CLI voice/TTS stack (`hermes_cli/voice.py`, `tools/tts_tool.py`)
with 100% of openSkydive's full-duplex barge-in pipeline (`live_gemini`, `live_openai_realtime`,
`live_openrouter`, `live_qwen`, `live_rtc` GPT-Live WebRTC, `live_asr_chat`, Silero VAD +
X-ASR 160ms `local_words`/`speech_detect`, `voice_decide`, and dual-hearing `voice_numbers`).
"""

from __future__ import annotations

from typing import Any

SUPPORTED_LIVE_VOICE_PROVIDERS: tuple[str, ...] = (
    "gemini",
    "openai",
    "openrouter",
    "qwen",
    "gpt-live",
    "asr-chat",
)


def live_voice_capabilities() -> dict[str, Any]:
    """Return structured status of GOOD-HERMES unified full-duplex live voice stack."""
    from tools.computer_use.skydive import voice_decide, voice_models, voice_numbers

    return {
        "providers": list(SUPPORTED_LIVE_VOICE_PROVIDERS),
        "barge_in_local_models": ["silero-vad", "sherpa-onnx-x-asr-160ms"],
        "voice_decide_loaded": hasattr(voice_decide, "decide"),
        "dual_hearing_number_guard": hasattr(voice_numbers, "one_form"),
        "voice_models_module": hasattr(voice_models, "MODELS") or hasattr(voice_models, "files"),
    }


def check_dual_hearing_numbers(local_heard: str, cloud_heard: str) -> dict[str, Any]:
    """Compare local X-ASR and cloud transcripts using openSkydive's number consistency check."""
    from tools.computer_use.skydive import voice_numbers

    local_norm = voice_numbers.one_form(local_heard)
    cloud_norm = voice_numbers.one_form(cloud_heard)
    return {
        "local_normalized": local_norm,
        "cloud_normalized": cloud_norm,
        "consistent": local_norm == cloud_norm,
    }
