"""One short bounded live multi-turn Voice Agent smoke session.

This drives the official SDK over a single provider connection. After each
prerecorded learner clip, it keeps streaming real-time zero-amplitude PCM until
the assistant finishes, then starts the next clip. It is a scripted
turn-taking harness, not proof of open-ended conversation, pedagogy, patience,
interruption handling, or endurance. The API key comes only from the configured
backend environment and is never persisted in the report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import threading
import time
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path

from voicelift.deepgram_rest import configured_key
from tools.deepgram_agent_once import (
    BYTES_PER_SECOND,
    CHUNK_BYTES,
    MAX_AUDIO_BYTES,
    OUTPUT_RATE,
    pcm_from_mp3,
    settings,
    stream_pcm_paced,
    stream_silence_paced,
)
from tools.deepgram_live_once import audio_probe

ROOT = Path(__file__).resolve().parent.parent
ASSET_ROOT = (ROOT / "assets/student").resolve()
DEFAULT_SCENARIO = ROOT / "scenarios/voice_session_en.json"
DEFAULT_MAX_SESSION_SECONDS = 180.0
DEFAULT_PER_TURN_TIMEOUT = 45.0
MAX_TURNS = 8

SESSION_PROMPT = (
    "You are a patient AI voice-learning mentor speaking with a learner in a "
    "live voice conversation. Listen carefully and reply in clear, concise "
    "conversational English. Give small, graduated steps and useful questions "
    "to check understanding. Keep each spoken reply concise, usually two to "
    "three sentences, unless the learner asks for more detail. Be patient when "
    "a learner repeats a request, asks for clarification, or makes a mistake. "
    "Do not embarrass the learner, invent facts, claim to be human, or make "
    "promises beyond the conversation. Remember details the learner tells you "
    "during this conversation and use them in later replies. If the learner "
    "corrects you or adjusts the scope, acknowledge the correction and apply "
    "it. If you are interrupted, stop and listen."
)


def sanitize_text(value: str, secrets: tuple[str, ...] = (), limit: int | None = None) -> str:
    text = str(value)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"(?i)(authorization\s*[:=]\s*(?:token|bearer)\s+)\S+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)\b(bearer|token)\s+[A-Za-z0-9_.=-]{8,}", r"\1 [REDACTED]", text)
    text = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", text)
    return text if limit is None else text[:limit]


def load_scenario(path: Path, asset_root: Path | None = None) -> dict:
    """Load and validate the audio-only scenario without touching credentials."""
    scenario_path = path.resolve()
    raw = json.loads(scenario_path.read_text(encoding="utf-8"))
    if raw.get("scenario_version") != "0.2":
        raise ValueError("scenario_version must be 0.2")
    if raw.get("role") != "mentor":
        raise ValueError("this short session driver is scoped to the mentor role")
    if raw.get("language") != "en-US":
        raise ValueError("this fixture driver expects en-US")
    target = raw.get("target_duration_seconds")
    if not isinstance(target, int) or target < 1:
        raise ValueError("target_duration_seconds must be a positive integer")
    objectives = raw.get("objectives")
    if not isinstance(objectives, list) or not objectives or not all(isinstance(x, str) and x.strip() for x in objectives):
        raise ValueError("objectives must be a non-empty list of strings")
    source_turns = raw.get("turns")
    if not isinstance(source_turns, list) or not (1 <= len(source_turns) <= MAX_TURNS):
        raise ValueError(f"turns must contain 1..{MAX_TURNS} entries")
    allowed_root = (asset_root or ASSET_ROOT).resolve()
    turns = []
    seen_ids = set()
    for source in source_turns:
        if not isinstance(source, dict):
            raise ValueError("each turn must be an object")
        turn_id = source.get("turn_id")
        if not isinstance(turn_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", turn_id):
            raise ValueError("turn_id must be a short identifier")
        if turn_id in seen_ids:
            raise ValueError(f"duplicate turn_id: {turn_id}")
        seen_ids.add(turn_id)
        probe_type = source.get("probe_type")
        if not isinstance(probe_type, str) or not probe_type.strip():
            raise ValueError(f"missing probe_type for {turn_id}")
        if source.get("text") is not None:
            raise ValueError(f"{turn_id} must be audio-only (text must be null)")
        audio_path = source.get("audio_path")
        if not isinstance(audio_path, str) or not audio_path.strip():
            raise ValueError(f"missing audio_path for {turn_id}")
        fixture_path = (scenario_path.parent / audio_path).resolve()
        try:
            fixture_path.relative_to(allowed_root)
        except ValueError as error:
            raise ValueError(f"fixture path escapes allowed student asset root: {audio_path}") from error
        if fixture_path.suffix.lower() != ".mp3":
            raise ValueError(f"fixture must be an MP3: {audio_path}")
        metadata = source.get("metadata")
        if not isinstance(metadata, dict):
            raise ValueError(f"metadata must be an object for {turn_id}")
        fixture_text = metadata.get("fixture_text_for_offline_review")
        if not isinstance(fixture_text, str) or not fixture_text.strip():
            raise ValueError(f"missing offline review text for {turn_id}")
        if metadata.get("audio_input") is not True:
            raise ValueError(f"turn {turn_id} must declare audio_input true")
        try:
            relative = fixture_path.relative_to(ROOT).as_posix()
        except ValueError:
            relative = fixture_path.name
        turns.append({
            "turn_id": turn_id,
            "probe_type": probe_type.strip(),
            "fixture_path": fixture_path,
            "relative_file": relative,
            "fixture_text": fixture_text.strip(),
            "metadata": metadata,
        })
    return {
        "scenario_id": raw.get("scenario_id"),
        "role": raw.get("role"),
        "language": raw.get("language"),
        "target_duration_seconds": target,
        "objectives": objectives,
        "turns": turns,
        "source_artifact": (
            scenario_path.relative_to(ROOT).as_posix()
            if scenario_path.is_relative_to(ROOT)
            else scenario_path.name
        ),
    }


class TurnState:
    def __init__(self, index: int, plan: dict):
        self.index = index
        self.turn_id = plan["turn_id"]
        self.probe_type = plan["probe_type"]
        self.fixture_path = plan["fixture_path"]
        self.fixture_rel = plan["relative_file"]
        self.fixture_text = plan["fixture_text"]
        self.metadata = plan["metadata"]
        self.fixture_sha256 = None
        self.fixture_mp3_bytes = None
        self.fixture_audio_ms = None
        self.pcm = None
        self.status = "not_run"
        self.started_ms = None
        self.failure = None
        self.settled = threading.Event()
        self.active = False
        self.user_messages = []
        self.assistant_parts = []
        self.audio = bytearray()
        self.audio_done = False
        self.first_audio_ms = None
        self.first_text_ms = None
        self.audio_done_ms = None
        self.final_ms = None
        self.input_bytes = 0
        self.input_stop_reason = "not_started"
        self.input_end_ms = None
        self.silence_bytes = 0
        self.silence_stop_reason = "not_started"
        self.result = None


class SessionCapture:
    """Ordered, allow-listed session event and per-turn output collector."""

    def __init__(self, output: Path, turns: list[TurnState], secrets: tuple[str, ...] = ()):
        self.output = output
        self.event_path = output / "events.jsonl"
        self._log_lock = threading.Lock()
        self.started = time.perf_counter()
        self.ready = threading.Event()
        self.failed = threading.Event()
        self.failure = None
        self.turns = turns
        self._active = None
        self._secrets = tuple(secret for secret in secrets if isinstance(secret, str) and secret)
        self.events = []

    def elapsed(self) -> int:
        return round((time.perf_counter() - self.started) * 1000)

    def sanitize(self, value: str, limit: int | None = None) -> str:
        return sanitize_text(value, self._secrets, limit)

    def log(self, kind: str, **fields) -> None:
        with self._log_lock:
            event = {"elapsed_ms": self.elapsed(), "event": kind}
            event.update({
                key: self.sanitize(value) if isinstance(value, str) else value
                for key, value in fields.items()
            })
            self.events.append(event)
            with self.event_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    def fail(self, kind: str) -> None:
        if not self.failure:
            self.failure = self.sanitize(kind, limit=200)
        self.failed.set()
        if self._active is not None and not self._active.settled.is_set():
            if self._active.failure is None:
                self._active.failure = self.failure
            self._active.settled.set()

    def begin_turn(self, index: int) -> TurnState:
        if not 0 <= index < len(self.turns):
            raise ValueError("invalid turn index")
        turn = self.turns[index]
        if self._active is not None and not self._active.settled.is_set():
            raise RuntimeError("previous turn is still active")
        self._active = turn
        turn.active = True
        turn.status = "in_progress"
        turn.started_ms = self.elapsed()
        self.log(
            "turn_started", turn_id=turn.turn_id, turn_index=turn.index,
            probe_type=turn.probe_type,
        )
        return turn

    def _complete_if_ready(self, turn: TurnState) -> None:
        if turn.result is not None or not turn.active or self.failed.is_set():
            return
        if not turn.user_messages or not turn.assistant_parts or not turn.audio_done or not turn.audio:
            return
        if len(turn.audio) % 2:
            self.fail("odd_pcm_sample_byte_count")
            return
        text = " ".join(part["text"].strip() for part in turn.assistant_parts if part["text"].strip()).strip()
        if not text:
            self.fail("empty_assistant_transcript")
            return
        audio_file = self.output / f"agent-turn-{turn.index:02d}.wav"
        with wave.open(str(audio_file), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(OUTPUT_RATE)
            handle.writeframes(bytes(turn.audio))
        validation = audio_probe(audio_file)
        if validation["codec"] != "pcm_s16le":
            self.fail("unexpected_audio_container")
            return
        turn.result = {
            "transcript": self.sanitize(text),
            "audio_file": audio_file.name,
            "audio_sha256": hashlib.sha256(audio_file.read_bytes()).hexdigest(),
            "audio_format": validation,
            "provider_audio_done": True,
        }
        turn.status = "completed"
        turn.final_ms = self.elapsed()
        self.log(
            "assistant_final", turn_id=turn.turn_id, transcript=text,
            audio_file=audio_file.name, audio_sha256=turn.result["audio_sha256"],
        )
        turn.settled.set()

    def on_message(self, message) -> None:
        try:
            turn = self._active
            if isinstance(message, (bytes, bytearray, memoryview)):
                if turn is None or turn.result is not None or turn.settled.is_set():
                    self.log("unexpected_audio_bytes", length=len(message))
                    return
                if turn.first_audio_ms is None:
                    turn.first_audio_ms = self.elapsed()
                if len(turn.audio) + len(message) > MAX_AUDIO_BYTES:
                    self.fail("response_audio_size_limit")
                else:
                    turn.audio.extend(message)
                return
            kind = str(getattr(getattr(message, "type", None), "value", getattr(message, "type", "unknown")))
            if kind == "SettingsApplied":
                self.log("settings_applied")
                self.ready.set()
                return
            turn_id = turn.turn_id if turn is not None else None
            if kind == "UserStartedSpeaking":
                self.log("user_started_speaking", turn_id=turn_id)
                return
            if kind == "AgentStartedSpeaking":
                self.log("agent_started_speaking", turn_id=turn_id)
                return
            if kind == "ConversationText":
                role = getattr(getattr(message, "role", None), "value", getattr(message, "role", None))
                text = getattr(message, "content", None)
                if not isinstance(text, str):
                    self.log("missing_transcript_content", turn_id=turn_id)
                    return
                behavior = getattr(message, "conversational_behavior", "default")
                self.log(
                    "conversation_text", turn_id=turn_id, role=str(role),
                    behavior=str(behavior), text=text,
                )
                if turn is None or turn.result is not None or turn.settled.is_set():
                    return
                now = self.elapsed()
                if role == "user":
                    turn.user_messages.append({"text": self.sanitize(text), "elapsed_ms": now})
                elif role == "assistant" and behavior in (None, "", "default"):
                    if turn.first_text_ms is None:
                        turn.first_text_ms = now
                    turn.assistant_parts.append({"text": self.sanitize(text), "elapsed_ms": now})
                self._complete_if_ready(turn)
                return
            if kind == "AgentAudioDone":
                if turn is not None and turn.result is None and not turn.settled.is_set():
                    turn.audio_done = True
                    turn.audio_done_ms = self.elapsed()
                self.log("agent_audio_done", turn_id=turn_id)
                if turn is not None:
                    self._complete_if_ready(turn)
                return
            fatal_types = {"INVALID_SETTINGS", "FAILED_TO_THINK", "UNAUTHORIZED", "AUTHENTICATION_FAILED"}
            if "ERROR" in kind.upper() or "FAILED" in kind.upper() or kind.upper() in fatal_types:
                raw_code = getattr(message, "code", None)
                raw_description = getattr(message, "description", None)
                code = str(raw_code)[:200] if isinstance(raw_code, str) and raw_code else kind
                description = self.sanitize(raw_description, limit=1200) if isinstance(raw_description, str) else None
                self.log(
                    "provider_error", turn_id=turn_id, event_type=str(kind)[:100],
                    code=code, description=description,
                )
                self.fail(code)
                return
            if "WARNING" in kind.upper():
                self.log("provider_warning", turn_id=turn_id, code=kind[:100])
                return
            self.log("ignored_protocol_event", type=kind[:100])
        except Exception as error:
            self.log("callback_error", type=type(error).__name__)
            self.fail(f"callback_{type(error).__name__}")

    def clear_secrets(self) -> None:
        self._secrets = ()


def prepare_turns(turns: list[TurnState], capture: SessionCapture) -> None:
    for turn in turns:
        raw = turn.fixture_path.read_bytes()
        turn.fixture_sha256 = hashlib.sha256(raw).hexdigest()
        turn.fixture_mp3_bytes = len(raw)
        pcm = pcm_from_mp3(turn.fixture_path)
        if len(pcm) % 2 or not pcm:
            raise ValueError(f"input converted to empty or invalid PCM for {turn.turn_id}")
        turn.pcm = pcm
        turn.fixture_audio_ms = round(len(pcm) * 1000 / BYTES_PER_SECOND)
        capture.log(
            "input_decoded", turn_id=turn.turn_id, pcm_bytes=len(pcm),
            fixture_bytes=len(raw), fixture_sha256=turn.fixture_sha256,
        )


def build_turn_report(turn: TurnState) -> dict:
    output = []
    latency = None
    if turn.result is not None:
        result = dict(turn.result)
        if turn.final_ms is not None and turn.input_end_ms is not None:
            latency = round(max(0.0, (turn.final_ms - turn.input_end_ms) / 1000.0), 3)
            result["response_completion_delta_from_input_end_seconds"] = latency
        output.append(result)
    return {
        "turn_index": turn.index,
        "turn_id": turn.turn_id,
        "probe_type": turn.probe_type,
        "status": turn.status,
        "fixture": {
            "file": turn.fixture_rel,
            "sha256": turn.fixture_sha256,
            "mp3_bytes": turn.fixture_mp3_bytes,
            "audio_ms": turn.fixture_audio_ms,
            "text_for_offline_review": turn.fixture_text,
        },
        "user_transcript_events": list(turn.user_messages),
        "user_transcript": " ".join(item["text"].strip() for item in turn.user_messages if item["text"].strip()).strip(),
        "assistant_transcript_events": list(turn.assistant_parts),
        "assistant_transcript": turn.result["transcript"] if turn.result else None,
        "timeline": {
            "turn_started_ms": turn.started_ms,
            "input_bytes": turn.input_bytes,
            "input_audio_ms": round(turn.input_bytes * 1000 / BYTES_PER_SECOND),
            "input_stop_reason": turn.input_stop_reason,
            "input_end_ms": turn.input_end_ms,
            "silence_bytes": turn.silence_bytes,
            "silence_ms": round(turn.silence_bytes * 1000 / BYTES_PER_SECOND),
            "silence_stop_reason": turn.silence_stop_reason,
            "first_assistant_text_ms": turn.first_text_ms,
            "first_assistant_audio_ms": turn.first_audio_ms,
            "agent_audio_done_ms": turn.audio_done_ms,
            "assistant_final_ms": turn.final_ms,
            "response_completion_delta_from_input_end_seconds": latency,
        },
        "output": output,
        "failure": turn.failure,
    }


def main() -> int:
    from deepgram import DeepgramClient
    from deepgram.core.events import EventType

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--max-session-seconds", type=float, default=DEFAULT_MAX_SESSION_SECONDS)
    parser.add_argument("--per-turn-timeout", type=float, default=DEFAULT_PER_TURN_TIMEOUT)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    for name, value in (
        ("max-session-seconds", args.max_session_seconds),
        ("per-turn-timeout", args.per_turn_timeout),
    ):
        if not math.isfinite(value) or value <= 0:
            parser.error(f"{name} must be positive and finite")
    key = configured_key()
    if not key:
        raise ValueError("Deepgram credential missing; use protected backend configuration")
    scenario = load_scenario(args.scenario)
    output = (args.output or ROOT / "runs" / f"session-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}").resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("output must be empty or new")
    output.mkdir(parents=True, exist_ok=False)
    turns = [TurnState(index + 1, plan) for index, plan in enumerate(scenario["turns"])]
    capture = SessionCapture(output, turns, secrets=(key,))
    provider = {"stt": "nova-3", "llm": "gpt-4o-mini", "tts": "aura-2-thalia-en"}
    status = "incomplete"
    error = None
    transport_error = None
    phase = "input_decoding"
    listener = None
    try:
        capture.log("local_stage", stage=phase)
        prepare_turns(turns, capture)
        phase = "connection"
        capture.log("local_stage", stage=phase)
        with DeepgramClient(api_key=key).agent.v1.connect() as connection:
            connection.on(EventType.MESSAGE, capture.on_message)
            listener = threading.Thread(target=connection.start_listening, daemon=True)
            listener.start()
            session_started = time.perf_counter()
            deadline = session_started + args.max_session_seconds
            phase = "applying_settings"
            capture.log("local_stage", stage=phase)
            connection.send_settings(settings(prompt=SESSION_PROMPT))
            settings_deadline = min(deadline, time.perf_counter() + 20.0)
            while not capture.ready.is_set() and not capture.failed.is_set():
                wait_left = settings_deadline - time.perf_counter()
                if wait_left <= 0:
                    break
                capture.ready.wait(min(0.1, wait_left))
            if capture.failed.is_set():
                raise RuntimeError("provider_settings_rejected")
            if not capture.ready.is_set():
                if time.perf_counter() >= deadline:
                    raise TimeoutError("session_deadline_waiting_for_SettingsApplied")
                raise TimeoutError("timeout_waiting_for_SettingsApplied")
            print(f"SettingsApplied received; streaming {len(turns)} scripted learner turns sequentially.", flush=True)
            for index, turn in enumerate(turns):
                if capture.failed.is_set():
                    break
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    error = "session_deadline_before_next_turn"
                    capture.log("session_deadline_reached", turn_id=turn.turn_id)
                    break
                capture.begin_turn(index)
                phase = f"streaming_turn_{index + 1}"
                capture.log("local_stage", stage=phase, turn_id=turn.turn_id)
                sent_input, input_stop_reason = stream_pcm_paced(connection, turn.pcm, turn.settled)
                input_end = time.perf_counter()
                turn.input_bytes = sent_input
                turn.input_stop_reason = input_stop_reason
                turn.input_end_ms = capture.elapsed()
                capture.log(
                    "input_streamed", turn_id=turn.turn_id, bytes=sent_input,
                    audio_ms=round(sent_input * 1000 / BYTES_PER_SECOND),
                    stop_reason=input_stop_reason,
                )
                session_bound = False
                if not turn.settled.is_set():
                    phase = f"awaiting_turn_{index + 1}"
                    capture.log("local_stage", stage=phase, turn_id=turn.turn_id)
                    remaining = deadline - time.perf_counter()
                    session_bound = remaining <= args.per_turn_timeout
                    wait_seconds = max(0.0, min(args.per_turn_timeout, remaining))
                    silence_progress = [0]
                    silence_bytes = 0
                    silence_stop_reason = "not_started"
                    try:
                        silence_bytes, silence_stop_reason = stream_silence_paced(
                            connection, turn.settled, wait_seconds, silence_progress
                        )
                    finally:
                        if silence_bytes == 0 and silence_progress[0]:
                            silence_bytes = silence_progress[0]
                        if silence_stop_reason == "not_started":
                            silence_stop_reason = "transport_error"
                        turn.silence_bytes = silence_bytes
                        turn.silence_stop_reason = silence_stop_reason
                        capture.log(
                            "silence_stream_stopped", turn_id=turn.turn_id, bytes=silence_bytes,
                            audio_ms=round(silence_bytes * 1000 / BYTES_PER_SECOND),
                            stop_reason=silence_stop_reason,
                        )
                if capture.failed.is_set():
                    break
                if turn.result is None:
                    if session_bound or time.perf_counter() >= deadline:
                        reason = "session_deadline_before_assistant_completion"
                    else:
                        reason = "turn_timeout_before_assistant_completion"
                    turn.status = "incomplete"
                    turn.failure = reason
                    capture.log("turn_incomplete", turn_id=turn.turn_id, reason=reason)
                    error = reason
                    break
                turn.status = "completed"
                capture.log(
                    "turn_completed", turn_id=turn.turn_id,
                    transcript_chars=len(turn.result["transcript"]),
                )
            if listener is not None:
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

    for turn in turns:
        if turn.result is not None:
            turn.status = "completed"
        elif turn.status == "in_progress":
            turn.status = "incomplete"
            if turn.failure is None:
                turn.failure = capture.failure or error or "session_stopped_before_completion"
    if status not in ("interrupted", "failed"):
        if capture.failed.is_set():
            status = "failed"
            error = capture.failure or error or "provider_error"
        elif all(turn.status == "completed" for turn in turns):
            status = "completed_real_voice_agent_session"
        else:
            status = "incomplete"
            error = error or "incomplete_before_all_turns"

    recall_facts = []
    for turn in turns:
        facts = turn.metadata.get("recall_facts")
        if isinstance(facts, list):
            recall_facts.extend(fact for fact in facts if isinstance(fact, str))
    report = {
        "schema_version": "0.2",
        "provider": "deepgram-sdk",
        "sdk_version": "7.24.0",
        "role": "short_scripted_multi_turn_voice_agent_smoke_not_endurance_or_pedagogy_claim",
        "status": status,
        "scenario": {
            "scenario_id": scenario["scenario_id"],
            "role": scenario["role"],
            "language": scenario["language"],
            "target_duration_seconds": scenario["target_duration_seconds"],
            "objectives": scenario["objectives"],
            "source_artifact": scenario["source_artifact"],
            "fixture_only": True,
            "audio_input_origin": "prerecorded_synthetic_edge_tts_fixtures_not_real_learner_recordings",
            "runner_semantics": "sequential scripted turns on one connection; each clip starts only after the prior AgentAudioDone; at_seconds is nominal",
            "system_prompt": SESSION_PROMPT,
        },
        "requested_models": provider,
        "audio_constraints": {
            "sample_rate": OUTPUT_RATE, "channels": 1,
            "encoding": "linear16", "container": "none",
        },
        "session_limits": {
            "max_session_seconds": args.max_session_seconds,
            "per_turn_timeout_seconds": args.per_turn_timeout,
            "capture_elapsed_ms": capture.elapsed(),
        },
        "planned_turns": len(turns),
        "completed_turns": sum(1 for turn in turns if turn.status == "completed"),
        "recall_facts_for_manual_review": recall_facts,
        "turns": [build_turn_report(turn) for turn in turns],
        "events": capture.events,
        "error": capture.failure or error,
        "transport_error": transport_error,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "credential_recorded": False,
        "notes": [
            "SettingsApplied and the single provider connection are required; there is no mock fallback in a live run.",
            "Each prerecorded learner clip is decoded to mono 24 kHz PCM and streamed at real-time pace, then zero-amplitude PCM keeps the input open while awaiting that turn's assistant completion.",
            "A new scripted clip starts only after the prior turn's AgentAudioDone and final transcript capture; this is not natural open-ended turn-taking or a barge-in test.",
            "Streamed zero-amplitude PCM is synthetic open-input silence, not learner speech or teaching time.",
            "AgentAudioDone means server audio completion, not verified human hearing or learning.",
            "The scenario tests one repetition request, one scope correction, and one direct recall question in a single short session; no automatic pedagogy, patience, memory, or endurance score is claimed.",
            "No automatic retry is performed; a timeout or provider failure ends the bounded session.",
        ],
    }
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": status,
        "error": capture.failure or error,
        "report": str(output / "report.json"),
        "planned_turns": len(turns),
        "completed_turns": report["completed_turns"],
        "credential_recorded": False,
    }, indent=2, ensure_ascii=False))
    capture.clear_secrets()
    if status == "completed_real_voice_agent_session":
        return 0
    return 130 if status == "interrupted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
