from __future__ import annotations

import io
import json
import tempfile
import unittest
import uuid
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from voicelift import cli
from voicelift.endurance import analyze_events, load_events
from voicelift.judgments import (
    JUDGMENT_DIMENSIONS,
    build_review_sheet,
    calibrate_judgments,
    load_judgments,
    load_review_sheet,
    load_rubric,
    review_sheet_csv,
    summarize_judgments,
    validate_judgment,
)

ROOT = Path(__file__).resolve().parent.parent
RUN_ID = "00000000-0000-4000-8000-000000000002"


def make_judgment(turn_id="anchor", dimension="patience", score=1, evaluator="evaluator-a", **overrides):
    value = {
        "judgment_version": "0.2",
        "run_id": RUN_ID,
        "turn_id": turn_id,
        "rubric_id": "mentor-rubric-v0.3",
        "rubric_version": "0.3",
        "evaluator_id": evaluator,
        "evaluator_version": "1.0",
        "dimension": dimension,
        "score": score,
        "evidence": f"SYNTHETIC FIXTURE: observed response for {turn_id}/{dimension}.",
    }
    value.update(overrides)
    return value


class JudgmentValidationTest(unittest.TestCase):
    def test_valid_judgment_and_loaders(self):
        validate_judgment(make_judgment())
        sample = load_judgments(ROOT / "examples/synthetic_judgments.jsonl")
        self.assertEqual(len(sample), 24)
        self.assertEqual({item["evaluator_id"] for item in sample}, {
            "synthetic-evaluator-a", "synthetic-evaluator-b",
        })
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "judgments.json"
            path.write_text(json.dumps(sample), encoding="utf-8")
            self.assertEqual(load_judgments(path), sample)

    def test_bad_values_and_duplicates_rejected(self):
        for changes in (
            {"score": 3},
            {"score": True},
            {"score": "1"},
            {"dimension": "liking"},
            {"run_id": "not-a-uuid"},
            {"evidence": ""},
            {"evaluator_id": " "},
            {"uncertainty": ""},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    validate_judgment(make_judgment(**changes))
        duplicate = [make_judgment(), make_judgment(score=2)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "duplicate.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in duplicate), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load_judgments(path)

    def test_unknown_fields_and_bad_jsonl_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown fields"):
            validate_judgment(make_judgment(note="not in schema"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.jsonl"
            path.write_text(json.dumps(make_judgment()) + "\n\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "blank"):
                load_judgments(path)


class JudgmentSummaryTest(unittest.TestCase):
    def setUp(self):
        self.events = load_events(ROOT / "examples/synthetic_session.jsonl")
        self.rubric = load_rubric(ROOT / "rubrics/mentor.json")
        self.judgments = load_judgments(ROOT / "examples/synthetic_judgments.jsonl")

    def test_evaluate_summary_coverage_and_no_composite(self):
        summary = summarize_judgments(self.events, self.judgments, self.rubric)
        self.assertIsNone(summary["composite_score"])
        self.assertEqual(summary["n_judgments"], 24)
        self.assertEqual(summary["coverage"]["required_items_total"], 12)
        self.assertEqual(summary["coverage"]["required_items_judged"], 12)
        self.assertEqual(summary["coverage"]["required_coverage_ratio"], 1.0)
        self.assertEqual(summary["coverage"]["missing_required_items"], [])
        self.assertEqual(summary["calibration"]["status"], "calibration_threshold_met")
        self.assertTrue(summary["calibration"]["meets_threshold"])
        self.assertFalse(summary["calibration"]["is_psychometric_validation"])
        self.assertGreaterEqual(summary["calibration"]["mean_pairwise_weighted_kappa"], 0.6)
        self.assertEqual(summary["calibration"]["pairwise"][0]["n_shared_items"], 12)
        self.assertEqual(summary["dimensions"]["patience"]["n"], 6)
        self.assertEqual(summary["dimensions"]["teaching_quality"]["distribution"], {"0": 0, "1": 4, "2": 2})
        self.assertEqual(set(summary["dimensions"]), set(JUDGMENT_DIMENSIONS))
        self.assertIn("repetition", summary["probe_dimension_summary"])

    def test_missing_required_items_are_reported_not_filled(self):
        subset = [self.judgments[0], self.judgments[1]]
        summary = summarize_judgments(self.events, subset, self.rubric)
        self.assertEqual(summary["coverage"]["required_items_judged"], 2)
        self.assertEqual(len(summary["coverage"]["missing_required_items"]), 10)
        self.assertEqual(summary["calibration"]["status"], "insufficient_evaluators")

    def test_judgment_on_unanswered_turn_rejected(self):
        with self.assertRaisesRegex(ValueError, "no assistant response"):
            summarize_judgments(self.events, [make_judgment(turn_id="stall")], self.rubric)

    def test_wrong_run_role_and_rubric_rejected(self):
        with self.assertRaisesRegex(ValueError, "does not match capture"):
            summarize_judgments(self.events, [make_judgment(run_id=str(uuid.uuid4()))], self.rubric)
        wrong_role = dict(self.rubric, role="lecturer")
        with self.assertRaisesRegex(ValueError, "does not match capture role"):
            summarize_judgments(self.events, self.judgments, wrong_role)
        wrong_rubric = make_judgment(rubric_id="mentor-rubric-v9.9")
        with self.assertRaisesRegex(ValueError, "rubric_id"):
            summarize_judgments(self.events, [wrong_rubric], self.rubric)
        with self.assertRaisesRegex(ValueError, "not a user turn"):
            summarize_judgments(self.events, [make_judgment(turn_id="missing-turn")], self.rubric)


class CalibrationTest(unittest.TestCase):
    def pair_rows(self, first, second, run_id=RUN_ID, count=12):
        rows = []
        for index in range(count):
            turn_id = f"turn-{index}"
            rows.append(make_judgment(turn_id=turn_id, score=first[index % len(first)], evaluator="rater-a", run_id=run_id))
            rows.append(make_judgment(turn_id=turn_id, score=second[index % len(second)], evaluator="rater-b", run_id=run_id))
        return rows

    def test_calibration_met_and_below_threshold(self):
        aligned = self.pair_rows([0, 1, 2, 1], [0, 1, 2, 1])
        report = calibrate_judgments(aligned)
        self.assertEqual(report["status"], "calibration_threshold_met")
        self.assertEqual(report["mean_pairwise_weighted_kappa"], 1.0)
        opposed = self.pair_rows([0, 1, 2, 1], [2, 1, 0, 1])
        report = calibrate_judgments(opposed)
        self.assertEqual(report["status"], "below_calibration_threshold")
        self.assertLess(report["mean_pairwise_weighted_kappa"], 0.0)

    def test_small_overlap_and_single_rater_are_not_calibrated(self):
        report = calibrate_judgments(self.pair_rows([0, 1, 2], [0, 1, 2], count=4))
        self.assertEqual(report["status"], "insufficient_overlap")
        single = [make_judgment(turn_id=f"turn-{i}") for i in range(12)]
        self.assertEqual(calibrate_judgments(single)["status"], "insufficient_evaluators")
        self.assertEqual(calibrate_judgments([])["status"], "no_judgments")

    def test_calibration_keeps_same_turn_ids_from_different_runs_separate(self):
        first_run = "00000000-0000-4000-8000-000000000003"
        rows = self.pair_rows([0, 1, 2], [0, 1, 2], count=6)
        rows += self.pair_rows([0, 1, 2], [0, 1, 2], run_id=first_run, count=6)
        report = calibrate_judgments(rows)
        self.assertEqual(report["pairwise"][0]["n_shared_items"], 12)
        self.assertEqual(report["status"], "calibration_threshold_met")


class CliEvaluateTest(unittest.TestCase):
    def test_cli_evaluate_writes_analysis_and_review(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "evaluated.json"
            argv = [
                "voicelift", "evaluate",
                "--capture", str(ROOT / "examples/synthetic_session.jsonl"),
                "--judgments", str(ROOT / "examples/synthetic_judgments.jsonl"),
                "--rubric", str(ROOT / "rubrics/mentor.json"),
                "--output", str(output),
            ]
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(), 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["benchmark"], "VOICE-LIFT Endurance v0.3")
            self.assertEqual(data["rubric_review"]["coverage"]["required_coverage_ratio"], 1.0)
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                with self.assertRaises(FileExistsError):
                    cli.main()


class ReviewSheetTest(unittest.TestCase):
    def setUp(self):
        self.events = load_events(ROOT / "examples/synthetic_session.jsonl")
        self.rubric = load_rubric(ROOT / "rubrics/mentor.json")

    def filled_rows(self):
        sheet = build_review_sheet(self.events, self.rubric, "teacher-rater-01", "sheet-v1")
        return [
            {
                **row,
                "score": str(index % 3),
                "evidence": f"Observed reply for {row['turn_id']}, dimension {row['dimension']}.",
                "uncertainty": "topic accuracy" if index == 0 else "",
            }
            for index, row in enumerate(sheet["rows"])
        ]

    def test_sheet_lists_every_required_item_and_never_prefills_scores(self):
        sheet = build_review_sheet(self.events, self.rubric, "teacher-rater-01", "sheet-v1")
        self.assertEqual(sheet["n_rows"], 12)
        self.assertEqual(sheet["unanswered_turn_ids"], ["stall"])
        self.assertEqual(sheet["turns_without_rubric_probe"], [])
        self.assertTrue(all(row["score"] == "" and row["evidence"] == "" for row in sheet["rows"]))
        self.assertEqual(
            Counter(row["probe_type"] for row in sheet["rows"]),
            {"free_chat": 2, "repetition": 9, "context_recall": 1},
        )
        self.assertTrue(review_sheet_csv(sheet["rows"]).startswith("run_id,turn_id,probe_type,"))
        with self.assertRaisesRegex(ValueError, "does not match capture role"):
            build_review_sheet(self.events, dict(self.rubric, role="lecturer"), "r", "1")

    def test_filled_sheet_round_trips_into_evaluable_judgments(self):
        with tempfile.TemporaryDirectory() as folder:
            sheet_path = Path(folder) / "sheet.csv"
            judgments_path = Path(folder) / "judgments.jsonl"
            sheet_path.write_text(review_sheet_csv(self.filled_rows()), encoding="utf-8")
            judgments = load_review_sheet(sheet_path)
            self.assertEqual(len(judgments), 12)
            self.assertTrue(all(item["evaluator_id"] == "teacher-rater-01" for item in judgments))
            self.assertEqual(judgments[0]["uncertainty"], "topic accuracy")
            self.assertNotIn("uncertainty", judgments[1])
            summary = summarize_judgments(self.events, judgments, self.rubric)
            self.assertEqual(summary["coverage"]["required_coverage_ratio"], 1.0)
            self.assertEqual(summary["calibration"]["status"], "insufficient_evaluators")
            argv = [
                "voicelift", "import-review-sheet",
                "--sheet", str(sheet_path), "--output", str(judgments_path),
            ]
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(), 0)
            self.assertEqual(len(load_judgments(judgments_path)), 12)
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                with self.assertRaises(FileExistsError):
                    cli.main()

    def test_incomplete_or_invalid_sheet_is_rejected_with_row_context(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sheet.csv"
            for changes, message in (
                ({"score": ""}, "score must be filled"),
                ({"score": "3"}, "score must be filled"),
                ({"evidence": " "}, "evidence must cite"),
            ):
                with self.subTest(changes=changes):
                    rows = self.filled_rows()
                    rows[1] = dict(rows[1], **changes)
                    path.write_text(review_sheet_csv(rows), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, f"CSV row 3: {message}"):
                        load_review_sheet(path)
            duplicate = self.filled_rows()
            duplicate.append(dict(duplicate[0]))
            path.write_text(review_sheet_csv(duplicate), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load_review_sheet(path)
            path.write_text("run_id,turn_id\n1,2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected columns"):
                load_review_sheet(path)

    def test_cli_review_sheet_writes_csv_without_overwriting_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "mentor-review.csv"
            argv = [
                "voicelift", "review-sheet",
                "--capture", str(ROOT / "examples/synthetic_session.jsonl"),
                "--rubric", str(ROOT / "rubrics/mentor.json"),
                "--evaluator-id", "teacher-rater-01",
                "--evaluator-version", "sheet-v1",
                "--output", str(output),
            ]
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(), 0)
            lines = output.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 13)
            self.assertEqual(lines[0].split(",")[0], "run_id")


if __name__ == "__main__":
    unittest.main()
