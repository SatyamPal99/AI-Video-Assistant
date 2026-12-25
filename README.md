# AI Video Assistant

Turn any meeting recording, video, or audio file into a **searchable, chat-ready knowledge base** — automatically transcribed, summarized, and broken down into **action items**, **key decisions**, and **open questions**, with a **RAG-powered Q&A chat** strictly grounded in the transcript.

> **Live Demo (Render Single-Service Docker Deploy):** [https://ai-video-assistant-mqf9.onrender.com/](https://ai-video-assistant-mqf9.onrender.com/)  
> **API Docs (Swagger UI):** [https://ai-video-assistant-mqf9.onrender.com/docs](https://ai-video-assistant-mqf9.onrender.com/docs)  
> **Health Check:** [https://ai-video-assistant-mqf9.onrender.com/health](https://ai-video-assistant-mqf9.onrender.com/health)  
> *Note: Hosted on Render's Free tier — the first request after inactivity may take ~50s to wake up. On Render, use the **Local file** tab (see [Live Deployment Status](#-live-deployment-status-render-free-tier) below).*

---

## ✨ Features

- **Flexible Input** — Upload a local audio/video file (`.m4a`, `.mp3`, `.wav`, `.mp4`, `.webm`, etc.) or paste a YouTube URL *(local runs only; see caveats below)*.
- **Automated Audio Pipeline** — Converts media via `pydub` + FFmpeg to mono 16 kHz WAV and splits long recordings into 10-minute chunks (`utils/audio_processor.py`).
- **Adaptive Multilingual Speech-to-Text (`core/transcriber.py`)**
  - **Sarvam AI (`saaras:v2.5`)** — Slices audio into 25-second pieces and transcribes/translates **both English and Hinglish** into English with near-zero server RAM usage.
  - **OpenAI Whisper (local)** — Runs offline at zero API cost for English when `SARVAM_API_KEY` is not set (or when `STT_PROVIDER=whisper`).
- **LLM Analysis (`core/llm_utils.py`, `core/summarizer.py`, `core/extractor.py`)** — Powered by **LangChain (LCEL)** + **Google Gemini (`gemini-3.5-flash-lite`)** with built-in request throttling and exponential backoff retries:
  - Short meeting/video title (max 8 words)
  - Map-reduce summary for long transcripts (3,000-char chunks, 200 overlap)
  - Extraction of **Action Items** (task, owner, deadline), **Key Decisions**, and **Open Questions**
- **Grounded Transcript Chat / RAG (`core/vector_store.py`, `core/rag_engine.py`)**
  - Embeds 500-char chunks (50 overlap) into **ChromaDB** using **per-session isolated collections** (preventing context mixing or dimension collisions across sessions).
  - Auto-selects **Gemini `models/gemini-embedding-001`** when `GOOGLE_API_KEY` is configured (low RAM) or local **`all-MiniLM-L6-v2`** (`EMBEDDING_PROVIDER=huggingface`).
  - Retrieves top `k=4` chunks and answers strictly from transcript context.
- **Multiple Ways to Run** — Single-service Docker (React + FastAPI on one origin), multi-container Docker Compose (Nginx + Uvicorn), Streamlit dashboard (with live progress logs and `.md`/`.txt` downloads), and CLI.

---

## 🏗️ Architecture & Pipeline

### Live Deployed Pipeline (Render Free — Single Docker Container)

Both the React/Vite SPA and the FastAPI/Uvicorn API run in **one container** built via the multi-stage [Dockerfile.backend](Dockerfile.backend) (`node:20-slim` → `python:3.12-slim`):

```mermaid
flowchart TD
    User["Browser (User)"] -->|"HTTPS (same origin)"| API["FastAPI + Uvicorn (PORT)\nServes frontend/dist at /, /api/*, /docs"]
    API -->|"POST /api/upload"| Upload["Local File Saved to uploads/"]
    API -->|"POST /api/process\n(background thread)"| AP["utils/audio_processor.py\nFFmpeg / pydub → 16 kHz mono WAV → 10-min chunks"]
    AP --> STT["core/transcriber.py (STT_PROVIDER=auto)\nSarvam AI API (saaras:v2.5, 25s slices)\nHandles both English & Hinglish"]
    STT --> Transcript["Full English Transcript"]

    Transcript --> Sum["core/summarizer.py\nTitle + Map-Reduce Summary\n(Gemini gemini-3.5-flash-lite)"]
    Transcript --> Ext["core/extractor.py\nAction Items / Decisions / Questions\n(Gemini gemini-3.5-flash-lite)"]
    Transcript --> VS["core/vector_store.py (EMBEDDING_PROVIDER=auto)\nGemini models/gemini-embedding-001\n→ ChromaDB (isolated collection per job)"]

    VS --> RAG["core/rag_engine.py\nTop-k=4 Similarity Retrieval + Gemini\nPOST /api/chat"]
    Sum --> UI["React Dashboard & Chat UI\nPolls GET /api/status/{job_id}"]
    Ext --> UI
    RAG --> UI
```

### Local Mode Differences (Without Cloud API Keys)

| Stage | Live on Render (`SARVAM_API_KEY` + `GOOGLE_API_KEY` set) | Local (`D:\AI video Assistent`, no `SARVAM_API_KEY`) |
|---|---|---|
| **Input** | Local file upload (`/api/upload`) | Local file upload **or** YouTube URL (`yt-dlp`) |
| **English STT** | **Sarvam AI** (`saaras:v2.5`) | Local **OpenAI Whisper** (`WHISPER_MODEL`) |
| **Hinglish STT** | **Sarvam AI** (`saaras:v2.5`) | **Sarvam AI** (requires `SARVAM_API_KEY`) |
| **Embeddings** | **Gemini `models/gemini-embedding-001`** | **Gemini** (if key set) or local **`all-MiniLM-L6-v2`** |
| **LLM** | **Gemini `gemini-3.5-flash-lite`** | **Gemini `gemini-3.5-flash-lite`** |

*Note: Override routing anytime with `STT_PROVIDER=sarvam|whisper` and `EMBEDDING_PROVIDER=gemini|huggingface`.*

---

## 🌐 Live Deployment Status (Render Free Tier)

### ✅ What Is Working Live
- Single-origin React + Vite UI and FastAPI backend at [https://ai-video-assistant-mqf9.onrender.com/](https://ai-video-assistant-mqf9.onrender.com/) (plus interactive Swagger docs at [`/docs`](https://ai-video-assistant-mqf9.onrender.com/docs); zero CORS issues, no separate frontend host needed).
- Health check endpoint [`GET /health`](https://ai-video-assistant-mqf9.onrender.com/health) returning `200 {"status": "ok"}`.
- **Local file upload** (`POST /api/upload`), WAV conversion, and 10-minute chunking via FFmpeg.
- **English and Hinglish transcription** via **Sarvam AI** (`saaras:v2.5`) inside the 512 MB RAM budget.
- **Title, Map-Reduce Summary, Action Items, Key Decisions, and Open Questions** via **Google Gemini** (`gemini-3.5-flash-lite`).
- **RAG Q&A Chat** (`POST /api/chat`) via **Gemini `models/gemini-embedding-001`** + **ChromaDB** (isolated collection per recording).

*Verified end-to-end on Render using `test_audio.m4a` (English) through upload, Sarvam STT, Gemini analysis, and grounded RAG chat.*

### ⚠️ What Is Not Working (or Limited) on Render Free — and What to Do

| Issue | Why It Happens on Render Free | What To Do Instead |
|---|---|---|
| **YouTube URL downloads fail (`HTTP 429` / `403`, *"Failed to extract any player response"*)** | 1) YouTube heavily rate-limits/blocks unauthenticated `yt-dlp` requests from shared cloud/datacenter IPs like Render.<br/>2) Stage 2 (`python:3.12-slim`) of `Dockerfile.backend` has no JS runtime (`deno` / `nodejs`) required by newer `yt-dlp` versions to solve YouTube JS challenges (`node:20-slim` is only in Stage 1 for building React).<br/>3) `utils/audio_processor.py` requests hardcoded `"format": "140"`, which fails if that format isn't exposed. | - **Quick fix (works now):** Download the audio/video and use the **Local file** tab on Render.<br/>- **For YouTube URLs directly:** Run the app **locally** (Docker Compose / Streamlit / CLI) from a residential IP.<br/>- **To harden cloud YouTube support:** Install `deno` in Stage 2 of `Dockerfile.backend`, switch `yt-dlp` to `"bestaudio/best"` with `os.path.splitext(...)`, and configure YouTube cookies or a proxy if Render's IP remains rate-limited. |
| **Local OpenAI Whisper crashes (`OOM > 512 MB`)** | Render Free provides **512 MB RAM** and **0.1 vCPU**. Loading PyTorch + Whisper (`base` = `139 MB` weights) alongside FastAPI, Uvicorn, LangChain, and ChromaDB exceeds 512 MB and restarts the container. | - **Already handled automatically:** `STT_PROVIDER=auto` routes both English and Hinglish to **Sarvam AI** whenever `SARVAM_API_KEY` is set.<br/>- **If you want local Whisper in the cloud:** Upgrade to at least **2 GB RAM** (e.g., Render Standard `$25/mo` or AWS EC2 `t3.small`/`t3.medium`) and set `STT_PROVIDER=whisper`. |
| **Local `all-MiniLM-L6-v2` embeddings risk OOM** | Loading `sentence-transformers` + PyTorch on top of ChromaDB pushes memory near/over 512 MB. | - **Already handled automatically:** `EMBEDDING_PROVIDER=auto` uses **Gemini `models/gemini-embedding-001`** when `GOOGLE_API_KEY` is set.<br/>- For offline local embeddings, set `EMBEDDING_PROVIDER=huggingface`. |
| **~50s cold starts & lost jobs on restart** | Render Free sleeps after inactivity and the app stores active jobs in an in-memory `jobs` dict (`--workers 1`). | - Wait ~50s on the first page load after idle sleep.<br/>- For always-on production, move to a paid Render instance or AWS EC2 (`docker-compose.yml`), and replace the in-memory `jobs` dict with Redis + persistent storage. |
| **No auto-deploy on Render (Public Git)** | The Render service pulls `SatyamPal99/AI-Video-Assistant` via Public Git Repository rather than OAuth. | - After pushing to `main`, click **Manual Deploy → Deploy latest commit** on Render (or connect GitHub OAuth in Render to enable auto-deploys). |

---

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| Audio / Video Processing | `yt-dlp`, `pydub`, `ffmpeg-python`, FFmpeg |
| Speech-to-Text | **Sarvam AI** (`saaras:v2.5`, cloud), **OpenAI Whisper** (local fallback) |
| LLM & Orchestration | **LangChain (LCEL)**, `langchain-google-genai` (**Gemini `gemini-3.5-flash-lite`**) |
| RAG & Vector Store | **ChromaDB**, **Gemini `models/gemini-embedding-001`** (default) / `all-MiniLM-L6-v2` |
| Backend API | **FastAPI**, **Uvicorn** (`--workers 1 --timeout-keep-alive 120`), `python-multipart` |
| Frontend SPA | **React 18**, **Vite 5**, **Nginx** (multi-container Docker) |
| Alternate UI | **Streamlit** (dark theme, live stdout progress bar, `.md`/`.txt` export) |
| Deployment | **Docker** (multi-stage single-service `Dockerfile.backend` + `docker-compose.yml`), **Render** |

---

## 📁 Project Structure

```text
AI-Video-Assistant/
├── .streamlit/
│   └── config.toml            # Dark theme config for Streamlit
├── core/
│   ├── llm_utils.py           # Centralized Gemini client, throttling lock & retries
│   ├── transcriber.py         # Sarvam AI (auto/Hinglish) & lazy-loaded local Whisper
│   ├── summarizer.py          # Title + map-reduce summary generation
│   ├── extractor.py           # Action items, key decisions, and open questions
│   ├── vector_store.py        # ChromaDB (per-session collection) + Gemini/HF embeddings
│   └── rag_engine.py          # LCEL RAG chain for transcript Q&A
├── utils/
│   └── audio_processor.py     # YouTube download, 16 kHz mono WAV conversion & chunking
├── frontend/                  # React 18 + Vite 5 single-page app
│   ├── Dockerfile             # Multi-stage Node build + Nginx reverse proxy
│   ├── nginx.conf             # Same-origin /api/ proxy (client_max_body_size 500M)
│   └── src/
│       ├── App.jsx            # State machine + 1.5s status polling
│       ├── api.js             # API client (supports VITE_API_URL or same-origin /api)
│       └── components/        # SourceForm, Dashboard, ChatPanel, Waveform
├── app.py                     # FastAPI REST API + /health + /docs + SPA serving
├── app_streamlit.py           # Streamlit UI
├── main.py                    # CLI entry point
├── Dockerfile.backend         # Multi-stage single-service build (Node + Python/FFmpeg)
├── docker-compose.yml         # Local multi-container setup (Nginx + FastAPI)
├── docker-compose.prod.yml    # Server compose template for prebuilt GHCR images
├── requirement.txt            # Clean minimum-bounded Python dependencies
└── test.py                    # Manual pipeline smoke script
```

---

## ⚙️ Environment Variables

Create a `.env` file in the project root (or add these in Render → Environment):

```env
# Required
GOOGLE_API_KEY=your_google_api_key

# Optional — Speech-to-Text
SARVAM_API_KEY=your_sarvam_api_key        # Recommended for cloud; required for Hinglish
SARVAM_STT_MODEL=saaras:v2.5              # Default
STT_PROVIDER=auto                         # auto | sarvam | whisper
WHISPER_MODEL=small                       # Used only when Whisper runs locally

# Optional — LLM & Embeddings
GEMINI_MODEL=gemini-3.5-flash-lite        # Default
EMBEDDING_PROVIDER=auto                   # auto | gemini | huggingface
GEMINI_EMBEDDING_MODEL=models/gemini-embedding-001
LLM_REQUEST_DELAY_SECONDS=3               # Delay between LLM calls (free-tier throttling)
LLM_MAX_RETRIES=4                         # Retries on 429/5xx errors

# Optional — Server / CORS
PORT=5000                                 # Render injects PORT automatically (e.g. 10000)
CORS_ORIGIN=                              # Comma-separated origins (needed only if split across domains)
```

---

## 🚀 Getting Started (Run Locally)

### Prerequisites
- **Python** ≥ 3.10 (3.12 recommended) or **Docker Desktop**
- **Node.js** ≥ 18 *(only for local React dev outside Docker)*
- **FFmpeg** on `PATH` *(already included inside the Docker image)*
- A **[Google AI Studio](https://aistudio.google.com/apikey)** API key (`GOOGLE_API_KEY`)
- A **[Sarvam AI](https://www.sarvam.ai)** API key (`SARVAM_API_KEY`, optional locally — required for Hinglish)

### Option 1: Docker Compose *(Recommended)*
```bash
git clone https://github.com/SatyamPal99/AI-Video-Assistant.git
cd AI-Video-Assistant
docker compose up --build
```
Open **[http://localhost](http://localhost)** (Nginx serves the React UI and proxies `/api/*` to the FastAPI backend on port `5000`).

### Option 2: Single-Container Docker Build *(Matches Render)*
```bash
docker build -f Dockerfile.backend -t ai-video-assistant .
docker run --rm -p 5000:5000 --env-file .env ai-video-assistant
```
Open **[http://localhost:5000](http://localhost:5000)**.

### Option 3: Streamlit UI
```bash
pip install -r requirement.txt
streamlit run app_streamlit.py
```
Opens at **[http://localhost:8501](http://localhost:8501)**. *(If YouTube downloads hit HTTP 403 locally, run `pip install -U yt-dlp`.)*

### Option 4: FastAPI + React Dev Servers
```bash
# Terminal 1 — backend (http://localhost:5000, docs at /docs)
pip install -r requirement.txt
uvicorn app:app --host 0.0.0.0 --port 5000

# Terminal 2 — frontend (http://localhost:5173)
cd frontend
npm install
npm run dev
```

### Option 5: CLI
```bash
python main.py
```

---

## 🔌 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check endpoint; returns `200 {"status": "ok"}`. |
| `GET` | `/docs` | Interactive FastAPI Swagger UI (plus `/redoc` and `/openapi.json`). |
| `POST` | `/api/upload` | Uploads a local audio/video file (`multipart/form-data`) and returns `{"path": "..."}`. |
| `POST` | `/api/process` | Starts an async pipeline job for `source` (file path or URL) and `language` (`english`/`hinglish`). Returns `{"job_id", "status": "queued"}`. |
| `GET` | `/api/status/{job_id}` | Polls job `status` (`queued` / `processing` / `done` / `error`) and live `stage`; returns `result` when `done`. |
| `POST` | `/api/chat` | Asks a `question` against a completed `job_id`'s isolated RAG chain. |

---

## 🗺️ Roadmap

- [ ] Install `deno` in `Dockerfile.backend` and switch `yt-dlp` to `"bestaudio/best"` with optional cookies/proxy support
- [ ] Persist jobs and sessions in a database / Redis instead of an in-memory `dict`
- [ ] Clean up temporary uploaded files and audio chunks after processing
- [ ] Add map-reduce chunking to `core/extractor.py` for multi-hour recordings
- [ ] Wire up PDF export (`reportlab` / `fpdf2` already in `requirement.txt`) and React feature parity with Streamlit
- [ ] Add speaker diarization and support for additional languages

---

## 📄 License

No license specified yet — add one (e.g. `MIT`) if you plan to accept external contributions.
