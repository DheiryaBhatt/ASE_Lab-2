# Task 1 · Short-term memory: context policies

We ran each policy three times on each of the seven `explore` questions with `openai.gpt-6-luna`: 21 trajectories per policy. All runs used the 8,000-token context window of the explore suite, a 30-call budget and `--cache-mode off`. The provided loop and tools are unchanged; the policies plug into the `ContextPolicy.prepare` seam (`policies.py`). How to reproduce every number is in the root `README.md`.

## The four policies

| Policy | What the model sees |
|---|---|
| P0 `full_replay` (provided) | The whole transcript, every step. |
| P1 `sliding_window` | System prompt, memory, task and the last 3 steps. A short policy note says that older steps were dropped and that the notes file keeps findings. A step is never cut between a tool call and its results. |
| P2 `observation_shaping` | Every step, but tool results are shaped: results of the last 2 steps keep up to 3,000 characters, older ones 1,000. Results are sent as compact text instead of raw JSON: file lists grouped by directory, search hits grouped by file, commands as exit code plus the end of the output. An earlier read of the same file range is replaced by a pointer to the newer read. Only the copy sent to the model is shaped; the stored history stays complete. |
| P3 `compaction` | Above 6,000 tokens (whole request including tool schemas), the model summarises the transcript into STATE, FACTS, NEXT STEPS and LEARNINGS. If STATE, NEXT STEPS or LEARNINGS is missing, a deterministic fallback summary is used instead. The summary replaces the old steps and is also appended to the notes file, the scratchpad, which survives every compaction. The agent is told to read it after a compaction. |

Each compaction is logged in `llm.jsonl` as `"type": "compaction"` with the summary and the dropped messages.

## Results

Tokens are means per trajectory. "Peak ctx" is the largest single request.

| Policy | pass@1 | pass@3 | Prompt tokens | Completion tokens | Peak ctx | Steps | Seconds | Stop reasons (of 21) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| P0 full replay | 0.714 | 0.714 | 12,224 | 482 | 5,756 | 4.7 | 13.1 | 15 submitted, 6 context_limit |
| P1 sliding window | 0.762 | 0.857 | 16,864 | 555 | 4,773 | 5.7 | 19.1 | 21 submitted |
| P2 observation shaping | 0.667 | 0.857 | 35,934 | 1,082 | 4,324 | 10.4 | 29.3 | 18 submitted, 2 context_limit, 1 max_steps |
| P3 compaction | 0.762 | 0.857 | 38,876 | 2,693 | 4,584 | 12.1 | 44.1 | 16 submitted, 5 max_steps |

Successes per question (of 3 runs):

| Question | P0 | P1 | P2 | P3 |
|---|---:|---:|---:|---:|
| closed_todos | 3 | 3 | 2 | 3 |
| dead_config | 3 | 2 | 2 | 3 |
| deprecated_api | 3 | 3 | 3 | 3 |
| legacy_untested | 3 | 3 | 3 | 3 |
| name_mismatch | 3 | 3 | 2 | 3 |
| unused_stages | 0 | 0 | 0 | 0 |
| wrong_docstrings | 0 | 2 | 2 | 1 |

The pass@1 differences are one or two solved questions out of 21, which three runs cannot separate from noise. The robust difference is `wrong_docstrings`: P0 never solves it because it always runs into the window; P1 to P3 do. No policy solves `unused_stages`.

## Context budget breakdown

Tokens per category at the start and at the end of one long trajectory per policy (`results/budget_start_end.csv`; every call in `results/budget_timeline.csv`). For P0 and P2 the last call is the one the window refused.

