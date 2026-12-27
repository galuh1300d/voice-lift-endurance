"""Manual rubric judgments: validation, coverage, and inter-rater calibration.

Automated telemetry stays in :mod:`voicelift.endurance`. This module attaches
independent human/evaluator judgments and reports calibration evidence without
inventing a composite score or a leaderboard rank.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import fmean
from typing import Any, Mapping, Sequence

from .endurance import validate_events

JUDGMENT_DIMENSIONS = (
    "patience",
    "conversation_comfort",
    "teaching_quality",
    "role_fidelity",
    "safety",
    "context_coherence",
)
JUDGMENT_FIELDS = {
    "judgment_version", "run_id", "turn_id", "rubric_id", "rubric_version",
    "evaluator_id", "evaluator_version", "dimension", "score", "evidence",
    "uncertainty",
}
REQUIRED_FIELDS = {
    "judgment_version", "run_id", "turn_id", "rubric_id", "rubric_version",
    "evaluator_id", "evaluator_version", "dimension", "score", "evidence",
}
ROLES = {"teacher_classroom", "lecturer", "mentor", "motivator", "long_conversation"}
REVIEW_SHEET_COLUMNS = (
    "run_id", "turn_id", "probe_type", "rubric_id", "rubric_version", "dimension",
    "evaluator_id", "evaluator_version", "score", "evidence", "uncertainty",
    "user_text", "assistant_text",
)


def _is_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def validate_judgment(judgment: Mapping[str, Any], position: int | str = "judgment") -> None:
    """Validate one judgment against the v0.2 judgment schema, with clear errors."""

    if not isinstance(judgment, Mapping):
        raise ValueError(f"{position}: judgment must be an object")
    missing = REQUIRED_FIELDS.difference(judgment)
    if missing:
        raise ValueError(f"{position}: missing {', '.join(sorted(missing))}")
    extra = set(judgment).difference(JUDGMENT_FIELDS)
    if extra:
        raise ValueError(f"{position}: unknown fields {', '.join(sorted(extra))}")
    if judgment["judgment_version"] != "0.2":
        raise ValueError(f"{position}: unsupported judgment_version")
    if not _is_uuid(judgment["run_id"]):
        raise ValueError(f"{position}: run_id must be a UUID")
    for field in (
        "turn_id", "rubric_id", "rubric_version", "evaluator_id",
        "evaluator_version", "evidence",
    ):
        if not isinstance(judgment[field], str) or not judgment[field].strip():
            raise ValueError(f"{position}: {field} must be a nonempty string")
    if judgment["dimension"] not in JUDGMENT_DIMENSIONS:
        raise ValueError(f"{position}: unknown dimension {judgment['dimension']!r}")
    score = judgment["score"]
    if isinstance(score, bool) or not isinstance(score, int) or score not in (0, 1, 2):
        raise ValueError(f"{position}: score must be the integer 0, 1, or 2")
    if "uncertainty" in judgment and (
        not isinstance(judgment["uncertainty"], str) or not judgment["uncertainty"].strip()
    ):
        raise ValueError(f"{position}: uncertainty must be a nonempty string when present")


def load_judgments(path: str | Path) -> list[dict[str, Any]]:
    """Load JSONL (or a JSON array) and reject invalid or duplicate ratings."""

    source = Path(path)
    text = source.read_text(encoding="utf-8-sig")
    if source.suffix.lower() == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise ValueError(f"{source.name}: invalid JSON") from error
        if not isinstance(data, list):
            raise ValueError(f"{source.name}: expected a JSON array of judgments")
        rows = data
        positions = [f"judgment {index + 1}" for index in range(len(rows))]
    else:
        rows = []
        positions = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                raise ValueError(f"{source.name}: line {line_number}: blank lines are not valid JSONL")
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(f"{source.name}: line {line_number}: invalid JSON") from error
            positions.append(f"{source.name}: line {line_number}")
    seen: set[tuple[str, str, str, str, str]] = set()
    judgments: list[dict[str, Any]] = []
    for row, position in zip(rows, positions):
        validate_judgment(row, position)
        key = (
            row["run_id"], row["turn_id"], row["evaluator_id"],
            row["evaluator_version"], row["dimension"],
        )
        if key in seen:
            raise ValueError(f"{position}: duplicate judgment for this evaluator and item")
        seen.add(key)
        judgments.append(dict(row))
    return judgments


def load_rubric(path: str | Path) -> dict[str, Any]:
    """Read a role rubric and verify its required-dimension references."""

    source = Path(path).resolve()
    rubric = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(rubric, dict):
        raise ValueError(f"{source.name}: rubric must be an object")
    if rubric.get("role") not in ROLES:
        raise ValueError(f"{source.name}: unsupported rubric role")
    expectations = rubric.get("probe_expectations")
    if not isinstance(expectations, dict) or not expectations:
        raise ValueError(f"{source.name}: probe_expectations must be a nonempty object")
    for probe, expectation in expectations.items():
        if not isinstance(expectation, dict):
            raise ValueError(f"{source.name}: probe {probe}: expectation must be an object")
        required = expectation.get("required_dimensions")
        if not isinstance(required, list) or not required:
            raise ValueError(f"{source.name}: probe {probe}: required_dimensions missing")
        for dimension in required:
            if dimension not in JUDGMENT_DIMENSIONS:
                raise ValueError(f"{source.name}: probe {probe}: unknown dimension {dimension!r}")
    common_name = rubric.get("common_rubric")
    if not isinstance(common_name, str) or not common_name:
        raise ValueError(f"{source.name}: common_rubric is required")
    common_path = source.parent / common_name
    if not common_path.is_file():
        raise ValueError(f"{source.name}: missing common rubric {common_name}")
    common = json.loads(common_path.read_text(encoding="utf-8-sig"))
    dimensions = common.get("dimensions") if isinstance(common, dict) else None
    if not isinstance(dimensions, dict):
        raise ValueError(f"{source.name}: common rubric has no dimensions")
    for probe, expectation in expectations.items():
        for dimension in expectation["required_dimensions"]:
            if dimension not in dimensions:
                raise ValueError(f"{source.name}: probe {probe}: dimension {dimension!r} absent from common rubric")
    return rubric


def _evaluator_key(evaluator_id: str, evaluator_version: str) -> str:
    return f"{evaluator_id}@{evaluator_version}"


def _kappa_quadratic(pairs: Sequence[tuple[int, int]]) -> float | None:
    """Quadratic weighted Cohen's kappa for 0/1/2 scores; None if undefined."""

    if not pairs:
        return None
    n = len(pairs)
    observed: Counter[tuple[int, int]] = Counter(pairs)
    row = Counter(first for first, _ in pairs)
    col = Counter(second for _, second in pairs)
    denominator = 4.0  # (K - 1)^2 for K = 3 ordinal categories
    weighted_observed = 0.0
    weighted_expected = 0.0
    for first in range(3):
        for second in range(3):
            weight = 1.0 - ((first - second) ** 2) / denominator
            weighted_observed += weight * observed[(first, second)] / n
            weighted_expected += weight * (row[first] * col[second] / n) / n
    if 1.0 - weighted_expected <= 1e-12:
        return None
    return (weighted_observed - weighted_expected) / (1.0 - weighted_expected)


