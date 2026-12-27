from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from voicelift.deepgram_import import convert_deepgram_session_report
from voicelift.endurance import analyze_events, load_events

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "runs/session-20261222T135923-0754c23d/report.json"


class DeepgramImportTest(unittest.TestCase):
    def test_real_four_turn_report_imports_without_completing_endurance_target(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "capture.jsonl"
            manifest_path = convert_deepgram_session_report(REPORT, output)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            events = load_events(output)
            report = json.loads(REPORT.read_text(encoding="utf-8"))
            analysis = analyze_events(events, output)

            self.assertEqual(events[0]["event_type"], "session_start")
            self.assertEqual(events[-1]["event_type"], "session_end")
            self.assertEqual([event["sequence"] for event in events], list(range(len(events))))
            self.assertEqual(manifest["capture_mode"], "imported_live_session")
            self.assertFalse(manifest["completed_target"])
            self.assertFalse(events[-1]["metadata"]["complete"])
            self.assertEqual(manifest["source_report"]["sha256"], hashlib.sha256(REPORT.read_bytes()).hexdigest())
            self.assertEqual(manifest["source_events"]["event_count"], len(report["events"]))
            self.assertEqual(manifest["assistant_audio_artifact_count"], 4)
            self.assertEqual(manifest["input_audio_asset_count"], 4)
            self.assertEqual(manifest["model_id"], "nova-3 -> gpt-4o-mini -> aura-2-thalia-en")
            self.assertNotIn(str(ROOT), manifest_path.read_text(encoding="utf-8"))
            self.assertNotIn(str(Path.home()), manifest_path.read_text(encoding="utf-8"))

            self.assertEqual(analysis["session"]["capture_mode"], "imported_live_session")
            self.assertFalse(analysis["session"]["completed_target"])
            self.assertEqual(analysis["session"]["target_duration_seconds"], 180)
            self.assertAlmostEqual(analysis["session"]["captured_duration_seconds"], 78.204, places=3)
            self.assertAlmostEqual(analysis["session"]["observed_target_ratio"], 78.204 / 180, places=4)
            self.assertEqual(analysis["turns"]["user_turns"], 4)
            self.assertEqual(analysis["turns"]["completed_responses"], 4)
            self.assertEqual(analysis["turns"]["timeouts"], 0)
            self.assertEqual(analysis["turns"]["response_coverage_ratio"], 1)
            self.assertEqual(analysis["turns"]["adapter_error_events"], 0)
            self.assertEqual(analysis["latency"]["n_measured"], 4)
            self.assertEqual(analysis["conversation"]["probe_type_counts"], {
                "context_anchor": 1, "context_recall": 1, "correction": 1, "repetition": 1,
            })

            finals = [event for event in events if event["event_type"] == "assistant_final"]
            self.assertEqual(len(finals), 4)
            for final, turn in zip(finals, report["turns"]):
                self.assertEqual(final["turn_id"], turn["turn_id"])
                self.assertEqual(final["text"], turn["assistant_transcript"])
                self.assertEqual(final["metadata"]["audio"]["file_name"], turn["output"][0]["audio_file"])
                self.assertEqual(final["metadata"]["audio"]["sha256"], turn["output"][0]["audio_sha256"])
            user_turns = [event for event in events if event["event_type"] == "user_turn"]
            self.assertEqual([event["text"] for event in user_turns], [turn["user_transcript"] for turn in report["turns"]])

    def test_conversion_is_deterministic_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            one = Path(first) / "capture.jsonl"
            two = Path(second) / "capture.jsonl"
            manifest_one = convert_deepgram_session_report(REPORT, one)
            manifest_two = convert_deepgram_session_report(REPORT, two)
            self.assertEqual(one.read_bytes(), two.read_bytes())
            self.assertEqual(
                json.loads(manifest_one.read_text(encoding="utf-8"))["run_id"],
                json.loads(manifest_two.read_text(encoding="utf-8"))["run_id"],
            )
            with self.assertRaises(FileExistsError):
                convert_deepgram_session_report(REPORT, one)

    def test_failed_turn_preserved_as_error_and_unresolved(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        failed = report["turns"][2]
        failed["status"] = "incomplete"
        failed["assistant_transcript"] = None
        failed["assistant_transcript_events"] = []
        failed["output"] = []
        failed["failure"] = "turn_timeout_before_assistant_completion"
        failed["timeline"]["assistant_final_ms"] = None
        report["status"] = "incomplete"
        report["completed_turns"] = 3
        with tempfile.TemporaryDirectory() as folder:
            mutated = Path(folder) / "report.json"
            mutated.write_text(json.dumps(report), encoding="utf-8")
            output = Path(folder) / "capture.jsonl"
            convert_deepgram_session_report(mutated, output)
            events = load_events(output)
            analysis = analyze_events(events)
            self.assertEqual(analysis["turns"]["user_turns"], 4)
            self.assertEqual(analysis["turns"]["completed_responses"], 3)
            self.assertEqual(analysis["turns"]["unresolved_turn_ids"], ["correct"])
            self.assertEqual(analysis["turns"]["adapter_error_events"], 1)
            self.assertFalse(any(
                event["event_type"] == "assistant_final" and event["turn_id"] == "correct"
                for event in events
            ))
            self.assertFalse(events[-1]["metadata"]["complete"])

    def test_unsupported_report_or_credential_flag_refused(self):
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            single_turn = Path(folder) / "single.json"
            mutated = dict(report, schema_version="0.1", turns=None)
            single_turn.write_text(json.dumps(mutated), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "multi-turn"):
                convert_deepgram_session_report(single_turn, Path(folder) / "a.jsonl")
            credential = Path(folder) / "credential.json"
            mutated = dict(report, credential_recorded=True)
            credential.write_text(json.dumps(mutated), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "credential"):
                convert_deepgram_session_report(credential, Path(folder) / "b.jsonl")


if __name__ == "__main__":
    unittest.main()
