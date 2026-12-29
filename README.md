# आमचें दायज (Aamche Dayaj, "Our Heritage")

A voice-first web app where elders share family rituals, culture, recipes and stories in their own language, and younger family members ask questions and hear the elder's **original recording** as the answer.

The app only answers from saved family recordings. It never invents traditions and never clones voices.

## Built with Sarvam AI

| Sarvam product | What it does in the app |
| --- | --- |
| Saaras v4 (speech-to-text) | Shows a live transcript preview while recording, and hears a spoken question |
| Dictate | Cleans a saved telling into a short heading and a readable story, without the repeats and false starts of speech. Clips of 30 seconds or less use `POST /v2/dictate`. Longer recordings, up to 1 hour, use a Dictate job |
| Sarvam Translate | Adds an English version of the cleaned story, and updates it when the story is edited |
| Sarvam embeddings (`embeddinggemma-2`) | Stores a meaning vector for each passage of a saved page, then shortlists the closest passages for a question |
| Sarvam 105B | Reasons over those closest passages and finds which one answers a question |

Recordings can be saved in any of the 23 languages Saaras can hear: 22 Indian languages and English. Konkani (`kok-IN`) is the main language of the book.

## Project layout

```
backend/    FastAPI API, Postgres database with pgvector (Alembic migrations), all Sarvam calls
frontend/   React + Vite web app (mobile-first)
```

The browser talks only to this app. Every Sarvam call stays on the backend.

## Setup

### Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (runs everything)
- A Sarvam API key from [indus.sarvam.ai](https://indus.sarvam.ai/key-management)

### 1. Configure

```bash
cp .env.example .env
```

Open `.env` and set `SARVAM_API_KEY`. Replace `INVITE_CODE_PEPPER` with a secret of at least 32 characters. The app will not start without it.

### 2. Start the app

```bash
docker compose up --build
```

Open http://localhost:5173.

- The API runs at http://localhost:8000 (health check: http://localhost:8000/api/health).
- Database migrations run automatically on start.
- Postgres keeps the book, including each saved recording's original audio, in the Docker volume `postgres_data`.
- On start, the backend copies any leftover local audio files into the database, then fills in any missing Sarvam passage embeddings for saved pages in the background.
- Code changes reload automatically in both the frontend and the backend.

If you change `.env`, restart with `docker compose down` and then `docker compose up`.

### Running the tests

```bash
docker compose run --rm backend pytest
docker compose run --rm frontend npm test
```

Sarvam is faked in the tests, so they need no API key and use no credits.

## Using the app

1. Choose the language you want to use, then press **Continue**.
2. On **How to get started**, create a family book or join with a 6-character invite code. The person who creates the book is an editor. Someone who joins starts as a listener, and an editor can promote them. If this browser already belonged to that family, joining again keeps the same person and role, and uses the name you type.
3. If this computer already has an older book, run `docker compose exec backend python -m app.claim_family` and join with the code it prints. That code lasts one hour.
4. Press **Record a new page**.
5. Enter the teller's name, the language spoken, and whether the page is a ritual, culture, recipe, or story. Tick **The teller has agreed to be recorded**.
6. Record with the microphone, or upload an audio file (WAV, MP3, M4A, MP4, AAC, OGG, OPUS, WebM, FLAC or AMR, up to 25 MB and 2 hours).
7. While recording you can **Stop** or **Cancel**. After stopping you can play the clip, **Record again**, or **Discard**. A live transcript preview appears while the person speaks. Those words are only a guide.
8. Press **Save this page**. The original recording is stored in the database. The cleaned heading, story, and English translation appear when they are ready. The saved page is cleaned from the stored recording.
9. Open the family book, choose Rituals, Culture, Recipes, or Stories, and turn the pages. Each page plays the elder's original audio. A long telling continues on the next page.
10. On a saved page you can **Show English**. An editor can also **Change this page**, **Reprocess audio**, or **Remove this page**.

Each family sees only its own book. The header shows **How it works** and **Settings**. The family name stays in **Settings**. Editors can share a new invite code, promote a listener, or remove a member. **Leave** signs this browser out. Joining again from the same browser keeps that person and their role.

Dictate cleans tellings of up to 1 hour. A longer recording is still saved, and the page keeps a transcript of the spoken words.

If transcription fails, the audio is kept and you can press **Retry transcript**.

## Asking the family book

1. Open the chat button on the right. The popup says **Ask any question you want**. The chat header says **Ask any question to get a quick answer about anything you want to know.**
2. Type a question, or press **Speak a question**. Spoken questions must be 30 seconds or shorter.
3. Each saved transcript is split into its paragraphs, and only a very long paragraph is divided further. Each passage gets its own Sarvam embedding. The book shortlists the passages closest to the question, then Sarvam 105B chooses the passage that answers it. Sarvam 105B then writes a short answer using only that passage. The chat shows this answer and plays the elder's original audio. Open **Show reference** to read the elder's exact words or the English version. **Open in book** goes to that page and highlights the passage the answer came from.
4. If no saved recording answers the question, the app says **Not told yet**. The question is kept on **Questions**.
5. Press **Record the answer** to add the elder's telling. When that page is saved, the waiting question is cleared.

The app never writes a new tradition as the answer. If the book does not have the telling, it waits for the elder.

On a phone, open the app over HTTPS if you want to use the microphone. Browsers block microphone access on plain HTTP except on `localhost`.

## License

See [LICENSE](LICENSE).
