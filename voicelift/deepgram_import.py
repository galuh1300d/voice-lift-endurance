"""Import Deepgram native multi-turn session reports as auditable captures.

The native runner and the VOICE-LIFT adapter protocol are different harnesses.
This importer preserves observed transcripts and timings from a real provider
session report, but marks the result as an imported live session: it is never a
completed VOICE-LIFT endurance target and never fabricates missing replies.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SUPPORTED_REPORT_SCHEMA = "0.2"
IMPORTED_CAPTURE_MODE = "imported_live_session"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _first_number(*values: Any) -> float | None:
    for value in values:
        number = _number(value)
        if number is not None:
            return number
    return None


def _milestone(report_events: list[Any], event_name: str, turn_id: str) -> float | None:
    for item in report_events:
        if isinstance(item, dict) and item.get("event") == event_name and item.get("turn_id") == turn_id:
            elapsed = _number(item.get("elapsed_ms"))
            if elapsed is not None:
                return elapsed
    return None


def _model_id(requested_models: Any) -> tuple[str, dict[str, str]]:
    if not isinstance(requested_models, dict):
        return "deepgram-configuration-unspecified", {}
    clean: dict[str, str] = {}
    for key in ("stt", "llm", "tts"):
        value = requested_models.get(key)
        if isinstance(value, str) and value.strip():
            clean[key] = value.strip()
    if not clean:
        return "deepgram-configuration-unspecified", {}
    ordered = [clean[key] for key in ("stt", "llm", "tts") if key in clean]
    return " -> ".join(ordered), clean


def _iso_at(start: datetime, elapsed_ms: float) -> str:
    instant = start + timedelta(milliseconds=elapsed_ms)
    return instant.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _event(
    event_type: str,
    elapsed_ms: float,
    *,
    turn_id: str | None = None,
    text: str | None = None,
    probe_type: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": "0.2",
        "sequence": -1,
        "event_type": event_type,
        "recorded_at": "",
        "elapsed_ms": elapsed_ms,
        "turn_id": turn_id,
        "text": text,
        "probe_type": probe_type,
        "metadata": metadata or {},
    }


def _turn_final_ms(
    turn: dict[str, Any], report_events: list[Any], turn_id: str, started: float
) -> float:
    timeline = turn.get("timeline") if isinstance(turn.get("timeline"), dict) else {}
    transcript_events = turn.get("assistant_transcript_events")
    last_transcript = None
    if isinstance(transcript_events, list):
        for item in transcript_events:
            if isinstance(item, dict):
                elapsed = _number(item.get("elapsed_ms"))
                if elapsed is not None and elapsed >= started:
                    last_transcript = elapsed
    value = _first_number(
        timeline.get("assistant_final_ms"),
        last_transcript if turn.get("assistant_transcript") else None,
        timeline.get("turn_failed_ms"),
        timeline.get("turn_end_ms"),
        timeline.get("input_end_ms"),
        _milestone(report_events, "turn_failed", turn_id),
        _milestone(report_events, "turn_completed", turn_id),
        started,
    )
    assert value is not None
    return value


def _audio_metadata(output: Any) -> dict[str, Any]:
    if not isinstance(output, list) or not output or not isinstance(output[0], dict):
        return {}
    item = output[0]
    metadata: dict[str, Any] = {}
    if isinstance(item.get("audio_file"), str):
        metadata["file_name"] = Path(item["audio_file"]).name
    if isinstance(item.get("audio_sha256"), str):
        metadata["sha256"] = item["audio_sha256"]
    audio_format = item.get("audio_format")
    if isinstance(audio_format, dict):
        duration = _number(audio_format.get("duration_seconds"))
        if duration is not None:
            metadata["duration_ms"] = round(duration * 1000, 3)
        codec = audio_format.get("codec")
        if isinstance(codec, str):
            metadata["codec"] = codec
    if isinstance(item.get("provider_audio_done"), bool):
        metadata["provider_audio_done"] = item["provider_audio_done"]
    return {"audio": metadata} if metadata else {}


def _source_events_file(report_path: Path, report: dict[str, Any]) -> dict[str, Any] | None:
    sibling = report_path.with_name("events.jsonl")
    if not sibling.is_file():
        return None
    source_rows = 0
    for line_number, line in enumerate(sibling.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip():
            raise ValueError(f"{sibling.name}: line {line_number} is blank")
        try:
            json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{sibling.name}: line {line_number}: invalid JSON") from error
        source_rows += 1
    report_events = report.get("events")
    if isinstance(report_events, list) and source_rows != len(report_events):
        raise ValueError(
            f"{sibling.name}: {source_rows} events do not match report events ({len(report_events)})"
        )
    return {"file_name": sibling.name, "sha256": _sha256(sibling), "event_count": source_rows}


def _scenario_hash(scenario: dict[str, Any]) -> str:
    canonical = json.dumps(scenario, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def convert_deepgram_session_report(report_path: str | Path, output_path: str | Path) -> Path:
    """Convert one Deepgram multi-turn ``report.json`` to a v0.2 capture + manifest.

    Returns the manifest path. Refuses to overwrite an existing capture or
    manifest. Unanswered turns are preserved as errors, never filled in.
    """

    source = Path(report_path).resolve()
    report_bytes = source.read_bytes()
    report_sha = hashlib.sha256(report_bytes).hexdigest()
    report = json.loads(report_bytes.decode("utf-8-sig"))
    if not isinstance(report, dict):
        raise ValueError("Deepgram report must be a JSON object")
    if report.get("provider") != "deepgram-sdk":
        raise ValueError("only deepgram-sdk reports can be imported")
    if report.get("credential_recorded") is True:
        raise ValueError("source report says credential_recorded; refusing to import")
    if report.get("schema_version") != SUPPORTED_REPORT_SCHEMA:
        raise ValueError(
            "only multi-turn Deepgram session reports (schema_version 0.2 with turns) are supported"
        )
    scenario = report.get("scenario")
    if not isinstance(scenario, dict):
        raise ValueError("Deepgram session report has no embedded scenario")
    turns = report.get("turns")
    if not isinstance(turns, list) or not turns:
        raise ValueError("Deepgram session report has no turns")
    scenario_id = scenario.get("scenario_id")
    role = scenario.get("role")
    target_seconds = _number(scenario.get("target_duration_seconds"))
    if not isinstance(scenario_id, str) or not scenario_id:
        raise ValueError("report scenario_id missing")
    if not isinstance(role, str) or not role:
        raise ValueError("report scenario role missing")
    if target_seconds is None or target_seconds <= 0:
        raise ValueError("report target_duration_seconds must be positive")
    limits = report.get("session_limits") if isinstance(report.get("session_limits"), dict) else {}
    capture_elapsed_ms = _number(limits.get("capture_elapsed_ms"))
    if capture_elapsed_ms is None or capture_elapsed_ms <= 0:
        raise ValueError("report session_limits.capture_elapsed_ms missing")
    recorded_at = report.get("recorded_at")
    if not isinstance(recorded_at, str):
        raise ValueError("report recorded_at missing")
    try:
        end_wall = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("report recorded_at is not ISO 8601") from error
    if end_wall.tzinfo is None:
        raise ValueError("report recorded_at needs a timezone")
    wall_start = end_wall.astimezone(timezone.utc) - timedelta(milliseconds=capture_elapsed_ms)

    events: list[dict[str, Any]] = []
    report_events = report.get("events") if isinstance(report.get("events"), list) else []
    run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://voice-lift.local/deepgram-session/{report_sha}"))
    model_id, clean_models = _model_id(report.get("requested_models"))
    status_value = report.get("status") if isinstance(report.get("status"), str) else "unspecified"
    scenario_turns = scenario.get("turns") if isinstance(scenario.get("turns"), list) else []
    scenario_metadata = {
        item.get("turn_id"): item.get("metadata", {})
        for item in scenario_turns
        if isinstance(item, dict) and isinstance(item.get("turn_id"), str)
    }
    planned_turns = report.get("planned_turns") if isinstance(report.get("planned_turns"), int) else len(turns)
    completed_turns = (
        report.get("completed_turns")
        if isinstance(report.get("completed_turns"), int)
        else sum(turn.get("status") == "completed" for turn in turns if isinstance(turn, dict))
    )
    events.append(_event(
        "session_start",
        0,
        metadata={
            "run_id": run_id,
            "scenario_id": scenario_id,
            "role": role,
            "model_id": model_id,
            "adapter_version": f"deepgram-native-session-runner+sdk-{report.get('sdk_version', 'unknown')}",
            "capture_mode": IMPORTED_CAPTURE_MODE,
            "target_duration_seconds": int(target_seconds) if target_seconds.is_integer() else target_seconds,
            "planned_turn_count": planned_turns,
            "completed_planned_turns": completed_turns,
            "imported": True,
            "source_format": "deepgram_voice_agent_session_report_v0.2",
            "source_report_sha256": report_sha,
            "source_status": status_value,
            "source_capture_elapsed_ms": capture_elapsed_ms,
        },
    ))

    user_audio_assets: list[dict[str, Any]] = []
    assistant_audio_count = 0
    for index, turn in enumerate(turns, start=1):
        if not isinstance(turn, dict):
            raise ValueError(f"turn {index}: report turn must be an object")
        turn_id = turn.get("turn_id")
        if not isinstance(turn_id, str) or not turn_id:
            raise ValueError(f"turn {index}: turn_id missing")
        timeline = turn.get("timeline") if isinstance(turn.get("timeline"), dict) else {}
        probe_type = turn.get("probe_type") if isinstance(turn.get("probe_type"), str) else None
        started = _first_number(
            timeline.get("turn_started_ms"),
            _milestone(report_events, "turn_started", turn_id),
        )
        if started is None:
            raise ValueError(f"{turn_id}: turn_started_ms missing")
        if started < 0:
            raise ValueError(f"{turn_id}: negative turn start")
        final_ms = _turn_final_ms(turn, report_events, turn_id, started)
        if final_ms < started:
            raise ValueError(f"{turn_id}: final time precedes turn start")
        if final_ms > capture_elapsed_ms:
            raise ValueError(f"{turn_id}: event time exceeds report capture elapsed")

        user_text = turn.get("user_transcript")
        fixture = turn.get("fixture") if isinstance(turn.get("fixture"), dict) else {}
        user_metadata: dict[str, Any] = {
            "source_turn_status": turn.get("status"),
            "transcript_observed": isinstance(user_text, str) and bool(user_text.strip()),
            "input_audio_ms": _number(timeline.get("input_audio_ms")),
            "input_stop_reason": timeline.get("input_stop_reason"),
            "source_turn_metadata": scenario_metadata.get(turn_id, {}),
        }
        if turn.get("failure") is not None:
            user_metadata["source_failure"] = str(turn.get("failure"))[:500]
        if isinstance(fixture.get("file"), str):
            file_name = Path(fixture["file"]).name
            user_metadata["fixture_file"] = file_name
            if isinstance(fixture.get("sha256"), str):
                user_metadata["fixture_sha256"] = fixture["sha256"]
            user_audio_assets.append({
                "turn_id": turn_id,
                "file_name": file_name,
                "sha256": fixture.get("sha256"),
            })
        user_text_clean = user_text if isinstance(user_text, str) and user_text.strip() else None
        if user_text_clean is None:
            if not isinstance(fixture.get("file"), str):
                raise ValueError(f"{turn_id}: no user transcript or fixture audio reference")
            user_metadata["audio_reference"] = Path(fixture["file"]).name
        events.append(_event(
            "user_turn",
            started,
            turn_id=turn_id,
            text=user_text_clean,
            probe_type=probe_type,
            metadata=user_metadata,
        ))

        assistant_text = turn.get("assistant_transcript")
        transcript_events = turn.get("assistant_transcript_events")
        delta_text = None
        delta_ms = None
        if isinstance(transcript_events, list):
            for item in transcript_events:
                if isinstance(item, dict):
                    elapsed = _number(item.get("elapsed_ms"))
                    if elapsed is not None:
                        delta_ms = elapsed
                        delta_text = item.get("text") if isinstance(item.get("text"), str) else None
                        break
        has_response = isinstance(assistant_text, str) and bool(assistant_text.strip())
        if has_response:
            if delta_ms is not None and started <= delta_ms <= final_ms:
                events.append(_event(
                    "assistant_delta",
                    delta_ms,
                    turn_id=turn_id,
                    text=delta_text,
                    metadata={"source_transcript_event_index": 0},
                ))
            final_metadata: dict[str, Any] = {
                "source_turn_status": turn.get("status"),
                "source_transcript_events": len(transcript_events) if isinstance(transcript_events, list) else 0,
            }
            delta_from_input = _number(timeline.get("response_completion_delta_from_input_end_seconds"))
            if delta_from_input is not None:
                final_metadata["response_completion_delta_from_input_end_seconds"] = delta_from_input
            audio = _audio_metadata(turn.get("output"))
            if audio:
                final_metadata.update(audio)
                if audio.get("audio", {}).get("sha256"):
                    assistant_audio_count += 1
            events.append(_event(
                "assistant_final",
                final_ms,
                turn_id=turn_id,
                text=assistant_text,
                metadata=final_metadata,
            ))
        else:
            failure_text = str(turn.get("failure")) if turn.get("failure") is not None else status_value
            events.append(_event(
                "adapter_error",
                final_ms,
                turn_id=turn_id,
                metadata={
                    "code": "imported_turn_without_assistant_transcript",
                    "source_turn_status": turn.get("status"),
                    "detail": failure_text[:500],
                },
            ))

    events.append(_event(
        "session_end",
        capture_elapsed_ms,
        metadata={
            "complete": False,
            "reason": "imported_provider_session_not_a_completed_endurance_target",
            "source_status": status_value,
            "source_planned_turns": planned_turns,
            "source_completed_turns": completed_turns,
            "source_capture_elapsed_ms": capture_elapsed_ms,
        },
    ))
    events.sort(key=lambda item: item["elapsed_ms"])
    for sequence, event in enumerate(events):
        event["sequence"] = sequence
        event["recorded_at"] = _iso_at(wall_start, float(event["elapsed_ms"]))

    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_path = output.with_suffix(".manifest.json")
    if output.exists() or manifest_path.exists():
        raise FileExistsError(f"refusing to overwrite {output if output.exists() else manifest_path}")
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        for event in events:
            handle.write(json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n")

    source_events = _source_events_file(source, report)
    per_turn_timeout = _number(limits.get("per_turn_timeout_seconds"))
    manifest = {
        "schema_version": "0.2",
        "run_id": run_id,
        "scenario_id": scenario_id,
        "scenario_sha256": _scenario_hash(scenario),
        "scenario_source": "embedded_in_provider_report",
        "capture_file": output.name,
        "capture_sha256": _sha256(output),
        "model_id": model_id,
        "requested_models": clean_models,
        "adapter_version": f"deepgram-native-session-runner+sdk-{report.get('sdk_version', 'unknown')}",
        "capture_mode": IMPORTED_CAPTURE_MODE,
        "completed_target": False,
        "termination_reason": "imported_provider_session_not_a_completed_endurance_target",
        "timeout_seconds": per_turn_timeout,
        "user_audio_assets": user_audio_assets,
        "input_audio_asset_count": len(user_audio_assets),
        "assistant_audio_artifact_count": assistant_audio_count,
        "source_report": {
            "file_name": source.name,
            "sha256": report_sha,
            "provider": report.get("provider"),
            "sdk_version": report.get("sdk_version"),
            "status": status_value,
            "recorded_at": recorded_at,
            "planned_turns": planned_turns,
            "completed_turns": completed_turns,
            "capture_elapsed_ms": capture_elapsed_ms,
        },
        "source_events": source_events,
        "credential_recorded": False,
        "notes": [
            "Converted from a Deepgram native runner report, not recorded by a VOICE-LIFT adapter subprocess.",
            "capture_mode imported_live_session never satisfies VOICE-LIFT completed_target endurance criteria.",
            "Transcripts are preserved verbatim; missing replies become adapter errors, not invented text.",
            "Per-event recorded_at is computed deterministically from report.recorded_at minus capture_elapsed_ms.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest_path
