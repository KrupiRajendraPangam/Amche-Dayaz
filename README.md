# आमचें दायज (Aamche Dayaj, "Our Heritage")

A voice-first web app where elders share family rituals, culture, recipes and stories in their own language, and younger family members ask questions and hear the elder's **original recording** as the answer.

The app only answers from saved family recordings. It never invents traditions and never clones voices.

## Built with Sarvam AI

| Sarvam product | What it does in the app |
| --- | --- |
| Saaras v4 (speech-to-text) | Shows a live transcript preview while recording, and transcribes saved stories in Konkani (`kok-IN`), Marathi and Hindi. Microphone recordings are transcribed from the saved audio with the realtime WebSocket. Uploads use the REST API; uploads longer than 30 seconds are split into REST pieces and joined. |
| Sarvam Translate | Adds an English version of each transcript, and updates it when the transcript is edited |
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

Open `.env` and set `SARVAM_API_KEY`. `EDIT_PASSCODE` can stay as a placeholder for now: the hackathon demo lets anyone save and edit stories.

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

1. Press **Record a story**.
2. Choose the language spoken, then record with the microphone or upload an audio file (WAV, MP3, M4A, OGG, OPUS, WebM, FLAC, AAC or AMR, up to 25 MB and 2 hours).
3. While recording you can **Stop** or **Cancel**. After stopping you can play the clip, **Record again**, or **Discard**. A live transcript preview appears while the person speaks.
4. Enter the teller's name and category, and tick **The teller has agreed**.
5. Press **Save story**. The saved transcript and English translation appear when they are ready. The live preview is only a guide; the archive transcript is made from the stored recording.
6. Use the category filters to browse stories. Open a story to play the original audio, or edit the transcript. Editing updates the English translation.
7. Press **Reprocess audio** to transcribe a saved story again from the original recording.

If transcription fails, the audio is kept and you can press **Retry transcript**.

Question answering is coming in the next update.

On a phone, open the app over HTTPS if you want to use the microphone. Browsers block microphone access on plain HTTP except on `localhost`.

## License

See [LICENSE](LICENSE).