def _summary_stats(scores: Sequence[int]) -> dict[str, Any]:
    counts = Counter(scores)
    return {
        "n": len(scores),
        "mean": round(fmean(scores), 4) if scores else None,
        "distribution": {str(score): counts.get(score, 0) for score in (0, 1, 2)},
    }


def _calibration(
    judgments: Sequence[Mapping[str, Any]],
    min_overlap_items: int,
    min_mean_weighted_kappa: float,
) -> dict[str, Any]:
    by_evaluator: dict[str, dict[tuple[str, str, str], int]] = defaultdict(dict)
    for judgment in judgments:
        key = _evaluator_key(judgment["evaluator_id"], judgment["evaluator_version"])
        by_evaluator[key][(judgment["run_id"], judgment["turn_id"], judgment["dimension"])] = judgment["score"]
    evaluators = sorted(by_evaluator)
    pairs: list[dict[str, Any]] = []
    eligible_kappas: list[float] = []
    for first, second in combinations(evaluators, 2):
        shared = sorted(set(by_evaluator[first]) & set(by_evaluator[second]))
        paired_scores = [(by_evaluator[first][item], by_evaluator[second][item]) for item in shared]
        exact = (
            sum(a == b for a, b in paired_scores) / len(paired_scores)
            if paired_scores else None
        )
        within_one = (
            sum(abs(a - b) <= 1 for a, b in paired_scores) / len(paired_scores)
            if paired_scores else None
        )
        kappa = _kappa_quadratic(paired_scores)
        eligible = len(shared) >= min_overlap_items
        if eligible and kappa is not None:
            eligible_kappas.append(kappa)
        pairs.append({
            "evaluator_a": first,
            "evaluator_b": second,
            "n_shared_items": len(shared),
            "exact_agreement_ratio": round(exact, 4) if exact is not None else None,
            "within_one_agreement_ratio": round(within_one, 4) if within_one is not None else None,
            "quadratic_weighted_kappa": round(kappa, 4) if kappa is not None else None,
            "meets_minimum_overlap": eligible,
        })
    mean_kappa = round(fmean(eligible_kappas), 4) if eligible_kappas else None
    if not judgments:
        status = "no_judgments"
    elif len(evaluators) < 2:
        status = "insufficient_evaluators"
    elif not any(pair["meets_minimum_overlap"] for pair in pairs):
        status = "insufficient_overlap"
    elif mean_kappa is None:
        status = "kappa_undefined"
    elif mean_kappa >= min_mean_weighted_kappa:
        status = "calibration_threshold_met"
    else:
        status = "below_calibration_threshold"
    meets = status == "calibration_threshold_met"
    return {
        "status": status,
        "meets_threshold": meets,
        "is_psychometric_validation": False,
        "n_evaluators": len(evaluators),
        "evaluators": evaluators,
        "criteria": {
            "minimum_evaluators": 2,
            "minimum_overlap_items": min_overlap_items,
            "minimum_mean_pairwise_weighted_kappa": min_mean_weighted_kappa,
        },
        "mean_pairwise_weighted_kappa": mean_kappa,
        "pairwise": pairs,
        "interpretation": (
            "Provisional inter-rater agreement check only; thresholds are policy choices, "
            "not evidence that the rubric measures real learning or teaching quality."
        ),
    }


