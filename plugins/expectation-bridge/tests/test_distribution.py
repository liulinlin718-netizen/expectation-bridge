"""Release and installer tests. All writes stay inside TemporaryDirectory."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import distribution
import install as installer

package_spec = importlib.util.spec_from_file_location("bridge_package", TOOLS / "package.py")
packager = importlib.util.module_from_spec(package_spec)
package_spec.loader.exec_module(packager)


def make_source(root: Path) -> Path:
    source = root / "source"
    for relative in distribution.REQUIRED_FILES:
        destination = source / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(f"Fixture for {relative}\n", encoding="utf-8")
    (source / ".codex-plugin/plugin.json").write_text(
        json.dumps({"name": distribution.PLUGIN_NAME, "version": "0.1.0"}), encoding="utf-8"
    )
    return source


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = make_source(self.root)

    def test_allowlist_excludes_working_data_and_is_reproducible(self):
        marker = "sensitive-session-token-do-not-distribute"
        for relative in ("state/threads.json", "examples/private.json", ".env", "scripts/__pycache__/cache.pyc", "web/session.json", "tools/private.py"):
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(marker, encoding="utf-8")
        first = packager.build_package(self.source, self.root / "first")
        second = packager.build_package(self.source, self.root / "second")
        self.assertEqual(first["sha256"], second["sha256"])
        archive = Path(first["archive"])
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), first["sha256"])
        self.assertIn(first["sha256"], Path(first["checksum"]).read_text())
        with zipfile.ZipFile(archive) as bundle:
            expected = {f"expectation-bridge/{name}" for name in distribution.REQUIRED_FILES}
            self.assertEqual(set(bundle.namelist()), expected)
            for name in bundle.namelist():
                self.assertNotIn(marker.encode(), bundle.read(name))

    def test_missing_required_file_and_unsafe_version_fail_before_output(self):
        output = self.root / "dist"
        (self.source / "scripts/expectation.py").unlink()
        with self.assertRaises(distribution.DistributionError):
            packager.build_package(self.source, output)
        self.assertFalse(output.exists())
        (self.source / "scripts/expectation.py").write_text("fixture")
        (self.source / ".codex-plugin/plugin.json").write_text(json.dumps({"name": "expectation-bridge", "version": "../../escape"}))
        with self.assertRaises(distribution.DistributionError):
            packager.build_package(self.source, output)
        self.assertFalse(output.exists())

    def test_private_and_historical_validation_notes_are_not_packaged(self):
        private_docs = ("docs/INSTALL_VALIDATION.md", "docs/BEHAVIOR_REVIEW.md", "docs/private-session-notes.md")
        for relative in private_docs:
            (self.source / relative).write_text("Synthetic validation fixture", encoding="utf-8")
        result = packager.build_package(self.source, self.root / "dist")
        with zipfile.ZipFile(result["archive"]) as bundle:
            for relative in private_docs:
                self.assertNotIn(f"expectation-bridge/{relative}", bundle.namelist())

    def test_escape_paths_are_rejected(self):
        for relative in ("../escape", str(self.root / "absolute")):
            with self.assertRaises(distribution.DistributionError):
                distribution.safe_path(self.source, relative)

    def test_source_symlink_is_rejected(self):
        destination = self.source / "scripts/expectation.py"
        destination.unlink()
        external = self.root / "private.py"
        external.write_text("private")
        try:
            destination.symlink_to(external)
        except OSError:
            self.skipTest("OS does not permit symlink creation")
        with self.assertRaises(distribution.DistributionError):
            packager.build_package(self.source, self.root / "dist")


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = make_source(self.root)
        self.home = self.root / "sandbox-home"
        try:
            self.skill = installer.locate_skill()
        except distribution.DistributionError:
            self.skill = None

    def require_helpers(self):
        if self.skill is None:
            self.skipTest("Official plugin-creator helpers unavailable; pass/install them for integration coverage")
        return self.skill

    def test_missing_helper_fails_without_writes(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            code = installer.main(["--source", str(self.source), "--skill-root", str(self.root / "absent"), "--home", str(self.home)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(errors.getvalue())["status"], "failed")
        self.assertFalse(self.home.exists())

    def test_dry_run_writes_nothing(self):
        result = installer.prepare(self.source, self.home, self.require_helpers(), dry_run=True)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(Path(result["target"]), self.home / "plugins/expectation-bridge")
        self.assertEqual(Path(result["marketplace"]), self.home / ".agents/plugins/marketplace.json")
        self.assertFalse(self.home.exists())

    def test_sandbox_never_invokes_codex(self):
        output = io.StringIO()
        with patch.object(installer, "native_install", side_effect=AssertionError("must not install")), contextlib.redirect_stdout(output):
            code = installer.main(["--source", str(self.source), "--skill-root", str(self.require_helpers()), "--home", str(self.home)])
        result = json.loads(output.getvalue())
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "prepared_pending_install")
        self.assertTrue(result["sandbox"])
        self.assertEqual(Path(result["target"]), self.home / "plugins/expectation-bridge")
        self.assertTrue((Path(result["target"]) / "scripts/expectation.py").is_file())
        marketplace = json.loads(Path(result["marketplace"]).read_text(encoding="utf-8"))
        source_path = marketplace["plugins"][0]["source"]["path"]
        self.assertEqual(source_path, "./plugins/expectation-bridge")
        self.assertEqual((self.home / source_path).resolve(), Path(result["target"]).resolve())
        self.assertFalse((self.home / ".agents/plugins/plugins").exists())

    def test_other_marketplace_entries_and_unknown_files_survive_update(self):
        marketplace = self.home / ".agents/plugins/marketplace.json"
        marketplace.parent.mkdir(parents=True)
        original = {"name": "my_personal", "interface": {"displayName": "My custom marketplace"}, "extra": {"preserve": True}, "plugins": [{"name": "other", "source": {"source": "local", "path": "./plugins/other"}, "custom": 123}]}
        marketplace.write_text(json.dumps(original), encoding="utf-8")
        first = installer.prepare(self.source, self.home, self.require_helpers())
        added = json.loads(marketplace.read_text(encoding="utf-8"))
        self.assertEqual(added["plugins"][0], original["plugins"][0])
        self.assertEqual(added["interface"], original["interface"])
        self.assertEqual(added["extra"], original["extra"])
        self.assertEqual(len(added["plugins"]), 2)
        self.assertEqual(first["install_command"][-1], "expectation-bridge@my_personal")
        target = Path(first["target"])
        (target / "keep-my-data.json").write_text("user data", encoding="utf-8")
        before = marketplace.read_bytes()
        (self.source / "scripts/expectation.py").write_text("updated code", encoding="utf-8")
        second = installer.prepare(self.source, self.home, self.require_helpers())
        self.assertTrue(second["update"])
        self.assertEqual(before, marketplace.read_bytes())
        self.assertEqual((target / "keep-my-data.json").read_text(), "user data")
        self.assertEqual((target / "scripts/expectation.py").read_text(), "updated code")
        self.assertTrue(json.loads((target / ".codex-plugin/plugin.json").read_text())["version"].startswith("0.1.0+codex."))

    def test_foreign_plugin_source_rejected_without_modification(self):
        marketplace = self.home / ".agents/plugins/marketplace.json"
        marketplace.parent.mkdir(parents=True)
        marketplace.write_text(json.dumps({"name": "personal", "plugins": [{"name": "expectation-bridge", "source": {"source": "local", "path": "../../someone-elses-directory"}}]}))
        before = marketplace.read_bytes()
        with self.assertRaises(distribution.DistributionError):
            installer.prepare(self.source, self.home, self.require_helpers())
        self.assertEqual(before, marketplace.read_bytes())
        self.assertFalse((self.home / "plugins").exists())

    def test_helper_failure_rolls_back_managed_files_and_preserves_user_data(self):
        skill = self.require_helpers()
        initial = installer.prepare(self.source, self.home, skill)
        target, marketplace = Path(initial["target"]), Path(initial["marketplace"])
        old_manifest = (target / ".codex-plugin/plugin.json").read_bytes()
        old_marketplace = marketplace.read_bytes()
        old_code = (target / "scripts/expectation.py").read_bytes()
        (target / "personal-notes.txt").write_text("keep")
        (self.source / "scripts/expectation.py").write_text("new code")
        original_helper = installer.helper

        def failing_cachebuster(skill_root, name, *args):
            if name == "update_plugin_cachebuster.py":
                raise distribution.DistributionError("simulated helper failure")
            return original_helper(skill_root, name, *args)

        with patch.object(installer, "helper", side_effect=failing_cachebuster):
            with self.assertRaises(distribution.DistributionError):
                installer.prepare(self.source, self.home, skill)
        self.assertEqual((target / ".codex-plugin/plugin.json").read_bytes(), old_manifest)
        self.assertEqual(marketplace.read_bytes(), old_marketplace)
        self.assertEqual((target / "scripts/expectation.py").read_bytes(), old_code)
        self.assertEqual((target / "personal-notes.txt").read_text(), "keep")

    def test_native_cli_failure_cannot_report_success(self):
        failure = subprocess.CompletedProcess(["fake-codex"], 7, stdout="", stderr="install rejected")
        with patch.object(installer.subprocess, "run", return_value=failure):
            result, code = installer.native_install(["fake-codex", "plugin", "add", "expectation-bridge@personal"])
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "install_failed")
        self.assertEqual(result["cli_exit_code"], 7)

    def test_missing_cli_reports_pending_not_installed(self):
        skill = self.require_helpers()
        output = io.StringIO()
        with patch.object(installer.Path, "home", return_value=self.home), patch.object(installer.shutil, "which", return_value=None), contextlib.redirect_stdout(output):
            code = installer.main(["--source", str(self.source), "--skill-root", str(skill)])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output.getvalue())["status"], "prepared_pending_install")

    def test_invalid_marketplace_identifier_fails_before_copy(self):
        marketplace = self.home / ".agents/plugins/marketplace.json"
        marketplace.parent.mkdir(parents=True)
        marketplace.write_text(json.dumps({"name": "bad;command", "plugins": []}))
        with self.assertRaises(distribution.DistributionError):
            installer.prepare(self.source, self.home, self.require_helpers())
        self.assertFalse((self.home / "plugins").exists())

    def test_marketplace_symlink_is_rejected(self):
        skill = self.require_helpers()
        outside = self.root / "outside"
        outside.mkdir()
        self.home.mkdir()
        try:
            (self.home / ".agents").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit symlink creation")
        with self.assertRaises(distribution.DistributionError):
            installer.prepare(self.source, self.home, skill)
        self.assertEqual(list(outside.iterdir()), [])

    def test_target_symlink_is_rejected(self):
        skill = self.require_helpers()
        outside = self.root / "outside"
        outside.mkdir()
        self.home.mkdir()
        try:
            (self.home / "plugins").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit symlink creation")
        with self.assertRaises(distribution.DistributionError):
            installer.prepare(self.source, self.home, skill)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.home / ".agents").exists())


if __name__ == "__main__":
    unittest.main()
