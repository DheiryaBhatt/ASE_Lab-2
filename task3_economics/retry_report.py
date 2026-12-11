import argparse
import json
from pathlib import Path

from cost_report import call_cost, config_label, load_pricing, summarize_trajectory


def attempt_costs(task_dir, pricing):
    """cost of each attempt: every `retry_attempt` start line in llm.jsonl opens the next attempt"""
    costs = {}
    attempt = 1
    with open(Path(task_dir) / "llm.jsonl", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "retry_attempt" and record.get("event") == "start":
                attempt = record["attempt"]
            elif record.get("type") == "call" and not record.get("from_cache"):   # cache replays are free
                cost = call_cost(record["usage"], pricing["models"][record["model"]])
                costs[attempt] = costs.get(attempt, 0.0) + cost
    return costs


def summarize_group(group):
    n = len(group)
    successes = sum(1 for r in group if r["success"])
    total = sum(r["cost"] for r in group)
    max_n = max(r["attempts_allowed"] for r in group)

    # success after k attempts (for retry_fresh this is pass@k)
    solved_by = {}
    for k in range(1, max_n + 1):
        solved = sum(1 for r in group if r["solved_on_attempt"] and r["solved_on_attempt"] <= k)
        solved_by[f"attempt_{k}"] = solved / n

    # attempt k alone: how often reached / succeeded, and its mean size and cost
    per_attempt = {}
    for k in range(1, max_n + 1):
        at_k = [(r["per_attempt"][0], a) for r in group for a in r["per_attempt"] if a["attempt"] == k]
        rows = [a for _, a in at_k if a["calls"] > 0]       # started with the budget already used up: no call
        if not rows:
            continue
        mean_cost = sum(a["cost"] for a in rows) / len(rows)
        # compared with attempt 1 of the SAME tasks (only hard tasks get retried, so not the average of all)
        firsts = [f for f, a in at_k if a["calls"] > 0]
        first = sum(f["cost"] for f in firsts) / len(firsts)
        per_attempt[f"attempt_{k}"] = {
            "reached": len(rows),
            "succeeded": sum(1 for a in rows if a["success"]),
            "token_budget_stops": sum(1 for a in rows if a["stop_reason"] == "token_budget"),
            "no_budget_left": len(at_k) - len(rows),
            "mean_steps": sum(a["steps"] for a in rows) / len(rows),
            "mean_prompt_tokens": sum(a["prompt_tokens"] for a in rows) / len(rows),
            "mean_cost": mean_cost,
            "cost_vs_attempt_1": mean_cost / first if first else None,
        }

    return {
        "task_runs": n,
        "tasks": sorted({r["task_id"] for r in group}),
        "successes": successes,
        "success_rate": successes / n,
        "solved_by": solved_by,
        "attempts_used": sum(r["attempts_used"] for r in group),
        "total_cost": total,
        "cost_per_task": total / n,
        "cost_per_successful_task": total / successes if successes else None,
        "mean_wall_clock_s": sum(r["wall_clock_s"] for r in group) / n,
        "per_attempt": per_attempt,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Task 3: retries in the same context vs. fresh attempts")
    parser.add_argument("--runs", default="runs", help="folder with the run directories (default: runs)")
    parser.add_argument("--pricing", default="pricing.json")
    parser.add_argument("--out", default="task3_economics/results/retry_report.json")
    args = parser.parse_args()

    pricing = load_pricing(args.pricing)

    # 1. one row per trajectory of retry_same / retry_fresh (all attempts of one task)
    rows = []
    for result_file in sorted(Path(args.runs).glob("*/*/result.json")):
        result = json.loads(result_file.read_text(encoding="utf-8"))
        retry = (result.get("policy_stats") or {}).get("retry")
        if not retry:                                       # some other loop
            continue
        task_dir = result_file.parent
        r = summarize_trajectory(task_dir, pricing)         # used from cost_report, all attempts together
        costs = attempt_costs(task_dir, pricing)
        r["mode"] = retry["mode"]
        r["attempts_allowed"] = retry["attempts_allowed"]
        r["attempts_used"] = retry["attempts_used"]
        r["solved_on_attempt"] = retry["solved_on_attempt"]
        r["per_attempt"] = [{**a, "cost": costs.get(a["attempt"], 0.0)} for a in retry["per_attempt"]]
        rows.append(r)

    if not rows:
        raise SystemExit(f"no retry_same / retry_fresh runs in {args.runs}")

    for r in rows:
        print(f'{r["run"]:55} {r["task_id"][:28]:28} ok={r["success"]!s:5} '
              f'solved_on={r["solved_on_attempt"]!s:4} attempts={r["attempts_used"]} cost=${r["cost"]:.5f}'
              + (f'  ({r["disk_cache_calls"]} disk-cache calls skipped)' if r["disk_cache_calls"] else ""))

    # 2. group by configuration, like cost_report.py (+ number of attempts)
    groups = {}
    for r in rows:
        groups.setdefault(f'{config_label(r["run"])} [{r["model"]}] n={r["attempts_allowed"]}', []).append(r)

    # 3. per configuration: success rate and cost
    report = {}
    for label, group in groups.items():
        s = summarize_group(group)
        print(f"\n=== {label}  ({s['task_runs']} task runs)")
        print(f"   success rate {100 * s['success_rate']:.0f}%  ({s['successes']}/{s['task_runs']})   solved by "
              + "  ".join(f"{k}: {100 * v:.0f}%" for k, v in s["solved_by"].items()))
        per_success = s["cost_per_successful_task"]
        print(f"   cost: total ${s['total_cost']:.5f}   per task ${s['cost_per_task']:.5f}   per successful task "
              + (f"${per_success:.5f}" if per_success else "n/a"))
        for k, a in s["per_attempt"].items():
            ratio = a["cost_vs_attempt_1"]
            print(f"      {k}: reached={a['reached']:3} succeeded={a['succeeded']:3} "
                  f"budget_stops={a['token_budget_stops']:2} no_budget_left={a['no_budget_left']:2} "
                  f"prompt_tokens={a['mean_prompt_tokens']:8.0f} cost=${a['mean_cost']:.5f} "
                  + (f"({ratio:.2f}x attempt 1)" if ratio is not None else ""))
        s["trajectories"] = group
        report[label] = s

    if len({tuple(s["tasks"]) for s in report.values()}) > 1:
        print("\nWARNING: the configurations were not run on the same tasks")

    # 4. save everything for results/
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nwritten:", out)
