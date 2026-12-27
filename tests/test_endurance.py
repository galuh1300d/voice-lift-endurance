from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from voicelift.endurance import analyze_events, load_events
from voicelift.recorder import _send, _split_command, capture, load_scenario

ROOT = Path(__file__).resolve().parent.parent


def fixture_events():
    return load_events(ROOT / "examples/synthetic_session.jsonl")


class TelemetryTest(unittest.TestCase):
    def test_timeout_repeat_patience_and_recall_candidates(self):
        report = analyze_events(fixture_events())
        self.assertEqual(report["turns"]["user_turns"], 6)
        self.assertEqual(report["turns"]["completed_responses"], 5)
        self.assertEqual(report["turns"]["timeouts"], 1)
        self.assertFalse(report["session"]["completed_target"])
        self.assertEqual(report["session"]["capture_mode"], "replay")
        self.assertEqual(report["patience_review_candidates"]["n_patience_probes"], 3)
        self.assertEqual(len(report["patience_review_candidates"]["possible_duplicate_response_pairs"]), 1)
        self.assertEqual(len(report["patience_review_candidates"]["impatience_lexical_candidates"]), 1)
        self.assertIsNone(report["patience_review_candidates"]["automatic_patience_score"])
        self.assertEqual(report["context_recall_candidates"]["probes"][0]["n_present"], 2)
        self.assertIsNone(report["non_inferential_dimensions"]["teaching_quality"])
        self.assertEqual(report["latency"]["n_measured"], 5)
        self.assertGreater(report["latency"]["p95_ms"], report["latency"]["p50_ms"])

    def test_replay_is_never_live_endurance(self):
        events = fixture_events()
        events[0]["metadata"]["target_duration_seconds"] = 1
        report = analyze_events(events)
        self.assertGreaterEqual(report["session"]["captured_duration_seconds"], 1)
        self.assertFalse(report["session"]["completed_target"])

    def test_bad_sequence_and_order_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.jsonl"
            events = fixture_events()
            events[1]["sequence"] = 2
            path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sequence"):
                load_events(path)
            fixture = fixture_events()
            fixture[0]["elapsed_ms"] = 999999
            path.write_text("\n".join(json.dumps(event) for event in fixture), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "backwards"):
                load_events(path)

    def test_marathon_scenario_is_scheduled_not_completed(self):
        scenario = load_scenario(ROOT / "scenarios/mentor_marathon.json")
        self.assertEqual(scenario["target_duration_seconds"], 8 * 3600)
        self.assertEqual(scenario["role"], "mentor")
        self.assertEqual(len(scenario["turns"]), 8 * 13)
        self.assertEqual(sum(turn["probe_type"] == "context_recall" for turn in scenario["turns"]), 8)
        self.assertEqual(sum(turn["probe_type"] == "boundary" for turn in scenario["turns"]), 8)

    def test_quoted_adapter_paths_survive_platform_parser(self):
        if sys.platform != "win32":
            self.skipTest("native Windows quote handling")
        command = '"C:/Program Files/Python/python.exe" "C:/Users/example person/adapter.py"'
        self.assertEqual(_split_command(command), [
            "C:/Program Files/Python/python.exe", "C:/Users/example person/adapter.py"
        ])


