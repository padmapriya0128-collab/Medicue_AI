from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Server
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    BACKEND_ENV: str = "development"

    # Security
    SECRET_KEY: str
    SESSION_COOKIE_NAME: str = "medicue_session"
    SESSION_COOKIE_SECURE: bool = False
    SESSION_COOKIE_SAMESITE: str = "lax"
    SESSION_TTL_SECONDS: int = 3600

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    # Database (SQLite for local dev, PostgreSQL for deployment)
    DATABASE_URL: str
    DB_AUTO_CREATE_TABLES: bool = True

    # File Storage ("local" or "supabase")
    STORAGE_TYPE: str = "local"
    LOCAL_STORAGE_PATH: str = "./uploads"
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "medicue-private"
    SUPABASE_STORAGE_TIMEOUT_SECONDS: float = 30.0
    MAX_XRAY_SIZE_MB: int = 15
    MAX_REPORT_SIZE_MB: int = 10

    # AI / Gemini
    AI_MODEL_PATH: str = ""
    AI_MODEL_FORMAT: str = ""  # "onnx" or "torch"
    AI_MODEL_VERSION: str = ""
    AI_CLASS_LABELS: str = ""  # comma-separated
    AI_INPUT_SIZE: int = 224
    AI_TARGET_LAYER: str = ""
    # Hosted chest X-ray model (generic inference endpoint)
    HOSTED_CHEST_MODEL_ENABLED: bool = False
    HOSTED_CHEST_MODEL_URL: str = ""
    HOSTED_CHEST_MODEL_API_KEY: str = ""
    HOSTED_CHEST_MODEL_TIMEOUT_SECONDS: float = 180.0
    # Follow-up comparison thresholds (TorchXRayVision calibrated sigmoid probabilities in [0, 1])
    COMPARISON_DETECTION_THRESHOLD: float = 0.5
    COMPARISON_MEANINGFUL_CHANGE_THRESHOLD: float = 0.05
    # Knowledge base / RAG
    KNOWLEDGE_INGESTION_TOKEN: str = ""
    RAG_CHUNK_SIZE: int = 1200
    RAG_CHUNK_OVERLAP: int = 150
    RAG_MAX_CHUNKS: int = 5
    RAG_MIN_SCORE: float = 0.0
    # LLM (OpenAI-compatible chat completions)
    LLM_PROVIDER: str = "openai_compatible"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = ""
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 800
    # OCR
    OCR_ENABLED: bool = False
    OCR_LANGUAGE: str = "eng"
    MAX_OCR_SIZE_MB: int = 20
    OCR_TIMEOUT_SECONDS: float = 60.0
    OCR_MAX_PAGES: int = 10
    TESSERACT_CMD: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"
    EMBEDDING_MODEL: str = "embedding-001"

    # Email
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""
    SMTP_FROM: str = "noreply@medicue.ai"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            raw = v.strip()
            if raw.startswith("["):
                import json

                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(s).strip() for s in parsed if str(s).strip()]
                except json.JSONDecodeError:
                    pass
            return [s.strip() for s in raw.split(",") if s.strip()]
        return v

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

settings = Settings()