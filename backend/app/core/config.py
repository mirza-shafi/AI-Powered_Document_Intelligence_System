"""Typed application settings, loaded from environment variables (and an optional .env)."""

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    backend_host: str = "0.0.0.0"
    backend_port: int = Field(8000, ge=1, le=65535)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Database
    database_url: str = "postgresql+psycopg://docintel:change-me-local-only@localhost:5432/docintel"
    db_pool_size: int = Field(5, ge=1)
    db_connect_timeout_seconds: int = Field(5, ge=1)

    # Queue
    valkey_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    worker_concurrency: int = Field(2, ge=1, le=16)

    # LLM. SecretStr keeps the key out of repr() and logs.
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    llm_timeout_seconds: float = Field(60, gt=0)
    llm_max_retries: int = Field(3, ge=0, le=10)
    # json_schema (strict, verified on Groq) or json_object (JSON mode + Pydantic validation only).
    llm_structured_mode: Literal["json_schema", "json_object"] = "json_schema"
    # Per-call cap on document text sent to the LLM (~4 chars per token; free tier allows 8k tokens/min).
    llm_max_input_chars: int = Field(12000, ge=1000, le=200000)
    llm_max_backoff_seconds: float = Field(60, gt=0)
    llm_cache_ttl_seconds: int = Field(7 * 24 * 3600, ge=0)

    # Processing
    ocr_engine: Literal["rapidocr"] = "rapidocr"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    model_cache_dir: str = "/models"
    upload_dir: str = "/app/storage/uploads"
    max_upload_mb: int = Field(100, ge=1, le=2048)
    pdf_batch_size: int = Field(20, ge=1, le=500)
    max_pdf_pages: int = Field(2000, ge=1, le=20000)
    ocr_render_dpi: int = Field(200, ge=72, le=400)
    # Page needs at least this many usable characters to count as digital text.
    pdf_min_text_chars: int = Field(30, ge=0)
    max_image_pixels: int = Field(60_000_000, ge=1_000_000)  # decompression-bomb guard
    max_spreadsheet_rows: int = Field(200_000, ge=1)
    # Cells, not just rows: a sheet of 16,384-column rows fits the row limit but not memory.
    max_spreadsheet_cells: int = Field(5_000_000, ge=1)
    max_zip_uncompressed_mb: int = Field(500, ge=1)  # XLSX zip-bomb guard
    max_files_per_upload: int = Field(20, ge=1, le=200)

    # Jobs
    job_max_attempts: int = Field(3, ge=1, le=10)
    job_retry_delay_seconds: int = Field(60, ge=1)  # transient failures, e.g. LLM rate limit
    # A processing job whose heartbeat is older than this is treated as stuck (worker died).
    job_stale_after_seconds: int = Field(900, ge=60)
    # One pipeline run may take this long before it is stopped and failed with PROCESSING_TIMEOUT.
    # The default fits the measured worst case (1,000 pages with every page OCRed plus LLM extraction of
    # every invoice at the free-tier rate) and stays below the broker visibility timeout (6 h).
    job_soft_time_limit_seconds: int = Field(18_000, ge=60, le=20_000)
    # Hard kill this long after the soft limit, if the soft limit could not interrupt native code.
    job_hard_time_limit_grace_seconds: int = Field(600, ge=30, le=1_200)
    # Worker processes are replaced after this many tasks or once resident memory passes this (KiB).
    worker_max_tasks_per_child: int = Field(100, ge=1)
    worker_max_memory_per_child_kb: int = Field(2_500_000, ge=200_000)
    api_max_page_size: int = Field(100, ge=10, le=1000)

    # Validation and cross-verification
    validation_rounding_tolerance: Decimal = Field(Decimal("0.01"), ge=0)
    # Fields that make up the duplicate-invoice key (normalised before comparing).
    duplicate_key_fields: list[Literal["supplier", "invoice_number", "total", "invoice_date", "customer"]] = Field(
        default_factory=lambda: ["supplier", "invoice_number", "total"], min_length=1
    )
    verify_weight_invoice_number: float = Field(0.5, ge=0, le=1)
    verify_weight_supplier: float = Field(0.2, ge=0, le=1)
    verify_weight_date: float = Field(0.1, ge=0, le=1)
    verify_weight_total: float = Field(0.2, ge=0, le=1)
    verify_date_window_days: int = Field(3, ge=0)
    verify_auto_match_threshold: float = Field(0.85, ge=0, le=1)
    verify_review_threshold: float = Field(0.6, ge=0, le=1)
    # Matching builds len(left) x len(right) score matrices in memory; this bounds them.
    verify_max_invoices_per_side: int = Field(2000, ge=1, le=20000)

    # Semantic search
    embeddings_enabled: bool = True
    # Load the embedding model in a background thread when the API starts, so the first query is not slow.
    embedding_warmup: bool = True
    chunk_size_chars: int = Field(800, ge=200, le=4000)
    chunk_overlap_chars: int = Field(150, ge=0, le=2000)
    embedding_batch_size: int = Field(32, ge=1, le=512)
    semantic_max_results: int = Field(50, ge=1, le=200)

    @field_validator("groq_api_key", mode="before")
    @classmethod
    def _empty_key_is_none(cls, v: object) -> object:
        return None if v in ("", None) else v

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard_origin(cls, v: list[str]) -> list[str]:
        # An explicit allowlist is required; "*" would defeat same-origin protection.
        if any(o.strip() == "*" for o in v):
            raise ValueError("CORS_ORIGINS must be an explicit list of origins, not '*'")
        return [o.strip() for o in v if o.strip()]

    @model_validator(mode="after")
    def _check_verification_config(self) -> "Settings":
        total = (
            self.verify_weight_invoice_number
            + self.verify_weight_supplier
            + self.verify_weight_date
            + self.verify_weight_total
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError("cross-verification weights must sum to 1.0")
        if self.chunk_overlap_chars >= self.chunk_size_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS must be smaller than CHUNK_SIZE_CHARS")
        if self.verify_review_threshold > self.verify_auto_match_threshold:
            raise ValueError("VERIFY_REVIEW_THRESHOLD must not exceed VERIFY_AUTO_MATCH_THRESHOLD")
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def groq_configured(self) -> bool:
        return self.groq_api_key is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
