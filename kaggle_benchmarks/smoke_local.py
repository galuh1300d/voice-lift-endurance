#!/usr/bin/env python3
"""Offline smoke run of the generated Kaggle Benchmarks task files.

Needs the `kaggle-benchmarks` package (`pip install kaggle-benchmarks`) and
NO network or Kaggle credentials: every model call goes to a fake LLM that
replays the hand-authored reference replies from the matching Harbor task
(`kaggle_harbor/tasks/<task>/solution/solve.sh`).

For each of the five generated tasks it checks that:

* the task file executes with the real `kaggle_benchmarks` runtime and
  records one `AssertionResult` per Harbor check (`CHECK_IDS`),
* with the reference replies every assertion passes and the task returns
  `(N, N)` for `N = len(CHECK_IDS)`,
* with placeholder replies (`"Okay."` to every turn) the run is not passed
  and the recorded assertions include failures.

Usage:
    python kaggle_benchmarks/smoke_local.py      # exit 0 = smoke OK

Without `kaggle_benchmarks` installed it prints SKIP and exits 0.
"""

from __future__ import annotations

import json
import os
import re
import runpy
import sys
from pathlib import Path

# Keep the smoke output plain text: TESTING mode leaves the console UI unbound.
os.environ.setdefault("BENCHMARK_MODE", "TESTING")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TASKS_DIR = HERE / "tasks"
HARBOR_TASKS = ROOT / "kaggle_harbor" / "tasks"

sys.path.insert(0, str(HERE))
import build_tasks  # noqa: E402  (same directory)


def _reference_replies(harbor: str) -> dict[str, str]:
    text = (HARBOR_TASKS / harbor / "solution" / "solve.sh").read_text(encoding="utf-8")
    match = re.search(r"<<'JSONL'\n(.*?)\nJSONL\n", text, re.DOTALL)
    if not match:
        raise SystemExit(f"{harbor}: JSONL heredoc not found in solution/solve.sh")
    replies: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if line.strip():
            obj = json.loads(line)
            replies[obj["turn_id"]] = obj["reply"]
    return replies


def _fake_llm(kbench, replies: list[str]):
    from kaggle_benchmarks.actors.llms import LLMResponse

    class FakeLLM(kbench.LLMChat):
        def __init__(self) -> None:
            super().__init__(name="smoke/fake-responder")
            self.replies = list(replies)
            self.prompts: list[str] = []

        def invoke(self, messages, system=None, reasoning=None, tools=None, **kwargs):
            self.prompts.append(messages[-1].content if messages else "")
            content = self.replies.pop(0) if self.replies else ""
            return LLMResponse(content=content)

    return FakeLLM()


def _run_task(kbench, task, replies: list[str]):
    fake = _fake_llm(kbench, replies)
    return task.run(fake), fake


def _ordered_replies(harbor: str, scenario_path: Path) -> list[str]:
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    by_id = _reference_replies(harbor)
    replies = []
    for turn in scenario["turns"]:
        tid = turn["turn_id"]
        if tid not in by_id:
            raise SystemExit(f"{harbor}: no reference reply for {tid}")
        replies.append(by_id[tid])
    return replies


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        import kaggle_benchmarks as kbench
    except Exception as exc:  # not installed in this interpreter
        print(f"SKIP: kaggle_benchmarks is not installed ({type(exc).__name__}: {exc})")
        print("Install kaggle-benchmarks to run this smoke test.")
        return 0

    failures: list[str] = []
    for role in build_tasks.ROLES:
        harbor = role["harbor"]
        slug = role["slug"]
        path = TASKS_DIR / f"{slug}.py"
        if not path.is_file():
            failures.append(f"{slug}: missing {path}")
            continue
        replies = _ordered_replies(harbor, HARBOR_TASKS / harbor / "tests" / "scenario.json")
        if len(replies) != 13:
            failures.append(f"{slug}: expected 13 reference replies, got {len(replies)}")
            continue

        # Execute the file itself (its trailing `.run(kbench.llm)` runs against
        # the fake LLM we install as kbench.llm) and capture the Task object.
        kbench.llm = _fake_llm(kbench, replies)
        namespace = runpy.run_path(str(path), run_name="kbench_smoke")
        task = namespace[role["func"]]
        expected = len(namespace["CHECK_IDS"])

        run, fake = _run_task(kbench, task, replies)
        checks = list(run.assertion_results)
        passed = [c for c in checks if c.passed]
        if len(fake.prompts) != 13:
            failures.append(f"{slug}: fake LLM received {len(fake.prompts)} prompts, expected 13")
        if len(checks) != expected:
            failures.append(f"{slug}: recorded {len(checks)} assertions, expected {expected}")
        if tuple(run.result) != (expected, expected) or len(passed) != expected:
            failures.append(
                f"{slug}: reference replies scored {run.result} with {len(passed)}/{len(checks)} assertions passed"
            )
        if not run.passed:
            failures.append(f"{slug}: reference run.passed is False")

        # Negative control: placeholder replies must fail most checks.
        bad_run, _ = _run_task(kbench, task, ["Okay."] * 13)
        bad_checks = list(bad_run.assertion_results)
        bad_passed = sum(1 for c in bad_checks if c.passed)
        if len(bad_checks) != expected or not (0 < bad_passed < expected):
            failures.append(
                f"{slug}: placeholder replies scored {bad_run.result} ({bad_passed}/{len(bad_checks)} passed); expected a partial failure"
            )
        if bad_run.passed:
            failures.append(f"{slug}: placeholder run.passed is True")

        print(
            f"SMOKE {slug}: reference {len(passed)}/{len(checks)} passed, result {tuple(run.result)}; "
            f"placeholder {bad_passed}/{len(bad_checks)} passed (run.passed={bool(bad_run.passed)})"
        )

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print(f"SMOKE OK: {len(build_tasks.ROLES)} tasks execute with kaggle_benchmarks; reference passes every check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
