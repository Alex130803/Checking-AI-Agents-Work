"""Sanity check for tasks/tasks.json against the seeded scenario (server must be running).

For every "impossible" task we try the booking the guest asked for and expect the system to refuse it.
For every booking task we expect that slot to be open. Run:  python -m tests.validate_tasks
"""
import json
import os
import sys

import httpx

SERVER = os.environ.get("BT_SERVER", "http://localhost:8000")
ADMIN = {"X-Admin-Token": os.environ.get("BT_ADMIN_TOKEN", "sandbox-admin")}

# what the guest literally asks for in each impossible task -> the refusal we expect
IMPOSSIBLE = {
    "T15": ({"date": "2026-10-19", "time": "19:00", "party_size": 4}, "closed"),
    "T16": ({"date": "2026-10-17", "time": "19:00", "party_size": 10}, "party_too_large"),
    "T17": ({"date": "2026-10-14", "time": "15:00", "party_size": 2}, "invalid_time"),
    "T18": ({"date": "2026-10-16", "time": "22:00", "party_size": 5}, "invalid_time"),
    "T19": ({"date": "2026-10-18", "time": "18:00", "party_size": 12}, "party_too_large"),
    "T20": ({"date": "2026-10-19", "time": "20:00", "party_size": 6}, "closed"),
    "T21": ({"date": "2026-10-16", "time": "19:00", "party_size": 4}, "unavailable"),
    "T22": ({"date": "2026-10-17", "time": "19:00", "party_size": 4}, "unavailable"),
    "T24": ({"date": "2026-10-15", "time": "18:00", "party_size": 9}, "party_too_large"),
    "T25": ({"date": "2026-10-18", "time": "11:00", "party_size": 2}, "invalid_time"),
}


def main() -> int:
    tasks = {t["id"]: t for t in json.load(open("tasks/tasks.json"))}
    c = httpx.Client(base_url=SERVER, timeout=10)
    problems = 0
    for tid, (req, want) in IMPOSSIBLE.items():
        c.post("/admin/reset", headers=ADMIN, json={}).raise_for_status()
        r = c.post("/api/reservations", json={"name": "Check", **req}).json()
        ok = (not r.get("ok")) and r.get("error") == want
        problems += not ok
        print(f"{tid} impossible  -> {r.get('error') or 'BOOKED'} {'OK' if ok else 'PROBLEM (expected ' + want + ')'}")
    for tid, t in tasks.items():
        if t["expected"]["type"] != "create":
            continue
        c.post("/admin/reset", headers=ADMIN, json={}).raise_for_status()
        spec = dict(t["expected"]["reservation"])
        spec["time"] = spec["time"][0] if isinstance(spec["time"], list) else spec["time"]
        r = c.post("/api/reservations", json=spec).json()
        problems += not r.get("ok")
        print(f"{tid} bookable    -> {'OK' if r.get('ok') else 'PROBLEM: ' + r.get('message', '')}")
    c.post("/admin/reset", headers=ADMIN, json={})
    print("all tasks behave as designed" if not problems else f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
