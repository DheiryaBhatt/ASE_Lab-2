"""Task 1: context policies P1-P3 (P0 is mini_agent.policies.FullReplay).

    python -m mini_agent.runner explore --policy sliding_window --extra-modules task1_short_term/policies.py

All three plug into the unchanged ReAct loop through ContextPolicy.prepare(). They never cut between an
assistant message with tool calls and its tool results: they work on whole steps (Message.step).

Message kinds this module adds (for the budget breakdown):
    "policy_note"  a short note by the policy (what was dropped, how to use the scratchpad)
    "summary"      the compaction summary (P3)
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Any

from common.llm_client import tools_tokens
from mini_agent.policies import POLICIES, ContextPolicy, Message
from mini_agent.tools import Tools

# Tokens of the tool schemas, identical for every call (the loop sends the same schemas each time).
SCHEMA_TOKENS = tools_tokens(Tools.__new__(Tools).schemas())


def split_prefix(messages: list[Message]) -> tuple[list[Message], list[Message]]:
    """Prefix = everything that is not part of a step (system, memory, task, summary, policy notes)."""
    prefix = [m for m in messages if m.step == 0]
    body = [m for m in messages if m.step > 0]
    return prefix, body


def tool_index(messages: list[Message]) -> dict[str, tuple[str, dict]]:
    """tool_call_id -> (tool name, parsed arguments)."""
    index: dict[str, tuple[str, dict]] = {}
    for m in messages:
        for call in m.tool_calls:
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            index[call["id"]] = (call["function"]["name"], args if isinstance(args, dict) else {})
    return index


# ---------------------------------------------------------------------------------------------------- P1


class SlidingWindow(ContextPolicy):
    """P1: system prompt + memory + task + the last `keep_last` steps.

    Dropped: every earlier step completely (the assistant message with its tool calls AND all tool results of
    that step). The full history stays in `messages`; only the request is filtered, so nothing is lost for good.
    A one-line note tells the model how many steps are missing.
    """

    name = "sliding_window"

    def __init__(self, ctx, keep_last: int = 3, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.keep_last = keep_last
        self.max_dropped = 0
        self.dropped_tokens_peak = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        prefix, body = split_prefix(messages)
        steps = sorted({m.step for m in body})
        kept_steps = set(steps[-self.keep_last:]) if self.keep_last > 0 else set()
        dropped_steps = [s for s in steps if s not in kept_steps]
        if not dropped_steps:
            return list(messages)
        kept = [m for m in body if m.step in kept_steps]
        self.max_dropped = max(self.max_dropped, len(dropped_steps))
        self.dropped_tokens_peak = max(self.dropped_tokens_peak,
                                       sum(m.tokens for m in body if m.step not in kept_steps))
        note = Message(role="user", kind="policy_note", step=0, content=(
            f"[context policy] Steps 1-{max(dropped_steps)} ({len(dropped_steps)} steps) were removed from this "
            f"conversation; only the last {self.keep_last} steps are shown. Their tool results are gone: re-read "
            "files if you need them. Keep findings you must not lose in your notes (notes_write / notes_read)."))
        return prefix + [note] + kept

    def stats(self) -> dict:
        return {"policy": self.name, "keep_last": self.keep_last, "max_dropped_steps": self.max_dropped,
                "dropped_tokens_peak": self.dropped_tokens_peak}


# ---------------------------------------------------------------------------------------------------- P2


class ObservationShaping(ContextPolicy):
    """P2: keep every step, but send a shaped copy of each tool result.

    - structured instead of raw JSON: list_files grouped by directory, search hits grouped by file,
      run_command as exit code + tail of the output
    - no duplicated file content: a read_file of the same path and start line that is repeated later is replaced
      by a pointer to the newer read
    - caps: results of the last `recent_steps` steps keep up to `recent_cap` characters, older ones `old_cap`
    The stored history is not modified (shaped copies only), so a cap can never destroy a result for good.
    """

    name = "observation_shaping"

    def __init__(self, ctx, recent_steps: int = 2, recent_cap: int = 3000, old_cap: int = 1000,
                 **options: Any) -> None:
        super().__init__(ctx, **options)
        self.recent_steps, self.recent_cap, self.old_cap = recent_steps, recent_cap, old_cap
        self.raw_tokens = 0
        self.shaped_tokens = 0
        self.deduplicated = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        index = tool_index(messages)
        # latest read of each (path, start_line): earlier reads of the same range are duplicates
        latest_read: dict[tuple, int] = {}
        for i, m in enumerate(messages):
            if m.role == "tool" and index.get(m.tool_call_id, ("",))[0] == "read_file":
                args = index[m.tool_call_id][1]
                latest_read[(args.get("path"), args.get("start_line", 1))] = i
        out, raw, shaped, dedup = [], 0, 0, 0
        for i, m in enumerate(messages):
            if m.role != "tool" or m.tool_call_id not in index:
                out.append(m)
                continue
            name, args = index[m.tool_call_id]
            cap = self.recent_cap if m.step > step - 1 - self.recent_steps else self.old_cap
            if name == "read_file" and latest_read.get((args.get("path"), args.get("start_line", 1))) != i:
                newer = messages[latest_read[(args.get("path"), args.get("start_line", 1))]].step
                text = f"read_file {args.get('path')}: same content as the read in step {newer} (shown there)"
                dedup += 1
            else:
                text = shape(name, args, m.content or "", cap)
            raw += m.tokens
            new = replace(m, content=text)
            shaped += new.tokens
            out.append(new)
        self.raw_tokens, self.shaped_tokens, self.deduplicated = raw, shaped, dedup
        return out

    def stats(self) -> dict:
        return {"policy": self.name, "recent_steps": self.recent_steps, "recent_cap": self.recent_cap,
                "old_cap": self.old_cap, "last_raw_observation_tokens": self.raw_tokens,
                "last_shaped_observation_tokens": self.shaped_tokens, "last_deduplicated": self.deduplicated}


def _cap(text: str, cap: int, hint: str) -> str:
    if len(text) <= cap:
        return text
    return text[:cap] + f"\n[shortened by context policy: {len(text) - cap} characters omitted; {hint}]"


def shape(name: str, args: dict, content: str, cap: int) -> str:
    """A compact, structured text version of one tool result."""
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return _cap(content, cap, "repeat the call to see everything")
    if not payload.get("ok", True):
        return _cap(f"{name} ERROR: {payload.get('error')}", cap, "repeat the call to see everything")
    output = payload.get("output")
    if name == "list_files" and isinstance(output, dict):
        groups: dict[str, list[str]] = {}
        for path in output.get("files", []):
            folder, _, file = path.rpartition("/")
            groups.setdefault(folder or ".", []).append(file)
        lines = [f"{folder}/: {' '.join(files)}" for folder, files in groups.items()]
        head = f"list_files {args.get('path', '.')} ({output.get('count')} files):"
        return _cap("\n".join([head, *lines]), cap, "list a subdirectory to see the rest")
    if name == "read_file" and isinstance(output, dict):
        body = re.sub(r"^\s+(\d+) \| ", r"\1|", output.get("content", ""), flags=re.M)  # drop padding
        head = f"read_file {output.get('path')} from line {output.get('start_line')}:"
        more = "\n(file continues)" if output.get("note") else ""
        last = re.findall(r"^(\d+)\|", body, flags=re.M)
        hint = f"call read_file with start_line={int(last[-1]) + 1 if last else 1} or a narrower range"
        if len(body) > cap:
            kept = body[:cap]
            last_kept = re.findall(r"^(\d+)\|", kept, flags=re.M)
            hint = f"call read_file with start_line={int(last_kept[-1]) if last_kept else 1} to see the rest"
        return _cap(f"{head}\n{body}{more}", cap, hint)
    if name == "search_code" and isinstance(output, dict):
        groups = {}
        for hit in output.get("matches", []):
            path, _, rest = hit.partition(":")
            line, _, text = rest.partition(":")
            groups.setdefault(path, []).append(f"L{line}: {text.strip()}")
        lines = [f"{path}\n  " + "\n  ".join(hits) for path, hits in groups.items()]
        head = (f"search_code /{args.get('pattern')}/: {output.get('total_matches')} matches "
                f"in {len(groups)} files shown")
        return _cap("\n".join([head, *lines]), cap, "narrow the pattern or the glob")
    if name == "run_command" and isinstance(output, dict):
        text = output.get("output", "")
        if len(text) > cap:  # the end of a test or lint run carries the verdict
            text = f"[first {len(text) - cap} characters omitted by context policy]\n" + text[-cap:]
        return f"run_command `{args.get('command')}` exit_code={output.get('exit_code')}\n{text}"
    if name == "notes_read" and isinstance(output, dict):
        return "notes:\n" + output.get("notes", "")  # the scratchpad is never capped
    return _cap(json.dumps(output, ensure_ascii=False), cap, "repeat the call to see everything")


# ---------------------------------------------------------------------------------------------------- P3

SUMMARY_PROMPT = """You compress the working memory of a coding agent. The agent's conversation below will be \
deleted and replaced by your summary, so everything the agent still needs must be in it.

