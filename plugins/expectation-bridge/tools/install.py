#!/usr/bin/env python3
"""Prepare an isolated or personal marketplace. Only a real install invokes Codex."""
from __future__ import annotations

import argparse
import json
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

from distribution import (
    DistributionError, PLUGIN_NAME, json_bytes, marketplace_data, marketplace_entry,
    release_files, replace_bytes, safe_path,
)


def native_install(command: list[str]) -> tuple[dict, int]:
    """Only this function invokes the native installer; sandbox never calls it."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    except OSError as exc:
        return {"status": "install_failed", "error": str(exc)}, 1
    if result.returncode:
        return {"status": "install_failed", "cli_exit_code": result.returncode, "detail": (result.stderr or result.stdout).strip()}, 1
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from host import check_host
    report = check_host()
    ready = report["status"] in ("discovered", "explicit_only") and report.get("plugin_id") == command[-1]
    return {"status": "installed" if ready else "installed_needs_attention", "host": report,
            "next_step": report["next_step"]}, 0 if ready else 2


def prepare(source: Path, home: Path, *, dry_run: bool = False) -> dict:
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
    payload = marketplace_data("personal")
    existing_entry = None
    if marketplace.exists():
        payload = json.loads(marketplace.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise DistributionError("Marketplace must be an object")
        entries = payload.get("plugins")
        if not isinstance(entries, list):
            raise DistributionError("Marketplace plugins must be a list")
        matches = [item for item in entries if isinstance(item, dict) and item.get("name") == PLUGIN_NAME]
        if len(matches) > 1:
            raise DistributionError("Duplicate plugin entries in marketplace")
        if matches:
            existing_entry = matches[0]
            if existing_entry.get("source") != {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"}:
                raise DistributionError("Existing plugin uses a different source; resolve that mismatch before installing")
    marketplace_name = payload.get("name")
    if not isinstance(marketplace_name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", marketplace_name):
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
    # Stage known files only. Write the marketplace last so a failed copy does not register the plugin.
    staged = {safe_path(target, name): safe_path(source, name).read_bytes() for name in files}
    if existing_entry:
        manifest = json.loads(staged[target_manifest])
        version = manifest["version"].split("+", 1)[0]
        fingerprint = hashlib.sha256()
        for path, content in staged.items():
            fingerprint.update(path.relative_to(target).as_posix().encode() + b"\0" + hashlib.sha256(content).digest())
        manifest["version"] = f"{version}+codex.{fingerprint.hexdigest()[:12]}"
        staged[target_manifest] = json_bytes(manifest)
    else:
        payload["plugins"].append(marketplace_entry())
        staged[marketplace] = json_bytes(payload)
    previous = {}
    try:
        for path, content in staged.items():
            original = path.read_bytes() if path.exists() else None
            if content != original:
                replace_bytes(path, content)
                previous[path] = original
    except OSError:
        for path, original in reversed(previous.items()):
            if original is None:
                path.unlink(missing_ok=True)
            else:
                replace_bytes(path, original)
        raise
    result["next_step"] = "Prepared / awaiting UI installation. Open view_url in Codex and install; preparation is not activation."
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--dry-run", action="store_true", help="Validate and print intended operations, without writes")
    parser.add_argument("--home", type=Path, help="Preparation-only sandbox home; never runs Codex")
    parser.add_argument("--prepare-only", action="store_true", help="Prepare the personal marketplace for installation in the Codex UI")
    args = parser.parse_args(argv)
    try:
        if args.home is not None and args.home.resolve() == Path.home().resolve():
            raise DistributionError("--home must be a sandbox directory different from your real home")
        result = prepare(args.source, args.home or Path.home(), dry_run=args.dry_run)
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
