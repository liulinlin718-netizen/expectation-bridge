"""Record types, input normalization and on-disk compatibility."""
from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 2
MAX_BYTES = 2 * 1024 * 1024


class BridgeError(ValueError):
    """Invalid input, state conflict, or unavailable state."""


class ConflictError(BridgeError):
    """The caller is updating a stale revision."""


class BusyError(BridgeError):
    """State is locked; the caller may retry the operation."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _datetime(value):
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        result = datetime.fromtimestamp(value, timezone.utc)
    else:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result


def validate_thread(thread_id):
    if (not isinstance(thread_id, str) or not thread_id.strip()
            or thread_id != thread_id.strip() or len(thread_id) > 256
            or any(ord(c) < 32 for c in thread_id)):
        raise BridgeError("A nonempty independent thread_id is required; session_id is not a substitute.")
    return thread_id


def default_data_dir():
    explicit = os.environ.get("EXPECTATION_BRIDGE_DATA")
    if explicit:
        selected = Path(explicit).expanduser()
        if not selected.is_absolute():
            raise BridgeError("EXPECTATION_BRIDGE_DATA must be an absolute path shared by CLI and hooks.")
        return selected
    # Normal agent commands may not inherit PLUGIN_DATA even when hooks do.
    # User data must survive temporary cleanup, cache replacement and CODEX_HOME changes.
    return Path.home() / ".expectation-bridge"


def record_path(directory, thread_id):
    digest = hashlib.sha256(validate_thread(thread_id).encode("utf-8")).hexdigest()
    return directory / "threads" / (digest + ".json")


def _text(value, label, allow_empty=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise BridgeError(f"{label} must be a {'possibly empty ' if allow_empty else 'nonempty '}string.")
    return value.strip()


def _strings(value, label, nonempty=False):
    if not isinstance(value, list):
        raise BridgeError(f"{label} must be an array of strings.")
    result = [_text(item, label) for item in value]
    if nonempty and not result:
        raise BridgeError(f"{label} must contain at least one item.")
    return result


def expectation_clear(expectation, clarification=None):
    return (all(expectation.get(k, "").strip() for k in ("outcome", "scope", "depth"))
            and bool(expectation.get("evidence")) and not expectation.get("unresolved")
            and clarification is None)


def validate_record(payload):
    import budget as budgets
    if not isinstance(payload, dict):
        raise BridgeError("record input must be a JSON object.")
    task_id = _text(payload.get("task_id"), "task_id")
    title = _text(payload.get("title"), "title")
    expectation = payload.get("expectation")
    if not isinstance(expectation, dict):
        raise BridgeError("expectation must be an object.")
    expectation = {
        **{key: _text(expectation.get(key, ""), f"expectation.{key}", True)
           for key in ("outcome", "scope", "depth")},
        "evidence": _strings(expectation.get("evidence", []), "expectation.evidence"),
        "unresolved": _strings(expectation.get("unresolved", []), "expectation.unresolved"),
    }
    if "requirements" in payload["expectation"]:
        requirements = _strings(payload["expectation"]["requirements"], "requirements", True)
        if len(set(requirements)) != len(requirements):
            raise BridgeError("List each requirement once.")
        expectation["requirements"] = requirements
    clarification = payload.get("clarification")
    if clarification is not None:
        if not isinstance(clarification, dict):
            raise BridgeError("clarification must be an object or null.")
        clarification = {
            "question": _text(clarification.get("question"), "clarification.question"),
            "options": _strings(clarification.get("options", []), "clarification.options"),
        }
        options = clarification["options"]
        if len(options) == 1 or len(options) != len(set(options)):
            raise BridgeError("Ask an open question or give at least two distinct choices.")
    if not expectation_clear(expectation, clarification) and clarification is None:
        raise BridgeError("Unclear expectations require one focused clarification.")
    plan = payload.get("plan")
    if not isinstance(plan, list):
        raise BridgeError("plan must be an array of original plan steps.")
    normalized_plan = []
    for step in plan:
        if not isinstance(step, dict) or step.get("status") not in ("pending", "in_progress", "completed"):
            raise BridgeError("Each plan step requires id, label and a valid status.")
        normalized_plan.append({"id": _text(step.get("id"), "plan.id"),
                                "label": _text(step.get("label"), "plan.label"),
                                "status": step["status"]})
    if len({s["id"] for s in normalized_plan}) != len(normalized_plan):
        raise BridgeError("Plan step ids must be unique.")
    forecast = payload.get("forecast")
    if forecast is not None and not expectation_clear(expectation, clarification):
        raise BridgeError("Resolve expectations before publishing a forecast; use forecast=null while clarifying.")
    if forecast is not None:
        try:
            forecast = budgets.time_range(forecast)
        except (ValueError, OverflowError) as exc:
            raise BridgeError(str(exc)) from exc
    return {"task_id": task_id, "title": title, "expectation": expectation,
            "clarification": clarification, "plan": normalized_plan,
            "forecast": forecast, "reason": _text(payload.get("reason"), "reason")}


def validate_state(state, thread_id=None):
    """Check persisted structures consumed by writers and the read-only view."""
    import budget as budgets
    if (not isinstance(state, dict) or type(state.get("schema_version")) is not int
            or state["schema_version"] not in (1, SCHEMA_VERSION)
            or not isinstance(state.get("enabled"), bool)):
        raise BridgeError("Unsupported record schema.")
    identity = validate_thread(state.get("thread_id"))
    if thread_id is not None and identity != thread_id:
        raise BridgeError("State identity does not match this thread.")
    counter = state.get("revision_counter", 0)
    if type(counter) is not int or counter < 0:
        raise BridgeError("Invalid stored revision counter.")
    settings = state.get("learning")
    if settings is not None and (not isinstance(settings, dict)
            or not isinstance(settings.get("enabled"), bool)
            or settings.get("scope") not in ("thread", "project", "machine")
            or not isinstance(settings.get("key"), str)):
        raise BridgeError("Invalid stored learning settings.")
    for key in ("history", "events"):
        items = state.get(key, [])
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise BridgeError(f"Stored {key} must be an array of objects.")
    for task in [state.get("task"), *state.get("history", [])]:
        if task is None:
            continue
        if (not isinstance(task, dict) or type(task.get("revision")) is not int
                or task["revision"] < 1 or "initial_forecast" not in task):
            raise BridgeError("Invalid stored task revision or forecast history.")
        revisions = task.get("revisions")
        if not isinstance(revisions, list) or any(not isinstance(item, dict) for item in revisions):
            raise BridgeError("Stored task revisions must be an array of objects.")
        if task.get("status") not in ("needs_clarification", "estimating", "running", "interrupted", "completed", "cancelled", "failed"):
            raise BridgeError("Invalid stored task status.")
        try:
            validate_record({**task, "reason": "Validate stored record"})
            if "clock" in task:
                budgets.validate_clock(task["clock"])
                budgets.validate_budget(task["budget"])
                if task["clock"]["mode"] == "finished" and task["status"] not in budgets.TERMINAL:
                    raise BridgeError("Invalid stored task clock.")
            _datetime(task["started_at"])
            if task.get("finished_at"):
                _datetime(task["finished_at"])
            if state.get("updated_at"):
                _datetime(state["updated_at"])
        except BridgeError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
            raise BridgeError("Stored task fields or timing are invalid.") from exc
    return state


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BridgeError("Duplicate JSON key in source record: " + key)
        result[key] = value
    return result


def parse_json(raw):
    def invalid_number(value):
        raise BridgeError("Non-finite JSON number: " + value)

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            invalid_number(value)
        return number

    return json.loads(raw, object_pairs_hook=_strict_object, parse_constant=invalid_number, parse_float=finite_float)
