#!/usr/bin/env bash
# Replay demo incidents through the loop and approve what waits for a person, so the Grafana dashboard has data.
set -euo pipefail
API=${API:-http://localhost:8080}
N=${N:-30}
for i in $(seq 0 $((N - 1))); do
  curl -sf "$API/v1/incidents" -H 'content-type: application/json' -d "{\"demo\": {\"week\": $((6 + i / 30)), \"index\": $((i % 30))}}" > /dev/null
  for a in $(curl -sf "$API/v1/approvals" | jq -r '.[].id'); do
    curl -sf "$API/v1/approvals/$a" -H 'content-type: application/json' -d '{"approve": true, "actor": "replay"}' > /dev/null
  done
done
curl -sf "$API/v1/autonomy" | jq -c '.pools[] | {action, tier, runs, verified}'
