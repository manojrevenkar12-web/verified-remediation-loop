# SKILLS.md

Repeatable tasks, step by step.

## Add a remediation action

1. Add it to `configs/platform.yml` → `actions` with what the dry run must check (`needs`) and to `ACTIONS` in
   `vrl/platform/hypothesis.py`.
2. Teach the dry run its telemetry precondition in `vrl/platform/actions.py` (`SIGNAL`): which metric must show the
   problem this action treats. An action with no precondition is not ready.
3. Make sure it is reversible and that verification can see whether it worked (`vrl/platform/verify.py`).
4. It starts at approval like everything else. Decide whether it may ever act alone (`never_auto`).
5. Add a test that a wrong use of it is blocked or undone (tests/test_platform.py). Rerun `vrl dev && vrl claims`.

## Change the investigating model or its prompt

1. Bump `PROMPT_VERSION` in `vrl/platform/llm.py`.
2. Run the bench with the new model and compare pass^k, not pass@k: an agent that is right once in four is not
   ready to act alone.
3. Autonomy is earned per action, not per model: after a model change, consider resetting the record (`Autonomy`)
   so the new model earns it again.

## Review a change waiting for approval

1. `GET /v1/approvals`: the proposal, the evidence ids (all returned by the tools), the dry-run result.
2. Open the cited traces and log lines in Grafana. If the evidence does not support the cause, reject; the rejection
   counts against that action's record.
3. Approved changes are still verified and undone if they do not help.

## Run the held-out weeks (once)

1. `vrl claims` must show every claim holding on dev. `vrl lock`.
2. Commit the lock. `vrl heldout`. Commit the results whatever they say, add a line to `docs/HELDOUT_LOG.md`.
3. `vrl readme && vrl export`, rebuild the dashboard, `python scripts/screens.py`, commit.
