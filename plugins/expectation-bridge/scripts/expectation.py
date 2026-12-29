#!/usr/bin/env python3
"""CLI and fail-open Codex hooks for Expectation Bridge."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

# runpy (used by cross-shell plugin hooks) does not add this file's directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_model import (
    BridgeError, BusyError, ConflictError, MAX_BYTES, default_data_dir,
    parse_json, record_path, utc_now, validate_thread,
)


def read_input(path):
    if path == "-":
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        with Path(path).open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise BridgeError("Input exceeds the 2 MiB size limit.")
    value = parse_json(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise BridgeError("Input must be a JSON object.")
    return value


def resolve_thread(explicit=None, payload=None):
    """CLI identity is explicit. Never infer a thread from the working directory."""
    environment = os.environ.get("CODEX_THREAD_ID")
    if payload is not None:
        supplied = payload.get("thread_id")
        if supplied is not None and environment and supplied != environment:
            raise BridgeError("Hook thread_id conflicts with CODEX_THREAD_ID.")
        if supplied is not None or environment:
            return validate_thread(supplied if supplied is not None else environment)
        # Native Codex 0.180 hooks omit thread_id. Subagents can share the
        # parent's session_id. Require an independent matching rollout name,
        # a turn and no subagent markers. Never open the transcript.
        from uuid import UUID
        session = validate_thread(payload.get("session_id"))
        filename = Path(payload.get("transcript_path") or "").name
        if (str(UUID(session)) != session or not payload.get("turn_id")
                or not filename.startswith("rollout-") or not filename.endswith(f"-{session}.jsonl")):
            raise BridgeError("No independent hook identity.")
        return session
    return validate_thread(explicit or environment)


def emit(value):
    text = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    else:
        print(text)


def selected_plugin(prompt):
    """An initial Codex plugin chip can request a one-turn hint without opting into tracking."""
    if not isinstance(prompt, str) or not prompt.lstrip().startswith("[@"):
        return False
    import re
    return bool(re.match(r"\s*\[@[^\]\r\n]{1,128}\]\(plugin://expectation-bridge@[\w.-]+\)",
                         prompt[:512])) and "$expectation-bridge:expectation-bridge" not in prompt


def handle_hook(store, payload):
    if any(payload.get(k) is not None for k in ("agent_id", "agent_type", "agent_transcript_path")):
        return None
    thread_id = resolve_thread(payload=payload)
    name = payload.get("hook_event_name")
    if name not in {"UserPromptSubmit", "PostToolUse", "Stop", "Interrupt"}:
        return None
    if name == "PostToolUse" and payload.get("tool_name") != "update_plan":
        return None
    if store is None:
        directory = default_data_dir()
        if not record_path(directory, thread_id).is_file() and not (
                name == "UserPromptSubmit" and selected_plugin(payload.get("prompt"))):
            return None
        from bridge_core import Store
        store = Store(directory)
    event = {"name": name}
    if payload.get("thread_id") is None and not os.environ.get("CODEX_THREAD_ID"):
        event["require_bound_turn"] = name != "UserPromptSubmit"
    if name == "UserPromptSubmit" and payload.get("model"):
        event["model"] = payload["model"]
    if name == "PostToolUse" and payload.get("tool_use_id") is not None:
        event["tool_use_id"] = payload["tool_use_id"]
    changed = store.note_event(thread_id, event, payload.get("turn_id"))
    if not changed["enabled"] and name == "UserPromptSubmit" and selected_plugin(payload.get("prompt")):
        context = ("Expectation Bridge was selected for this request only. This is a local plugin. "
                   "Handle control requests first. For work, ask one question if scope is ambiguous, "
                   "otherwise state the deliverable and a plan-based time range or uncertainty before "
                   "execution. Do not enable recording or learning without a separate explicit request. "
                   "For persistent controls use the enabled $expectation-bridge:expectation-bridge skill.")
        return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": context}}
    if not changed.get("_event_added") or name in {"Stop", "Interrupt"}:
        return None
    task = changed.get("task")
    skill = Path(__file__).resolve().parents[1] / "skills/expectation-bridge/SKILL.md"
    if name == "PostToolUse" and task and task["status"] not in {"completed", "cancelled", "failed"}:
        context = "Expectation Bridge: sync material plan or budget changes. Explain changed estimates."
    else:
        context = ("Expectation Bridge is enabled here. Handle off/status first. For new work use normal intent "
                   "understanding to ask one material question or announce the deliverable and a time range "
                   "(or uncertainty) before execution. Register the existing plan once with start --before-work. "
                   "For ongoing work, update only changes. Finish quietly with evidence.")
    context += f" Skill: {skill}"
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": context}}


def make_parser():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--thread", help="Independent thread id for manual use/testing; defaults to CODEX_THREAD_ID")
    parser.add_argument("--compact", action="store_true", help="Bounded acknowledgement without task history")
    parser.add_argument("--brief", action="store_true", help="Return a concise user-facing briefing with the record acknowledgement")
    subparsers = parser.add_subparsers(dest="command", required=True)
    doctor = subparsers.add_parser("doctor", help="Report local capabilities without starting a task")
    doctor.add_argument("--host", action="store_true", help="Check installed plugin, skill, and optional hook trust via the Codex CLI")
    for command in ("activate", "off", "status", "hook"):
        subparsers.add_parser(command)
    for command in ("start", "update", "record", "finish", "close"):
        child = subparsers.add_parser(command)
        child.add_argument("--input", default="-", help="UTF-8 JSON file or - for stdin (default)")
        if command == "start":
            child.add_argument("--activate", action="store_true", help="Also enable this conversation when explicitly requested")
            child.add_argument("--before-work", action="store_true", help="The estimate precedes substantive execution")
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


def run_hook(data_dir=None):
    try:
        store = None
        if data_dir is not None:
            from bridge_core import Store
            store = Store(data_dir)
        result = handle_hook(store, read_input("-"))
        if result:
            emit(result)
    except Exception:
        # A host callback cannot block work or disclose input/state on failure.
        pass
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["hook"]:
        # Most dispatched hooks have no active record. Avoid the CLI parser,
        # workflow, projection, storage and learning imports on that path.
        return run_hook()
    from bridge_core import Store
    from projections import briefing, build_view, compact_view
    from record_storage import migrate_records, storage_info

    args = make_parser().parse_args(argv)
    if args.command == "hook":
        return run_hook(args.data_dir)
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
            report = {"python": sys.version.split()[0], "supported_runtime": sys.version_info >= (3, 10),
                      "thread_identity_available": valid,
                      "identity_source": "--thread" if args.thread else "CODEX_THREAD_ID" if identity else None,
                      "data_dir": str(store.data_dir), "storage": storage_info(store.data_dir),
                      "host": {"status": "not_checked", "next_step": "Use doctor --host to check native discovery."}}
            if args.host:
                from host import check_host
                report["host"] = check_host()
            emit(report)
            return 0 if report["host"]["status"] in {"not_checked", "discovered", "explicit_only"} else 2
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
        elif args.command == "start":
            state = store.start(thread_id, read_input(args.input), activate=args.activate, before_work=args.before_work)
        elif args.command == "update":
            state = store.update(thread_id, read_input(args.input))
        elif args.command == "record":
            state = store.record(thread_id, read_input(args.input))
        elif args.command == "close":
            state = store.close(thread_id, read_input(args.input))
        else:
            state = store.finish(thread_id, read_input(args.input))
        now = utc_now() if args.command == "status" else None
        if args.brief or args.command == "start":
            emit({**compact_view(state, now), "briefing": briefing(state, now)})
            return 0
        emit(compact_view(state, now) if args.compact or args.command == "update" else
             {**build_view(state), "data_dir": str(store.data_dir), "storage": storage_info(store.data_dir, thread_id)})
        return 0
    except (ValueError, OSError, RuntimeError, OverflowError) as exc:
        if isinstance(exc, PermissionError):
            emit({"error": "permission_denied", "message": "Cannot access the input or record directory. Continue the task without claiming tracking succeeded."})
        else:
            kind = ("busy" if isinstance(exc, BusyError) else "conflict" if isinstance(exc, ConflictError)
                    else "io_error" if isinstance(exc, OSError) else "invalid_input")
            emit({"error": kind, "message": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
