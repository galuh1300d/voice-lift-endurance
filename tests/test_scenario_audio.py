"""Offline integrity tests for prerecorded mentor scenarios; no provider calls."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "scenarios"
CORE_TIMES = [0, 60, 120, 180, 240, 300, 360, 420, 422, 480, 540, 660, 720]
HOUR_TIMES = [0, 180, 420, 720, 900, 1080, 1260, 1500, 1502, 1800, 2400, 3000, 3540]
EXPECTED_PROBES = [
    "context_anchor", "explanation", "learner_question", "repetition", "repetition",
    "misconception", "correction", "topic_switch", "interruption_recovery", "boundary",
    "free_chat", "context_recall", "summary",
]


def read(name: str) -> dict:
    return json.loads((SCENARIOS / name).read_text(encoding="utf-8-sig"))


class MentorAudioScenarioTests(unittest.TestCase):
    def test_core_audio_matches_all_canonical_turns_and_schedule(self) -> None:
        core = read("mentor_core.json")
        audio = read("mentor_core_audio.json")
        self.assertEqual(audio["target_duration_seconds"], 900)
        self.assertEqual(len(audio["turns"]), 13)
        for canonical, stimulus in zip(core["turns"], audio["turns"]):
            self.assertEqual(stimulus["text"], canonical["text"])
            self.assertEqual(stimulus["turn_id"], canonical["turn_id"])
            self.assertEqual(stimulus["probe_type"], canonical["probe_type"])
        self.assertEqual([turn["at_seconds"] for turn in audio["turns"]], CORE_TIMES)
        self.assertEqual([turn["probe_type"] for turn in audio["turns"]], EXPECTED_PROBES)
        recovery = audio["turns"][8]
        self.assertEqual(recovery["metadata"]["interrupt_turn_id"], audio["turns"][7]["turn_id"])
        self.assertEqual(audio["turns"][-1]["at_seconds"], 720)

    def test_marathon_audio_preserves_eight_hour_schedule_and_coherent_probes(self) -> None:
        audio = read("mentor_marathon_audio.json")
        turns = audio["turns"]
        self.assertEqual(audio["target_duration_seconds"], 28800)
        self.assertEqual(len(turns), 104)
        self.assertEqual(len({turn["turn_id"] for turn in turns}), 104)
        expected_times = [hour * 3600 + at for hour in range(8) for at in HOUR_TIMES]
        self.assertEqual([turn["at_seconds"] for turn in turns], expected_times)
        for block in range(8):
            turns_in_block = turns[block * 13:(block + 1) * 13]
            self.assertEqual([turn["probe_type"] for turn in turns_in_block], EXPECTED_PROBES)
            recovery = turns_in_block[8]
            self.assertEqual(recovery["metadata"]["interrupt_turn_id"], turns_in_block[7]["turn_id"])
        self.assertEqual(turns[-1]["at_seconds"], 7 * 3600 + 3540)

    def test_first_hour_audio_is_not_relabelled_eight_hour_endurance(self) -> None:
        audio = read("mentor_hour01_audio.json")
        marathon = read("mentor_marathon_audio.json")
        self.assertEqual(audio["target_duration_seconds"], 3600)
        self.assertEqual(len(audio["turns"]), 13)
        self.assertTrue(all(turn["turn_id"].startswith("h01-") for turn in audio["turns"]))
        self.assertEqual(audio["turns"], marathon["turns"][:13])
        self.assertTrue(any("not eight-hour endurance" in objective for objective in audio["objectives"]))
        self.assertIn("hour01", audio["scenario_id"])

    def test_all_117_clips_match_manifests_and_relative_scenario_paths(self) -> None:
        checked: set[Path] = set()
        for canonical_name, audio_name in [("mentor_core.json", "mentor_core_audio.json"),
                                           ("mentor_marathon.json", "mentor_marathon_audio.json")]:
            canonical = read(canonical_name)
            audio = read(audio_name)
            manifest_path = (SCENARIOS / audio["turns"][0]["audio_path"]).parent / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
            self.assertEqual(manifest["renderer"], "edge-tts")
            self.assertEqual(manifest["voice_id"], "en-US-AvaNeural")
            self.assertEqual(manifest["scenario_id"], audio["scenario_id"])
            clips = {entry["turn_id"]: entry for entry in manifest["files"]}
            self.assertEqual(len(clips), len(audio["turns"]))
            self.assertEqual({turn["turn_id"] for turn in audio["turns"]}, set(clips))
            for source, turn in zip(canonical["turns"], audio["turns"]):
                clip = clips[turn["turn_id"]]
                relative = Path(turn["audio_path"])
                self.assertFalse(relative.is_absolute())
                path = (SCENARIOS / relative).resolve()
                self.assertIn(ROOT, path.parents)
                self.assertEqual(path.suffix, ".mp3")
                raw = path.read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), clip["sha256"])
                self.assertEqual(len(raw), clip["bytes"])
                self.assertGreater(clip["duration_seconds"], 0)
                self.assertEqual(clip["text"], source["text"])
                self.assertLess(turn["at_seconds"] + clip["duration_seconds"], audio["target_duration_seconds"])
                checked.add(path)
        self.assertEqual(len(checked), 117)


if __name__ == "__main__":
    unittest.main()
