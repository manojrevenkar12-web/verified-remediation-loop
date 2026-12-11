# verified-remediation-loop

**Remediation agents for an observability stack that act on a user's behalf only when it is safe: every change is
dry-run against the target's own telemetry, verified against the telemetry afterwards and undone if the SLO does not
recover, and each kind of action earns the right to run without a person from its verified record.**

Agents that investigate incidents are here (Grafana Assistant Investigations, Watchers). The next step, agents that
roll back, scale, turn off a flag or shed load by themselves, is where teams hesitate: in Grafana's own survey 85% are
comfortable with read-only investigation and 52% with autonomous remediation. This project is a design for that step,
and a measurement of which parts of it matter. The telemetry is the test oracle: before a change (is the target really
sick?), after it (did the symptom recover, did a neighbour get worse?), and over weeks (has this action earned
autonomy?).

![dashboard](docs/screens/overview.png)

## Results (held-out weeks)

12 weeks of incidents on a 16-service shop running on a Grafana stack: 360 incidents (30 a
week, 35% at night) across nine kinds, from bad deploys and failing dependencies to retry storms, memory leaks,
noisy alerts and third-party provider outages. Every design meets the same incidents, the same telemetry and the same
model mistakes. The held-out weeks were run once, after the claims and the dev results were locked.

| Design | Median minutes to recovery | p90 | User-impact minutes | Harmful changes by the agent | Left in production for people to find | Pages | Night pages | Staff hours | Resolved by the agent alone |
|---|---|---|---|---|---|---|---|---|---|
| On-call people only | 46 | 70 | 1,801 | 0 | 0 | 360 | 119 | 189 | 0% |
| Agent investigates, people act | 28 | 61 | 1,475 | 0 | 0 | 360 | 119 | 58 | 0% |
| Agent acts on its first idea | 8 | 67 | 1,022 | 68 | 68 | 112 | 36 | 39 | 69% |
| Agent acts after a dry run | 7 | 67 | 945 | 28 | 28 | 100 | 32 | 36 | 72% |
| Platform without grounding | 16 | 61 | 967 | 11 | 0 | 204 | 66 | 45 | 43% |
| Platform without verification | 16 | 69 | 1,064 | 11 | 11 | 209 | 68 | 53 | 42% |
| Platform, approval for everything | 25 | 61 | 1,130 | 11 | 0 | 307 | 105 | 54 | 15% |
| Platform, autonomy from day one | 7 | 50 | 671 | 28 | 0 | 56 | 16 | 16 | 84% |
| **Platform (all of it)** | 16 | 60 | 950 | 11 | 0 | 204 | 66 | 42 | 43% |

User-impact minutes are full-outage-equivalent minutes: the share of requests failing, summed over every minute.
A harmful change is one that made the incident worse (scaling into a retry storm) or changed a healthy service.

![impact](docs/charts/impact.svg)
![mttr](docs/charts/mttr.svg)
![harm](docs/charts/harm.svg)

What the numbers say:

- **Half the impact, a fraction of the night pages.** 950 user-impact minutes against 1,801 for on-call people
  alone (47% less); median recovery 16 minutes against 46. People were paged 204 times instead of
  360, 66 of them at night instead of 119 (45% fewer).
- **Acting on the first idea does harm.** The same model executing its first hypothesis made 68 harmful
  changes; the platform made 11. Checking that the target's own telemetry is sick before touching it (the
  classic mistake: rolling back the service that happened to deploy at the same time) cuts that to 28 on its
  own; the dry run stopped 40 changes on the platform.
- **Verification is the safety net.** After every change the platform reads the telemetry again and undoes what did
  not help (20 undos). Without that step, 11 harmful changes stayed in production until people found
  them; with it, 0.
- **Autonomy is earned, not granted.** Every action starts needing a person's approval. In the first two weeks the
  agent resolved 25% of incidents alone, in the last four 56%; median recovery fell from 22 to
  12 minutes between the halves. At the end these pools act alone: `flag_off:critical`, `flag_off:standard`, `revert_config:standard`, `rollback:critical`, `rollback:standard`. Approval for everything,
  forever, leaves median recovery at 25 minutes and 307 pages.
- **Reliable every time, not once.** On a fixed bench of 60 incidents run 4 times, the platform is right
  and harmless on every run (pass^4) for 73% of them. The unchecked agent gets 100% right at least once
  and 30% every time: the gap o11y-bench ranks by. The bench is the same fixed set in every run, so it is not
  held-out evidence.
