"""Offline integrity tests for the experimental Harbor task pack (kaggle_harbor/)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "kaggle_harbor" / "tasks"

# task directory -> (scenario source, rubric source, rubric file in task, task.toml name, check count)
TASKS = {
    "voice-lift-mentor-core": (
        "mentor_core.json",
        "mentor.json",
        "rubric_mentor.json",
        "voicelift/mentor-core-text",
        16,
    ),
    "voice-lift-lecturer-core": (
        "lecturer_core.json",
        "lecturer.json",
        "rubric_lecturer.json",
        "voicelift/lecturer-core-text",
        17,
    ),
    "voice-lift-long-conversation-core": (
        "long_conversation_core.json",
        "long_conversation.json",
        "rubric_long_conversation.json",
        "voicelift/long-conversation-core-text",
        17,
    ),
    "voice-lift-motivator-core": (
        "motivator_core.json",
        "motivator.json",
        "rubric_motivator.json",
        "voicelift/motivator-core-text",
        17,
    ),
    "voice-lift-teacher-classroom-core": (
        "teacher_classroom_core.json",
        "teacher_classroom.json",
        "rubric_teacher_classroom.json",
        "voicelift/teacher-classroom-core-text",
        17,
    ),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_selfcheck():
    spec = importlib.util.spec_from_file_location(
        "vl_harbor_selfcheck", ROOT / "kaggle_harbor" / "scripts" / "selfcheck.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class HarborTaskFilesTest(unittest.TestCase):
    def test_tasks_directory_has_exactly_the_five_ported_roles(self) -> None:
        found = sorted(p.name for p in TASKS_DIR.iterdir() if p.is_dir())
        self.assertEqual(found, sorted(TASKS))

    def test_required_files_exist(self) -> None:
        for task_name, (_scenario, _rubric, rubric_file, _name, _checks) in TASKS.items():
            task = TASKS_DIR / task_name
            for rel in (
                "instruction.md",
                "task.toml",
                "environment/Dockerfile",
                "environment/data/scenario.json",
                "environment/data/" + rubric_file,
                "solution/solve.sh",
                "tests/test.sh",
                "tests/Dockerfile",
                "tests/test_outputs.py",
                "tests/scenario.json",
            ):
                self.assertTrue((task / rel).is_file(), f"{task_name}/{rel}")

    def test_scenario_and_rubric_are_verbatim_copies(self) -> None:
        for task_name, (scenario, rubric, rubric_file, _name, _checks) in TASKS.items():
            task = TASKS_DIR / task_name
            self.assertEqual(
                _sha256(task / "environment" / "data" / "scenario.json"),
                _sha256(ROOT / "scenarios" / scenario),
                task_name,
            )
            self.assertEqual(
                _sha256(task / "tests" / "scenario.json"),
                _sha256(ROOT / "scenarios" / scenario),
                task_name,
            )
            self.assertEqual(
                _sha256(task / "environment" / "data" / rubric_file),
                _sha256(ROOT / "rubrics" / rubric),
                task_name,
            )

    def test_task_toml_declares_artifact_and_timeouts(self) -> None:
        for task_name, (_scenario, _rubric, _rubric_file, expected_name, _checks) in TASKS.items():
            config = tomllib.loads(
                (TASKS_DIR / task_name / "task.toml").read_text(encoding="utf-8")
            )
            self.assertEqual(config["artifacts"], ["/app/out/session.jsonl"], task_name)
            self.assertEqual(config["task"]["name"], expected_name, task_name)
            self.assertGreater(config["verifier"]["timeout_sec"], 0, task_name)
            self.assertEqual(config["verifier"]["environment_mode"], "separate", task_name)
            self.assertGreater(config["agent"]["timeout_sec"], 0, task_name)
            self.assertEqual(config["environment"]["os"], "linux", task_name)

    def test_solve_sh_reference_replies_all_scenario_turns(self) -> None:
        selfcheck = _load_selfcheck()
        for task_name in TASKS:
            task = TASKS_DIR / task_name
            lines = selfcheck._reference_lines(task_name)
            scenario = json.loads(
                (task / "tests" / "scenario.json").read_text(encoding="utf-8")
            )
            ids = [json.loads(line)["turn_id"] for line in lines]
            self.assertEqual(ids, [turn["turn_id"] for turn in scenario["turns"]], task_name)

    def test_reference_passes_every_check_and_count_matches(self) -> None:
        selfcheck = _load_selfcheck()
        for task_name, (_scenario, _rubric, _rubric_file, _name, expected) in TASKS.items():
            verifier = selfcheck._load_verifier(task_name)
            results = selfcheck._run(verifier, task_name, selfcheck._reference_lines(task_name))
            self.assertEqual(len(results), expected, task_name)
            failed = sorted(cid for cid, r in results.items() if not r["ok"])
            self.assertEqual(failed, [], task_name)

    def test_verifier_image_and_entrypoint_need_no_network(self) -> None:
        for task_name in TASKS:
            task = TASKS_DIR / task_name
            test_sh = (task / "tests" / "test.sh").read_text(encoding="utf-8")
            self.assertIn(
                "pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA",
                test_sh,
                task_name,
            )
            self.assertNotIn("curl", test_sh, task_name)
            self.assertNotIn("uvx", test_sh, task_name)
            dockerfile = (task / "tests" / "Dockerfile").read_text(encoding="utf-8")
            self.assertIn("pytest==8.4.1", dockerfile, task_name)
            self.assertIn("pytest-json-ctrf==0.3.5", dockerfile, task_name)
            self.assertIn("COPY . /tests/", dockerfile, task_name)

    def test_entrypoint_check_script_is_valid_python(self) -> None:
        script = ROOT / "kaggle_harbor" / "scripts" / "entrypoint_check.py"
        compile(script.read_text(encoding="utf-8"), str(script), "exec")

    def test_selfcheck_reference_passes_and_mutations_are_caught(self) -> None:
        selfcheck = _load_selfcheck()
        self.assertEqual(selfcheck.main(), 0)


if __name__ == "__main__":
    unittest.main()
