# AGENTS.md

How to work in this repository, for people and coding agents alike.

## Fast feedback

```bash
pip install -e ".[dev]"
ruff check src tests && pytest -q      # seconds
vrl dev && vrl claims                  # every design over the dev weeks (~5 s)
vrl readme && vrl export               # README, charts, dashboard data
docker compose up -d --build && scripts/replay.sh   # the loop behind Prometheus and Grafana
cd dashboard && npm ci && npm test && npm run build
```

## Invariants

1. **The platform never sees the truth.** `vrl.platform` must not import `vrl.world.incidents`, `vrl.world.effects` or
   `vrl.sim`. It reaches an incident only through the stack's telemetry and change controls (`vrl.world.stack`), as it
   would reach Prometheus, Loki, Tempo and a deploy API. Only the simulated model and people read the truth.
2. **The model proposes; code decides.** Grounding, the dry run, the autonomy tier, verification and undo are code.
   A model never decides whether its own change stands.
3. **No change without a verified way back.** Every action the platform takes is reversible, verified against the
   telemetry after a wait, and undone if the symptom did not recover or a neighbour got worse.
4. **Autonomy is earned and can be lost.** Every action starts at approval. Promotion needs the Wilson lower bound of
   verified success over enough runs; a harmful outcome demotes the (action, service) pair. `silence` never acts alone.
5. **Evidence is what the tools returned.** A hypothesis may cite only ids in this investigation's ledger, and the
   evidence must touch the service the action changes.
6. **Same luck for every design.** Every random draw is keyed (`vrl.lib.keyed`) on seed, incident, run and purpose,
   never on call order.
7. **Settings live in config.** The world, people and model in `configs/world.yml`; designs, gates, verification and
   autonomy in `configs/platform.yml`. No magic numbers in code.
8. **Generated files are generated.** `README.md`, `docs/charts/*` and `dashboard/public/data/results.json` come from
   `vrl readme` and `vrl export`. Edit `docs/README.template.md` instead.
9. **Held-out runs once.** `vrl lock` hashes the claims and the dev results; `vrl heldout` refuses if either changed
   and refuses to run twice. A failed claim is reported, never rewritten. Log the run in `docs/HELDOUT_LOG.md`.

## Conventions

- Python 3.11+, numpy and PyYAML in the core; FastAPI and prometheus-client only in `vrl.serve`.
- Tools never raise into the loop: they return `{"error": ...}` the model can read.
- Every model call records the prompt version (`PROMPT_VERSION` in `vrl/platform/llm.py`).
