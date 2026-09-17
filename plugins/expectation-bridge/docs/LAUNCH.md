# First public launch

## Positioning

**Agree on what done means before your coding agent starts.**

Start with people who already use coding agents and have experienced an unexpected expansion of work or an incomplete handoff. A visible task agreement with revisions and completion evidence is the first hypothesis to test.

There is substantial overlap with existing work:

- [AgentPulse](https://github.com/jstuart0/agentpulse) already covers agent activity, progress and history.
- [Agent Trail](https://github.com/camtrik/agent-trail) covers local execution traces and usage observability.
- [Prompt Improver's scope discussion](https://github.com/severity1/claude-code-prompt-improver/issues/26) addresses clarification and scope-related intervention tradeoffs.

These sources motivate a focused product; they do not establish a unique feature or validated demand. Do not advertise “first,” guaranteed accuracy, automatic scope prevention or measured savings without evidence.

## A 60-second demonstration

1. **0–10s:** show an unclear request and the two possible deliverables.
2. **10–25s:** choose the intended result; point out scope and completion depth.
3. **25–40s:** progress through an actual milestone; revise the estimate with a reason.
4. **40–50s:** show the completion evidence and exported receipt.
5. **50–60s:** switch off; explain how to try the offline demo and install.

Label scripted demo footage. If showing a real task, use a task you own and remove private content from the receipt and recording.

## Draft announcement

> I built Expectation Bridge after repeatedly disagreeing with my coding agent about what “done” meant. It is a small opt-in Codex plugin that makes scope, milestones and changing time estimates visible, using the agent's existing plan. There is an offline demo, English/Chinese UI, and no extra model service. It is early: I'd especially like examples where a clarification helped—or just got in your way.

Public links: [repository](https://github.com/liulinlin718-netizen/expectation-bridge), [live demo](https://liulinlin718-netizen.github.io/expectation-bridge/) and [v0.3.0 release](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.0). These links were recorded after publication; this documentation update does not replace the initial release assets.

Share in a small number of relevant communities whose rules permit project introductions. Respond to usage reports; avoid unsolicited messages, repetitive posts or star-exchange schemes.

## First-user experiment

Ask volunteers to try a task they already intended to do. With their consent, collect a short summary rather than raw transcripts:

1. What result did you expect, and was that the result delivered?
2. Did the clarification change an important decision? Was it unnecessary?
3. When scope or timing changed, did you understand why and know what to do next?

Record unsuccessful installs and disabled-plugin experiences too. Useful initial measures: install completion, first meaningful agreement, unnecessary-question rate, mismatches noticed before handoff, and return use. Stars are an adoption signal; they do not establish correctness or durable value.

## Release checklist

- Review the clean source ZIP, MIT license and public documentation.
- Verify both demo languages, manual on/off and exported receipts.
- Run local checks; record skipped integrations honestly.
- Verify native marketplace installation in a separate test configuration.
- Confirm the repository owner and account access before publishing.
- On GitHub, enable private vulnerability reporting if available and attach plugin ZIP, source ZIP, checksums and standalone demo to the release.
- Verify the public repository, demo and release links; record publication evidence in [release checks](RELEASE_CHECKS.md).
