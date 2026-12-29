# Local learning

No model calls or background trainer. The original plan supplies a raw range. A start can compute a candidate from recent comparable tasks. Finish supplies the outcome. The model should not load or recompute the history.

The correction is returned in the **first record**, so it can inform the user before work starts. Completion only supplies feedback for later tasks; no settlement or learning report is appended to normal delivery.

Use `start --before-work` (or `estimate_timing: before_work` with full record input) only when the initial budget precedes substantive execution. `after_work_started` and omitted/unknown timing are excluded, even if execution duration is complete. This is the agent's assertion, not independently verified message ordering. Older samples without this information remain stored but do not seed the new pre-work calibration cohort. An initially unknown budget stays excluded; a late estimate cannot erase that uncertainty.

## Controls

```text
python "<root>/scripts/expectation.py" learning
python "<root>/scripts/expectation.py" learning --scope thread
python "<root>/scripts/expectation.py" learning --scope project --project <absolute-project-directory>
python "<root>/scripts/expectation.py" learning --scope machine
python "<root>/scripts/expectation.py" learning --scope off
python "<root>/scripts/expectation.py" learning --clear
```

Recording must be enabled before learning. Existing installations remain learning-off. If scope is unspecified when enabling learning, explain and ask which: this conversation, this local project (recommended for ongoing project use), or this machine. Do not ask again if already chosen. A project path groups statistics; it never replaces conversation identity. Changing scope or turning off learning excludes the live sample, even on a later opt-in. The new setting applies to subsequent tasks.

After opt-out this conversation no longer reads or writes statistics. Clear removes statistics in the selected scope, including shared project/machine records; use when the user asks to clear that scope. It preserves task records and prevents delayed old completions from restoring cleared samples. Turning the plugin off also stops learning access for that conversation.

## What is learned

Local SQLite contains opaque identifiers, timestamps, numeric predictions, outcomes and grouped statistics, not prompts, code, task titles or evidence text. Retain at most 500 samples; use the latest 50 comparable results. Model, category, verification level and clock version define compatibility. The candidate uses the median actual-to-predicted midpoint ratio, shrunk toward 1 for small samples. Limit the multiplier to 0.5–2.0. No additional task planning is needed.

- Fewer than 8 usable prior samples: collect; use raw estimates.
- Then: observe candidates saved before seeing outcomes.
- At least 10 prospective comparisons: apply only if median error improves, coverage does not fall and interval score does not worsen. Widening alone is not improvement.
- Check similar sizes only after the overall comparison passes. Reuse earlier comparisons whose original midpoints are within a factor of 1.5 of this plan. With at least three, keep the raw estimate if the interval score worsens and either coverage falls or median error rises. Continue recording candidates for future comparisons.

These are engineering thresholds, not statistical guarantees. The panel reports sample counts, coverage, relative interval width and interval score. Initial raw budgets remain immutable; later remaining estimates are not new samples.

Completed, unchanged-scope tasks with complete observed timing and a known model may be usable. Unknown timing/models, changed scope, cancellations and failures are separate outcomes. Real overruns and fast completions stay in the data. Never assert timing_complete merely to increase usable sample counts.

## Decision examples

- Clear request, uncertain investigation: budget null; investigate, not "How many minutes will you allow?"
- 20 minutes elapsed, including 15 waiting for a user choice: record the wait; do not train on 20 minutes of execution.
- User broadens delivery: update scope and explain the revised estimate; exclude the original same-scope sample.
- Statistics error: continue with raw estimate and show unavailable; do not interrupt the original task to repair learning unless asked.
