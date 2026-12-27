"""One live Voice Agent conversation turn using Deepgram's official SDK.

This verifies voice-in -> managed reasoning -> voice-out. It does not estimate
teaching quality, comfort, or endurance. The API key is supplied by the
owner through the process environment and is not persisted by this script.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path

from voicelift.deepgram_rest import configured_key
from tools.deepgram_live_once import audio_probe

ROOT = Path(__file__).resolve().parent.parent
PROMPT = (
    "You are a patient AI voice-learning mentor. Listen carefully and reply in "
    "clear conversational English. Give small, graduated steps and a useful "
    "question to check understanding. Be patient when a learner repeats a "
    "question or makes a mistake. Do not embarrass the learner, invent facts, "
    "claim to be human, or make promises beyond the conversation. If you are "
    "interrupted, stop and listen. For this smoke test, give one useful opening "
    "answer and one relevant follow-up question."
)
OUTPUT_RATE = 24000
BYTES_PER_SECOND = OUTPUT_RATE * 2
CHUNK_MS = 100
CHUNK_BYTES = BYTES_PER_SECOND * CHUNK_MS // 1000
MAX_AUDIO_BYTES = 16 * 1024 * 1024


class Capture:
    """Small, thread-owned allow-listed event collector."""

    def __init__(self, output: Path, secrets: tuple[str, ...] = ()):
        self.output = output
        self.event_path = output / "events.jsonl"
        self._log_lock = threading.Lock()
        self.started = time.perf_counter()
        self.ready = threading.Event()
        self.finished = threading.Event()
        self.failed = threading.Event()
        self.settled = threading.Event()
        self._secrets = tuple(secret for secret in secrets if isinstance(secret, str) and secret)
        self.events = []
        self.failure = None
        self.user_transcript = False
        self.audio_done = False
        self.first_text_ms = None
        self.parts = []
        self.audio = bytearray()
        self.result = None
        self.first_audio_ms = None

    def elapsed(self) -> int:
        return round((time.perf_counter() - self.started) * 1000)

    def sanitize(self, value: str, limit: int | None = None) -> str:
        text = str(value)
        for secret in self._secrets:
            text = text.replace(secret, "[REDACTED]")
        text = re.sub(r"(?i)(authorization\s*[:=]\s*(?:token|bearer)\s+)\S+", r"\1[REDACTED]", text)
        text = re.sub(r"(?i)\b(bearer|token)\s+[A-Za-z0-9_.=-]{8,}", r"\1 [REDACTED]", text)
        text = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", text)
        return text if limit is None else text[:limit]

    def log(self, kind: str, **fields) -> None:
        # SDK callbacks and local stage markers may arrive on different threads.
        # Serialize both in-memory order and file writes.
        with self._log_lock:
            event = {"elapsed_ms": self.elapsed(), "event": kind}
            event.update({key: self.sanitize(value) if isinstance(value, str) else value for key, value in fields.items()})
            self.events.append(event)
            # Preserve a bounded audit trace even if a connection stop or interrupt
            # prevents the final report from being written. Fields are allow-listed
            # by callers and redacted before they touch the filesystem.
            with self.event_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    def fail(self, kind: str) -> None:
        if not self.failure:
            self.failure = self.sanitize(kind, limit=200)
        self.failed.set()
        self.settled.set()

    def clear_secrets(self) -> None:
        self._secrets = ()

    def complete_if_ready(self) -> None:
        if self.result is not None or self.failed.is_set() or not self.audio_done or not self.user_transcript or not self.parts:
            return
        text = " ".join(part.strip() for part in self.parts if part.strip()).strip()
        if not text or not self.audio:
            return
        if len(self.audio) % 2:
            self.fail("odd_pcm_sample_byte_count")
            return
        audio_file = self.output / "agent-turn-01.wav"
        with wave.open(str(audio_file), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(OUTPUT_RATE)
            handle.writeframes(bytes(self.audio))
        validation = audio_probe(audio_file)
        if validation["codec"] != "pcm_s16le":
            self.fail("unexpected_audio_container")
            return
        self.result = {
            "transcript": self.sanitize(text),
            "audio_file": audio_file.name,
            "audio_sha256": hashlib.sha256(audio_file.read_bytes()).hexdigest(),
            "audio_format": validation,
            "provider_audio_done": True,
        }
        self.log("assistant_final", turn_id="turn-01", transcript=text)
        self.finished.set()
        self.settled.set()

    def on_message(self, message) -> None:
        try:
            if isinstance(message, (bytes, bytearray, memoryview)):
                if self.first_audio_ms is None:
                    self.first_audio_ms = self.elapsed()
                if len(self.audio) + len(message) > MAX_AUDIO_BYTES:
                    self.fail("response_audio_size_limit")
                else:
                    self.audio.extend(message)
                return
            kind = str(getattr(getattr(message, "type", None), "value", getattr(message, "type", "unknown")))
            if kind == "SettingsApplied":
                self.log("settings_applied")
                self.ready.set()
                return
            if kind == "UserStartedSpeaking":
                self.log("user_started_speaking")
                return
            if kind == "AgentStartedSpeaking":
                self.log("agent_started_speaking")
                return
            if kind == "ConversationText":
                role = getattr(getattr(message, "role", None), "value", getattr(message, "role", None))
                text = getattr(message, "content", None)
                if not isinstance(text, str):
                    self.log("missing_transcript_content")
                    return
                behavior = getattr(message, "conversational_behavior", "default")
                self.log("conversation_text", role=str(role), behavior=str(behavior), text=text)
                if role == "user":
                    self.user_transcript = True
                elif role == "assistant" and behavior in (None, "", "default"):
                    if self.first_text_ms is None:
                        self.first_text_ms = self.elapsed()
                    self.parts.append(text)
                self.complete_if_ready()
                return
            if kind == "AgentAudioDone":
                self.audio_done = True
                self.log("agent_audio_done")
                self.complete_if_ready()
                return
            fatal_types = {"INVALID_SETTINGS", "FAILED_TO_THINK", "UNAUTHORIZED", "AUTHENTICATION_FAILED"}
            if "ERROR" in kind.upper() or "FAILED" in kind.upper() or kind.upper() in fatal_types:
                raw_code = getattr(message, "code", None)
                raw_description = getattr(message, "description", None)
                code = str(raw_code)[:200] if isinstance(raw_code, str) and raw_code else kind
                description = self.sanitize(raw_description, limit=1200) if isinstance(raw_description, str) else None
                self.log("provider_error", event_type=str(kind)[:100], code=code, description=description)
                self.fail(code)
                return
            if "WARNING" in kind.upper():
                self.log("provider_warning", code=kind[:100])
                return
            self.log("ignored_protocol_event", type=kind[:100])
        except Exception as error:
            self.log("callback_error", type=type(error).__name__)
            self.fail(f"callback_{type(error).__name__}")


def pcm_from_mp3(path: Path) -> bytes:
    result = subprocess.run([
        "ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le",
        "-ac", "1", "-ar", str(OUTPUT_RATE), "-acodec", "pcm_s16le", "pipe:1",
    ], capture_output=True, check=True)
    if len(result.stdout) % 2 or not result.stdout:
        raise ValueError("input converted to empty or invalid PCM")
    return result.stdout


def stream_pcm_paced(connection, pcm: bytes, stop_event: threading.Event) -> tuple[int, str]:
    """Send PCM in real-time 100 ms frames, stopping if the capture settles."""
    started = time.perf_counter()
    sent = 0
    for index, start in enumerate(range(0, len(pcm), CHUNK_BYTES)):
        if stop_event.is_set():
            return sent, "capture_settled"
        part = pcm[start:start + CHUNK_BYTES]
        connection.send_media(part)
        sent += len(part)
        next_deadline = started + (index + 1) * (CHUNK_MS / 1000)
        wait_seconds = next_deadline - time.perf_counter()
        if wait_seconds > 0 and stop_event.wait(wait_seconds):
            return sent, "capture_settled"
    return sent, "input_complete"


def stream_silence_paced(
    connection, stop_event: threading.Event, max_seconds: float,
    progress: list[int] | None = None,
) -> tuple[int, str]:
    """Keep the input open with real-time silent PCM until settled or timed out.

    A prerecorded clip ends, but a live Voice Agent input does not. Without
    continued audio, endpointing can stall and the server may time out waiting
    for user audio before producing a tutor response.
    """
    silence = bytes(CHUNK_BYTES)
    started = time.perf_counter()
    deadline = started + max(0.0, max_seconds)
    sent = 0
    index = 0
    while not stop_event.is_set():
        if time.perf_counter() >= deadline:
            return sent, "deadline"
        connection.send_media(silence)
        sent += len(silence)
        if progress is not None:
            progress[0] = sent
        index += 1
        next_deadline = min(deadline, started + index * (CHUNK_MS / 1000))
        wait_seconds = next_deadline - time.perf_counter()
        if wait_seconds > 0:
            if stop_event.wait(wait_seconds):
                return sent, "capture_settled"
        elif stop_event.is_set():
            return sent, "capture_settled"
    return sent, "capture_settled"


def settings(prompt: str = PROMPT):
    from deepgram.agent.v1.types import (
        AgentV1Settings, AgentV1SettingsAgent, AgentV1SettingsAudio,
        AgentV1SettingsAudioInput, AgentV1SettingsAudioOutput,
        AgentV1SettingsAgentListen, AgentV1SettingsAgentListenProvider_V1,
    )
    from deepgram.types.speak_settings_v1 import SpeakSettingsV1
    from deepgram.types.speak_settings_v1provider import SpeakSettingsV1Provider_Deepgram
    from deepgram.types.think_settings_v1 import ThinkSettingsV1
    from deepgram.types.think_settings_v1provider import ThinkSettingsV1Provider_OpenAi

    return AgentV1Settings(
        audio=AgentV1SettingsAudio(
            input=AgentV1SettingsAudioInput(encoding="linear16", sample_rate=OUTPUT_RATE),
            output=AgentV1SettingsAudioOutput(encoding="linear16", sample_rate=OUTPUT_RATE, container="none"),
        ),
        agent=AgentV1SettingsAgent(
            listen=AgentV1SettingsAgentListen(
                provider=AgentV1SettingsAgentListenProvider_V1(type="deepgram", model="nova-3")
            ),
            think=ThinkSettingsV1(
                provider=ThinkSettingsV1Provider_OpenAi(type="open_ai", model="gpt-4o-mini", temperature=0.3),
                prompt=prompt,
            ),
            speak=SpeakSettingsV1(
                provider=SpeakSettingsV1Provider_Deepgram(type="deepgram", model="aura-2-thalia-en")
            ),
        ),
    )


def main() -> int:
    from deepgram import DeepgramClient
    from deepgram.core.events import EventType

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "assets/student/h01-context-anchor.mp3")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--play", action="store_true", help="play captured response on the local device")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("timeout must be positive")
    key = configured_key()
    if not key:
        raise ValueError("Deepgram credential missing; use protected backend configuration")
    input_path = args.input.resolve()
    if not input_path.is_file():
        raise ValueError("prerecorded English audio input is missing")
    output = (args.output or ROOT / "runs" / f"agent-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}").resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("output must be empty or new")
    output.mkdir(parents=True, exist_ok=False)
    capture = Capture(output, secrets=(key,))
    provider = {"stt": "nova-3", "llm": "gpt-4o-mini", "tts": "aura-2-thalia-en"}
    status = "incomplete"
    error = None
    transport_error = None
    presentation = []
    sent_input = 0
    input_stop_reason = "not_started"
    silence_bytes = 0
    silence_stop_reason = "not_started"
    phase = "input_decoding"
    try:
        capture.log("local_stage", stage=phase)
        pcm = pcm_from_mp3(input_path)
        capture.log("input_decoded", pcm_bytes=len(pcm))
        phase = "connection"
        capture.log("local_stage", stage=phase)
        with DeepgramClient(api_key=key).agent.v1.connect() as connection:
            connection.on(EventType.MESSAGE, capture.on_message)
            listener = threading.Thread(target=connection.start_listening, daemon=True)
            listener.start()
            phase = "applying_settings"
            capture.log("local_stage", stage=phase)
            connection.send_settings(settings())
            if not capture.ready.wait(min(20.0, args.timeout)):
                if capture.failed.is_set():
                    raise RuntimeError("provider_settings_rejected")
                raise TimeoutError("timeout_waiting_for_SettingsApplied")
            if capture.failed.is_set():
                raise RuntimeError("provider_settings_rejected")
            phase = "streaming_input"
            print("SettingsApplied received; streaming prerecorded user audio.", flush=True)
            sent_input, input_stop_reason = stream_pcm_paced(connection, pcm, capture.settled)
            input_end = time.perf_counter()
            capture.log(
                "input_streamed", bytes=sent_input,
                audio_ms=round(sent_input * 1000 / BYTES_PER_SECOND),
                stop_reason=input_stop_reason,
            )
            if not capture.settled.is_set():
                phase = "awaiting_assistant"
                capture.log("local_stage", stage=phase)
                print("User audio submitted; streaming continuous silence while awaiting the response.", flush=True)
                silence_progress = [0]
                try:
                    silence_bytes, silence_stop_reason = stream_silence_paced(
                        connection, capture.settled, args.timeout, silence_progress
                    )
                finally:
                    if silence_bytes == 0 and silence_progress[0]:
                        silence_bytes = silence_progress[0]
                    if silence_stop_reason == "not_started":
                        silence_stop_reason = "transport_error"
                    capture.log(
                        "silence_stream_stopped", bytes=silence_bytes,
                        audio_ms=round(silence_bytes * 1000 / BYTES_PER_SECOND),
                        stop_reason=silence_stop_reason,
                    )
            if capture.failed.is_set() or capture.result is None:
                error = capture.failure or "incomplete_before_deadline"
            else:
                response = dict(capture.result)
                response["response_completion_delta_from_input_end_seconds"] = max(
                    0.0, time.perf_counter() - input_end
                )
                status = "completed_real_voice_agent_turn"
                presentation.append(response)
                if args.play:
                    subprocess.run([
                        "ffplay", "-autoexit", "-nodisp", "-loglevel", "error", str(output / response["audio_file"]),
                    ], check=True, timeout=validation_timeout(response["audio_format"]["duration_seconds"]))
            listener.join(timeout=2)
            phase = "closing_connection"
    except KeyboardInterrupt as failure:
        transport_error = {
            "type": "KeyboardInterrupt",
            "description": capture.sanitize(str(failure), limit=1200),
            "stage": phase,
        }
        status = "interrupted"
        error = "interrupted"
    except Exception as failure:
        transport_error = {
            "type": type(failure).__name__,
            "description": capture.sanitize(str(failure), limit=1200),
            "stage": phase,
        }
        if isinstance(getattr(failure, "status_code", None), int):
            transport_error["status_code"] = failure.status_code
        status = "failed"
        error = capture.failure or "transport_error"
    report = {
        "schema_version": "0.1",
        "provider": "deepgram-sdk",
        "sdk_version": "7.24.0",
        "role": "one_live_voice_agent_turn_not_an_endurance_or_pedagogical_claim",
        "status": status,
        "requested_models": provider,
        "audio_constraints": {"sample_rate": OUTPUT_RATE, "channels": 1, "encoding": "linear16", "container": "none"},
        "input": {"file": input_path.name, "sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(), "source": "preexisting_synthetic_actor_fixture"},
        "output": presentation,
        "streaming": {
            "input_bytes": sent_input,
            "input_stop_reason": input_stop_reason,
            "silence_bytes": silence_bytes,
            "silence_ms": round(silence_bytes * 1000 / BYTES_PER_SECOND),
            "silence_stop_reason": silence_stop_reason,
        },
        "events": capture.events,
        "error": capture.failure or error,
        "transport_error": transport_error,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "credential_recorded": False,
        "notes": [
            "SettingsApplied was awaited before streaming.",
            "AgentAudioDone marks server audio completion, not verified user hearing.",
            "After the clip, real-time zero-amplitude PCM frames keep the input open until completion, failure, or deadline; that synthetic silence is not user speech or teaching time.",
        ],
    }
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if status != "completed_real_voice_agent_turn":
        print(json.dumps({"status": status, "error": capture.failure or error, "report": str(output / "report.json")}, indent=2))
    else:
        print(json.dumps({
            "status": status,
            "report": str(output / "report.json"),
            "audio": str(output / capture.result["audio_file"]),
            "transcript": capture.result["transcript"],
            "audio_seconds": capture.result["audio_format"]["duration_seconds"],
            "credential_recorded": False,
        }, indent=2, ensure_ascii=False))
    capture.clear_secrets()
    return 0 if status == "completed_real_voice_agent_turn" else (130 if status == "interrupted" else 2)


def validation_timeout(duration: float) -> float:
    return duration + 15.0


if __name__ == "__main__":
    raise SystemExit(main())
