"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    sarvam_api_key: str
    edit_passcode: str
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'aamchem_dayaj.db').as_posix()}"
    recordings_dir: Path = BACKEND_DIR / "recordings"

    max_upload_mb: int = 25
    # Dictate cleans clips of at most 30 seconds. Longer files use a Dictate job.
    max_rest_audio_seconds: float = 30.0
    # Saved stories may be up to 2 hours. Dictate jobs clean recordings up to 1 hour.
    max_audio_seconds: float = 2 * 60 * 60
    transcribe_rate_limit: str = "10/minute"
    save_rate_limit: str = "10/minute"


@lru_cache
def get_settings() -> Settings:
    return Settings()
