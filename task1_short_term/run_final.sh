#!/usr/bin/env bash
# Task 1 final evaluation: 4 policies x 7 explore questions x 3 runs, gpt-6-luna, 8000-token window, no cache.
# Logs -> task1_short_term/logs/<policy>/, raw results -> task1_short_term/results/raw/, tables -> task1_short_term/results/
set -euo pipefail
cd "$(dirname "$0")/.."
RUNS=${RUNS:-3}
for policy in full_replay sliding_window observation_shaping compaction; do
  .venv/bin/python -m mini_agent.runner explore --policy "$policy" --runs "$RUNS" --cache-mode off \
    --extra-modules task1_short_term/policies.py \
    --run-dir "task1_short_term/logs/$policy" --out "task1_short_term/results/raw/$policy.json" \
    > "task1_short_term/results/raw/$policy.log" 2>&1 &
done
wait
.venv/bin/python task1_short_term/report.py task1_short_term/results/raw/*.json --out task1_short_term/results