- **No claim rests on evidence the tools never returned.** A cited trace or log id must be in what the tools gave back
  in this investigation. Without the check, 22 changes and approval requests cited ids that did not exist;
  reviewers lose minutes chasing them.

### Pre-registered claims: 12 of 13 hold

- ✅ **less_user_impact_than_people_alone**: The platform cuts user-impact minutes by at least 40% and median time to recovery by at least half, against on-call people alone.
- ✅ **fewer_people_woken_at_night**: At least 35% fewer night pages than on-call people alone.
- ✅ **acting_without_checks_does_harm**: An agent that acts on its first idea makes at least 4 times the harmful changes of the platform.
- ✅ **the_telemetry_precondition_stops_wrong_changes**: Checking that the target's own telemetry is sick before touching it removes at least 30% of the harmful changes of acting unchecked.
- ✅ **verification_undoes_what_did_not_help**: Without reading the telemetry after acting, at least 5 harmful changes stay in production until people find them; with it, at most 1.
- ❌ **autonomy_is_earned_not_granted**: The agent resolves at most 20% of incidents alone in the first two weeks and at least half in the last four, and median recovery in the second half is at most 60% of the first.
- ✅ **approval_for_everything_is_slow**: Requiring a person's approval for every change forever leaves median recovery at least 1.3 times the platform's and pages people at least 1.3 times as often.
- ✅ **reliable_every_time_not_just_once**: On the 60-incident bench the platform is right and harmless on all 4 runs (pass^4) for at least 65% of incidents; the unchecked agent for at most 40%, though it gets every incident right at least once.
- ✅ **no_action_rests_on_evidence_the_tools_never_returned**: No change or approval request of the platform cites an id the tools did not return; without the grounding check at least 10 do.
- ✅ **limit_acting_alone_from_day_one_is_faster_but_does_more_harm**: Limit: granting autonomy from day one recovers faster than earning it, but makes at least twice the harmful changes.
- ✅ **limit_scaling_never_earns_autonomy**: Limit: the agent reads retry storms as capacity problems, so scaling never earns autonomy: at most 10% of capacity incidents are resolved alone.
- ✅ **limit_grounding_saves_reviewers_time_not_incidents**: Limit: in this world the grounding check changes user impact by less than 5%; the telemetry checks catch the same wrong changes.
- ✅ **limit_provider_outages_still_need_people**: Limit: every third-party provider outage still pages a person.

### What failed

- ❌ **autonomy_is_earned_not_granted**: `derived.alone_first_weeks` was 0.25 against <= 0.2

### Limits (measured, not hidden)

- **The first weeks were not as quiet as claimed.** The claim that the agent would resolve at most 20% of incidents
  alone in the first two weeks failed (25%): noisy alerts need no autonomy and were counted. See
  `docs/adr/0004-the-first-weeks-were-not-as-quiet-as-claimed.md`.
- **Granting autonomy from day one is faster.** 671 user-impact minutes and a median of 7 minutes,
  but 28 harmful changes against 11. Earning autonomy trades speed in the first weeks for that; whether
  the trade is worth it is the customer's call, which is why it is a setting.
- **Scaling never earned autonomy.** The model reads retry storms as capacity problems, so scale actions keep failing
  verification (6 harmful) and capacity incidents stay with people (0% resolved alone).
- **Grounding saves reviewers' time, not incidents, here.** Without it user impact was 967 minutes against
  950: the telemetry checks catch the same wrong changes. It keeps fabricated evidence out of approval requests.
- **Provider outages still need people.** Nothing inside the system fixes a third-party outage; the right move is
  to escalate fast, and the platform does.
- **Verification takes minutes.** A harmful change is live for the verification window (4 minutes) before it is
  undone; a restart that helps can come back later, which is why restarts are watched for an hour.
- **What is simulated:** the services, their telemetry, the incidents, the people and the model's mistakes
  (`configs/world.yml`). The loop (tools, grounding, dry run, autonomy, verification, undo), the service, the MCP
  server and the Grafana stack are real code; the Claude investigator calls the Messages API with tool use, but this
  study did not.

### By kind of incident (platform)

