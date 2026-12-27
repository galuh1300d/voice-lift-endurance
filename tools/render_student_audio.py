"""Render student-side fixture audio with English Neural TTS.

Run with tools/.venv-tts, NOT the benchmark runtime. Text is fictional.
Artifacts are pinned by hash; TTS bytes are not assumed deterministic forever.
"""

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="en-US-AvaNeural")
    parser.add_argument("--count", type=int, default=3, choices=(1, 2, 3))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    scenario = json.loads((ROOT / "scenarios/mentor_marathon.json").read_text(encoding="utf-8"))
    if scenario["language"] != "en-US":
        raise ValueError("this fixture expects an English scenario")
    selected = [scenario["turns"][index] for index in (0, 4, 8)][:args.count]
    folder = ROOT / "assets/student"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for index, turn in enumerate(selected):
        label = ("context-anchor", "repetition", "interruption-recovery")[index]
        filename = f"h01-{label}.mp3"
        output = folder / filename
        if output.exists() and not args.overwrite:
            raise FileExistsError(f"refuse to overwrite {output}; use --overwrite intentionally")
        await edge_tts.Communicate(
            turn["text"], args.voice, rate="+0%", pitch="+0Hz", volume="+0%"
        ).save(str(output))
        if output.stat().st_size < 100:
            raise ValueError(f"TTS returned too little audio data for {filename}")
        records.append({
            "file": str(output.relative_to(ROOT)).replace("\\", "/"),
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "text": turn["text"],
            "turn_id": turn["turn_id"],
            "probe_type": turn["probe_type"],
            "bytes": output.stat().st_size,
            "audio_origin": "student_input_fixture_not_a_model_tutoring_result",
        })
        print(f"WROTE {output}", flush=True)
    manifest = {
        "fixture_only": True,
        "renderer": "edge-tts",
        "renderer_version": importlib.metadata.version("edge-tts"),
        "voice_id": args.voice,
        "language": "en-US",
        "files": records,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {folder / 'manifest.json'}; inspect audio files for perceptual quality")


if __name__ == "__main__":
    asyncio.run(main())
