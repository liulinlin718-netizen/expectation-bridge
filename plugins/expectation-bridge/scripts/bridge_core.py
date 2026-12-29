"""Thread-local expectation records. Python 3.10+, standard library only.

This module consumes the host agent's plan; it does not plan, infer intent, or
control execution. Missing thread identity is always an error for mutations.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import budget as budgets
from record_model import (
    BridgeError, BusyError, ConflictError, MAX_BYTES, SCHEMA_VERSION, _strings, _text,
    default_data_dir, expectation_clear, parse_json, record_path, utc_now, validate_record, validate_state, validate_thread,
)
from projections import briefing, build_view, compact_view  # Public controller API.

MAX_HISTORY = 20
MAX_EVENTS = 100
MAX_REVISIONS = 100


def legacy_data_dir():
    """Previous temporary default, for explicit migration only. Never auto-mutate it."""
    user_key = hashlib.sha256(str(Path.home().resolve()).encode("utf-8")).hexdigest()[:24]
    return Path(tempfile.gettempdir()) / "expectation-bridge" / user_key


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir).expanduser().resolve()

    def _path(self, thread_id):
        return record_path(self.data_dir, thread_id)

    def _empty(self, thread_id):
        return {"schema_version": SCHEMA_VERSION, "thread_id": thread_id,
                "enabled": False, "task": None, "history": [], "events": [],
                "active_turn_id": None, "revision_counter": 0, "activity_state": "unknown"}

    def read(self, thread_id, *, reconcile_learning=False):
        with self._existing(thread_id) as state:
            if reconcile_learning:
                self._sync_learning(state)
            return state

    @contextmanager
    def _existing(self, thread_id, *, activate=False):
        """One locked snapshot per operation. Inactive reads never create files."""
        if not activate and not self._path(thread_id).exists():
            yield self._empty(thread_id)
            return
        with self._lock(thread_id):
            yield self._read(thread_id)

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
            state = parse_json(raw)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise BridgeError("State is unreadable; it was not replaced.") from exc
        return validate_state(state, thread_id)

    @contextmanager
    def _lock(self, thread_id):
        path = self._path(thread_id).with_suffix(".lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Windows can lock a byte beyond EOF. Initializing it with a write
        # races another process that has already locked the first byte.
        with path.open("a+b") as handle:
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
        task = state.get("task")
        if task and len(task["revisions"]) > MAX_REVISIONS:
            task["revisions"] = task["revisions"][:1] + task["revisions"][-(MAX_REVISIONS - 1):]
        content = json.dumps(state, ensure_ascii=False, allow_nan=False).encode("utf-8")
        while len(content) > MAX_BYTES and state.get("history"):
            state["history"].pop(0)
            content = json.dumps(state, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(content) > MAX_BYTES:
            raise BridgeError("State exceeds 2 MiB. Reduce task details and retry.")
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
        with self._existing(thread_id, activate=True) as state:
            if not state["enabled"]:
                state.pop("observed_model", None)
                now = utc_now()
                # Re-enabling recording is not evidence that an old turn resumed.
                state.update(enabled=True, updated_at=now, active_turn_id=None, activity_state="unknown", last_prompt_at=None)
                state.setdefault("created_at", now)
                self._write(state)
            return state

    def disable(self, thread_id):
        with self._existing(thread_id) as state:
            if not state["enabled"]:
                return state
            now = utc_now()
            if state.get("task"):
                budgets.transition(state["task"], "unknown", now, "Recording disabled")
            state.pop("observed_model", None)
            state.update(enabled=False, updated_at=now, active_turn_id=None)
            self._write(state)
            return state

    def learning(self, thread_id, scope=None, project=None, clear=False):
        from calibration import Calibration, digest
        if clear and scope is not None:
            raise BridgeError("Clear the current learning scope separately from switching scopes.")
        with self._existing(thread_id) as state:
            settings = state.get("learning", {"enabled": False, "scope": "thread", "key": digest("thread", thread_id)})
            if not state["enabled"] and clear:
                raise BridgeError("Enable this chat before clearing learning statistics.")
            if not state["enabled"] and (scope is None or scope == "off" and not settings["enabled"]):
                return {"mode": "off", "scope": settings["scope"]}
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
                task = state.get("task")
                if (task and task["status"] not in budgets.TERMINAL and task.get("budget")
                        and state.get("learning", {}).get("enabled") and settings != state["learning"]):
                    # An opt-out is final for a live sample, even if the same scope is selected again.
                    task["learning_stopped"] = True
                    self._sync_learning(state)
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
        except (OSError, ValueError, sqlite3.Error, KeyError, ArithmeticError):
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

    def start(self, thread_id, payload, *, activate=False, before_work=False):
        """An explicit start may follow a closed task, never silently replace active work."""
        from plan_input import start_plan
        data = start_plan(payload, before_work=before_work)
        with self._existing(thread_id, activate=activate) as state:
            if not state["enabled"] and not activate:
                raise BridgeError("This thread is not enabled. Explicitly activate it first.")
            if not state["enabled"]:
                state.update(enabled=True, active_turn_id=None, activity_state="unknown", last_prompt_at=None)
                state.pop("observed_model", None)
                state.setdefault("created_at", utc_now())
            old = state.get("task")
            if old:
                if old["task_id"] == data["task_id"]:
                    raise ConflictError("Task already exists. Check status before updating it.")
                if old["status"] in budgets.TERMINAL:
                    data.setdefault("expected_revision", old["revision"])
                elif old["status"] != "needs_clarification":
                    raise ConflictError("An unfinished task exists. Check status and update or close it first.")
            return self._record(state, data)

    def update(self, thread_id, payload):
        from plan_input import revise_plan
        with self._existing(thread_id) as state:
            task = state.get("task")
            if not task or task["task_id"] != payload.get("task_id"):
                raise ConflictError("No matching current task to update.")
            self._check_revision(payload, task)
            return self._record(state, revise_plan(payload, task))

    def record(self, thread_id, payload):
        with self._existing(thread_id) as state:
            return self._record(state, payload)

    def _record(self, state, payload):
        if not state["enabled"]:
            raise BridgeError("This thread is not enabled. Explicitly activate it first.")
        modern = "budget" in payload or "remaining" in payload
        if modern and "forecast" in payload:
            raise BridgeError("Use either forecast or budget/remaining.")
        raw = budgets.time_range(payload.get("budget"))
        remaining = budgets.time_range(payload.get("remaining"))
        timing = payload.get("estimate_timing", "unknown")
        if timing not in ("before_work", "after_work_started", "unknown"):
            raise BridgeError("estimate_timing must be before_work, after_work_started or unknown.")
        data = validate_record({**payload, **({"forecast": raw or remaining} if modern else {})})
        if "activity" in payload and payload["activity"] not in ("running", "waiting", "paused"):
            raise BridgeError("activity must be running, waiting or paused.")
        old = state.get("task")
        self._check_revision(payload, old)
        same = old and old["task_id"] == data["task_id"]
        if same and old["status"] in budgets.TERMINAL:
            raise ConflictError("Completed tasks are immutable; use a new task_id for follow-up work.")
        if not same and any(item["task_id"] == data["task_id"] for item in state.get("history", [])):
            raise ConflictError("This task_id was archived; use a new task_id for follow-up work.")
        if not same and old:
            if old.get("budget") and old["status"] not in budgets.TERMINAL | {"needs_clarification"}:
                raise ConflictError("Update or close the open task before replacing it.")
            if old["status"] in budgets.TERMINAL and old.get("budget"):
                self._sync_learning(state)
                state.pop("learning_warning", None)
            old["archived_at"] = utc_now()
            state["history"] = (state.get("history", []) + [old])[-MAX_HISTORY:]
        now = utc_now()
        if same and modern and data["clarification"] and not old.get("clarification"):
            raise BridgeError("Keep the active task and use activity=waiting for a new question.")
        if modern and same and "clock" not in old:
            raise BridgeError("Legacy tasks retain their original clock; use forecast until this task finishes.")
        if same and "clock" in old and not modern:
            raise BridgeError("This task uses budget/remaining; do not send a legacy forecast.")
        if "remaining" in payload and not same:
            raise BridgeError("A new task needs budget (or budget=null), not remaining.")
        fields = {k: v for k, v in payload.items() if k not in {"expected_revision", "reason"}}
        signature = hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if (same and modern and old.get("last_record") == signature
                and old.get("turn_id") == state.get("active_turn_id")
                and ("activity" not in payload or payload["activity"] == old["clock"]["mode"])):
            self._sync_learning(state)
            return state
        task = old if same else {
            "started_at": now, "initial_forecast": None, "revision": 0,
            "revisions": [], "finished_at": None, "completion_evidence": [],
            "timing_basis": "first_record",
        }
        reason = data.pop("reason")
        if "user_change" in payload:
            if not (same and modern):
                raise BridgeError("user_change requires an existing budgeted task.")
            reason = _text(payload["user_change"], "user_change") + " · " + reason
        if modern:
            if not same:
                if "budget" not in payload:
                    raise BridgeError("A new task requires budget, which may be null.")
                task["clock"] = budgets.new_clock(now)
                task["timing_basis"] = budgets.TIMING_BASIS
                ctx = budgets.context(payload.get("budget_context"))
                if state.get("active_turn_id") and state.get("observed_model"):
                    ctx["model"] = state["observed_model"]
                learning = ({"mode": "off", "sample_count": 0} if data["clarification"] else
                            self._predict(state, data["task_id"], raw, ctx, now, timing))
                task["budget"] = budgets.initial(now, raw, ctx, learning, timing)
                data["forecast"] = copy.deepcopy(task["budget"]["initial_display"])
            else:
                self._keep_requirements(task, data, "user_change" in payload)
                try:
                    data["forecast"] = budgets.revise(task, payload, data["expectation"], now)
                except ValueError as exc:
                    raise BridgeError(str(exc)) from exc
            activity = "waiting" if data["clarification"] else payload.get("activity")
            if activity:
                task["forecast"] = data["forecast"]
                budgets.transition(task, activity, now, reason)
            if task["clock"]["mode"] != "running":
                task["clock"]["needs_refresh"] = True
            if data["clarification"]:
                data["forecast"] = None
            task["last_record"] = signature
        task.update(data)
        task["revision"] = max(state.get("revision_counter", 0), old["revision"] if old else 0) + 1
        task["updated_at"] = now
        task["turn_id"] = state.get("active_turn_id")
        task["status"] = ("needs_clarification" if not expectation_clear(task["expectation"], task["clarification"])
                          else "estimating" if task["forecast"] is None else "running")
        if (not same or not modern) and task["initial_forecast"] is None and task["forecast"] is not None:
            task["initial_forecast"] = copy.deepcopy(task["forecast"])
        task["revisions"].append({"revision": task["revision"], "at": now, "reason": reason,
                                  "forecast": copy.deepcopy(task["forecast"]),
                                  "plan": copy.deepcopy(task["plan"]),
                                  "expectation": copy.deepcopy(task["expectation"]),
                                  "status": task["status"]})
        state.update(task=task, updated_at=now, revision_counter=task["revision"],
                     activity_state="active" if task["turn_id"] else "unknown")
        self._write(state)
        if not same:
            self._sync_learning(state)
        return state

    @staticmethod
    def _keep_requirements(task, data, user_change):
        """Keep agreed deliverables independent of steps, including older plans."""
        agreed = task["expectation"].get("requirements")
        current = data["expectation"]
        if not user_change and "requirements" in current and current["requirements"] != agreed:
            raise BridgeError("Changing requirements needs a user_change describing the user's decision.")
        if agreed:
            current.setdefault("requirements", agreed)
        elif not user_change:
            # Without explicit requirements a rewrite must still account for omitted steps.
            labels = dict.fromkeys(step["label"] for step in task["plan"])
            if labels.keys() - {step["label"] for step in data["plan"]}:
                current["requirements"] = list(labels)

    def _predict(self, state, task_id, raw, ctx, now, timing):
        if not state.get("learning", {}).get("enabled"):
            return {"mode": "off", "sample_count": 0}
        import sqlite3
        from calibration import Calibration
        try:
            return Calibration(self.data_dir).predict(
                state["learning"], task_id, state["thread_id"], raw, ctx, now, budgets.TIMING_BASIS, timing)
        except (OSError, ValueError, sqlite3.Error, ArithmeticError):
            return {"mode": "unavailable", "sample_count": 0}

    def finish(self, thread_id, payload):
        if not isinstance(payload, dict):
            raise BridgeError("finish input must be a JSON object.")
        task_id = _text(payload.get("task_id"), "task_id")
        evidence = _strings(payload.get("evidence"), "evidence", True)
        with self._existing(thread_id) as state:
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
            requirements = task["expectation"].get("requirements")
            if requirements:
                if len(evidence) != len(requirements) or len(set(evidence)) != len(evidence):
                    raise BridgeError("Give distinct evidence for each requirement in order. Check --brief status.")
                evidence = [f"{item} — {proof}" for item, proof in zip(requirements, evidence)]
            final_plan = task["plan"]
            if "completed_steps" in payload:
                if "plan" in payload or payload["completed_steps"] != [s["id"] for s in final_plan]:
                    raise BridgeError("List every agreed step ID in order, or provide the final plan.")
                final_plan = [{**s, "status": "completed"} for s in final_plan]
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
        if payload.get("status") not in ("cancelled", "failed"):
            raise BridgeError("close status must be cancelled or failed.")
        reason = _text(payload.get("reason"), "reason")
        with self._existing(thread_id) as state:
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
        with self._existing(thread_id) as state:
            if not state["enabled"]:
                return state
            task = state.get("task")
            if info.get("task_id") is not None and (not task or task["task_id"] != info["task_id"]):
                return state
            if info.get("expected_revision") is not None and (not task or task["revision"] != info["expected_revision"]):
                return state
            bound_turn = state.get("active_turn_id")
            if info.get("require_bound_turn") and (not bound_turn or turn_id != bound_turn):
                return state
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
                state["last_prompt_at"] = now
                state["activity_state"] = "unknown"
                state.pop("observed_model", None)
                model = info.get("model")
                if turn_id and isinstance(model, str) and model.strip() and len(model) <= 128:
                    state["observed_model"] = model.strip()
                    if (task and task.get("budget") and task["status"] not in budgets.TERMINAL
                            and task["budget"]["context"]["model"] not in ("unknown", model.strip())
                            and "model_changed" not in task["clock"]["issues"]):
                        task["clock"]["issues"].append("model_changed")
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
                state.pop("observed_model", None)
            state["events"] = (state.get("events", []) + [{"name": name, "turn_id": turn_id,
                                "at": now, "dedupe": dedupe}])[-MAX_EVENTS:]
            state["updated_at"] = now
            self._write(state)
            state["_event_added"] = True
            return state
