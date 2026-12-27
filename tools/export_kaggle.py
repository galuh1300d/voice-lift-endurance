"""Build a clean, hash-manifest local bundle for a Kaggle Dataset upload.

This script never uploads anything and never calls an API. It copies curated
public repository files into a new folder *outside* the repository, skips
virtual environments, node_modules, browser-MCP helpers, scratch files and
caches, then writes KAGGLE_UPLOAD_MANIFEST.json with the size and SHA-256 of
every included file. Uploading remains a separate, explicitly authorized step.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_DIR_NAMES = {
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv-tts", "node_modules",
}
EXCLUDED_RELATIVE_DIRS = {
    "tools/mcp",          # personal browser-MCP helpers and local tab state
    "voice-lift-benchmark",  # accidental leftover nested folder
}
EXCLUDED_RELATIVE_FILES = {"debug-late-scenario.json"}
EXCLUDED_FILE_PREFIXES = ("tools/browser_mcp_",)
EXCLUDED_FILE_NAMES = {".DS_Store", "Thumbs.db", ".env"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".tmp", ".key", ".pem", ".env"}
AUDIO_SUFFIXES = {".mp3", ".wav", ".opus", ".ogg", ".flac", ".m4a"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _excluded_file(relative: Path) -> str | None:
    rel = relative.as_posix()
    name = relative.name
    if rel in EXCLUDED_RELATIVE_FILES:
        return "scratch_file"
    if rel.startswith(EXCLUDED_FILE_PREFIXES):
        return "browser_mcp_helper"
    if name in EXCLUDED_FILE_NAMES or name.startswith(".env."):
        return "environment_file"
    if relative.suffix.lower() in EXCLUDED_SUFFIXES:
        return "generated_or_secret_file"
    return None


def export_bundle(
    output: str | Path,
    root: str | Path = ROOT,
    include_run_audio: bool = False,
) -> dict[str, Any]:
    """Copy the public payload into a new/empty folder and return its manifest.

    The output folder must lie outside the repository. Nothing is overwritten.
    By default, provider-generated audio under ``runs/`` (Deepgram WAV/MP3
    output) is omitted because redistribution may be restricted by the
    provider's terms; the sanitized JSON reports and event logs are kept.
    Pass ``include_run_audio=True`` only after confirming those rights.
    """

    source = Path(root).resolve()
    target = Path(output).resolve()
    if target == source or source in target.parents:
        raise ValueError("output folder must be outside the repository")
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError("output folder must be new or empty; refusing to overwrite")

    files: list[Path] = []
    skipped: dict[str, dict[str, int]] = {}

    def record_skip(reason: str, path: Path) -> None:
        bucket = skipped.setdefault(reason, {"files": 0, "bytes": 0})
        bucket["files"] += 1
        try:
            bucket["bytes"] += path.stat().st_size
        except OSError:
            pass

    for current, dirnames, filenames in os.walk(source):
        current_path = Path(current)
        relative_dir = current_path.relative_to(source)
        kept_dirs: list[str] = []
        for name in sorted(dirnames):
            child = current_path / name
            relative = relative_dir / name
            if child.is_symlink():
                record_skip("symlink", child)
            elif name in EXCLUDED_DIR_NAMES or relative.as_posix() in EXCLUDED_RELATIVE_DIRS:
                record_skip(
                    "private_scratch_directory" if relative.as_posix() in EXCLUDED_RELATIVE_DIRS
                    else "heavy_or_generated_directory",
                    child,
                )
            else:
                kept_dirs.append(name)
        dirnames[:] = kept_dirs
        for name in sorted(filenames):
            child = current_path / name
            relative = relative_dir / name
            if child.is_symlink():
                record_skip("symlink", child)
                continue
            reason = _excluded_file(relative)
            if reason is None and not include_run_audio and relative.suffix.lower() in AUDIO_SUFFIXES:
                if relative.parts and relative.parts[0] == "runs":
                    reason = "provider_audio_excluded_by_default"
            if reason is not None:
                record_skip(reason, child)
                continue
            files.append(relative)

    target.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for relative in files:
        origin = source / relative
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, destination)
        entries.append({
            "path": relative.as_posix(),
            "bytes": origin.stat().st_size,
            "sha256": _sha256(origin),
        })

    manifest: dict[str, Any] = {
        "bundle": "VOICE-LIFT Endurance — offline role-pack benchmark v0.3",
        "generated_by": "tools/export_kaggle.py",
        "note": (
            "Clean local export only; nothing was uploaded. Review this manifest, "
            "add the chosen LICENSE and Kaggle dataset metadata, then upload separately."
        ),
        "run_audio_included": include_run_audio,
        "file_count": len(entries),
        "total_bytes": sum(item["bytes"] for item in entries),
        "skipped": dict(sorted(skipped.items())),
        "files": entries,
    }
    manifest_path = target / "KAGGLE_UPLOAD_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="export_kaggle",
        description="Copy the clean public payload into an empty folder outside the repository; never uploads.",
    )
    result.add_argument("--output", required=True, type=Path, help="new or empty folder outside the repository")
    result.add_argument(
        "--include-run-audio", action="store_true",
        help="also copy provider audio under runs/ (only after confirming redistribution rights)",
    )
    return result


def main() -> int:
    args = parser().parse_args()
    manifest = export_bundle(args.output, include_run_audio=args.include_run_audio)
    print(json.dumps({
        "output": str(args.output),
        "file_count": manifest["file_count"],
        "total_bytes": manifest["total_bytes"],
        "run_audio_included": manifest["run_audio_included"],
        "manifest": "KAGGLE_UPLOAD_MANIFEST.json",
        "skipped": manifest["skipped"],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
