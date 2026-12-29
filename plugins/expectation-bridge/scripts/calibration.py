"""Bounded, local, prequential budget calibration using only Python's stdlib."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from statistics import median

VERSION = 1
MIN_SAMPLES = 8
MIN_COMPARISONS = 10
WINDOW = 50
MAX_SAMPLES = 500


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def metrics(rows, candidate=False):
    if not rows:
        return None
    errors, hits, widths, scores = [], [], [], []
    for row in rows:
        lo, hi = (row["candidate_lo"], row["candidate_hi"]) if candidate else (row["raw_lo"], row["raw_hi"])
        actual = row["actual"]
        midpoint = (lo + hi) / 2
        errors.append(abs(math.log(midpoint / actual)))
        hits.append(lo <= actual <= hi)
        widths.append((hi - lo) / actual)
        # A fixed interval score penalizes both misses and excessive width.
        scores.append(((hi - lo) + 10 * max(lo - actual, actual - hi, 0)) / actual)
    return {"median_log_error": round(median(errors), 4), "coverage": sum(hits) / len(hits),
            "relative_width": round(median(widths), 4), "interval_score": round(sum(scores) / len(scores), 4)}


class Calibration:
    def __init__(self, data_dir):
        self.path = Path(data_dir) / "learning.sqlite3"

    @contextmanager
    def connect(self, readonly=False):
        if not readonly:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=0.05) if readonly else sqlite3.connect(self.path, timeout=0.05)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if not readonly:
                    db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, VERSION):
                    raise ValueError("Unsupported learning database version.")
                if readonly:
                    yield db
                    return
                if version == 0:
                    db.execute("CREATE TABLE IF NOT EXISTS scopes (scope TEXT PRIMARY KEY, epoch INTEGER NOT NULL)")
                    db.execute("""CREATE TABLE IF NOT EXISTS samples (
                    id TEXT PRIMARY KEY, scope TEXT NOT NULL, epoch INTEGER NOT NULL,
                    cohort TEXT NOT NULL, issued TEXT NOT NULL, finished TEXT,
                    raw_lo REAL, raw_hi REAL, candidate_lo REAL, candidate_hi REAL,
                    shown_lo REAL, shown_hi REAL, actual REAL, paused REAL DEFAULT 0,
                    status TEXT NOT NULL, reason TEXT, algorithm INTEGER NOT NULL)""")
                    db.execute("CREATE INDEX IF NOT EXISTS samples_group ON samples(scope, epoch, cohort, finished)")
                    db.execute(f"PRAGMA user_version={VERSION}")
                yield db
        finally:
            db.close()

    @staticmethod
    def epoch(db, key):
        db.execute("INSERT OR IGNORE INTO scopes VALUES (?, 0)", (key,))
        return db.execute("SELECT epoch FROM scopes WHERE scope=?", (key,)).fetchone()[0]

    def predict(self, settings, task_id, thread_id, raw, context, now, timing_basis, estimate_timing="unknown"):
        key = settings["key"]
        # Earlier samples do not establish that their estimate preceded work.
        cohort = digest(timing_basis, context["category"], context["model"], context["verification"], "before_work_v1")
        reason = ("estimate_after_start" if estimate_timing == "after_work_started" else
                  "estimate_timing_unknown" if estimate_timing != "before_work" else
                  "no_initial_budget" if not raw else "model_unknown" if context["model"] == "unknown" else None)
        with self.connect() as db:
            epoch = self.epoch(db, key)
            rows = list(db.execute("""SELECT * FROM samples WHERE scope=? AND epoch=? AND cohort=?
                AND status='eligible' AND finished < ? ORDER BY finished DESC LIMIT ?""", (key, epoch, cohort, now, WINDOW)))
        if reason:
            rows = []
        comparisons = [r for r in rows if r["candidate_lo"] is not None]
        base, calibrated = metrics(comparisons), metrics(comparisons, True)
        usable = (len(comparisons) >= MIN_COMPARISONS
                  and calibrated["median_log_error"] < base["median_log_error"]
                  and calibrated["coverage"] >= base["coverage"]
                  and calibrated["interval_score"] <= base["interval_score"])
        if usable:
            # A pooled improvement can hide worse predictions for shorter plans.
            size = raw["min_seconds"] + raw["max_seconds"]
            similar = [r for r in comparisons if size / 1.5 <= r["raw_lo"] + r["raw_hi"] <= size * 1.5]
            if len(similar) >= 3:
                before, after = metrics(similar), metrics(similar, True)
                if (after["interval_score"] > before["interval_score"]
                        and (after["coverage"] < before["coverage"]
                             or after["median_log_error"] > before["median_log_error"])):
                    usable = False
        candidate, factor = None, 1.0
        if len(rows) >= MIN_SAMPLES:
            ratio = median(r["actual"] / ((r["raw_lo"] + r["raw_hi"]) / 2) for r in rows)
            # A few extreme outcomes must not turn a short plan into an implausible promise.
            correction = math.exp((len(rows) / (len(rows) + 10)) * math.log(ratio))
            factor = max(0.5, min(2.0, correction))
            candidate = {k: round(raw[k] * factor, 3) for k in ("min_seconds", "max_seconds")}
            if not all(math.isfinite(v) and v >= 0 for v in candidate.values()) or candidate["max_seconds"] <= 0:
                candidate, factor, usable = None, 1.0, False
        mode = "ineligible" if reason else "applied" if usable and candidate else "observing" if candidate else "collecting"
        return {"id": digest(thread_id, task_id, now), "key": key, "epoch": epoch, "cohort": cohort,
                "scope": settings["scope"], "mode": mode, "reason": reason, "sample_count": len(rows),
                "comparisons": len(comparisons), "factor": round(factor, 4), "candidate": candidate,
                "baseline_metrics": base, "candidate_metrics": calibrated, "algorithm": VERSION}

    def sync(self, task, settings):
        budget = task.get("budget") or {}
        learning = budget.get("learning") or {}
        if not settings.get("enabled") or not learning.get("id") or learning.get("key") != settings.get("key"):
            return
        raw, shown = budget.get("initial_raw"), budget.get("initial_display")
        candidate = learning.get("candidate")
        reason = "learning_stopped" if task.get("learning_stopped") else learning.get("reason")
        status, actual = ("excluded" if reason else "pending"), None
        if task.get("finished_at") and not task.get("learning_stopped"):
            actual = task["clock"]["run_seconds"]
            reasons = list(task["clock"]["issues"])
            if task["status"] != "completed": reasons.append(task["status"])
            if not task.get("timing_confirmed"): reasons.append("timing_unconfirmed")
            if budget.get("scope_changed"): reasons.append("scope_changed")
            if not raw: reasons.append("no_initial_budget")
            timing = budget.get("estimate_timing", "unknown")
            if timing != "before_work": reasons.append("estimate_after_start" if timing == "after_work_started" else "estimate_timing_unknown")
            if budget["context"]["model"] == "unknown": reasons.append("model_unknown")
            if not actual or not math.isfinite(actual): reasons.append("invalid_duration")
            status, reason = ("excluded", ",".join(reasons)) if reasons else ("eligible", None)
        bounds = lambda value: (value["min_seconds"], value["max_seconds"]) if value else (None, None)
        with self.connect() as db:
            if self.epoch(db, settings["key"]) != learning.get("epoch"):
                return  # Clearing a scope cannot be undone by a delayed completion.
            changed = db.execute("""INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET finished=excluded.finished, actual=excluded.actual,
                    paused=excluded.paused, status=excluded.status, reason=excluded.reason
                WHERE samples.finished IS NULL
                  AND (excluded.finished IS NOT NULL OR samples.paused IS NOT excluded.paused
                    OR samples.status IS NOT excluded.status OR samples.reason IS NOT excluded.reason)""",
                (learning["id"], learning["key"], learning["epoch"], learning["cohort"], budget["issued_at"],
                 task.get("finished_at"), *bounds(raw), *bounds(candidate), *bounds(shown), actual,
                 task["clock"]["pause_seconds"], status, reason, VERSION))
            if changed.rowcount:
                db.execute("DELETE FROM samples WHERE id IN (SELECT id FROM samples ORDER BY issued DESC, id DESC LIMIT -1 OFFSET ?)", (MAX_SAMPLES,))

    def summary(self, settings, sample_id=None):
        if not settings.get("enabled"):
            return {"mode": "off", "scope": settings.get("scope", "thread")}
        if not self.path.exists():
            return {"mode": "collecting", "scope": settings["scope"], "counts": {}}
        with self.connect(readonly=True) as db:
            row = db.execute("SELECT epoch FROM scopes WHERE scope=?", (settings["key"],)).fetchone()
            epoch = row[0] if row else 0
            counts = dict(db.execute("SELECT status, COUNT(*) FROM samples WHERE scope=? AND epoch=? GROUP BY status", (settings["key"], epoch)))
            exclusions = dict(db.execute("SELECT reason, COUNT(*) FROM samples WHERE scope=? AND epoch=? AND status='excluded' GROUP BY reason", (settings["key"], epoch)))
            result = {"mode": "enabled", "scope": settings["scope"], "counts": counts, "exclusions": exclusions}
            if sample_id:
                sample = db.execute("SELECT status, reason, cohort FROM samples WHERE id=? AND scope=? AND epoch=?",
                                    (sample_id, settings["key"], epoch)).fetchone()
                if sample:
                    # Use the same bounded history as predict. Never expose sample or group identifiers.
                    usable, checks = db.execute("""SELECT COUNT(*), COUNT(candidate_lo) FROM
                        (SELECT candidate_lo FROM samples WHERE scope=? AND epoch=? AND cohort=?
                         AND status='eligible' ORDER BY finished DESC LIMIT ?)""",
                                                (settings["key"], epoch, sample["cohort"], WINDOW)).fetchone()
                    result["current"] = {"status": sample["status"], "reason": sample["reason"],
                                         "comparable": usable, "comparisons": checks}
        return result

    def clear(self, settings):
        with self.connect() as db:
            self.epoch(db, settings["key"])
            db.execute("DELETE FROM samples WHERE scope=?", (settings["key"],))
            db.execute("UPDATE scopes SET epoch=epoch+1 WHERE scope=?", (settings["key"],))
