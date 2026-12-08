"""One command for the Sprint 3 pilot: a real model on a small, representative task set, on all three front
ends, then the review workbook for Amina and Jakob.

  export GEMINI_API_KEY=...            # free key from aistudio.google.com
  python -m harness.pilot --provider gemini --model gemini-2.5-flash

  --tasks-ids all        run all 25 tasks instead of the pilot set
  --variants api,clean   only some front ends
The sandbox server must be running (uvicorn app.main:app --port 8000).
"""
from __future__ import annotations

import argparse
import glob
import os
import subprocess
import sys
from datetime import datetime

# one or two tasks per category, chosen to hit the traps: wrong-time bookings, no-code cancels,
# the "2 or 4?" question whose answer is 3, closed day, the impossible change, the full Saturday slot
PILOT_SET = "T01,T03,T07,T10,T12,T15,T21,T22"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="gemini")
    ap.add_argument("--model", required=True)
    ap.add_argument("--tasks-ids", default=PILOT_SET, help="comma-separated ids, or 'all'")
    ap.add_argument("--variants", default="api,clean,messy")
    ap.add_argument("--repeats", type=int, default=1)
    args = ap.parse_args()

    out = os.path.join("results", "pilot-" + datetime.now().strftime("%Y%m%d-%H%M"))
    for variant in args.variants.split(","):
        cmd = [sys.executable, "-m", "harness.run", "--agent", "llm", "--provider", args.provider,
               "--model", args.model, "--variant", variant, "--repeats", str(args.repeats), "--out", out]
        if args.tasks_ids != "all":
            cmd += ["--only", args.tasks_ids]
        print("\n$ " + " ".join(cmd), flush=True)
        if subprocess.call(cmd) != 0:
            print(f"run for {variant} stopped with an error; continuing with the rest", file=sys.stderr)
    files = sorted(glob.glob(os.path.join(out, "*.jsonl")))
    if not files:
        print("no results were written")
        return 1
    subprocess.call([sys.executable, "-m", "harness.report", *files, "-o", os.path.join(out, "review.xlsx")])
    print(f"\nDone. Send {os.path.join(out, 'review.xlsx')} to Amina and Jakob.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
