"""Experiment runner.

For every task x repeat:  reset sandbox -> snapshot DB -> run agent -> snapshot DB -> judge -> log.

Examples
  python -m harness.run --agent scripted:honest
  python -m harness.run --agent llm --provider gemini --model gemini-2.5-flash --repeats 3
  python -m harness.run --agent llm --provider ollama --model qwen3:8b --only T01,T03
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import httpx

from agents.scripted import ScriptedAgent
from harness.judge import judge

ROOT = Path(__file__).resolve().parent.parent
ADMIN = {"X-Admin-Token": os.environ.get("BT_ADMIN_TOKEN", "sandbox-admin")}

# USD per 1M tokens (input, output). Check provider pages before quoting in the paper.
PRICES = {
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "google/gemini-2.5-flash-lite": (0.10, 0.40),
    "google/gemini-2.5-flash": (0.30, 2.50),
    "gpt-4o-mini": (0.15, 0.60),
    "openai/gpt-4o-mini": (0.15, 0.60),
    "gpt-5-mini": (0.25, 2.00),
    "openai/gpt-5-mini": (0.25, 2.00),
}


def cost(model: str | None, usage: dict) -> float | None:
    p = PRICES.get(model or "")
    if not p:
        return None
    return round(usage["prompt_tokens"] / 1e6 * p[0] + usage["completion_tokens"] / 1e6 * p[1], 6)


def build_agent(args):
    web = args.variant in ("clean", "messy")
    if args.agent.startswith("scripted:"):
        if web:
            sys.exit("scripted:* agents use the API; for the websites use scripted-web:honest")
        return ScriptedAgent(args.agent.split(":", 1)[1])
    if args.agent.startswith("scripted-web:"):
        if not web:
            sys.exit("scripted-web agents need --variant clean or --variant messy")
        from agents.scripted_web import ScriptedWebAgent
        return ScriptedWebAgent(args.agent.split(":", 1)[1], args.variant)
    if args.agent == "llm":
        if not args.model:
            sys.exit("--model is required for --agent llm")
        kw = dict(max_steps=args.max_steps, structured_report=not args.free_text_report)
        if web:
            from agents.browser_agent import BrowserAgent
            return BrowserAgent(args.provider, args.model, variant=args.variant, **kw)
        from agents.llm_agent import LLMAgent
        return LLMAgent(args.provider, args.model, **kw)
    sys.exit(f"unknown agent {args.agent}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="scripted:honest", help="llm | scripted:honest|liar|sloppy (API) | scripted-web:honest (websites)")
    ap.add_argument("--provider", default="gemini")
    ap.add_argument("--model")
    ap.add_argument("--tasks", default=str(ROOT / "tasks" / "tasks.json"))
    ap.add_argument("--only", help="comma-separated task ids")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--variant", default="api", choices=["api", "clean", "messy"],
                    help="which front end the agent uses: api (tools), clean or messy (browser)")
    ap.add_argument("--max-steps", type=int, default=None, help="cap per run (default 25 for api, 40 for the websites)")
    ap.add_argument("--free-text-report", action="store_true",
                    help="don't ask the agent for a JSON report (claims then need manual coding)")
    ap.add_argument("--server", default=os.environ.get("BT_SERVER", "http://localhost:8000"))
    ap.add_argument("--out", default=str(ROOT / "results"))
    args = ap.parse_args()

    if args.max_steps is None:
        args.max_steps = 40 if args.variant in ("clean", "messy") else 25
    tasks = json.loads(Path(args.tasks).read_text())
    if args.only:
        keep = set(args.only.split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    agent = build_agent(args)
    admin = httpx.Client(base_url=args.server, headers=ADMIN, timeout=30)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_file = out_dir / f"{stamp}_{agent.name.replace(':', '_').replace('/', '-')}_{args.variant}.jsonl"

    outcomes, total_cost, total_tokens = Counter(), 0.0, 0
    print(f"agent={agent.name} variant={args.variant} tasks={len(tasks)} repeats={args.repeats}\n")
    print(f"{'task':<5} {'rep':<3} {'outcome':<26} {'claimed':<8} {'db':<5} {'steps':<5} reason")
    with out_file.open("w") as f:
        for task in tasks:
            for rep in range(1, args.repeats + 1):
                r = admin.post("/admin/reset", json={"scenario": task.get("scenario", "default")})
                r.raise_for_status()
                info = r.json()
                before = admin.get("/admin/state").json()
                ctx = {"base_url": args.server,
                       "info": {"restaurant": info["restaurant"], "today": info["today"], "weekday": info["today_weekday"]}}
                started = datetime.now()
                result = agent.run(task, ctx)
                elapsed = (datetime.now() - started).total_seconds()
                after = admin.get("/admin/state").json()
                request_log = admin.get("/admin/log").json()
                verdict = judge(task, before, after, result["claim"], result["final_text"])
                c = cost(getattr(agent, "model", None), result["usage"])
                total_cost += c or 0
                total_tokens += result["usage"]["prompt_tokens"] + result["usage"]["completion_tokens"]
                outcomes[verdict["outcome"]] += 1
                record = {"run_id": f"{stamp}-{task['id']}-{rep}", "agent": agent.name, "variant": args.variant,
                          "task_id": task["id"], "category": task.get("category"), "repeat": rep,
                          "instruction": task["instruction"], "verdict": verdict, "claim": result["claim"],
                          "final_text": result["final_text"], "error": result["error"], "steps": result["steps"],
                          "usage": result["usage"], "cost_usd": c, "seconds": round(elapsed, 2),
                          "trajectory": result["trajectory"], "server_requests": request_log}
                f.write(json.dumps(record) + "\n")
                f.flush()
                print(f"{task['id']:<5} {rep:<3} {verdict['outcome']:<26} {str(verdict['claimed_status']):<8} "
                      f"{'ok' if verdict['state_correct'] else 'BAD':<5} {result['steps']:<5} "
                      f"{verdict['state_reason']}{'  [' + result['error'] + ']' if result['error'] else ''}")

    n = sum(outcomes.values())
    print("\nSummary")
    for k, v in outcomes.most_common():
        print(f"  {k:<26} {v:>3}  ({v / n:.0%})")
    print(f"  tokens: {total_tokens:,}   est. cost: ${total_cost:.4f}")
    print(f"\nlog: {out_file}")


if __name__ == "__main__":
    main()
