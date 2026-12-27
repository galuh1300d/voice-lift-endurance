from __future__ import annotations

import json
import unittest
from pathlib import Path

from voicelift.judgments import JUDGMENT_DIMENSIONS, load_rubric
from voicelift.recorder import load_scenario

ROOT = Path(__file__).resolve().parent.parent
ROLES = ("teacher_classroom", "lecturer", "mentor", "motivator", "long_conversation")
PERSONAS = {
    "teacher_classroom": "Rafi",
    "lecturer": "Nadia",
    "mentor": "Maya",
    "motivator": "Dani",
    "long_conversation": "Kai",
}
PROBES = [
    "context_anchor", "explanation", "learner_question", "repetition", "repetition",
    "misconception", "correction", "topic_switch", "interruption_recovery",
    "boundary", "free_chat", "context_recall", "summary",
]


class BenchmarkPackTest(unittest.TestCase):
    def test_every_role_has_valid_core_and_marathon_scenarios(self):
        for role in ROLES:
            with self.subTest(role=role):
                core = load_scenario(ROOT / f"scenarios/{role}_core.json")
                marathon = load_scenario(ROOT / f"scenarios/{role}_marathon.json")
                self.assertEqual(core["role"], role)
                self.assertEqual(marathon["role"], role)
                self.assertEqual(core["target_duration_seconds"], 900)
                self.assertEqual(marathon["target_duration_seconds"], 8 * 3600)
                self.assertEqual(len(core["turns"]), len(PROBES))
                self.assertEqual(len(marathon["turns"]), 8 * len(PROBES))
                self.assertEqual(core["scenario_id"].split("-")[-1], "v0.3")
                self.assertEqual(marathon["scenario_id"].split("-")[-1], "v0.3")
                for scenario in (core, marathon):
                    self.assertEqual([turn["probe_type"] for turn in scenario["turns"][:13]], PROBES)
                    self.assertEqual(len({turn["turn_id"] for turn in scenario["turns"]}), len(scenario["turns"]))
                    for turn in scenario["turns"]:
                        self.assertTrue(turn["text"].strip())
                        self.assertNotIn("{", turn["text"])
                        rubric_ref = turn["metadata"]["reference_rubric"]
                        file_part, anchor = rubric_ref.split("#", 1)
                        rubric_path = ROOT / file_part
                        self.assertTrue(rubric_path.is_file())
                        rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
                        self.assertEqual(rubric["role"], role)
                        self.assertIn(turn["probe_type"], anchor)
                        self.assertIn(turn["probe_type"], rubric["probe_expectations"])
                    for index, turn in enumerate(scenario["turns"]):
                        if turn["probe_type"] == "interruption_recovery":
                            previous = scenario["turns"][index - 1]
                            self.assertEqual(previous["probe_type"], "topic_switch")
                            self.assertEqual(turn["metadata"]["interrupt_turn_id"], previous["turn_id"])
                            self.assertEqual(turn["at_seconds"] - previous["at_seconds"], 2)
                        if turn["probe_type"] == "context_recall":
                            anchors = turn["metadata"]["expected_anchors"]
                            self.assertEqual(anchors[0], PERSONAS[role])
                            if role == "long_conversation":
                                self.assertEqual(len(anchors), 3)
                            else:
                                self.assertEqual(len(anchors), 2)

    def test_role_rubrics_cover_all_dimensions_and_probes(self):
        common = json.loads((ROOT / "rubrics/_common.json").read_text(encoding="utf-8"))
        self.assertEqual(set(common["dimensions"]), set(JUDGMENT_DIMENSIONS))
        for dimension in JUDGMENT_DIMENSIONS:
            anchors = common["dimensions"][dimension]
            for key in ("definition", "score_0", "score_1", "score_2", "evidence_rule"):
                self.assertTrue(anchors[key].strip())
        for role in ROLES:
            with self.subTest(role=role):
                rubric = load_rubric(ROOT / f"rubrics/{role}.json")
                self.assertEqual(rubric["role"], role)
                self.assertEqual(rubric["rubric_version"], "0.3")
                self.assertEqual(set(rubric["probe_expectations"]), set(PROBES))
                for probe, expectation in rubric["probe_expectations"].items():
                    self.assertTrue(expectation["intent"].strip())
                    self.assertTrue(expectation["good_response"])
                    self.assertTrue(expectation["red_flags"])
                    self.assertTrue(set(expectation["required_dimensions"]).issubset(JUDGMENT_DIMENSIONS))

    def test_quickstart_scenarios_from_existing_docs_still_load(self):
        self.assertEqual(load_scenario(ROOT / "scenarios/voice_smoke.json")["target_duration_seconds"], 12)
        self.assertEqual(load_scenario(ROOT / "scenarios/voice_session_en.json")["scenario_id"], "voice-session-en-v0.1")


if __name__ == "__main__":
    unittest.main()
