"""
FastAPI backend for the AI Video Assistant.

Wraps the existing pipeline (utils.audio_processor, core.transcriber,
core.summarizer, core.extractor, core.rag_engine) behind a REST API that
also serves the built React/Vite SPA from frontend/dist on one origin.

Processing runs in a background thread per request so the client can poll
/api/status/{job_id} and show live progress instead of blocking on one
long HTTP call. Jobs are stored in an in-memory dict (requiring --workers 1).
If you ever need multiple worker processes or persistence across restarts,
swap `jobs` for Redis or a database.
"""

import os
import re
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from utils.audio_processor import process_input
from core.transcriber import transcribe_all
from core.summarizer import summarize, generate_title
from core.extractor import extract_action_items, extract_key_decisions, extract_questions
from core.rag_engine import build_rag_chain, ask_question

load_dotenv()

app = FastAPI(title="AI Video Assistant API")

# Open CORS by default (fine for local dev / single-origin Render deploy).
# If split across origins, set CORS_ORIGIN to your frontend URL (or a
# comma-separated list); Vercel preview URLs for aivideoassistant are also allowed.
_cors_raw = os.environ.get("CORS_ORIGIN", "")
_cors_origins = [o.strip() for o in _cors_raw.split(",") if o.strip()]
_has_vercel = any(o.endswith(".vercel.app") for o in _cors_origins)
_cors_regex = r"^https://aivideoassistant(?:-[a-z0-9-]+)?\.vercel\.app$" if _has_vercel else None

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins if _cors_origins else ["*"],
    allow_origin_regex=_cors_regex,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# job_id -> {status, stage, result, rag_chain, error, ...}
jobs: dict[str, dict] = {}

# Seconds to wait between consecutive LLM calls in the pipeline below
# to avoid bursting past free/trial API tier rate limits.
LLM_CALL_DELAY_SECONDS = 3


class ProcessRequest(BaseModel):
    source: str = ""
    language: str = "english"


class ChatRequest(BaseModel):
    job_id: Optional[str] = None
    question: str = ""


def run_pipeline_job(job_id: str, source: str, language: str) -> None:
    """Runs the full pipeline, updating jobs[job_id]['stage'] as it goes
    so the frontend can show real progress instead of a generic spinner."""
    job = jobs[job_id]
    try:
        job["status"] = "processing"

        job["stage"] = "Reading source"
        chunks = process_input(source)

        job["stage"] = "Transcribing audio"
        transcript = transcribe_all(chunks, language)

        job["stage"] = "Naming the session"
        title = generate_title(transcript)
        time.sleep(LLM_CALL_DELAY_SECONDS)

        job["stage"] = "Summarizing"
        summary = summarize(transcript)
        time.sleep(LLM_CALL_DELAY_SECONDS)

        job["stage"] = "Pulling out action items"
        action_items = extract_action_items(transcript)
        time.sleep(LLM_CALL_DELAY_SECONDS)

        job["stage"] = "Pulling out key decisions"
        decisions = extract_key_decisions(transcript)
        time.sleep(LLM_CALL_DELAY_SECONDS)

        job["stage"] = "Pulling out open questions"
        questions = extract_questions(transcript)
        time.sleep(LLM_CALL_DELAY_SECONDS)

        job["stage"] = "Indexing transcript for chat"
        rag_chain = build_rag_chain(transcript)

        job["result"] = {
            "title": title,
            "transcript": transcript,
            "summary": summary,
            "action_items": action_items,
            "key_decisions": decisions,
            "open_questions": questions,
        }
        # rag_chain is not JSON-serializable, so it's kept server-side only
        # and referenced later by job_id in /api/chat.
        job["rag_chain"] = rag_chain
        job["status"] = "done"
        job["stage"] = "Ready"
    except Exception as exc:  # surface pipeline failures to the UI instead of a dead poll
        job["status"] = "error"
        job["error"] = str(exc)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/process")
def start_process(body: ProcessRequest):
    source = (body.source or "").strip()
    language = (body.language or "english").strip().lower()

    if not source:
        return JSONResponse(status_code=400, content={"error": "source is required"})

    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        "id": job_id,
        "status": "queued",
        "stage": "Queued",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "language": language,
    }

    thread = threading.Thread(
        target=run_pipeline_job, args=(job_id, source, language), daemon=True
    )
    thread.start()

    return {"job_id": job_id, "status": "queued"}


@app.get("/api/status/{job_id}")
def get_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "job not found"})

    payload = {"job_id": job_id, "status": job["status"], "stage": job.get("stage")}
    if job["status"] == "done":
        payload["result"] = job["result"]
    if job["status"] == "error":
        payload["error"] = job.get("error")
    return payload


@app.post("/api/chat")
def chat(body: ChatRequest):
    question = (body.question or "").strip()
    job = jobs.get(body.job_id) if body.job_id else None

    if not job or job.get("status") != "done":
        return JSONResponse(status_code=400, content={"error": "This session isn't ready yet."})
    if not question:
        return JSONResponse(status_code=400, content={"error": "question is required"})

    answer = ask_question(job["rag_chain"], question)
    return {"answer": answer}


@app.post("/api/upload")
def upload_file(file: Optional[UploadFile] = File(default=None)):
    """Accepts a local audio/video file upload and returns a filesystem path
    that can then be passed as `source` to /api/process."""
    if file is None:
        return JSONResponse(status_code=400, content={"error": "no file provided"})
    if not file.filename:
        return JSONResponse(status_code=400, content={"error": "empty filename"})

    clean_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(file.filename))
    safe_name = f"{uuid.uuid4().hex}_{clean_name}"
    path = os.path.join(UPLOAD_DIR, safe_name)

    with open(path, "wb") as out:
        shutil.copyfileobj(file.file, out)

    return {"path": path}


# ── Serve the built React SPA (single-host Render deploy) ────────────────
FRONTEND_DIST = os.path.realpath(os.path.join(os.path.dirname(__file__), "frontend", "dist"))


@app.get("/")
@app.get("/{full_path:path}")
def serve_frontend(full_path: str = ""):
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"error": "Not found"})

    if full_path:
        candidate = os.path.realpath(os.path.join(FRONTEND_DIST, full_path))
        if os.path.commonpath([FRONTEND_DIST, candidate]) == FRONTEND_DIST and os.path.isfile(candidate):
            return FileResponse(candidate)

    index_path = os.path.join(FRONTEND_DIST, "index.html")
    if os.path.isfile(index_path):
        return FileResponse(index_path)

    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 5000))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
