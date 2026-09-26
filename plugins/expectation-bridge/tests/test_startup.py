"""Pre-work presentation and learning eligibility across real controller writes."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_budget import payload, moment
from bridge_core import Store, BridgeError, briefing, build_view
from calibration import Calibration, digest
from budget import TIMING_BASIS


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(self.root)
        self.store.activate("A")
        self.store.learning("A", "thread")

    def start(self, index=0, **fields):
        old = self.store.read("A").get("task")
        data = payload(str(index), old["revision"] if old else None)
        data.update(fields)
        with patch("bridge_core.utc_now", return_value=moment(index * 2000)):
            return self.store.record("A", data)

    def finish(self, state, index=0):
        task = state["task"]
        with patch("bridge_core.utc_now", return_value=moment(index * 2000 + 900)):
            return self.store.finish("A", {"task_id": task["task_id"], "expected_revision": task["revision"],
                "plan": [{**s, "status": "completed"} for s in task["plan"]],
                "evidence": ["Verified fixture"], "timing_complete": True})

    def rows(self):
        with Calibration(self.root).connect(readonly=True) as db:
            return [dict(r) for r in db.execute("SELECT * FROM samples ORDER BY issued")]

    def test_first_brief_exists_before_completion_and_finish_has_none(self):
        state = self.start()
        note = briefing(state)
        self.assertEqual(note["action"], "announce")
        self.assertEqual(note["estimate_timing"], "before_work")
        self.assertEqual(note["time_range"], payload()["budget"])
        self.assertIsNone(state["task"]["finished_at"])
        self.assertEqual(self.rows()[0]["status"], "pending")
        self.assertIsNone(briefing(self.finish(state)))

    def test_calibration_is_in_next_initial_brief_not_added_after_outcome(self):
        for i in range(18):
            self.finish(self.start(i), i)
        state = self.start(18)
        note = copy.deepcopy(briefing(state))
        self.assertEqual(note["source"], "calibrated")
        self.assertEqual(note["samples"], 18)
        self.assertGreater(note["time_range"]["max_seconds"], payload()["budget"]["max_seconds"])
        row = self.rows()[-1]
        self.assertIsNone(row["actual"])
        self.assertEqual(row["shown_hi"], note["time_range"]["max_seconds"])
        done = self.finish(state, 18)
        self.assertEqual(done["task"]["budget"]["initial_display"], note["time_range"])

    def test_late_and_unspecified_estimates_are_excluded_even_with_confirmed_timing(self):
        for i, timing in enumerate(("after_work_started", "unknown")):
            state = self.start(i, estimate_timing=timing)
            self.assertEqual(state["task"]["budget"]["learning"]["mode"], "ineligible")
            self.finish(state, i)
        rows = self.rows()
        self.assertTrue(all(r["status"] == "excluded" for r in rows))
        self.assertIn("estimate_after_start", rows[0]["reason"])
        self.assertIn("estimate_timing_unknown", rows[1]["reason"])

    def test_late_estimate_cannot_be_relabelled(self):
        self.start(estimate_timing="after_work_started")
        data = payload("0", 1)
        with self.assertRaises(BridgeError):
            self.store.record("A", data)
        self.assertEqual(self.store.read("A")["task"]["budget"]["estimate_timing"], "after_work_started")

    def test_unknown_time_announces_scope_without_unnecessary_question(self):
        note = briefing(self.start(budget=None))
        self.assertEqual(note["action"], "announce")
        self.assertIsNone(note["time_range"])
        self.assertTrue(note["outcome"])
        self.assertEqual(note["learning_reason"], "no_initial_budget")

    def test_clarification_wait_does_not_consume_execution_time(self):
        unclear = payload()["expectation"]
        unclear.update(depth="", unresolved=["Depth is not agreed"])
        state = self.start(budget=None, expectation=unclear,
            clarification={"question": "Which deliverable?", "options": ["Preview", "Full implementation"]})
        self.assertEqual(briefing(state)["action"], "ask")
        view = build_view(state, now=moment(600))
        self.assertEqual(view["elapsed_seconds"], 0)
        self.assertEqual(view["paused_seconds"], 600)

    def test_old_samples_with_unknown_origin_do_not_seed_prework_calibration(self):
        self.finish(self.start())
        context = payload()["budget_context"]
        old_cohort = digest(TIMING_BASIS, context["category"], context["model"], context["verification"])
        with Calibration(self.root).connect() as db:
            db.execute("UPDATE samples SET cohort=?", (old_cohort,))
        self.assertEqual(self.start(1)["task"]["budget"]["learning"]["sample_count"], 0)

    def test_remaining_brief_uses_remaining_range_not_total(self):
        self.start()
        data = payload("0", 1)
        data["remaining"] = {"min_seconds": 120, "max_seconds": 240, "basis": "Only verification remains"}
        with patch("bridge_core.utc_now", return_value=moment(300)):
            note = briefing(self.store.record("A", data))
        self.assertEqual(note["time_kind"], "remaining")
        self.assertEqual(note["time_range"], data["remaining"])

    def test_disabled_conversation_does_not_offer_a_brief(self):
        self.start()
        self.assertIsNone(briefing(self.store.disable("A")))

    def test_cli_brief_returns_presentation_without_history(self):
        script = Path(__file__).resolve().parents[1] / "scripts/expectation.py"
        result = subprocess.run([sys.executable, str(script), "--data-dir", str(self.root), "--thread", "A",
            "--brief", "record", "--input", "-"], input=json.dumps(payload()), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = json.loads(result.stdout)
        self.assertEqual(result["briefing"]["action"], "announce")
        self.assertNotIn("history", result)
        self.assertNotIn("revisions", result)


if __name__ == "__main__":
    unittest.main()
