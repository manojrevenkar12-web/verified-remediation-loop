# 0002: Autonomy is earned per action, from the verified record

## Context

Teams accept read-only agents far more readily than agents that change production. A single switch ("let the agent
act") asks them to trust every action equally, on day one.

## Decision

Every action starts needing a person's approval. Each verified outcome, approved or autonomous, goes into a record
pooled per action and service tier. An action acts alone once the lower Wilson bound of its success rate clears 0.80
over at least 8 runs (12 for critical services). A harmful outcome on a service demotes that (action, service) pair.
Silencing an alert never acts alone.

## Consequences

Autonomy arrives where the agent is reliable (rollbacks of bad deploys, flags) and not where it is not (scaling, which
it confuses with retry storms). Acting alone from day one recovers faster but makes several times the harmful changes;
the bar is configuration, so a customer can choose.
