#!/usr/bin/env bash
# Task 2 final evaluation: M0, M1, M2 (with mitigation), M2 without mitigation; 2 runs each over the six
# sequence tasks, gpt-6-luna, no cache. The environment (incl. apply_change.py) is used unchanged.
# Logs -> task2_long_term/logs/<config>/, raw results -> task2_long_term/results/raw/, tables -> task2_long_term/results/
set -euo pipefail
cd "$(dirname "$0")/.."
RUNS=${RUNS:-2}
mkdir -p task2_long_term/results/raw
run() {  # label memory options
  .venv/bin/python -m mini_agent.runner sequence --memory "$2" --memory-options "$3" --runs "$RUNS" \
    --cache-mode off --extra-modules task2_long_term/memory.py \
    --run-dir "task2_long_term/logs/$1" --out "task2_long_term/results/raw/$1.json" \
    > "task2_long_term/results/raw/$1.log" 2>&1
}
run m0 none '{}' &
run m1 m1 '{}' &
run m2 m2 '{}' &
run m2_unprotected m2 '{"mitigation": false}' &
wait
.venv/bin/python task2_long_term/report.py task2_long_term/results/raw/*.json --out task2_long_term/results
