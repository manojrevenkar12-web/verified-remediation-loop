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

## Results ({{split}} weeks)

{{weeks}} weeks of incidents on a 16-service shop running on a Grafana stack: {{incidents}} incidents ({{per_week}} a
week, {{night}} at night) across nine kinds, from bad deploys and failing dependencies to retry storms, memory leaks,
noisy alerts and third-party provider outages. Every design meets the same incidents, the same telemetry and the same
model mistakes. {{run_note}}

| Design | Median minutes to recovery | p90 | User-impact minutes | Harmful changes by the agent | Left in production for people to find | Pages | Night pages | Staff hours | Resolved by the agent alone |
|---|---|---|---|---|---|---|---|---|---|
{{table}}

User-impact minutes are full-outage-equivalent minutes: the share of requests failing, summed over every minute.
A harmful change is one that made the incident worse (scaling into a retry storm) or changed a healthy service.

![impact](docs/charts/impact.svg)
![mttr](docs/charts/mttr.svg)
![harm](docs/charts/harm.svg)

What the numbers say:

- **Half the impact, a fraction of the night pages.** {{i_l}} user-impact minutes against {{i_p}} for on-call people
  alone ({{i_cut}} less); median recovery {{m_l}} minutes against {{m_p}}. People were paged {{pg_l}} times instead of
  {{pg_p}}, {{np_l}} of them at night instead of {{np_p}} ({{np_cut}} fewer).
- **Acting on the first idea does harm.** The same model executing its first hypothesis made {{h_naive}} harmful
  changes; the platform made {{h_l}}. Checking that the target's own telemetry is sick before touching it (the
  classic mistake: rolling back the service that happened to deploy at the same time) cuts that to {{h_dry}} on its
  own; the dry run stopped {{blocked}} changes on the platform.
- **Verification is the safety net.** After every change the platform reads the telemetry again and undoes what did
  not help ({{undone}} undos). Without that step, {{hl_nv}} harmful changes stayed in production until people found
  them; with it, {{hl_l}}.
- **Autonomy is earned, not granted.** Every action starts needing a person's approval. In the first two weeks the
  agent resolved {{a_first}} of incidents alone, in the last four {{a_last}}; median recovery fell from {{m_first}} to
  {{m_second}} minutes between the halves. At the end these pools act alone: {{pairs}}. Approval for everything,
  forever, leaves median recovery at {{m_sa}} minutes and {{pg_sa}} pages.
- **Reliable every time, not once.** On a fixed bench of {{b_n_inc}} incidents run {{k}} times, the platform is right
  and harmless on every run (pass^{{k}}) for {{b_l}} of them. The unchecked agent gets {{b_n_at}} right at least once
  and {{b_n}} every time: the gap o11y-bench ranks by. The bench is the same fixed set in every run, so it is not
  held-out evidence.
- **No claim rests on evidence the tools never returned.** A cited trace or log id must be in what the tools gave back
  in this investigation. Without the check, {{ug}} changes and approval requests cited ids that did not exist;
  reviewers lose minutes chasing them.

### Pre-registered claims: {{held}} hold

{{claims}}

### What failed

{{findings}}

### Limits (measured, not hidden)

- **The first weeks were not as quiet as claimed.** The claim that the agent would resolve at most 20% of incidents
  alone in the first two weeks failed ({{a_first}}): noisy alerts need no autonomy and were counted. See
  `docs/adr/0004-the-first-weeks-were-not-as-quiet-as-claimed.md`.
- **Granting autonomy from day one is faster.** {{i_auto}} user-impact minutes and a median of {{m_auto}} minutes,
  but {{h_auto}} harmful changes against {{h_l}}. Earning autonomy trades speed in the first weeks for that; whether
  the trade is worth it is the customer's call, which is why it is a setting.
- **Scaling never earned autonomy.** The model reads retry storms as capacity problems, so scale actions keep failing
  verification ({{storm_harm}} harmful) and capacity incidents stay with people ({{cap_alone}} resolved alone).
- **Grounding saves reviewers' time, not incidents, here.** Without it user impact was {{i_ng}} minutes against
  {{i_l}}: the telemetry checks catch the same wrong changes. It keeps fabricated evidence out of approval requests.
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
{{kind_table}}

### pass^k on the bench

| Design | pass@1 | pass@{{k}} | pass^{{k}} |
|---|---|---|---|
{{bench_table}}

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

{{designs}}

## Run it

```bash
pip install -e ".[dev]"
pytest -q                        # stack, grounding, dry run, verification, autonomy, loop, service, MCP
vrl dev && vrl claims            # every design over the dev weeks ({{seconds}} s here)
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
