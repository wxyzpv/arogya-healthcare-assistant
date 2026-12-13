# Coding-agent handoff

Read [README.md](README.md), [AGENTS.md](AGENTS.md), and [DECISIONS.md](DECISIONS.md) first. This is a working Gradio app that answers questions about synthetic health checkups with two designs, a citation guardrail, and a trace.

## Ask before building

Ask the project owner these questions and wait for unresolved answers:

1. **Which problem should we work on?** Offer the known limits in the README, or a problem the owner names.
2. **Which stage comes first?** Start with Stage 1 to find the cause in a trace. Use Stage 2 when the cause is known.

Also ask before running the gold set, raising `BUDGET_USD`, or sending a new kind of data to Langfuse. Record the answers in [DECISIONS.md](DECISIONS.md).

## Stage 1 — observe and diagnose

Read [the Stage 1 skill](skills/stage-1-observability/SKILL.md) and reproduce [the lowest GKI problem](docs/STAGE-1-START.md). Name the span that shows the cause before suggesting a fix.

## Stage 2 — improve reliability

Read [the Stage 2 skill](skills/stage-2-reliability/SKILL.md). Agree on one change and how to check it. Add a practice question and an offline test that show the problem first.

Run the practice set under a new label and compare it with the last run. Keep both designs available. Use [VERIFICATION.md](docs/VERIFICATION.md) to check for regressions. Report the result even if it is worse, and log the attempt in the README.
