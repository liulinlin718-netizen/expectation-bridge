#!/usr/bin/env python3
"""Export a clean native marketplace repository using the documented plugin layout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

from distribution import (
    DistributionError, PLUGIN_NAME, archive_files, json_bytes, marketplace_data,
    marketplace_entry, release_files, safe_path,
)
from package import build_demo

SOURCE_FILES = (
    ".gitignore", "tools/public_repo.py", "tests/test_core.py", "tests/test_hooks.py",
    "tests/test_dashboard.py", "tests/test_distribution.py", "tests/test_public_repo.py", "tests/test_persistence.py",
    "tests/test_budget.py", "tests/test_calibration.py", "tests/test_startup.py",
    "tests/browser.js", "tests/test_host.py", "tests/test_workflow.py", "tools/check_codex.py",
)
ROOT_FILES = (
    ".github/workflows/ci.yml", ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml", ".github/pull_request_template.md",
    ".github/CI.md",
)


def rebase_links(markdown: str) -> str:
    root_docs = {"README.md", "README.zh-CN.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE"}

    def rewrite(match):
        ref = match[1]
        if ref.split("#", 1)[0] in root_docs or re.match(r"[\w+.-]+:|#|/", ref):
            return match[0]
        return f"](plugins/{PLUGIN_NAME}/{ref})"

    return re.sub(r"\]\(([^\s)]+)\)", rewrite, markdown)


def export_repository(source: Path, output: Path) -> dict:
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
    data = marketplace_data(PLUGIN_NAME)
    data["plugins"].append(marketplace_entry())
    marketplace.parent.mkdir(parents=True)
    marketplace.write_bytes(json_bytes(data))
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
    return {"repository": str(output), **archive_files(output, written, archive)}


def check_repository(source: Path) -> dict:
    """Detect stale generated root documents, marketplace metadata or Pages output."""
    source = source.resolve()
    if source.name != PLUGIN_NAME or source.parent.name != "plugins":
        raise DistributionError("Run --check in the exported marketplace's plugins/expectation-bridge directory.")
    root = source.parents[1]
    with TemporaryDirectory() as work:
        export = Path(work) / "repository"
        export_repository(source, export)
        stale = []
        for file in export.rglob("*"):
            if not file.is_file():
                continue
            relative = file.relative_to(export)
            if relative.parts[0] == "plugins":
                continue
            target = safe_path(root, relative.as_posix())
            if not target.is_file() or target.read_text(encoding="utf-8") != file.read_text(encoding="utf-8"):
                stale.append(relative.as_posix())
        if stale:
            raise DistributionError("Regenerate public files: " + ", ".join(sorted(stale)))
    return {"public_files": "current"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path)
    action.add_argument("--check", action="store_true", help="Verify generated files in the public checkout")
    args = parser.parse_args()
    try:
        report = check_repository(args.source) if args.check else export_repository(args.source, args.output)
        print(json.dumps(report))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
