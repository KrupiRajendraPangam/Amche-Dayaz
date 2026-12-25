# आमचें दायज (Aamche Dayaj, "Our Heritage")

A voice-first web app where elders share family rituals, culture, recipes and stories in their own language, and younger family members ask questions and hear the elder's **original recording** as the answer.

The app only answers from saved family recordings. It never invents traditions and never clones voices.

## Built with Sarvam AI

| Sarvam product | What it does in the app |
| --- | --- |
| Saaras v4 (speech-to-text) | Transcribes recordings in Konkani (`kok-IN`), Marathi and Hindi |
| Sarvam Translate *(coming)* | Adds an English version of each transcript |
| Sarvam 105B *(coming)* | Finds which saved recordings answer a question |
| Bulbul *(coming)* | Speaks short app messages in Hindi, Marathi or English |

## Project layout

```
backend/    FastAPI API, SQLite database (Alembic migrations), all Sarvam calls
frontend/   React + Vite web app (mobile-first)
```

## Setup

### Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (runs everything)
- A Sarvam API key from [indus.sarvam.ai](https://indus.sarvam.ai/key-management)

### 1. Configure

```bash
cp .env.example .env
```

Open `.env` and set `SARVAM_API_KEY` and `EDIT_PASSCODE`.

### 2. Start the app

```bash
docker compose up --build
```

Open http://localhost:5173.

- The API runs at http://localhost:8000 (health check: http://localhost:8000/api/health).
- Database migrations run automatically on start.
- The database and audio files are kept in `backend/data/` and `backend/recordings/` on your machine.
- Code changes reload automatically in both the frontend and the backend.

If you change `.env`, restart with `docker compose down` and then `docker compose up`.

### Running the tests

```bash
docker compose run --rm backend pytest
docker compose run --rm frontend npm test
```

Sarvam is faked in the tests, so they need no API key and use no credits.

## Using the app

1. Choose the language spoken in the clip (Konkani is the default).
2. Pick an audio file of **30 seconds or less** (WAV, MP3, M4A, OGG, OPUS, WebM, FLAC, AAC or AMR, up to 10 MB).
3. Press **Show transcript**.

Longer stories, in-browser recording, translation and question answering are coming in the next updates.

## License

See [LICENSE](LICENSE).