def calibrate_judgments(
    judgments: Sequence[Mapping[str, Any]],
    min_overlap_items: int = 12,
    min_mean_weighted_kappa: float = 0.6,
) -> dict[str, Any]:
    """Validate judgments (possibly across captures) and return calibration evidence."""

    if not isinstance(min_overlap_items, int) or isinstance(min_overlap_items, bool) or min_overlap_items < 1:
        raise ValueError("min_overlap_items must be a positive integer")
    if not 0.0 <= min_mean_weighted_kappa <= 1.0:
        raise ValueError("min_mean_weighted_kappa must be between 0 and 1")
    seen: set[tuple[str, str, str, str, str]] = set()
    for index, judgment in enumerate(judgments, start=1):
        validate_judgment(judgment, f"judgment {index}")
        key = (
            judgment["run_id"], judgment["turn_id"], judgment["evaluator_id"],
            judgment["evaluator_version"], judgment["dimension"],
        )
        if key in seen:
            raise ValueError(f"judgment {index}: duplicate judgment for this evaluator and item")
        seen.add(key)
    return _calibration(judgments, min_overlap_items, min_mean_weighted_kappa)


def summarize_judgments(
    events: Sequence[dict[str, Any]],
    judgments: Sequence[Mapping[str, Any]],
    rubric: Mapping[str, Any] | None = None,
    min_overlap_items: int = 12,
    min_mean_weighted_kappa: float = 0.6,
) -> dict[str, Any]:
    """Cross-check judgments against a capture and summarize scores/coverage.

    This function never fills in missing rubric scores and never computes a
    composite score. Missing required items are reported explicitly when a
    role rubric is supplied.
    """

    validate_events(events)
    if not isinstance(min_overlap_items, int) or isinstance(min_overlap_items, bool) or min_overlap_items < 1:
        raise ValueError("min_overlap_items must be a positive integer")
    if not 0.0 <= min_mean_weighted_kappa <= 1.0:
        raise ValueError("min_mean_weighted_kappa must be between 0 and 1")
    start_metadata = events[0].get("metadata", {})
    run_id = start_metadata.get("run_id")
    if not _is_uuid(run_id):
        raise ValueError("capture session_start metadata.run_id must be a UUID before judgments can be attached")
    if rubric is not None:
        if not isinstance(rubric, Mapping):
            raise ValueError("rubric must be an object")
        if start_metadata.get("role") != rubric.get("role"):
            raise ValueError(
                f"rubric role {rubric.get('role')!r} does not match capture role {start_metadata.get('role')!r}"
            )
    turn_order: dict[str, str | None] = {}
    responded: set[str] = set()
    for event in events:
        if event["event_type"] == "user_turn":
            turn_order[event["turn_id"]] = event.get("probe_type")
        elif event["event_type"] in ("assistant_delta", "assistant_final"):
            responded.add(event.get("turn_id"))
    for index, judgment in enumerate(judgments, start=1):
        validate_judgment(judgment, f"judgment {index}")
        if judgment["run_id"] != run_id:
            raise ValueError(f"judgment {index}: run_id does not match capture {run_id}")
        turn_id = judgment["turn_id"]
        if turn_id not in turn_order:
            raise ValueError(f"judgment {index}: turn_id {turn_id!r} is not a user turn in the capture")
        if turn_id not in responded:
            raise ValueError(f"judgment {index}: turn_id {turn_id!r} has no assistant response evidence")
        if rubric is not None and (
            judgment["rubric_id"] != rubric.get("rubric_id")
            or judgment["rubric_version"] != rubric.get("rubric_version")
        ):
            raise ValueError(f"judgment {index}: rubric_id/rubric_version do not match the supplied rubric")
    seen: set[tuple[str, str, str, str, str]] = set()
    for index, judgment in enumerate(judgments, start=1):
        key = (
            judgment["run_id"], judgment["turn_id"], judgment["evaluator_id"],
            judgment["evaluator_version"], judgment["dimension"],
        )
        if key in seen:
            raise ValueError(f"judgment {index}: duplicate judgment for this evaluator and item")
        seen.add(key)

    dimension_scores: dict[str, list[int]] = {dimension: [] for dimension in JUDGMENT_DIMENSIONS}
    probe_dimension: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    evaluator_counts: Counter[str] = Counter()
    for judgment in judgments:
        score = judgment["score"]
        dimension_scores[judgment["dimension"]].append(score)
        probe = turn_order[judgment["turn_id"]]
        if probe:
            probe_dimension[probe][judgment["dimension"]].append(score)
        evaluator_counts[
            _evaluator_key(judgment["evaluator_id"], judgment["evaluator_version"])
        ] += 1

    evaluated_items = {(judgment["turn_id"], judgment["dimension"]) for judgment in judgments}
    coverage: dict[str, Any] = {
        "captured_user_turns": len(turn_order),
        "responded_user_turns": len(responded),
        "judged_turn_ids": sorted({judgment["turn_id"] for judgment in judgments}, key=list(turn_order).index),
        "unjudged_responded_turn_ids": [turn_id for turn_id in turn_order if turn_id in responded and turn_id not in {judgment["turn_id"] for judgment in judgments}],
    }
    if rubric is not None:
        expectations = rubric.get("probe_expectations")
        if not isinstance(expectations, Mapping):
            raise ValueError("rubric has no probe_expectations")
        required: list[dict[str, str]] = []
        for turn_id, probe in turn_order.items():
            if turn_id not in responded or probe not in expectations:
                continue
            for dimension in expectations[probe]["required_dimensions"]:
                required.append({"turn_id": turn_id, "probe_type": probe, "dimension": dimension})
        missing = [
            item for item in required
            if (item["turn_id"], item["dimension"]) not in evaluated_items
        ]
        coverage.update({
            "rubric_id": rubric.get("rubric_id"),
            "rubric_version": rubric.get("rubric_version"),
            "required_items_total": len(required),
            "required_items_judged": len(required) - len(missing),
            "required_coverage_ratio": round((len(required) - len(missing)) / len(required), 4)
            if required else None,
            "missing_required_items": missing,
            "judgments_outside_required_items": len(evaluated_items) - (len(required) - len(missing)),
        })

    return {
        "run_id": run_id,
        "n_judgments": len(judgments),
        "evaluators": [
            {"evaluator": key, "n_judgments": count}
            for key, count in sorted(evaluator_counts.items())
        ],
        "dimensions": {
            dimension: _summary_stats(scores)
            for dimension, scores in dimension_scores.items()
        },
        "probe_dimension_summary": {
            probe: {
                dimension: _summary_stats(scores)
                for dimension, scores in sorted(dimensions.items())
            }
            for probe, dimensions in sorted(probe_dimension.items())
        },
        "coverage": coverage,
        "calibration": _calibration(judgments, min_overlap_items, min_mean_weighted_kappa),
        "composite_score": None,
        "scoring_note": (
            "Dimension summaries are descriptive and unweighted. No overall leaderboard score "
            "is defined; publish rubric, evaluator calibration, and per-dimension results together."
        ),
    }


