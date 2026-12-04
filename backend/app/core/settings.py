"""全局配置。

所有配置均可通过环境变量或 `.env` 覆盖，命名与字段名一致（大小写不敏感）。
默认值刻意选择"零外部依赖即可启动"：SQLite + 内存向量库 + Mock LLM，
方便本地开发、CI 与答辩演示；生产环境通过环境变量切换到 MySQL / Milvus / DeepSeek。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py → backend/（data、knowledge 都以它为准，不依赖启动目录）
BASE_DIR = Path(__file__).resolve().parents[2]
# 项目根；.env 固定读根目录那一份，与启动目录无关
PROJECT_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_DEV_SECRET = "dev-only-secret-please-change-32bytes"
WEAK_SECRETS = {
    DEFAULT_DEV_SECRET,
    "please-change-to-a-long-random-string",
    "please-change-this-secret-key-32bytes",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # ---------- 应用 ----------
    app_name: str = "破茧之声"
    app_version: str = "0.1.0"
    env: Literal["dev", "test", "prod"] = "dev"
    debug: bool = False
    api_prefix: str = "/api/v1"
    secret_key: str = Field(default=DEFAULT_DEV_SECRET, min_length=16)
    access_token_expire_minutes: int = 60 * 24
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ---------- 数据库 ----------
    database_url: str = f"sqlite+aiosqlite:///{(BASE_DIR / 'data' / 'app.db').as_posix()}"
    db_echo: bool = False
    auto_create_tables: bool = True

    # ---------- 缓存 ----------
    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_enabled: bool = True
    cache_ttl_seconds: int = 1800

    # ---------- LLM ----------
    # auto：按 deepseek → siliconflow 的优先级自动选第一个配了 key 的；都没有就用 mock。
    # 显式写 mock / deepseek / siliconflow 则只认那一个（没 key 时同样降级 mock）。
    llm_provider: Literal["auto", "mock", "deepseek", "siliconflow"] = "auto"
    deepseek_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("DEEPSEEK_API_KEY", "LLM_API_KEY"),
    )
    deepseek_base_url: str = Field(
        default="https://api.deepseek.com",
        validation_alias=AliasChoices("DEEPSEEK_BASE_URL", "LLM_BASE_URL"),
    )
    # DeepSeek 官方当前对话模型名：deepseek-flash（已升级为 V4.1-Flash）
    deepseek_model: str = Field(
        default="deepseek-flash",
        validation_alias=AliasChoices("DEEPSEEK_MODEL", "LLM_MODEL"),
    )
    # 备用 OpenAI 兼容端点（默认 SiliconFlow；同一把 key 也能跑 ASR/TTS/embedding）
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_model: str = "deepseek-ai/DeepSeek-V3"
    llm_temperature: float = 0.5
    llm_timeout_seconds: float = 60.0
    llm_max_tokens: int = 900
    # ---- Agent 熔断：单轮对话里模型 / 工具最多调几次，防死循环烧钱 ----
    agent_max_model_calls: int = 8
    agent_max_tool_calls: int = 12

    # ---- 会话记忆（checkpoint）与上下文管理 ----
    checkpoint_enabled: bool = True
    checkpoint_db_path: Path = BASE_DIR / "data" / "checkpoints.sqlite3"
    sqlite_busy_timeout_ms: int = 5_000
    # ---- 长期记忆（跨会话，按用户挂钩）----
    memory_enabled: bool = True
    memory_inject_limit: int = 5
    # 输入 token 超过它才清理旧工具结果；keep = 保留最近几条
    agent_context_trigger_tokens: int = 40_000
    agent_context_keep_tool_results: int = 4
    agent_context_placeholder: str = "[已清理：较早的工具结果被压缩以节省上下文]"
    # 与 ASR/TTS 同理：本机代理变量格式不标准（NO_PROXY 含 [::1]）时，
    # httpx 会在解析代理阶段直接抛 InvalidURL，关掉 trust_env 走直连。
    llm_trust_env: bool = False

    # ---------- 向量化 ----------
    # hash = 零依赖离线特征哈希；http = 云端 OpenAI 兼容嵌入接口（唯一的生产路径）
    embedding_provider: Literal["hash", "http"] = "hash"
    embedding_dim: int = 512
    embedding_http_url: str = ""
    embedding_http_api_key: str = ""
    embedding_http_model: str = "bge-m3"
    # 与 ASR/TTS 同理：本机代理变量格式不标准（NO_PROXY 含 [::1]）时，
    # httpx 会在解析代理阶段直接抛 InvalidURL，关掉 trust_env 走直连。
    embedding_http_trust_env: bool = False

    # ---------- 向量库 ----------
    vector_backend: Literal["memory", "milvus"] = "memory"
    milvus_uri: str = "http://127.0.0.1:19530"
    # milvus-lite：本地单文件向量库（填入路径即启用，优先生效）
    milvus_lite_path: str = ""
    milvus_token: str = ""
    milvus_collection: str = "pojian_kb"

    # ---------- RAG ----------
    kb_dir: str = "knowledge"
    kb_index_path: str = "data/kb/index.json"
    rag_top_k: int = 4
    rag_min_score: float = 0.3
    rag_chunk_size: int = 320
    rag_chunk_overlap: int = 60
    rag_lexical_weight: float = 0.25

    # ---------- 业务 ----------
    history_window: int = 10
    followup_window_days: int = 7
    training_max_hint_level: int = 2
    # 2D 游戏里的儿童回答是否允许真实模型做语义复判（mock 模式无效）
    game_llm_judge: bool = True

    # ---------- 语音识别（ASR） ----------
    # disabled = 不启用（接口返回明确错误）；http = 云端 OpenAI 兼容接口
    asr_provider: Literal["disabled", "http"] = "disabled"
    asr_language: str = "zh"
    asr_timeout_seconds: float = 120.0
    asr_max_upload_mb: float = 20.0
    asr_max_duration_seconds: float = 120.0
    asr_temp_dir: str = "data/tmp/asr"
    asr_http_url: str = ""
    asr_http_api_key: str = ""
    asr_http_model: str = "whisper-1"
    asr_http_trust_env: bool = False

    # ---------- 语音合成（TTS） ----------
    # disabled = 前端回退浏览器 voice；siliconflow = CosyVoice2 云端音色
    tts_provider: Literal["disabled", "siliconflow"] = "disabled"
    tts_model: str = "FunAudioLLM/CosyVoice2-0.5B"
    tts_voice: str = "FunAudioLLM/CosyVoice2-0.5B:diana"
    tts_speed: float = 1.0
    tts_api_key: str = ""
    tts_base_url: str = "https://api.siliconflow.cn/v1/audio/speech"
    tts_timeout_seconds: float = 60.0
    tts_max_chars: int = 1500
    tts_trust_env: bool = False
    # 合成结果落盘缓存：反复朗读的句子、以及服务重启后都能毫秒命中
    tts_cache_enabled: bool = True
    tts_cache_dir: str = "data/tts_cache"

    @model_validator(mode="after")
    def _resolve_relative_paths(self) -> Settings:
        """相对路径一律按 backend/ 解析，保证从任意目录启动都指向同一份数据。

        `.env` 里写 `MILVUS_LITE_PATH=./data/milvus.db` 这类相对值很自然，
        但进程的工作目录可能是项目根、也可能是别处；这里统一钉死到 backend/。
        """
        for name in ("kb_dir", "kb_index_path", "asr_temp_dir", "tts_cache_dir", "milvus_lite_path"):
            value = getattr(self, name)
            if value and not Path(value).is_absolute():
                setattr(self, name, str((BASE_DIR / value).resolve()))
        if self.database_url.startswith("sqlite") and ":///./" in self.database_url:
            head, tail = self.database_url.split(":///./", 1)
            self.database_url = f"{head}:///{(BASE_DIR / tail).resolve().as_posix()}"
        if not self.checkpoint_db_path.is_absolute():
            self.checkpoint_db_path = (BASE_DIR / self.checkpoint_db_path).resolve()
        return self

    @model_validator(mode="after")
    def _guard_secret_key(self) -> Settings:
        """生产环境禁止使用默认密钥，避免 JWT 可被伪造。"""
        if self.env == "prod" and (
            self.secret_key in WEAK_SECRETS or len(self.secret_key) < 32
        ):
            raise ValueError(
                "生产环境必须通过 SECRET_KEY 配置至少 32 位的随机密钥（不能使用默认值）"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def llm_configured(self) -> bool:
        """是否具备调用真实模型的最小条件（property 不进 model_fields，也不进 repr）。"""
        return self.llm_active_provider != "mock"

    @property
    def llm_active_provider(self) -> str:
        """按优先级选 provider：deepseek → siliconflow → mock。"""
        choice = self.llm_provider
        if choice == "mock":
            return "mock"
        if choice == "deepseek":
            return "deepseek" if self.deepseek_api_key.strip() else "mock"
        if choice == "siliconflow":
            return "siliconflow" if self.siliconflow_api_key.strip() else "mock"
        # auto
        if self.deepseek_api_key.strip():
            return "deepseek"
        if self.siliconflow_api_key.strip():
            return "siliconflow"
        return "mock"

    @property
    def llm_active_model(self) -> str:
        provider = self.llm_active_provider
        if provider == "deepseek":
            return self.deepseek_model
        if provider == "siliconflow":
            return self.siliconflow_model
        return "mock-template-v1"

    @property
    def llm_active_base_url(self) -> str:
        provider = self.llm_active_provider
        if provider == "deepseek":
            return self.deepseek_base_url
        if provider == "siliconflow":
            return self.siliconflow_base_url
        return ""

    @property
    def llm_active_api_key(self) -> str:
        provider = self.llm_active_provider
        if provider == "deepseek":
            return self.deepseek_api_key
        if provider == "siliconflow":
            return self.siliconflow_api_key
        return ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
