"""ASR Provider 工厂（只保留云端 HTTP 接口）。"""

from __future__ import annotations

from backend.app.core.logging import get_logger
from backend.app.core.settings import Settings
from backend.app.services.voice.asr.base import ASRProvider
from backend.app.services.voice.asr.disabled import DisabledASRProvider
from backend.app.services.voice.asr.http_provider import HttpASRProvider

logger = get_logger(__name__)

_DISABLED_REASON = (
    "语音识别未启用：配置 ASR_PROVIDER=http 与 ASR_HTTP_URL / ASR_HTTP_API_KEY 后重启服务"
)


def build_asr(settings: Settings) -> ASRProvider:
    if settings.asr_provider == "http":
        if not settings.asr_http_url:
            logger.warning("ASR_PROVIDER=http 但 ASR_HTTP_URL 为空，语音接口将返回 503")
            return DisabledASRProvider("ASR_PROVIDER=http 但未配置 ASR_HTTP_URL")
        return HttpASRProvider(settings)
    return DisabledASRProvider(_DISABLED_REASON)
