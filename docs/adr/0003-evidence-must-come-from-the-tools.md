# 0003: Evidence must come from the tools

## Context

Models cite trace ids and log lines that do not exist. In an approval request, a fabricated trace id costs the
reviewer minutes; in an autonomous action, it is a claim nobody checked. o11y-bench applies the same rule to answers.

## Decision

Every id a tool returns goes into the investigation's ledger with the services it is about. A hypothesis may cite only
ids in the ledger, and its evidence must touch the service the action changes. When a hypothesis cites an unseen id,
the model is asked once to cite again from the ledger; if the evidence still does not implicate the target, the
hypothesis is dropped.

## Consequences

No change or approval request rests on fabricated evidence. In this study the telemetry checks catch the same wrong
changes, so grounding saves reviewers' time rather than incidents; that is stated as a limit.
