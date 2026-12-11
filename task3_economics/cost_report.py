import argparse
import json
from pathlib import Path


def load_pricing(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_calls(path):
    calls = []
    path = Path(path)
    if not path.exists():                                   # NEW: e.g. no memory_llm.jsonl
        return calls
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "call":
                calls.append(record)
    return calls


def call_cost(usage, prices):
    prompt = usage.get("prompt_tokens") or 0
    cached = usage.get("cached_prompt_tokens") or 0
    completion = usage.get("completion_tokens") or 0

    uncached = prompt - cached                    # cache misses
    cost = (uncached   * prices["input_per_1m"]
          + cached     * prices["cached_input_per_1m"]
          + completion * prices["output_per_1m"]) / 1_000_000
    return cost


def summarize_trajectory(task_dir, pricing):
    task_dir = Path(task_dir)
    calls = read_calls(task_dir / "llm.jsonl")
    result_file = task_dir / "result.json"
    result = json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else {}

    summary = {
        "run": task_dir.parent.name,
        "task_id": task_dir.name,
        "model": "",                                        # NEW: bug fix for runs with 0 calls
        "success": bool(result.get("success")),
        "stop_reason": result.get("stop_reason", ""),
        "steps": result.get("steps", 0),
        "wall_clock_s": result.get("wall_clock_s", 0.0),
        "calls": 0,
        "disk_cache_calls": 0,                              # NEW: replayed from .llm_cache, not paid
        "prompt_tokens": 0,
        "cached_prompt_tokens": 0,
        "completion_tokens": 0,
        "cost": 0.0,
        "cost_gateway": 0.0,
        "component_usd": {},
        "component_tokens": {},                             # NEW: tokens per component
    }

    for call in calls:
        if call.get("from_cache"):                          # NEW: skip free disk-cache replays
            summary["disk_cache_calls"] += 1
            continue
        usage = call["usage"]
        prices = pricing["models"][call["model"]]
        if not summary["model"]:
            summary["model"] = call["model"]
        summary["calls"] += 1
        summary["prompt_tokens"] += usage.get("prompt_tokens") or 0
        summary["cached_prompt_tokens"] += usage.get("cached_prompt_tokens") or 0
        summary["completion_tokens"] += usage.get("completion_tokens") or 0
        summary["cost"] += call_cost(usage, prices)
        summary["cost_gateway"] += usage.get("cost_usd") or 0
        for k, v in split_cost(call, prices).items():
            summary["component_usd"][k] = summary["component_usd"].get(k, 0.0) + v
        for k, v in split_tokens(call).items():             # NEW
            summary["component_tokens"][k] = summary["component_tokens"].get(k, 0.0) + v

    summary["cache_misses"] = summary["prompt_tokens"] - summary["cached_prompt_tokens"]
    return summary


def memory_cost(run_dir, pricing):
    """NEW: calls of a memory backend (Task 2) are in the run-level memory_llm.jsonl."""
    total = 0.0
    for call in read_calls(Path(run_dir) / "memory_llm.jsonl"):
        if call.get("from_cache"):
            continue
        total += call_cost(call["usage"], pricing["models"][call["model"]])
    return total


def config_label(run_name):
    parts = run_name.split("_")
    return "_".join(parts[:-3])


def four_terms(rows, infra, reviewed="all", memory_usd=0.0):
    attempts = len(rows)
    successes = sum(1 for r in rows if r["success"])
    failures = attempts - successes

    term1 = sum(r["cost"] for r in rows) + memory_usd       # NEW: + memory backend calls
    term2 = sum(r["wall_clock_s"] for r in rows) / 3600 * infra["compute_per_hour"]
    machine = term1 + term2

    per_attempt = machine / attempts if attempts else None
    per_success = machine / successes if successes else None
    term3 = per_success - per_attempt if successes else None

    if reviewed == "all":                                   # every attempt (Lecture 7 assumption)
        reviewed_n = attempts
    elif reviewed == "successful":                          # only accepted outputs
        reviewed_n = successes
    else:                                                   # "none"
        reviewed_n = 0
    per_minute = infra["engineer_per_hour"] / 60
    review = reviewed_n * infra["review_minutes_per_attempt"] * per_minute
    rework = failures * infra["rework_minutes_per_failed_task"] * per_minute
    total = machine + review + rework

    return {
        "attempts": attempts, "successes": successes, "reviewed": reviewed,
        "term1_calls": term1, "term1_of_which_memory": memory_usd,
        "term2_infra": term2,
        "term3_retry_per_success": term3,
        "term4_review": review, "term4_rework": rework,
        "cost_per_completed_task": per_attempt,
        "cost_per_successful_task_machine": per_success,
        "cost_per_successful_task_total": total / successes if successes else None,
    }


def classify(messages):
    last_assistant = -1
    for i, msg in enumerate(messages):
        if msg.get("role") == "assistant":
            last_assistant = i

    labels = []
    for i, msg in enumerate(messages):
        kind = msg.get("kind")
        if kind in ("system", "task"):
            labels.append("system_task")
        elif kind in ("memory", "summary"):
            labels.append("memory_notes")
        elif kind == "observation" and i > last_assistant:
            labels.append("observations_new")
        else:
            labels.append("replayed_history")
    return labels


def split_tokens(call):
    labels = classify(call["messages"])
    local = {"tool_schemas": call.get("tools_tokens") or 0}
    for label, mt in zip(labels, call["message_tokens"]):
        local[label] = local.get(label, 0) + mt["tokens"]

    billed = call["usage"].get("prompt_tokens") or 0
    scale = billed / (sum(local.values()) or 1)
    split = {k: v * scale for k, v in local.items()}
    split["output"] = call["usage"].get("completion_tokens") or 0
    return split


def split_cost(call, prices):
    labels = classify(call["messages"])
    parts = [("tool_schemas", call.get("tools_tokens") or 0)]
    for label, mt in zip(labels, call["message_tokens"]):
        parts.append((label, mt["tokens"]))          # keep prompt ORDER

    usage = call["usage"]
    billed = usage.get("prompt_tokens") or 0
    cached = usage.get("cached_prompt_tokens") or 0
    scale = billed / (sum(t for _, t in parts) or 1)

    cost = {}
    position = 0.0                                    # where we are in the prompt
    for label, local in parts:
        t = local * scale
        in_cache = max(0.0, min(t, cached - position))   # part of t inside the cached prefix
        c = (in_cache * prices["cached_input_per_1m"]
             + (t - in_cache) * prices["input_per_1m"]) / 1_000_000
        cost[label] = cost.get(label, 0.0) + c
        position += t

    completion = usage.get("completion_tokens") or 0
    cost["output"] = completion * prices["output_per_1m"] / 1_000_000
    return cost


if __name__ == "__main__":
    # NEW: options on the command line
    parser = argparse.ArgumentParser(description="Task 3: cost per trajectory and per suite")
    parser.add_argument("--runs", default="runs", help="folder with the run directories (default: runs)")
    parser.add_argument("--pricing", default="pricing.json")
    parser.add_argument("--reviewed", choices=["all", "successful", "none"], default="all",
                        help="which attempts a person reviews (term 4)")
    parser.add_argument("--out", default="task3_economics/results/cost_report.json")
    args = parser.parse_args()

    pricing = load_pricing(args.pricing)

    # 1. one row per trajectory (= one task folder with an llm.jsonl)
    rows = []
    memory_by_run = {}
    for log in sorted(Path(args.runs).glob("*/*/llm.jsonl")):
        rows.append(summarize_trajectory(log.parent, pricing))
        run_dir = log.parent.parent
        if run_dir.name not in memory_by_run:
            memory_by_run[run_dir.name] = memory_cost(run_dir, pricing)

    for r in rows:
        print(f'{r["run"][:45]:45} {r["task_id"][:28]:28} ok={r["success"]!s:5} '
              f'calls={r["calls"]:3} hits={r["cached_prompt_tokens"]:7} misses={r["cache_misses"]:6} '
              f'cost=${r["cost"]:.5f}'
              + (f'  ({r["disk_cache_calls"]} disk-cache calls skipped)' if r["disk_cache_calls"] else ""))

    # 2. group trajectories by configuration (run1, run2, ... of the same setup together)
    run_model = {}                                          # NEW: a whole run gets the model of its first call,
    for r in rows:                                          # so routing (two models in one run) stays one group
        if r["model"]:
            run_model.setdefault(r["run"], r["model"])
    groups = {}
    for r in rows:
        groups.setdefault(f'{config_label(r["run"])} [{run_model.get(r["run"], "")}]', []).append(r)

    # 3. per configuration: the four terms, cache statistics and the component split
    report = {}
    for label, group in groups.items():
        runs_in_group = {r["run"] for r in group}
        memory_usd = sum(memory_by_run.get(run, 0.0) for run in runs_in_group)
        terms = four_terms(group, pricing["infrastructure"], args.reviewed, memory_usd)

        print(f"\n=== {label}  ({len(runs_in_group)} runs)")
        for key, value in terms.items():
            print(f"      {key:35} {value}")

        hits = sum(r["cached_prompt_tokens"] for r in group)          # NEW: cache per suite
        prompt = sum(r["prompt_tokens"] for r in group)
        print(f"   cache: hits={hits} misses={prompt - hits} hit_rate={100 * hits / (prompt or 1):.1f}%")

        usd, tok = {}, {}
        for r in group:
            for k, v in r["component_usd"].items():
                usd[k] = usd.get(k, 0.0) + v
            for k, v in r["component_tokens"].items():
                tok[k] = tok.get(k, 0.0) + v
        all_usd = sum(usd.values()) or 1
        all_tok = sum(tok.values()) or 1
        print(f"   components:            {'tokens':>10} {'(%)':>7}   {'cost $':>10} {'(%)':>7}")
        for k in usd:
            print(f"      {k:20} {tok.get(k, 0):>10.0f} {100 * tok.get(k, 0) / all_tok:>6.1f}%"
                  f"   {usd[k]:>10.6f} {100 * usd[k] / all_usd:>6.1f}%")

        report[label] = {"four_terms": terms,
                         "cache": {"hits": hits, "misses": prompt - hits,
                                   "hit_rate": hits / (prompt or 1)},
                         "components_usd": usd, "components_tokens": tok,
                         "trajectories": group}

    # 4. save everything for results/
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nwritten:", out)
