"""Render v0.3 scenario turn texts into synthetic edge-tts MP3 fixtures.

Reads the canonical text-only scenarios (default: mentor core and marathon),
renders every turn's ``text`` once with ``edge-tts`` (voice ``en-US-AvaNeural``,
same voice as the existing student fixtures) into
``assets/student/v03-<role>/<scenario_id>/<turn_id>.mp3``, writes a per-scenario
``manifest.json`` (turn id, text, bytes, ffprobe duration, sha256, renderer,
voice), then writes derived audio scenarios that keep the canonical scenario
ids and add a relative ``audio_path`` per turn. ``--hour 1`` additionally
derives the first ``h01-*`` hour block of the marathon as a one-hour scenario.

These are prerecorded synthetic fixture clips, not real learner recordings and
not proof of any Voice AI behaviour. Rendering uses the free edge-tts service;
this script never calls Deepgram. Existing clips are kept unless
``--overwrite`` is passed intentionally.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIO_DIR = ROOT / "scenarios"
ASSET_ROOT = ROOT / "assets/student"
DEFAULT_VOICE = "en-US-AvaNeural"
TURN_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
RENDER_RETRIES = 3


def probe_duration(path: Path) -> float:
    result = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], capture_output=True, text=True, check=True)
    return round(float(result.stdout.strip()), 3)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _slug(role: str) -> str:
    return role.replace("_", "-")


def asset_directory(role: str, scenario: dict) -> Path:
    slug = _slug(role)
    if not re.fullmatch(r"[a-z0-9-]+", slug):
        raise ValueError(f"unsupported role slug: {role}")
    scenario_id = scenario["scenario_id"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", scenario_id):
        raise ValueError(f"unsupported scenario_id: {scenario_id}")
    directory = (ASSET_ROOT / f"v03-{slug}" / scenario_id).resolve()
    if ROOT not in directory.parents:
        raise ValueError(f"asset directory escapes workspace: {directory}")
    return directory


def audio_relative_to_scenarios(path: Path) -> str:
    return Path(os.path.relpath(path.resolve(), SCENARIO_DIR)).as_posix()


def clip_name(turn: dict) -> str:
    turn_id = turn["turn_id"]
    if not TURN_ID_PATTERN.fullmatch(turn_id):
        raise ValueError(f"turn_id is not a safe file name: {turn_id!r}")
    return f"{turn_id}.mp3"


def turn_text(turn: dict) -> str:
    text = turn.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"turn {turn.get('turn_id')} has no text to render")
    return text.strip()


def with_audio_paths(scenario: dict, clips: dict[str, Path]) -> dict:
    derived = json.loads(json.dumps(scenario))
    for turn in derived["turns"]:
        path = clips.get(turn["turn_id"])
        if path is None:
            raise KeyError(f"no rendered clip planned for {turn['turn_id']}")
        if not path.is_file():
            raise FileNotFoundError(path)
        turn["audio_path"] = audio_relative_to_scenarios(path)
    return derived


def hour_slice(marathon: dict, clips: dict[str, Path], hour: int = 1) -> dict:
    if hour != 1:
        raise ValueError("only the h01-* first-hour block is supported")
    prefix = f"h{hour:02d}-"
    turns = [turn for turn in marathon["turns"] if turn["turn_id"].startswith(prefix)]
    if not turns:
        raise ValueError("marathon has no h01-* block")
    derived = json.loads(json.dumps(marathon))
    derived["turns"] = turns
    marathon_id = marathon["scenario_id"]
    if "-marathon-" not in marathon_id:
        raise ValueError(f"unexpected marathon scenario_id: {marathon_id}")
    derived["scenario_id"] = marathon_id.replace("-marathon-", f"-hour{hour:02d}-")
    derived["target_duration_seconds"] = 3600
    derived["objectives"] = list(marathon["objectives"]) + [
        "first-hour slice (h01-* block) of the canonical marathon schedule; "
        "a one-hour capture is not eight-hour endurance evidence",
    ]
    for turn in derived["turns"]:
        if turn["turn_id"] not in clips:
            raise KeyError(f"no rendered clip planned for {turn['turn_id']}")
    return with_audio_paths(derived, clips)


def manifest_for(scenario: dict, clips: dict[str, Path], voice: str) -> dict:
    files = []
    for turn in scenario["turns"]:
        path = clips[turn["turn_id"]]
        raw = path.read_bytes()
        files.append({
            "turn_id": turn["turn_id"],
            "probe_type": turn["probe_type"],
            "file": path.resolve().relative_to(ROOT).as_posix(),
            "text": turn_text(turn),
            "bytes": len(raw),
            "duration_seconds": probe_duration(path),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
    return {
        "fixture_only": True,
        "renderer": "edge-tts",
        "renderer_version": importlib.metadata.version("edge-tts"),
        "voice_id": voice,
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "language": scenario["language"],
        "scenario_id": scenario["scenario_id"],
        "origin": "prerecorded_synthetic_edge_tts_fixture_not_a_real_learner_recording",
        "files": files,
    }


async def _render_one(turn: dict, path: Path, voice: str, overwrite: bool, semaphore: asyncio.Semaphore) -> str:
    if path.is_file() and not overwrite:
        if path.stat().st_size < 100:
            raise ValueError(f"existing clip is too small: {path}")
        return "existing"
    import edge_tts

    text = turn_text(turn)
    async with semaphore:
        last_error: Exception | None = None
        for _ in range(RENDER_RETRIES):
            partial = path.with_name(path.name + ".part")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                await edge_tts.Communicate(
                    text, voice, rate="+0%", pitch="+0Hz", volume="+0%",
                ).save(str(partial))
                if partial.stat().st_size < 100:
                    raise ValueError(f"TTS returned too little audio data for {path.name}")
                os.replace(partial, path)
                return "rendered"
            except Exception as error:  # network/service hiccup: bounded retry
                last_error = error
                try:
                    partial.unlink(missing_ok=True)
                except OSError:
                    pass
                await asyncio.sleep(1.0)
        raise RuntimeError(f"could not render {turn['turn_id']}: {last_error}") from last_error


async def render_all(jobs: list[tuple[dict, Path]], voice: str, overwrite: bool, concurrency: int) -> dict[str, str]:
    semaphore = asyncio.Semaphore(concurrency)
    results = await asyncio.gather(*(
        _render_one(turn, path, voice, overwrite, semaphore) for turn, path in jobs
    ))
    return {turn["turn_id"]: status for (turn, _), status in zip(jobs, results)}


def render_role(role: str, *, render: bool = True, overwrite: bool = False, voice: str = DEFAULT_VOICE,
                hour: int | None = None, concurrency: int = 4) -> dict:
    core_path = SCENARIO_DIR / f"{role}_core.json"
    marathon_path = SCENARIO_DIR / f"{role}_marathon.json"
    core = _load(core_path)
    marathon = _load(marathon_path)
    if core.get("role") != role or marathon.get("role") != role:
        raise ValueError(f"scenario role mismatch for {role}")
    if core.get("language") != "en-US" or marathon.get("language") != "en-US":
        raise ValueError("this fixture renderer expects en-US scenarios")
    core_dir = asset_directory(role, core)
    marathon_dir = asset_directory(role, marathon)
    core_clips = {turn["turn_id"]: core_dir / clip_name(turn) for turn in core["turns"]}
    marathon_clips = {turn["turn_id"]: marathon_dir / clip_name(turn) for turn in marathon["turns"]}
    jobs = [(turn, core_clips[turn["turn_id"]]) for turn in core["turns"]]
    jobs += [(turn, marathon_clips[turn["turn_id"]]) for turn in marathon["turns"]]
    if render:
        statuses = asyncio.run(render_all(jobs, voice, overwrite, concurrency))
    else:
        statuses = {}
    outputs: dict[str, str] = {}
    for scenario, clips, directory in ((core, core_clips, core_dir), (marathon, marathon_clips, marathon_dir)):
        for path in clips.values():
            if render and not path.is_file():
                raise FileNotFoundError(path)
        if render:
            manifest = manifest_for(scenario, clips, voice)
            (directory / "manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
            )
        derived = with_audio_paths(scenario, clips)
        target = SCENARIO_DIR / f"{role}_{'core' if scenario is core else 'marathon'}_audio.json"
        target.write_text(json.dumps(derived, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        outputs[target.name] = str(directory.relative_to(ROOT)).replace("\\", "/")
    if hour is not None:
        sliced = hour_slice(marathon, marathon_clips, hour)
        target = SCENARIO_DIR / f"{role}_hour{hour:02d}_audio.json"
        target.write_text(json.dumps(sliced, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        outputs[target.name] = str(marathon_dir.relative_to(ROOT)).replace("\\", "/")
    return {
        "role": role,
        "voice": voice,
        "clip_jobs": len(jobs),
        "clip_statuses": statuses,
        "derived_scenarios": outputs,
        "clip_directories": [
            marathon_dir.relative_to(ROOT).as_posix(),
            core_dir.relative_to(ROOT).as_posix(),
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", default="mentor")
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--overwrite", action="store_true", help="re-render clips that already exist")
    parser.add_argument("--hour", type=int, choices=[1], help="also derive the first h01-* marathon hour block")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true", help="only write derived scenarios; render nothing")
    args = parser.parse_args()
    if not 1 <= args.concurrency <= 8:
        parser.error("--concurrency must be 1..8")
    summary = render_role(
        args.role, render=not args.dry_run, overwrite=args.overwrite,
        voice=args.voice, hour=args.hour, concurrency=args.concurrency,
    )
    summary["clip_statuses"] = {
        "rendered": sum(value == "rendered" for value in summary["clip_statuses"].values()),
        "existing": sum(value == "existing" for value in summary["clip_statuses"].values()),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
