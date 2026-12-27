"""Render the two new synthetic learner clips for the short multi-turn session.

The existing anchor and repetition clips are reused. Run with tools/.venv-tts.
Texts are fictional fixtures, not real learner recordings or tutor output.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import subprocess
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios/voice_session_en.json"
MANIFEST = ROOT / "assets/student/voice_session_manifest.json"
NEW_TURNS = ("correct", "recall")


def probe_duration(path: Path) -> float:
    result = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], capture_output=True, text=True, check=True)
    return round(float(result.stdout.strip()), 3)


def fixture_text(turn: dict) -> str:
    text = turn.get("metadata", {}).get("fixture_text_for_offline_review")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"missing offline review fixture text for {turn.get('turn_id')}")
    return text


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="en-US-AvaNeural")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    scenario = json.loads(SCENARIO.read_text(encoding="utf-8"))
    if scenario.get("language") != "en-US":
        raise ValueError("this fixture renderer expects an English scenario")
    records = []
    for turn in scenario["turns"]:
        path = (SCENARIO.parent / turn["audio_path"]).resolve()
        if ROOT not in path.parents:
            raise ValueError(f"fixture path escapes workspace: {turn['audio_path']}")
        text = fixture_text(turn)
        if turn["turn_id"] in NEW_TURNS:
            if path.exists() and not args.overwrite:
                raise FileExistsError(f"refuse to overwrite {path}; use --overwrite intentionally")
            path.parent.mkdir(parents=True, exist_ok=True)
            await edge_tts.Communicate(
                text, args.voice,
                rate="+0%", pitch="+0Hz", volume="+0%",
            ).save(str(path))
            if path.stat().st_size < 100:
                raise ValueError(f"TTS returned too little audio data for {path.name}")
        if not path.is_file():
            raise FileNotFoundError(f"missing existing fixture {path}")
        records.append({
            "turn_id": turn["turn_id"],
            "probe_type": turn["probe_type"],
            "file": str(path.relative_to(ROOT)).replace("\\", "/"),
            "text_ground_truth_for_offline_review": text,
            "bytes": path.stat().st_size,
            "duration_seconds": probe_duration(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
        print(f"CHECKED {path}", flush=True)
    manifest = {
        "fixture_only": True,
        "renderer": "edge-tts",
        "renderer_version": importlib.metadata.version("edge-tts"),
        "voice_id": args.voice,
        "language": "en-US",
        "scenario_id": scenario["scenario_id"],
        "origin": "prerecorded_student_input_not_a_tutor_or_deepfake_of_a_real_person",
        "files": records,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {MANIFEST}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
