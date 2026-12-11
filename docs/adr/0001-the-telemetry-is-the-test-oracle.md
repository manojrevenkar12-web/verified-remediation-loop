# 0001: The telemetry is the test oracle

## Context

An agent that acts in production needs a way to know whether its action was right. A model judging its own action
is not that. The observability stack already measures what matters: whether the symptom is gone and whether anything
else got worse.

## Decision

Before a change, the dry run reads the target's own telemetry: a rollback needs the target's error rate to be up; a
scale needs its CPU to be up. After a change, the platform waits and reads the symptom and the target's neighbours
again. If the symptom did not fall well below its peak, or a neighbour got worse, the change is undone and the next
hypothesis is tried, or a person takes over with everything gathered.

## Consequences

Wrong changes are caught within the verification window instead of when a person notices; in the study, without this
step, harmful changes stayed in production until people found them. A wrong change is still live for those minutes,
and a restart that helps can come back later, which is why restarts get a watch window.
