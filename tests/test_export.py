from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.export_kaggle import export_bundle

ROOT = Path(__file__).resolve().parent.parent


class KaggleExportTest(unittest.TestCase):
    def test_default_bundle_is_clean_and_omits_provider_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "bundle"
            manifest = export_bundle(output)
            copied = {item["path"] for item in manifest["files"]}
            for expected in (
                "README.md",
                "LICENSE",
                "LICENSE-MIT.txt",
                "LICENSE-CC-BY-4.0.txt",
                "THIRD_PARTY_NOTICES.md",
                "CITATION.cff",
                "docs/rubrics.md",
                "docs/benchmark-card.md",
                "docs/kaggle-upload.md",
                "scenarios/mentor_marathon.json",
                "rubrics/mentor.json",
                "schemas/judgment.schema.json",
                "voicelift/judgments.py",
                "voicelift/deepgram_import.py",
                "examples/generate_scenarios.py",
                "assets/student/h01-context-anchor.mp3",
                "runs/session-20261222T135923-0754c23d/report.json",
                "tools/export_kaggle.py",
            ):
                self.assertIn(expected, copied)
            for forbidden_prefix in (
                "tools/.venv-tts/", "tools/mcp/", "voice-lift-benchmark/",
            ):
                self.assertFalse(any(path.startswith(forbidden_prefix) for path in copied))
            for forbidden in (
                "debug-late-scenario.json",
                "tools/browser_mcp_once.mjs",
                "tools/__pycache__/",
            ):
                self.assertNotIn(forbidden, copied)
            self.assertFalse(any(path.endswith(".wav") or (path.startswith("runs/") and path.endswith(".mp3")) for path in copied))
            self.assertTrue(any(path.startswith("docs/") and path.endswith(".md") for path in copied))
            self.assertEqual(manifest["run_audio_included"], False)
            self.assertEqual(manifest["file_count"], len(manifest["files"]))
            on_disk = sorted(
                path.relative_to(output).as_posix()
                for path in output.rglob("*") if path.is_file()
            )
            self.assertEqual(sorted(copied), [p for p in on_disk if p != "KAGGLE_UPLOAD_MANIFEST.json"])
            saved = json.loads((output / "KAGGLE_UPLOAD_MANIFEST.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["file_count"], len(copied))
            self.assertGreater(saved["skipped"]["provider_audio_excluded_by_default"]["files"], 0)
            text = (output / "KAGGLE_UPLOAD_MANIFEST.json").read_text(encoding="utf-8")
            self.assertNotIn(str(ROOT), text)
            self.assertNotIn(str(Path.home()), text)

    def test_run_audio_can_be_included_only_on_request(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "bundle-audio"
            manifest = export_bundle(output, include_run_audio=True)
            copied = {item["path"] for item in manifest["files"]}
            self.assertIn("runs/session-20261222T135923-0754c23d/agent-turn-01.wav", copied)
            self.assertIn("runs/deepgram-live-20261220T044457/aura-mentor-sample.mp3", copied)
            self.assertTrue(manifest["run_audio_included"])

    def test_refuses_output_inside_repository_or_nonempty_folder(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            export_bundle(ROOT / "kaggle-export-should-not-exist")
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "bundle"
            output.mkdir()
            (output / "existing.txt").write_text("keep me", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "new or empty"):
                export_bundle(output)
            self.assertEqual((output / "existing.txt").read_text(encoding="utf-8"), "keep me")


if __name__ == "__main__":
    unittest.main()
