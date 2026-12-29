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
    # Set in the production image. Local Docker serves the React app separately.
    static_dir: Path | None = None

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

    # Voice cloning: shortest clip, longest clip, seconds kept for the clone, and chat retrieval.
    voice_min_seconds: float = 10
    voice_max_seconds: float = 120
    voice_reference_seconds: float = 15
    voice_candidates: int = 6
    voice_history_messages: int = 10

    @field_validator("invite_code_pepper")
    @classmethod
    def pepper_is_long_enough(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("INVITE_CODE_PEPPER must be at least 32 characters.")
        return value

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        """Render supplies postgresql://. SQLAlchemy needs the psycopg driver."""
        if value.startswith("postgres://"):
            value = "postgresql://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
