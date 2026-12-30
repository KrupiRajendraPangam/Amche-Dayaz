# आमचें दायज (Aamche Dayaj, "Our Heritage")

A voice-first web app where elders share family rituals, culture, recipes and stories in their own language, and younger family members ask questions and hear the elder's **original recording** as the answer.

The family book only answers from saved family recordings. It never invents traditions. **Voice** is a separate tab: a short recording clones that person's voice, and the family can speak or type to talk with it.

## Built with Sarvam AI

| Sarvam product | What it does in the app |
| --- | --- |
| Saaras v4 (speech-to-text) | Shows a live transcript preview while recording, hears a spoken question, and hears a spoken Voice message |
| Dictate | Cleans a saved telling into a short heading and a readable story, without the repeats and false starts of speech. Clips of 30 seconds or less use `POST /v2/dictate`. Longer recordings, up to 1 hour, use a Dictate job |
| Sarvam Translate | Adds an English version of the cleaned story, and updates it when the story is edited |
| Sarvam embeddings (`embeddinggemma-2`) | Stores a meaning vector for each passage of a saved page, then shortlists the closest passages for a question |
| Sarvam 105B | Reasons over those closest passages and finds which one answers a question. It also writes the short Voice reply |
| Instant Voice Cloning | Makes a family voice from a short recording, then speaks each Voice reply in that voice |

Book recordings can be saved in any of the 23 languages Saaras can hear: 22 Indian languages and English. Konkani (`kok-IN`) is the main language of the book. Voice conversation works in 12 of those languages: Assamese, Bengali, English, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil, and Telugu.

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

### Deploy on Render

Local Docker stays the development setup. For a public HTTPS link, deploy one Render web service. That service builds the React app, serves it, and runs the API. The browser then calls `/api` and the live transcript socket on the same host. A separate Postgres database keeps the family book.

Render reads [`render.yaml`](render.yaml). The production image is the root [`Dockerfile`](Dockerfile). On start it runs database migrations, then listens on Render's `PORT`.

