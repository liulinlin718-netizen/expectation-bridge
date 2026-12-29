"""Budget clocks and projections. No planner, model call or host control."""
from __future__ import annotations

import copy
import math
from datetime import datetime

TIMING_BASIS = "recorded_execution_v1"
TERMINAL = {"completed", "cancelled", "failed"}


def seconds_between(start, end):
    parse = lambda value: datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (parse(end) - parse(start)).total_seconds()


def time_range(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("Budget must be a time range or null.")
    lo, hi = value.get("min_seconds"), value.get("max_seconds")
    if any(type(v) not in (float, int) or not math.isfinite(v) for v in (lo, hi)):
        raise ValueError("Budget seconds must be finite numbers.")
    if not 0 <= lo <= hi or hi <= 0:
        raise ValueError("Budget requires 0 <= min_seconds <= max_seconds and max_seconds > 0.")
    basis = value.get("basis")
    if not isinstance(basis, str) or not basis.strip():
        raise ValueError("A budget needs a short basis from the original plan.")
    return {"min_seconds": lo, "max_seconds": hi, "basis": basis.strip()}


def context(value):
    value = {} if value is None else value
    if not isinstance(value, dict):
        raise ValueError("budget_context must be an object.")
    result = {key: value.get(key, default) for key, default in
              (("category", "other"), ("model", "unknown"), ("verification", "unknown"))}
    if result["category"] not in ("bugfix", "feature", "documentation", "research", "other"):
        raise ValueError("Unknown budget category.")
    if result["verification"] not in ("none", "focused", "broad", "unknown"):
        raise ValueError("Unknown verification level.")
    if not isinstance(result["model"], str) or not result["model"].strip() or len(result["model"]) > 128:
        raise ValueError("model must be a short runtime-provided identifier or unknown.")
    result["model"] = result["model"].strip()
    return result


def new_clock(now):
    return {"mode": "running", "at": now, "run_seconds": 0, "pause_seconds": 0,
            "unknown_seconds": 0, "issues": [], "needs_refresh": False}


def clock_values(clock, now):
    values = {key: clock[key] for key in ("run_seconds", "pause_seconds", "unknown_seconds")}
    delta = max(0, seconds_between(clock["at"], now))
    key = {"running": "run_seconds", "waiting": "pause_seconds", "paused": "pause_seconds",
           "unknown": "unknown_seconds"}.get(clock["mode"])
    if key:
        values[key] += delta
    return values


def snapshot(task, at, elapsed):
    """An as-of estimate, never a running countdown."""
    forecast = task.get("forecast")
    if not forecast or task["clock"]["needs_refresh"] or elapsed >= forecast["max_seconds"]:
        return None
    return {"at": at, "kind": "remaining" if elapsed or task["budget"]["remaining"] else "total",
            **{k: max(0, forecast[k] - elapsed) for k in ("min_seconds", "max_seconds")}}


def transition(task, mode, now, reason=""):
    clock = task.get("clock")
    if not clock or clock["mode"] == "finished":
        return
    if mode not in {"running", "waiting", "paused", "unknown", "finished"}:
        raise ValueError("Unknown activity mode.")
    if seconds_between(clock["at"], now) < 0 and "clock_reversed" not in clock["issues"]:
        clock["issues"].append("clock_reversed")
    if mode in {"running", "finished"}:
        clock.pop("last_estimate", None)
    elif clock["mode"] == "running":
        at = task.get("updated_at", now) if mode == "unknown" and not task.get("turn_id") else now
        last = snapshot(task, at, clock_values(clock, at)["run_seconds"])
        if at != now:
            clock.update(clock_values(clock, at), at=at, mode="unknown")
        if last:
            clock["last_estimate"] = last
    clock.update(clock_values(clock, now), at=now, mode=mode)
    if mode == "unknown" and "unobserved_interval" not in clock["issues"]:
        clock["issues"].append("unobserved_interval")
    if mode in {"unknown", "paused", "waiting"}:
        clock["needs_refresh"] = True
    clock["reason"] = reason


def project(task, now, enabled, observed=True):
    clock = task["clock"]
    manual = enabled and not observed and clock["mode"] == "running"
    values = clock_values(clock, task["updated_at"] if manual else now)
    elapsed = values["run_seconds"]
    forecast = task.get("forecast")
    stale = bool(forecast and elapsed >= forecast["max_seconds"] and task["status"] not in TERMINAL)
    ticking = enabled and not manual and clock["mode"] == "running" and task["status"] not in TERMINAL
    remaining = None
    if ticking and forecast and not stale and not clock["needs_refresh"]:
        remaining = {key: max(0, forecast[key] - elapsed) for key in ("min_seconds", "max_seconds")}
    status = task["status"]
    if not enabled:
        status = "disabled"
    elif status not in TERMINAL | {"needs_clarification", "interrupted"}:
        if clock["mode"] != "running":
            status = clock["mode"]
        elif stale or (forecast and clock["needs_refresh"]):
            status = "forecast_stale"
        elif manual:
            status = "recorded"
    last = snapshot(task, task["updated_at"], elapsed) if manual else clock.get("last_estimate")
    return {"status": status, **({"last_estimate": last} if enabled and last else {}),
            "elapsed_seconds": elapsed, "wall_seconds": max(0, seconds_between(task["started_at"], task.get("finished_at") or now)),
            "paused_seconds": values["pause_seconds"], "unknown_seconds": values["unknown_seconds"],
            "clock_running": ticking, "clock_mode": clock["mode"], "remaining_range": remaining,
            "forecast_stale": stale, "needs_refresh": clock["needs_refresh"],
            "timing_complete": not clock["issues"] and (task["status"] not in TERMINAL or task.get("timing_confirmed") is True)}


def validate_clock(clock):
    if not isinstance(clock, dict) or clock.get("mode") not in {"running", "waiting", "paused", "unknown", "finished"}:
        raise ValueError("Invalid stored budget clock.")
    seconds_between(clock["at"], clock["at"])
    for key in ("run_seconds", "pause_seconds", "unknown_seconds"):
        value = clock.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Invalid stored clock duration.")
    if "last_estimate" in clock:
        last = clock["last_estimate"]
        seconds_between(last["at"], last["at"])
        time_range({**last, "basis": "last known"})
        if last["kind"] not in ("total", "remaining"):
            raise ValueError("Invalid estimate kind.")
    if not isinstance(clock.get("needs_refresh"), bool):
        raise ValueError("Invalid clock refresh state.")
    if not isinstance(clock.get("issues"), list) or any(not isinstance(x, str) for x in clock["issues"]):
        raise ValueError("Invalid stored clock issues.")


def validate_budget(budget):
    for key in ("raw", "initial_raw", "initial_display"):
        time_range(budget[key])
    context(budget["context"])
    if not isinstance(budget["learning"], dict):
        raise ValueError("Invalid learning metadata.")
    if budget.get("estimate_timing", "unknown") not in ("before_work", "after_work_started", "unknown"):
        raise ValueError("Invalid estimate timing.")
    if budget.get("remaining") is not None:
        time_range(budget["remaining"]["range"])


def initial(now, raw, ctx, learning, timing):
    shown = {**raw, **learning["candidate"]} if raw and learning["mode"] == "applied" else raw
    return {"issued_at": now, "raw": raw, "initial_raw": copy.deepcopy(raw),
            "initial_display": copy.deepcopy(shown), "context": ctx, "learning": learning,
            "estimate_timing": timing, "scope_changed": False, "remaining": None}


def revise(task, payload, expectation, now):
    budget = task["budget"]
    if "estimate_timing" in payload and payload["estimate_timing"] != budget.get("estimate_timing", "unknown"):
        raise ValueError("The initial estimate timing is immutable.")
    if "budget_context" in payload:
        supplied = context(payload["budget_context"])
        if supplied["model"] == "unknown":
            supplied["model"] = budget["context"]["model"]
        if supplied != budget["context"]:
            raise ValueError("Keep the original budget_context for this task.")
    changed = "user_change" in payload or any(
        task["expectation"][k].split() != expectation[k].split() for k in ("outcome", "scope", "depth"))
    if changed:
        budget["scope_changed"] = True
        task["clock"]["needs_refresh"] = True
    new_budget = "budget" in payload and payload["budget"] != budget["raw"]
    if changed or new_budget or "remaining" in payload:
        task["clock"].pop("last_estimate", None)
    forecast = task["forecast"]
    if new_budget:
        forecast = time_range(payload["budget"])
        budget.update(raw=forecast, remaining=None)
        task["clock"]["needs_refresh"] = forecast is None
    if "remaining" in payload:
        remaining = time_range(payload["remaining"])
        anchor = clock_values(task["clock"], now)["run_seconds"]
        budget["remaining"] = {"range": remaining, "anchor_seconds": anchor, "at": now}
        forecast = ({**remaining, **{k: anchor + remaining[k] for k in ("min_seconds", "max_seconds")}}
                    if remaining else None)
        task["clock"]["needs_refresh"] = remaining is None
    return forecast
