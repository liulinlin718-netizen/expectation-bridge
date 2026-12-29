"""Small task commands translated into the versioned record format."""
from __future__ import annotations

from uuid import uuid4

from budget import time_range


def _minutes(value, reason):
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2 or any(type(n) not in (int, float) for n in value):
        raise ValueError("Provide minutes as [minimum, maximum] or null.")
    return time_range({"min_seconds": value[0] * 60, "max_seconds": value[1] * 60, "basis": reason})


def _steps(labels, done=0):
    if not isinstance(labels, list) or type(done) is not int or not 0 <= done <= len(labels):
        raise ValueError("Use an ordered steps array and the number of completed steps.")
    return [{"id": str(i + 1), "label": label,
             "status": "completed" if i < done else "in_progress" if i == done else "pending"}
            for i, label in enumerate(labels)]


def _check_keys(data, allowed):
    extra = data.keys() - allowed
    if extra:
        raise ValueError("Unexpected fields: " + ", ".join(sorted(extra)))


def start_plan(data, *, before_work=False):
    """Do not assume an estimate was early simply because it is the first record."""
    _check_keys(data, {"task_id", "expected_revision", "title", "outcome", "scope", "depth",
                       "basis", "steps", "minutes", "category", "model", "verification",
                       "question", "options", "requirements"})
    question = data.get("question")
    reason = data.get("basis") or question
    if not question and ("minutes" not in data or "options" in data):
        raise ValueError("Supply minutes (null if unknown) for a resolved task. Only questions have options.")
    if question and (data.get("minutes") is not None or data.get("steps") or "requirements" in data):
        raise ValueError("Resolve the question before budgeting or committing steps.")
    expectation = {k: data.get(k, "") for k in ("outcome", "scope", "depth")}
    expectation.update(evidence=[] if question else [expectation["scope"]], unresolved=[question] if question else [])
    if "requirements" in data:
        expectation["requirements"] = data["requirements"]
    return {
        "task_id": data.get("task_id", uuid4().hex[:16]),
        "title": data.get("title") or expectation["outcome"] or question,
        "expectation": expectation, "reason": reason,
        "clarification": {"question": question, "options": data.get("options", [])} if question else None,
        "plan": _steps(data.get("steps", [])),
        "budget": _minutes(data.get("minutes"), reason),
        "budget_context": {k: data[k] for k in ("category", "model", "verification") if k in data},
        "estimate_timing": "before_work" if before_work and not question else "unknown",
        **({"expected_revision": data["expected_revision"]} if "expected_revision" in data else {}),
    }


def revise_plan(data, task):
    """Apply a small explicit delta without rewriting the original estimate."""
    _check_keys(data, {"task_id", "expected_revision", "reason", "done", "activity", "remaining_minutes",
                       "steps", "scope", "depth", "outcome", "requirements", "user_change"})
    if not task.get("budget") or task.get("clarification"):
        raise ValueError("Use record for a legacy task, or start a resolved plan after clarification.")
    plan = task["plan"]
    if "steps" in data:
        plan = _steps(data["steps"], data.get("done", 0))
    elif "done" in data:
        stages = _steps([s["label"] for s in plan], data["done"])
        plan = [{**stage, "id": old["id"]} for stage, old in zip(stages, plan)]
    expectation = {**task["expectation"], **{k: data[k] for k in ("scope", "depth", "outcome", "requirements") if k in data}}
    if "scope" in data and expectation["evidence"] == [task["expectation"]["scope"]]:
        expectation["evidence"] = [data["scope"]]
    reason = data.get("reason")
    change = {"task_id": task["task_id"], "expected_revision": data["expected_revision"],
              "title": task["title"], "expectation": expectation, "reason": reason,
              "plan": plan, "budget": task["budget"]["raw"]}
    for key in ("activity", "user_change"):
        if key in data:
            change[key] = data[key]
    if "remaining_minutes" in data:
        change["remaining"] = _minutes(data["remaining_minutes"], reason)
    return change
