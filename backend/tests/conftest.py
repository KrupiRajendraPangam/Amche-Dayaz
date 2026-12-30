"""Shared test setup: temporary storage, a fake Sarvam client, and a reset rate limiter for each test."""

import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

# Set these before the app is imported: settings and the database engine are created on import.
_TMP = Path(tempfile.mkdtemp(prefix="aamchem-tests-"))
os.environ["SARVAM_API_KEY"] = "test-key"
os.environ["INVITE_CODE_PEPPER"] = "test-invite-code-pepper-32-characters"
if not os.environ.get("DATABASE_URL", "").startswith("postgresql"):
    os.environ["DATABASE_URL"] = "postgresql+psycopg://aamchem:aamchem@127.0.0.1:5432/aamchem"


def _use_test_database(url: str) -> str:
    """Keep pytest off the family book's database."""
    parsed = make_url(url)
    database = parsed.database or "aamchem"
    if not database.endswith("_test"):
        parsed = parsed.set(database=f"{database}_test")
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": parsed.database},
        ).scalar()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    admin.dispose()
    return parsed.render_as_string(hide_password=False)


os.environ["DATABASE_URL"] = _use_test_database(os.environ["DATABASE_URL"])
os.environ["RECORDINGS_DIR"] = str(_TMP / "recordings")

from app import sarvam_client  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.limits import limiter  # noqa: E402
from app.main import settings  # noqa: E402
from app.models import Family, FamilyMember, Recording, UnansweredQuestion, VoiceProfile  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


def fake_embed_texts(texts: list[str]) -> list[list[float]]:
    """Return stable unit vectors so tests never call Sarvam embeddings."""
    vectors = []
    for text in texts:
        vector = [0.0] * 768
        for index, char in enumerate(text.encode("utf-8")[:768]):
            vector[index] = ((char % 17) + 1) / 17
        norm = sum(value * value for value in vector) ** 0.5 or 1.0
        vectors.append([value / norm for value in vector])
    return vectors


class FakeSpeechToText:
    """Records each call and returns a canned transcript (or raises a preset error)."""

    def __init__(self):
        self.calls = []
        self.error = None
        self.response = SimpleNamespace(transcript="नमस्ते", language_code="kok-IN", request_id="req-1")

    def transcribe(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeTranslate:
    def __init__(self):
        self.calls = []
        self.error = None
        self.translated_text = "Hello"
        self.transliterate_calls = []
        self.transliterations = {}
        self.transliterate_error = None

    def transliterate(self, **kwargs):
        self.transliterate_calls.append(kwargs)
        if self.transliterate_error is not None:
            raise self.transliterate_error
        text = kwargs["input"]
        return SimpleNamespace(transliterated_text=self.transliterations.get(text, text))

    def translate(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(translated_text=self.translated_text, request_id="tr-1")


class FakeBatchJob:
    def __init__(self, owner):
        self.owner = owner
        self.job_id = "job-1"
        self.file_paths = []

    def upload_files(self, file_paths):
        self.file_paths = list(file_paths)
        self.owner.uploads.append(self.file_paths)

    def start(self):
        self.owner.started = True

    def wait_until_complete(self):
        self.owner.waited = True

    def get_file_results(self):
        if self.owner.fail:
            return {"successful": [], "failed": [{"file_name": "clip.wav", "error_message": "bad audio"}]}
        return {"successful": [{"file_name": Path(self.file_paths[0]).name}], "failed": []}

    def download_outputs(self, output_dir):
        Path(output_dir, "result.json").write_text(
            json.dumps({"transcript": self.owner.transcript}),
            encoding="utf-8",
        )


class FakeSpeechToTextJob:
    def __init__(self):
        self.calls = []
        self.uploads = []
        self.started = False
        self.waited = False
        self.fail = False
        self.transcript = "लांब कोंकणी गोष्ट"

    def create_job(self, **kwargs):
        self.calls.append(kwargs)
        return FakeBatchJob(self)


class FakeDictateJobs:
    def __init__(self, owner):
        self.owner = owner

    def create(self, **kwargs):
        self.owner.job_calls.append(kwargs)
        if self.owner.error is not None:
            raise self.owner.error
        return SimpleNamespace(job_id="dictate-job-1", job_state="Accepted")

    def get(self, job_id):
        self.owner.get_calls.append(job_id)
        return SimpleNamespace(
            job_id=job_id,
            job_state=self.owner.job_state,
            error=self.owner.job_error,
            result=None if self.owner.job_state != "Completed" else self.owner.response,
        )

    def delete(self, job_id):
        self.owner.deleted.append(job_id)


class FakeDictate:
    """Records Dictate clip and job calls and returns cleaned story text."""

    def __init__(self):
        self.calls = []
        self.job_calls = []
        self.get_calls = []
        self.deleted = []
        self.error = None
        self.job_state = "Completed"
        self.job_error = None
        self.response = SimpleNamespace(
            transcript="उम नमस्ते नमस्ते",
            text="नमस्ते.",
            language_code="kok-IN",
            request_id="dict-1",
            degraded=None,
            output=SimpleNamespace(text='{"title": "नमस्कार"}', degraded=None),
        )
        self.jobs = FakeDictateJobs(self)

    def transcribe(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeChat:
    def __init__(self):
        self.calls = []
        self.recording_id = None
        self.chunk_index = 0
        self.content = None
        self.error = None
        self.answer = "A short answer from the passage."
        self.voice_reply = "I remember that."
        self.voice_chunk_index = 0
        self.voice_content = None
        self.voice_replies = []

    def completions(self, **kwargs):
        return self.completions_v2(**kwargs)

    def completions_v2(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        system = ""
        messages = kwargs.get("messages") or []
        if messages:
            system = str(messages[0].get("content") or "")
        if "speaking from a recording they made" in system:
            content = self.voice_content
            if self.voice_replies:
                content = json.dumps({"reply": self.voice_replies.pop(0)}, ensure_ascii=False)
            if content is None:
                content = json.dumps(
                    {"reply": self.voice_reply, "chunk_index": self.voice_chunk_index},
                    ensure_ascii=False,
                )
        else:
            content = self.content
            if content is None:
                content = json.dumps(
                    {
                        "recording_id": self.recording_id,
                        "chunk_index": self.chunk_index if self.recording_id else None,
                        "answer": self.answer if self.recording_id else None,
                    }
                )
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=content, reasoning_content="The saved page matches the question.")
                )
            ]
        )


