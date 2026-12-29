# Diagnostics and existing records

`python "<root>/scripts/expectation.py" doctor` reports identity and storage. Add `--host` to query the current Codex profile only when troubleshooting. It never changes settings. On `skill_disabled` check the separate Skill switch. On `outdated_prompt`, use `$expectation-bridge:expectation-bridge` or update the plugin. `explicit_only` allows manual invocation with optional hooks unavailable. `discovered` does not prove delivery. Installation, conversation activation and trusted hooks differ. A CLI variable is not proof of hook-process identity. Inspect /hooks in the matching Codex profile and review definitions normally; never bypass trust to make a test pass.

The panel distinguishes the latest prompt event from other hook events. If no event is observed or the setup check times out, offer `$expectation-bridge:expectation-bridge` explicitly. Leave current tracking and learning settings intact. Registered hooks have process-dispatch cost even when this conversation is off. Errors fail open.

Data defaults to ~/.expectation-bridge, outside caches and temporary directories. EXPECTATION_BRIDGE_DATA can choose an absolute persistent directory without changing global environment. CLI, hooks and panel must agree. Learning uses learning.sqlite3 under the same root.

`migrate --from <old-data-directory>` previews copying validated records. --apply performs an already-authorized migration; it never deletes sources or overwrites different targets. Conflicts return exit code 2. Old turn bindings are cleared on recovery.

Version 0.3.1 tasks retain legacy forecast semantics: total since first record, including waiting. Finish with forecast and the old clock; new tasks use budget. Do not fabricate past pauses or train on legacy records. Schema 1 remains readable; its first write saves exact original bytes in a sibling .v1-backup before schema 2. Older plugins cannot read schema 2: downgrade requires explicitly restoring a suitable backup, not pointing old code at new state. Back up the full data directory before production upgrade.

Explicit records work without automatic hooks. In that mode the Agent records waits/resume/completion. Unknown intervals remain unsuitable for learning. Do not parse private transcripts for missing activity or substitute a shared session_id for independent identity.
