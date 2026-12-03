# 🎥 AI Video Assistant

Turn any YouTube video, meeting recording, or local audio/video file into a **searchable, chat-ready knowledge base** — automatically transcribed, summarized, and broken down into action items, key decisions, and open questions.

Give it a link or a file. Get back a title, a summary, action items, key decisions, open questions, and a grounded Q&A chat interface powered by Retrieval-Augmented Generation (RAG).

---

## ✨ Features

- **Two input sources** — paste a YouTube URL or upload a local audio/video file.
- **Automatic audio pipeline** — downloads/converts the source via `yt-dlp` / `pydub` + FFmpeg, normalizes it to mono 16kHz WAV, and splits long recordings into 10-minute chunks.
- **Multilingual speech-to-text**
  - **English** — transcribed locally offline with **OpenAI Whisper** (`small` by default, zero API cost).
  - **Hinglish** — sliced into 25-second pieces and routed to the **Sarvam AI** `/speech-to-text-translate` API (`saaras:v2.5`), producing English transcripts from code-mixed Hindi-English speech.
- **LLM-powered analysis** (via **LangChain** + **Google Gemini** `gemini-3.5-flash-lite`)
  - Auto-generated meeting/video title
  - Map-reduce summarization for long transcripts
  - Structured extraction of **action items** (task, owner, deadline), **key decisions**, and **open questions**
  - Built-in rate-limit throttling and exponential backoff retries
- **Chat with your transcript (RAG)** — embeds transcript chunks locally on CPU with HuggingFace `all-MiniLM-L6-v2` and indexes them in **ChromaDB**, answering follow-up questions strictly from transcript context.
- **Multiple ways to run**
  - **CLI** (`main.py`) for quick terminal runs
  - **Streamlit UI** (`app_streamlit.py`) with dark theme, live progress logs, transcript search, and `.md`/`.txt` downloads
  - **Flask REST API + React 18 / Vite SPA** (`app.py` + `frontend/`) with async background jobs and status polling
  - **Docker Compose** (`docker-compose.yml`) bundling Nginx, Gunicorn, and FFmpeg

---

## 🏗️ Architecture

```
                ┌──────────────────┐
 YouTube URL /  │ audio_processor  │  → yt-dlp / pydub + FFmpeg → 10-min 16kHz WAV chunks
 local file ───►│    (utils/)      │
                └────────┬─────────┘
                         ▼
                ┌──────────────────┐
                │   transcriber    │  Whisper (English, local) or Sarvam AI (Hinglish, 25s slices)
                │    (core/)       │
                └────────┬─────────┘
                         │
         ┌───────────────┼─────────────────┐
         ▼               ▼                 ▼
  ┌─────────────┐ ┌─────────────┐  ┌──────────────┐
  │ summarizer  │ │  extractor  │  │ vector_store │  ChromaDB + all-MiniLM-L6-v2
  │(title +     │ │(action items│  │ + rag_engine │  (500-char chunks, top-k=4)
  │ map-reduce) │ │ decisions,  │  └──────┬───────┘
  └──────┬──────┘ │ questions)  │         │
         │        └──────┬──────┘         │
         └───────────────┼────────────────┘
                         ▼
              ┌────────────────────┐
              │   llm_utils.py     │  Google Gemini (gemini-3.5-flash-lite)
              │ (get_llm + retries)│  Lock + request delay + exponential backoff
              └────────────────────┘
```

Every interface (CLI, Streamlit, Flask API) wraps the **same core pipeline** (`utils/audio_processor.py` → `core/transcriber.py` → `core/summarizer.py` / `core/extractor.py` → `core/rag_engine.py`).

---

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| Audio/video acquisition | `yt-dlp`, `pydub`, `ffmpeg-python`, FFmpeg |
| Speech-to-text | `openai-whisper` (local, English), Sarvam AI API (Hinglish) |
| LLM orchestration | `LangChain`, `langchain-google-genai` (Gemini `gemini-3.5-flash-lite`) |
| RAG / vector search | `ChromaDB`, `sentence-transformers` (`all-MiniLM-L6-v2`), `langchain-huggingface` |
| Backend API | `Flask`, `Flask-CORS`, `Gunicorn` (Docker) |
| Frontend SPA | `React 18`, `Vite 5`, `Nginx` (Docker) |
| Interactive UI (alt.) | `Streamlit` |
| Export | Markdown / TXT download in Streamlit (`reportlab`, `fpdf2` in dependencies) |

---

## 📁 Project Structure

