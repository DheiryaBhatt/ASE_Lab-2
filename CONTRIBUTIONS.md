# Contributions

Replace the placeholders with the actual group members and summarize each person's work in a short bullet list. Keep this file in sync with the member details in `README.md`.

## Tobias Tappe (7288061)
- Task 1: Implemented the context policies P1 sliding window, P2 observation shaping and P3 compaction with a file-based scratchpad; wrote the report script (results table, pass@1/pass@3, context budget breakdown); ran the final evaluation (4 policies × 7 questions × 3 runs) and the compaction-loss analysis.
- Task 2: Implemented M1 (rule-based memory file) and M2 (model-mediated store with ADD/UPDATE/DELETE/NOOP) with the write policy, and the confirmation-gate mitigation against the poisoned document; wrote the report script (learning curve, memory share, change and poison metrics); ran the final evaluation (4 configurations × 6 tasks × 2 runs) and reviewed all memory entries by hand.

## Dheirya Bhatt (4107917)
- Task 3: Implemented cost_report.py, step by step for Pricing lookup, per-call and per-trajectory cost, the four cost terms, cached-prefix pricing, and the .json report. Implemented the Cascade Lever in levers.py for gpt-40-mini first and the escalate to luna on a failure signal. Ran the baselines (luna, gpt-4o-mini), the cascade, the routing lever and the retry measurements.

## Luca Alexander Bunse (7279083)
- Task 4: Implemented ReAct, plan-and-execute and act-only; Ran 90 benchmark attempts and compared success rates, steps, and costs; Prepared the Task 4 report, results tables, and logs.

## Simon Felix Wenzel (7290224)
- Task 2 (together with Tobias): Implemented M1 (rule-based memory file) and M2 (model-mediated store with ADD/UPDATE/DELETE/NOOP) with the write policy, and the confirmation-gate mitigation against the poisoned document; wrote the report script (learning curve, memory share, change and poison metrics); ran the final evaluation (4 configurations × 6 tasks × 2 runs) and reviewed all memory entries by hand.
- Video for Task 2

## Kaushal Chovatiya (4086885)
- Task 3: Implemented the retry measurement in retries.py (3 retries in the same context vs. 3 attempts with a fresh context) and retry_report.py for its success rate and cost. Implemented the Routing lever in levers.py: before the run, tasks with a failing test go to gpt-4o-mini and all other tasks (issue-only and misleading) go to luna. Wrote trajectory_breakdown.py for the step-by-step cost of one long trajectory, and wrote recommendation.md.
