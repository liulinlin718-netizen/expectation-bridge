"""Thread-local expectation records. Python 3.10+, standard library only.

This module consumes the host agent's plan; it does not plan, infer intent, or
control execution. Missing thread identity is always an error for mutations.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
MAX_HISTORY = 20
MAX_EVENTS = 100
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
    clarification = payload.get("clarification")
    if clarification is not None:
        if not isinstance(clarification, dict):
            raise BridgeError("clarification must be an object or null.")
        clarification = {
            "question": _text(clarification.get("question"), "clarification.question"),
            "options": _strings(clarification.get("options"), "clarification.options"),
        }
        if len(clarification["options"]) != 2 or len(set(clarification["options"])) != 2:
            raise BridgeError("clarification.options must contain two distinct concrete options.")
    if not expectation_clear(expectation, clarification) and clarification is None:
        raise BridgeError("Unclear expectations require one focused clarification with two options.")
    plan = payload.get("plan")
    if not isinstance(plan, list):
        raise BridgeError("plan must be an array of original plan steps.")
    normalized_plan = []
    for step in plan:
        if not isinstance(step, dict) or step.get("status") not in {"pending", "in_progress", "completed"}:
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
        if not isinstance(forecast, dict):
            raise BridgeError("forecast must be an object or null.")
        minimum, maximum = forecast.get("min_seconds"), forecast.get("max_seconds")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
               for v in (minimum, maximum)):
            raise BridgeError("Forecast seconds must be finite numbers.")
        if minimum < 0 or maximum <= 0 or minimum > maximum:
            raise BridgeError("Forecast requires 0 <= min_seconds <= max_seconds and max_seconds > 0.")
        forecast = {"min_seconds": minimum, "max_seconds": maximum,
                    "basis": _text(forecast.get("basis"), "forecast.basis")}
    return {"task_id": task_id, "title": title, "expectation": expectation,
            "clarification": clarification, "plan": normalized_plan,
            "forecast": forecast, "reason": _text(payload.get("reason"), "reason")}


def validate_state(state, thread_id=None):
    """Check persisted structures consumed by writers and the read-only view."""
    if (not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION
            or not isinstance(state.get("enabled"), bool)):
        raise BridgeError("Unsupported record schema.")
    identity = validate_thread(state.get("thread_id"))
    if thread_id is not None and identity != thread_id:
        raise BridgeError("State identity does not match this thread.")
    counter = state.get("revision_counter", 0)
    if type(counter) is not int or counter < 0:
        raise BridgeError("Invalid stored revision counter.")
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
        if task.get("status") not in ("needs_clarification", "estimating", "running", "interrupted", "completed"):
            raise BridgeError("Invalid stored task status.")
        try:
            validate_record({**task, "reason": "Validate stored record"})
            build_view({**state, "task": task})
        except BridgeError:
            raise
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise BridgeError("Stored task fields or timing are invalid.") from exc
    return state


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


def legacy_data_dir():
    """Previous temporary default, for explicit migration only. Never auto-mutate it."""
    user_key = hashlib.sha256(str(Path.home().resolve()).encode("utf-8")).hexdigest()[:24]
    return Path(tempfile.gettempdir()) / "expectation-bridge" / user_key


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir).expanduser().resolve()

    def _path(self, thread_id):
        validate_thread(thread_id)
        digest = hashlib.sha256(thread_id.encode("utf-8")).hexdigest()
        return self.data_dir / "threads" / (digest + ".json")

    def _empty(self, thread_id):
        return {"schema_version": SCHEMA_VERSION, "thread_id": thread_id,
                "enabled": False, "task": None, "history": [], "events": [],
                "active_turn_id": None, "revision_counter": 0, "activity_state": "unknown"}

    def read(self, thread_id):
        if not self._path(thread_id).exists():
            return self._empty(thread_id)
        # Windows replacement can fail while a reader holds the destination
        # open. Readers share the writer lock; missing states stay side-effect free.
        with self._lock(thread_id):
            return self._read(thread_id)

    def _read(self, thread_id):
        path = self._path(thread_id)
        try:
            with path.open("r", encoding="utf-8") as handle:
                raw = handle.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return self._empty(thread_id)
        if len(raw.encode("utf-8")) > MAX_BYTES:
            raise BridgeError("State exceeds the size limit.")
        try:
            state = json.loads(raw)
        except (ValueError, UnicodeError) as exc:
            raise BridgeError("State is unreadable; it was not replaced.") from exc
        return validate_state(state, thread_id)

    @contextmanager
    def _lock(self, thread_id):
        path = self._path(thread_id).with_suffix(".lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+b") as handle:
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            deadline = time.monotonic() + 0.4
            while True:
                try:
                    handle.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise BusyError("State is busy; retry the update.") from exc
                    time.sleep(0.01)
            try:
                yield
            finally:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _write(self, state):
        target = self._path(state["thread_id"])
        content = json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        if len(content) > MAX_BYTES:
            raise BridgeError("State exceeds the size limit; start a new task to archive old revisions.")
        fd, name = tempfile.mkstemp(prefix=".record-", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, target)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def activate(self, thread_id):
        with self._lock(thread_id):
            state = self._read(thread_id)
            if not state["enabled"]:
                now = utc_now()
                # Re-enabling recording is not evidence that an old turn resumed.
                state.update(enabled=True, updated_at=now, active_turn_id=None, activity_state="unknown")
                state.setdefault("created_at", now)
                self._write(state)
            return state

    def disable(self, thread_id):
        state = self.read(thread_id)
        if not state["enabled"]:
            return state
        with self._lock(thread_id):
            state = self._read(thread_id)
            state.update(enabled=False, updated_at=utc_now())
            self._write(state)
            return state

    @staticmethod
    def _check_revision(payload, task):
        if task is not None and "expected_revision" not in payload:
            raise ConflictError(f"An existing task requires expected_revision; read status and use revision {task['revision']}.")
        if "expected_revision" in payload:
            revision = payload["expected_revision"]
            if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
                raise BridgeError("expected_revision must be a nonnegative integer.")
            actual = task["revision"] if task else 0
            if revision != actual:
                raise ConflictError(f"Stale revision: expected {revision}, current {actual}.")

    def record(self, thread_id, payload):
        data = validate_record(payload)
        if not self.read(thread_id)["enabled"]:
            raise BridgeError("This thread is not enabled. Explicitly activate it first.")
        with self._lock(thread_id):
            state = self._read(thread_id)
            if not state["enabled"]:
                raise BridgeError("This thread was disabled before the update.")
            old = state.get("task")
            self._check_revision(payload, old)
            same = old and old["task_id"] == data["task_id"]
            if same and old["status"] == "completed":
                raise ConflictError("Completed tasks are immutable; use a new task_id for follow-up work.")
            if not same and any(item["task_id"] == data["task_id"] for item in state.get("history", [])):
                raise ConflictError("This task_id was archived; use a new task_id for follow-up work.")
            if not same and old:
                old["archived_at"] = utc_now()
                state["history"] = (state.get("history", []) + [old])[-MAX_HISTORY:]
            now = utc_now()
            task = old if same else {
                "started_at": now, "initial_forecast": None, "revision": 0,
                "revisions": [], "finished_at": None, "completion_evidence": [],
                "timing_basis": "first_record",
            }
            reason = data.pop("reason")
            task.update(data)
            task["revision"] = max(state.get("revision_counter", 0), old["revision"] if old else 0) + 1
            task["updated_at"] = now
            task["turn_id"] = state.get("active_turn_id")
            task["status"] = ("needs_clarification" if not expectation_clear(task["expectation"], task["clarification"])
                              else "estimating" if task["forecast"] is None else "running")
            if task["initial_forecast"] is None and task["forecast"] is not None:
                task["initial_forecast"] = copy.deepcopy(task["forecast"])
            task["revisions"].append({"revision": task["revision"], "at": now, "reason": reason,
                                      "forecast": copy.deepcopy(task["forecast"]),
                                      "plan": copy.deepcopy(task["plan"]),
                                      "expectation": copy.deepcopy(task["expectation"]),
                                      "status": task["status"]})
            state.update(task=task, updated_at=now, revision_counter=task["revision"],
                         activity_state="active" if task["turn_id"] else "unknown")
            self._write(state)
            return state

    def finish(self, thread_id, payload):
        if not isinstance(payload, dict):
            raise BridgeError("finish input must be a JSON object.")
        task_id = _text(payload.get("task_id"), "task_id")
        evidence = _strings(payload.get("evidence"), "evidence", True)
        if not self.read(thread_id)["enabled"]:
            raise BridgeError("This thread is not enabled.")
        with self._lock(thread_id):
            state = self._read(thread_id)
            if not state["enabled"]:
                raise BridgeError("This thread was disabled before the update.")
            task = state.get("task")
            if not task or task["task_id"] != task_id:
                raise ConflictError("Task identity no longer matches the current task.")
            self._check_revision(payload, task)
            if task["status"] == "completed":
                return state
            if not expectation_clear(task["expectation"], task["clarification"]):
                raise BridgeError("Resolve expectations before completion.")
            if any(step["status"] != "completed" for step in task["plan"]):
                raise BridgeError("Complete the original plan steps before submitting completion evidence.")
            now = utc_now()
            task.update(status="completed", finished_at=now, updated_at=now,
                        completion_evidence=evidence, revision=task["revision"] + 1)
            task["revisions"].append({"revision": task["revision"], "at": now,
                                      "reason": "Explicit completion evidence submitted",
                                      "forecast": copy.deepcopy(task["forecast"]),
                                      "status": "completed", "completion_evidence": evidence})
            state["updated_at"] = now
            state["revision_counter"] = task["revision"]
            state["activity_state"] = "completed"
            self._write(state)
            return state

    def note_event(self, thread_id, event, turn_id=None):
        """Record host activity. Only a matching bound turn can mark interruption.

        A dict event can provide task_id/expected_revision for race protection.
        Unbound callbacks never mutate semantic task state.
        """
        info = {"name": event} if isinstance(event, str) else dict(event)
        name = _text(info.get("name"), "event.name")
        if name not in {"UserPromptSubmit", "PostToolUse", "Stop", "Interrupt"}:
            raise BridgeError("Unsupported hook event.")
        if turn_id is not None:
            turn_id = _text(turn_id, "turn_id")
        tool_use_id = info.get("tool_use_id")
        if tool_use_id is not None:
            tool_use_id = _text(tool_use_id, "tool_use_id")
        state = self.read(thread_id)
        if not state["enabled"]:
            return state
        with self._lock(thread_id):
            state = self._read(thread_id)
            if not state["enabled"]:
                return state
            task = state.get("task")
            if info.get("task_id") is not None and (not task or task["task_id"] != info["task_id"]):
                return state
            if info.get("expected_revision") is not None and (not task or task["revision"] != info["expected_revision"]):
                return state
            bound_turn = state.get("active_turn_id")
            if name != "UserPromptSubmit" and turn_id and bound_turn and turn_id != bound_turn:
                return state
            dedupe = [name, turn_id,
                      task.get("task_id") if task else None,
                      task.get("revision") if task and name == "PostToolUse" else None]
            if name == "PostToolUse" and tool_use_id is not None:
                dedupe = [name, turn_id, "tool_use_id", tool_use_id]
            # Without a turn id, separate prompts cannot be distinguished.
            can_dedupe = turn_id is not None or name == "PostToolUse"
            if can_dedupe and any(
                    (item.get("name") == name and item.get("turn_id") == turn_id)
                    if name == "UserPromptSubmit" else item.get("dedupe") == dedupe
                    for item in state.get("events", [])):
                return state
            now = utc_now()
            if name == "UserPromptSubmit":
                state["active_turn_id"] = turn_id
                state["activity_state"] = "unknown"
            bound_task = (task and task["status"] != "completed" and turn_id is not None
                          and task.get("turn_id") == turn_id and bound_turn == turn_id)
            if name == "Interrupt" and bound_task:
                task["status"] = "interrupted"
                task["updated_at"] = now
                task["revision"] += 1
                task["revisions"].append({"revision": task["revision"], "at": now,
                                          "reason": "Host reported interruption for the bound turn",
                                          "status": "interrupted", "forecast": copy.deepcopy(task["forecast"])})
                state["revision_counter"] = task["revision"]
                state["activity_state"] = "interrupted"
            elif name == "Stop" and bound_task:
                state["activity_state"] = "turn_stopped"
            if name in {"Stop", "Interrupt"} and turn_id is not None and bound_turn == turn_id:
                # Later explicit edits cannot revive a turn whose terminal event arrived.
                state["active_turn_id"] = None
            state["events"] = (state.get("events", []) + [{"name": name, "turn_id": turn_id,
                                "at": now, "dedupe": dedupe}])[-MAX_EVENTS:]
            state["updated_at"] = now
            self._write(state)
            state["_event_added"] = True
            return state


def build_view(state, now=None):
    """Read-only UI projection; milestones never imply percentage of effort."""
    task = copy.deepcopy(state.get("task"))
    view = {"schema_version": SCHEMA_VERSION, "enabled": bool(state.get("enabled")),
            "thread_id": state.get("thread_id"), "task": task,
            "elapsed_seconds": 0, "remaining_range": None, "completed_steps": 0,
            "total_steps": 0, "forecast_stale": False,
            "updated_at": state.get("updated_at"), "status": "idle" if state.get("enabled") else "disabled"}
    view["activity_state"] = state.get("activity_state", "unknown")
    if not task:
        return view
    # A disabled view is a receipt of the last record, not a live task timer.
    frozen_at = state.get("updated_at") if not view["enabled"] else None
    end = _datetime(task.get("finished_at") or frozen_at or (utc_now() if now is None else now))
    elapsed = max(0, int((end - _datetime(task["started_at"])).total_seconds()))
    forecast = task.get("forecast")
    stale = bool(forecast and elapsed > forecast["max_seconds"] and task["status"] != "completed")
    remaining = None
    if (view["enabled"] and forecast and not stale
            and view["activity_state"] != "turn_stopped"
            and task["status"] not in {"needs_clarification", "interrupted", "completed"}):
        remaining = {"min_seconds": max(0, forecast["min_seconds"] - elapsed),
                     "max_seconds": max(0, forecast["max_seconds"] - elapsed)}
    view.update(elapsed_seconds=elapsed, remaining_range=remaining,
                completed_steps=sum(step["status"] == "completed" for step in task["plan"]),
                total_steps=len(task["plan"]), forecast_stale=stale,
                status=("disabled" if not view["enabled"] else
                        "forecast_stale" if stale and task["status"] == "running" else task["status"]))
    return view
