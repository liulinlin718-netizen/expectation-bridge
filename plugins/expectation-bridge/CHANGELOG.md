# Changelog

## 0.8.0

- Clarify only decisions that change the outcome or wait. Use the existing plan for a total range, or name the next check when timing is uncertain.
- Preserve the agreed deliverables through merged and reordered steps. Require matching evidence on tracked work and keep explicit scope changes out of learning.
- Show the last known estimate and its timestamp when activity is unconfirmed. Never turn a later estimate into a pre-work prediction.
- Keep the original estimate when similar tasks show that the pooled correction would be harmful. No new storage, background process or model call.

## 0.7.0

- Separate manual use, chat tracking, prompt readiness, observed prompt events and optional learning in setup checks. Avoid duplicate reminders on explicit skill calls.
- Start with a single scope question or a plan-based estimate. Report time left at milestones and keep the original estimate available after revisions.
- Show a local finish window while the estimate is current. Hide obsolete countdowns and prioritize delivery evidence when work ends.
- Add editable one-time or tracked prompts to the bilingual demo, copyable answers in the live panel and a manual clipboard fallback.
- Explain which observations counted, why samples were excluded and how much evidence is still needed. Keep calibration local and opt-in.

## 0.6.1

- Fix a Windows race when several requests start tracking the same conversation for the first time. Acquiring the lock leaves both empty and existing lock files untouched.
- Synchronize competing starts in the regression test and verify that the saved task belongs to the sole successful caller.
- Avoid rewriting identical learning samples on status checks while preserving recovery after a missed write.

## 0.6.0

- Use the full Codex skill name in every picker prompt. Add on-demand host diagnosis for disabled or duplicated installations, distinct skill settings and hook trust.
- Support native root hook events without an explicit thread field when turn and rollout identity match. Ignore subagent markers and mismatches. Add a one-request hint for a leading plugin chip on compatible trusted hosts.
- Add compact plan input, milestone updates and verified completion while keeping the previous record format. Hide expired or inactive countdowns. Separate task validation, budgets, persistence and views.
- Keep optional learning local. Exclude scope changes, incomplete observations and revoked samples. Bound corrections and verify them against chronological controls.
- Redesign the bilingual panel around the initial budget and scope question. Add a two-city demo, accessible controls, compact mode and small-screen checks.
- Build reproducible plugin and marketplace archives without scaffolding dependencies. Verify generated docs, real CLI skill delivery and browser interaction in CI.

**Upgrade** — The hook commands now use isolated Python. Review changed hooks in Codex before relying on automatic reminders. Explicit skill use remains available without hook trust. Existing records remain readable.

## 0.5.0

- Make the first visible result an agreed delivery and time budget, or a focused scope question / named timing uncertainty, before substantive work. Reuse the existing plan and continue clear tasks without extra approval.
- Repair the skipped-first-plan hook. Add `--brief record` to return an initial announcement payload in the same record call; terminal tasks do not produce a briefing.
- Put the budget ahead of stages in the bilingual dashboard. The demo now shows the announcement before simulated execution; exporting a record is optional.
- Qualify learning by immutable estimate origin. Exclude late and unknown-origin budgets, keep old unqualified samples out of the new cohort, and complete exclusion reasons when the task finishes.
- Keep clarification waits out of execution time. Test that historical calibration reaches the next initial briefing before its actual outcome exists.
- Include the full local learning, budget-clock and visualization modules introduced in 0.4.0 in the public release. No Codex runtime modifications or extra runtime model calls.

## 0.4.0

- Add plan-time budgets, explicitly recorded pause intervals and anchored remaining estimates. Preserve initial predictions and legacy clock semantics.
- Add opt-in local SQLite calibration with conversation, project and machine scopes, chronological shadow evaluation and bounded statistics. Never call an extra model or change the host runtime.
- Add a bilingual budget timeline, waiting/unknown/recovery states, learning evidence and interactive learning examples.
- Add compact acknowledgements, semantic no-op records and a single finish operation for final milestones plus evidence.
- Keep schema 1 readable; preserve original bytes before upgrading existing records to schema 2. Learning is off for existing installations.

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