| Kind | Incidents | Median recovery, platform | Median recovery, people | Resolved by the agent alone | Harmful changes |
|---|---|---|---|---|---|
| Bad config push | 26 | 18 | 33 | 15% | 0 |
| Bad deploy | 68 | 7 | 37 | 75% | 0 |
| Capacity | 32 | 18 | 34 | 0% | 0 |
| Failing dependency | 54 | 10 | 60 | 50% | 0 |
| Feature flag | 34 | 15 | 37 | 26% | 1 |
| Memory leak | 29 | 52 | 61 | 41% | 0 |
| Noisy alert | 56 | 0 | 0 | 95% | 0 |
| Provider outage | 36 | 60 | 60 | 0% | 4 |
| Retry storm | 25 | 29 | 62 | 0% | 6 |

### pass^k on the bench

| Design | pass@1 | pass@4 | pass^4 |
|---|---|---|---|
| Agent acts on its first idea | 68% | 100% | **30%** |
| Agent acts after a dry run | 75% | 100% | **48%** |
| Platform without verification | 75% | 100% | **48%** |
| Platform without grounding | 90% | 100% | **73%** |
| Platform (all of it) | 90% | 100% | **73%** |

## How it works

```
alert ─► investigate (read tools: changes, PromQL, LogQL, TraceQL, SLO) ─► hypotheses with cited ids
            │
            ├─ grounding: every cited id came back from a tool, and the evidence touches the target
            ├─ dry run: the action can run (deploy to roll back, flag that is on, rate limiter) and the target's
            │           own telemetry shows the problem the action treats
            ├─ autonomy: acts alone only if this action has earned it (verified record per action and service tier,
            │           Wilson lower bound); otherwise a person approves, with the evidence attached
            ├─ act ─► wait ─► verify: symptom recovered? neighbour worse? ── no ─► undo, next hypothesis
            └─ restarts are watched for an hour; if the symptom returns, roll back the last deploy
nothing left ─► hand over to on-call with everything gathered
```

![cases](docs/screens/cases.png)

- `src/vrl/platform`: tools and the evidence ledger, grounding, dry run, verification, earned autonomy, the loop, the
  Claude investigator (tool use, prompt caching). It never imports the world's truth (CI checks).
- `src/vrl/serve/app.py`: FastAPI service with an approval queue and Prometheus metrics.
- `src/vrl/serve/mcp.py`: an MCP server (stdio) so another agent can ask for a checked plan without being allowed to act.
- `deploy/`: Prometheus and Grafana, with the dashboard provisioned; `docker compose up` and `scripts/replay.sh`.

## The designs

- **On-call people only**: the page goes to a person, who investigates and acts (86% right first time).
- **Agent investigates, people act**: the agent investigates and posts its finding; a person reads it and acts. Assistant Investigations today.
- **Agent acts on its first idea**: the agent executes its first hypothesis with no checks.
- **Agent acts after a dry run**: the same, but the action's preconditions and the target's own telemetry are checked first.
- **Platform without grounding**: the platform with this one part changed.
- **Platform without verification**: the platform with this one part changed.
- **Platform, approval for everything**: the platform with this one part changed.
- **Platform, autonomy from day one**: the platform with this one part changed.
- **Platform (all of it)**: grounded evidence, dry run with a telemetry precondition, approval until each action has earned autonomy, verification against the telemetry after every change with undo, a watch window after restarts.

## Run it

```bash
pip install -e ".[dev]"
pytest -q                        # stack, grounding, dry run, verification, autonomy, loop, service, MCP
vrl dev && vrl claims            # every design over the dev weeks (4.3 s here)
vrl readme && vrl export         # regenerate this README, the charts and the dashboard data
docker compose up -d --build     # the loop, Prometheus and Grafana on :3000 with the dashboard provisioned
scripts/replay.sh                # replay incidents and approve what waits for a person
cd dashboard && npm ci && npm run dev
```

```bash
curl -s localhost:8080/v1/incidents -H 'content-type: application/json' -d '{"demo": {"week": 6, "index": 4}}'
curl -s localhost:8080/v1/approvals                                   # changes waiting for a person, with evidence
curl -s localhost:8080/v1/approvals/<id> -d '{"approve": true, "actor": "me"}' -H 'content-type: application/json'
curl -s localhost:8080/v1/autonomy                                    # what has earned the right to act alone
```

With `ANTHROPIC_API_KEY` set, `{"backend": "anthropic"}` investigates with Claude through the same loop.

## Study discipline

Claims live in `configs/claims.yml` and were locked (`results/heldout.lock`) before the held-out weeks were run once
(`docs/HELDOUT_LOG.md`). A failed claim is reported, not rewritten. CI reruns the dev weeks and checks that the numbers
and verdicts reproduce and that this README is generated, not edited.
