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
from bridge_core import BridgeError, ConflictError, MAX_BYTES, Store, build_view, compact_view, briefing, default_data_dir, validate_thread
from record_storage import migrate_records, storage_info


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
    if name == "PostToolUse" and payload.get("tool_name") != "update_plan":
        return None
    event = {"name": name}
    if name == "UserPromptSubmit" and payload.get("model"):
        event["model"] = payload["model"]
    if name == "PostToolUse" and payload.get("tool_use_id") is not None:
        event["tool_use_id"] = payload["tool_use_id"]
    if task:
        event.update(task_id=task["task_id"], expected_revision=task["revision"])
    changed = store.note_event(thread_id, event, payload.get("turn_id"))
    if not changed.get("_event_added") or name in {"Stop", "Interrupt"}:
        return None
    skill = Path(__file__).resolve().parents[1] / "skills/expectation-bridge/SKILL.md"
    if name == "PostToolUse" and task and task["status"] not in {"completed", "cancelled", "failed"}:
        context = ("Expectation Bridge: the original plan may have changed. Follow the expectation-bridge skill "
                   "to synchronize its record if scope, stages, or budget materially changed, and tell the user why.")
    else:
        context = ("Expectation Bridge is enabled for this thread. Continue the expectation-bridge skill "
                   "using your normal intent understanding and existing plan. For a new task, before substantive work, "
                   "tell the user the understood deliverable and time budget (or the specific uncertainty). "
                   "Ask one material scope/depth question when needed; use the answer before dependent work. "
                   "Record and announce the budget during original planning, never as an after-work recap. "
                   "For ongoing work, keep the existing agreement and update only meaningful changes. "
                   "Handle off/status requests first; no new planner or model call.")
    context += f" Skill: {skill}"
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": context}}


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--thread", help="Independent thread id for manual use/testing; defaults to CODEX_THREAD_ID")
    parser.add_argument("--compact", action="store_true", help="Bounded acknowledgement without task history")
    parser.add_argument("--brief", action="store_true", help="Return a concise user-facing briefing with the record acknowledgement")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("activate", "off", "status", "hook", "doctor"):
        subparsers.add_parser(command)
    for command in ("record", "finish", "close"):
        child = subparsers.add_parser(command)
        child.add_argument("--input", required=True, help="UTF-8 JSON file, or - for stdin")
    learning = subparsers.add_parser("learning", help="Local learning controls for this conversation")
    learning.add_argument("--scope", choices=("off", "thread", "project", "machine"))
    learning.add_argument("--project", type=Path)
    learning.add_argument("--clear", action="store_true", help="Clear samples in the selected learning scope")
    panel = subparsers.add_parser("panel", help="Serve this conversation's read-only panel using the same identity and data directory")
    panel.add_argument("--port", type=int, default=0)
    migrate = subparsers.add_parser("migrate", help="Preview or copy old records without deleting sources or overwriting existing records")
    migrate.add_argument("--from", dest="source", type=Path, help="Previous data directory; defaults to the previous temporary location")
    migrate.add_argument("--apply", action="store_true", help="Copy validated records; otherwise only preview")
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
        if args.command == "migrate":
            from bridge_core import legacy_data_dir
            result = migrate_records(args.source or legacy_data_dir(), store.data_dir, apply=args.apply)
            emit(result)
            return 2 if result["blocked"] else 0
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
                  "automatic_hooks": {
                      "status": "not_checked",
                      "next_step": "In the same Codex CLI profile, open /hooks and review/trust the four Expectation Bridge hooks. Re-review changed definitions.",
                      "identity": "This command's identity is not proof of hook-process identity; session_id is never a substitute."},
                  "storage": storage_info(store.data_dir),
                  "limitations": ["Hook thread identity passthrough and trust must be tested in the target Codex client.",
                                  "session_id is never a fallback; missing hook identity silently disables injection.",
                                  "Back up the data directory separately; use migrate to copy previous temporary records before cleanup.",
                                  "Forecasts are advisory; no control of host execution or native floating UI."]})
            return 0
        thread_id = resolve_thread(args.thread)
        if args.command == "learning":
            import sqlite3
            try:
                emit(store.learning(thread_id, args.scope, args.project, args.clear))
            except sqlite3.Error:
                emit({"error": "learning_unavailable", "message": "Local statistics are unavailable; task execution is unaffected."})
                return 2
            return 0
        if args.command == "panel":
            from dashboard import main as dashboard_main
            return dashboard_main(["--data-dir", str(store.data_dir), "--thread", thread_id, "--port", str(args.port)])
        if args.command == "activate":
            state = store.activate(thread_id)
        elif args.command == "off":
            state = store.disable(thread_id)
        elif args.command == "status":
            state = store.read(thread_id, reconcile_learning=True)
        elif args.command == "record":
            state = store.record(thread_id, read_input(args.input))
        elif args.command == "close":
            state = store.close(thread_id, read_input(args.input))
        else:
            state = store.finish(thread_id, read_input(args.input))
        if args.brief:
            emit({**compact_view(state), "briefing": briefing(state)})
            return 0
        emit(compact_view(state) if args.compact else
             {**build_view(state), "data_dir": str(store.data_dir), "storage": storage_info(store.data_dir, thread_id)})
        return 0
    except (BridgeError, ValueError, OSError, UnicodeError, RuntimeError) as exc:
        emit({"error": "conflict" if isinstance(exc, ConflictError) else "invalid_input", "message": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
