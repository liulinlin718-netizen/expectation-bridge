"""New budget protocol: clocks, compatibility, scope, and cheap acknowledgements."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_core import record_payload
from bridge_core import BridgeError, ConflictError, Store, build_view, compact_view


def moment(seconds):
    from datetime import datetime, timedelta, timezone
    return (datetime(2026, 9, 25, tzinfo=timezone.utc) + timedelta(seconds=seconds)).isoformat()


def payload(task="task", revision=None):
    data = record_payload(task, revision=revision)
    data["budget"] = data.pop("forecast")
    data["estimate_timing"] = "before_work"
    data["budget_context"] = {"category": "bugfix", "model": "test-model", "verification": "focused"}
    return data


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name))
        self.store.activate("A")

    def record(self, data, at):
        with patch("bridge_core.utc_now", return_value=moment(at)):
            return self.store.record("A", data)

    def finish(self, state, at, **extra):
        task = state["task"]
        data = {"task_id": task["task_id"], "expected_revision": task["revision"],
                "plan": [{**s, "status": "completed"} for s in task["plan"]],
                "evidence": ["Verified result"], "timing_complete": True, **extra}
        with patch("bridge_core.utc_now", return_value=moment(at)):
            return self.store.finish("A", data)

    def test_pause_resume_remaining_and_atomic_finish(self):
        self.store.note_event("A", "UserPromptSubmit", "bound")
        first = self.record(payload(), 0)
        waiting = payload(revision=1)
        waiting.update(activity="waiting", reason="Need a user choice")
        self.record(waiting, 60)
        view = build_view(self.store.read("A"), now=moment(660))
        self.assertEqual(view["elapsed_seconds"], 60)
        self.assertEqual(view["paused_seconds"], 600)
        self.assertIsNone(view["remaining_range"])
        resumed = payload(revision=2)
        resumed.update(activity="running", remaining={"min_seconds": 60, "max_seconds": 120, "basis": "Verification remains"})
        state = self.record(resumed, 660)
        view = build_view(state, now=moment(690))
        self.assertEqual(view["remaining_range"], {"min_seconds": 30, "max_seconds": 90})
        done = self.finish(state, 750)
        self.assertEqual(done["task"]["clock"]["run_seconds"], 150)
        self.assertEqual(done["task"]["initial_forecast"], first["task"]["initial_forecast"])
        self.assertEqual(done["task"]["revision"], 4)

    def test_resume_does_not_reuse_old_countdown(self):
        self.record(payload(), 0)
        data = payload(revision=1); data["activity"] = "paused"
        self.record(data, 30)
        data.update(expected_revision=2, activity="running")
        state = self.record(data, 300)
        self.assertTrue(build_view(state, now=moment(310))["needs_refresh"])
        self.assertIsNone(build_view(state, now=moment(310))["remaining_range"])

    def test_identical_record_is_noop_and_ack_is_bounded(self):
        self.record(payload(), 0)
        state = self.record(payload(revision=1), 10)
        self.assertEqual(state["task"]["revision"], 1)
        for number in range(30):
            data = payload(revision=state["task"]["revision"])
            data["plan"][0]["label"] = "Step " + str(number)
            state = self.record(data, 20 + number)
            self.assertLessEqual(len(json.dumps(compact_view(state), ensure_ascii=False)), 512)
        self.assertEqual(len(state["task"]["revisions"]), 31)
        with self.assertRaises(ConflictError):
            self.record(payload(revision=1), 60)

    def test_finish_cannot_remove_work(self):
        state = self.record(payload(), 0)
        with self.assertRaises(BridgeError):
            self.finish(state, 100, plan=[])
        self.assertEqual(self.store.read("A")["task"]["revision"], 1)

    def test_stop_is_unknown_and_never_a_completed_sample(self):
        self.store.note_event("A", "UserPromptSubmit", "turn")
        state = self.record(payload(), 0)
        with patch("bridge_core.utc_now", return_value=moment(30)):
            state = self.store.note_event("A", "Stop", "turn")
        view = build_view(state, now=moment(130))
        self.assertEqual(view["elapsed_seconds"], 30)
        self.assertEqual(view["unknown_seconds"], 100)
        self.assertFalse(view["timing_complete"])
        self.assertIsNone(state["task"]["finished_at"])

    def test_scope_change_is_kept_even_if_scope_changes_back(self):
        self.record(payload(), 0)
        data = payload(revision=1); data["expectation"]["scope"] = "Broader scope"
        self.record(data, 20)
        state = self.record(payload(revision=2), 40)
        self.assertTrue(state["task"]["budget"]["scope_changed"])

    def test_unknown_budget_does_not_fabricate_initial_estimate(self):
        data = payload(); data["budget"] = None
        self.record(data, 0)
        state = self.record(payload(revision=1), 20)
        self.assertIsNone(state["task"]["budget"]["initial_raw"])
        self.assertIsNotNone(state["task"]["forecast"])

    def test_close_requires_identity_revision_and_remains_immutable(self):
        state = self.record(payload(), 0)
        with self.assertRaises(ConflictError):
            self.store.close("A", {"task_id": "other", "status": "cancelled", "reason": "User cancelled", "expected_revision": 1})
        with patch("bridge_core.utc_now", return_value=moment(50)):
            closed = self.store.close("A", {"task_id": "task", "status": "cancelled", "reason": "User cancelled", "expected_revision": 1})
        self.assertEqual(closed["task"]["status"], "cancelled")
        with self.assertRaises(ConflictError):
            self.finish(closed, 60)

    def test_old_data_is_readable_and_backup_preserved_on_write(self):
        self.store.record("A", record_payload())
        path = self.store._path("A")
        state = json.loads(path.read_text(encoding="utf-8")); state["schema_version"] = 1
        path.write_text(json.dumps(state), encoding="utf-8")
        original = path.read_bytes()
        self.assertEqual(self.store.read("A")["schema_version"], 1)
        self.store.disable("A")
        self.assertEqual(path.with_suffix(".v1-backup").read_bytes(), original)
        self.assertEqual(self.store.read("A")["schema_version"], 2)
        self.assertNotIn("clock", self.store.read("A")["task"])

    def test_learning_failure_cannot_stop_record_or_finish(self):
        self.store.learning("A", "thread")
        with patch("calibration.Calibration.predict", side_effect=OSError("Unavailable")):
            state = self.record(payload(), 0)
        self.assertEqual(state["task"]["budget"]["learning"]["mode"], "unavailable")
        with patch("calibration.Calibration.sync", side_effect=OSError("Unavailable")):
            done = self.finish(state, 60)
        self.assertEqual(self.store.read("A")["task"]["status"], "completed")
        self.assertEqual(done["learning_warning"], "statistics_unavailable")

    def test_observed_model_fills_unknown_without_breaking_next_update(self):
        self.store.note_event("A", {"name": "UserPromptSubmit", "model": "known-model"}, "turn")
        data = payload(); data["budget_context"]["model"] = "unknown"
        self.record(data, 0)
        data.update(expected_revision=1); data["plan"][0]["status"] = "completed"
        state = self.record(data, 20)
        self.assertEqual(state["task"]["budget"]["context"]["model"], "known-model")

    def test_restored_clock_does_not_assert_live_execution(self):
        from record_storage import restored_state
        state = self.record(payload(), 0)
        restored = restored_state(state)
        view = build_view(restored, now=moment(10000))
        self.assertFalse(view["clock_running"])
        self.assertEqual(view["elapsed_seconds"], 0)
        self.assertFalse(view["timing_complete"])
        self.assertEqual(restored_state(state), restored)

    def test_corrupt_clock_fails_without_replacing_file(self):
        self.record(payload(), 0)
        path = self.store._path("A")
        state = json.loads(path.read_text(encoding="utf-8"))
        state["task"]["clock"]["run_seconds"] = -1
        path.write_text(json.dumps(state), encoding="utf-8")
        original = path.read_bytes()
        with self.assertRaises(BridgeError):
            self.store.read("A")
        self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