class FakeVoiceCloning:
    """Records voice create and convert calls and returns canned audio."""

    def __init__(self):
        self.create_calls = []
        self.convert_calls = []
        self.next_voice = 1
        self.create_error = None
        self.convert_error = None

    def create_voice(self, **kwargs):
        self.create_calls.append(kwargs)
        if self.create_error is not None:
            raise self.create_error
        voice_id = f"svc-voice-{self.next_voice}"
        self.next_voice += 1
        return SimpleNamespace(data=SimpleNamespace(voice_id=voice_id, status="saved"))

    def convert(self, **kwargs):
        self.convert_calls.append(kwargs)
        if self.convert_error is not None:
            raise self.convert_error
        from tests.audio_samples import wav_bytes
        import base64

        encoded = base64.b64encode(wav_bytes(0.4)).decode("ascii")
        return SimpleNamespace(audio_b64=encoded, audio=encoded, request_id="voice-1")


class FakeSarvamClient:
    def __init__(self):
        self.speech_to_text = FakeSpeechToText()
        self.text = FakeTranslate()
        self.speech_to_text_job = FakeSpeechToTextJob()
        self.dictate = FakeDictate()
        self.chat = FakeChat()
        self.voice_cloning = FakeVoiceCloning()


@pytest.fixture(scope="session", autouse=True)
def create_test_tables():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    limiter.reset()
    yield


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    monkeypatch.setattr(sarvam_client, "embed_texts", fake_embed_texts)


@pytest.fixture(autouse=True)
def clean_saved_recordings():
    yield
    with SessionLocal() as db:
        db.query(UnansweredQuestion).delete()
        db.query(Recording).delete()
        db.query(VoiceProfile).delete()
        db.query(FamilyMember).delete()
        db.query(Family).delete()
        db.commit()
    if settings.recordings_dir.exists():
        for path in settings.recordings_dir.iterdir():
            if path.is_file():
                path.unlink()


@pytest.fixture(autouse=True)
def family_book(reset_rate_limiter):
    """Create a family and send its editor token on every request from the shared test client.

    Creating a family is rate limited, so the limiter has to be reset first.
    """
    from tests.test_api import client

    client.headers.pop("X-Family-Token", None)
    response = client.post("/api/families", json={"name": "Test family", "member_name": "Aai"})
    assert response.status_code == 201, response.text
    body = response.json()
    client.headers["X-Family-Token"] = body["token"]
    client.family_id = body["family_id"]
    client.family_token = body["token"]
    client.member_id = body["member"]["id"]
    client.invite_code = body["invite_code"]
    yield body
    client.headers.pop("X-Family-Token", None)


@pytest.fixture
def fake_client(monkeypatch):
    """Replaces the real Sarvam client so no test calls the network or spends credits."""
    client = FakeSarvamClient()
    sarvam_client._native_name.cache_clear()
    monkeypatch.setattr(sarvam_client, "get_client", lambda: client)
    return client


@pytest.fixture
def fake_sarvam(fake_client):
    return fake_client.speech_to_text


@pytest.fixture
def recordings_dir() -> Path:
    return settings.recordings_dir