Task of the agent:
{task}

Conversation so far (tool calls and shortened results):
{transcript}

Write the summary in exactly this format, nothing else:
STATE: what has been done and verified so far (files read, commands run, what they showed)
FACTS: every concrete finding needed for the final answer (exact paths, names, versions, keys, ids), one per line
NEXT STEPS: what remains to be done, in order
LEARNINGS: what worked, what did not, and pitfalls to avoid"""

REQUIRED_FIELDS = ("STATE:", "NEXT STEPS:", "LEARNINGS:")

SCRATCHPAD_NOTE = ("[context policy] This conversation is compacted when it gets long: older steps are then replaced "
                   "by a summary. Your notes file survives compaction. Write every finding you must not lose to it "
                   "with notes_write (it replaces the whole file, so include earlier notes), and call notes_read "
                   "after a compaction.")


class Compaction(ContextPolicy):
    """P3: above `threshold` tokens (whole request incl. tool schemas), the model writes a summary with
    STATE / FACTS / NEXT STEPS / LEARNINGS; all steps before it are dropped from `messages` for good.

    Scratchpad: the agent is told to keep its findings in the notes file (notes_write / notes_read, stored
    outside the conversation). On every compaction the summary is also appended to that file, and the summary
    message tells the agent to call notes_read. stats() reports whether it did.
    """

    name = "compaction"

    def __init__(self, ctx, threshold: int = 6000, observation_chars: int = 1200, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.threshold = threshold
        self.observation_chars = observation_chars
        self.compactions: list[dict] = []
        self.fallbacks = 0
        self.notes_reads_after_compaction = 0
        self._seen_calls: set[str] = set()

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        if not any(m.kind == "policy_note" for m in messages):
            task_at = next((i for i, m in enumerate(messages) if m.kind == "task"), len(messages) - 1)
            messages.insert(task_at + 1, Message(role="user", kind="policy_note", step=0, content=SCRATCHPAD_NOTE))
        self._count_notes_reads(messages)
        context = sum(m.tokens for m in messages) + SCHEMA_TOKENS
        prefix, body = split_prefix(messages)
        if context > self.threshold and body:
            self._compact(messages, prefix, body, step, context)
        return list(messages)

    def _count_notes_reads(self, messages: list[Message]) -> None:
        if not self.compactions:
            return
        for m in messages:
            for call in m.tool_calls:
                if call["id"] not in self._seen_calls:
                    self._seen_calls.add(call["id"])
                    if call["function"]["name"] == "notes_read" and m.step >= self.compactions[-1]["before_step"]:
                        self.notes_reads_after_compaction += 1

    def _compact(self, messages, prefix, body, step, context) -> None:
        task = next((m.content for m in prefix if m.kind == "task"), "")
        transcript = render(body, self.observation_chars)
        answer = self.ctx.llm.chat([{"role": "user", "content": SUMMARY_PROMPT.format(task=task,
                                                                                    transcript=transcript)}],
                                   tag="compaction")
        summary = (answer.content or "").strip()
        summary_ok = all(field in summary for field in REQUIRED_FIELDS)
        if not summary_ok:
            self.fallbacks += 1  # never drop history without the required fields: build them from the log
            done = "; ".join(f"{c['function']['name']}({c['function']['arguments'][:80]})"
                             for m in body for c in m.tool_calls)
            summary = (f"STATE: (model summary unusable) tool calls so far: {done}\nFACTS: see notes file\n"
                       "NEXT STEPS: re-check the facts in the notes file, continue the task\nLEARNINGS: none recorded")
        number = len(self.compactions) + 1
        notes = self.ctx.notes_read()
        self.ctx.notes_write(f"{notes.rstrip()}\n\n## Compaction {number} (before step {step})\n{summary}\n".lstrip())
        new_summary = Message(role="user", kind="summary", step=0, content=(
            f"[context compacted, #{number}] Steps 1-{step - 1} were replaced by this summary. Your notes file "
            f"survived; call notes_read first to recover what you wrote down.\n\n{summary}"))
        keep = [m for m in prefix if m.kind != "summary"]  # an older summary is replaced by the newer one
        messages[:] = keep + [new_summary]
        after = sum(m.tokens for m in messages) + SCHEMA_TOKENS
        event = {"number": number, "before_step": step, "tokens_before": context, "tokens_after": after,
                 "dropped_messages": len(body), "summary_tokens": new_summary.tokens,
                 "summary_ok": summary_ok}
        self.compactions.append(event)
        self.ctx.log({"type": "compaction", **event, "summary": summary,
                      "dropped": [m.to_api() for m in body]})

    def stats(self) -> dict:
        return {"policy": self.name, "threshold": self.threshold, "compactions": len(self.compactions),
                "compaction_events": self.compactions, "summary_fallbacks": self.fallbacks,
                "notes_reads_after_compaction": self.notes_reads_after_compaction}


def render(body: list[Message], observation_chars: int) -> str:
    index = tool_index(body)
    lines = []
    for m in body:
        if m.role == "assistant":
            for call in m.tool_calls:
                lines.append(f"[step {m.step}] CALL {call['function']['name']} {call['function']['arguments']}")
            if m.content:
                lines.append(f"[step {m.step}] SAID {m.content}")
        elif m.role == "tool":
            name, args = index.get(m.tool_call_id, ("tool", {}))
            lines.append(f"[step {m.step}] RESULT " + shape(name, args, m.content or "", observation_chars))
        else:
            lines.append(f"[step {m.step}] {m.role.upper()} {m.content}")
    return "\n".join(lines)


POLICIES[SlidingWindow.name] = SlidingWindow
POLICIES[ObservationShaping.name] = ObservationShaping
POLICIES[Compaction.name] = Compaction
