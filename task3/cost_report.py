import json
from pathlib import Path

def load_pricing(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_calls(path):
    calls =[]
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
    result = json.loads((task_dir / "result.json").read_text(encoding="utf-8"))

    summary = {
        "run": task_dir.parent.name,
        "task_id": task_dir.name,
        "success": bool(result.get("success")),
        "steps": result.get("steps", 0),
        "wall_clock_s": result.get("wall_clock_s", 0.0),
        "calls": 0,
        "prompt_tokens": 0,
        "cached_prompt_tokens": 0,
        "completion_tokens": 0,
        "cost": 0.0,
        "cost_gateway": 0.0,
        "component_usd": {},                                   # NEW: dollars per component
    }

    for call in calls:
        usage = call["usage"]
        prices = pricing["models"][call["model"]]
        summary["model"] = call["model"]
        summary["calls"] += 1
        summary["prompt_tokens"] += usage.get("prompt_tokens") or 0
        summary["cached_prompt_tokens"] += usage.get("cached_prompt_tokens") or 0
        summary["completion_tokens"] += usage.get("completion_tokens") or 0
        summary["cost"] += call_cost(usage, prices)
        summary["cost_gateway"] += usage.get("cost_usd") or 0
        for k, v in split_cost(call, prices).items():          # NEW: add this call's split
            summary["component_usd"][k] = summary["component_usd"].get(k, 0.0) + v

    summary["cache_misses"] = summary["prompt_tokens"] - summary["cached_prompt_tokens"]
    return summary

def config_label(run_name):
    parts = run_name.split("_")
    return "_".join(parts[:-3])

def four_terms(rows, infra, reviewed="all"):
    attempts = len(rows)
    sucesses = sum(1 for r in rows if r["success"])
    failures = attempts - sucesses
    term1 = sum(r["cost"] for r in rows)
    term2 = sum(r["wall_clock_s"] for r in rows) / 3600 * infra["compute_per_hour"]
    machine = term1 + term2

    per_attempt = machine / attempts
    per_success = machine / sucesses if sucesses else None
    term3 = per_success - per_attempt if sucesses else None

    reviewed_n = attempts if reviewed == "all" else sucesses
    per_minute = infra["engineer_per_hour"] / 60
    review = reviewed_n * infra["review_minutes_per_attempt"] * per_minute
    rework = failures * infra["rework_minutes_per_failed_task"] * per_minute
    total = machine + review + rework

    return {
        "attempts": attempts, "successes": sucesses,
        "term1_calls": term1, "term2_infra": term2,
        "term3_retry_per_success": term3,
        "term4_review": review, "term4_rework": rework,
        "cost_per_completed_task": per_attempt,
        "cost_per_successful_task_machine": per_success,
        "cost_per_successful_task_total": total / sucesses if sucesses else None,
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
    pricing = load_pricing("pricing.json")

    # 1. one row per trajectory (= one task folder with an llm.jsonl)
    rows = []
    for log in sorted(Path("runs").glob("*/*/llm.jsonl")):
        rows.append(summarize_trajectory(log.parent, pricing))

    for r in rows:
        print(f'{r["run"][:45]:45} {r["task_id"]:15} ok={r["success"]!s:5} '
              f'calls={r["calls"]:3} hits={r["cached_prompt_tokens"]:7} misses={r["cache_misses"]:6} '
              f'cost=${r["cost"]:.5f}')

    # 2. group trajectories by configuration (run1, run2, ... of the same setup together)
    groups = {}
    for r in rows:
        groups.setdefault(f'{config_label(r["run"])} [{r["model"]}]', []).append(r)

    # 3. per configuration: the four terms + the component split
    for label, group in groups.items():
        print(f"\n=== {label}")
        for key, value in four_terms(group, pricing["infrastructure"]).items():
            print(f"      {key:35} {value}")

        total = {}
        for r in group:
            for k, v in r["component_usd"].items():
                total[k] = total.get(k, 0.0) + v
        all_usd = sum(total.values()) or 1
        print("   components:")
        for k, v in total.items():
            print(f"      {k:20} ${v:.6f}  ({100 * v / all_usd:.1f}%)")

    # 4. save everything for results/
    out = Path("task3/results")
    out.mkdir(parents=True, exist_ok=True)
    report = {label: {"four_terms": four_terms(g, pricing["infrastructure"]),
                      "trajectories": g}
              for label, g in groups.items()}
    (out / "cost_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nwritten:", out / "cost_report.json")