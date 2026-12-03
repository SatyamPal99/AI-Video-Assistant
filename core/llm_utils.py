import os
import random
import threading
import time

from langchain_google_genai import ChatGoogleGenerativeAI


_llm_lock = threading.Lock()
_last_request_at = 0.0


def get_llm():
    """Return the configured Gemini chat model."""
    google_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not google_key:
        raise RuntimeError(
            "No Gemini API key configured. Set GOOGLE_API_KEY (or GEMINI_API_KEY) in .env."
        )

    return ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=google_key,
    )


def _retry_after_seconds(error: Exception) -> float | None:
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) if response else {}
    value = headers.get("Retry-After") or headers.get("retry-after")
    try:
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def _is_retryable(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    status_code = status_code or getattr(response, "status_code", None)
    text = str(error).lower()
    return (
        status_code == 429
        or status_code in {500, 502, 503, 504}
        or "rate limit" in text
        or "resource_exhausted" in text
        or "429" in text
    )


def invoke_llm(chain, value):
    """Invoke an LLM chain without bursting provider rate limits."""
    global _last_request_at

    delay = float(os.getenv("LLM_REQUEST_DELAY_SECONDS", "3"))
    retries = int(os.getenv("LLM_MAX_RETRIES", "4"))

    for attempt in range(retries + 1):
        with _llm_lock:
            wait = delay - (time.monotonic() - _last_request_at)
            if wait > 0:
                time.sleep(wait)
            try:
                result = chain.invoke(value)
                _last_request_at = time.monotonic()
                return result
            except Exception as error:
                _last_request_at = time.monotonic()
                if not _is_retryable(error) or attempt >= retries:
                    raise

        retry_after = _retry_after_seconds(error)
        backoff = retry_after if retry_after is not None else min(60.0, 2**attempt)
        time.sleep(backoff + random.uniform(0, 0.5))