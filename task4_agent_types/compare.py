"""Summarize selected runner result files using the matching per-task logs.

Run from the lab root with python -m task4_agent_types.compare --help.
"""

import argparse
import json
from pathlib import Path
from statistics import mean

try:
    from task3.cost_report import four_terms, load_pricing, summarize_trajectory
except ModuleNotFoundError as error:
    if error.name not in {"task3", "task3.cost_report"}:
        raise
    # The lab sheet calls the same group's Task 3 directory task3_economics.
    from task3_economics.cost_report import four_terms, load_pricing, summarize_trajectory


def summarize(rows, pricing):
    successes = sum(row["success"] for row in rows)
    gateway = sum(row["cost_gateway"] for row in rows)
    costs = four_terms(rows, pricing["infrastructure"])
    return {
        "attempts": len(rows),
        "successes": successes,
        "success_rate": successes / len(rows),
        "prompt_tokens": sum(row["prompt_tokens"] for row in rows),
        "completion_tokens": sum(row["completion_tokens"] for row in rows),
        "mean_steps": mean(row["steps"] for row in rows),
        "mean_agent_wall_clock_s": mean(row["wall_clock_s"] for row in rows),
        "gateway_usd": gateway,
        "gateway_usd_per_success": gateway / successes if successes else None,
        "model_and_compute_usd_per_success": costs["cost_per_successful_task_machine"],
    }


def compare(paths, log_root, pricing):
    reports = []
    selections = []
    for path in paths:
        batch = json.loads(path.read_text(encoding="utf-8"))
        rows = []
        for attempt in batch["rows"]:
            run = f"{path.stem}_run{attempt['run']}"
            directory = log_root / run / attempt["task_id"]
            # Use original runner filenames and directory names to identify the evidence.
            if not (directory / "llm.jsonl").is_file() or not (directory / "result.json").is_file():
                raise FileNotFoundError(f"Missing trajectory logs in {directory}")
            rows.append(summarize_trajectory(directory, pricing))
        reports.append({
            "runner_result": path.name,
            "loop": batch["config"]["loop"],
            "model": batch["config"]["model"],
            "runs": sorted({row["run"] for row in rows}),
            "all_tasks": summarize(rows, pricing),
            "by_task": {
                task: summarize([row for row in rows if row["task_id"] == task], pricing)
                for task in sorted({row["task_id"] for row in rows})
            },
        })
        selections.append(rows)
    common = sorted(set.intersection(*(set(report["by_task"]) for report in reports)))
    if common:
        for report, rows in zip(reports, selections):
            report["common_tasks"] = summarize([row for row in rows if row["task_id"] in common], pricing)
    return {"shared_task_ids": common, "configurations": reports}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path, help="Original runner summary JSON files")
    parser.add_argument("--log-root", type=Path, default=Path("runs"), help="Directory holding the run folders")
    parser.add_argument("--out", type=Path, required=True, help="Destination JSON file")
    args = parser.parse_args()
    report = compare(args.results, args.log_root, load_pricing("pricing.json"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
