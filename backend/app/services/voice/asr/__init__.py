"""ASR 能力包。"""

from backend.app.services.voice.asr.base import (
    ASRError,
    ASRProvider,
    ASRUnavailableError,
    TranscriptionResult,
)
from backend.app.services.voice.asr.factory import build_asr

__all__ = [
    "ASRProvider",
    "ASRError",
    "ASRUnavailableError",
    "TranscriptionResult",
    "build_asr",
]
