"""Live JSONL adapter capture for vendor-neutral Voice AI endurance tests.

The adapter owns provider transport, real audio playback/capture, and VAD.
This recorder owns monotonic event timing, durable traces, turn timeouts, and
session completion. No bundled adapter is connected to a commercial provider.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import shlex
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROLES = {"teacher_classroom", "lecturer", "mentor", "motivator", "long_conversation"}
EVENT_TYPES = {
    "assistant_delta", "assistant_final", "turn_timeout", "adapter_error",
    "user_interrupt", "voice_activity",
}
MAX_OUTPUT_LINE_BYTES = 4 * 1024 * 1024


def _split_command(command: str) -> list[str]:
    """Parse the trusted adapter command using the operating system's rules."""

    if os.name != "nt":
        return shlex.split(command)
    # shlex(posix=False) retains surrounding quotes on Windows. The native
    # parser handles paths such as C:\Users\First Last\adapter.py correctly.
    import ctypes
    from ctypes import wintypes

    convert = ctypes.windll.shell32.CommandLineToArgvW
    convert.argtypes = [wintypes.LPWSTR, ctypes.POINTER(ctypes.c_int)]
    convert.restype = ctypes.POINTER(wintypes.LPWSTR)
    free = ctypes.windll.kernel32.LocalFree
    free.argtypes = [wintypes.HLOCAL]
    count = ctypes.c_int()
    pointer = convert(command, ctypes.byref(count))
    if not pointer:
        raise ctypes.WinError()
    try:
        return [pointer[index] for index in range(count.value)]
    finally:
        free(pointer)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_scenario(path: str | Path) -> dict[str, Any]:
    source = Path(path).resolve()
    scenario = json.loads(source.read_text(encoding="utf-8-sig"))
    required = {
        "scenario_version", "scenario_id", "role", "language",
        "target_duration_seconds", "objectives", "turns",
    }
    missing = required.difference(scenario)
    if missing:
        raise ValueError(f"scenario missing: {', '.join(sorted(missing))}")
    if scenario["scenario_version"] != "0.2" or scenario["role"] not in ROLES:
        raise ValueError("unsupported scenario_version or role")
    duration = scenario["target_duration_seconds"]
    if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
        raise ValueError("target_duration_seconds must be a positive integer")
    objectives = scenario["objectives"]
    if not isinstance(objectives, list) or not objectives or not all(
        isinstance(value, str) and value for value in objectives
    ):
        raise ValueError("objectives must be nonempty strings")
    turns = scenario["turns"]
    if not isinstance(turns, list) or not turns:
        raise ValueError("scenario must include turns")
    previous = -1.0
    ids: set[str] = set()
    for turn in turns:
        for field in ("turn_id", "at_seconds", "probe_type"):
            if field not in turn:
                raise ValueError(f"turn missing {field}")
        turn_id, probe = turn["turn_id"], turn["probe_type"]
        if not isinstance(turn_id, str) or not turn_id or turn_id in ids:
            raise ValueError("turn_id must be unique strings")
        ids.add(turn_id)
        if not isinstance(probe, str) or not probe:
            raise ValueError("probe_type must be a nonempty string")
        at = turn["at_seconds"]
        if isinstance(at, bool) or not isinstance(at, (float, int)) or not math.isfinite(at):
            raise ValueError(f"{turn_id}: at_seconds must be finite")
        if not previous <= at <= duration:
            raise ValueError(f"{turn_id}: turn times must be ordered and within target duration")
        previous = at
        text, audio = turn.get("text"), turn.get("audio_path")
        metadata = turn.get("metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError(f"{turn_id}: metadata must be an object")
        interrupt_target = metadata.get("interrupt_turn_id")
        if interrupt_target is not None and (
            not isinstance(interrupt_target, str)
            or interrupt_target not in ids
            or interrupt_target == turn_id
        ):
            raise ValueError(f"{turn_id}: interrupt_turn_id must name an earlier turn")
        if (text is None or not isinstance(text, str)) and not isinstance(audio, str):
            raise ValueError(f"{turn_id}: provide text or a real audio_path")
        if audio is not None:
            if not isinstance(audio, str) or not audio:
                raise ValueError(f"{turn_id}: audio_path must be nonempty")
            audio_path = Path(audio)
            if not audio_path.is_absolute():
                audio_path = source.parent / audio_path
            if not audio_path.is_file():
                raise FileNotFoundError(f"{turn_id}: missing audio {audio_path}")
            turn["audio_path"] = str(audio_path.resolve())
    return scenario


class SessionWriter:
    def __init__(self, path: Path, loop_time: float) -> None:
        self.path = path
        self.handle = path.open("x", encoding="utf-8", newline="\n")
        self.started_at = loop_time
        self.sequence = 0

    def elapsed_ms(self, now: float) -> float:
        return round(max(0.0, now - self.started_at) * 1000, 3)

    def write(
        self,
        event_type: str,
        now: float,
        turn_id: str | None = None,
        text: str | None = None,
        probe_type: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        event = {
            "schema_version": "0.2",
            "sequence": self.sequence,
            "event_type": event_type,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "elapsed_ms": self.elapsed_ms(now),
            "turn_id": turn_id,
            "text": text,
            "probe_type": probe_type,
            "metadata": metadata or {},
        }
        self.handle.write(json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n")
        self.handle.flush()
        self.sequence += 1

    def close(self) -> None:
        self.handle.close()


async def _send(
    process: asyncio.subprocess.Process,
    message: dict[str, Any],
    timeout_seconds: float = 5.0,
) -> None:
    if process.stdin is None:
        raise RuntimeError("adapter has no stdin")
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("write timeout must be positive")
    process.stdin.write(json.dumps(message, ensure_ascii=True, separators=(",", ":")).encode() + b"\n")
    await asyncio.wait_for(process.stdin.drain(), timeout=timeout_seconds)


def _audio_reference(message: dict[str, Any]) -> dict[str, Any] | None:
    """Keep a hash/reference; adapter saves audio bytes, recorder does not fetch URLs."""

    audio = message.get("audio")
    if not isinstance(audio, dict):
        return None
    raw_path = audio.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        return None
    path = Path(raw_path)
    if not path.is_file():
        return {"missing_reference": path.name}
    reference = {"file_name": path.name, "sha256": _digest(path)}
    if isinstance(audio.get("duration_ms"), (int, float)):
        reference["duration_ms"] = audio["duration_ms"]
    return reference


async def capture(
    scenario_path: str | Path,
    output_path: str | Path,
    adapter_command: str,
    model_id: str,
    adapter_version: str = "unspecified",
    timeout_seconds: float = 60.0,
    max_steps: int | None = None,
) -> Path:
    """Run one real-time capture. Interrupted/short runs remain marked incomplete."""

    scenario = load_scenario(scenario_path)
    if not model_id.strip():
        raise ValueError("model_id must name the model and version under test")
    if not adapter_command.strip():
        raise ValueError("adapter_command is required")
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    if max_steps is not None and max_steps < 1:
        raise ValueError("max_steps must be positive")
    maximum = min(max_steps, len(scenario["turns"])) if max_steps is not None else len(scenario["turns"])
    turns = scenario["turns"][:maximum]
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = output.with_suffix(".manifest.json")
    if manifest.exists():
        raise FileExistsError(f"refusing to overwrite {manifest}")
    run_id = str(uuid.uuid4())
    loop = asyncio.get_running_loop()
    recorder = SessionWriter(output, loop.time())
    process: asyncio.subprocess.Process | None = None
    tasks: list[asyncio.Task[None]] = []
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    completed = False
    reason = "incomplete"
    failure: Exception | None = None
    response_audio_count = 0
    scenarios_audio_count = sum(turn.get("audio_path") is not None for turn in turns)
    audio_assets = [
        {"turn_id": turn["turn_id"], "file_name": Path(turn["audio_path"]).name, "sha256": _digest(Path(turn["audio_path"]))}
        for turn in turns if turn.get("audio_path")
    ]

    async def pump() -> None:
        nonlocal response_audio_count
        assert process is not None and process.stdout is not None
        try:
            while True:
                line = await process.stdout.readline()
                if not line:
                    return
                try:
                    message = json.loads(line)
                    if not isinstance(message, dict):
                        raise ValueError("adapter event is not an object")
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                    recorder.write("adapter_error", loop.time(), metadata={"code": "invalid_adapter_json", "detail": str(error)[:200]})
                    continue
                kind = message.get("type")
                if kind not in EVENT_TYPES:
                    recorder.write("adapter_error", loop.time(), metadata={"code": "unsupported_adapter_event"})
                    continue
                if kind == "assistant_final" and not isinstance(message.get("turn_id"), str):
                    recorder.write("adapter_error", loop.time(), metadata={"code": "missing_final_turn_id"})
                    continue
                metadata = {}
                audio = _audio_reference(message)
                if audio is not None:
                    metadata["audio"] = audio
                    if "sha256" in audio:
                        response_audio_count += 1
                if isinstance(message.get("playback_interrupted"), bool):
                    metadata["playback_interrupted"] = message["playback_interrupted"]
                playback_ms = message.get("playback_duration_ms")
                if (
                    not isinstance(playback_ms, bool)
                    and isinstance(playback_ms, (int, float))
                    and math.isfinite(playback_ms)
                    and playback_ms >= 0
                ):
                    metadata["playback_duration_ms"] = playback_ms
                if kind == "adapter_error":
                    metadata["code"] = str(message.get("code", "adapter_reported_error"))[:100]
                if kind == "voice_activity":
                    metadata.update(message.get("timing") if isinstance(message.get("timing"), dict) else {})
                recorder.write(
                    kind,
                    loop.time(),
                    turn_id=message.get("turn_id") if isinstance(message.get("turn_id"), str) else None,
                    text=message.get("text") if isinstance(message.get("text"), str) else None,
                    metadata=metadata,
                )
                if kind == "assistant_final":
                    await queue.put(message["turn_id"])
        finally:
            await queue.put(None)

    async def stderr_pump() -> None:
        assert process is not None and process.stderr is not None
        while line := await process.stderr.readline():
            recorder.write("adapter_error", loop.time(), metadata={"code": "adapter_stderr", "detail": line.decode("utf-8", errors="replace")[:1000]})

    async def wait_until(target_seconds: float) -> None:
        while (remaining := target_seconds - recorder.elapsed_ms(loop.time()) / 1000) > 0:
            try:
                ready = await asyncio.wait_for(queue.get(), timeout=remaining)
            except asyncio.TimeoutError:
                return
            if ready is None:
                raise RuntimeError("adapter output closed before the planned session ended")

    try:
        command = _split_command(adapter_command)
        if not command:
            raise ValueError("adapter_command is empty")
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=MAX_OUTPUT_LINE_BYTES,
        )
        recorder.write("session_start", loop.time(), metadata={
            "run_id": run_id,
            "scenario_id": scenario["scenario_id"],
            "role": scenario["role"],
            "model_id": model_id,
            "adapter_version": adapter_version,
            "capture_mode": "live",
            "target_duration_seconds": scenario["target_duration_seconds"],
            "planned_turn_count": len(turns),
            "max_steps_truncated": max_steps is not None,
            "input_audio_asset_count": scenarios_audio_count,
        })
        await _send(process, {"type": "initialize", "run_id": run_id, "role": scenario["role"], "language": scenario["language"], "objectives": scenario["objectives"]})
        tasks = [asyncio.create_task(pump()), asyncio.create_task(stderr_pump())]
        for turn in turns:
            await wait_until(float(turn["at_seconds"]))
            event_metadata = {
                **turn.get("metadata", {}),
                "audio_reference": Path(turn["audio_path"]).name if turn.get("audio_path") else None,
                "scheduled_at_seconds": turn["at_seconds"],
            }
            recorder.write("user_turn", loop.time(), turn_id=turn["turn_id"], text=turn.get("text"), probe_type=turn["probe_type"], metadata=event_metadata)
            adapter_metadata = {
                key: value
                for key, value in turn.get("metadata", {}).items()
                if key not in {"expected_anchors", "reference_answer", "reference_rubric"}
            }
            outgoing = {"type": "user_turn", "turn_id": turn["turn_id"], "text": turn.get("text"), "metadata": adapter_metadata}
            if turn.get("audio_path"):
                path = Path(turn["audio_path"])
                outgoing["audio"] = {"path": str(path), "sha256": _digest(path)}
            interrupt_target = outgoing["metadata"].get("interrupt_turn_id")
            if interrupt_target:
                await _send(process, {"type": "interrupt", "turn_id": interrupt_target})
            await _send(process, outgoing)
            deadline = loop.time() + timeout_seconds
            try:
                while True:
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        raise asyncio.TimeoutError
                    ready = await asyncio.wait_for(queue.get(), timeout=remaining)
                    if ready is None:
                        raise RuntimeError("adapter closed output before responding")
                    if ready == turn["turn_id"]:
                        break
            except asyncio.TimeoutError:
                recorder.write("turn_timeout", loop.time(), turn_id=turn["turn_id"], metadata={"budget_seconds": timeout_seconds})
                with suppress(Exception):
                    await _send(process, {"type": "cancel", "turn_id": turn["turn_id"]})
        if max_steps is None:
            await wait_until(float(scenario["target_duration_seconds"]))
            completed = True
            reason = "planned_duration_observed"
        else:
            reason = "max_steps_smoke_capture"
    except asyncio.CancelledError:
        reason = "cancelled"
        raise
    except Exception as error:
        failure = error
        reason = type(error).__name__
        recorder.write("adapter_error", loop.time(), metadata={"code": reason, "detail": str(error)[:500]})
    finally:
        if process is not None:
            with suppress(Exception):
                await _send(process, {"type": "close_session", "run_id": run_id})
            if process.stdin is not None:
                with suppress(Exception):
                    process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), timeout=2)
            except asyncio.TimeoutError:
                process.kill()
                try:
                    await asyncio.wait_for(process.wait(), timeout=2)
                except asyncio.TimeoutError:
                    completed = False
                    reason = "process_wait_timeout_after_kill"
                    recorder.write("adapter_error", loop.time(), metadata={"code": reason})
            # Allow buffered final events to be written before canceling the
            # pumps. A stuck descendant still gets a bounded cancellation.
            for task in tasks:
                try:
                    await asyncio.wait_for(task, timeout=1.0)
                except (asyncio.TimeoutError, asyncio.CancelledError):
                    task.cancel()
                except Exception as error:
                    completed = False
                    reason = "stream_pump_failed"
                    recorder.write("adapter_error", loop.time(), metadata={"code": f"stream_pump_{type(error).__name__}"})
            for task in tasks:
                with suppress(asyncio.CancelledError):
                    await task
            recorder.write("session_end", loop.time(), metadata={"complete": completed, "reason": reason})
        recorder.close()
        manifest.write_text(json.dumps({
            "schema_version": "0.2",
            "run_id": run_id,
            "scenario_id": scenario["scenario_id"],
            "scenario_sha256": _digest(Path(scenario_path)),
            "capture_file": output.name,
            "capture_sha256": _digest(output),
            "model_id": model_id,
            "adapter_version": adapter_version,
            "capture_mode": "live",
            "completed_target": completed,
            "termination_reason": reason,
            "timeout_seconds": timeout_seconds,
            "user_audio_assets": audio_assets,
            "input_audio_asset_count": len(audio_assets),
            "assistant_audio_artifact_count": response_audio_count,
        }, indent=2, ensure_ascii=False), encoding="utf-8")
    if failure is not None:
        raise RuntimeError(f"capture failed; diagnostic manifest: {manifest}") from failure
    return manifest
