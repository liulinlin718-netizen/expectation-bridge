#!/usr/bin/env python3
"""Prepare the personal marketplace, then use the native Codex installer.

The official plugin-creator helpers are an explicit installation dependency.
They are NOT redistributed here because their redistribution license is unknown.
--home is a preparation-only sandbox: it never invokes the Codex CLI.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

from distribution import DistributionError, PLUGIN_NAME, release_files, safe_path

HELPERS = (
    "create_basic_plugin.py", "identifier_validation.py", "read_marketplace_name.py",
    "update_plugin_cachebuster.py",
)


def locate_skill(explicit: Path | None = None) -> Path:
    if explicit is not None:
        candidates = [explicit]
    else:
        codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
        candidates = [codex_home / "skills/.system/plugin-creator", codex_home / "skills/plugin-creator"]
    for candidate in candidates:
        if all((candidate / "scripts" / name).is_file() for name in HELPERS):
            return candidate.absolute()
    raise DistributionError("Official plugin-creator helpers were not found. Install that skill or pass --skill-root PATH; nothing was installed.")


def helper(skill: Path, name: str, *args: object) -> str:
    result = subprocess.run(
        [sys.executable, str(skill / "scripts" / name), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    if result.returncode:
        raise DistributionError(f"Official helper {name} failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def native_install(command: list[str]) -> tuple[dict, int]:
    """Only this function invokes the native installer; sandbox never calls it."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    except OSError as exc:
        return {"status": "install_failed", "error": str(exc)}, 1
    if result.returncode:
        return {"status": "install_failed", "cli_exit_code": result.returncode, "detail": (result.stderr or result.stdout).strip()}, 1
    return {
        "status": "installed", "detail": result.stdout.strip(),
        "next_step": "Start a new Codex task. Hook trust may require host approval. Activate only the desired task with $expectation-bridge.",
    }, 0


def prepare(source: Path, home: Path, skill: Path, *, dry_run: bool = False) -> dict:
    source, home = source.absolute(), home.absolute()
    files = release_files(source)
    marketplace = safe_path(home, ".agents/plugins/marketplace.json")
    # Personal marketplace root is the home, not marketplace.json's directory.
    target = safe_path(home, f"plugins/{PLUGIN_NAME}")
    if (source.resolve() == target.resolve() or source.resolve() in target.resolve().parents
            or target.resolve() in source.resolve().parents):
        raise DistributionError("Source must be separate from the installation target")
    if target.is_file():
        raise DistributionError("Installation target is a file")
    marketplace_name, existing_entry = "personal", None
    if marketplace.exists():
        marketplace_name = helper(skill, "read_marketplace_name.py", "--marketplace-path", marketplace)
        payload = json.loads(marketplace.read_text(encoding="utf-8"))
        entries = payload.get("plugins", [])
        if not isinstance(entries, list):
            raise DistributionError("Marketplace plugins must be a list")
        matches = [item for item in entries if isinstance(item, dict) and item.get("name") == PLUGIN_NAME]
        if len(matches) > 1:
            raise DistributionError("Duplicate plugin entries in marketplace")
        if matches:
            existing_entry = matches[0]
            if existing_entry.get("source") != {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"}:
                raise DistributionError("Existing plugin uses a different source; resolve that mismatch before installing")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", marketplace_name):
        raise DistributionError("Invalid marketplace identifier")
    target_manifest = safe_path(target, ".codex-plugin/plugin.json")
    if target_manifest.exists():
        existing_manifest = json.loads(target_manifest.read_text(encoding="utf-8"))
        if existing_manifest.get("name") != PLUGIN_NAME:
            raise DistributionError("Refusing to overwrite another plugin's manifest")
    for relative in files:
        destination = safe_path(target, relative)
        if destination.exists() and not destination.is_file():
            raise DistributionError(f"Expected a file at {destination}")
    result = {
        "status": "dry_run" if dry_run else "prepared_pending_install",
        "plugin": PLUGIN_NAME, "marketplace_name": marketplace_name,
        "marketplace": str(marketplace), "target": str(target),
        "install_command": ["codex", "plugin", "add", f"{PLUGIN_NAME}@{marketplace_name}"],
        "view_url": f"codex://plugins/{PLUGIN_NAME}?marketplacePath={quote(str(marketplace), safe='')}",
        "files": len(files), "update": existing_entry is not None,
    }
    if dry_run:
        return result
    # Back up only managed files. Never delete the destination or user-owned data.
    previous_marketplace = marketplace.read_bytes() if marketplace.exists() else None
    previous_files = {}
    for relative in set(files) | {".codex-plugin/plugin.json"}:
        destination = safe_path(target, relative)
        previous_files[relative] = destination.read_bytes() if destination.is_file() else None
    try:
        if existing_entry is None:
            args = [PLUGIN_NAME, "--path", target.parent, "--with-marketplace", "--marketplace-path", marketplace]
            if target_manifest.exists():
                args.append("--force")
            helper(skill, "create_basic_plugin.py", *args)
        for relative in files:
            destination = safe_path(target, relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary = tempfile.mkstemp(prefix=".install-", dir=destination.parent)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(safe_path(source, relative).read_bytes())
                os.replace(temporary, destination)
            finally:
                Path(temporary).unlink(missing_ok=True)
        if existing_entry is not None:
            helper(skill, "update_plugin_cachebuster.py", target)
    except Exception:
        for relative, content in previous_files.items():
            destination = safe_path(target, relative)
            if content is None:
                destination.unlink(missing_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
        if previous_marketplace is None:
            marketplace.unlink(missing_ok=True)
        else:
            # Roll back the exact original bytes, never synthesize an entry.
            marketplace.write_bytes(previous_marketplace)
        raise
    result["next_step"] = "Prepared / awaiting UI installation. Open view_url in Codex and install; preparation is not activation."
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--skill-root", type=Path, help="Official plugin-creator skill root")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print intended operations, without writes")
    parser.add_argument("--home", type=Path, help="Preparation-only sandbox home; never runs Codex")
    parser.add_argument("--prepare-only", action="store_true", help="Prepare the personal marketplace for installation in the Codex UI")
    args = parser.parse_args(argv)
    try:
        if args.home is not None and args.home.resolve() == Path.home().resolve():
            raise DistributionError("--home must be a sandbox directory different from your real home")
        skill = locate_skill(args.skill_root)
        result = prepare(args.source, args.home or Path.home(), skill, dry_run=args.dry_run)
        if args.dry_run:
            exit_code = 0
        elif args.home is not None or args.prepare_only:
            exit_code = 2
            result["sandbox"] = args.home is not None
        else:
            executable = shutil.which("codex")
            if executable is None:
                result["reason"] = "Codex CLI was not found. Prepared / awaiting UI installation; not installed."
                exit_code = 2
            else:
                native_result, exit_code = native_install([executable, *result["install_command"][1:]])
                result.update(native_result)
        print(json.dumps(result, ensure_ascii=False))
        return exit_code
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
