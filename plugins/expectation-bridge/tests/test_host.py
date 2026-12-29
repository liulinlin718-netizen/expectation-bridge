"""Installed, explicitly selectable, and automatically synchronized are distinct."""
import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from host import assessment, check_host, EVENTS, SKILL


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.plugin = {"id": "expectation-bridge@personal", "installed": True, "enabled": True,
                       "name": "expectation-bridge", "localVersion": "0.6.0"}
        self.skill = {"name": SKILL, "pluginId": self.plugin["id"], "enabled": True,
                      "path": str(ROOT / "skills/expectation-bridge/SKILL.md"),
                      "interface": {"defaultPrompt": "$" + SKILL + " Help."}}
        self.installed = {"marketplaces": [{"plugins": [self.plugin]}]}
        self.skills = {"data": [{"skills": [self.skill]}]}
        self.events = [{"pluginId": self.plugin["id"], "eventName": event, "enabled": True,
                        "trustStatus": "trusted"} for event in EVENTS]

    def check(self):
        return assessment(self.installed, self.skills, {"data": [{"hooks": self.events}]})

    def test_disabled_skill_is_detected_even_if_plugin_and_hooks_are_enabled(self):
        self.skill["enabled"] = False
        self.assertEqual(self.check()["status"], "skill_disabled")
        self.assertFalse(self.skill["enabled"])
        self.plugin["enabled"] = False
        self.assertEqual(self.check()["status"], "plugin_disabled")

    def test_only_the_owning_plugin_and_its_files_count(self):
        self.skill["pluginId"] = "different@different"
        self.assertEqual(self.check()["status"], "skill_missing")
        self.skill["pluginId"] = self.plugin["id"]
        with TemporaryDirectory() as root:
            self.skill["path"] = str(Path(root) / "gone/SKILL.md")
            self.assertEqual(self.check()["status"], "files_missing")

    def test_duplicate_active_plugins_are_reported(self):
        self.installed["marketplaces"].append({"plugins": [{**self.plugin, "id": "expectation-bridge@other"}]})
        self.assertEqual(self.check()["status"], "duplicate_plugins")

    def test_old_invocation_detected_without_exposing_other_plugins(self):
        self.skill["interface"]["defaultPrompt"] = "$expectation-bridge Enable"
        self.skills["data"][0]["skills"].append({"name": "private", "path": "/private/path"})
        answer = self.check()
        self.assertEqual(answer["status"], "outdated_prompt")
        self.assertNotIn("private", json.dumps(answer))
        self.assertEqual(answer["invocation"], "$" + SKILL)

    def test_bad_picker_prompt_is_detected_with_a_valid_skill(self):
        self.plugin["interface"] = {"defaultPrompt": ["$" + SKILL + " Enable", "$expectation-bridge Off"]}
        self.assertEqual(self.check()["status"], "outdated_prompt")

    def test_optional_hooks_can_be_unavailable_without_blocking_explicit_use(self):
        self.assertEqual(self.check()["status"], "discovered")
        self.assertEqual(self.check()["hook_delivery"], "not_tested")
        for flag in ("modified", "untrusted"):
            self.events[0]["trustStatus"] = flag
            self.assertEqual(self.check()["status"], "explicit_only")
        self.events[0]["trustStatus"] = "managed"
        self.events[0]["enabled"] = False
        self.assertEqual(self.check()["status"], "explicit_only")
        self.events.clear()
        self.assertEqual(self.check()["status"], "explicit_only")

    def test_prompt_reminders_do_not_require_all_optional_hooks(self):
        self.events[1]["enabled"] = False
        self.assertEqual(self.check()["prompt_hook"], "ready")
        self.events[0]["trustStatus"] = "modified"
        self.assertEqual(self.check()["prompt_hook"], "review")
        self.events[0]["enabled"] = False
        self.assertEqual(self.check()["prompt_hook"], "disabled")
        self.events.clear()
        self.assertEqual(self.check()["prompt_hook"], "missing")

    def test_timeout_offers_an_explicit_fallback(self):
        with patch("host.shutil.which", return_value="codex"), patch("host._discover", side_effect=asyncio.TimeoutError):
            report = check_host()
        self.assertEqual(report["status"], "discovery_timeout")
        self.assertIn("$" + SKILL, report["next_step"])

    def test_unavailable_cli_or_protocol_does_not_imply_absent_plugin(self):
        with patch("host.shutil.which", return_value=None):
            self.assertEqual(check_host()["status"], "cli_missing")
        self.assertEqual(assessment(None, None, None)["status"], "unsupported")
        self.assertEqual(assessment({"marketplaces": []}, None, None)["status"], "not_installed")
        failed = {"marketplaces": [], "marketplaceLoadErrors": [{}]}
        self.assertEqual(assessment(failed, None, None)["status"], "discovery_failed")
