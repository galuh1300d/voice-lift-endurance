"""Deepgram Voice Agent adapter for the VOICE-LIFT v0.3 adapter contract.

Speaks JSON Lines on stdin/stdout exactly as described in ``docs/adapter.md``:
the recorder owns scheduling, monotonic timing, timeouts and session
completion; this process owns the single provider WebSocket connection, audio
pacing, provider event collection, and evidence WAV files.

Live operation requires ``DEEPGRAM_API_KEY`` in the process environment. The
key is never accepted as an argument, written to any file or printed. This is
a voice-only benchmark adapter, not a tutoring-quality or human-learning
claim. A headless adapter has no speaker playback, so an ``interrupt`` message
never produces a ``playback_interrupted: true`` claim.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import sys
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.deepgram_agent_once import (
    BYTES_PER_SECOND,
    CHUNK_BYTES,
    CHUNK_MS,
    MAX_AUDIO_BYTES,
    OUTPUT_RATE,
    pcm_from_mp3,
    settings,
    stream_pcm_paced,
    stream_silence_paced,
)
from tools.deepgram_agent_session import sanitize_text
from tools.deepgram_live_once import audio_probe
from voicelift.deepgram_rest import configured_key

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROMPT_FILE = ROOT / "tools/prompts/mentor_voice_agent.txt"
ADAPTER_VERSION = "deepgram-voice-agent-adapter-0.1"
REQUESTED_MODELS = {"stt": "nova-3", "llm": "gpt-4o-mini", "tts": "aura-2-thalia-en"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Turn:
    """Provider-side state for one recorder user_turn."""

    def __init__(self, index: int, turn_id: str) -> None:
        self.index = index
        self.turn_id = turn_id
        self.input_sha256: str | None = None
        self.input_pcm_bytes = 0
        self.input_bytes = 0
        self.input_stop_reason = "not_started"
        self.assistant_parts: list[str] = []
        self.audio = bytearray()
        self.audio_done = False
        self.final_emitted = False
        self.cancelled = False
        self.abandoned = False
        self.done = threading.Event()
        self.started_at = time.perf_counter()


class _SenderProxy:
    """Serializes send_media through one lock for the reused pacing helpers."""

    def __init__(self, adapter: "VoiceAgentAdapter") -> None:
        self._adapter = adapter

    def send_media(self, data: bytes) -> None:
        with self._adapter._send_lock:
            connection = self._adapter.connection
            if connection is None:
                raise RuntimeError("provider_connection_missing")
            connection.send_media(data)


class VoiceAgentAdapter:
    """One live Voice Agent connection driven by recorder JSONL messages."""

    def __init__(
        self,
        *,
        key: str,
        prompt: str,
        audio_dir: Path,
        client_factory,
        adapter_version: str = ADAPTER_VERSION,
        settings_timeout: float = 20.0,
        decode_fn=pcm_from_mp3,
        probe_fn=audio_probe,
        start_sender: bool = True,
        root: Path = ROOT,
    ) -> None:
        if not key:
            raise ValueError("credential missing")
        self.key = key
        self.prompt = prompt
        self.audio_dir = Path(audio_dir).resolve()
        self.client_factory = client_factory
        self.adapter_version = adapter_version
        self.settings_timeout = settings_timeout
        self.decode_fn = decode_fn
        self.probe_fn = probe_fn
        self.start_sender = start_sender
        self.root = Path(root).resolve()

        self._lock = threading.RLock()
        self._emit_lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._stdout: Any = sys.stdout
        self._closing = threading.Event()

        self._client = None
        self._connection_cm = None
        self.connection = None
        self._listener: threading.Thread | None = None
        self._sender_thread: threading.Thread | None = None

        self._initialized = False
        self._settings_applied = False
        self._provider_error: str | None = None
        self._fatal: str | None = None
        self._process_exit_reason = "incomplete"

        self.run_id: str | None = None
        self.role: str | None = None
        self.language: str | None = None
        self.objectives: list[str] = []

        self._turn_counter = 0
        self._turns: dict[str, Turn] = {}
        self._active: Turn | None = None
        self._pending_clip: bytes | None = None
        self._pending_turn: Turn | None = None
        self._silence_bytes = 0
        self._interrupt_requests = 0
        self._finals_emitted = 0
        self._errors_emitted = 0
        self._notes_created_at: str | None = None

    # ----- output/evidence helpers -------------------------------------
    def _sanitize(self, value: str, limit: int | None = None) -> str:
        return sanitize_text(value, (self.key,), limit)

    def _emit(self, message: dict[str, Any]) -> None:
        with self._emit_lock:
            self._stdout.write(json.dumps(message, ensure_ascii=True, separators=(",", ":")) + "\n")
            self._stdout.flush()

    def _emit_error(self, turn_id: str | None, code: str) -> None:
        with self._lock:
            self._errors_emitted += 1
        self._emit({"type": "adapter_error", "turn_id": turn_id, "code": str(code)[:100]})

    def _audio_evidence_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(path.resolve())

    def _relative_to_root(self, value: Path) -> str:
        try:
            return value.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(value.resolve())

    def _write_notes(self, *, final: bool = False) -> None:
        notes_path = self.audio_dir / "adapter_notes.json"
        try:
            data: dict[str, Any] = {}
            if notes_path.is_file():
                data = json.loads(notes_path.read_text(encoding="utf-8"))
            if not data:
                created = _now_iso()
                self._notes_created_at = created
                try:
                    sdk_version = importlib.metadata.version("deepgram-sdk")
                except importlib.metadata.PackageNotFoundError:
                    sdk_version = None
                data = {
                    "adapter": "deepgram-voice-agent-adapter",
                    "adapter_version": self.adapter_version,
                    "created_at": created,
                    "provider": "deepgram-voice-agent",
                    "sdk_package": "deepgram-sdk",
                    "sdk_version": sdk_version,
                    "requested_models": dict(REQUESTED_MODELS),
                    "audio_format": {
                        "input_and_output_encoding": "linear16",
                        "sample_rate_hz": OUTPUT_RATE,
                        "channels": 1,
                        "frame_ms": CHUNK_MS,
                        "container": "none",
                    },
                    "role": self.role,
                    "language": self.language,
                    "run_id": self.run_id,
                    "audio_dir": self._relative_to_root(self.audio_dir),
                    "prompt_file": "tools/prompts/mentor_voice_agent.txt",
                    "prompt": self.prompt,
                    "credential_recorded": False,
                }
            if final:
                data["finished_at"] = _now_iso()
                data["exit_reason"] = self._process_exit_reason
                data["turn_counter"] = self._turn_counter
                data["finals_emitted"] = self._finals_emitted
                data["adapter_errors_emitted"] = self._errors_emitted
                data["interrupt_requests_received"] = self._interrupt_requests
                data["silence_bytes_streamed"] = self._silence_bytes
            notes_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            if not final:
                self._emit_error(None, "notes_write_failed")

    # ----- lifecycle ----------------------------------------------------
    def _listener_target(self, connection) -> None:
        try:
            connection.start_listening()
        except Exception as error:  # listener death is a transport failure
            if not self._closing.is_set():
                self._fatal_failure(f"transport_listener_{type(error).__name__}")

    def _fatal_failure(self, code: str) -> None:
        with self._lock:
            if self._fatal:
                return
            active = self._active
            turn_id = active.turn_id if active is not None and not active.final_emitted else None
            self._fatal = code
            self._emit_error(turn_id, code)

    def _close_transport(self) -> None:
        connection_cm = self._connection_cm
        self._connection_cm = None
        self.connection = None
        if connection_cm is not None:
            try:
                connection_cm.__exit__(None, None, None)
            except Exception:
                pass
        listener = self._listener
        self._listener = None
        if listener is not None and listener.is_alive() and listener is not threading.current_thread():
            listener.join(timeout=1.0)

    def _shutdown(self, reason: str) -> None:
        self._closing.set()
        sender = self._sender_thread
        self._sender_thread = None
        if sender is not None and sender.is_alive() and sender is not threading.current_thread():
            sender.join(timeout=1.5)
        self._close_transport()
        self._process_exit_reason = reason
        try:
            self._write_notes(final=True)
        except Exception:
            pass

    # ----- provider connection -----------------------------------------
    def handle_initialize(self, message: dict[str, Any]) -> bool:
        with self._lock:
            if self._initialized:
                return True
            self.run_id = message.get("run_id") if isinstance(message.get("run_id"), str) else None
            self.role = message.get("role") if isinstance(message.get("role"), str) else None
            self.language = message.get("language") if isinstance(message.get("language"), str) else None
            objectives = message.get("objectives")
            self.objectives = [item for item in objectives if isinstance(item, str)] if isinstance(objectives, list) else []
        try:
            self.audio_dir.mkdir(parents=True, exist_ok=True)
            if any(self.audio_dir.iterdir()):
                raise FileExistsError("audio directory must be new or empty")
        except OSError:
            self._emit_error(None, "audio_dir_unavailable")
            self._fatal = "audio_dir_unavailable"
            return False
        self._write_notes()
        try:
            from deepgram.core.events import EventType
        except Exception:
            self._emit_error(None, "sdk_unavailable")
            self._fatal = "sdk_unavailable"
            return False
        try:
            self._client = self.client_factory(self.key)
            self._connection_cm = self._client.agent.v1.connect()
            connection = self._connection_cm.__enter__()
        except Exception:
            self._emit_error(None, "connection_failed")
            self._fatal = "connection_failed"
            self._connection_cm = None
            return False
        self.connection = connection
        try:
            connection.on(EventType.MESSAGE, self.on_provider_message)
            self._listener = threading.Thread(target=self._listener_target, args=(connection,), daemon=True)
            self._listener.start()
            connection.send_settings(settings(prompt=self.prompt))
        except Exception:
            self._emit_error(None, "settings_send_failed")
            self._fatal = "settings_send_failed"
            return False
        deadline = time.perf_counter() + self.settings_timeout
        while not self._settings_applied and not self._provider_error and time.perf_counter() < deadline:
            time.sleep(0.02)
        if self._provider_error:
            return False
        if not self._settings_applied:
            self._emit_error(None, "settings_timeout")
            self._fatal = "settings_timeout"
            return False
        self._initialized = True
        if self.start_sender:
            self._sender_thread = threading.Thread(target=self._sender_loop, daemon=True)
            self._sender_thread.start()
        return True

    def on_provider_message(self, message: Any) -> None:
        try:
            if isinstance(message, (bytes, bytearray, memoryview)):
                with self._lock:
                    turn = self._active
                    if turn is None or turn.final_emitted or turn.abandoned:
                        return
                    if len(turn.audio) + len(message) > MAX_AUDIO_BYTES:
                        self._fatal = "response_audio_size_limit"
                        self._emit_error(turn.turn_id, "response_audio_size_limit")
                        return
                    turn.audio.extend(bytes(message))
                return
            with self._lock:
                kind = str(getattr(getattr(message, "type", None), "value", getattr(message, "type", "unknown")))
                if kind == "SettingsApplied":
                    self._settings_applied = True
                    return
                if kind == "ConversationText":
                    role = getattr(getattr(message, "role", None), "value", getattr(message, "role", None))
                    text = getattr(message, "content", None)
                    if not isinstance(text, str):
                        return
                    turn = self._active
                    if turn is None or role != "assistant" or turn.final_emitted or turn.abandoned:
                        return
                    behavior = getattr(message, "conversational_behavior", "default")
                    if behavior in (None, "", "default"):
                        turn.assistant_parts.append(text)
                        self._emit({
                            "type": "assistant_delta",
                            "turn_id": turn.turn_id,
                            "text": self._sanitize(text),
                        })
                        self._complete_if_ready(turn)
                    return
                if kind == "AgentAudioDone":
                    turn = self._active
                    if turn is not None and not turn.final_emitted and not turn.abandoned:
                        turn.audio_done = True
                        self._complete_if_ready(turn)
                    return
                if kind == "AgentStartedSpeaking":
                    turn = self._active
                    if turn is not None and not turn.final_emitted and not turn.abandoned:
                        self._emit({
                            "type": "voice_activity",
                            "turn_id": turn.turn_id,
                            "timing": {
                                "speaker": "assistant",
                                "activity": "agent_started_speaking",
                                "source": "provider_agent_started_speaking_event",
                            },
                        })
                    return
                if kind in ("UserStartedSpeaking", "UserStoppedSpeaking", "UtteranceEnd", "AgentAudioDone"):
                    return
                fatal_types = {"INVALID_SETTINGS", "FAILED_TO_THINK", "UNAUTHORIZED", "AUTHENTICATION_FAILED"}
                if "ERROR" in kind.upper() or "FAILED" in kind.upper() or kind.upper() in fatal_types:
                    raw_code = getattr(message, "code", None)
                    code = str(raw_code)[:100] if isinstance(raw_code, str) and raw_code else kind
                    turn = self._active
                    turn_id = turn.turn_id if turn is not None and not turn.final_emitted else None
                    self._provider_error = code
                    self._fatal = code
                    self._emit_error(turn_id, code)
                    return
        except Exception as error:
            self._fatal_failure(f"callback_{type(error).__name__}")

    def _complete_if_ready(self, turn: Turn) -> None:
        """Called with the state lock held after provider events."""
        if turn.final_emitted or turn.abandoned or self._fatal:
            return
        text = " ".join(part.strip() for part in turn.assistant_parts if part.strip()).strip()
        if not text or not turn.audio_done or not turn.audio:
            return
        if len(turn.audio) % 2:
            turn.abandoned = True
            turn.done.set()
            self._emit_error(turn.turn_id, "odd_pcm_sample_byte_count")
            return
        wav_path = self.audio_dir / f"turn-{turn.turn_id}.wav"
        try:
            if wav_path.exists():
                raise FileExistsError("response audio already exists")
            partial = wav_path.with_name(wav_path.name + ".part")
            with wave.open(str(partial), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(OUTPUT_RATE)
                handle.writeframes(bytes(turn.audio))
            os.replace(partial, wav_path)
            validation = self.probe_fn(wav_path)
            if validation.get("codec") != "pcm_s16le":
                raise ValueError("unexpected_audio_container")
        except Exception:
            turn.abandoned = True
            turn.done.set()
            self._emit_error(turn.turn_id, "audio_validation_failed")
            return
        duration_ms = round(len(turn.audio) * 1000 / BYTES_PER_SECOND)
        self._finals_emitted += 1
        turn.final_emitted = True
        turn.done.set()
        self._emit({
            "type": "assistant_final",
            "turn_id": turn.turn_id,
            "text": self._sanitize(text),
            "audio": {"path": self._audio_evidence_path(wav_path), "duration_ms": duration_ms},
        })

    # ----- recorder messages --------------------------------------------
    def handle_user_turn(self, message: dict[str, Any]) -> None:
        turn_id = message.get("turn_id")
        if not isinstance(turn_id, str) or not turn_id:
            self._emit_error(None, "invalid_user_turn")
            return
        audio = message.get("audio")
        if not isinstance(audio, dict) or not isinstance(audio.get("path"), str) or not audio["path"]:
            self._emit_error(turn_id, "audio_reference_missing")
            return
        path = Path(audio["path"])
        if not path.is_absolute():
            path = (self.root / path).resolve()
        if not path.is_file():
            self._emit_error(turn_id, "audio_file_missing")
            return
        raw = path.read_bytes()
        actual_sha = hashlib.sha256(raw).hexdigest()
        expected_sha = audio.get("sha256")
        if isinstance(expected_sha, str) and expected_sha and expected_sha != actual_sha:
            self._emit_error(turn_id, "audio_sha256_mismatch")
            return
        try:
            pcm = self.decode_fn(path)
        except Exception:
            self._emit_error(turn_id, "audio_decode_failed")
            return
        if not isinstance(pcm, (bytes, bytearray)) or not pcm or len(pcm) % 2:
            self._emit_error(turn_id, "input_pcm_invalid")
            return
        with self._lock:
            if not self._initialized or self._fatal:
                self._emit_error(turn_id, "provider_not_ready")
                return
            previous = self._active
            if previous is not None and not previous.final_emitted and not previous.abandoned:
                previous.abandoned = True
                previous.done.set()
                self._emit_error(previous.turn_id, "previous_turn_unfinished")
            self._turn_counter += 1
            turn = Turn(self._turn_counter, turn_id)
            turn.input_sha256 = actual_sha
            turn.input_pcm_bytes = len(pcm)
            self._turns[turn.turn_id] = turn
            self._active = turn
            self._pending_clip = bytes(pcm)
            self._pending_turn = turn
            self._emit({
                "type": "voice_activity",
                "turn_id": turn.turn_id,
                "timing": {
                    "speaker": "user",
                    "activity": "input_stream_started",
                    "source": "adapter_input_stream_start",
                },
            })

    def handle_cancel(self, message: dict[str, Any]) -> None:
        turn_id = message.get("turn_id")
        if not isinstance(turn_id, str):
            return
        with self._lock:
            turn = self._turns.get(turn_id)
            if turn is None:
                return
            turn.cancelled = True
            if self._pending_turn is turn and self._pending_clip is not None:
                self._pending_clip = None
                self._pending_turn = None
                turn.input_stop_reason = "cancelled_before_stream"

    def handle_interrupt(self, message: dict[str, Any]) -> None:
        # Headless adapter: no speaker playback exists to interrupt. The
        # contract forbids claiming playback_interrupted when nothing played.
        with self._lock:
            self._interrupt_requests += 1

    # ----- audio sender -------------------------------------------------
    def _sender_loop(self) -> None:
        proxy = _SenderProxy(self)
        while not self._closing.is_set():
            with self._lock:
                clip = self._pending_clip
                turn = self._pending_turn
                self._pending_clip = None
                self._pending_turn = None
            try:
                if clip is not None and turn is not None and not turn.abandoned:
                    sent, reason = stream_pcm_paced(proxy, clip, self._closing)
                    with self._lock:
                        turn.input_bytes += sent
                        turn.input_stop_reason = reason
                        if reason == "input_complete" and not turn.abandoned and not self._closing.is_set():
                            self._emit({
                                "type": "voice_activity",
                                "turn_id": turn.turn_id,
                                "timing": {
                                    "speaker": "user",
                                    "activity": "input_stream_ended",
                                    "source": "adapter_input_stream_end",
                                    "bytes": sent,
                                },
                            })
                    if self._closing.is_set():
                        return
                else:
                    sent, _reason = stream_silence_paced(proxy, self._closing, CHUNK_MS / 1000)
                    with self._lock:
                        self._silence_bytes += sent
            except Exception as error:
                if not self._closing.is_set():
                    self._fatal_failure(f"transport_send_{type(error).__name__}")
                return

    # ----- main loop ----------------------------------------------------
    def _handle_line(self, line: str) -> str:
        """Return 'continue', 'close', or 'stop'."""
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            return "continue"
        if not isinstance(message, dict):
            return "continue"
        kind = message.get("type")
        if kind == "initialize":
            if not self.handle_initialize(message):
                return "stop"
            return "continue"
        if kind == "user_turn":
            self.handle_user_turn(message)
            return "stop" if self._fatal else "continue"
        if kind == "cancel":
            self.handle_cancel(message)
            return "continue"
        if kind == "interrupt":
            self.handle_interrupt(message)
            return "continue"
        if kind == "close_session":
            return "close"
        return "continue"

    def run(self, stdin=None, stdout=None) -> int:
        import queue
        stdin = sys.stdin if stdin is None else stdin
        self._stdout = sys.stdout if stdout is None else stdout
        inbox: "queue.Queue[str | None]" = queue.Queue()

        def reader() -> None:
            try:
                for line in stdin:
                    inbox.put(line)
            finally:
                inbox.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        outcome = "eof"
        while True:
            if self._fatal:
                outcome = "fatal"
                break
            try:
                line = inbox.get(timeout=0.05)
            except queue.Empty:
                continue
            if line is None:
                break
            if not line.strip():
                continue
            state = self._handle_line(line)
            if state == "stop":
                outcome = "fatal"
                break
            if state == "close":
                outcome = "close"
                break
        if outcome == "fatal" or self._fatal:
            self._shutdown(self._fatal or "fatal")
            return 2
        self._shutdown(outcome)
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", type=Path, required=True, help="new or empty directory for response WAV evidence")
    parser.add_argument("--prompt-file", type=Path, default=DEFAULT_PROMPT_FILE)
    parser.add_argument("--adapter-version", default=ADAPTER_VERSION)
    parser.add_argument("--settings-timeout", type=float, default=20.0)
    return parser


def main(argv: list[str] | None = None, *, stdin=None, stdout=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    out = sys.stdout if stdout is None else stdout
    if not args.settings_timeout > 0:
        parser.error("--settings-timeout must be positive")
    key = configured_key()
    if not key:
        out.write(json.dumps({"type": "adapter_error", "turn_id": None, "code": "missing_credential"}) + "\n")
        out.flush()
        return 2
    try:
        prompt = args.prompt_file.read_text(encoding="utf-8").strip()
    except OSError:
        out.write(json.dumps({"type": "adapter_error", "turn_id": None, "code": "prompt_file_unreadable"}) + "\n")
        out.flush()
        return 2
    if not prompt:
        out.write(json.dumps({"type": "adapter_error", "turn_id": None, "code": "prompt_file_empty"}) + "\n")
        out.flush()
        return 2

    def client_factory(api_key: str):
        from deepgram import DeepgramClient
        return DeepgramClient(api_key=api_key)

    adapter = VoiceAgentAdapter(
        key=key,
        prompt=prompt,
        audio_dir=args.audio_dir,
        client_factory=client_factory,
        adapter_version=args.adapter_version,
        settings_timeout=args.settings_timeout,
    )
    return adapter.run(stdin=stdin, stdout=out)


if __name__ == "__main__":
    raise SystemExit(main())
