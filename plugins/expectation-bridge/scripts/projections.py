"""Read-only projections. Keep budgets, remaining time and completion distinct."""
from __future__ import annotations

import copy

import budget as budgets
from record_model import SCHEMA_VERSION, _datetime, utc_now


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
        settings = state.get("learning", {})
        view["learning_settings"]["applies_to_current_task"] = bool(
            view["enabled"] and settings.get("enabled") and not task.get("learning_stopped")
            and settings["key"] == task["budget"]["learning"].get("key"))
    if not task:
        return view
    # A disabled view is a receipt of the last record, not a live task timer.
    frozen_at = state.get("updated_at") if not view["enabled"] else None
    end = _datetime(task.get("finished_at") or frozen_at or (utc_now() if now is None else now))
    view.update(completed_steps=sum(step["status"] == "completed" for step in task["plan"]),
                total_steps=len(task["plan"]),
                last_hook=state["events"][-1].get("at") if state.get("events") else None)
    if "clock" in task:
        view.update(budgets.project(task, end.isoformat(), view["enabled"]))
        for key in ("id", "key", "epoch", "cohort"):
            task["budget"]["learning"].pop(key, None)
        return view
    # Schema 1 tasks retain the original wall clock.
    elapsed = max(0, int((end - _datetime(task["started_at"])).total_seconds()))
    forecast = task.get("forecast")
    stale = bool(forecast and elapsed >= forecast["max_seconds"] and task["status"] not in budgets.TERMINAL)
    remaining = None
    if (view["enabled"] and forecast and not stale
            and view["activity_state"] != "turn_stopped"
            and task["status"] not in budgets.TERMINAL | {"needs_clarification", "interrupted"}):
        remaining = {"min_seconds": max(0, forecast["min_seconds"] - elapsed),
                     "max_seconds": max(0, forecast["max_seconds"] - elapsed)}
    view.update(elapsed_seconds=elapsed, remaining_range=remaining, forecast_stale=stale,
                status=("disabled" if not view["enabled"] else
                        "forecast_stale" if stale and task["status"] == "running" else task["status"]))
    return view


def panel_view(state, now=None):
    """A panel needs current milestones and reasons, never earlier plan snapshots."""
    task = state.get("task") if state["enabled"] else None
    if task:
        revisions = [{k: row[k] for k in ("at", "reason", "forecast", "revision") if k in row}
                     for row in task["revisions"]]
        task = {**task, "revisions": revisions}
        for key in ("turn_id", "last_record", "task_id"):
            task.pop(key, None)
    return build_view({**state, "task": task}, now)


def _visible_forecast(state, task, now):
    if not state["enabled"] or not task.get("forecast") or task["status"] in budgets.TERMINAL:
        return None
    clock = task.get("clock")
    if clock and (clock["mode"] != "running" or clock["needs_refresh"]):
        return None
    if not clock and (state.get("activity_state") == "turn_stopped" or task["status"] == "interrupted"):
        return None
    if now is not None:
        elapsed = (budgets.clock_values(clock, now)["run_seconds"] if clock else
                   budgets.seconds_between(task["started_at"], now))
        if elapsed >= task["forecast"]["max_seconds"]:
            return None
    return task["forecast"]


def briefing(state, now=None):
    """Small presentation payload for normal commentary, never a completion receipt."""
    task = state.get("task")
    if not state["enabled"] or not task or task["status"] in budgets.TERMINAL:
        return None
    if task.get("clarification"):
        return {"action": "ask", **task["clarification"]}
    budget = task.get("budget", {})
    estimate = _visible_forecast(state, task, now)
    remaining = budget.get("remaining")
    if estimate and now is not None:
        elapsed = (budgets.clock_values(task["clock"], now)["run_seconds"] if "clock" in task else
                   budgets.seconds_between(task["started_at"], now))
        estimate = {**estimate, **{k: max(0, estimate[k] - elapsed) for k in ("min_seconds", "max_seconds")}}
    elif estimate and remaining:
        estimate = remaining["range"]
    learning = budget.get("learning", {})
    return {"action": "announce", "outcome": task["expectation"]["outcome"],
            "scope": task["expectation"]["scope"], "depth": task["expectation"]["depth"],
            "next_step": next((s["label"] for s in task["plan"] if s["status"] != "completed"), None),
            "time_range": estimate, "time_kind": "remaining" if remaining or now is not None else "total",
            "estimate_timing": budget.get("estimate_timing", "unknown"),
            "source": "calibrated" if estimate and not remaining and learning.get("mode") == "applied" and task["forecast"] == budget.get("initial_display") else "original_plan",
            "learning_reason": learning.get("reason"), "samples": learning.get("sample_count", 0)}


def compact_view(state, now=None):
    """Bounded acknowledgements; never serialize plans, evidence or revision history."""
    task = state.get("task") or {}
    forecast = _visible_forecast(state, task, now)
    learning = task.get("budget", {}).get("learning", {})
    result = {"enabled": state["enabled"], "task_id": task.get("task_id"), "revision": task.get("revision", 0),
              "status": task.get("status", "idle") if state["enabled"] else "disabled",
              "activity": task.get("clock", {}).get("mode", state.get("activity_state", "unknown")),
              "budget": [round(forecast[k], 2) for k in ("min_seconds", "max_seconds")] if forecast else None,
              "learning": learning.get("mode", "off") if state["enabled"] and state.get("learning", {}).get("enabled") and not task.get("learning_stopped") else "off",
              "samples": learning.get("sample_count", 0)}
    if now is not None and state["enabled"] and task:
        result["status"] = build_view(state, now)["status"]
    if state["enabled"] and state.get("events"):
        result["last_hook_at"] = state["events"][-1].get("at")
    if state.get("learning_warning"):
        result["warning"] = state["learning_warning"]
    return result