```
AI-Video-Assistant/
├── .streamlit/
│   └── config.toml            # Dark theme settings for Streamlit
├── core/
│   ├── llm_utils.py           # Centralized Gemini client + rate-limit lock & retries
│   ├── transcriber.py         # Whisper (English) / Sarvam AI (Hinglish) transcription
│   ├── summarizer.py          # Title + map-reduce summary generation
│   ├── extractor.py           # Action items, key decisions, and open questions
│   ├── vector_store.py        # ChromaDB + HuggingFace all-MiniLM-L6-v2 embeddings
│   └── rag_engine.py          # LCEL RAG chain for transcript Q&A
├── utils/
│   └── audio_processor.py     # YouTube download, WAV normalization, and 10-min chunking
├── frontend/                  # React + Vite single-page app
│   ├── Dockerfile             # Multi-stage Node build + Nginx reverse proxy
│   ├── nginx.conf
│   └── src/
│       ├── App.jsx
│       ├── api.js
│       └── components/        # SourceForm, Dashboard, ChatPanel, Waveform
├── app.py                     # Flask REST API (async job threads + polling)
├── app_streamlit.py           # Streamlit web UI
├── main.py                    # CLI entry point
├── Dockerfile.backend         # CPU-only PyTorch + FFmpeg + Gunicorn image
├── docker-compose.yml         # Local multi-container setup (Nginx + Flask)
├── docker-compose.prod.yml    # Production compose using prebuilt GHCR images
└── requirement.txt            # Python dependencies
```

---

## 🚀 Getting Started

### Prerequisites

- **Python** ≥ 3.10 (3.12 recommended)
- **Node.js** ≥ 18 *(only needed for local React frontend development)*
- **[FFmpeg](https://ffmpeg.org/download.html)** installed and available on `PATH` *(or `static-ffmpeg` for local Python)*
- A **[Google AI Studio](https://aistudio.google.com/apikey)** Gemini API key *(required)*
- A **[Sarvam AI](https://www.sarvam.ai)** API key *(optional — only needed for Hinglish transcription)*

### 1. Clone and install

```bash
git clone https://github.com/SatyamPal99/AI-Video-Assistant.git
cd AI-Video-Assistant
pip install -r requirement.txt
```

### 2. Configure environment variables

Create a `.env` file in the project root:

```env
GOOGLE_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-3.5-flash-lite       # optional, defaults to "gemini-3.5-flash-lite"
WHISPER_MODEL=small                      # optional: tiny, base, small, medium, large
SARVAM_API_KEY=your_sarvam_api_key       # optional, only for Hinglish
SARVAM_STT_MODEL=saaras:v2.5             # optional
LLM_REQUEST_DELAY_SECONDS=3              # optional, delay between LLM calls
LLM_MAX_RETRIES=4                        # optional, retries on 429/5xx errors
```

### 3. Run it — pick an interface

**Streamlit UI (recommended for local use)**
```bash
streamlit run app_streamlit.py
```
Opens at `http://localhost:8501`.
*(If YouTube downloads fail with HTTP 403, upgrade `yt-dlp`: `pip install -U yt-dlp`.)*

**Flask API + React frontend**
```bash
# Terminal 1 — backend (http://localhost:5000)
python app.py

# Terminal 2 — frontend (http://localhost:5173)
cd frontend
npm install
npm run dev
```

**Docker Compose (Flask + React + FFmpeg)**
```bash
docker compose up --build
```
Opens the app at `http://localhost` (Nginx serves the React build and proxies `/api/*` to the backend).

**CLI**
```bash
python main.py
# Enter a YouTube URL or local file path when prompted
```

---

## 🔌 API Reference (Flask Backend)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/upload` | Uploads a local audio/video file (`multipart/form-data`) and returns a server-side `path`. |
| `POST` | `/api/process` | Starts an async pipeline job for `source` (URL or path) and `language` (`english`/`hinglish`). Returns `job_id`. |
| `GET` | `/api/status/<job_id>` | Polls job `status` (`queued`, `processing`, `done`, `error`) and `stage`; includes `result` when `done`. |
| `POST` | `/api/chat` | Asks a `question` against a completed `job_id`'s transcript via the RAG chain. |

---

## 🗺️ Roadmap

- [ ] Persist jobs and sessions to a database (currently in-memory, single-process)
- [ ] Export summaries and action items to PDF (`reportlab` / `fpdf2` already installed)
- [ ] Support additional languages beyond English and Hinglish
- [ ] Speaker diarization

---

## 📄 License

No license specified yet — add one (e.g. `MIT`) if you plan to accept external contributions.
