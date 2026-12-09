"""Plan, act, and revise the plan once using the first tool feedback."""

import time

from common.llm_client import tools_tokens
from mini_agent.agent import Agent, RunResult
from mini_agent.policies import Message


class PlanAndExecute(Agent):
    name = "plan_execute"

    def run(self, task: dict) -> RunResult:
        started = time.monotonic()
        result = RunResult(task_id=task["id"])
        self.tools.submitted = None
        self.messages = [Message("system", self.system_prompt, kind="system")]
        memory = self.memory.start_task(task)
        if memory:
            self.messages.append(Message("user", memory, kind="memory"))
        self.messages.append(Message("user", self.task_prompt(task), kind="task"))

        phase = "plan"
        replanned = False
        nudges = 0
        schemas = self.tools.schemas()
        for step in range(1, self.max_steps + 1):
            # Use the same cumulative prompt-token check as the starter agent.
            if self.llm.usage.prompt_tokens > self.max_prompt_tokens:
                result.stop_reason = "token_budget"
                break

            if phase == "plan":
                self.messages.append(Message("user", "Write a short numbered plan for this bug report. "
                                             "Include how you will verify the fix.", kind="task", step=step))
            elif phase == "replan":
                self.messages.append(Message("user", "Review the tool results and the previous plan. "
                                             "Give a revised numbered plan for the remaining work, "
                                             "keeping steps that still apply.", kind="task", step=step))

            tools = schemas if phase == "execute" else None
            tag = f"step{step}" if phase == "execute" else phase
            context = self.policy.prepare(self.messages, step)
            schema_tokens = tools_tokens(tools)
            context_tokens = sum(message.tokens for message in context) + schema_tokens
            result.peak_context_tokens = max(result.peak_context_tokens, context_tokens)
            if self.context_limit and context_tokens > self.context_limit:
                result.stop_reason = "context_limit"
                self.llm.log({"type": "refused", "reason": "context_limit", "tag": tag,
                              "context_tokens": context_tokens, "context_limit": self.context_limit,
                              "message_tokens": [{"role": m.role, "kind": m.kind, "tokens": m.tokens}
                                                 for m in context], "tools_tokens": schema_tokens})
                break

            answer = self.llm.chat([m.to_api() for m in context], tools=tools, tag=tag)
            result.steps += 1
            self.messages.append(Message("assistant", answer.content, kind="assistant",
                                         tool_calls=answer.tool_calls, step=step))

            if phase != "execute":
                if not (answer.content or "").strip():
                    result.stop_reason = "empty_plan"
                    break
                replanned = phase == "replan"
                self.messages.append(Message("user", "Carry out the latest plan using the tools. "
                                             "Call submit when finished.", kind="task", step=step))
                phase = "execute"
                continue

            if not answer.tool_calls:
                nudges += 1
                if nudges > 2:
                    result.stop_reason = "no_tool_call"
                    break
                self.messages.append(Message("user", "Call a tool to carry out the plan, or submit "
                                             "when finished.", kind="observation", step=step))
                continue

            for call in answer.tool_calls:
                name = call["function"]["name"]
                arguments = call["function"]["arguments"]
                outcome = self.tools.execute(name, arguments)
                observation = outcome.to_content()
                result.tool_calls += 1
                result.tool_errors += int(not outcome.ok)
                self.messages.append(Message("tool", observation, kind="observation",
                                             tool_call_id=call["id"], step=step))
                self.memory.observe({"step": step, "tool": name, "arguments": arguments,
                                     "ok": outcome.ok, "observation": observation})
            if self.tools.submitted is not None:
                result.stop_reason = "submitted"
                break
            # A revision needs one call for the plan and one to act on it.
            if not replanned and self.max_steps - step >= 2:
                phase = "replan"

        result.stop_reason = result.stop_reason or "max_steps"
        result.submitted = self.tools.submitted
        result.wall_clock_s = round(time.monotonic() - started, 2)
        usage = self.llm.usage
        result.calls = usage.calls
        result.prompt_tokens = usage.prompt_tokens
        result.completion_tokens = usage.completion_tokens
        result.cached_prompt_tokens = usage.cached_prompt_tokens
        result.cache_hits = usage.cache_hits
        result.policy_stats = self.policy.stats()
        result.memory_stats = self.memory.stats()
        self.memory.finish_task(task, [m.to_api() for m in self.messages], result.as_dict())
        return result
