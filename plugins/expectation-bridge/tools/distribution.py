"""Shared release allowlist and safe path checks (Python 3.10+, stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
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
    "scripts/host.py",
    "scripts/record_model.py",
    "scripts/plan_input.py",
    "scripts/projections.py",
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
OPTIONAL_FILES = ("assets/demo.png", "assets/demo-zh.png")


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


def marketplace_entry() -> dict:
    return {"name": PLUGIN_NAME,
            "source": {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"},
            "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
            "category": "Productivity"}


def marketplace_data(name: str) -> dict:
    return {"name": name, "interface": {"displayName": "Expectation Bridge" if name == PLUGIN_NAME else "Personal"},
            "plugins": []}


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def replace_bytes(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".bridge-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def archive_files(root: Path, files: list[str], archive: Path) -> dict:
    """One deterministic writer for the runtime and installable source marketplace."""
    checksum = safe_path(archive.parent, archive.name + ".sha256")
    fd, temp = tempfile.mkstemp(prefix=".release-", suffix=".zip", dir=archive.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
            for relative in sorted(files):
                info = zipfile.ZipInfo(f"{PLUGIN_NAME}/{relative}", date_time=(2020, 1, 1, 0, 0, 0))
                info.create_system = 3  # Match POSIX permission metadata on Windows too.
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                data = safe_path(root, relative).read_bytes()
                if Path(relative).suffix.lower() != ".png":
                    data = data.replace(b"\r\n", b"\n")
                bundle.writestr(info, data, compresslevel=9)
        digest = hashlib.sha256(Path(temp).read_bytes()).hexdigest()
        os.replace(temp, archive)
        replace_bytes(checksum, f"{digest}  {archive.name}\n".encode("ascii"))
    finally:
        Path(temp).unlink(missing_ok=True)
    return {"archive": str(archive), "sha256": digest, "checksum": str(checksum), "files": len(files)}
