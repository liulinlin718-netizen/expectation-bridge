#!/usr/bin/env python3
"""Exercise the installed artifact with a real CLI and a local Responses fixture.

No login, model request to a provider, trust override, or real profile is needed.
The fixture verifies skill delivery, not the reasoning of a live model.
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import zipfile

from distribution import PLUGIN_NAME
from public_repo import export_repository

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ID = f"{PLUGIN_NAME}@{PLUGIN_NAME}"


def profile_env(root):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("CODEX_", "OPENAI_", "ANTHROPIC_", "AZURE_"))}
    for key, folder in (("CODEX_HOME", "profile"), ("CODEX_SQLITE_HOME", "sqlite"),
                        ("HOME", "home"), ("USERPROFILE", "home"), ("APPDATA", "roaming"),
                        ("LOCALAPPDATA", "local"), ("EXPECTATION_BRIDGE_DATA", "records"),
                        ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache"),
                        ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state")):
        dest = root / folder
        dest.mkdir(exist_ok=True)
        env[key] = str(dest)
    env.update(NO_PROXY="localhost,127.0.0.1", no_proxy="localhost,127.0.0.1", PYTHONDONTWRITEBYTECODE="1")
    return env


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_error(404)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.headers.get("Content-Encoding") == "zstd":
            from compression import zstd  # Only compressed test requests require Python 3.14.
            raw = zstd.decompress(raw)
        request = json.loads(raw)
        # Discard content immediately. Keep just the number of copies of the installed skill.
        messages = [json.dumps(m.get("content"), ensure_ascii=False) for m in request["input"]]
        self.server.received.append(sum(m.count(self.server.skill) for m in messages))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        item = {"id": "msg_fixture", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "OK", "annotations": []}]}
        for event in [
            {"type": "response.created", "response": {"id": "resp_fixture", "model": "fixture"}},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {"id": "resp_fixture", "status": "completed", "output": [item]}},
        ]:
            self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
        self.wfile.flush()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify(root, executable):
    env = profile_env(root)
    env["PATH"] = str(Path(executable).parent) + os.pathsep + env.get("PATH", "")
    profile = Path(env["CODEX_HOME"])

    def run(*args, payload=None, code=0, extra=None):
        result = subprocess.run(list(map(str, args)), cwd=root, env={**env, **(extra or {})},
                                encoding="utf-8", errors="replace", capture_output=True, timeout=45,
                                input=json.dumps(payload) if payload is not None else "")
        require(result.returncode == code, f"{Path(args[0]).name} {args[1]} failed ({result.returncode}): "
                + (result.stderr or result.stdout)[-500:])
        return result.stdout

    version = run(executable, "--version").strip()
    export = export_repository(ROOT, root / "source")
    with zipfile.ZipFile(export["archive"]) as package:
        package.extractall(root / "unpacked")
    market = root / "unpacked" / PLUGIN_NAME
    run(executable, "plugin", "marketplace", "add", market, "--json")
    install = json.loads(run(executable, "plugin", "add", PLUGIN_ID, "--json"))
    plugin = Path(install["installedPath"])
    require(plugin.resolve().is_relative_to(profile.resolve()), "Plugin was not installed in the test profile.")
    cli = plugin / "scripts/expectation.py"

    def controller(*args, thread=None, **kwargs):
        extra = {"CODEX_THREAD_ID": thread} if thread else {}
        return json.loads(run(sys.executable, "-B", cli, *args, extra=extra, **kwargs))

    diagnosis = controller("doctor", "--host")["host"]
    require(diagnosis["status"] == "explicit_only", f"Unexpected clean profile: {diagnosis}")
    require(set(diagnosis["hooks"].values()) == {"untrusted"}, "Not all plugin hooks were discovered.")
    manifest = json.loads((plugin / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    prompts = manifest["interface"]["defaultPrompt"]
    require(len(prompts) == 3, "Expected enable, status and off prompts.")
    skill = (plugin / "skills" / PLUGIN_NAME / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2].strip()
    config = profile / "config.toml"
    # Use a local test endpoint and an empty profile. The fixture never handles account credentials.
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.skill = json.dumps(skill, ensure_ascii=False)[1:-1]
        server.received = []
        config.write_text(
            'model = "fixture"\nmodel_provider = "fixture"\n[model_providers.fixture]\n'
            'name = "Local test fixture"\n'
            f'base_url = "http://127.0.0.1:{server.server_port}/v1"\n'
            'wire_api = "responses"\nrequires_openai_auth = false\n' + config.read_text(encoding="utf-8"),
            encoding="utf-8")
        Thread(target=server.serve_forever, daemon=True).start()

        def request(prompt, copies):
            server.received.clear()
            run(executable, "exec", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                "--web-search", "disabled", "--json", prompt)
            require(server.received == [copies], f"Expected {copies} skill bodies, received {server.received}")

        try:
            mention = f"[@Expectation Bridge · 预期桥](plugin://{PLUGIN_ID}) "
            for prompt in prompts:
                require(prompt.startswith(diagnosis["invocation"] + " "), "Unqualified plugin prompt.")
                request(mention + prompt, 1)
            request(diagnosis["invocation"] + " 帮我规划岳阳和长沙两天游。", 1)
            request("Write an ordinary outline.", 0)
            require(not list(Path(env["EXPECTATION_BRIDGE_DATA"]).iterdir()), "Discovery created activity records.")
            setup = controller("--compact", "activate", "--host", thread="test-a")
            require(setup["enabled"] and setup["host"].get("prompt_hook") == "review",
                    f"Unexpected reminder setting after activation: {setup['host']}")
            require("last_prompt_at" not in setup and "learning_scope" not in setup, "Unexpected settings in a new chat.")
            # Exercise an independent skill override in the disposable profile, never in the user's.
            with config.open("a", encoding="utf-8") as file:
                file.write(f'\n[[skills.config]]\nname = "{diagnosis["skill"]}"\nenabled = false\n')
            report = controller("--brief", "status", "--host", thread="test-a")["host"]
            require(report["status"] == "skill_disabled", f"Disabled skill was not identified: {report}")
            request(mention + prompts[0], 0)
        finally:
            server.shutdown()

    require(not controller("--compact", "status", thread="test-b")["enabled"], "Discovery activated another chat.")
    question = controller("start", thread="test-a", payload={"question": "两地合计两天，还是每城各两天？"})
    require(question["briefing"]["action"] == "ask" and question["budget"] is None, "Premature budget.")
    started = controller("start", "--before-work", thread="test-a",
                         payload={"expected_revision": question["revision"], "scope": "Two days total",
                                  "outcome": "Two-city route", "depth": "Daily route with transfer",
                                  "basis": "Check transfer", "minutes": [2, 4], "steps": ["Route", "Check transfer"]})
    require(started["briefing"]["time_range"]["min_seconds"] == 120, "The installed runtime lost its budget.")
    require(not controller("--compact", "status", thread="test-b")["enabled"], "Recording escaped its chat.")
    merged = controller("--brief", "update", thread="test-a", payload={
        "task_id": started["task_id"], "expected_revision": started["revision"],
        "steps": ["Combined review"], "reason": "One pass"})
    delivery = {"task_id": started["task_id"], "expected_revision": merged["revision"], "completed_steps": ["1"]}
    incomplete = controller("finish", thread="test-a", payload={**delivery, "evidence": ["Route ready"]}, code=2)
    require(incomplete["error"] == "invalid_input", "An unverified preview counted as complete.")
    finished = controller("--brief", "finish", thread="test-a", payload={
        **delivery, "evidence": ["Both days planned", "Transfer checked"]})
    require(finished["briefing"] is None, "Unexpected final budget announcement.")
    require(not controller("--compact", "off", thread="test-a")["enabled"], "Recording stayed enabled.")
    return {"cli": version, "version": diagnosis["version"], "prompts": len(prompts),
            "manual_invocation": "ok", "unrelated_request": "ok", "disabled_skill": "ok",
            "controller": "ok", "hooks": diagnosis["hooks"], "real_model_calls": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    args = parser.parse_args()
    executable = shutil.which(args.codex)
    if not executable:
        parser.error("Install the Codex CLI before running the native smoke test.")
    with TemporaryDirectory(prefix="eb-smoke-") as root:
        print(json.dumps(verify(Path(root), str(Path(executable).absolute())), indent=2))


if __name__ == "__main__":
    main()
