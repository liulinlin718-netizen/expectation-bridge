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
import budget as budgets

SCHEMA_VERSION = 2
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
    if (not isinstance(state, dict) or state.get("schema_version") not in (1, SCHEMA_VERSION)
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
        if task.get("status") not in ("needs_clarification", "estimating", "running", "interrupted", "completed", "cancelled", "failed"):
            raise BridgeError("Invalid stored task status.")
        try:
            validate_record({**task, "reason": "Validate stored record"})
            if "clock" in task:
                budgets.validate_clock(task["clock"])
                for key in ("raw", "initial_raw", "initial_display"):
                    budgets.time_range(task["budget"].get(key))
                budgets.context(task["budget"]["context"])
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

    def read(self, thread_id, *, reconcile_learning=False):
        if not self._path(thread_id).exists():
            return self._empty(thread_id)
        # Windows replacement can fail while a reader holds the destination
        # open. Readers share the writer lock; missing states stay side-effect free.
        with self._lock(thread_id):
            state = self._read(thread_id)
            if reconcile_learning:
                self._sync_learning(state)
            return state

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
        if state["schema_version"] == 1:
            # Preserve the original v1 bytes for an explicit downgrade. Never overwrite.
            backup = target.with_suffix(".v1-backup")
            if target.exists() and not backup.exists():
                with backup.open("xb") as handle:
                    handle.write(target.read_bytes())
            state["schema_version"] = SCHEMA_VERSION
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
            now = utc_now()
            if state.get("task"):
                budgets.transition(state["task"], "unknown", now, "Recording disabled")
            state.update(enabled=False, updated_at=now)
            self._write(state)
            return state

    def learning(self, thread_id, scope=None, project=None, clear=False):
        from calibration import Calibration, digest
        with self._lock(thread_id):
            state = self._read(thread_id)
            settings = state.get("learning", {"enabled": False, "scope": "thread", "key": digest("thread", thread_id)})
            if scope is not None:
                if scope not in {"off", "thread", "project", "machine"}:
                    raise BridgeError("Unknown learning scope.")
                if scope == "off":
                    settings = {**settings, "enabled": False}
                else:
                    if not state["enabled"]:
                        raise BridgeError("Enable this conversation before enabling learning.")
                    if scope == "project" and (not project or not Path(project).is_dir()):
                        raise BridgeError("Project learning requires --project pointing to the project directory.")
                    identity = thread_id if scope == "thread" else os.path.normcase(str(Path(project).resolve())) if scope == "project" else "local"
                    settings = {"enabled": True, "scope": scope, "key": digest(scope, identity)}
                state["learning"] = settings
                self._write(state)
            if clear:
                Calibration(self.data_dir).clear(settings)
            return Calibration(self.data_dir).summary({**settings, "enabled": settings.get("enabled", False) and state["enabled"]})

    def _sync_learning(self, state):
        if not state["enabled"] or not state.get("learning", {}).get("enabled") or not (state.get("task") or {}).get("budget"):
            return
        import sqlite3
        from calibration import Calibration
        try:
            Calibration(self.data_dir).sync(state["task"], state["learning"])
        except (OSError, ValueError, sqlite3.Error):
            state["learning_warning"] = "statistics_unavailable"  # Completion is already durable.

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
        modern = "budget" in payload or "remaining" in payload
        raw = budgets.time_range(payload.get("budget")) if "budget" in payload else None
        remaining = budgets.time_range(payload.get("remaining")) if "remaining" in payload else None
        estimate_timing = payload.get("estimate_timing", "unknown")
        if estimate_timing not in {"before_work", "after_work_started", "unknown"}:
            raise BridgeError("estimate_timing must be before_work, after_work_started or unknown.")
        data = validate_record({**payload, **({"forecast": raw or remaining} if modern else {})})
        if "activity" in payload and payload["activity"] not in {"running", "waiting", "paused"}:
            raise BridgeError("activity must be running, waiting or paused.")
        if not self.read(thread_id)["enabled"]:
            raise BridgeError("This thread is not enabled. Explicitly activate it first.")
        with self._lock(thread_id):
            state = self._read(thread_id)
            if not state["enabled"]:
                raise BridgeError("This thread was disabled before the update.")
            old = state.get("task")
            self._check_revision(payload, old)
            same = old and old["task_id"] == data["task_id"]
            if same and old["status"] in budgets.TERMINAL:
                raise ConflictError("Completed tasks are immutable; use a new task_id for follow-up work.")
            if not same and any(item["task_id"] == data["task_id"] for item in state.get("history", [])):
                raise ConflictError("This task_id was archived; use a new task_id for follow-up work.")
            if not same and old:
                old["archived_at"] = utc_now()
                state["history"] = (state.get("history", []) + [old])[-MAX_HISTORY:]
            now = utc_now()
            if modern and same and "clock" not in old:
                raise BridgeError("Legacy tasks retain their original clock; use forecast until this task finishes.")
            if same and "clock" in old and not modern:
                raise BridgeError("This task uses budget/remaining; do not send a legacy forecast.")
            if remaining and not same:
                raise BridgeError("A new task needs budget (or budget=null), not remaining.")
            signature = hashlib.sha256(json.dumps({k: v for k, v in payload.items() if k not in {"expected_revision", "reason"}}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if same and modern and old.get("last_record") == signature and old.get("turn_id") == state.get("active_turn_id"):
                self._sync_learning(state)
                return state
            task = old if same else {
                "started_at": now, "initial_forecast": None, "revision": 0,
                "revisions": [], "finished_at": None, "completion_evidence": [],
                "timing_basis": "first_record",
            }
            reason = data.pop("reason")
            prior_expectation = task.get("expectation")
            if modern:
                if not same:
                    if "budget" not in payload:
                        raise BridgeError("A new task requires budget, which may be null.")
                    task["clock"] = budgets.new_clock(now)
                    task["timing_basis"] = budgets.TIMING_BASIS
                    ctx = budgets.context(payload.get("budget_context"))
                    if ctx["model"] == "unknown" and state.get("observed_model"):
                        ctx["model"] = state["observed_model"]
                    learning = {"mode": "off", "sample_count": 0}
                    if state.get("learning", {}).get("enabled"):
                        import sqlite3
                        from calibration import Calibration
                        try:
                            learning = Calibration(self.data_dir).predict(state["learning"], data["task_id"], thread_id, raw, ctx, now, budgets.TIMING_BASIS, estimate_timing)
                        except (OSError, ValueError, sqlite3.Error):
                            learning = {"mode": "unavailable", "sample_count": 0}
                    shown = ({**raw, **learning["candidate"]} if raw and learning["mode"] == "applied" else raw)
                    task["budget"] = {"issued_at": now, "raw": raw, "initial_raw": copy.deepcopy(raw),
                                      "initial_display": copy.deepcopy(shown), "context": ctx, "learning": learning,
                                      "estimate_timing": estimate_timing,
                                      "scope_changed": False, "remaining": None}
                    data["forecast"] = shown
                else:
                    budget = task["budget"]
                    if "estimate_timing" in payload and estimate_timing != budget.get("estimate_timing", "unknown"):
                        raise BridgeError("The initial estimate timing is immutable; do not relabel a late estimate.")
                    if prior_expectation and any(prior_expectation[k] != data["expectation"][k] for k in ("outcome", "scope", "depth")):
                        budget["scope_changed"] = True
                    if "budget_context" in payload:
                        supplied_context = budgets.context(payload["budget_context"])
                        if supplied_context["model"] == "unknown":
                            supplied_context["model"] = budget["context"]["model"]
                        if supplied_context != budget["context"]:
                            raise BridgeError("Keep initial budget_context; start a new task for a different execution environment.")
                    if state.get("observed_model", budget["context"]["model"]) != budget["context"]["model"]:
                        if "model_changed" not in task["clock"]["issues"]:
                            task["clock"]["issues"].append("model_changed")
                    data["forecast"] = task["forecast"]
                    if "budget" in payload and raw != budget["raw"]:
                        budget["raw"] = raw
                        data["forecast"] = raw  # Revisions do not reuse the initial calibration multiplier.
                        budget["remaining"] = None
                    if "remaining" in payload:
                        anchor = budgets.clock_values(task["clock"], now)["run_seconds"]
                        budget["remaining"] = {"range": remaining, "anchor_seconds": anchor, "at": now}
                        data["forecast"] = ({**remaining, **{k: anchor + remaining[k] for k in ("min_seconds", "max_seconds")}} if remaining else None)
                activity = "waiting" if data["clarification"] else payload.get("activity")
                if activity:
                    budgets.transition(task, activity, now, reason)
                if remaining or (raw and (not same or raw != (old or {}).get("budget", {}).get("initial_raw"))):
                    task["clock"]["needs_refresh"] = False
                if task["clock"]["mode"] != "running":
                    task["clock"]["needs_refresh"] = True
                if not expectation_clear(data["expectation"], data["clarification"]):
                    data["forecast"] = None
                    budgets.transition(task, "waiting", now, "Awaiting scope clarification")
                task["last_record"] = signature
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
            self._sync_learning(state)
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
                self._sync_learning(state)
                return state
            if task["status"] in budgets.TERMINAL:
                raise ConflictError("Closed tasks are immutable; use a new task_id.")
            if not expectation_clear(task["expectation"], task["clarification"]):
                raise BridgeError("Resolve expectations before completion.")
            final_plan = task["plan"]
            if "plan" in payload:
                final_plan = validate_record({**task, "plan": payload["plan"], "reason": "Final milestones"})["plan"]
                if [(s["id"], s["label"]) for s in final_plan] != [(s["id"], s["label"]) for s in task["plan"]]:
                    raise BridgeError("Finish can update stage status, not remove or change the agreed plan.")
            if any(step["status"] != "completed" for step in final_plan):
                raise BridgeError("Complete the original plan steps before submitting completion evidence.")
            now = utc_now()
            budgets.transition(task, "finished", now)
            task.update(status="completed", finished_at=now, updated_at=now,
                        completion_evidence=evidence, revision=task["revision"] + 1, plan=final_plan,
                        timing_confirmed=payload.get("timing_complete") is True)
            task["revisions"].append({"revision": task["revision"], "at": now,
                                      "reason": "Explicit completion evidence submitted",
                                      "forecast": copy.deepcopy(task["forecast"]),
                                      "status": "completed", "completion_evidence": evidence})
            state["updated_at"] = now
            state["revision_counter"] = task["revision"]
            state["activity_state"] = "completed"
            self._write(state)
            self._sync_learning(state)
            return state

    def close(self, thread_id, payload):
        if payload.get("status") not in {"cancelled", "failed"}:
            raise BridgeError("close status must be cancelled or failed.")
        reason = _text(payload.get("reason"), "reason")
        with self._lock(thread_id):
            state = self._read(thread_id)
            task = state.get("task")
            if not state["enabled"] or not task or task["task_id"] != payload.get("task_id"):
                raise ConflictError("No matching enabled task to close.")
            self._check_revision(payload, task)
            if task["status"] in budgets.TERMINAL:
                return state
            now = utc_now()
            budgets.transition(task, "finished", now, reason)
            task.update(status=payload["status"], finished_at=now, updated_at=now, revision=task["revision"] + 1)
            task["revisions"].append({"revision": task["revision"], "at": now, "reason": reason, "status": task["status"]})
            state.update(updated_at=now, revision_counter=task["revision"], activity_state=task["status"])
            self._write(state)
            self._sync_learning(state)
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
                if task and task.get("clock", {}).get("mode") == "running":
                    budgets.transition(task, "unknown", now, "New turn requires an explicit activity update")
                state["active_turn_id"] = turn_id
                state["activity_state"] = "unknown"
                if isinstance(info.get("model"), str) and 0 < len(info["model"]) <= 128:
                    state["observed_model"] = info["model"]
            bound_task = (task and task["status"] not in budgets.TERMINAL and turn_id is not None
                          and task.get("turn_id") == turn_id and bound_turn == turn_id)
            if name == "Interrupt" and bound_task:
                budgets.transition(task, "paused", now, "Host interruption")
                task["status"] = "interrupted"
                task["updated_at"] = now
                task["revision"] += 1
                task["revisions"].append({"revision": task["revision"], "at": now,
                                          "reason": "Host reported interruption for the bound turn",
                                          "status": "interrupted", "forecast": copy.deepcopy(task["forecast"])})
                state["revision_counter"] = task["revision"]
                state["activity_state"] = "interrupted"
            elif name == "Stop" and bound_task:
                if task.get("clock", {}).get("mode") == "running":
                    budgets.transition(task, "unknown", now, "Turn ended without a task completion record")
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
    view["learning_settings"] = {k: state.get("learning", {}).get(k, False if k == "enabled" else "thread") for k in ("enabled", "scope")}
    if task and task.get("budget"):
        view["learning_settings"]["applies_to_current_task"] = state.get("learning", {}).get("key") == task["budget"]["learning"].get("key") and bool(state.get("learning", {}).get("enabled"))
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
    if "clock" in task:
        timestamp = task.get("finished_at") or frozen_at or (utc_now() if now is None else now)
        if not isinstance(timestamp, str):
            timestamp = _datetime(timestamp).isoformat()
        view.update(budgets.project(task, timestamp, view["enabled"]))
        # Storage keys and raw task identifiers do not belong in browser statistics.
        for key in ("id", "key", "epoch", "cohort"):
            task["budget"]["learning"].pop(key, None)
    view["last_hook"] = state.get("events", [])[-1].get("at") if state.get("events") else None
    return view


def briefing(state):
    """Small presentation payload for normal commentary, never a completion receipt."""
    task = state.get("task")
    if not state["enabled"] or not task or task["status"] in budgets.TERMINAL:
        return None
    if task.get("clarification"):
        return {"action": "ask", **task["clarification"]}
    budget = task.get("budget", {})
    estimate = task.get("forecast")
    remaining = budget.get("remaining")
    if remaining:
        estimate = remaining["range"]
    learning = budget.get("learning", {})
    return {"action": "announce", "outcome": task["expectation"]["outcome"],
            "scope": task["expectation"]["scope"], "depth": task["expectation"]["depth"],
            "next_step": next((s["label"] for s in task["plan"] if s["status"] != "completed"), None),
            "time_range": estimate, "time_kind": "remaining" if remaining else "total",
            "estimate_timing": budget.get("estimate_timing", "unknown"),
            "source": "calibrated" if learning.get("mode") == "applied" and estimate == budget.get("initial_display") else "original_plan",
            "learning_reason": learning.get("reason"), "samples": learning.get("sample_count", 0)}


def compact_view(state):
    """Bounded acknowledgements; never serialize plans, evidence or revision history."""
    task = state.get("task") or {}
    forecast = task.get("forecast")
    learning = task.get("budget", {}).get("learning", {})
    result = {"enabled": state["enabled"], "revision": task.get("revision", 0),
              "status": task.get("status", "idle"),
              "activity": task.get("clock", {}).get("mode", state.get("activity_state", "unknown")),
              "budget": [round(forecast[k], 2) for k in ("min_seconds", "max_seconds")] if forecast else None,
              "learning": learning.get("mode", "off") if state["enabled"] and state.get("learning", {}).get("enabled") else "off",
              "samples": learning.get("sample_count", 0)}
    if state.get("learning_warning"):
        result["warning"] = state["learning_warning"]
    return result
