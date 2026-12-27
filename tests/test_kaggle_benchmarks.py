from __future__ import annotations

import ast
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "kaggle_benchmarks"
TASKS_DIR = KB_DIR / "tasks"
HARBOR_DIR = ROOT / "kaggle_harbor" / "tasks"

ROLES = [
    ("voice-lift-mentor-core", "voice_lift_mentor_core"),
    ("voice-lift-lecturer-core", "voice_lift_lecturer_core"),
    ("voice-lift-teacher-classroom-core", "voice_lift_teacher_classroom_core"),
    ("voice-lift-motivator-core", "voice_lift_motivator_core"),
    ("voice-lift-long-conversation-core", "voice_lift_long_conversation_core"),
]


def _assigned_literal(source: str, name: str):
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"assignment {name} not found")


def _function_node(source: str, name: str) -> ast.FunctionDef:
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"function {name} not found")


def _task_source(slug: str) -> str:
    return (TASKS_DIR / f"{slug}.py").read_text(encoding="utf-8")


class KaggleBenchmarksTasksTest(unittest.TestCase):
    def test_task_files_are_up_to_date(self):
        result = subprocess.run(
            [sys.executable, str(KB_DIR / "build_tasks.py"), "--check"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("BUILD CHECK OK: 5 task files up to date", result.stdout)

    def test_task_files_compile_and_call_kbench(self):
        for slug, func in ROLES:
            with self.subTest(slug=slug):
                source = _task_source(slug)
                compile(source, f"kaggle_benchmarks/tasks/{slug}.py", "exec")
                self.assertIn("import kaggle_benchmarks as kbench", source)
                self.assertIn("from kaggle_benchmarks import task", source)
                self.assertIn(f'@task(name="{slug}", description=DESCRIPTION)', source)
                self.assertIn(f"def {func}(llm) -> tuple[int, int]:", source)
                self.assertIn("kbench.system.send(SYSTEM_PROMPT)", source)
                self.assertIn('reply = llm.prompt(turn["text"])', source)
                self.assertIn('kbench.assertions.assert_true(result["ok"], expectation=expectation)', source)
                last_line = [line for line in source.splitlines() if line.strip()][-1]
                self.assertEqual(last_line, f"{func}.run(kbench.llm)")

    def test_generated_tasks_carry_the_harbor_scenario_and_verifier(self):
        for slug, _func in ROLES:
            with self.subTest(slug=slug):
                generated = _task_source(slug)
                harbor_source = (HARBOR_DIR / slug / "tests" / "test_outputs.py").read_text(encoding="utf-8")
                scenario = json.loads((HARBOR_DIR / slug / "tests" / "scenario.json").read_text(encoding="utf-8"))
                self.assertEqual(
                    _assigned_literal(generated, "CHECK_IDS"),
                    _assigned_literal(harbor_source, "CHECK_IDS"),
                )
                self.assertEqual(_assigned_literal(generated, "SCENARIO_TURNS"), scenario["turns"])
                self.assertEqual(len(_assigned_literal(generated, "CHECK_IDS")), len(_assigned_literal(harbor_source, "CHECK_IDS")))
                self.assertEqual(
                    ast.dump(_function_node(generated, "run_checks")),
                    ast.dump(_function_node(harbor_source, "run_checks")),
                )
                # pytest wrappers and the Harbor path defaults stay out of the kbench file.
                self.assertNotIn("def test_session_file_present", generated)
                self.assertNotIn("/app/out/session.jsonl", generated)

    def test_generated_tasks_state_scope_honestly_and_use_no_network(self):
        for slug, _func in ROLES:
            with self.subTest(slug=slug):
                source = _task_source(slug)
                docstring = ast.get_docstring(ast.parse(source)) or ""
                for phrase in (
                    "text-only",
                    "provisional v0.3 rubric",
                    "NOT a quality",
                    "no human-tutor comparison",
                ):
                    self.assertIn(phrase, docstring)
                self.assertIn("galuhbudi/voice-lift-endurance-v03", source)
                for forbidden in ("urllib", "requests", "socket", "subprocess", "http://", "https://", "os.system"):
                    self.assertNotIn(forbidden, source)

    def test_task_descriptions_fit_kaggle_limit(self):
        # Kaggle rejects task descriptions longer than 255 characters
        # (observed on the first push attempt, 2026-12-26).
        for slug, _func in ROLES:
            with self.subTest(slug=slug):
                description = _assigned_literal(_task_source(slug), "DESCRIPTION")
                self.assertIsInstance(description, str)
                self.assertLessEqual(len(description), 255, description)
                for phrase in (
                    "text-only",
                    "not a quality score",
                    "no audio",
                    "no human-tutor comparison",
                    "galuhbudi/voice-lift-endurance-v03",
                ):
                    self.assertIn(phrase, description)

    def test_smoke_local_skips_without_kaggle_benchmarks_or_passes(self):
        result = subprocess.run(
            [sys.executable, str(KB_DIR / "smoke_local.py")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
            timeout=600,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(
            "SKIP: kaggle_benchmarks is not installed" in output or "SMOKE OK:" in output,
            output[-2000:],
        )


if __name__ == "__main__":
    unittest.main()