1. Commit these deploy files and push the branch you want live to GitHub. Render deploys what is on GitHub.
2. Open [dashboard.render.com](https://dashboard.render.com) and sign in.
3. Click **New**, then **Blueprint**.
4. Connect the GitHub repository `KrupiRajendraPangam/Amche-Dayaz` and choose the branch you pushed.
5. When Render asks for `SARVAM_API_KEY`, paste the key from [indus.sarvam.ai](https://indus.sarvam.ai/key-management). Leave it off the frontend and out of git.
6. Apply the Blueprint. Render creates:
   - Postgres `aamche-dayaz-db` in Singapore, PostgreSQL 16, with pgvector available
   - Web service `aamche-dayaz`, Docker, health check `/api/health`
   - `DATABASE_URL` from that database
   - `INVITE_CODE_PEPPER` as a generated secret
7. Wait until the web service deploy is live. Open the `onrender.com` URL and check `https://YOUR-SERVICE.onrender.com/api/health`. It should return `{"status":"ok"}`.
8. Open the same site on a phone. The microphone needs this HTTPS address.

The Blueprint uses the Free plans so you can try a deploy. A free web service sleeps after 15 minutes with no traffic, and the next visit can take about a minute to wake. A free Postgres database expires after 30 days and holds 1 GB. Saved recordings are stored in Postgres, so a lasting demo needs a paid web service that stays awake and a paid database. Change those plans in the Render Dashboard before judges open the link.

If the first migration cannot create the `vector` extension, open the database in Render, use its PSQL command, and run `CREATE EXTENSION vector;`. Then redeploy the web service.

### Running the tests

```bash
docker compose run --rm backend pytest
docker compose run --rm frontend npm test
```

Sarvam is faked in the tests, so they need no API key and use no credits.

## Using the app

1. Choose the language you want to use, then press **Continue**.
2. On **How to get started**, create a family book or join with a 6-character invite code. The person who creates the book is an editor. Someone who joins starts as a listener, and an editor can promote them. An invite code works for 7 days, and an editor can make a new one in **Settings**. If you already use the book on another device, choose **I already use this book on another device** instead.
3. If this computer already has an older book, run `docker compose exec backend python -m app.claim_family` and join with the code it prints. That code lasts one hour.
4. Press **Record a new page**.
5. Enter the teller's name, the language spoken, and whether the page is a ritual, culture, recipe, or story. Tick **The teller has agreed to be recorded**.
6. Record with the microphone, or upload an audio file (WAV, MP3, M4A, MP4, AAC, OGG, OPUS, WebM, FLAC or AMR, up to 25 MB and 2 hours).
7. While recording you can **Stop** or **Cancel**. After stopping you can play the clip, **Record again**, or **Discard**. A live transcript preview appears while the person speaks. Those words are only a guide.
8. Press **Save this page**. The original recording is stored in the database. The cleaned heading, story, and English translation appear when they are ready. The saved page is cleaned from the stored recording.
9. Open the family book, choose Rituals, Culture, Recipes, or Stories, and turn the pages. Each page plays the elder's original audio. A long telling continues on the next page.
10. On a saved page you can **Show English**. An editor can also **Change this page**, **Reprocess audio**, or **Remove this page**.

Each family sees only its own book. The header shows **How it works** and **Settings**. The family name stays in **Settings**. Editors can share a new invite code, promote a listener, or remove a member. Removing someone signs them out on every device. Joining again with the code makes them a new listener, and an editor can promote them.

To use the book as the same person on another device, press **Link another device** in **Settings** and type the code on the new device. The code works once, for 10 minutes. Do not share it, because anyone who uses it can open the book as you. When you have more than one device, **Settings** also shows **Sign out on this device** and **Sign out my other devices**, for example after losing a phone. A browser stays signed in until you sign out or an editor removes you.

Dictate cleans tellings of up to 1 hour. A longer recording is still saved, and the page keeps a transcript of the spoken words.

If transcription fails, the audio is kept and you can press **Retry transcript**.

## Asking the family book

1. Open the chat button on the right. The popup says **Ask any question you want**. The chat header says **Ask any question to get a quick answer about anything you want to know.**
2. Type a question, or press **Speak a question**. Spoken questions must be 30 seconds or shorter.
3. Each saved transcript is split into its paragraphs, and only a very long paragraph is divided further. Each passage gets its own Sarvam embedding. The book shortlists the passages closest to the question, then Sarvam 105B chooses the passage that answers it. Sarvam 105B then writes a short answer using only that passage. The chat shows this answer and plays the elder's original audio. Open **Show reference** to read the elder's exact words or the English version. **Open in book** goes to that page and highlights the passage the answer came from.
4. If no saved recording answers the question, the app says **Not told yet**. The question is kept on **Questions**.
5. Press **Record the answer** to add the elder's telling. When that page is saved, the waiting question is cleared.

The app never writes a new tradition as the answer. If the book does not have the telling, it waits for the elder.

## Talking with a voice

**Voice** is separate from the family book. Asking the book still plays the elder's original recording. Voice uses a recording only to clone that person's voice, then holds a short conversation.

1. Open **Voice**.
2. An editor presses **Add a voice**, enters the person's name, who they are to you (for example grandmother), and the language of this voice. Tick **I am a family member and we agree to use this recording and this voice**.
3. Choose **Upload a file**, or **Record up to 2 minutes now** and read the passage aloud. The clip must be at least 10 seconds and at most 2 minutes. WAV, MP3, M4A, WebM, or OGG.
4. Press **Create voice**, wait while it is prepared, then listen to the sample sentence. Press **Sounds good — start talking**.
5. Speak into the microphone, or press **Type** and write a message. A spoken message must be 30 seconds or shorter. The reply follows who they are to you, and the whole conversation stays in the language chosen for that voice, whatever language the app is set to.
6. The screen says **AI, in their voice**. The reply is a conversation in the cloned voice. It is not a page from the family book.

A listener can talk with a ready voice. Only an editor can add a voice, change who they are, or remove one.

On a phone, open the app over HTTPS if you want to use the microphone. Browsers block microphone access on plain HTTP except on `localhost`.

## License

See [LICENSE](LICENSE).
