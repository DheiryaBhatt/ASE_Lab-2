# Task 3 – Recommendation

## Configuration for production

**[TODO: configuration]** – it costs **[TODO]** per successful task, **[TODO]** less than the
baseline, at a success rate of **[TODO]** (baseline: **[TODO]**).

## Evidence

All numbers are from our own runs on the bench suite, priced with `pricing.json`, `--cache-mode off`.

| Configuration | Model | Runs | Success rate | Cost per successful task | Latency per task |
|---|---|---|---|---|---|
| Baseline (provided ReAct loop) | gpt-6-luna | [TODO] | [TODO] | [TODO] | [TODO] |
| Lever 1: [TODO] | [TODO] | [TODO] | [TODO] | [TODO] | [TODO] |
| Lever 2: [TODO] | [TODO] | [TODO] | [TODO] | [TODO] | [TODO] |
| Single attempt (attempt 1 of the retry runs) | gpt-4o-mini | 4 × 10 tasks | 55% | $0.010 | 46 s |
| 3 retries, same context | gpt-4o-mini | 2 × 10 tasks | 60% | $0.023 | 79 s |
| 3 attempts, fresh context | gpt-4o-mini | 2 × 10 tasks | 60% | $0.019 | 87 s |

## Why

[TODO: two or three sentences on why the chosen configuration wins: which component of the bill it
reduces, and what it costs in success rate.]

**Retries are not a lever we would use.** With gpt-4o-mini, three attempts raised the success rate only
from 55% to 60%, but almost doubled the cost per successful task. Most tasks were either always or never
solved, so a second attempt of the same model rarely changes the outcome. If a task is retried at all,
it should start with a fresh context: same success, 18% cheaper than retrying in the same conversation.
Retries also depend on knowing that an attempt failed: in our runs, two thirds of the failed attempts
ended with the agent calling `submit`, and on the issue-only tasks the project's own tests pass even
when the bug is still there. For the retry measurement we used the hidden bench check as the failure
signal; a production agent does not have it.

## Limits of our measurement

- **Few runs:** [TODO: runs per configuration]; the retry measurement used 2 runs × 10 tasks per style.
  Differences of one or two tasks are within the noise between runs, and we do not claim them.
- **Small benchmark:** 10 bench tasks, all from the same project. Most are either always or never solved
  by gpt-4o-mini, so success rates move in steps of whole tasks.
- **Estimated terms:** [TODO: which of the four cost terms are estimated from `pricing.json` and which
  attempts a person reviews].
- **One budget:** all runs used the runner defaults (30 steps per attempt, 400k prompt tokens per task).
