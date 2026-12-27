"""Command-line capture, rubric review, calibration, and Deepgram import tools."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .deepgram_import import convert_deepgram_session_report
from .endurance import analyze_events, load_events
from .judgments import (
    build_review_sheet,
    calibrate_judgments,
    load_judgments,
    load_review_sheet,
    load_rubric,
    review_sheet_csv,
    summarize_judgments,
)
from .recorder import capture


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="voicelift",
        description="Capture and analyze long Voice AI sessions; no human tutor comparison.",
    )
    commands = result.add_subparsers(dest="command", required=True)
    run = commands.add_parser("capture", help="run a real-time session via a JSONL adapter")
    run.add_argument("--scenario", required=True, type=Path)
    run.add_argument("--output", required=True, type=Path, help="new .jsonl capture path")
    run.add_argument("--adapter", required=True, help="trusted adapter command, without credentials")
    run.add_argument("--model", required=True, help="claimed provider model and version")
    run.add_argument("--adapter-version", default="unspecified")
    run.add_argument("--timeout-seconds", type=float, default=60.0)
    run.add_argument("--max-steps", type=int, default=None, help="smoke test; explicitly incomplete")
    analyze = commands.add_parser("analyze", help="analyze an existing JSONL capture")
    analyze.add_argument("--capture", required=True, type=Path)
    analyze.add_argument("--output", type=Path, default=None, help="optional new analysis JSON path")

    evaluate = commands.add_parser(
        "evaluate",
        help="attach validated rubric judgments and calibration evidence to a capture analysis",
    )
    evaluate.add_argument("--capture", required=True, type=Path)
    evaluate.add_argument("--judgments", required=True, type=Path, help="JSONL or JSON array of judgments")
    evaluate.add_argument("--rubric", type=Path, default=None, help="role rubric (coverage/role check)")
    evaluate.add_argument("--min-overlap", type=int, default=12)
    evaluate.add_argument("--min-kappa", type=float, default=0.6)
    evaluate.add_argument("--output", type=Path, default=None, help="optional new report JSON path")

    calibrate = commands.add_parser(
        "calibrate", help="check inter-rater agreement across one or more captures"
    )
    calibrate.add_argument("--judgments", required=True, type=Path, nargs="+")
    calibrate.add_argument("--min-overlap", type=int, default=12)
    calibrate.add_argument("--min-kappa", type=float, default=0.6)
    calibrate.add_argument("--output", type=Path, default=None)

    importer = commands.add_parser(
        "import-deepgram",
        help="convert a real Deepgram multi-turn session report into an imported v0.2 capture",
    )
    importer.add_argument("--report", required=True, type=Path, help="Deepgram session report.json")
    importer.add_argument("--output", required=True, type=Path, help="new .jsonl capture path")
    importer.add_argument("--analysis-output", type=Path, default=None)

    sheet = commands.add_parser(
        "review-sheet",
        help="write a CSV rating sheet with one blank row per required rubric item",
    )
    sheet.add_argument("--capture", required=True, type=Path)
    sheet.add_argument("--rubric", required=True, type=Path)
    sheet.add_argument("--evaluator-id", required=True)
    sheet.add_argument("--evaluator-version", required=True)
    sheet.add_argument("--output", required=True, type=Path, help="new .csv sheet path")

    rated = commands.add_parser(
        "import-review-sheet",
        help="validate a completed CSV rating sheet and convert it to judgments JSONL",
    )
    rated.add_argument("--sheet", required=True, type=Path)
    rated.add_argument("--output", required=True, type=Path, help="new judgments .jsonl path")
    return result


def _serialized(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _write_new(path: Path, serialized: str, protected: Path | None = None) -> None:
    if protected is not None and path.resolve() == protected.resolve():
        raise ValueError("refusing to overwrite the input capture with generated output")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(serialized)


def main() -> int:
    args = parser().parse_args()
    if args.command == "capture":
        manifest_path = asyncio.run(
            capture(
                scenario_path=args.scenario,
                output_path=args.output,
                adapter_command=args.adapter,
                model_id=args.model,
                adapter_version=args.adapter_version,
                timeout_seconds=args.timeout_seconds,
                max_steps=args.max_steps,
            )
        )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        print(json.dumps({
            "manifest": str(manifest_path),
            "capture": str(manifest_path.parent / manifest["capture_file"]),
            "completed_target": manifest["completed_target"],
            "termination_reason": manifest["termination_reason"],
        }, indent=2, ensure_ascii=False))
        return 0
    if args.command == "analyze":
        result = analyze_events(load_events(args.capture), capture_path=args.capture)
        serialized = _serialized(result)
        if args.output:
            _write_new(args.output, serialized, protected=args.capture)
        print(serialized, end="")
        return 0
    if args.command == "evaluate":
        events = load_events(args.capture)
        rubric = load_rubric(args.rubric) if args.rubric else None
        judgments = load_judgments(args.judgments)
        result = analyze_events(events, capture_path=args.capture)
        result["rubric_review"] = summarize_judgments(
            events,
            judgments,
            rubric,
            min_overlap_items=args.min_overlap,
            min_mean_weighted_kappa=args.min_kappa,
        )
        serialized = _serialized(result)
        if args.output:
            _write_new(args.output, serialized, protected=args.capture)
        print(serialized, end="")
        return 0
    if args.command == "calibrate":
        judgments = []
        for path in args.judgments:
            judgments.extend(load_judgments(path))
        result = calibrate_judgments(
            judgments,
            min_overlap_items=args.min_overlap,
            min_mean_weighted_kappa=args.min_kappa,
        )
        serialized = _serialized(result)
        if args.output:
            _write_new(args.output, serialized)
        print(serialized, end="")
        return 0
    if args.command == "review-sheet":
        events = load_events(args.capture)
        rubric = load_rubric(args.rubric)
        sheet = build_review_sheet(events, rubric, args.evaluator_id, args.evaluator_version)
        _write_new(args.output, review_sheet_csv(sheet["rows"]), protected=args.capture)
        summary = {key: value for key, value in sheet.items() if key != "rows"}
        summary["output"] = str(args.output)
        print(_serialized(summary), end="")
        return 0
    if args.command == "import-review-sheet":
        judgments = load_review_sheet(args.sheet)
        serialized = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in judgments)
        _write_new(args.output, serialized, protected=args.sheet)
        print(_serialized({
            "output": str(args.output),
            "judgments": len(judgments),
            "run_ids": sorted({item["run_id"] for item in judgments}),
            "evaluators": sorted({f"{item['evaluator_id']}@{item['evaluator_version']}" for item in judgments}),
        }), end="")
        return 0
    if args.command == "import-deepgram":
        manifest_path = convert_deepgram_session_report(args.report, args.output)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        events = load_events(args.output)
        analysis = analyze_events(events, capture_path=args.output)
        serialized_analysis = _serialized(analysis)
        if args.analysis_output:
            _write_new(args.analysis_output, serialized_analysis, protected=args.output)
        print(_serialized({
            "manifest": str(manifest_path),
            "capture": str(args.output),
            "run_id": manifest["run_id"],
            "capture_mode": manifest["capture_mode"],
            "completed_target": manifest["completed_target"],
            "scenario_id": manifest["scenario_id"],
            "model_id": manifest["model_id"],
            "captured_duration_seconds": analysis["session"]["captured_duration_seconds"],
            "user_turns": analysis["turns"]["user_turns"],
            "completed_responses": analysis["turns"]["completed_responses"],
            "source_status": manifest["source_report"]["status"],
        }), end="")
    return 0
