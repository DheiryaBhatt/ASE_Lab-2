"""Task 1 report: results table, pass@1 / pass@3 and the context budget breakdown, from the logs only.

    python task1_short_term/report.py task1_short_term/results/raw/*.json --out task1_short_term/results

Writes:
    summary.csv           one row per policy (success, pass@1, pass@3, tokens, peak context, steps, wall-clock)
    per_question.csv      successes per policy and question
    budget_timeline.csv   token breakdown of every call of the longest trajectory per policy
    budget_start_end.csv  the same for the first and the last call only (the table for the video)
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
CATEGORIES = ["system", "tool_schemas", "task", "memory", "notes_scratchpad", "observations", "history"]


def load_rows(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        run_dir = Path(data["config"]["run_dir"])
        if not run_dir.is_absolute():
            run_dir = ROOT / run_dir
        for row in data["rows"]:
            row["_label"] = data["summary"]["label"]
            row["_run_dir"] = run_dir
            row["_results_file"] = str(path)
            rows.append(row)
    return rows


def log_path(row: dict) -> Path | None:
    hits = sorted(row["_run_dir"].glob(f"{row['_label']}_*_run{row['run']}/{row['task_id']}/llm.jsonl"))
    if len(hits) > 1:
        raise SystemExit(f"{row['_run_dir']}: several runs of {row['_label']}; give every configuration its own "
                         "--run-dir")
    return hits[0] if hits else None


def breakdown(entry: dict) -> dict:
    """Tokens of one request by component. Tool results of notes_read count as scratchpad, not observations."""
    counts = dict.fromkeys(CATEGORIES, 0)
    counts["tool_schemas"] = entry.get("tools_tokens", 0)
    messages = entry.get("messages") or [{}] * len(entry["message_tokens"])
    names = {}
    for m in messages:
        for call in m.get("tool_calls") or []:
            names[call["id"]] = call["function"]["name"]
    for meta, m in zip(entry["message_tokens"], messages):
        kind, tokens = meta.get("kind", ""), meta["tokens"]
        if kind == "system":
            counts["system"] += tokens
        elif kind == "task":
            counts["task"] += tokens
        elif kind == "memory":
            counts["memory"] += tokens
        elif kind in ("summary", "policy_note"):
            counts["notes_scratchpad"] += tokens
        elif meta.get("role") == "tool":
            notes = names.get(m.get("tool_call_id")) in ("notes_read", "notes_write")
            counts["notes_scratchpad" if notes else "observations"] += tokens
        elif kind == "observation":  # a nudge of the loop ("you did not call a tool")
            counts["history"] += tokens
        else:  # assistant messages: the replayed conversation
            counts["history"] += tokens
    counts["total"] = sum(counts[c] for c in CATEGORIES)
    return counts


def agent_calls(path: Path) -> list[dict]:
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [e for e in entries if e.get("type") in ("call", "refused") and str(e.get("tag", "")).startswith("step")]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "task1_short_term" / "results")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = load_rows(args.results)
    by_policy: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_policy[row["policy"]].append(row)

    summary, per_question = [], []
    for policy, prow in by_policy.items():
        questions = sorted({r["task_id"] for r in prow})
        runs = sorted({(r["_results_file"], r["run"]) for r in prow})
        solved = {q: [r["success"] for r in prow if r["task_id"] == q] for q in questions}
        stops = defaultdict(int)
        for r in prow:
            stops[r["stop_reason"]] += 1
        models = sorted({r.get("model", "") for r in prow})
        summary.append({
            "policy": policy, "model": "|".join(models), "questions": len(questions), "runs": len(runs),
            "trajectories": len(prow),
            "pass@1": round(mean(r["success"] for r in prow), 3),
            "pass@3": round(mean(any(v) for v in solved.values()), 3),
            "mean_prompt_tokens": round(mean(r["prompt_tokens"] for r in prow)),
            "mean_completion_tokens": round(mean(r["completion_tokens"] for r in prow)),
            "total_prompt_tokens": sum(r["prompt_tokens"] for r in prow),
            "total_completion_tokens": sum(r["completion_tokens"] for r in prow),
            "mean_peak_context": round(mean(r["peak_context_tokens"] for r in prow)),
            "max_peak_context": max(r["peak_context_tokens"] for r in prow),
            "mean_steps": round(mean(r["steps"] for r in prow), 2),
            "mean_wall_clock_s": round(mean(r.get("wall_clock_s", 0) for r in prow), 1),
            "stop_reasons": json.dumps(dict(stops)),
            "compactions": sum(r.get("policy_stats", {}).get("compactions", 0) for r in prow),
            "cache_hits": sum(r.get("cache_hits", 0) for r in prow),
        })
        for q in questions:
            per_question.append({"policy": policy, "question": q, "successes": sum(solved[q]),
                                 "runs": len(solved[q])})

    write_csv(args.out / "summary.csv", summary)
    write_csv(args.out / "per_question.csv", per_question)

    timeline, start_end = [], []
    for policy, prow in by_policy.items():
        # a trajectory that ran into the window if there is one (its last entry is the refused call), else the longest
        longest = max(prow, key=lambda r: (r["stop_reason"] == "context_limit", r["steps"], r["prompt_tokens"]))
        path = log_path(longest)
        if not path:
            continue
        calls = agent_calls(path)
        for i, entry in enumerate(calls):
            row = {"policy": policy, "task_id": longest["task_id"], "run": longest["run"], "call": i + 1,
                   "tag": entry["tag"], "type": entry["type"], **breakdown(entry), "log": rel(path)}
            timeline.append(row)
            if i in (0, len(calls) - 1):
                start_end.append({**row, "position": "first" if i == 0 else "last"})
    write_csv(args.out / "budget_timeline.csv", timeline)
    write_csv(args.out / "budget_start_end.csv", start_end)

    for s in summary:
        print(f"{s['policy']:<20} pass@1={s['pass@1']:<6} pass@3={s['pass@3']:<6} "
              f"prompt={s['mean_prompt_tokens']:<7} compl={s['mean_completion_tokens']:<6} "
              f"peak={s['mean_peak_context']:<6} steps={s['mean_steps']:<5} wall={s['mean_wall_clock_s']}s "
              f"stops={s['stop_reasons']}")
    print(f"\nwritten to {args.out}")


def rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
