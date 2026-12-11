import argparse
import json
from pathlib import Path

from cost_report import call_cost, load_pricing, read_calls, split_cost, split_tokens

# Task 3: the cost breakdown of ONE long trajectory, call by call: which component grew, and when.
COMPONENTS = ["system_task", "tool_schemas", "memory_notes", "observations_new", "replayed_history", "output"]
SHORT = {"system_task": "sys+task", "tool_schemas": "schemas", "memory_notes": "memory",
         "observations_new": "obs_new", "replayed_history": "history", "output": "output"}


def longest_trajectory(runs):
    logs = sorted(Path(runs).glob("*/*/llm.jsonl"))
    if not logs:
        raise SystemExit(f"no */*/llm.jsonl under {runs}")
    return max(logs, key=lambda p: len(read_calls(p))).parent


def read_events(path):
    """Everything in llm.jsonl that is not a call, e.g. a compaction of the context."""
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                record = json.loads(line)
                if record.get("type") != "call":
                    record.pop("dropped", None)             # the full text of dropped messages: too long here
                    events.append(record)
    return events


def breakdown(task_dir, pricing):
    rows = []
    total = 0.0
    for number, call in enumerate(read_calls(Path(task_dir) / "llm.jsonl"), start=1):
        if call.get("from_cache"):                          # replayed from .llm_cache, not paid
            continue
        prices = pricing["models"][call["model"]]
        usage = call["usage"]
        cost = call_cost(usage, prices)
        total += cost
        rows.append({
            "call": number,
            "tag": call.get("tag", ""),                     # "step7", or e.g. "compaction" for a summary call
            "model": call["model"],
            "prompt_tokens": usage.get("prompt_tokens") or 0,
            "cached_prompt_tokens": usage.get("cached_prompt_tokens") or 0,
            "tokens": split_tokens(call),
            "usd": split_cost(call, prices),
            "cost": cost,
            "cumulative_cost": total,
        })
    return rows


def growth(rows):
    """Per component: tokens in the first and the last agent call, the largest call, and its share of the bill."""
    steps = [r for r in rows if r["tag"].startswith("step")] or rows
    other = [r for r in rows if r not in steps]             # e.g. the summary calls of a compaction
    all_usd = sum(r["cost"] for r in rows) or 1
    out = {}
    for k in COMPONENTS:
        largest = max(steps, key=lambda r: r["tokens"].get(k, 0))
        out[k] = {"first_call_tokens": steps[0]["tokens"].get(k, 0),
                  "last_call_tokens": steps[-1]["tokens"].get(k, 0),
                  "largest_tokens": largest["tokens"].get(k, 0),
                  "largest_at": largest["tag"] or largest["call"],
                  "total_tokens": sum(r["tokens"].get(k, 0) for r in steps),
                  "total_usd": sum(r["usd"].get(k, 0.0) for r in steps),
                  "share_of_cost": sum(r["usd"].get(k, 0.0) for r in steps) / all_usd}
    if other:
        out["other_calls"] = {"first_call_tokens": 0, "last_call_tokens": 0, "largest_tokens": 0,
                              "largest_at": "-", "calls": len(other),
                              "total_tokens": sum(r["prompt_tokens"] + r["tokens"]["output"] for r in other),
                              "total_usd": sum(r["cost"] for r in other),
                              "share_of_cost": sum(r["cost"] for r in other) / all_usd}
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Task 3: cost breakdown of one long trajectory, call by call")
    parser.add_argument("--task-dir", help="one task folder with an llm.jsonl (default: the longest under --runs)")
    parser.add_argument("--runs", default="runs", help="folder with the run directories (default: runs)")
    parser.add_argument("--pricing", default="pricing.json")
    parser.add_argument("--out", default="task3_economics/results/trajectory_breakdown.json")
    args = parser.parse_args()

    pricing = load_pricing(args.pricing)
    task_dir = Path(args.task_dir) if args.task_dir else longest_trajectory(args.runs)
    rows = breakdown(task_dir, pricing)
    events = read_events(task_dir / "llm.jsonl")
    result_file = task_dir / "result.json"
    result = json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else {}

    print(f"trajectory: {task_dir}")
    print(f"success={result.get('success')} stop_reason={result.get('stop_reason')} "
          f"steps={result.get('steps')} calls={len(rows)}")

    # 1. call by call: prompt tokens per component (scaled to what the gateway billed), cost so far
    print(f"\n{'call':>4} {'tag':10} {'prompt':>7} {'cached':>7}"
          + "".join(f" {SHORT[k]:>8}" for k in COMPONENTS) + f" {'cost $':>9} {'so far $':>9}")
    compactions = {e.get("before_step"): e for e in events if e.get("type") == "compaction"}
    for r in rows:
        step = int(r["tag"][4:]) if r["tag"].startswith("step") and r["tag"][4:].isdigit() else None
        if step in compactions:
            e = compactions.pop(step)
            print(f"     --- compaction #{e.get('number')}: context {e.get('tokens_before')} -> "
                  f"{e.get('tokens_after')} tokens, {e.get('dropped_messages')} messages dropped")
        print(f"{r['call']:>4} {r['tag'][:10]:10} {r['prompt_tokens']:>7} {r['cached_prompt_tokens']:>7}"
              + "".join(f" {r['tokens'].get(k, 0):>8.0f}" for k in COMPONENTS)
              + f" {r['cost']:>9.5f} {r['cumulative_cost']:>9.5f}")

    # 2. which component grew, and how much of the bill it is
    summary = growth(rows)
    print(f"\n   {'component':18} {'first call':>10} {'last call':>10} {'largest':>8} {'at':>8}"
          f" {'tokens':>9} {'cost $':>9} {'(%)':>6}")
    for k, s in summary.items():
        print(f"   {k:18} {s['first_call_tokens']:>10.0f} {s['last_call_tokens']:>10.0f}"
              f" {s['largest_tokens']:>8.0f} {str(s['largest_at']):>8} {s['total_tokens']:>9.0f}"
              f" {s['total_usd']:>9.5f} {100 * s['share_of_cost']:>5.1f}%")

    total = rows[-1]["cumulative_cost"] if rows else 0.0
    half = next((r for r in rows if r["cumulative_cost"] >= total / 2), None)
    if half:
        print(f"\n   total ${total:.5f}; half of it was spent by call {half['call']} of {len(rows)} ({half['tag']})")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"trajectory": str(task_dir), "success": result.get("success"),
                               "stop_reason": result.get("stop_reason"), "steps": result.get("steps"),
                               "total_cost": total, "growth": summary, "events": events, "calls": rows},
                              indent=2), encoding="utf-8")
    print("\nwritten:", out)
