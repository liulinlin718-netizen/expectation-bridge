import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from bridge_core import BridgeError, Store, default_data_dir
from record_storage import migrate_records, storage_info
from test_core import record_payload


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get("EXPECTATION_BRIDGE_TEST_ROOT"))
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old = Store(self.root / "old")
        self.new = Store(self.root / "new")

    def test_default_survives_cleanup_and_different_codex_profile_in_real_processes(self):
        user = self.root / "用户 profile"
        disposable = self.root / "temporary"
        user.mkdir(); disposable.mkdir()
        env = {**os.environ, "USERPROFILE": str(user), "HOME": str(user), "TEMP": str(disposable),
               "TMP": str(disposable), "TMPDIR": str(disposable), "EXPECTATION_BRIDGE_DATA": "",
               "CODEX_HOME": str(self.root / "codex-v1"), "PYTHONDONTWRITEBYTECODE": "1"}
        def call(command, payload=None):
            args = [sys.executable, "-B", str(ROOT / "scripts/expectation.py"), "--thread", "long-lived", command]
            if payload is not None:
                args += ["--input", "-"]
            result = subprocess.run(args, input=json.dumps(payload) if payload else None, env=env,
                                    text=True, encoding="utf-8", capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)
        call("activate")
        recorded = call("record", record_payload())
        self.assertEqual(Path(recorded["data_dir"]).resolve(), (user / ".expectation-bridge").resolve())
        # Only remove the disposable directory made by this test, never a system temp root.
        shutil.rmtree(disposable)
        disposable.mkdir()  # Keep every subsequent tempfile probe inside the fixture, never an OS fallback.
        env.update(CODEX_HOME=str(self.root / "codex-v2"), PLUGIN_DATA=str(self.root / "unrelated-cache"))
        after = call("status")
        self.assertEqual(after["task"], recorded["task"])
        self.assertTrue(after["enabled"])

    def test_absolute_override_is_stable_and_relative_override_is_rejected(self):
        with patch.dict(os.environ, {"EXPECTATION_BRIDGE_DATA": str(self.root / "chosen")}, clear=True):
            self.assertEqual(default_data_dir().resolve(), (self.root / "chosen").resolve())
        with patch.dict(os.environ, {"EXPECTATION_BRIDGE_DATA": "relative-records"}, clear=True):
            with self.assertRaisesRegex(BridgeError, "absolute"):
                default_data_dir()

    def test_unavailable_old_temp_does_not_break_persistent_storage_diagnostics(self):
        with patch("record_storage.legacy_data_dir", side_effect=OSError("fixture: removed temp volume")):
            info = storage_info(self.new.data_dir)
        self.assertFalse(info["legacy_records_available"])
        self.assertIn("--from explicitly", info["legacy_probe_error"])

    def test_preview_apply_retry_preserve_source_and_task_but_clear_live_turn_binding(self):
        self.old.activate("T")
        self.old.note_event("T", "UserPromptSubmit", "old-turn")
        saved = self.old.record("T", record_payload())
        raw = self.old._path("T").read_bytes()
        preview = migrate_records(self.old.data_dir, self.new.data_dir)
        self.assertEqual(preview["items"][0]["status"], "ready")
        self.assertFalse(self.new.data_dir.exists())
        applied = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertEqual(applied["copied"], 1)
        restored = self.new.read("T")
        self.assertEqual(restored["task"]["expectation"], saved["task"]["expectation"])
        self.assertEqual(restored["task"]["revisions"], saved["task"]["revisions"])
        self.assertEqual(restored["task"]["revision"], saved["task"]["revision"])
        self.assertIsNone(restored["active_turn_id"])
        self.assertIsNone(restored["task"]["turn_id"])
        self.assertEqual(restored["activity_state"], "unknown")
        again = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertEqual(again["items"][0]["status"], "already_present")
        self.new.note_event("T", "Interrupt", "old-turn")
        self.assertNotEqual(self.new.read("T")["task"]["status"], "interrupted")
        self.assertEqual(self.old._path("T").read_bytes(), raw)
        again = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertEqual(again["items"][0]["status"], "conflict", "even subsequent event history must not be overwritten")

    def test_conflicts_never_overwrite_and_partial_copy_is_explicit(self):
        for thread in ("existing", "new-thread"):
            self.old.activate(thread)
            self.old.record(thread, record_payload())
        self.new.activate("existing")
        replacement = record_payload(); replacement["expectation"]["scope"] = "Newer scope must survive"
        self.new.record("existing", replacement)
        before = self.new._path("existing").read_bytes()
        result = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertTrue(result["blocked"])
        self.assertEqual(result["copied"], 1)
        self.assertEqual(self.new._path("existing").read_bytes(), before)
        self.assertTrue(self.new.read("new-thread")["enabled"])

    def test_bad_schema_duplicate_key_and_identity_are_rejected_without_replacing_source(self):
        self.old.activate("T")
        source = self.old._path("T")
        good = source.read_text(encoding="utf-8")
        variants = [good.replace(f'"schema_version": {json.loads(good)["schema_version"]}', '"schema_version": 999'),
                    good.replace('"enabled": true', '"enabled": true, "enabled": false'),
                    good.replace('"thread_id": "T"', '"thread_id": "different"'), "{broken"]
        for value in variants:
            source.write_text(value, encoding="utf-8")
            result = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
            self.assertTrue(result["blocked"])
            self.assertEqual(result["copied"], 0)
            self.assertEqual(source.read_text(encoding="utf-8"), value)
            self.assertFalse(self.new.data_dir.exists())

    def test_missing_source_cli_is_explicit_without_needing_thread_identity(self):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/expectation.py"),
                                 "--data-dir", str(self.new.data_dir), "migrate", "--from", str(self.root / "missing"), "--apply"],
                                capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no threads directory", json.loads(result.stdout)["message"])
        self.assertFalse(self.new.data_dir.exists())

    def test_unusable_backup_is_rejected_and_repaired_backup_can_be_migrated(self):
        self.old.activate("T")
        self.old.record("T", record_payload())
        path = self.old._path("T")
        original = path.read_bytes()
        for key, value in (("events", [None]), ("revision_counter", "1"), ("revisions", "invalid-list")):
            with self.subTest(key=key):
                damaged = json.loads(original)
                (damaged["task"] if key == "revisions" else damaged)[key] = value
                path.write_text(json.dumps(damaged), encoding="utf-8")
                before = path.read_bytes()
                for apply in (False, True):
                    result = migrate_records(self.old.data_dir, self.new.data_dir, apply=apply)
                    self.assertTrue(result["blocked"])
                    self.assertEqual(result["items"][0]["status"], "invalid")
                    self.assertEqual(result["copied"], 0)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertFalse(self.new.data_dir.exists())
        path.write_bytes(original)
        self.assertEqual(migrate_records(self.old.data_dir, self.new.data_dir, apply=True)["copied"], 1)
        self.new.note_event("T", "UserPromptSubmit", "recovered-turn")
        repaired = self.new.record("T", record_payload(revision=1))
        self.assertEqual(repaired["task"]["revision"], 2)
        self.assertEqual(repaired["activity_state"], "active")

    def test_disabled_records_keep_archived_completion_evidence_and_revision_history(self):
        self.old.activate("T")
        finished = self.old.record("T", record_payload(completed=True))
        finished = self.old.finish("T", {"task_id": "login-fix", "expected_revision": finished["task"]["revision"],
                                        "evidence": ["Actual fixture evidence retained"]})
        self.old.record("T", record_payload("follow-up", revision=finished["task"]["revision"]))
        self.old.disable("T")
        before = self.old.read("T")
        result = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertEqual(result["copied"], 1)
        restored = self.new.read("T")
        self.assertFalse(restored["enabled"])
        self.assertEqual(restored["history"], before["history"])
        self.assertEqual(restored["history"][0]["completion_evidence"], ["Actual fixture evidence retained"])
        self.assertEqual(restored["revision_counter"], before["revision_counter"])

    def test_failed_destination_write_preserves_source_and_can_retry(self):
        self.old.activate("T")
        original = self.old._path("T").read_bytes()
        with patch.object(Store, "_write", side_effect=OSError("fixture: destination storage unavailable")):
            failed = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertTrue(failed["blocked"])
        self.assertFalse(self.new._path("T").exists())
        self.assertEqual(self.old._path("T").read_bytes(), original)
        repaired = migrate_records(self.old.data_dir, self.new.data_dir, apply=True)
        self.assertEqual(repaired["copied"], 1)

    def test_symlink_source_rejected_without_touching_destination(self):
        self.old.activate("T")
        linked = self.root / "linked"
        try:
            linked.symlink_to(self.old.data_dir, target_is_directory=True)
        except OSError as exc:
            self.skipTest("Symlink privilege unavailable: " + str(exc))
        with self.assertRaisesRegex(BridgeError, "symlinks or junctions"):
            migrate_records(linked, self.new.data_dir, apply=True)
        self.assertFalse(self.new.data_dir.exists())


if __name__ == "__main__":
    unittest.main()
