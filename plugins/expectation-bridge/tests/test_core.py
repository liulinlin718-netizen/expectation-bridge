import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from bridge_core import BridgeError, BusyError, ConflictError, Store, build_view, default_data_dir


def retry_busy(operation):
    # Contention may legitimately exceed the hook's short fail-open timeout.
    # Retry only before an operation obtains its lock; other failures propagate.
    deadline = time.monotonic() + 10
    while True:
        try:
            return operation()
        except BusyError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def record_payload(task_id="login-fix", completed=False, revision=None):
    return {
        **({"expected_revision": revision} if revision is not None else {}),
        "task_id": task_id, "title": "修复登录问题",
        "expectation": {"outcome": "正常登录", "scope": "局部修复", "depth": "修复并验证",
                        "evidence": ["用户要求修复并验证登录"], "unresolved": []},
        "clarification": None,
        "plan": [{"id": "fix", "label": "修复", "status": "completed" if completed else "in_progress"},
                 {"id": "verify", "label": "验证", "status": "completed" if completed else "pending"}],
        "forecast": {"min_seconds": 300, "max_seconds": 600, "basis": "当前局部修复计划"},
        "reason": "首次估算",
    }


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "data"
        self.store = Store(self.path)

    def test_default_data_root_same_with_and_without_plugin_environment(self):
        with patch.dict("os.environ", {"EXPECTATION_BRIDGE_DATA": "", "PLUGIN_DATA": ""}):
            normal = default_data_dir()
        with patch.dict("os.environ", {"EXPECTATION_BRIDGE_DATA": "", "PLUGIN_DATA": "an-unrelated-plugin-path"}):
            self.assertEqual(normal, default_data_dir())
        with patch.dict("os.environ", {"EXPECTATION_BRIDGE_DATA": str(self.path)}, clear=True):
            self.assertEqual(default_data_dir(), self.path)

    def test_inactive_reads_and_events_create_nothing(self):
        self.assertFalse(self.store.read("B")["enabled"])
        self.store.disable("B")
        self.store.note_event("B", "Stop")
        self.assertFalse(self.path.exists())
        with self.assertRaises(BridgeError):
            self.store.record("B", record_payload())
        self.assertFalse(self.path.exists())

    def test_missing_identity_rejected_and_thread_isolation(self):
        for invalid in (None, "", "  ", " A ", "A\n"):
            with self.assertRaises(BridgeError):
                self.store.activate(invalid)
        self.store.activate("A")
        self.store.record("A", record_payload())
        self.assertFalse(self.store.read("A-fork")["enabled"])
        self.assertFalse(self.store.read("B")["enabled"])
        self.store.activate("B")
        self.store.disable("A")
        self.assertTrue(self.store.read("B")["enabled"])
        self.assertEqual(len(list((self.path / "threads").glob("*.json"))), 2)

    def test_paths_never_use_raw_thread_id(self):
        self.store.activate("../../outside")
        self.assertEqual(len(list((self.path / "threads").glob("*.json"))), 1)
        self.assertFalse((self.path.parent / "outside.json").exists())

    def test_disabled_receipt_freezes_clock_and_hides_remaining_time(self):
        self.store.activate("A")
        with patch("bridge_core.utc_now", return_value="2026-09-16T00:00:00.000Z"):
            self.store.record("A", record_payload())
        with patch("bridge_core.utc_now", return_value="2026-09-16T00:02:00.000Z"):
            state = self.store.disable("A")
        for later in ("2026-09-16T00:03:00Z", "2026-09-17T00:03:00Z"):
            view = build_view(state, now=later)
            self.assertEqual(view["elapsed_seconds"], 120)
            self.assertIsNone(view["remaining_range"])
            self.assertEqual(view["status"], "disabled")
        state = self.store.activate("A")
        self.assertEqual(build_view(state, now="2026-09-16T00:04:00Z")["elapsed_seconds"], 240)

    def test_uncertain_intent_requires_question_and_never_runs(self):
        self.store.activate("A")
        payload = record_payload()
        payload["expectation"]["evidence"] = []
        with self.assertRaisesRegex(BridgeError, "clarification"):
            self.store.record("A", payload)
        payload["clarification"] = {"question": "做到哪个范围？", "options": ["局部修复并验证", "整体调查并验证"]}
        with self.assertRaisesRegex(BridgeError, "forecast"):
            self.store.record("A", payload)
        payload["forecast"] = None
        state = self.store.record("A", payload)
        self.assertEqual(state["task"]["status"], "needs_clarification")
        self.assertIsNone(build_view(state)["remaining_range"])
        with self.assertRaises(BridgeError):
            self.store.finish("A", {"task_id": payload["task_id"], "evidence": ["检查通过"]})

    def test_unknown_time_is_estimating_and_first_known_forecast_preserved(self):
        self.store.activate("A")
        payload = record_payload()
        payload["forecast"] = None
        state = self.store.record("A", payload)
        started = state["task"]["started_at"]
        self.assertEqual(state["task"]["status"], "estimating")
        self.assertIsNone(state["task"]["initial_forecast"])
        payload["forecast"] = record_payload()["forecast"]
        payload["expected_revision"] = 1
        state = self.store.record("A", payload)
        initial = copy.deepcopy(state["task"]["forecast"])
        payload["forecast"]["max_seconds"] = 900
        payload["expected_revision"] = 2
        payload["reason"] = "测试环境需要额外准备"
        state = self.store.record("A", payload)
        self.assertEqual(state["task"]["initial_forecast"], initial)
        self.assertEqual(state["task"]["started_at"], started)
        self.assertEqual(len(state["task"]["revisions"]), 3)
        self.assertEqual(state["task"]["revisions"][0]["forecast"], None)

    def test_forecast_validation_rejects_fake_or_unbounded_numbers(self):
        self.store.activate("A")
        for minimum, maximum in ((-1, 10), (20, 10), (0, 0), (True, 10), (0, float("inf")), (float("nan"), 10)):
            payload = record_payload()
            payload["forecast"].update(min_seconds=minimum, max_seconds=maximum)
            with self.subTest(minimum=minimum, maximum=maximum), self.assertRaises(BridgeError):
                self.store.record("A", payload)

    def test_stale_revision_and_old_task_rejected(self):
        self.store.activate("A")
        payload = record_payload()
        self.store.record("A", payload)
        payload["expected_revision"] = 0
        with self.assertRaises(ConflictError):
            self.store.record("A", payload)
        self.assertEqual(self.store.read("A")["task"]["revision"], 1)
        self.store.record("A", record_payload("next", revision=1))
        with self.assertRaises(ConflictError):
            self.store.finish("A", {"task_id": "login-fix", "evidence": ["done"]})
        self.store.note_event("A", {"name": "Interrupt", "task_id": "login-fix", "expected_revision": 1}, "old")
        state = self.store.read("A")
        self.assertEqual(state["task"]["task_id"], "next")
        self.assertEqual(state["task"]["status"], "running")
        self.assertEqual(state["history"][0]["task_id"], "login-fix")

    def test_stop_is_not_completion_and_interrupt_must_match_bound_turn(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "turn-1")
        self.store.record("A", record_payload())
        self.store.note_event("A", "Stop", "turn-1")
        state = self.store.read("A")
        self.assertEqual(state["task"]["status"], "running")
        self.assertIsNone(state["task"]["finished_at"])
        self.assertEqual(build_view(state)["activity_state"], "turn_stopped")
        self.assertIsNone(state["active_turn_id"])
        self.store.note_event("A", "Interrupt", "old-turn")
        self.assertEqual(self.store.read("A")["task"]["status"], "running")
        self.store.note_event("A", "Interrupt", "turn-1")
        self.assertEqual(self.store.read("A")["task"]["status"], "running")
        self.store.note_event("A", "UserPromptSubmit", "turn-2")
        self.store.record("A", record_payload(revision=1))
        self.store.note_event("A", "Interrupt", "turn-2")
        self.assertEqual(self.store.read("A")["task"]["status"], "interrupted")
        self.assertEqual(build_view(self.store.read("A"))["activity_state"], "interrupted")
        self.store.record("A", record_payload(revision=3))
        self.assertEqual(self.store.read("A")["task"]["status"], "running")

    def test_terminal_event_cannot_be_revived_by_later_explicit_record(self):
        for event in ("Stop", "Interrupt"):
            for existing_task in (False, True):
                thread = f"{event}-{existing_task}"
                with self.subTest(event=event, existing_task=existing_task):
                    self.store.activate(thread)
                    self.store.note_event(thread, "UserPromptSubmit", "ended-turn")
                    if existing_task:
                        self.store.record(thread, record_payload())
                    ended = self.store.note_event(thread, event, "ended-turn")
                    self.assertIsNone(ended["active_turn_id"])
                    revision = ended["task"]["revision"] if existing_task else None
                    edited = self.store.record(thread, record_payload(revision=revision))
                    self.assertEqual(edited["activity_state"], "unknown")
                    self.assertIsNone(edited["task"]["turn_id"])
                    self.store.note_event(thread, "UserPromptSubmit", "new-turn")
                    rebound = self.store.record(thread, record_payload(revision=edited["task"]["revision"]))
                    self.assertEqual(rebound["activity_state"], "active")
                    self.assertEqual(rebound["task"]["turn_id"], "new-turn")
                    for late_event in ("Stop", "Interrupt"):
                        self.store.note_event(thread, late_event, "ended-turn")
                        self.assertEqual(self.store.read(thread), rebound)

    def test_prompt_retry_does_not_rebind_after_task_creation_or_replacement(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "old-turn")
        recorded = self.store.record("A", record_payload())
        self.store.note_event("A", "UserPromptSubmit", "old-turn")
        self.assertEqual(self.store.read("A"), recorded)
        self.store.note_event("A", "UserPromptSubmit", "new-turn")
        replacement = self.store.record("A", record_payload("follow-up", revision=1))
        self.store.note_event("A", "UserPromptSubmit", "old-turn")
        self.assertEqual(self.store.read("A"), replacement)

    def test_invalid_persisted_structures_are_rejected_without_writes(self):
        self.store.activate("A")
        saved = self.store.record("A", record_payload())
        for key, value in (("events", [None]), ("history", [None]),
                           ("revision_counter", "1"), ("revisions", "invalid-list")):
            with self.subTest(key=key):
                damaged = copy.deepcopy(saved)
                (damaged["task"] if key == "revisions" else damaged)[key] = value
                path = self.store._path("A")
                path.write_text(json.dumps(damaged), encoding="utf-8")
                before = path.read_bytes()
                for operation in (lambda: self.store.read("A"),
                                  lambda: self.store.record("A", record_payload(revision=1)),
                                  lambda: self.store.note_event("A", "UserPromptSubmit", "next-turn")):
                    with self.assertRaises(BridgeError):
                        operation()
                    self.assertEqual(path.read_bytes(), before)

    def test_task_revisions_never_reuse_numbers_or_recent_archived_ids(self):
        self.store.activate("A")
        old = self.store.record("A", record_payload())
        revision = old["task"]["revision"]
        new = self.store.record("A", record_payload("new-task", revision=1))
        self.assertGreater(new["task"]["revision"], revision)
        stale = record_payload()
        stale["expected_revision"] = revision
        with self.assertRaises(ConflictError):
            self.store.record("A", stale)
        stale.pop("expected_revision")
        with self.assertRaises(ConflictError):
            self.store.record("A", stale)
        self.assertEqual(self.store.read("A")["task"]["task_id"], "new-task")

    def test_unbound_interrupt_cannot_change_task(self):
        self.store.activate("A")
        self.store.record("A", record_payload())
        self.store.note_event("A", "Interrupt", "unbound-turn")
        self.assertEqual(self.store.read("A")["task"]["status"], "running")

    def test_prompt_without_turn_id_drops_previous_binding(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "old-turn")
        self.store.record("A", record_payload())
        self.store.note_event("A", "UserPromptSubmit")
        self.store.record("A", record_payload(revision=1))
        self.store.note_event("A", "Interrupt", "old-turn")
        self.store.note_event("A", "Stop")
        state = self.store.read("A")
        self.assertIsNone(state["active_turn_id"])
        self.assertIsNone(state["task"]["turn_id"])
        self.assertEqual(state["activity_state"], "unknown")
        self.assertEqual(state["task"]["status"], "running")
        self.assertIsNone(state["task"]["finished_at"])

    def test_finish_requires_completed_plan_and_evidence(self):
        self.store.activate("A")
        self.store.record("A", record_payload())
        with self.assertRaises(BridgeError):
            self.store.finish("A", {"task_id": "login-fix", "evidence": ["tests passed"]})
        self.store.record("A", record_payload(completed=True, revision=1))
        with self.assertRaises(BridgeError):
            self.store.finish("A", {"task_id": "login-fix", "evidence": []})
        state = self.store.finish("A", {"task_id": "login-fix", "expected_revision": 2, "evidence": ["tests passed"]})
        self.assertEqual(state["task"]["status"], "completed")
        self.assertEqual(state["task"]["completion_evidence"], ["tests passed"])
        self.assertEqual(state["task"]["revision"], 3)
        with self.assertRaises(ConflictError):
            self.store.record("A", record_payload())

    def test_clock_projection_staleness_and_finished_clock_freeze(self):
        self.store.activate("A")
        state = self.store.record("A", record_payload())
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        state["task"]["started_at"] = start.isoformat()
        view = build_view(state, start + timedelta(seconds=100))
        self.assertEqual(view["remaining_range"], {"min_seconds": 200, "max_seconds": 500})
        self.assertEqual(view["completed_steps"], 0)
        self.assertEqual(view["total_steps"], 2)
        stale = build_view(state, start + timedelta(seconds=601))
        self.assertTrue(stale["forecast_stale"])
        self.assertIsNone(stale["remaining_range"])
        self.assertEqual(stale["status"], "forecast_stale")
        state["task"]["finished_at"] = (start + timedelta(seconds=80)).isoformat()
        state["task"]["status"] = "completed"
        completed = build_view(state, start + timedelta(days=7))
        self.assertEqual(completed["elapsed_seconds"], 80)
        self.assertFalse(completed["forecast_stale"])
        self.assertNotIn("percent", completed)

    def test_concurrent_updates_with_revision_retry_keep_history(self):
        self.store.activate("A")
        self.store.record("A", record_payload())
        def update(index):
            payload = record_payload()
            payload["reason"] = f"Concurrent update {index}"
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                payload["expected_revision"] = retry_busy(lambda: self.store.read("A"))["task"]["revision"]
                try:
                    return retry_busy(lambda: Store(self.path).record("A", payload))
                except ConflictError:
                    continue
            self.fail("Concurrent writer did not finish within retry deadline")
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(update, range(12)))
        state = self.store.read("A")
        self.assertEqual(state["task"]["revision"], 13)
        self.assertEqual(len(state["task"]["revisions"]), 13)
        self.assertEqual(len({r["reason"] for r in state["task"]["revisions"]}), 13)

    def test_concurrent_expected_revision_allows_one_writer(self):
        self.store.activate("A")
        self.store.record("A", record_payload())
        def update(index):
            payload = record_payload()
            payload["expected_revision"] = 1
            try:
                retry_busy(lambda: Store(self.path).record("A", payload))
                return True
            except ConflictError:
                return False
        with ThreadPoolExecutor(max_workers=5) as pool:
            outcomes = list(pool.map(update, range(5)))
        self.assertEqual(outcomes.count(True), 1)
        self.assertEqual(self.store.read("A")["task"]["revision"], 2)

    def test_lock_never_writes_to_a_new_or_legacy_lock_file(self):
        path = self.store._path("A").with_suffix(".lock")
        self.store.activate("A")
        self.assertEqual(path.read_bytes(), b"")
        path.write_bytes(b"0")  # Created by earlier releases.
        self.store.record("A", record_payload())
        self.assertEqual(path.read_bytes(), b"0")

    def test_reads_share_writer_lock_and_busy_leaves_state_unchanged(self):
        self.store.activate("A")
        expected = self.store.record("A", record_payload())
        other = Store(self.path)
        with self.store._lock("A"):
            with self.assertRaises(BusyError):
                other.read("A")
            with self.assertRaises(BusyError):
                other.record("A", record_payload())
        self.assertEqual(other.read("A"), expected)
        self.assertEqual(other.record("A", record_payload(revision=1))["task"]["revision"], 2)

    def test_state_thread_identity_corruption_is_not_overwritten(self):
        self.store.activate("A")
        path = next((self.path / "threads").glob("*.json"))
        state = json.loads(path.read_text(encoding="utf-8"))
        state["thread_id"] = "B"
        path.write_text(json.dumps(state), encoding="utf-8")
        with self.assertRaises(BridgeError):
            self.store.read("A")

    def test_existing_task_cannot_be_blindly_overwritten_or_finished(self):
        self.store.activate("A")
        first = self.store.record("A", record_payload(completed=True))
        for operation in (lambda: self.store.record("A", record_payload()),
                          lambda: self.store.record("A", record_payload("replacement")),
                          lambda: self.store.finish("A", {"task_id": "login-fix", "evidence": ["actual tests passed"]})):
            with self.assertRaisesRegex(ConflictError, "expected_revision"):
                operation()
            self.assertEqual(self.store.read("A"), first)

    def test_reactivation_preserves_work_without_claiming_old_turn_is_live(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "old-turn")
        first = self.store.record("A", record_payload())
        self.assertEqual(first["activity_state"], "active")
        self.store.disable("A")
        restored = self.store.activate("A")
        self.assertEqual(restored["task"], first["task"])
        self.assertIsNone(restored["active_turn_id"])
        self.assertEqual(restored["activity_state"], "unknown")
        self.store.note_event("A", "Interrupt", "old-turn")
        self.assertEqual(self.store.read("A")["task"], first["task"])


if __name__ == "__main__":
    unittest.main()
