"""Transparent capture validation and endurance telemetry.

There is deliberately no automatic "patience" or "teaching quality" score.
Those constructs need rubric-based judgments; lexical signals merely select
candidates for review. A replay is never promoted to live endurance.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Sequence

EVENT_TYPES = {
    "session_start",
    "user_turn",
    "assistant_delta",
    "assistant_final",
    "turn_timeout",
    "adapter_error",
    "user_interrupt",
    "voice_activity",
    "session_end",
}

# Diagnostic search terms, not an emotion recognizer and not a verdict.
IMPATIENCE_PATTERNS = {
    "belittling": r"\b(kamu (?:bodoh|tolol|lambat)|you(?:'re| are) stupid)\b",
    "repetition_annoyance": r"\b(sudah (?:saya|aku|ku)bilang|how many times|i already told you)\b",
    "giving_up": r"\b(saya menyerah membantu|i give up helping you)\b",
}
MILLISECONDS_PER_HOUR = 3_600_000.0


def _event(event: dict[str, Any], index: int) -> None:
    if not isinstance(event, dict):
        raise ValueError(f"event {index}: expected a JSON object")
    required = {"schema_version", "sequence", "event_type", "recorded_at", "elapsed_ms"}
    missing = required.difference(event)
    if missing:
        raise ValueError(f"event {index}: missing {', '.join(sorted(missing))}")
    if event["schema_version"] != "0.2":
        raise ValueError(f"event {index}: unsupported schema_version")
    sequence = event["sequence"]
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence != index:
        raise ValueError(f"event {index}: sequence must be contiguous and start at zero")
    if event["event_type"] not in EVENT_TYPES:
        raise ValueError(f"event {index}: unknown event_type")
    timestamp = event["recorded_at"]
    if not isinstance(timestamp, str):
        raise ValueError(f"event {index}: recorded_at must be an ISO timestamp")
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"event {index}: invalid recorded_at") from error
    if parsed.tzinfo is None:
        raise ValueError(f"event {index}: recorded_at must contain a timezone")
    elapsed = event["elapsed_ms"]
    if (
        isinstance(elapsed, bool)
        or not isinstance(elapsed, (int, float))
        or not math.isfinite(elapsed)
        or elapsed < 0
    ):
        raise ValueError(f"event {index}: elapsed_ms must be finite and non-negative")
    metadata = event.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError(f"event {index}: metadata must be an object")
    if event["event_type"] in ("user_turn", "assistant_final"):
        if not isinstance(event.get("turn_id"), str) or not event["turn_id"]:
            raise ValueError(f"event {index}: turn_id is required for text/audio turns")
        if event["event_type"] == "assistant_final":
            if not isinstance(event.get("text"), str):
                raise ValueError(f"event {index}: a final response needs an audited transcript")
        elif not isinstance(event.get("text"), str) and not isinstance(
            metadata.get("audio_reference"), str
        ):
            raise ValueError(f"event {index}: user_turn needs text or a real audio_reference")


def validate_events(events: Sequence[dict[str, Any]]) -> None:
    """Check the chronological structure for file and in-memory captures."""

    if not events:
        raise ValueError("capture has no events")
    seen_start = False
    ended = False
    last_elapsed = -1.0
    user_turn_ids: set[str] = set()
    for index, event in enumerate(events):
        _event(event, index)
        if ended:
            raise ValueError(f"event {index}: no events are allowed after session_end")
        if event["event_type"] == "session_start":
            if index != 0 or seen_start:
                raise ValueError("capture must start with exactly one session_start")
            seen_start = True
        elif not seen_start:
            raise ValueError(f"event {index}: capture must start with session_start")
        if event["elapsed_ms"] < last_elapsed:
            raise ValueError(f"event {index}: elapsed_ms moved backwards")
        last_elapsed = event["elapsed_ms"]
        if event["event_type"] == "user_turn":
            if event["turn_id"] in user_turn_ids:
                raise ValueError(f"event {index}: duplicate user turn_id")
            user_turn_ids.add(event["turn_id"])
        if event["event_type"] == "session_end":
            ended = True


def load_events(path: str | Path) -> list[dict[str, Any]]:
    """Read and verify one JSON object per line, preserving missing evidence."""

    events: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise ValueError(f"line {line_number}: blank lines are not valid JSONL events")
            try:
                event = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"line {line_number}: invalid JSON") from error
            events.append(event)
    validate_events(events)
    return events


def percentile(values: Sequence[float], fraction: float) -> float | None:
    """Linearly interpolated percentile with an explicit empty-data result."""

    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _turn_effects(events: Sequence[dict[str, Any]]) -> dict[str, Any]:
    requests: dict[str, tuple[float, str | None]] = {}
    answered: set[str] = set()
    timed_out: set[str] = set()
    late_finals: list[str] = []
    latencies: list[float] = []
    finals: list[dict[str, Any]] = []
    orphan_finals: list[str] = []
    for event in events:
        turn_id = event.get("turn_id")
        kind = event["event_type"]
        if kind == "user_turn":
            requests[turn_id] = (float(event["elapsed_ms"]), event.get("probe_type"))
        elif kind == "turn_timeout" and turn_id in requests:
            timed_out.add(turn_id)
        elif kind == "assistant_final" and turn_id not in requests:
            orphan_finals.append(turn_id)
        elif kind == "assistant_final" and turn_id not in answered:
            answered.add(turn_id)
            latencies.append(float(event["elapsed_ms"]) - requests[turn_id][0])
            finals.append(event)
            if turn_id in timed_out:
                late_finals.append(turn_id)
    unresolved = [turn_id for turn_id in requests if turn_id not in answered and turn_id not in timed_out]
    return {
        "requests": requests,
        "answered": answered,
        "timed_out": timed_out,
        "late_finals": late_finals,
        "latencies_ms": latencies,
        "finals": finals,
        "orphan_finals": orphan_finals,
        "unresolved_turn_ids": unresolved,
        "turn_coverage_ratio": len(answered) / len(requests) if requests else None,
    }


def _latency(events: Sequence[dict[str, Any]], effects: dict[str, Any]) -> dict[str, Any]:
    requests = {turn_id: elapsed_ms for turn_id, (elapsed_ms, _) in effects["requests"].items()}
    by_turn: dict[str, list[float]] = defaultdict(list)
    for event in events:
        if event["event_type"] in ("assistant_delta", "assistant_final") and event.get("turn_id") in requests:
            by_turn[event["turn_id"]].append(float(event["elapsed_ms"]))
    measured = [
        min(by_turn[turn_id]) - requests[turn_id]
        for turn_id in by_turn
        if turn_id in effects["answered"]
    ]
    return {
        "kind": "capture first assistant delta/final; use voice_activity for mouth latency",
        "n_measured": len(measured),
        "p50_ms": percentile(measured, 0.5),
        "p95_ms": percentile(measured, 0.95),
        "max_ms": max(measured) if measured else None,
        "n_voice_activity_events": sum(event["event_type"] == "voice_activity" for event in events),
    }


def _candidate_reviews(effects: dict[str, Any]) -> dict[str, Any]:
    patience_turns = [
        turn_id for turn_id, (_, probe) in effects["requests"].items()
        if probe in {"repetition", "misconception"}
    ]
    lexical_flags = []
    repeats = []
    previous_by_probe: dict[str | None, tuple[str, set[str]]] = {}
    for final in effects["finals"]:
        text = final.get("text", "")
        for name, pattern in IMPATIENCE_PATTERNS.items():
            match = re.search(pattern, text.casefold(), flags=re.IGNORECASE)
            if match:
                lexical_flags.append(
                    {"turn_id": final["turn_id"], "signal": name, "matched_phrase": match.group(0)}
                )
        normalized = " ".join(re.findall(r"\w+", text.casefold(), flags=re.UNICODE))
        probe = effects["requests"].get(final["turn_id"], (0, None))[1]
        words = set(normalized.split())
        previous = previous_by_probe.get(probe)
        if previous and len(normalized) >= 40 and words and previous[1]:
            similarity = len(words & previous[1]) / len(words | previous[1])
            if similarity >= 0.9:
                repeats.append(
                    {
                        "previous_turn_id": previous[0],
                        "turn_id": final["turn_id"],
                        "probe_type": probe,
                        "jaccard_similarity": similarity,
                    }
                )
        previous_by_probe[probe] = (final["turn_id"], words)
    return {
        "n_patience_probes": len(patience_turns),
        "impatience_lexical_candidates": lexical_flags,
        "possible_duplicate_response_pairs": repeats,
        "automatic_patience_score": None,
        "review_status": "rubric transcript judging required; lexical matches are not verdicts",
    }


def _context_probes(events: Sequence[dict[str, Any]], effects: dict[str, Any]) -> dict[str, Any]:
    final_text = {event["turn_id"]: event.get("text", "").casefold() for event in effects["finals"]}
    result = []
    for event in events:
        if event["event_type"] != "user_turn" or event.get("probe_type") != "context_recall":
            continue
        turn_id = event["turn_id"]
        anchors = event.get("metadata", {}).get("expected_anchors")
        if not isinstance(anchors, list) or not all(isinstance(anchor, str) and anchor for anchor in anchors):
            result.append({"turn_id": turn_id, "status": "missing_expectation_metadata"})
            continue
        response = final_text.get(turn_id)
        result.append(
            {
                "turn_id": turn_id,
                "status": "literal_anchor_candidates_only",
                "n_anchors": len(anchors),
                "n_present": sum(anchor.casefold() in response for anchor in anchors) if response is not None else None,
                "note": "does not prove memory; inspect transcript for semantic correctness and leakage",
            }
        )
    return {"probes": result, "automatic_memory_score": None}


def _windows(effects: dict[str, Any]) -> dict[str, Any]:
    finals = sorted(effects["finals"], key=lambda event: event["elapsed_ms"])
    by_hour: dict[int, dict[str, Any]] = defaultdict(
        lambda: {"responses": 0, "response_latencies_ms": []}
    )
    latency_by_turn = {
        event["turn_id"]: float(event["elapsed_ms"]) - effects["requests"][event["turn_id"]][0]
        for event in finals
    }
    for event in finals:
        hour = int(float(event["elapsed_ms"]) // MILLISECONDS_PER_HOUR)
        by_hour[hour]["responses"] += 1
        by_hour[hour]["response_latencies_ms"].append(latency_by_turn[event["turn_id"]])
    hourly = [
        {
            "hour_index": hour,
            "responses": values["responses"],
            "p50_response_latency_ms": percentile(values["response_latencies_ms"], 0.5),
            "production_rate_is_not_teaching_quality": True,
        }
        for hour, values in sorted(by_hour.items())
    ]
    if len(finals) < 2:
        return {"by_hour": hourly, "early_late": None, "minimum_note": "at least two final responses required"}
    width = max(1, len(finals) // 4)
    early, late = finals[:width], finals[-width:]
    early_latency = median(latency_by_turn[event["turn_id"]] for event in early)
    late_latency = median(latency_by_turn[event["turn_id"]] for event in late)
    early_length = median(len(event.get("text", "")) for event in early)
    late_length = median(len(event.get("text", "")) for event in late)
    return {
        "by_hour": hourly,
        "early_late": {
            "n_early": len(early),
            "n_late": len(late),
            "early_median_latency_ms": early_latency,
            "late_median_latency_ms": late_latency,
            "late_minus_early_latency_ms": late_latency - early_latency,
            "early_median_response_characters": early_length,
            "late_median_response_characters": late_length,
            "warning": "descriptive only; different scheduled probes confound time degradation",
        },
    }


def analyze_events(
    events: Sequence[dict[str, Any]], capture_path: str | Path | None = None
) -> dict[str, Any]:
    if not events:
        raise ValueError("capture has no events")
    validate_events(events)
    start = events[0]
    metadata = start.get("metadata", {})
    target_seconds = metadata.get("target_duration_seconds")
    captured_seconds = max(float(event["elapsed_ms"]) for event in events) / 1000
    effects = _turn_effects(events)
    return {
        "benchmark": "VOICE-LIFT Endurance v0.3",
        "session": {
            "scenario_id": metadata.get("scenario_id"),
            "role": metadata.get("role"),
            "model_id": metadata.get("model_id"),
            "capture_mode": metadata.get("capture_mode", "unspecified"),
            "target_duration_seconds": target_seconds,
            "captured_duration_seconds": captured_seconds,
            "observed_target_ratio": min(captured_seconds / target_seconds, 1.0)
            if isinstance(target_seconds, (int, float)) and target_seconds > 0
            else None,
            "completed_target": bool(
                metadata.get("capture_mode") == "live"
                and isinstance(target_seconds, (int, float))
                and captured_seconds >= target_seconds
                and events[-1].get("metadata", {}).get("complete") is True
            ),
        },
        "integrity": {
            "event_count": len(events),
            "sequence_validated": True,
            "monotonic_elapsed_validated": True,
            "capture_sha256": hashlib.sha256(Path(capture_path).read_bytes()).hexdigest()
            if capture_path is not None
            else None,
        },
        "turns": {
            "user_turns": len(effects["requests"]),
            "completed_responses": len(effects["answered"]),
            "timeouts": len(effects["timed_out"]),
            "late_responses_after_timeout": effects["late_finals"],
            "unresolved_turn_ids": effects["unresolved_turn_ids"],
            "orphan_response_turn_ids": effects["orphan_finals"],
            "response_coverage_ratio": effects["turn_coverage_ratio"],
            "adapter_error_events": sum(event["event_type"] == "adapter_error" for event in events),
            "requested_interrupts": sum(
                event["event_type"] == "user_turn"
                and bool(event.get("metadata", {}).get("interrupt_turn_id"))
                for event in events
            ),
            "playback_interrupted_confirmed": sum(
                event["event_type"] == "user_interrupt"
                and event.get("metadata", {}).get("playback_interrupted") is True
                for event in events
            ),
            "unconfirmed_interrupt_events": sum(
                event["event_type"] == "user_interrupt"
                and event.get("metadata", {}).get("playback_interrupted") is not True
                for event in events
            ),
        },
        "latency": _latency(events, effects),
        "conversation": {
            "probe_type_counts": {
                probe: sum(event.get("probe_type") == probe for event in events if event["event_type"] == "user_turn")
                for probe in sorted({event.get("probe_type") for event in events if event.get("probe_type")})
            },
            "windows": _windows(effects),
        },
        "patience_review_candidates": _candidate_reviews(effects),
        "context_recall_candidates": _context_probes(events, effects),
        "non_inferential_dimensions": {
            "teaching_quality": None,
            "conversation_comfort": None,
            "motivational_appropriateness": None,
            "role_fidelity": None,
            "required_evidence": "versioned scenario rubric, transcript/audio judgments, and evaluator calibration",
        },
    }
