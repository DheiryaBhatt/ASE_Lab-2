import time

from mini_agent import checks
from mini_agent.agent import LOOPS, Agent
from mini_agent.policies import Message

# Task 3, section 3: n retries in the SAME context vs. n attempts with a FRESH context.
# oracle signal: the hidden bench check (checks.check_bench). The agent never sees it.
#
#   uv run python -m mini_agent.runner bench --loop retry_same --model openai.gpt-4o-mini --extra-modules task3_economics/retries.py --loop-options '{"attempts": 3}' --runs 2 --cache-mode off

FAILED = ("Your previous attempt did not fix the problem: an automatic check of the repository still fails. "
          "Your changes so far are still in the workspace. Find out what is still wrong, fix it, and call "
          "`submit` again. The task, once more:")       # the only thing the agent sees, no oracle details


class Retry(Agent):
    name = "retry"
    mode = ""

    def __init__(self, *args, attempts=3, **kwargs):
        super().__init__(*args, **kwargs)
        self.attempts = attempts

    def before_retry(self, snapshot):
        raise NotImplementedError

    def run(self, task):
        snapshot = checks.snapshot_workspace(self.tools.root)   #buggy start state
        salt = self.llm.cache_salt
        total = None
        per_attempt = []
        solved_on = None

        for attempt in range(1, self.attempts + 1):
            if attempt > 1:
                self.before_retry(snapshot)
            # new salt per attempt: else attempt 2 sends the same first request as attempt 1 and gets
            # the same answer back from .llm_cache / the gateway cache (= a copy, not a new try)
            self.llm.cache_salt = f"attempt{attempt}|{salt}"

            before = self.llm.usage.as_dict()
            self.llm.log({"type": "retry_attempt", "event": "start", "mode": self.mode, "attempt": attempt})
            result = super().run(task)
            verdict = checks.check_bench(task, self.tools.root)  # oracle, never shown to the agent
            after = self.llm.usage.as_dict()

            row = {"attempt": attempt,
                   "success": verdict["success"],
                   "stop_reason": result.stop_reason,
                   "steps": result.steps,
                   "wall_clock_s": result.wall_clock_s,
                   "calls": after["calls"] - before["calls"],
                   "prompt_tokens": after["prompt_tokens"] - before["prompt_tokens"],
                   "cached_prompt_tokens": after["cached_prompt_tokens"] - before["cached_prompt_tokens"],
                   "completion_tokens": after["completion_tokens"] - before["completion_tokens"]}
            per_attempt.append(row)
            self.llm.log({"type": "retry_attempt", "event": "end", "mode": self.mode, **row})

            if total is not None:                     # tokens in result are already task totals,
                result.steps += total.steps           # steps / time / tool calls are per attempt
                result.wall_clock_s += total.wall_clock_s
                result.tool_calls += total.tool_calls
                result.tool_errors += total.tool_errors
            total = result

            if row["success"]:
                solved_on = attempt
                break

        self.llm.cache_salt = salt
        total.policy_stats["retry"] = {"mode": self.mode, "attempts_allowed": self.attempts,
                                       "attempts_used": len(per_attempt), "solved_on_attempt": solved_on,
                                       "oracle": "hidden bench check", "per_attempt": per_attempt}
        return total


class RetrySame(Retry):
    name = "retry_same"
    mode = "same_context"

    # Agent.run() starts with `self.messages = [system]`. On a retry we ignore that and keep the old
    # conversation + the FAILED message; Agent.run() then appends the task again.
    @property
    def messages(self):
        return self._messages

    @messages.setter
    def messages(self, fresh):
        if getattr(self, "keep_history", False):
            self.keep_history = False
            self._messages.append(Message(role="user", kind="feedback", content=FAILED))
        else:
            self._messages = fresh

    def before_retry(self, snapshot):
        self.keep_history = True                      # workspace + notes.md stay as they are


class RetryFresh(Retry):
    name = "retry_fresh"
    mode = "fresh_context"

    def before_retry(self, snapshot):
        checks.restore_workspace(self.tools.root, snapshot)   # undo the failed attempt's edits
        if self.tools.notes_path.is_file():
            self.tools.notes_path.unlink()            # empty scratchpad too
        # Agent.run() itself starts a new conversation


LOOPS["retry_same"] = RetrySame
LOOPS["retry_fresh"] = RetryFresh
