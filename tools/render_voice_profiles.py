"""Render diverse synthetic actor voices and a small local listening gallery."""

import argparse
import asyncio
import hashlib
import html
import importlib.metadata
import json
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    source = json.loads((ROOT / "tools/voice_profiles.json").read_text(encoding="utf-8"))
    profiles = source["profiles"]
    ids = [profile["profile_id"] for profile in profiles]
    if len(ids) != len(set(ids)):
        raise ValueError("profile_id must be unique")
    folder = ROOT / "assets/voices"
    folder.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(2)
    records = []

    async def render(profile):
        output = folder / f"{profile['profile_id']}.mp3"
        partial = folder / f"{profile['profile_id']}.part"
        if output.exists() and not args.overwrite:
            raise FileExistsError(f"refuse to overwrite {output}; use --overwrite intentionally")
        async with semaphore:
            await edge_tts.Communicate(
                profile["text"], profile["voice_id"],
                rate=profile["rate"], pitch=profile["pitch"], volume="+0%",
            ).save(str(partial))
        if partial.stat().st_size < 100:
            raise ValueError("speech renderer returned too little data")
        partial.replace(output)
        record = {
            **profile,
            "file": str(output.relative_to(ROOT)).replace("\\", "/"),
            "bytes": output.stat().st_size,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "origin": "synthetic_student_or_user_audio_not_tutor_output",
        }
        print(f"WROTE {profile['profile_id']}", flush=True)
        return record

    records = await asyncio.gather(*(render(profile) for profile in profiles))
    manifest = {
        "fixture_only": True,
        "renderer": "edge-tts",
        "renderer_version": importlib.metadata.version("edge-tts"),
        "style_labels_are_intended_prompt_styles_not_measured_emotions": True,
        "profiles": records,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    cards = []
    for record in records:
        audio = html.escape(record["profile_id"] + ".mp3")
        cards.append(
            f"<article><h2>{html.escape(record['life_context'])}</h2>"
            f"<p><code>{html.escape(record['voice_id'])}</code> · {html.escape(record['probe_type'])}</p>"
            f"<audio controls preload='none' src='{audio}'></audio>"
            f"<p>{html.escape(record['text'])}</p></article>"
        )
    document = """<!doctype html><html lang='en'><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'><title>VOICE-LIFT actor gallery</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:900px;margin:35px auto;padding:0 20px;color:#18212f}article{padding:22px 0;border-top:1px solid #dde3ea}audio{width:100%;margin:10px 0}code{background:#eff2f6;padding:3px 6px;border-radius:5px}.note{background:#eef5ff;padding:16px;border-radius:10px}</style>
<h1>English synthetic actor gallery</h1><p class='note'>Inputs for future tutor tests, not model tutor performances. Synthetic voices do not establish a human's age, mental state, identity, or lived experience. Intended styles require listening and evaluation.</p>""" + "\n".join(cards)
    (folder / "index.html").write_text(document, encoding="utf-8")
    print(f"WROTE {len(records)} profiles and {folder / 'index.html'}")


if __name__ == "__main__":
    asyncio.run(main())
