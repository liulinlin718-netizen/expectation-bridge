#!/usr/bin/env python3
"""Export a clean native marketplace repository using the official scaffold."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

from distribution import DistributionError, PLUGIN_NAME, release_files, safe_path
from install import helper, locate_skill
from package import build_demo

SOURCE_FILES = (
    ".gitignore", "tools/public_repo.py", "tests/test_core.py", "tests/test_hooks.py",
    "tests/test_dashboard.py", "tests/test_distribution.py", "tests/test_public_repo.py", "tests/test_persistence.py",
    "tests/test_budget.py", "tests/test_calibration.py", "tests/test_startup.py",
)
ROOT_FILES = (
    ".github/workflows/ci.yml", ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml", ".github/pull_request_template.md",
    ".github/CI.md",
)


def rebase_links(markdown: str) -> str:
    return re.sub(r"(\]\()(?!(?:[A-Za-z][\w+.-]*:|#|/))([^\s)]+)(\))",
                  rf"\1plugins/{PLUGIN_NAME}/\2\3", markdown)


def export_repository(source: Path, output: Path, skill: Path) -> dict:
    source, output = source.absolute(), output.absolute()
    files = release_files(source) + list(SOURCE_FILES)
    repository = source if (source / ".github").is_dir() else source.parents[1]
    for relative in files:
        if not safe_path(source, relative).is_file():
            raise DistributionError(f"Missing public source file: {relative}")
    for relative in ROOT_FILES:
        if not safe_path(repository, relative).is_file():
            raise DistributionError(f"Missing repository file: {relative}")
    safe_path(output, "plugins")
    if output.exists() and any(output.iterdir()):
        raise DistributionError("Output must be empty; choose another directory to preserve existing work.")
    marketplace = output / ".agents/plugins/marketplace.json"
    # A separate public marketplace avoids colliding with the existing personal one.
    helper(skill, "create_basic_plugin.py", PLUGIN_NAME, "--path", output / "plugins",
           "--with-marketplace", "--marketplace-path", marketplace,
           "--marketplace-name", PLUGIN_NAME)
    plugin = output / "plugins" / PLUGIN_NAME
    written = [".agents/plugins/marketplace.json"]
    for relative in files:
        target = safe_path(plugin, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(safe_path(source, relative), target)
        written.append(target.relative_to(output).as_posix())
    for relative in ROOT_FILES:
        target = safe_path(output, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(safe_path(repository, relative), target)
        written.append(relative)
    for relative in ("README.md", "README.zh-CN.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE", ".gitignore"):
        content = safe_path(source, relative).read_text(encoding="utf-8")
        (output / relative).write_text(rebase_links(content) if relative.endswith(".md") else content, encoding="utf-8")
        written.append(relative)
    demo_dir = output / "docs"
    demo_dir.mkdir()
    build_demo(source, demo_dir).rename(demo_dir / "index.html")
    (demo_dir / ".nojekyll").write_text("", encoding="utf-8")
    written.extend(("docs/index.html", "docs/.nojekyll"))
    manifest = json.loads((plugin / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    archive = safe_path(output.parent, f"{PLUGIN_NAME}-{manifest['version']}-source.zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative in sorted(written):
            info = zipfile.ZipInfo(f"{PLUGIN_NAME}/{relative}", date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, (output / relative).read_bytes())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    safe_path(output.parent, archive.name + ".sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    return {"repository": str(output), "archive": str(archive), "files": len(written), "sha256": digest}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skill-root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(export_repository(args.source, args.output, locate_skill(args.skill_root))))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
