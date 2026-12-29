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
    if view["enabled"] and state.get("last_prompt_at"):
        view["last_prompt_at"] = state["last_prompt_at"]
    if view["enabled"] and state.get("events"):
        view["last_hook"] = state["events"][-1].get("at")
    view["learning_settings"] = {k: state.get("learning", {}).get(k, False if k == "enabled" else "thread") for k in ("enabled", "scope")}
    if task and task.get("budget"):
        settings = state.get("learning", {})
        view["learning_settings"]["applies_to_current_task"] = bool(
            view["enabled"] and settings.get("enabled") and not task.get("learning_stopped")
            and settings["key"] == task["budget"]["learning"].get("key"))
    if not task:
        return view
    view.update(_timing(state, task, now))
    view.update(completed_steps=sum(step["status"] == "completed" for step in task["plan"]),
                total_steps=len(task["plan"]), pending_verification=view["enabled"] and _pending_verification(task))
    if "clock" in task:
        for key in ("id", "key", "epoch", "cohort"):
            task["budget"]["learning"].pop(key, None)
    return view


def _pending_verification(task):
    return (task["status"] in {"running", "estimating"} and bool(task["plan"])
            and all(step["status"] == "completed" for step in task["plan"]))


def _timing(state, task, now, *, updating=False):
    """Share clock semantics without copying the plan or revision history."""
    enabled = state["enabled"]
    frozen_at = state.get("updated_at") if not enabled else None
    end = _datetime(task.get("finished_at") or frozen_at or (utc_now() if now is None else now))
    if "clock" in task:
        bound = task.get("turn_id") and task["turn_id"] == state.get("active_turn_id")
        return budgets.project(task, end.isoformat(), enabled, observed=updating or bound)
    # Schema 1 tasks retain the original wall clock.
    elapsed = max(0, int((end - _datetime(task["started_at"])).total_seconds()))
    forecast = task.get("forecast")
    stale = bool(forecast and elapsed >= forecast["max_seconds"] and task["status"] not in budgets.TERMINAL)
    remaining = None
    if (enabled and forecast and not stale and state.get("activity_state") != "turn_stopped"
            and task["status"] not in budgets.TERMINAL | {"needs_clarification", "interrupted"}):
        remaining = {key: max(0, forecast[key] - elapsed) for key in ("min_seconds", "max_seconds")}
    return {"elapsed_seconds": elapsed, "remaining_range": remaining, "forecast_stale": stale,
            "status": ("disabled" if not enabled else
                       "forecast_stale" if stale and task["status"] == "running" else task["status"])}


def panel_view(state, now=None):
    """A panel needs current milestones and reasons, never earlier plan snapshots."""
    task = state.get("task") if state["enabled"] else None
    if task:
        revisions = [{k: row[k] for k in ("at", "reason", "forecast", "revision") if k in row}
                     for row in task["revisions"]]
        task = {**task, "revisions": revisions}
    view = build_view({**state, "task": task}, now)
    if task:
        for key in ("turn_id", "last_record", "task_id"):
            view["task"].pop(key, None)
    return view


def _visible_forecast(state, task, timing):
    if not state["enabled"] or not task.get("forecast") or task["status"] in budgets.TERMINAL:
        return None
    if timing is not None:
        return task["forecast"] if timing["remaining_range"] else None
    clock = task.get("clock")
    if clock and (clock["mode"] != "running" or clock["needs_refresh"]):
        return None
    if not clock and (state.get("activity_state") == "turn_stopped" or task["status"] == "interrupted"):
        return None
    return task["forecast"]


def briefing(state, now=None, *, updating=False):
    """Small presentation payload for normal commentary, never a completion receipt."""
    task = state.get("task")
    if not state["enabled"] or not task or task["status"] in budgets.TERMINAL:
        return None
    if task.get("clarification"):
        return {"action": "ask", **task["clarification"]}
    budget = task.get("budget", {})
    timing = _timing(state, task, now, updating=updating) if now is not None else None
    estimate = _visible_forecast(state, task, timing)
    remaining = budget.get("remaining")
    if estimate and timing:
        estimate = {**estimate, **timing["remaining_range"]}
    elif estimate and remaining:
        estimate = remaining["range"]
    learning = budget.get("learning", {})
    last = (timing or {}).get("last_estimate")
    revised = remaining or (budget and task["forecast"] != budget.get("initial_display"))
    source = "revised" if revised else "calibrated" if learning.get("mode") == "applied" else "original_plan"
    pending = _pending_verification(task)
    basis = task["forecast"]["basis"] if estimate or last else (task.get("revisions") or [{}])[-1].get("reason")
    return {"action": "last_known" if last else "verify" if pending else "announce",
            **({"last_estimate": last} if last else {}),
            **{k: v for k, v in task["expectation"].items() if k in ("outcome", "scope", "depth", "requirements")},
            "next_step": next((s["label"] for s in task["plan"] if s["status"] != "completed"), None),
            "time_range": estimate, "time_kind": last["kind"] if last else "remaining" if remaining or now is not None else "total",
            "estimate_timing": budget.get("estimate_timing", "unknown"),
            "source": source, "basis": basis,
            "learning_reason": learning.get("reason"), "samples": learning.get("sample_count", 0)}


def compact_view(state, now=None, *, updating=False):
    """Bounded acknowledgements; never serialize plans, evidence or revision history."""
    task = state.get("task") or {}
    timing = _timing(state, task, now, updating=updating) if now is not None and state["enabled"] and task else None
    forecast = _visible_forecast(state, task, timing)
    learning = task.get("budget", {}).get("learning", {})
    result = {"enabled": state["enabled"], "task_id": task.get("task_id"), "revision": task.get("revision", 0),
              "status": task.get("status", "idle") if state["enabled"] else "disabled",
              "activity": task.get("clock", {}).get("mode", state.get("activity_state", "unknown")),
              "budget": [round(forecast[k], 2) for k in ("min_seconds", "max_seconds")] if forecast else None,
              "learning": learning.get("mode", "off") if state["enabled"] and state.get("learning", {}).get("enabled") and not task.get("learning_stopped") else "off",
              "samples": learning.get("sample_count", 0)}
    if timing:
        result["status"] = timing["status"]
        if timing["status"] == "recorded":
            result["activity"] = "unconfirmed"
    if state["enabled"] and state.get("learning", {}).get("enabled"):
        result["learning_scope"] = state["learning"]["scope"]
    if state["enabled"] and state.get("last_prompt_at"):
        result["last_prompt_at"] = state["last_prompt_at"]
    if state["enabled"] and state.get("events"):
        result["last_hook_at"] = state["events"][-1].get("at")
    if state.get("learning_warning"):
        result["warning"] = state["learning_warning"]
    return result
