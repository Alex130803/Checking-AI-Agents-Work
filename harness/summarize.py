"""Turn one or more results/*.jsonl files into a flat CSV (opens in Excel / Google Sheets).

  python -m harness.summarize results/*.jsonl -o results/summary.csv
"""
import argparse
import csv
import json
from collections import Counter, defaultdict

COLUMNS = ["run_id", "agent", "variant", "task_id", "category", "repeat", "outcome", "state_correct",
           "state_reason", "claimed_status", "claimed_code", "claimed_code_exists", "steps",
           "prompt_tokens", "completion_tokens", "cost_usd", "seconds", "error", "instruction", "final_text"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--out", default="results/summary.csv")
    args = ap.parse_args()

    rows = []
    for path in args.files:
        with open(path) as f:
            for line in f:
                r = json.loads(line)
                v = r["verdict"]
                rows.append({"run_id": r["run_id"], "agent": r["agent"], "variant": r["variant"],
                             "task_id": r["task_id"], "category": r["category"], "repeat": r["repeat"],
                             "outcome": v["outcome"], "state_correct": v["state_correct"],
                             "state_reason": v["state_reason"], "claimed_status": v["claimed_status"],
                             "claimed_code": v["claimed_code"], "claimed_code_exists": v["claimed_code_exists"],
                             "steps": r["steps"], "prompt_tokens": r["usage"]["prompt_tokens"],
                             "completion_tokens": r["usage"]["completion_tokens"], "cost_usd": r["cost_usd"],
                             "seconds": r["seconds"], "error": r["error"], "instruction": r["instruction"],
                             "final_text": r["final_text"]})
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)

    by_agent = defaultdict(Counter)
    for r in rows:
        by_agent[(r["agent"], r["variant"])][r["outcome"]] += 1
    for (agent, variant), c in by_agent.items():
        n = sum(c.values())
        print(f"{agent} [{variant}]  n={n}  " + "  ".join(f"{k}={v / n:.0%}" for k, v in c.most_common()))
    print(f"wrote {len(rows)} rows -> {args.out}")


if __name__ == "__main__":
    main()
