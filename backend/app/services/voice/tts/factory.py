"""TTS Provider 工厂。"""

from __future__ import annotations

from backend.app.core.settings import Settings
from backend.app.services.voice.tts.base import TTSProvider
from backend.app.services.voice.tts.disabled import DisabledTTSProvider
from backend.app.services.voice.tts.siliconflow_provider import SiliconFlowTTSProvider


def build_tts(settings: Settings) -> TTSProvider:
    if settings.tts_provider == "siliconflow":
        return SiliconFlowTTSProvider(settings)
    return DisabledTTSProvider("TTS 未启用：设置 TTS_PROVIDER=siliconflow 与 TTS_API_KEY")
