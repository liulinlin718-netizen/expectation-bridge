"""Budget clocks and projections. No planner, model call or host control."""
from __future__ import annotations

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
    value = value or {}
    if not isinstance(value, dict):
        raise ValueError("budget_context must be an object.")
    result = {key: value.get(key, default) for key, default in
              (("category", "other"), ("model", "unknown"), ("verification", "unknown"))}
    if result["category"] not in {"bugfix", "feature", "documentation", "research", "other"}:
        raise ValueError("Unknown budget category.")
    if result["verification"] not in {"none", "focused", "broad", "unknown"}:
        raise ValueError("Unknown verification level.")
    if not isinstance(result["model"], str) or not result["model"].strip() or len(result["model"]) > 128:
        raise ValueError("model must be a short runtime-provided identifier or unknown.")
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


def transition(task, mode, now, reason=""):
    clock = task.get("clock")
    if not clock or clock["mode"] == "finished":
        return
    if mode not in {"running", "waiting", "paused", "unknown", "finished"}:
        raise ValueError("Unknown activity mode.")
    if seconds_between(clock["at"], now) < 0 and "clock_reversed" not in clock["issues"]:
        clock["issues"].append("clock_reversed")
    clock.update(clock_values(clock, now), at=now, mode=mode)
    if mode == "unknown" and "unobserved_interval" not in clock["issues"]:
        clock["issues"].append("unobserved_interval")
    if mode in {"unknown", "paused", "waiting"}:
        clock["needs_refresh"] = True
    clock["reason"] = reason


def project(task, now, enabled):
    clock = task["clock"]
    values = clock_values(clock, now)
    elapsed = values["run_seconds"]
    forecast = task.get("forecast")
    stale = bool(forecast and elapsed > forecast["max_seconds"] and task["status"] not in TERMINAL)
    ticking = enabled and clock["mode"] == "running" and task["status"] not in TERMINAL
    remaining = None
    if ticking and forecast and not stale and not clock["needs_refresh"]:
        remaining = {key: max(0, forecast[key] - elapsed) for key in ("min_seconds", "max_seconds")}
    return {"elapsed_seconds": elapsed, "wall_seconds": max(0, seconds_between(task["started_at"], task.get("finished_at") or now)),
            "paused_seconds": values["pause_seconds"], "unknown_seconds": values["unknown_seconds"],
            "clock_running": ticking, "clock_mode": clock["mode"], "remaining_range": remaining,
            "forecast_stale": stale, "needs_refresh": clock["needs_refresh"],
            "timing_complete": not clock["issues"]}


def validate_clock(clock):
    if not isinstance(clock, dict) or clock.get("mode") not in {"running", "waiting", "paused", "unknown", "finished"}:
        raise ValueError("Invalid stored budget clock.")
    seconds_between(clock["at"], clock["at"])
    for key in ("run_seconds", "pause_seconds", "unknown_seconds"):
        value = clock.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Invalid stored clock duration.")
    if not isinstance(clock.get("issues"), list) or any(not isinstance(x, str) for x in clock["issues"]):
        raise ValueError("Invalid stored clock issues.")
