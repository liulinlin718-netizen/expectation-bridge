import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from bridge_core import Store
from expectation import handle_hook, run_hook
from projections import compact_view, panel_view
from test_core import record_payload

ROOT = Path(__file__).resolve().parents[1]


class HookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state"
        self.store = Store(self.path)
        self.env = dict(os.environ)
        self.env.pop("CODEX_THREAD_ID", None)
        self.env["EXPECTATION_BRIDGE_DATA"] = str(self.path)
        self.env["PLUGIN_ROOT"] = str(ROOT)

    def hook(self, payload, env=None):
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "expectation.py"), "hook"],
                              input=raw, capture_output=True, encoding="utf-8", env=env or self.env, timeout=10)

    def test_bad_custom_directory_cannot_block_a_hook(self):
        with patch("bridge_core.Store", side_effect=OSError("directory unavailable")):
            self.assertEqual(run_hook(self.path), 0)
        self.assertFalse(self.path.exists())

    def test_idle_panel_reports_automatic_activity_only_when_enabled(self):
        self.store.activate("A")
        state = self.store.note_event("A", "UserPromptSubmit", "first")
        self.assertIsNone(state["task"])
        self.assertEqual(panel_view(state)["last_hook"], compact_view(state)["last_hook_at"])
        self.assertIsNone(panel_view(self.store.disable("A")).get("last_hook"))

    def test_inactive_thread_and_shared_session_do_not_write(self):
        self.store.activate("A")
        before = {p.name: p.read_bytes() for p in (self.path / "threads").iterdir()}
        for event in ("UserPromptSubmit", "PostToolUse", "Stop", "Interrupt"):
            result = self.hook({"hook_event_name": event, "thread_id": "B", "session_id": "A",
                                "tool_name": "update_plan", "turn_id": "turn-b"})
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        after = {p.name: p.read_bytes() for p in (self.path / "threads").iterdir()}
        self.assertEqual(before, after)

    def test_missing_identity_and_invalid_json_fail_open_without_writes(self):
        for payload in ({"hook_event_name": "UserPromptSubmit", "session_id": "root-session"},
                        "{", "[]", "null"):
            result = self.hook(payload)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertFalse(self.path.exists())

    def test_native_hooks_only_follow_a_known_root_and_matching_turn(self):
        root = "01234567-89ab-7cde-8000-0123456789ab"
        self.store.activate(root)
        event = {"hook_event_name": "UserPromptSubmit", "session_id": root, "turn_id": "turn-1",
                 "model": "fixture", "transcript_path": f"/sessions/rollout-2026-01-01T10-11-12-{root}.jsonl"}
        with patch.dict(os.environ, self.env, clear=True):
            self.assertIsNone(handle_hook(self.store, {**event, "hook_event_name": "Stop"}))
            for extra in ({"agent_id": "child"}, {"agent_type": "worker"},
                          {"agent_id": "child", "thread_id": root},
                          {"agent_transcript_path": "child.jsonl"}):
                self.assertIsNone(handle_hook(self.store, {**event, **extra}))
            self.assertEqual(self.store.read(root)["events"], [])
            result = handle_hook(self.store, event)
            self.assertIn("additionalContext", result["hookSpecificOutput"])
            self.assertEqual(self.store.read(root)["observed_model"], "fixture")
            self.assertIsNone(handle_hook(self.store, event))
            plan = {**event, "hook_event_name": "PostToolUse", "tool_name": "update_plan"}
            self.assertIsNone(handle_hook(self.store, {**plan, "turn_id": "child"}))
            self.assertIsNotNone(handle_hook(self.store, plan))
            handle_hook(self.store, {**event, "hook_event_name": "Stop"})
            self.assertIsNone(handle_hook(self.store, {**plan, "tool_use_id": "late"}))
            self.assertEqual([e["name"] for e in self.store.read(root)["events"]],
                             ["UserPromptSubmit", "PostToolUse", "Stop"])
            self.store.disable(root)
            self.assertIsNone(handle_hook(self.store, {**event, "turn_id": "turn-2"}))

    def test_session_id_alone_never_matches_an_active_chat(self):
        root = "01234567-89ab-7cde-8000-0123456789ab"
        before = self.store.activate(root)
        payload = {"hook_event_name": "UserPromptSubmit", "session_id": root, "turn_id": "turn-1"}
        for extra in ({}, {"transcript_path": None}, {"transcript_path": f"other-{root}.jsonl"},
                      {"transcript_path": f"rollout-prefix-{root}.jsonl.tmp"},
                      {"transcript_path": f"rollout-prefix-{root}.jsonl", "turn_id": None},
                      {"transcript_path": "rollout-prefix-01234567-89ab-7cde-8000-0123456789ac.jsonl"}):
            result = self.hook({**payload, **extra})
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(before, self.store.read(root))

    def test_plugin_chip_requests_a_one_turn_hint_without_enabling_tracking(self):
        tag = "[@预期桥 · Expectation Bridge](plugin://expectation-bridge@personal)"
        event = {"hook_event_name": "UserPromptSubmit", "thread_id": "A", "turn_id": "T"}
        with patch.dict(os.environ, self.env, clear=True):
            result = handle_hook(self.store, {**event, "prompt": tag + " 规划两地两天游"})
            hint = result["hookSpecificOutput"]["additionalContext"]
            self.assertIn("this request only", hint)
            self.assertNotIn("两天游", hint)
            self.assertNotIn(str(ROOT), hint)
            self.assertFalse(self.path.exists())
            for prompt in ("Plain request", "Explain " + tag, "plugin://expectation-bridge@personal",
                           tag.replace("bridge@", "bridge-fork@"), tag + " $expectation-bridge:expectation-bridge status"):
                self.assertIsNone(handle_hook(self.store, {**event, "prompt": prompt}))
            self.assertFalse(self.path.exists())
            self.store.activate("A")
            self.store.disable("A")
            before = self.store.read("A")
            self.assertIsNotNone(handle_hook(self.store, {**event, "prompt": tag + " One more task"}))
            self.assertEqual(self.store.read("A"), before)

    def test_untracked_hook_skips_cli_storage_and_learning_imports(self):
        script = ROOT / "scripts" / "expectation.py"
        code = ("import runpy,sys;sys.argv=[sys.argv[1],'hook'];"
                "ns=runpy.run_path(sys.argv[0]);ns['main']();"
                "print(','.join(sorted({'bridge_core','record_storage','budget','calibration',"
                "'sqlite3','host','argparse','projections'} & set(sys.modules))))")
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(script)],
                                input=json.dumps({"hook_event_name": "UserPromptSubmit", "thread_id": "fresh"}),
                                capture_output=True, encoding="utf-8", env=self.env, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")
        self.assertFalse(self.path.exists())

    def test_conflicting_hook_identity_is_silent(self):
        self.store.activate("A")
        env = dict(self.env, CODEX_THREAD_ID="A")
        result = self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "B"}, env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(self.store.read("A")["events"], [])

    def test_explicit_skill_receives_no_second_instruction_but_records_activity(self):
        self.store.activate("A")
        payload = {"hook_event_name": "UserPromptSubmit", "thread_id": "A", "turn_id": "manual",
                   "prompt": "$expectation-bridge:expectation-bridge Check this chat."}
        self.assertEqual(self.hook(payload).stdout, "")
        state = self.store.read("A")
        self.assertEqual(panel_view(state)["last_prompt_at"], state["events"][-1]["at"])
        self.assertNotIn("Check this chat", json.dumps(state))

    def test_quoting_skill_or_similar_name_does_not_suppress_tracking(self):
        self.store.activate("A")
        for n, prompt in enumerate(("Explain $expectation-bridge:expectation-bridge",
                                    "$expectation-bridge:expectation-bridge-extra check")):
            result = self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "A",
                                "turn_id": f"quote-{n}", "prompt": prompt})
            self.assertIn("is enabled here", result.stdout)

    def test_active_prompt_adds_nonblocking_context_and_dedupes(self):
        self.store.activate("A")
        payload = {"hook_event_name": "UserPromptSubmit", "thread_id": "A", "turn_id": "turn-1"}
        result = self.hook(payload)
        self.assertEqual(result.returncode, 0)
        output = json.loads(result.stdout)
        self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertNotIn("decision", output)
        self.assertNotIn("continue", output)
        self.assertIn("normal intent", output["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.hook(payload).stdout, "")

    def test_first_plan_without_record_is_not_skipped_and_retries_dedupe(self):
        self.store.activate("A")
        initial = self.hook({"hook_event_name": "PostToolUse", "thread_id": "A", "tool_name": "update_plan"})
        self.assertEqual(json.loads(initial.stdout)["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIsNone(self.store.read("A")["task"])
        self.store.record("A", record_payload())
        payload = {"hook_event_name": "PostToolUse", "thread_id": "A", "tool_name": "exec_command"}
        self.assertEqual(self.hook(payload).stdout, "")
        payload["tool_name"] = "update_plan"
        first = self.hook(payload)
        self.assertEqual(json.loads(first.stdout)["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertEqual(self.hook(payload).stdout, "")
        self.assertEqual(self.store.read("A")["task"]["plan"][0]["status"], "in_progress")

    def test_distinct_plan_calls_are_delivered_and_same_call_retries_are_silent(self):
        self.store.activate("A")
        self.store.record("A", record_payload())
        payload = {"hook_event_name": "PostToolUse", "thread_id": "A", "turn_id": "current",
                   "tool_name": "update_plan", "tool_use_id": "call-1"}
        self.assertTrue(self.hook(payload).stdout)
        self.assertEqual(self.hook(payload).stdout, "")
        payload["tool_use_id"] = "call-2"
        self.assertTrue(self.hook(payload).stdout)
        self.store.record("A", record_payload(revision=1))
        self.assertEqual(self.hook(payload).stdout, "", "retry stays deduped after the expectation record changes")

    def test_prompts_without_turn_id_keep_working_on_later_turns(self):
        self.store.activate("A")
        payload = {"hook_event_name": "UserPromptSubmit", "thread_id": "A"}
        for prompt in ("修复登录", "验证并交付"):
            payload["prompt"] = prompt
            result = self.hook(payload)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertEqual(len(self.store.read("A")["events"]), 2)

    def test_stop_and_interrupt_never_block_or_complete(self):
        self.store.activate("A")
        self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "A", "turn_id": "current"})
        self.store.record("A", record_payload())
        result = self.hook({"hook_event_name": "Stop", "thread_id": "A", "turn_id": "current", "stop_hook_active": True})
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertEqual(self.store.read("A")["task"]["status"], "running")
        result = self.hook({"hook_event_name": "Interrupt", "thread_id": "A", "turn_id": "current"})
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertEqual(self.store.read("A")["task"]["status"], "running")
        self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "A", "turn_id": "next"})
        self.store.record("A", record_payload(revision=1))
        self.hook({"hook_event_name": "Interrupt", "thread_id": "A", "turn_id": "next"})
        self.assertEqual(self.store.read("A")["task"]["status"], "interrupted")

    def test_disabled_hooks_make_no_changes(self):
        self.store.activate("A")
        self.store.disable("A")
        before = self.store.read("A")
        result = self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "A"})
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertEqual(self.store.read("A"), before)

    def test_corrupt_state_is_silent_and_retained(self):
        self.store.activate("A")
        path = next((self.path / "threads").glob("*.json"))
        path.write_text("broken-json", encoding="utf-8")
        result = self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "A"})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(path.read_text(encoding="utf-8"), "broken-json")

    def test_busy_state_fails_open_without_mutation(self):
        self.store.activate("A")
        before = self.store.read("A")
        with self.store._lock("A"):
            result = self.hook({"hook_event_name": "UserPromptSubmit", "thread_id": "A", "turn_id": "busy"})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(self.store.read("A"), before)

    def test_hook_runner_command_loads_with_plugin_root(self):
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        command = config["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        self.store.activate("A")
        env = dict(self.env, CODEX_THREAD_ID="A")
        # Windows uses cmd here; POSIX uses /bin/sh. Host execution is a separate integration test.
        result = subprocess.run(command, shell=True, env=env, encoding="utf-8", input=json.dumps({
            "hook_event_name": "UserPromptSubmit", "turn_id": "command-test"}),
            capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")

    def test_hook_runner_command_loads_in_powershell(self):
        powershell = shutil.which("pwsh") or shutil.which("powershell")
        if not powershell:
            self.skipTest("PowerShell is not installed")
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        command = config["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        self.store.activate("A")
        result = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", command],
                                env=dict(self.env, CODEX_THREAD_ID="A"), encoding="utf-8",
                                input=json.dumps({"hook_event_name": "UserPromptSubmit", "turn_id": "ps-test"}),
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")

    def test_cli_round_trip_and_missing_identity(self):
        base = [sys.executable, str(ROOT / "scripts" / "expectation.py"), "--data-dir", str(self.path)]
        missing = subprocess.run(base + ["activate"], env=self.env, encoding="utf-8", capture_output=True)
        self.assertEqual(missing.returncode, 2)
        self.assertFalse(self.path.exists())
        base += ["--thread", "test-cli"]
        activated = subprocess.run(base + ["activate"], env=self.env, encoding="utf-8", capture_output=True)
        self.assertTrue(json.loads(activated.stdout)["enabled"])
        recorded = subprocess.run(base + ["record", "--input", "-"], input=json.dumps(record_payload()),
                                  env=self.env, encoding="utf-8", capture_output=True)
        self.assertEqual(json.loads(recorded.stdout)["task"]["status"], "running")
        off = subprocess.run(base + ["off"], env=self.env, encoding="utf-8", capture_output=True)
        self.assertFalse(json.loads(off.stdout)["enabled"])

    def test_panel_reuses_controller_identity_and_storage_without_activation(self):
        from expectation import main
        with patch.dict(os.environ, self.env | {"CODEX_THREAD_ID": "panel-thread"}, clear=True), patch("dashboard.main", return_value=0) as serve:
            self.assertEqual(main(["panel"]), 0)
        serve.assert_called_once_with(["--data-dir", str(self.path.resolve()), "--thread", "panel-thread", "--port", "0"])
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
