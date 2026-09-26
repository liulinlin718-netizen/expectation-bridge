"""Explicit, restartable record copying. Never overwrite or delete source records."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import stat

from bridge_core import BridgeError, MAX_BYTES, SCHEMA_VERSION, Store, legacy_data_dir, validate_state


def checked_path(path):
    path = Path(path).expanduser().absolute()
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise BridgeError("Migration does not follow symlinks or junctions: " + str(item))
    return path.resolve()


def storage_info(data_dir, thread_id=None):
    info = {"legacy_data_dir": None, "legacy_records_available": False,
            "migration_command": "migrate --from <old-data-dir> (preview), then add --apply",
            "default_policy": "User home/.expectation-bridge; independent of temporary directories and Codex profiles."}
    try:
        legacy = legacy_data_dir()
        available = Store(legacy)._path(thread_id).is_file() if thread_id else any((legacy / "threads").glob("*.json"))
        info.update(legacy_data_dir=str(legacy), legacy_records_available=available and legacy.resolve() != Path(data_dir).resolve())
    except (OSError, RuntimeError):
        # Optional discovery must not make successful durable writes report failure.
        info["legacy_probe_error"] = "Previous temporary directory unavailable; provide --from explicitly."
    return info


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BridgeError("Duplicate JSON key in source record: " + key)
        result[key] = value
    return result


def read_record(path):
    checked_path(path)
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise BridgeError("Source record exceeds the 2 MiB size limit.")
    def invalid_number(value):
        raise BridgeError("Non-finite JSON number: " + value)
    state = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object, parse_constant=invalid_number)
    validate_state(state)
    thread = state["thread_id"]
    if path.name != Store(path.parent.parent)._path(thread).name:
        raise BridgeError("Filename does not match the source conversation identity.")
    return state


def restored_state(state):
    restored = copy.deepcopy(state)
    restored["schema_version"] = SCHEMA_VERSION
    # A saved turn binding is not evidence of a live turn in a new installation.
    restored["active_turn_id"] = None
    if restored.get("task"):
        restored["task"]["turn_id"] = None
        task = restored["task"]
        if task.get("clock") and task["clock"]["mode"] != "finished":
            from budget import transition
            transition(task, "unknown", task["updated_at"], "Restored record; current execution is unconfirmed")
    if restored.get("activity_state") not in {"completed", "interrupted", "turn_stopped"}:
        restored["activity_state"] = "unknown"
    return restored


def migrate_records(source, destination, *, apply=False):
    source, destination = checked_path(source), checked_path(destination)
    if source == destination:
        raise BridgeError("Source and destination are the same directory.")
    threads = checked_path(source / "threads")
    if not threads.is_dir():
        raise BridgeError("Source has no threads directory; provide the previous data directory with --from.")
    origin, target = Store(source), Store(destination)
    items = []
    for path in sorted(threads.glob("*.json")):
        result = {"file": path.name}
        try:
            if not re.fullmatch(r"[a-f0-9]{64}\.json", path.name):
                raise BridgeError("Unsupported record filename.")
            state = read_record(path)
            thread = state["thread_id"]
            result["thread_id"] = thread
            target_path = checked_path(target._path(thread))
            if not apply:
                normalized = restored_state(state)
                result["status"] = ("already_present" if read_record(target_path) == normalized else "conflict") if target_path.exists() else "ready"
            else:
                # Re-read under the same locks used by normal CLI/hook writers.
                with origin._lock(thread), target._lock(thread):
                    normalized = restored_state(read_record(path))
                    checked_path(target_path)
                    if target_path.exists():
                        result["status"] = "already_present" if read_record(target_path) == normalized else "conflict"
                    else:
                        target._write(normalized)
                        result["status"] = "copied"
        except (BridgeError, OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError) as exc:
            result.update(status="invalid", message=str(exc))
        items.append(result)
    blocked = any(item["status"] in {"conflict", "invalid"} for item in items)
    return {"mode": "apply" if apply else "preview", "source": str(source), "data_dir": str(destination),
            "items": items, "copied": sum(item["status"] == "copied" for item in items),
            "blocked": blocked, "source_preserved": True,
            "notice": "Pause old record writers before applying. Existing destination records are never overwritten; partial copies can be retried."}