| Policy, trajectory | Call | System | Tool schemas | Task | Notes / summary | Observations | History | Total |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P0, unused_stages run 3 | step 1 | 133 | 867 | 63 | 0 | 0 | 0 | 1,063 |
| P0, unused_stages run 3 | step 7 (refused) | 133 | 867 | 63 | 0 | 7,430 | 312 | 8,805 |
| P1, unused_stages run 1 | step 14 | 133 | 867 | 63 | 58 | 2,409 | 88 | 3,618 |
| P2, unused_stages run 1 | step 23 (refused) | 133 | 867 | 63 | 0 | 6,271 | 773 | 8,107 |
| P3, unused_stages run 1 | step 30 | 133 | 867 | 63 | 740 | 0 | 0 | 1,803 |

- Every request starts at about 1,060 tokens. The tool schemas (867) are the largest fixed item: more than system prompt and task together, about 11% of the window.
- What grows is tool output. In the refused P0 call, observations are 84% of the request; the assistant's own history is 312 tokens.
- P2 shrinks the observations but keeps every step, so a long trajectory still reaches the window, only later (step 23 instead of step 7).
- P3 stays flat: after each compaction the context restarts at about 1,400 tokens.

## Analysis

**One compaction event.** `logs/compaction/explore_compaction_none_react_20261210_160324_run1/explore_dead_config/llm.jsonl`, before step 4: 6,022 → 1,439 tokens, 8 messages dropped, all summary fields present. Three facts that were in the transcript and are gone afterwards:

1. Where each config key is read. The search hits showed file and line, for example `src/lumen/core/pipeline.py:16` reading `pipeline.default_stages`. The summary keeps which keys are read, not where.
2. The repository file list from `list_files .` (including `run_checks.sh`, `docs/release_runbook.md`, `tools/lint.py`).
3. The comment at the top of `project.toml` and the exact name of the nonexistent fallback key used in the tests. The summary only says "a nonexistent fallback key".

The agent did not need them. After the compaction it made three calls (`notes_read`, one targeted search for the five candidate keys, `submit`), re-read none of the dropped files, and the answer was correct. We found this by comparing the logged `dropped` messages with the `summary`, then checking the following calls for re-reads of dropped files and checking the answer.

Where compaction does hurt: `wrong_docstrings` and `unused_stages` compare 50 to 65 files and trigger four to seven compactions per run. Five of the nine runs with compactions end at the step limit. Re-reads stay rare (zero to two per run), so the agent loses progress rather than specific facts. That is why P3 is the most expensive policy.

**When does P2 beat P3?** On cost and time, not on quality. P2 pays for no summary calls: 35.9k vs. 38.9k prompt tokens, 1,082 vs. 2,693 completion tokens, 29 s vs. 44 s, and it has the smallest peak context. Questions with a few large tool outputs (`closed_todos`, `name_mismatch`) only need shaping. P2 loses on long trajectories because it keeps every step: both of its context-limit stops are on `unused_stages`, while P3 never hits the window.

**Is there a question where P1 wins?** `wrong_docstrings`: P1 2/3 ties P2 and beats P3 (1/3) and P0 (0/3), with far fewer tokens than P2. Each file is checked once and is not needed again, which is exactly what a sliding window drops. Overall P1 matches P3's pass@1 with 43% of P3's prompt tokens, a fifth of its completion tokens and no aborted run.

**Is better curation cheaper and better?** Better, yes: P0 fails at the window in 6 of 21 runs, P1 never. Cheaper, no: every curated policy uses more prompt tokens per trajectory than P0 (P1 +38%, P2 +194%, P3 +218%), because P0 stops early and failed runs are short. The fair comparison is per solved question: P0 17.1k, P1 22.1k (+29%), P2 53.9k, P3 51.0k prompt tokens. Our data agree with the claim only for curation that just drops old steps (P1). Curation that summarises (P3) buys robustness on long trajectories at a real cost, so there is a trade-off.

**What we would ship.** P1 as the default for exploration, with findings written to the notes file. P3 when a task has to carry a long intermediate state that does not fit into the last few steps.

## Limits

Three runs per policy and question; only one question separates the policies. The budget split by category is computed from the logged per-message token counts. The policy parameters (k = 3, the caps, the 6,000-token threshold) were set once after a pilot run and not tuned further; the pilot logs are not part of the submission.
