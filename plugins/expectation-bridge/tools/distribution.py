"""Shared release allowlist and safe path checks (Python 3.10+, stdlib only)."""
from __future__ import annotations

import json
import re
import stat
from pathlib import Path

PLUGIN_NAME = "expectation-bridge"
# Deliberately enumerate files: never recursively package a working directory.
REQUIRED_FILES = (
    ".codex-plugin/plugin.json",
    "README.md",
    "README.zh-CN.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "skills/expectation-bridge/SKILL.md",
    "skills/expectation-bridge/agents/openai.yaml",
    "skills/expectation-bridge/references/commands.md",
    "skills/expectation-bridge/references/examples.md",
    "skills/expectation-bridge/references/calibration.md",
    "skills/expectation-bridge/references/maintenance.md",
    "hooks/hooks.json",
    "scripts/expectation.py",
    "scripts/bridge_core.py",
    "scripts/budget.py",
    "scripts/calibration.py",
    "scripts/record_storage.py",
    "scripts/dashboard.py",
    "web/index.html",
    "web/app.js",
    "web/demo.js",
    "web/style.css",
    "tools/distribution.py",
    "tools/install.py",
    "tools/package.py",
    "tools/README.md",
    "docs/ARCHITECTURE.md",
    "docs/STARTUP.md",
    "docs/COMPATIBILITY.md",
    "docs/RELEASE_CHECKS.md",
    "docs/LAUNCH.md",
    "examples/clear-task.json",
    "examples/unclear-task.json",
)
OPTIONAL_FILES = ("assets/demo.png",)


class DistributionError(ValueError):
    """A release/install operation cannot safely proceed."""


def safe_path(root: Path, relative: str) -> Path:
    """Reject escapes and symlinks/junctions, including existing ancestors."""
    root = root.absolute()
    part = Path(relative)
    if part.is_absolute() or ".." in part.parts or part.drive:
        raise DistributionError(f"Unsafe relative path: {relative}")
    candidate = root / part
    for path in (candidate, *candidate.parents):
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        ):
            raise DistributionError(f"Symbolic links/junctions are not supported: {path}")
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise DistributionError(f"Path escapes root: {candidate}") from exc
    return candidate


def release_files(source: Path) -> list[str]:
    selected = []
    for relative in REQUIRED_FILES + OPTIONAL_FILES:
        path = safe_path(source, relative)
        if not path.is_file():
            if relative in REQUIRED_FILES:
                raise DistributionError(f"Missing release file: {relative}")
            continue
        selected.append(relative)
    manifest = json.loads(safe_path(source, ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    if manifest.get("name") != PLUGIN_NAME:
        raise DistributionError(f"Manifest name must be {PLUGIN_NAME}")
    version = manifest.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,127}", version):
        raise DistributionError("Manifest has an unsafe or missing version")
    return sorted(selected)
