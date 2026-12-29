"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    sarvam_api_key: str
    invite_code_pepper: str
    database_url: str = "postgresql+psycopg://aamchem:aamchem@localhost:5432/aamchem"
    recordings_dir: Path = BACKEND_DIR / "recordings"

    max_upload_mb: int = 25
    # Dictate cleans clips of at most 30 seconds. Longer files use a Dictate job.
    max_rest_audio_seconds: float = 30.0
    # Saved stories may be up to 2 hours. Dictate jobs clean recordings up to 1 hour.
    max_audio_seconds: float = 2 * 60 * 60
    transcribe_rate_limit: str = "10/minute"
    save_rate_limit: str = "10/minute"

    # Ask retrieval: longest paragraph kept whole, shortest paragraph that stands alone,
    # overlap inside split paragraphs, and how many chunks each stage keeps.
    chunk_chars: int = 800
    chunk_min_chars: int = 150
    chunk_overlap_sentences: int = 1
    ask_vector_candidates: int = 24
    ask_rerank_candidates: int = 12
    ask_chunks_per_recording: int = 2

    @field_validator("invite_code_pepper")
    @classmethod
    def pepper_is_long_enough(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("INVITE_CODE_PEPPER must be at least 32 characters.")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
