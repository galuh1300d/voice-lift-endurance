"""Minimal Deepgram REST transport and scoring helpers.

No activity is performed without a live request. This module handles the
official STT/TTS REST endpoints, not the Voice Agent WebSocket protocol.
All provider errors become status-only errors so provider bodies cannot leak
operator or credential material into benchmark artifacts.
"""

from __future__ import annotations

import hashlib
import json
import os

def configured_key() -> str | None:
    """Read only the explicitly configured backend environment variable."""
    return os.environ.get("DEEPGRAM_API_KEY", "").strip() or None
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LISTEN_URL = "https://api.deepgram.com/v1/listen"
SPEAK_URL = "https://api.deepgram.com/v1/speak"
DEFAULT_TTS_MODEL = "aura-2-thalia-en"
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class ProviderError(RuntimeError):
    """Safe-to-display provider failure without credential/response leaks."""

    def __init__(self, message: str, status: int | None = None, request_id: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.provider_request_id = request_id



def request_headers(api_key: str, content_type: str, accept: str) -> dict[str, str]:
    if not api_key.strip():
        raise ValueError("Deepgram API key is required for a live request")
    return {
        "Authorization": f"Token {api_key}",
        "Content-Type": content_type,
        "Accept": accept,
        "User-Agent": "voice-lift-endurance/0.2",
    }


def _call(url: str, headers: dict[str, str], body: bytes, timeout: float = 45) -> tuple[Any, bytes]:
    request = Request(url, data=body, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=timeout) as response:
            content = response.read(MAX_RESPONSE_BYTES + 1)
            if len(content) > MAX_RESPONSE_BYTES:
                raise ProviderError("Deepgram response exceeded the artifact size limit")
            return response.headers, content
    except HTTPError as error:
        # Do not include the response body: it is not guaranteed safe to publish.
        raise ProviderError(
            f"Deepgram request failed with HTTP {error.code}; check credentials, quota, and model settings",
            status=error.code,
            request_id=error.headers.get("dg-request-id"),
        ) from None


def _provenance(headers: Any) -> dict[str, Any]:
    return {
        "provider": "deepgram",
        "request_id": headers.get("dg-request-id"),
        "content_type": headers.get("content-type"),
    }


def transcribe(path: str | Path, api_key: str, model: str = "nova-3") -> dict[str, Any]:
    """Transcribe actual audio bytes; a scripted reference is never sent here."""

    audio_path = Path(path).resolve()
    audio = audio_path.read_bytes()
    query = urlencode({"model": model, "language": "en-US", "smart_format": "true"})
    started = time.perf_counter()
    headers, body = _call(
        f"{LISTEN_URL}?{query}",
        request_headers(api_key, "audio/mpeg", "application/json"),
        audio,
    )
    try:
        parsed = json.loads(body)
        result = parsed["results"]["channels"][0]["alternatives"][0]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
        raise ProviderError("Deepgram returned an unexpected STT response shape") from error
    if not isinstance(result.get("transcript"), str):
        raise ProviderError("Deepgram STT response has no transcript")
    confidence = result.get("confidence")
    if not isinstance(confidence, (int, float)):
        confidence = None
    return {
        "audio_file": audio_path.name,
        "audio_sha256": hashlib.sha256(audio).hexdigest(),
        "requested_model": model,
        "language": "en-US",
        "latency_seconds": time.perf_counter() - started,
        "transcript": result["transcript"],
        "confidence": confidence,
        "model_info": parsed.get("metadata", {}).get("model_info"),
        "provenance": _provenance(headers),
    }


def synthesize(
    text: str,
    output_path: str | Path,
    api_key: str,
    model: str = DEFAULT_TTS_MODEL,
) -> dict[str, Any]:
    """Generate an MP3 fixture/demo, not proof of tutoring or human response."""

    if not text or len(text) > 4096:
        raise ValueError("text must contain between 1 and 4096 characters")
    target = Path(output_path).resolve()
    if target.exists():
        raise FileExistsError(f"refuse to overwrite {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    query = urlencode({"model": model})
    started = time.perf_counter()
    headers, audio = _call(
        f"{SPEAK_URL}?{query}",
        request_headers(api_key, "application/json", "audio/mpeg"),
        json.dumps({"text": text}).encode("utf-8"),
    )
    # Request JSON but expect audio, unlike the Authorization request header.
    if len(audio) < 100 or not headers.get("content-type", "").lower().startswith("audio/"):
        raise ProviderError("Deepgram did not return a non-empty audio response")
    with target.open("xb") as handle:
        handle.write(audio)
    return {
        "audio_file": target.name,
        "audio_sha256": hashlib.sha256(audio).hexdigest(),
        "byte_count": len(audio),
        "requested_tts_model": model,
        "latency_seconds": time.perf_counter() - started,
        "text": text,
        "provenance": _provenance(headers),
        "artifact_role": "generated_speech_demo_not_a_tutoring_score",
    }


def tokenize(text: str) -> list[str]:
    """Documented English lexical comparison, not semantic comprehension scoring."""

    import re

    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.casefold())


def word_error_rate(reference: str, candidate: str) -> dict[str, Any]:
    """Word-level Levenshtein errors against a known scripted reference."""

    source, target = tokenize(reference), tokenize(candidate)
    rows = len(source) + 1
    columns = len(target) + 1
    distance = [[0] * columns for _ in range(rows)]
    for row in range(rows):
        distance[row][0] = row
    for column in range(columns):
        distance[0][column] = column
    for row in range(1, rows):
        for column in range(1, columns):
            deletion = distance[row - 1][column] + 1
            insertion = distance[row][column - 1] + 1
            substitution = distance[row - 1][column - 1] + (source[row - 1] != target[column - 1])
            distance[row][column] = min(deletion, insertion, substitution)
    return {
        "reference_words": len(source),
        "candidate_words": len(target),
        "edit_distance": distance[-1][-1],
        "word_error_rate": distance[-1][-1] / len(source) if source else None,
        "normalization": "casefold; English word/contractions tokenization",
        "interpretation": "scripted speech transcription rate; not a human-progress metric",
    }
