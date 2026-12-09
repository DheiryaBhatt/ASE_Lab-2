# Task 4 · Comparing agent control loops

We ran each main loop twice on each of the ten `bench` bug reports with each model. All runs used the starter tools, full replay, no cross-task memory, a 30-call budget, a cumulative budget of 400,000 prompt tokens and `--cache-mode off`. The runner evaluates the workspace with the project tests and the hidden check after every attempt. The agent sees its own tool results during the run.

## What changed between loops?

| Loop | Eager ↔ deliberate | Commit ↔ self-correcting |
|---|---|---|
| Explicit ReAct | Eager. Each tool call states its immediate purpose in `thought`. | Committing. An observation can change the next action. Submission ends the attempt without a built-in review of the final answer. |
| Plan-and-execute | Deliberate. Its first model call produces a numbered plan. | Self-correcting at the plan level. Our variant schedules one review after the first nonterminal tool result, provided there is budget to revise and act. |
| Act-only | Eager. The agent issues tool calls directly. | Committing, like ReAct. Tool actions and their results remain in the conversation. Optional assistant commentary is removed before the next request and preserved in the raw log. |

## Main benchmark

Each row covers 20 attempts. Tokens are total input plus output. Steps and agent wall time are means per attempt. Gateway USD per success is the sum of logged gateway charges across **all** attempts divided by successes. Machine USD per success uses the Task 3 model prices and compute at $0.15 per agent-hour. Human review is outside these two measures.

| Model | Loop | Successes | Tokens | Steps | Seconds | Gateway USD/success | Machine USD/success |
|---|---|---:|---:|---:|---:|---:|---:|
| GPT-4o-mini | ReAct | 13/20 (65%) | 1,399,452 | 12.65 | 50.84 | 0.00977 | 0.01303 |
| GPT-4o-mini | Plan-and-execute | 9/20 (45%) | 1,720,531 | 14.45 | 64.30 | 0.01753 | 0.02348 |
| GPT-6-luna | ReAct | 20/20 (100%) | 634,153 | 7.95 | 38.44 | 0.00149 | 0.00311 |
| GPT-6-luna | Plan-and-execute | 20/20 (100%) | 961,430 | 12.20 | 45.76 | 0.00233 | 0.00427 |

On GPT-4o-mini, the four additional ReAct successes came from `bench02` (one), `bench05` (one) and `bench08` (two). On GPT-6-luna, both loops solved every attempt. ReAct used fewer tokens and fewer calls on both models. A cheaper executor and less frequent replanning could reduce costs. In all 40 of our plan-and-execute attempts, the same model planned and executed, and the logs record one initial plan and one revision. Our cost comparison applies to that design. Two runs per task limit how confidently the results transfer to future runs.

**Feedback and pattern choice.** We would choose ReAct when a test result determines what to inspect next. We would choose plan-and-execute when the steps are foreseeable and a tool can reveal that a plan assumption is wrong. Where a wrong edit is costly, we would first build a check that detects the reported fault. On the issue-only `bench08_default_stages`, project tests passed in all four GPT-4o-mini attempts. ReAct passed the hidden check twice. Plan-and-execute failed it twice and submitted its first attempt without editing any source file. A reproducer that fails on the original code would give the executor a way to distinguish a fix from a no-op.

## Act-only ablation

With GPT-4o-mini, we compared two attempts per loop on each of `bench01`, `03`, `04`, `05` and `09`. These cover failing-test, issue-only and misleading feedback.

| Loop | Successes | Tokens | Steps | Seconds | Gateway USD/success | Machine USD/success |
|---|---:|---:|---:|---:|---:|---:|
| ReAct | 5/10 (50%) | 647,303 | 12.30 | 50.97 | 0.01184 | 0.01609 |
| Act-only | 4/10 (40%) | 325,606 | 10.50 | 34.60 | 0.00764 | 0.01124 |

Stating the purpose of a tool call could help an agent use test feedback to choose its next action. The only difference in successes was one extra fix by ReAct on `bench05_shared_errors`. That is too little evidence to attribute the extra fix to the visible action purpose. The ablation changes what the model is asked to say and what later calls can read. Internal reasoning is outside the measurement. Any unsolicited commentary still counts toward output tokens on the call that produced it.