"""Fixture adapter for tests, not a Voice model or a real benchmark run."""

import json
import os
import sys
import time


def emit(kind: str, turn_id: str | None = None, text: str | None = None) -> None:
    sys.stdout.write(json.dumps({"type": kind, "turn_id": turn_id, "text": text}) + "\n")
    sys.stdout.flush()


def respond(turn_id: str, text: str) -> None:
    response = f"Fixture response for {turn_id}: {text}"
    emit("assistant_delta", turn_id, response[:30])
    time.sleep(0.001)
    emit("assistant_final", turn_id, response)


pending_late = None

for raw_line in sys.stdin:
    message = json.loads(raw_line)
    kind = message.get("type")
    if kind == "initialize":
        continue
    if kind == "close_session":
        # A provider may ignore a turn cancellation and deliver the old
        # response late. Emit it in a deterministic order after the normal
        # next-turn response, rather than relying on a one-second thread race.
        if pending_late is not None:
            respond(*pending_late)
        break
    if kind == "cancel":
        # Intentionally retain the old pending response for stale-ID testing.
        continue
    if kind != "user_turn":
        continue
    turn_id = message["turn_id"]
    text = message.get("text") or "[fixture audio turn; no real audio decoded]"
    time.sleep(int(os.environ.get("MOCK_DELAY_MS", "0")) / 1000)
    if "stall-fixture" in text:
        continue
    if "late-fixture" in text:
        pending_late = (turn_id, text)
        continue
    respond(turn_id, text)
