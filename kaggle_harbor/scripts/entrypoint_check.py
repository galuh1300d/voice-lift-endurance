"""Host-side simulation of the Harbor verifier entrypoint (tests/test.sh).

Inside the verifier image (tests/Dockerfile) the entrypoint runs:
    pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA
with the agent output at /app/out/session.jsonl and the scenario at
/tests/scenario.json.

This script runs the same pytest command on the host, pointing VOICE_LIFT_OUT
and VOICE_LIFT_SCENARIO at temporary paths, for each of the five tasks:

  * oracle -> reference transcript extracted from solution/solve.sh
              expect pytest exit 0 -> test.sh would write reward 1
  * nop    -> no session file written (missing output)
              expect pytest exit != 0 -> test.sh would write reward 0

It needs pytest==8.4.1 and pytest-json-ctrf==0.3.5 installed in the running
interpreter (the same pins as tests/Dockerfile). Without them it prints SKIP
and exits 0. This is a stand-in while Docker is unavailable; it does not
replace `harbor run`.
"""

from __future__ import annotations

import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent


def _load_selfcheck():
    spec = importlib.util.spec_from_file_location("vl_harbor_selfcheck", SCRIPTS_DIR / "selfcheck.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _pytest_ready() -> tuple[bool, str]:
    version = subprocess.run(
        [sys.executable, "-m", "pytest", "--version"], capture_output=True, text=True
    )
    if version.returncode != 0:
        return False, "pytest is not installed in this interpreter"
    help_text = subprocess.run(
        [sys.executable, "-m", "pytest", "--help"], capture_output=True, text=True
    )
    if "--ctrf" not in help_text.stdout:
        return False, "pytest-json-ctrf is not installed in this interpreter"
    return True, version.stdout.strip()


def main() -> int:
    ready, detail = _pytest_ready()
    if not ready:
        print(f"SKIP: {detail}")
        print("Install pytest==8.4.1 pytest-json-ctrf==0.3.5 to run this check.")
        return 0
    print(f"Using {detail}")
    selfcheck = _load_selfcheck()
    failures: list[str] = []
    for task in selfcheck.TASK_NAMES:
        tests_dir = selfcheck.TASKS_DIR / task / "tests"
        scenario = tests_dir / "scenario.json"
        ref_lines = selfcheck._reference_lines(task)
        with tempfile.TemporaryDirectory(prefix="vl-entry-") as tmp_dir:
            tmp = pathlib.Path(tmp_dir)
            oracle_out = tmp / "oracle_session.jsonl"
            oracle_out.write_text("\n".join(ref_lines) + "\n", encoding="utf-8")
            nop_out = tmp / "nop_session.jsonl"  # deliberately never created
            rewards: dict[str, int] = {}
            for label, out in (("oracle", oracle_out), ("nop", nop_out)):
                env = dict(os.environ)
                env["VOICE_LIFT_OUT"] = str(out)
                env["VOICE_LIFT_SCENARIO"] = str(scenario)
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                ctrf = tmp / f"ctrf_{label}.json"
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "--ctrf",
                        str(ctrf),
                        "-rA",
                        "-p",
                        "no:cacheprovider",
                        "-q",
                        "test_outputs.py",
                    ],
                    cwd=str(tests_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                )
                reward = 1 if proc.returncode == 0 else 0
                rewards[label] = reward
                expected = 1 if label == "oracle" else 0
                if reward != expected:
                    failures.append(f"{task} {label}: reward {reward}, expected {expected}")
                if not ctrf.is_file():
                    failures.append(f"{task} {label}: no CTRF report written")
        print(f"{task}: oracle reward {rewards['oracle']}, nop reward {rewards['nop']}")
    if failures:
        for failure in failures:
            print("FAIL:", failure)
        print("ENTRYPOINT FAIL")
        return 1
    print(f"ENTRYPOINT OK: {len(selfcheck.TASK_NAMES)} tasks; oracle reward 1, nop reward 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