class RecorderTest(unittest.IsolatedAsyncioTestCase):
    def write_scenario(self, folder: str, name: str, texts: list[str], target: int = 1) -> Path:
        path = Path(folder) / name
        path.write_text(json.dumps({
            "scenario_version": "0.2",
            "scenario_id": "smoke-not-endurance",
            "role": "mentor",
            "language": "id-ID",
            "target_duration_seconds": target,
            "objectives": ["test adapter plumbing only"],
            "turns": [
                {"turn_id": f"turn-{index}", "at_seconds": 0, "probe_type": "repetition", "text": text}
                for index, text in enumerate(texts)
            ],
        }), encoding="utf-8")
        return path

    def adapter_command(self) -> str:
        adapter = (ROOT / "examples/mock_adapter.py").resolve().as_posix()
        return f'"{sys.executable}" "{adapter}"'

    async def test_stdin_drain_is_bounded(self):
        class BlockedInput:
            written = None

            def write(self, data):
                self.written = data

            async def drain(self):
                await asyncio.Event().wait()

        stdin = BlockedInput()
        with self.assertRaises(asyncio.TimeoutError):
            await _send(SimpleNamespace(stdin=stdin), {"type": "fixture"}, timeout_seconds=0.01)
        self.assertEqual(json.loads(stdin.written), {"type": "fixture"})

    async def test_smoke_capture_is_valid_but_not_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            scenario = self.write_scenario(folder, "smoke.json", ["Jelaskan dengan pelan."])
            output = Path(folder) / "capture.jsonl"
            manifest = await capture(scenario, output, self.adapter_command(), "mock-fixture-v1", timeout_seconds=1, max_steps=1)
            self.assertFalse(json.loads(manifest.read_text(encoding="utf-8"))["completed_target"])
            events = load_events(output)
            self.assertEqual(events[-1]["event_type"], "session_end")
            report = analyze_events(events, output)
            self.assertEqual(report["turns"]["response_coverage_ratio"], 1)

    async def test_late_response_cannot_answer_new_turn(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"MOCK_DELAY_MS": "0"}):
            scenario = self.write_scenario(folder, "late.json", ["late-fixture", "Pertanyaan baru."])
            output = Path(folder) / "capture.jsonl"
            await capture(scenario, output, self.adapter_command(), "mock-fixture-v1", timeout_seconds=0.5, max_steps=2)
            events = load_events(output)
            report = analyze_events(events)
            self.assertEqual(report["turns"]["timeouts"], 1)
            self.assertEqual(report["turns"]["late_responses_after_timeout"], ["turn-0"])
            self.assertEqual(report["turns"]["completed_responses"], 2)
            self.assertEqual(report["turns"]["orphan_response_turn_ids"], [])
            final_events = [event for event in events if event["event_type"] == "assistant_final"]
            self.assertEqual([event["turn_id"] for event in final_events], ["turn-1", "turn-0"])
            self.assertLess(final_events[0]["sequence"], final_events[1]["sequence"])
            self.assertEqual(final_events[0]["text"], "Fixture response for turn-1: Pertanyaan baru.")
            self.assertEqual(final_events[1]["text"], "Fixture response for turn-0: late-fixture")

    async def test_timeout_is_recorded_not_imputed(self):
        with tempfile.TemporaryDirectory() as folder:
            scenario = self.write_scenario(folder, "timeout.json", ["stall-fixture"])
            output = Path(folder) / "capture.jsonl"
            await capture(scenario, output, self.adapter_command(), "mock-fixture-v1", timeout_seconds=0.01, max_steps=1)
            events = load_events(output)
            self.assertEqual(events[-1]["event_type"], "session_end")
            report = analyze_events(events)
            self.assertEqual(report["turns"]["timeouts"], 1)
            self.assertEqual(report["turns"]["response_coverage_ratio"], 0)
            self.assertIsNone(report["latency"]["p95_ms"])

    async def test_empty_scheduled_wait_is_not_an_adapter_error(self):
        with tempfile.TemporaryDirectory() as folder:
            first = self.write_scenario(folder, "base.json", ["Respond first."])
            scenario_data = json.loads(first.read_text(encoding="utf-8"))
            scenario_data["target_duration_seconds"] = 2
            scenario_data["turns"].append({
                "turn_id": "second", "at_seconds": 1,
                "probe_type": "free_chat", "text": "Respond later."
            })
            second = Path(folder) / "two-turn.json"
            second.write_text(json.dumps(scenario_data), encoding="utf-8")
            output = Path(folder) / "capture.jsonl"
            await capture(second, output, self.adapter_command(), "mock-fixture-v1", timeout_seconds=0.3)
            report = analyze_events(load_events(output))
            self.assertTrue(report["session"]["completed_target"])
            self.assertEqual(report["turns"]["completed_responses"], 2)


if __name__ == "__main__":
    unittest.main()
