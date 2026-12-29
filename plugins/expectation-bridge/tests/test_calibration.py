"""Chronological evaluation, opt-in scope, exclusions and concurrent statistics."""
from concurrent.futures import ThreadPoolExecutor
import copy
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from test_budget import payload, moment
from bridge_core import BridgeError, Store
from calibration import Calibration, digest, MAX_SAMPLES
from budget import TIMING_BASIS


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(self.root)
        self.store.activate("A")
        self.store.learning("A", "thread")
        self.cal = Calibration(self.root)

    def run_task(self, index, actual=900, **finish_extra):
        at = index * 2000
        old = self.store.read("A").get("task")
        data = payload("task-" + str(index), old["revision"] if old else None)
        with patch("bridge_core.utc_now", return_value=moment(at)):
            state = self.store.record("A", data)
        initial = copy.deepcopy(state)
        finish = {"task_id": data["task_id"], "expected_revision": state["task"]["revision"],
                  "plan": [{**s, "status": "completed"} for s in data["plan"]],
                  "evidence": ["Actual verification"], "timing_complete": True, **finish_extra}
        with patch("bridge_core.utc_now", return_value=moment(at + actual)):
            done = self.store.finish("A", finish)
        return initial, done

    def rows(self):
        with self.cal.connect(readonly=True) as db:
            return [dict(r) for r in db.execute("SELECT * FROM samples ORDER BY issued")]

    def test_cold_start_shadow_then_apply_without_self_leakage(self):
        for i in range(19):
            initial, done = self.run_task(i)
            learning = initial["task"]["budget"]["learning"]
            self.assertEqual(learning["sample_count"], i)
            self.assertEqual(learning["mode"], "collecting" if i < 8 else "observing" if i < 18 else "applied")
        rows = self.rows()
        self.assertEqual(len(rows), 19)
        self.assertTrue(all(r["raw_hi"] == 600 for r in rows))
        self.assertGreater(rows[-1]["shown_hi"], 600)
        self.assertLess(rows[-1]["shown_hi"], 1200)

    def test_large_jobs_do_not_override_a_reliable_short_estimate(self):
        # Same cohort, four long tasks to each short one. Only the long ones run late.
        corrected = protected = False
        for i in range(32):
            short = i % 5 == 4
            start = {"outcome": "Fix", "scope": "Login", "depth": "Verify", "basis": "Test suite",
                     "minutes": [4, 6] if short else [8, 12], "model": "known"}
            with patch("bridge_core.utc_now", return_value=moment(i * 2000)):
                task = self.store.start("A", start, before_work=True)["task"]
            learning = task["budget"]["learning"]
            if learning["mode"] == "applied":
                corrected = True
                self.assertFalse(short)
                self.assertGreaterEqual(task["forecast"]["max_seconds"], 1080)
            if short:
                self.assertEqual(task["forecast"]["max_seconds"], 360)
                if corrected:
                    protected = True
                    self.assertEqual(learning["mode"], "observing")
                    self.assertGreater(learning["candidate"]["min_seconds"], 270)
            with patch("bridge_core.utc_now", return_value=moment(i * 2000 + (270 if short else 1080))):
                self.store.finish("A", {"task_id": task["task_id"], "expected_revision": task["revision"],
                                        "timing_complete": True, "evidence": ["Tested"]})

        self.assertTrue(protected, "Exercise a short job after long jobs benefit from calibration")

    def test_read_only_panel_counts_the_latest_result_and_respects_scope_and_clear(self):
        for i in range(9):
            _, done = self.run_task(i)
        sample = done["task"]["budget"]["learning"]
        counts = self.cal.summary(done["learning"], sample["id"])["current"]
        self.assertEqual(counts, {"status": "eligible", "reason": None, "comparable": 9, "comparisons": 1})
        self.store.activate("B")
        self.store.learning("B", "thread")
        self.assertNotIn("current", self.cal.summary(self.store.read("B")["learning"], sample["id"]))
        self.store.learning("A", clear=True)
        self.assertNotIn("current", self.cal.summary(done["learning"], sample["id"]))

    def test_finish_retry_dedup_and_clear_do_not_resurrect(self):
        _, done = self.run_task(0)
        self.store._sync_learning(done)
        self.assertEqual(len(self.rows()), 1)
        self.store.learning("A", clear=True)
        self.store._sync_learning(done)
        self.assertEqual(self.rows(), [])

    def test_scope_isolation_and_explicit_project_sharing(self):
        self.run_task(0)
        self.store.activate("B"); self.store.learning("B", "thread")
        self.assertEqual(self.store.learning("B")["counts"], {})
        self.store.learning("A", "project", self.root)
        self.run_task(1)
        self.store.learning("B", "project", self.root)
        self.assertEqual(self.store.learning("B")["counts"], {"eligible": 1})
        self.assertFalse(self.store.read("fork")["enabled"])
        self.store.learning("B", "machine")
        self.assertEqual(self.store.learning("B")["counts"], {})

    def test_learning_off_has_no_database_access(self):
        self.store.learning("A", "off")
        with patch("calibration.Calibration.connect", side_effect=AssertionError("Must not open database")):
            self.run_task(0)
            self.assertEqual(self.store.learning("A")["mode"], "off")

    def test_excluded_unconfirmed_and_true_long_tail_retained(self):
        self.run_task(0, timing_complete=False)
        self.run_task(1, actual=1700)
        rows = self.rows()
        self.assertEqual(rows[0]["status"], "excluded")
        self.assertIn("timing_unconfirmed", rows[0]["reason"])
        self.assertEqual(rows[1]["status"], "eligible")
        self.assertEqual(rows[1]["actual"], 1700)

    def test_first_prediction_not_replaced_by_late_revision(self):
        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.record("A", payload())
        data = payload(revision=1)
        data["budget"]["max_seconds"] = 1000
        with patch("bridge_core.utc_now", return_value=moment(800)):
            state = self.store.record("A", data)
        with patch("bridge_core.utc_now", return_value=moment(900)):
            self.store.finish("A", {"task_id": "task", "expected_revision": 2, "timing_complete": True,
                                  "plan": [{**s, "status": "completed"} for s in data["plan"]], "evidence": ["Verified"]})
        self.assertEqual(self.rows()[0]["raw_hi"], 600)

    def test_unknown_model_and_scope_change_are_excluded(self):
        data = payload(); data["budget_context"]["model"] = "unknown"
        with patch("bridge_core.utc_now", return_value=moment(0)):
            self.store.record("A", data)
        data.update(expected_revision=1); data["expectation"]["scope"] = "New scope"
        with patch("bridge_core.utc_now", return_value=moment(10)):
            self.store.record("A", data)
        with patch("bridge_core.utc_now", return_value=moment(60)):
            self.store.finish("A", {"task_id": "task", "expected_revision": 2, "timing_complete": True,
                                  "plan": [{**s, "status": "completed"} for s in data["plan"]], "evidence": ["Verified"]})
        self.assertIn("model_unknown", self.rows()[0]["reason"])
        self.assertIn("scope_changed", self.rows()[0]["reason"])

    def test_model_change_has_no_compatible_samples(self):
        self.run_task(0)
        settings = self.store.read("A")["learning"]
        data = payload()
        control = self.cal.predict(settings, "same", "A", data["budget"], data["budget_context"],
                                   moment(2000), TIMING_BASIS, "before_work")
        self.assertEqual(control["sample_count"], 1)
        data["budget_context"]["model"] = "another-model"
        result = self.cal.predict(settings, "next", "A", data["budget"], data["budget_context"],
                                  moment(2000), TIMING_BASIS, "before_work")
        self.assertEqual(result["sample_count"], 0)

    def test_database_contains_only_statistics_not_task_text(self):
        self.run_task(0)
        raw = self.cal.path.read_bytes()
        for private in ("修复登录问题", "用户要求修复并验证登录", "Actual verification"):
            self.assertNotIn(private.encode("utf-8"), raw)

    def test_pending_task_survives_without_false_completion(self):
        with patch("bridge_core.utc_now", return_value=moment(0)):
            self.store.record("A", payload())
        self.assertEqual(self.store.learning("A")["counts"], {"pending": 1})
        with self.cal.connect(readonly=True) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM samples")

    def test_concurrent_results_remain_distinct_and_bounded(self):
        _, sample = self.run_task(0)
        settings = self.store.read("A")["learning"]
        def submit(index):
            task = copy.deepcopy(sample["task"])
            task["budget"]["learning"]["id"] = digest("concurrent", index)
            task["budget"]["issued_at"] = moment(index + 1)
            deadline = time.monotonic() + 3
            while True:
                try:
                    self.cal.sync(task, settings)
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" not in str(exc) or time.monotonic() >= deadline:
                        raise
                    time.sleep(.01)
        # SQLite serializes these writes; no shared active conversation state.
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(submit, range(16)))
        self.assertEqual(len(self.rows()), 17)
        for index in range(16, MAX_SAMPLES + 3):
            submit(index)
        self.assertEqual(len(self.rows()), MAX_SAMPLES)

    def test_retrospective_outcomes_cannot_be_used_for_an_earlier_prediction(self):
        self.run_task(10)
        settings = self.store.read("A")["learning"]
        data = payload()
        control = self.cal.predict(settings, "later", "A", data["budget"], data["budget_context"],
                                   moment(22000), TIMING_BASIS, "before_work")
        self.assertEqual(control["sample_count"], 1)
        result = self.cal.predict(settings, "earlier", "A", data["budget"], data["budget_context"],
                                  moment(100), TIMING_BASIS, "before_work")
        self.assertEqual(result["sample_count"], 0)

    def test_scope_switch_cannot_retroactively_resume_a_live_sample(self):
        data = payload()
        self.store.record("A", data)
        self.store.learning("A", "off")
        self.store.learning("A", "thread")
        self.store.finish("A", {"task_id": "task", "expected_revision": 1, "timing_complete": True,
                                "completed_steps": [s["id"] for s in data["plan"]], "evidence": ["Verified"]})
        self.assertEqual(self.store.learning("A")["exclusions"], {"learning_stopped": 1})
        self.assertIsNone(self.rows()[0]["actual"])

    def test_disabled_opt_out_persists_and_clear_does_not_access_the_database(self):
        self.store.disable("A")
        with patch("calibration.Calibration.connect", side_effect=AssertionError("No access")):
            with self.assertRaises(BridgeError):
                self.store.learning("A", clear=True)
            self.store.learning("A", "off")
            self.store.activate("A")
            self.assertEqual(self.store.learning("A")["mode"], "off")

    def test_scope_questions_are_not_pending_learning_tasks(self):
        self.store.start("A", {"question": "Which cities?"})
        self.assertEqual(self.store.learning("A")["counts"], {})
        self.assertFalse(self.cal.path.exists())

    def test_extreme_calibration_is_bounded_in_both_directions(self):
        for index in range(9):
            initial, _ = self.run_task(index * 100, actual=30000)
        self.assertEqual(initial["task"]["budget"]["learning"]["factor"], 2.0)
        self.store.learning("A", clear=True)
        for index in range(901, 910):
            initial, _ = self.run_task(index, actual=2)
        self.assertEqual(initial["task"]["budget"]["learning"]["factor"], .5)

    def test_negative_shadow_results_keep_raw_estimate(self):
        # Establish a historical 2x bias, then introduce a faster environment in
        # the same declared cohort. The gate must see candidate misses.
        for i in range(8): self.run_task(i)
        for i in range(8, 25):
            initial, _ = self.run_task(i, actual=450)
        self.assertEqual(initial["task"]["budget"]["learning"]["mode"], "observing")
        self.assertEqual(initial["task"]["forecast"], initial["task"]["budget"]["initial_raw"])

    def test_previously_applied_correction_reverts_after_a_change_in_duration(self):
        for i in range(19):
            state, _ = self.run_task(i, actual=900)
        self.assertEqual(state["task"]["budget"]["learning"]["mode"], "applied")
        for i in range(19, 31):
            state, _ = self.run_task(i, actual=450)
        budget = state["task"]["budget"]
        self.assertEqual(budget["learning"]["mode"], "observing")
        self.assertEqual(state["task"]["forecast"], budget["initial_raw"])

    def test_disabled_conversation_cannot_read_statistics(self):
        self.run_task(0)
        self.store.disable("A")
        with patch("calibration.Calibration.connect", side_effect=AssertionError("No database access while off")):
            self.assertEqual(self.store.learning("A")["mode"], "off")
            self.store.read("A", reconcile_learning=True)

    def test_repeated_status_does_not_rewrite_an_unchanged_sample(self):
        with patch("bridge_core.utc_now", return_value=moment(0)):
            self.store.record("A", payload())
        with self.cal.connect(readonly=True) as db:
            version = db.execute("PRAGMA data_version").fetchone()[0]
            self.store.read("A", reconcile_learning=True)
            self.assertEqual(db.execute("PRAGMA data_version").fetchone()[0], version)
        self.assertEqual(self.store.learning("A")["counts"], {"pending": 1})

    def test_explicit_status_repairs_a_missed_statistics_write(self):
        with patch("calibration.Calibration.sync", side_effect=OSError("Busy storage")):
            _, done = self.run_task(0)
        self.assertEqual(self.rows(), [])
        self.store.read("A", reconcile_learning=True)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]["status"], "eligible")

    def test_scope_change_applies_to_next_task_without_moving_sample(self):
        from bridge_core import build_view
        self.run_task(0)
        self.store.learning("A", "project", self.root)
        view = build_view(self.store.read("A"))
        self.assertFalse(view["learning_settings"]["applies_to_current_task"])
        self.store.read("A", reconcile_learning=True)
        self.assertEqual(self.store.learning("A")["counts"], {})


if __name__ == "__main__":
    unittest.main()