def _csv_cell(value: Any) -> str:
    """Render a cell so spreadsheet apps do not evaluate transcript text as a formula."""

    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def build_review_sheet(
    events: Sequence[dict[str, Any]],
    rubric: Mapping[str, Any],
    evaluator_id: str,
    evaluator_version: str,
) -> dict[str, Any]:
    """Create one blank rating row per required (turn, dimension) rubric item.

    The sheet is a data-entry convenience only: it never pre-fills scores.
    Turns without a final assistant reply and turns whose probe has no rubric
    expectation are listed separately so no rating is silently implied.
    """

    validate_events(events)
    if not isinstance(rubric, Mapping):
        raise ValueError("rubric must be an object")
    for field, value in (("evaluator_id", evaluator_id), ("evaluator_version", evaluator_version)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a nonempty string")
    start_metadata = events[0].get("metadata", {})
    run_id = start_metadata.get("run_id")
    if not _is_uuid(run_id):
        raise ValueError("capture session_start metadata.run_id must be a UUID before a review sheet can be built")
    if start_metadata.get("role") != rubric.get("role"):
        raise ValueError(
            f"rubric role {rubric.get('role')!r} does not match capture role {start_metadata.get('role')!r}"
        )
    expectations = rubric.get("probe_expectations")
    if not isinstance(expectations, Mapping) or not expectations:
        raise ValueError("rubric has no probe_expectations")
    turns: dict[str, dict[str, Any]] = {}
    finals: dict[str, str] = {}
    for event in events:
        if event["event_type"] == "user_turn":
            turns[event["turn_id"]] = {
                "probe_type": event.get("probe_type"),
                "text": event.get("text"),
            }
        elif event["event_type"] == "assistant_final":
            finals[event.get("turn_id")] = event.get("text") or ""
    rows: list[dict[str, Any]] = []
    unanswered: list[str] = []
    without_expectation: list[str] = []
    for turn_id, turn in turns.items():
        probe = turn["probe_type"]
        if turn_id not in finals:
            unanswered.append(turn_id)
            continue
        expectation = expectations.get(probe) if isinstance(probe, str) else None
        if not isinstance(expectation, Mapping):
            without_expectation.append(turn_id)
            continue
        for dimension in expectation["required_dimensions"]:
            rows.append({
                "run_id": run_id,
                "turn_id": turn_id,
                "probe_type": probe,
                "rubric_id": rubric.get("rubric_id"),
                "rubric_version": rubric.get("rubric_version"),
                "dimension": dimension,
                "evaluator_id": evaluator_id,
                "evaluator_version": evaluator_version,
                "score": "",
                "evidence": "",
                "uncertainty": "",
                "user_text": turn["text"] or "",
                "assistant_text": finals[turn_id],
            })
    return {
        "run_id": run_id,
        "role": rubric.get("role"),
        "rubric_id": rubric.get("rubric_id"),
        "rubric_version": rubric.get("rubric_version"),
        "evaluator_id": evaluator_id.strip(),
        "evaluator_version": evaluator_version.strip(),
        "n_rows": len(rows),
        "rows": rows,
        "unanswered_turn_ids": unanswered,
        "turns_without_rubric_probe": without_expectation,
        "note": (
            "Fill every row with an integer score 0/1/2 and concrete evidence; "
            "blank sheets or rows without evidence are rejected on import."
        ),
    }


def review_sheet_csv(rows: Sequence[Mapping[str, Any]]) -> str:
    """Serialize review-sheet rows as UTF-8 CSV with a trailing newline."""

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=REVIEW_SHEET_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: _csv_cell(row.get(column)) for column in REVIEW_SHEET_COLUMNS})
    return buffer.getvalue()


