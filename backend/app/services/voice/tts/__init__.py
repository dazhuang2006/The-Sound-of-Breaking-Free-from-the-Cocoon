"""TTS 能力包。"""

from backend.app.services.voice.tts.base import SpeechResult, TTSError, TTSProvider, TTSUnavailableError
from backend.app.services.voice.tts.factory import build_tts

__all__ = [
    "SpeechResult",
    "TTSError",
    "TTSProvider",
    "TTSUnavailableError",
    "build_tts",
]
