"""Opt-in Deepgram STT/TTS smoke test. No --live means no API call."""
import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from voicelift.deepgram_rest import (
    ProviderError, configured_key, synthesize, transcribe, word_error_rate,
)

ROOT = Path(__file__).resolve().parent.parent


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("action", choices=["inspect", "stt", "tts", "both", "fixtures"])
    result.add_argument("--input", type=Path, default=ROOT / "assets/voices/exam_learning.mp3")
    result.add_argument("--reference", help="known English script, never included in STT request")
    result.add_argument("--text", default="Hello Maya. I can take this one step at a time with you.")
    result.add_argument("--output", type=Path, help="new artifact directory")
    result.add_argument("--live", action="store_true", help="explicitly authorize actual Deepgram API requests")
    result.add_argument("--limit", type=int, default=1, help="1..10 fixture STT requests")
    return result


def reference_for(audio: Path):
    for manifest, collection in (
        (ROOT / "assets/voices/manifest.json", "profiles"),
        (ROOT / "assets/student/manifest.json", "files"),
    ):
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for profile in data[collection]:
            if (ROOT / profile["file"]).resolve() == audio.resolve():
                return profile["text"], profile
    return None, None


def encode_report(report, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    destination = output / "report.json"
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(destination), "status": report["status"], "live_requests_attempted": report["live_requests_attempted"], "credential_exposed": False}, indent=2))
    return destination


def main():
    args = parser().parse_args()
    run = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if args.action == "inspect":
        print(json.dumps({
            "credential_configured": configured_key() is not None,
            "tts_model": "aura-2-thalia-en",
            "stt_model": "nova-3",
            "language": "en-US",
            "no_requests_sent": True,
            "next": "choose an action and add --live only after secure key configuration",
        }, indent=2))
        return 0
    output = args.output or ROOT / "runs" / f"deepgram-{uuid.uuid4().hex[:10]}"
    report = {
        "schema_version": "0.1",
        "recorded_at": run,
        "provider": "deepgram",
        "action": args.action,
        "explicit_live_opt_in": args.live,
        "live_requests_attempted": 0,
        "status": "not_requested",
        "results": [],
    }
    try:
        if not args.live:
            raise ValueError("no API request was made: add --live after secure key setup")
        api_key = configured_key()
        if api_key is None:
            raise ValueError("DEEPGRAM_API_KEY is not configured in this backend environment")
        audio = args.input.resolve()
        if output.exists() and any(output.iterdir()):
            raise ValueError("output directory must be new or empty")
        if args.action in {"stt", "both", "fixtures"}:
            if not audio.is_file():
                raise ValueError("input audio does not exist")
            if audio.suffix.lower() not in {".mp3", ".mpeg"}:
                raise ValueError("this smoke test expects the recorded MP3 fixtures")
            reference = args.reference
            items = [audio]
            provenance = "explicit_input_audio"
            if args.action == "fixtures":
                if not 1 <= args.limit <= 10:
                    raise ValueError("fixtures limit must be between 1 and 10")
                manifest = json.loads((ROOT / "assets/voices/manifest.json").read_text(encoding="utf-8"))
                items = [(ROOT / item["file"]).resolve() for item in manifest["profiles"][:args.limit]]
                provenance = "recorded_english_synthetic_actor_profiles"
            for item in items:
                current_reference = reference
                if current_reference is None:
                    current_reference, _ = reference_for(item)
                report["live_requests_attempted"] += 1
                result = transcribe(item, api_key)
                if current_reference:
                    result["transcription_comparison"] = word_error_rate(current_reference, result["transcript"])
                    result["reference_type"] = "known_tts_script_not_sent_to_stt"
                result["provenance"]["fixture_origin"] = provenance
                report["results"].append(result)
        if args.action in {"tts", "both"}:
            if configured_key() is None:
                raise ValueError("credential missing before TTS")
            output_audio = output / "aura-2-demo.mp3"
            if output_audio.exists():
                raise FileExistsError(f"refuse to overwrite {output_audio}")
            # Materialize the directory atomically before creating its audio.
            output.mkdir(parents=True, exist_ok=True)
            report["live_requests_attempted"] += 1
            tts = synthesize(args.text, output_audio, api_key)
            report["results"].append(tts)
        report["status"] = "completed_real_provider_calls" if report["results"] else "no_results"
    except (OSError, ValueError, ProviderError) as error:
        report["status"] = "failed"
        report["error"] = {"type": type(error).__name__, "message": str(error)}
        output.mkdir(parents=True, exist_ok=True)
        destination = encode_report({
            **report,
            "error": {"type": type(error).__name__, "message": str(error)},
            "disposition": "no model-quality conclusion",
        }, output)
        print(f"Deepgram smoke failed safely: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    encode_report(report, output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
