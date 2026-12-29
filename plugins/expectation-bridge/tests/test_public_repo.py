"""Public source exports exclude local history and use the native marketplace layout."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from distribution import DistributionError
from public_repo import ROOT_FILES, SOURCE_FILES, check_repository, export_repository, rebase_links
from test_distribution import make_source


class PublicRepositoryTests(unittest.TestCase):
    def test_readme_relative_links_are_rebased_without_changing_external_links(self):
        text = "[demo](web/index.html) ![preview](assets/demo.png) [docs](https://example.com) [section](#usage)"
        result = rebase_links(text)
        self.assertIn("](plugins/expectation-bridge/web/index.html)", result)
        self.assertIn("](plugins/expectation-bridge/assets/demo.png)", result)
        self.assertIn("](https://example.com)", result)
        self.assertIn("](#usage)", result)
        roots = "[EN](README.md) [中文](README.zh-CN.md) [license](LICENSE) [help](CONTRIBUTING.md)"
        self.assertEqual(roots, rebase_links(roots))

    def test_export_is_installable_layout_and_excludes_private_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_source(root)
            for relative in (*SOURCE_FILES, *ROOT_FILES):
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture", encoding="utf-8")
            (source / "docs/private-notes.md").write_text("do-not-ship")
            output = root / "public"
            result = export_repository(source, output)
            market = json.loads((output / ".agents/plugins/marketplace.json").read_text())
            self.assertEqual(market["name"], "expectation-bridge")
            plugin = output / market["plugins"][0]["source"]["path"]
            self.assertTrue((plugin / "scripts/expectation.py").is_file())
            self.assertTrue((output / ".github/workflows/ci.yml").is_file())
            with zipfile.ZipFile(result["archive"]) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertFalse(any("private-notes" in name for name in bundle.namelist()))
            rebuilt = export_repository(plugin, root / "rebuilt")
            self.assertEqual(rebuilt["sha256"], result["sha256"])
            # A normal Windows Git checkout may use CRLF for generated documents.
            readme = output / "README.md"
            readme.write_bytes((readme.read_text(encoding="utf-8") + "\n").encode())
            (plugin / "README.md").write_bytes(readme.read_bytes())
            readme.write_bytes(readme.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(check_repository(plugin), {"public_files": "current"})
            (output / "docs/index.html").write_text("outdated", encoding="utf-8")
            with self.assertRaisesRegex(DistributionError, "docs/index.html"):
                check_repository(plugin)
            sentinel = output / "my-changes.txt"
            sentinel.write_text("preserve")
            with self.assertRaises(DistributionError):
                export_repository(source, output)
            self.assertEqual(sentinel.read_text(), "preserve")


if __name__ == "__main__":
    unittest.main()
