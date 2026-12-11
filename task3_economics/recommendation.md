# Task 3 – Recommendation

## Configuration for production

**The provided ReAct loop with gpt-6-luna alone.** Compared with our baseline, ReAct with gpt-4o-mini, it
saves **91% of the machine cost per solved task** and raises the success rate **from 35% to 100%**.
Both levers help over the baseline, but neither beats luna alone: routing comes within one task of it,
and the cascade costs five times as much per solved task.

## Evidence

Bench suite, 10 tasks × 2 runs per configuration, `--cache-mode off`. Cost = model calls + compute
per solved task, priced with `pricing.json`, failed attempts included (`results/cost_report.json`,
`results/retry_report.json`).

| Configuration | Solved | Cost per solved task | Time per task |
|---|---|---|---|
| **Baseline:** ReAct, gpt-4o-mini | 7/20 | $0.0276 | 48 s |
| **Lever 1 – cascade:** gpt-4o-mini, escalate to luna on no submit or failing project checks | 17/20 | $0.0126 | 52 s |
| **Lever 2 – routing:** gpt-4o-mini for failing-test tasks, luna for the rest | 19/20 | $0.0032 | 21 s |
| ReAct, gpt-6-luna alone | 20/20 | $0.0024 | 23 s |
| Retry, 3 attempts, same context, gpt-4o-mini | 12/20 | $0.0242 | 49 s |
| Retry, 3 attempts, fresh context, gpt-4o-mini | 13/20 | $0.0215 | 55 s |

## Why

- **Cheaper per token is not cheaper per task.** gpt-4o-mini needs more than twice the steps of luna,
  and its cached tokens get a smaller discount. So every task it runs costs more, and it fails most.
- **Where the money goes:** in our longest trajectory (a cascade task: 30 gpt-4o-mini steps, then luna
  solved it in 12), replayed history was two thirds of the cost. The failed first tier was 92% of it.
- **The cascade misses failures it cannot see.** All 5 escalations were solved by luna, but 3 failures
  were never escalated. All 3 were issue-only tasks: the weak model submitted, and the project's tests
  passed even with the bug still in place.
- **Retries:** the third attempt in the same context cost 2.6× a first attempt and solved nothing,
  because it replays both failures. In a fresh context, it cost about the same as a first attempt and
  solved 2 tasks. If we retry, we start fresh. The failure signal was the hidden bench check, used only
  for measuring; the agent never sees it.

## The four cost terms, and who reviews

- **Call costs net of caching:** measured from the gateway's usage data in our logs. This matches the
  gateway's own cost exactly for gpt-4o-mini, and to within about 1% for luna.
- **Infrastructure:** estimated, from the measured wall-clock time × compute price from `pricing.json`.
  For luna this was over a third of the machine cost.
- **Retry-amplified:** derived from measured values: cost per solved task minus cost per completed task.
- **Human review and rework:** estimated with the rates in `pricing.json`. By default every task run is
  reviewed once (`--reviewed all`); `results/cost_report_reviewed_successful.json` reviews only accepted
  outputs. Each failed task counts as rework. These terms are far larger than the machine cost, so the
  success rate matters most.

## Limits of our measurement

- 2 runs × 10 tasks from one project: a difference of one or two tasks is noise (routing vs. luna,
  fresh vs. same-context retries).
- The routing rule was chosen by us and tested on the same tasks.
- The cascade ran with an 800k prompt-token budget, because its two tiers share one budget; the retry
  runs used the default 400k. Only one cascade task went over 400k. No baseline or routing task came
  close to 400k, so the budget made no difference there.
- The split by component is an estimate (the gateway reports only total prompt tokens). Compute and
  human costs use shared prices, not real bills. These are our least trustworthy numbers.
