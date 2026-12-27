"""Two-call, real Deepgram STT/TTS smoke test with auditable artifacts.

Run only with --live after securely configuring DEEPGRAM_API_KEY. The key is
never an argument, printed, or persisted by this driver. This is not a tutor
quality or multi-hour endurance evaluation.
"""
import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from voicelift.deepgram_rest import configured_key, synthesize, transcribe, word_error_rate

ROOT = Path(__file__).resolve().parent.parent
TEXT = "Hello Maya. I will guide you in English, one small step at a time. You can interrupt me whenever you have a question."


def audio_probe(path: Path) -> dict:
    output = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,sample_rate,channels:format=duration",
        "-of", "json", str(path),
    ], text=True)
    data = json.loads(output)
    stream = data["streams"][0]
    if float(data["format"]["duration"]) <= 0:
        raise ValueError("provider returned zero-duration audio")
    return {
        "codec": stream["codec_name"],
        "sample_rate_hz": int(stream["sample_rate"]),
        "channels": stream["channels"],
        "duration_seconds": float(data["format"]["duration"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    key = configured_key()
    if not key:
        raise ValueError("DEEPGRAM_API_KEY is not configured; use a protected local prompt")
    if args.output and args.output.exists() and any(args.output.iterdir()):
        raise ValueError("output directory must be empty or new")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    report = {
        "schema_version": "0.1",
        "run_id": run_id,
        "purpose": "actual_two_call_audio_pipeline_smoke_NOT_an_endurance_or_teaching_evaluation",
        "text": TEXT,
        "language": "en-US",
        "provider": "deepgram",
        "live": True,
        "credential_recorded": False,
        "steps": [],
    }
    output = (args.output or ROOT / "runs" / f"deepgram-live-{run_id}").resolve()
    output.mkdir(parents=True, exist_ok=False)
    try:
        print("1/2 Calling Aura-2 text to speech...", flush=True)
        audio_path = output / "aura-mentor-sample.mp3"
        tts = synthesize(TEXT, audio_path, key)
        tts["audio_format"] = audio_probe(audio_path)
        tts["local_file"] = str(audio_path.relative_to(output))
        tts["provider_model_claim"] = "performed-live-and-returned-by-API"
        print("   Audio generated and validated; calling Nova-3...", flush=True)
        stt = transcribe(audio_path, key)
        stt["reference_type"] = "known_generated_speech_script_not_included_in_request"
        stt["word_error"] = word_error_rate(TEXT, stt["transcript"])
        stt["audio_sha256_crosscheck"] = tts["audio_sha256"] == stt["audio_sha256"]
        if not stt["audio_sha256_crosscheck"]:
            raise ValueError("audio identity changed between synthesis and transcription")
        report["steps"] = [{"tts": tts}, {"stt": stt}]
        report["status"] = "completed_real_provider_smoke"
    except Exception as error:
        # Do not handle a credential value accidentally included by a dependency.
        message = str(error).replace(key, "[REDACTED]")
        report["status"] = "failed"
        report["error"] = {"type": type(error).__name__, "safe_message": message}
        if isinstance(error, OSError):
            report["error"]["provider_status"] = getattr(error, "status", None)
            report["error"]["provider_request_id"] = getattr(error, "provider_request_id", None)
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    audio_result = next((step.get("tts") for step in report["steps"] if "tts" in step), None)
    print(json.dumps({
        "status": report["status"],
        "report": str(output / "report.json"),
        "audio": str(audio_path),
        "codec": audio_result["audio_format"] if audio_result else None,
        "provider_request_ids": [next(iter(step.values()))["provenance"]["request_id"] for step in report["steps"]],
        "credential_recorded": False,
    }, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "completed_real_provider_smoke" else 2


if __name__ == "__main__":
    raise SystemExit(main())