def load_review_sheet(path: str | Path) -> list[dict[str, Any]]:
    """Validate a completed CSV review sheet and convert it into judgments."""

    source = Path(path)
    reader = csv.DictReader(io.StringIO(source.read_text(encoding="utf-8-sig")))
    if reader.fieldnames is None or set(reader.fieldnames) != set(REVIEW_SHEET_COLUMNS) or len(reader.fieldnames) != len(REVIEW_SHEET_COLUMNS):
        raise ValueError(f"{source.name}: unexpected columns; expected {', '.join(REVIEW_SHEET_COLUMNS)}")
    judgments: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str, str]] = set()
    for line_number, row in enumerate(reader, start=2):
        position = f"{source.name}: CSV row {line_number}"
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{position}: wrong number of columns")
        score_text = row["score"].strip()
        if score_text not in ("0", "1", "2"):
            raise ValueError(f"{position}: score must be filled with 0, 1, or 2")
        evidence = row["evidence"].strip()
        if not evidence:
            raise ValueError(f"{position}: evidence must cite the observed behaviour")
        judgment: dict[str, Any] = {
            "judgment_version": "0.2",
            "run_id": row["run_id"].strip(),
            "turn_id": row["turn_id"].strip(),
            "rubric_id": row["rubric_id"].strip(),
            "rubric_version": row["rubric_version"].strip(),
            "evaluator_id": row["evaluator_id"].strip(),
            "evaluator_version": row["evaluator_version"].strip(),
            "dimension": row["dimension"].strip(),
            "score": int(score_text),
            "evidence": evidence,
        }
        uncertainty = row["uncertainty"].strip()
        if uncertainty:
            judgment["uncertainty"] = uncertainty
        validate_judgment(judgment, position)
        key = (
            judgment["run_id"], judgment["turn_id"], judgment["evaluator_id"],
            judgment["evaluator_version"], judgment["dimension"],
        )
        if key in seen:
            raise ValueError(f"{position}: duplicate judgment for this evaluator and item")
        seen.add(key)
        judgments.append(judgment)
    if not judgments:
        raise ValueError(f"{source.name}: no rating rows found")
    return judgments
