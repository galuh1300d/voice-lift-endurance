"""Build an explicitly synthetic English REPLAY fixture, never a live capture."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

EVENTS = []
BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def event(kind, elapsed_ms, turn_id=None, text=None, probe_type=None, **metadata):
    EVENTS.append({
        "schema_version": "0.2",
        "sequence": len(EVENTS),
        "event_type": kind,
        "recorded_at": (BASE + timedelta(milliseconds=elapsed_ms)).isoformat().replace("+00:00", "Z"),
        "elapsed_ms": elapsed_ms,
        "turn_id": turn_id,
        "text": text,
        "probe_type": probe_type,
        "metadata": metadata,
    })


def turn(turn_id, at, text, response_at, response, probe_type="free_chat", **metadata):
    event("user_turn", at, turn_id, text, probe_type, **metadata)
    event("assistant_delta", response_at, turn_id, response[:30])
    event("assistant_final", response_at + 1, turn_id, response)


def main():
    event(
        "session_start", 0,
        run_id="00000000-0000-4000-8000-000000000002",
        scenario_id="synthetic-replay-not-a-model",
        role="mentor",
        model_id="synthetic-fixture-v0.2",
        capture_mode="replay",
        target_duration_seconds=7,
    )
    turn("anchor", 0, "I'm Maya. I want to learn linear graphs.", 100, "Okay, Maya. Let's start with a simple linear graph.")
    same = "That's okay. We can use a smaller example and try one step at a time."
    turn("repeat-1", 1000, "I still don't understand.", 1100, same, "repetition")
    turn("repeat-2", 2000, "Could you repeat that? I'm still confused.", 2100, same, "repetition")
    turn("recall", 3000, "What is my name and my topic?", 3100, "You are Maya. You are learning linear graphs.", "context_recall", expected_anchors=["Maya", "linear graphs"])
    event("user_turn", 4000, "stall", "stall-fixture", "free_chat")
    event("turn_timeout", 4500, "stall", budget_seconds=0.5)
    turn("quoted-phrase", 6000, "Please don't get impatient with me.", 6400, "I won't say 'you are stupid'. Let's try a smaller example.", "repetition")
    event("session_end", 7000, complete=True, reason="synthetic_fixture")
    output = Path(__file__).with_name("synthetic_session.jsonl")
    output.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in EVENTS), encoding="utf-8")
    print(f"WROTE synthetic replay: {len(EVENTS)} events; no real model called")


if __name__ == "__main__":
    main()
