#!/usr/bin/env python3
"""CLI and fail-open Codex hooks for Expectation Bridge."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

# runpy (used by cross-shell plugin hooks) does not add this file's directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge_core import BridgeError, ConflictError, MAX_BYTES, Store, build_view, default_data_dir, validate_thread


def read_input(path):
    if path == "-":
        raw = sys.stdin.buffer.read(MAX_BYTES + 1).decode("utf-8-sig")
    else:
        with Path(path).open("r", encoding="utf-8-sig") as handle:
            raw = handle.read(MAX_BYTES + 1)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise BridgeError("Input exceeds the 2 MiB size limit.")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise BridgeError("Input must be a JSON object.")
    return value


def resolve_thread(explicit=None, payload=None):
    """session_id and cwd are deliberately never used for identity."""
    environment = os.environ.get("CODEX_THREAD_ID")
    if payload is not None:
        supplied = payload.get("thread_id")
        if supplied is not None and environment and supplied != environment:
            raise BridgeError("Hook thread_id conflicts with CODEX_THREAD_ID.")
        # --thread is intended for manual CLI/testing, not as a hook fallback.
        return validate_thread(supplied or environment)
    return validate_thread(explicit or environment)


def emit(value):
    text = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    else:
        print(text)


def handle_hook(store, payload):
    thread_id = resolve_thread(payload=payload)
    state = store.read(thread_id)
    if not state["enabled"]:
        return None
    name = payload.get("hook_event_name")
    if name not in {"UserPromptSubmit", "PostToolUse", "Stop", "Interrupt"}:
        return None
    task = state.get("task")
    if name == "PostToolUse" and (payload.get("tool_name") != "update_plan"
                                  or not task or task["status"] == "completed"):
        return None
    event = {"name": name}
    if task:
        event.update(task_id=task["task_id"], expected_revision=task["revision"])
    changed = store.note_event(thread_id, event, payload.get("turn_id"))
    if not changed.get("_event_added") or name in {"Stop", "Interrupt"}:
        return None
    if name == "PostToolUse":
        context = ("Expectation Bridge: the original plan may have changed. Follow the expectation-bridge skill "
                   "to synchronize its record if scope, stages, or forecast materially changed.")
    else:
        context = ("Expectation Bridge is enabled for this thread. Continue the expectation-bridge skill "
                   "using your normal intent understanding and existing plan; read its references only as needed.")
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": context}}


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--thread", help="Independent thread id for manual use/testing; defaults to CODEX_THREAD_ID")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("activate", "off", "status", "hook", "doctor"):
        subparsers.add_parser(command)
    for command in ("record", "finish"):
        child = subparsers.add_parser(command)
        child.add_argument("--input", required=True, help="UTF-8 JSON file, or - for stdin")
    return parser


def main(argv=None):
    args = make_parser().parse_args(argv)
    if args.command == "hook":
        try:
            store = Store(args.data_dir or default_data_dir())
            result = handle_hook(store, read_input("-"))
            if result:
                emit(result)
        except Exception:
            # Hooks cannot block the harness or leak input/state on errors.
            pass
        return 0
    try:
        store = Store(args.data_dir or default_data_dir())
        if args.command == "doctor":
            identity = args.thread or os.environ.get("CODEX_THREAD_ID")
            valid = True
            try:
                validate_thread(identity)
            except BridgeError:
                valid = False
            emit({"python": sys.version.split()[0], "supported_runtime": sys.version_info >= (3, 10),
                  "thread_identity_available": valid,
                  "identity_source": "--thread" if args.thread else "CODEX_THREAD_ID" if identity else None,
                  "data_dir": str(store.data_dir), "native_host_tested": False,
                  "limitations": ["Hook thread identity passthrough and trust must be tested in the target Codex client.",
                                  "session_id is never a fallback; missing hook identity silently disables injection.",
                                  "The default user-scoped temporary data directory may be cleaned by the operating system; use EXPECTATION_BRIDGE_DATA for durable history.",
                                  "Forecasts are advisory; no control of host execution or native floating UI."]})
            return 0
        thread_id = resolve_thread(args.thread)
        if args.command == "activate":
            state = store.activate(thread_id)
        elif args.command == "off":
            state = store.disable(thread_id)
        elif args.command == "status":
            state = store.read(thread_id)
        elif args.command == "record":
            state = store.record(thread_id, read_input(args.input))
        else:
            state = store.finish(thread_id, read_input(args.input))
        emit(build_view(state))
        return 0
    except (BridgeError, ValueError, OSError, UnicodeError, RuntimeError) as exc:
        emit({"error": "conflict" if isinstance(exc, ConflictError) else "invalid_input", "message": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
