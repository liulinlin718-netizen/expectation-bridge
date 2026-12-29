"""The normal path from a selected skill to the next estimate in the same chat."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from test_budget import moment
from bridge_core import BridgeError, ConflictError, Store, briefing, build_view, compact_view

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/expectation.py"
PLAN = {"outcome": "Deliver an itinerary", "scope": "Two cities in four days", "depth": "Day by day",
        "steps": ["Group sights", "Review connections"], "minutes": [3, 5],
        "basis": "Four days including transfers", "category": "research", "verification": "focused"}
QUESTION = {"question": "两座城市一共几天？", "options": ["合计两天", "每座城市两天"]}


def ref(state):
    return {"task_id": state["task"]["task_id"], "expected_revision": state["task"]["revision"]}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "state"
        self.store = Store(self.root)

    def cli(self, *args, data=None, thread="A", code=0):
        env = dict(os.environ, EXPECTATION_BRIDGE_DATA=str(self.root), CODEX_THREAD_ID=thread)
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], encoding="utf-8", env=env,
                                capture_output=True, timeout=20,
                                input=json.dumps(data, ensure_ascii=False) if data is not None else "")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def test_clarify_then_announce_update_finish_and_start_again(self):
        question = self.cli("start", "--activate", data=QUESTION)
        self.assertEqual(question["briefing"], {"action": "ask", **QUESTION})
        self.assertEqual(question["activity"], "waiting")
        task = self.cli("start", "--before-work", data={**PLAN, "expected_revision": question["revision"]})
        self.assertEqual(task["briefing"]["time_range"]["max_seconds"], 300)
        self.assertEqual(task["briefing"]["estimate_timing"], "before_work")
        self.assertNotEqual(task["task_id"], question["task_id"])
        self.assertFalse(self.cli("--compact", "status", thread="fork")["enabled"])
        update = self.cli("--brief", "update", data={"task_id": task["task_id"], "expected_revision": task["revision"],
                          "done": 1, "remaining_minutes": [1, 2], "reason": "Transfer review"})
        self.assertEqual(update["briefing"]["time_kind"], "remaining")
        self.assertEqual(update["briefing"]["source"], "revised")
        self.assertEqual(update["briefing"]["next_step"], "Review connections")
        finish = {"task_id": task["task_id"], "expected_revision": update["revision"],
                  "completed_steps": ["1", "2"], "evidence": ["All four days and transfers covered"]}
        done = self.cli("--brief", "finish", data=finish)
        self.assertIsNone(done["briefing"])
        later = self.cli("start", "--before-work", data=PLAN)
        self.assertGreater(later["revision"], done["revision"])
        self.assertNotEqual(later["task_id"], done["task_id"])
        self.assertFalse(self.cli("--compact", "off")["enabled"])
        self.assertEqual(self.cli("start", data=PLAN, code=2)["error"], "invalid_input")
        self.assertFalse(self.cli("--compact", "status")["enabled"])

    def test_setup_distinguishes_tracking_prompt_delivery_and_learning(self):
        import contextlib
        import io
        from expectation import main

        def command(*args):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--data-dir", str(self.root), "--thread", "A", *args]), 0)
            return json.loads(output.getvalue())

        with patch("host.check_host", return_value={"prompt_hook": "review"}) as host:
            setup = command("--compact", "activate", "--host")
            self.assertTrue(setup["enabled"])
            self.assertEqual(setup["host"]["prompt_hook"], "review")
            self.assertNotIn("learning_scope", setup)
            self.store.learning("A", "project", str(self.root))
            self.store.note_event("A", "PostToolUse", "first")
            normal = command("--compact", "status")
            self.assertNotIn("host", normal)
            self.assertEqual(normal["learning_scope"], "project")
            self.assertIn("last_hook_at", normal)
            self.assertNotIn("last_prompt_at", normal)
            host.assert_called_once()
            self.store.note_event("A", "UserPromptSubmit", "second")
            status = command("--brief", "status", "--host")
            self.assertEqual(status["last_prompt_at"], status["last_hook_at"])
            self.assertIsNone(status["briefing"])
            self.assertEqual(host.call_count, 2)
            self.assertNotIn("last_prompt_at", command("--compact", "off"))
            self.assertNotIn("last_prompt_at", command("--compact", "activate"))

    def test_brief_update_with_only_progress_deducts_elapsed_time(self):
        import contextlib
        import io
        from expectation import main

        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.start("A", PLAN, activate=True, before_work=True)
        output = io.StringIO()
        update = {**ref(state), "done": 1, "reason": "Reviewed"}
        with patch("bridge_core.utc_now", return_value=moment(75)), patch("expectation.utc_now", return_value=moment(75)), \
                patch("expectation.read_input", return_value=update), contextlib.redirect_stdout(output):
            main(["--thread", "A", "--data-dir", str(self.root), "--brief", "update"])
        answer = json.loads(output.getvalue())["briefing"]
        self.assertEqual(answer["time_kind"], "remaining")
        self.assertEqual(answer["time_range"]["max_seconds"], 225)
        self.assertEqual(answer["basis"], PLAN["basis"])

    def test_nonfinite_json_values_are_rejected_even_when_overflow_is_implicit(self):
        from record_model import parse_json
        for value in ("1e999", "-1e999", "NaN", "Infinity"):
            with self.subTest(value=value), self.assertRaises(BridgeError):
                parse_json('{"budget":' + value + '}')

    def test_bad_start_cannot_enable_or_write_a_partial_plan(self):
        invalid = [{**PLAN, "minutes": [5, 3]}, {**PLAN, "minutes": [True, 4]},
                   {**PLAN, "steps": "abc"}, {**QUESTION, "minutes": [1, 2]},
                   {**PLAN, "minutes": [1, 2], "minute": 2}, {**PLAN, "depth": ""}]
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.store.start("A", payload, activate=True)
            self.assertFalse(self.store._path("A").exists())
        self.cli("start", "--activate", data=PLAN, thread="", code=2)
        self.assertFalse(self.store._path("A").exists())

    def test_real_choices_are_not_forced_into_a_binary_question(self):
        for index, choices in enumerate(([], ["合计两天", "每城两天", "中间隔两天"])):
            data = {"question": QUESTION["question"]}
            if choices:
                data["options"] = choices
            state = self.store.start(str(index), data, activate=True)
            self.assertEqual(briefing(state)["options"], choices)
            self.assertEqual(build_view(state)["clock_mode"], "waiting")
        with self.assertRaises(BridgeError):
            self.store.start("C", {**QUESTION, "options": ["a", "a"]}, activate=True)

    def test_storage_permission_failure_does_not_blame_input_or_expose_file_paths(self):
        import contextlib
        import io
        from expectation import main
        output = io.StringIO()
        with patch.object(Store, "activate", side_effect=PermissionError("private/file")), contextlib.redirect_stdout(output):
            self.assertEqual(main(["--thread", "A", "activate"]), 2)
        self.assertEqual(json.loads(output.getvalue())["error"], "permission_denied")
        self.assertNotIn("private/file", output.getvalue())

    def test_unresolved_choice_cannot_be_replaced_blindly(self):
        state = self.store.start("A", QUESTION, activate=True)
        with self.assertRaises(ConflictError):
            self.store.start("A", PLAN)
        self.assertEqual(self.store.read("A"), state)

    def test_concurrent_starts_and_stale_updates_never_replace_active_work(self):
        ready = Barrier(4, timeout=10)

        def start(index):
            ready.wait()
            try:
                self.store.start("A", {**PLAN, "task_id": str(index)}, activate=True)
                return str(index)
            except ConflictError:
                return None

        with ThreadPoolExecutor(max_workers=4) as executor:
            winners = [result for result in executor.map(start, range(4)) if result is not None]
        old = self.store.read("A")
        self.assertEqual(winners, [old["task"]["task_id"]])
        update = {**ref(old), "done": 1, "reason": "Transfer review"}
        new = self.store.update("A", update)
        for conflict in [update, {**ref(new), "task_id": "other", "reason": "Stale"}]:
            with self.assertRaises(ConflictError):
                self.store.update("A", conflict)
        self.assertEqual(self.store.read("A"), new)
        self.assertEqual(new["task"]["expectation"], old["task"]["expectation"])
        with self.assertRaises(BridgeError):
            self.store.finish("A", {**ref(new), "completed_steps": ["1"], "evidence": ["Only one"]})

    def test_scoped_change_or_pause_requires_a_fresh_remaining_estimate(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "bound")
        state = self.store.start("A", PLAN, activate=True, before_work=True)
        for delta in ({"remaining_minutes": [1, 3]}, {"activity": "paused"}, {"activity": "running"},
                      {"scope": "Add another city"}, {"remaining_minutes": [3, 6]}):
            state = self.store.update("A", {**ref(state), "reason": "Change", **delta})
            current = "remaining_minutes" in delta
            self.assertEqual(bool(briefing(state)["time_range"]), current)
            self.assertEqual(bool(build_view(state)["remaining_range"]), current)
        self.assertTrue(state["task"]["budget"]["scope_changed"])
        self.assertEqual(state["task"]["budget"]["initial_raw"]["min_seconds"], 180)

    def test_missing_model_on_next_turn_does_not_inherit_last_model(self):
        self.store.activate("A")
        self.store.learning("A", "thread")
        self.store.note_event("A", {"name": "UserPromptSubmit", "model": "old"}, "1")
        self.store.note_event("A", "UserPromptSubmit", "2")
        state = self.store.start("A", PLAN, before_work=True)
        self.assertEqual(briefing(state)["learning_reason"], "model_unknown")

    def test_model_change_while_waiting_is_excluded_even_without_an_update(self):
        self.store.activate("A")
        self.store.learning("A", "thread")
        self.store.note_event("A", {"name": "UserPromptSubmit", "model": "old"}, "1")
        with patch("bridge_core.utc_now", return_value=moment(0)):
            task = self.store.start("A", PLAN, before_work=True)
        with patch("bridge_core.utc_now", return_value=moment(60)):
            task = self.store.update("A", {**ref(task), "activity": "waiting", "reason": "User choice"})
        with patch("bridge_core.utc_now", return_value=moment(120)):
            self.store.note_event("A", {"name": "UserPromptSubmit", "model": "new"}, "2")
            self.store.finish("A", {**ref(task), "completed_steps": ["1", "2"], "evidence": ["Confirmed"],
                                    "timing_complete": True})
        self.assertEqual(self.store.learning("A")["exclusions"], {"model_changed": 1})

    def test_unknown_time_is_announced_and_start_is_not_proof_of_provenance(self):
        self.store.activate("A")
        self.store.learning("A", "thread")
        state = self.store.start("A", {**PLAN, "minutes": None})
        self.assertIsNone(briefing(state)["time_range"])
        self.assertEqual(briefing(state)["learning_reason"], "estimate_timing_unknown")
        self.assertEqual(compact_view(state)["status"], "estimating")

    def test_live_brief_deducts_execution_time_and_hides_expired_estimates(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "bound")
        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.start("A", PLAN, activate=True, before_work=True)
        note = briefing(state, moment(60))
        self.assertEqual(note["time_kind"], "remaining")
        self.assertEqual(note["time_range"]["min_seconds"], 120)
        with patch("bridge_core.utc_now", return_value=moment(90)):
            state = self.store.update("A", {**ref(state), "reason": "Check", "remaining_minutes": [1, 2]})
        self.assertEqual(briefing(state, moment(100))["time_range"]["max_seconds"], 110)
        self.assertIsNone(briefing(state, moment(210))["time_range"])
        expired = compact_view(state, moment(210))
        self.assertIsNone(expired["budget"])
        self.assertEqual(expired["status"], "forecast_stale")
        self.assertIsNone(compact_view(self.store.disable("A"))["budget"])

    def test_live_status_does_not_copy_plan_or_revision_history(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "bound")
        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.start("A", PLAN, activate=True, before_work=True)
        view = build_view(state, datetime.fromisoformat(moment(75)))
        with patch("projections.copy.deepcopy", side_effect=AssertionError("unexpected history copy")):
            self.assertEqual(compact_view(state, moment(75))["status"], view["status"])
            self.assertEqual(briefing(state, moment(75))["time_range"]["max_seconds"],
                             view["remaining_range"]["max_seconds"])

    def test_reading_status_and_receiving_another_turn_preserve_the_last_estimate(self):
        from projections import panel_view
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "first")
        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.start("A", {**PLAN, "minutes": [8, 15]}, before_work=True)
        old = self.store._path("A").read_bytes()
        self.assertEqual(briefing(self.store.read("A"), moment(180))["time_range"]["max_seconds"], 720)
        self.assertEqual(self.store._path("A").read_bytes(), old)
        with patch("bridge_core.utc_now", return_value=moment(180)):
            self.store.note_event("A", "UserPromptSubmit", "second")
        state = self.store.read("A")
        last = {"at": moment(180), "min_seconds": 300, "max_seconds": 720, "kind": "remaining"}
        for now in (180, 1800):
            note = briefing(state, moment(now))
            self.assertIsNone(note["time_range"])
            self.assertEqual(note["last_estimate"], last)
            panel = panel_view(state, moment(now))
            self.assertEqual(panel["last_estimate"], last)
            self.assertFalse(panel["clock_running"])
        with patch("bridge_core.utc_now", return_value=moment(1800)):
            state = self.store.update("A", {**ref(state), "reason": "Back to work", "activity": "running",
                                            "remaining_minutes": [3, 6]})
        self.assertNotIn("last_estimate", briefing(state, moment(1830)))
        self.assertEqual(briefing(state, moment(1830))["time_range"]["max_seconds"], 330)
        self.assertFalse(panel_view(state, moment(1830))["timing_complete"])

    def test_unbound_first_turn_has_a_budget_without_claiming_live_activity(self):
        from projections import panel_view
        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.start("A", PLAN, activate=True, before_work=True)
        self.assertEqual(briefing(state)["time_kind"], "total")
        self.assertEqual(briefing(state)["time_range"]["max_seconds"], 300)
        self.store.note_event("A", "Interrupt", "unverified")
        state = self.store.read("A")
        for now in (45, 900):
            view = panel_view(state, moment(now))
            self.assertEqual(view["status"], "recorded")
            self.assertFalse(view["clock_running"])
            self.assertIsNone(view["remaining_range"])
            self.assertEqual(view["last_estimate"]["kind"], "total")
            self.assertEqual(view["last_estimate"]["max_seconds"], 300)
            note = briefing(state, moment(now))
            self.assertIsNone(note["time_range"])
            self.assertEqual(note["last_estimate"], view["last_estimate"])
        with patch("bridge_core.utc_now", return_value=moment(900)):
            self.store.note_event("A", "UserPromptSubmit", "next")
        unconfirmed = self.store.read("A")
        self.assertEqual(briefing(unconfirmed, moment(901))["last_estimate"], view["last_estimate"])
        self.assertEqual(build_view(unconfirmed, moment(901))["elapsed_seconds"], 0)

    def test_later_estimate_does_not_rewrite_an_unknown_initial_budget(self):
        self.store.activate("A")
        self.store.note_event("A", "UserPromptSubmit", "one")
        with patch("bridge_core.utc_now", return_value=moment(0)):
            state = self.store.start("A", {**PLAN, "minutes": None}, before_work=True)
        with patch("bridge_core.utc_now", return_value=moment(180)):
            state = self.store.update("A", {**ref(state), "reason": "Route located", "remaining_minutes": [2, 4]})
        self.assertIsNone(state["task"]["initial_forecast"])
        self.assertIsNone(state["task"]["budget"]["initial_display"])
        self.assertEqual(briefing(state, moment(180))["time_range"]["max_seconds"], 240)
        self.assertEqual(state["task"]["forecast"]["max_seconds"], 420)

    def test_stale_or_replaced_estimates_do_not_resurface_on_interrupt(self):
        for key, when in (("expired", 300), ("changed", 120)):
            self.store.activate(key)
            self.store.note_event(key, "UserPromptSubmit", "one")
            with patch("bridge_core.utc_now", return_value=moment(0)):
                state = self.store.start(key, PLAN, before_work=True)
            with patch("bridge_core.utc_now", return_value=moment(when)):
                if key == "changed":
                    self.store.update(key, {**ref(state), "scope": "Extra city", "reason": "More time"})
                self.store.note_event(key, "Interrupt", "one")
            note = briefing(self.store.read(key), moment(600))
            self.assertIsNone(note["time_range"])
            self.assertNotIn("last_estimate", note)

    def test_replanning_cannot_discard_verification(self):
        for kind in ("compact", "full"):
            first = self.store.start(kind, PLAN, activate=True, before_work=True)
            task = first["task"]
            self.assertNotIn(PLAN["basis"], task["expectation"]["evidence"])
            if kind == "compact":
                state = self.store.update(kind, {**ref(first), "steps": PLAN["steps"][:1],
                                                 "reason": "Show the preview first"})
            else:
                data = {**ref(first), "title": task["title"], "expectation": task["expectation"],
                        "plan": task["plan"][:1], "budget": task["forecast"], "reason": "Preview"}
                state = self.store.record(kind, data)
                with self.assertRaises(ConflictError):
                    self.store.record(kind, {**data, **ref(state), "task_id": "replacement"})
            self.assertEqual(briefing(state)["requirements"], PLAN["steps"])
            state = self.store.update(kind, {**ref(state), "done": 1, "reason": "Preview ready"})
            self.assertTrue(build_view(state)["pending_verification"])
            self.assertEqual(briefing(state)["action"], "verify")
            with self.assertRaisesRegex(BridgeError, "evidence"):
                self.store.finish(kind, {**ref(state), "completed_steps": ["1"], "evidence": ["Draft ready"]})
            self.assertEqual(self.store.read(kind), state)
            done = self.store.finish(kind, {**ref(state), "completed_steps": ["1"],
                                           "evidence": ["Four days planned", "Transfers reviewed"]})
            self.assertIn("Review connections", done["task"]["completion_evidence"][1])
            self.assertFalse(build_view(done)["pending_verification"])

    def test_requirements_survive_merges_and_change_only_by_explicit_request(self):
        requirements = ["Daily route", "Feasible transfers"]
        first = self.store.start("A", {**PLAN, "requirements": requirements}, activate=True, before_work=True)
        second = self.store.update("A", {**ref(first), "steps": ["Verify combined itinerary"],
                                        "reason": "Single pass"})
        self.assertFalse(second["task"]["budget"]["scope_changed"])
        self.assertEqual(briefing(second)["requirements"], requirements)
        delta = {**ref(second), "reason": "Shorten trip", "requirements": requirements[:1]}
        with self.assertRaisesRegex(BridgeError, "user_change"):
            self.store.update("A", delta)
        for evidence in (["Draft only"], ["Draft", "Draft"], ["Draft", ""]):
            with self.assertRaises(BridgeError):
                self.store.finish("A", {**ref(second), "completed_steps": ["1"], "evidence": evidence})
        changed = self.store.update("A", {**delta, "user_change": "User now wants just the route"})
        self.assertTrue(changed["task"]["budget"]["scope_changed"])
        self.assertIsNone(briefing(changed)["time_range"])
        self.assertEqual(briefing(changed)["requirements"], requirements[:1])
        self.assertEqual(changed["task"]["revisions"][0]["expectation"]["requirements"], requirements)
        self.assertIn("just the route", changed["task"]["revisions"][-1]["reason"])

    def test_formatting_and_reordering_do_not_change_the_scope(self):
        task = self.store.start("A", PLAN, activate=True)
        state = self.store.update("A", {**ref(task), "reason": "Reorder", "steps": PLAN["steps"][::-1],
                                        "depth": "Day  by day  "})
        self.assertFalse(state["task"]["budget"]["scope_changed"])
        self.assertNotIn("requirements", briefing(state))

    def test_invalid_requirements_do_not_activate_a_chat(self):
        for data in ({**QUESTION, "requirements": ["Too early"]}, {**PLAN, "requirements": [""]},
                     {**PLAN, "requirements": ["Same", " Same "]}, {**PLAN, "requirements": []}):
            with self.assertRaises(ValueError):
                self.store.start("A", data, activate=True)
        self.assertFalse(self.store.read("A")["enabled"])

    def test_history_is_bounded_without_losing_first_estimate(self):
        from bridge_core import MAX_REVISIONS
        state = self.store.start("A", PLAN, activate=True)
        for i in range(MAX_REVISIONS + 4):
            state = self.store.update("A", {**ref(state), "done": i % 2, "reason": "Test iteration"})
        task = self.store.read("A")["task"]
        self.assertEqual(len(task["revisions"]), MAX_REVISIONS)
        self.assertEqual(task["revisions"][0]["revision"], 1)
        self.assertEqual(task["revisions"][-1]["revision"], task["revision"])
