# Changelog

## 0.3.1 — Public preview

- Reject damaged saved-state structures at read and migration boundaries; preserve originals for repair and retry.
- Distinguish real plan-tool call IDs, ignore known old prompt retries and retire stopped/interrupted turn bindings so manual updates do not revive an ended turn.
- Verify distinct task/fork IDs and explicit record isolation with a real isolated App Server; keep automatic hook identity and delivery as a separate unverified gate.
- Store records in a user-owned persistent directory by default, independent of temp cleanup, plugin cache and Codex profile; keep explicit absolute data-directory overrides.
- Add preview/apply migration from old temp records or backups. Preserve source files and destination conflicts, retain history/evidence, and clear stale live-turn bindings. Installation/upgrade tests keep all controlled data and profiles on D in isolated fixtures.
- Open the current conversation's read-only dashboard with `expectation.py panel`; it reuses the controller's identity and data directory without enabling recording.
- Require `expected_revision` when updating, replacing or completing an existing task. A missing or stale revision cannot overwrite newer scope or evidence.
- Re-enabling preserves the saved plan but clears the old turn binding. The live dashboard distinguishes a recorded plan from confirmed execution.
- Simplify explicit activation to one controller call; keep diagnostics optional.
- Validated saved-state recovery, event identity, dashboard boundaries and native installation in isolated Codex profiles. See the versioned release checks and CI for run-specific evidence. Automatic host delivery remains unverified.

## 0.3.0 — Public release candidate

- English-first documentation and an English/Chinese offline and live dashboard.
- Public native marketplace source bundle; end-user installation does not need developer helpers.
- MIT license, contribution and security guidance, issue templates and CI configuration.
- Release allowlists exclude historical local validation logs and working data.
- Explicit activation, off and status controls remain unchanged.

## 0.2.1 — Local plugin installation

- Verified installation and discovery in the local Codex personal marketplace.
- Separated enable, disable and read-only status skill behavior.
- Serialized existing record reads with writes to address a Windows file-sharing race.

## 0.2.0 — Browser acceptance prototype

- Offline scripted demo, local read-only dashboard, floating views and receipt export.
- Native-plan records, justified or unknown estimates, revision reasons and completion evidence.
