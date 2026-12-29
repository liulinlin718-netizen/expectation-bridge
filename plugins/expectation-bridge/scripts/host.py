"""On-demand native discovery. No model turn, settings writes, or task records."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil

NAME = "expectation-bridge"
SKILL = f"{NAME}:{NAME}"
EVENTS = ("userPromptSubmit", "postToolUse", "stop", "interrupt")


async def _discover(executable, cwd):
    proc = await asyncio.create_subprocess_exec(
        executable, "app-server", "--stdio", cwd=cwd, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=16 * 1024 * 1024)

    def send(**request):
        proc.stdin.write((json.dumps(request) + "\n").encode())

    async def call(n, method, **params):
        send(id=n, method=method, params=params)
        while line := await proc.stdout.readline():
            message = json.loads(line)
            if message.get("id") == n and "method" not in message:
                return message.get("result")
        raise OSError("Codex App Server closed the connection.")

    try:
        # Negotiate optional API support, but never conflate missing APIs with a missing plugin.
        if not await call(1, "initialize", clientInfo={"name": "expectation_doctor", "version": "1"},
                          capabilities={"experimentalApi": True}):
            raise ValueError("Initialization failed")
        send(method="initialized")
        paths = [str(cwd)]
        installed = await call(2, "plugin/installed", cwds=paths)
        skills = await call(3, "skills/list", cwds=paths, forceReload=True)
        hooks = await call(4, "hooks/list", cwds=paths)
        return installed, skills, hooks
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=2)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()


def assessment(installed, skills, hooks):
    """Only return metadata belonging to this plugin, never a host inventory."""
    def result(status, advice, **extra):
        return {"status": status, "next_step": advice, **extra}

    if not installed or "marketplaces" not in installed:
        return result("unsupported", "This Codex client cannot list installed plugins. Check the CLI version.")
    copies = [p for m in installed["marketplaces"] for p in m["plugins"]
              if p["name"] == NAME and p["installed"]]
    if not copies:
        if installed.get("marketplaceLoadErrors"):
            return result("discovery_failed", "Resolve marketplace loading errors and repeat this check.")
        return result("not_installed", "Install Expectation Bridge in this Codex profile.")
    active = [p for p in copies if p["enabled"]]
    if not active:
        return result("plugin_disabled", "Enable Expectation Bridge in the Codex plugins list.")
    if len(active) != 1:
        return result("duplicate_plugins", "Leave one copy enabled to prevent conflicting prompts and hooks.")
    plugin = active[0]
    meta = {"plugin_id": plugin["id"], "version": plugin.get("localVersion") or plugin.get("version")}
    if not skills or not skills.get("data"):
        return result("unsupported", "Skill discovery is unavailable in this Codex client.", **meta)
    matches = [s for group in skills["data"] for s in group["skills"]
               if s.get("pluginId") == plugin["id"] and s["name"] == SKILL]
    if not matches:
        return result("skill_missing", "Check the installed plugin files and reload Codex in this workspace.", **meta)
    if len(matches) != 1:
        return result("duplicate_skills", "Resolve duplicate skills in this profile.", **meta)
    skill = matches[0]
    meta.update(skill=skill["name"], skill_enabled=skill["enabled"])
    if not skill["enabled"]:
        return result("skill_disabled", f"Enable {SKILL} in Codex Skills, then start a new task.", **meta)
    path = Path(skill["path"])
    if not path.is_file() or not (path.parents[2] / "scripts/expectation.py").is_file():
        return result("files_missing", "Reinstall the plugin to restore the skill and controller.", **meta)
    prompt = (skill.get("interface") or {}).get("defaultPrompt", "")
    meta["invocation"] = f"${SKILL}"
    events = {}
    for group in (hooks or {}).get("data", []):
        for hook in group["hooks"]:
            if hook.get("pluginId") == plugin["id"]:
                events[hook["eventName"]] = hook["trustStatus"] if hook["enabled"] else "disabled"
    meta["hooks"] = {name: events.get(name, "missing" if hooks else "unknown") for name in EVENTS}
    meta["hook_delivery"] = "not_tested"
    # Later prompts depend on UserPromptSubmit alone. Other callbacks may
    # be disabled independently, even when the skill is fully available.
    prompt_hook = meta["hooks"]["userPromptSubmit"]
    meta["prompt_hook"] = {"trusted": "ready", "managed": "ready",
                           "modified": "review", "untrusted": "review"}.get(prompt_hook, prompt_hook)
    defaults = (plugin.get("interface") or {}).get("defaultPrompt") or []
    if isinstance(defaults, str):
        defaults = [defaults]
    prompts = [*defaults, prompt] if prompt else defaults
    if any(not isinstance(p, str) or meta["invocation"] not in p.split() for p in prompts):
        return result("outdated_prompt", f"Use ${SKILL} explicitly or update the plugin.", **meta)
    if any(v not in ("trusted", "managed") for v in meta["hooks"].values()):
        return result("explicit_only", "Explicit skill available. Review optional hooks with /hooks in this profile.", **meta)
    return result("discovered", f"Start a new task with ${SKILL}. Hook trust does not prove delivery.", **meta)


def check_host(cwd=None):
    executable = shutil.which("codex")
    if not executable:
        return {"status": "cli_missing", "next_step": "Run this check where the Codex CLI is on PATH."}
    try:
        data = asyncio.run(asyncio.wait_for(_discover(executable, Path(cwd or ".").resolve()), 15))
        return assessment(*data)
    except asyncio.TimeoutError:
        return {"status": "discovery_timeout", "next_step": f"Discovery timed out. Use ${SKILL} explicitly for now."}
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "discovery_failed", "next_step": "Check the Codex CLI and profile, then retry the host check."}
