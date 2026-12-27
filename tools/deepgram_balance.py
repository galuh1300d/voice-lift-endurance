"""Read-only Deepgram account balance lookup; never generates AI/audio usage."""
from __future__ import annotations

import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from voicelift.deepgram_rest import configured_key

ROOT = Path(__file__).resolve().parent.parent
REQUEST_OPTIONS = {"timeout": 15.0, "max_retries": 0, "retry_remote_protocol_errors": False}


def field(entity, name):
    if isinstance(entity, dict):
        return entity.get(name)
    return getattr(entity, name, None)


def inspect_balance(client, project_id=None, project_index=None):
    """At most one project-list and one balance read, with no generation."""
    report = {
        "schema_version": "0.1",
        "status": "failed",
        "source": "Deepgram SDK 7.24.0 official management endpoints",
        "sdk_operations": [],
        "credential_recorded": False,
        "model_or_audio_generation": False,
        "balances": [],
    }
    phase = "list_projects"
    try:
        resources = client.manage.v1.projects
        listing = resources.list(request_options=REQUEST_OPTIONS)
        report["sdk_operations"].append("list_projects")
        raw_projects = field(listing, "projects") or []
        projects = []
        for index, item in enumerate(raw_projects):
            identifier = field(item, "project_id")
            if not isinstance(identifier, str) or not identifier.strip():
                raise ValueError("provider_project_missing_project_id")
            projects.append({
                "project_id": identifier.strip(),
                "name": field(item, "name"),
                "index": index,
            })
        report["accessible_project_count"] = len(projects)
        if not projects:
            report["status"] = "no_accessible_project"
            return report
        selected = None
        if project_id is not None:
            selected = next((item for item in projects if item["project_id"] == project_id), None)
            if selected is None:
                report["status"] = "project_not_accessible_via_this_key"
                return report
        elif project_index is not None:
            if isinstance(project_index, bool) or not isinstance(project_index, int) or not 0 <= project_index < len(projects):
                raise ValueError("project index is outside the available project list")
            selected = projects[project_index]
        elif len(projects) == 1:
            selected = projects[0]
        else:
            report["status"] = "project_selection_required"
            report["candidates"] = projects
            return report
        report["project"] = selected
        phase = "list_balances"
        response = resources.billing.balances.list(
            selected["project_id"], request_options=REQUEST_OPTIONS
        )
        report["sdk_operations"].append("list_balances")
        raw_balances = field(response, "balances")
        if raw_balances is None:
            raw_balances = []
        if not isinstance(raw_balances, (list, tuple)):
            raise ValueError("provider_balance_entry_has_invalid_shape")
        for item in raw_balances:
            amount = field(item, "amount")
            units = field(item, "units")
            if amount is None:
                report["balances"].append({"amount": None, "units": units})
            elif isinstance(amount, bool) or not isinstance(amount, (int, float)):
                raise ValueError("provider_balance_amount_must_be_numeric")
            else:
                # Do not copy balance or purchase-order identifiers.
                report["balances"].append({"amount": amount, "units": units})
        report["status"] = "completed_balance_read"
    except Exception as error:
        report["error"] = {
            "phase": phase,
            "type": type(error).__name__,
        }
        code = getattr(error, "status_code", None)
        if isinstance(code, int) and not isinstance(code, bool):
            report["error"]["http_status"] = code
        # Deliberately retain no raw response body, headers, tracebacks or key.
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True, help="Explicitly enable read-only provider requests")
    parser.add_argument("--project-id", help="Select an authorized project when more than one is accessible")
    parser.add_argument("--project-index", type=int, help="Zero-based candidate index when --project-id is inconvenient")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    key = configured_key()
    if not key:
        raise ValueError("No DEEPGRAM_API_KEY is configured for the authorized local child process")
    report = inspect_balance(
        __import__("deepgram").DeepgramClient(api_key=key),
        project_id=args.project_id,
        project_index=args.project_index,
    )
    report["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    destination = (args.output or ROOT / "runs" / f"balance-{uuid.uuid4().hex}.json").resolve()
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if key in serialized:
        raise RuntimeError("Refusing to write a credential-bearing balance report")
    destination.write_text(serialized, encoding="utf-8")
    print(json.dumps({"status": report["status"], "balances": report.get("balances", []), "report": str(destination), "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["status"] == "completed_balance_read" else 3


if __name__ == "__main__":
    raise SystemExit(main())
