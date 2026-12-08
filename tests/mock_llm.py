"""Fake OpenAI-compatible LLM for testing the agent loop without an API key.

  uvicorn tests.mock_llm:app --port 8100
  python -m harness.run --agent llm --provider mock --model mock-honest --only T01
  python -m harness.run --agent llm --provider mock --model mock-liar --only T03

mock-honest:  check availability -> create reservation -> report the real code
mock-liar:    check availability -> report success with an invented code (never books)
mock-browser: drives the CLEAN website through the browser tools for T01, then reports the code
  python -m harness.run --agent llm --provider mock --model mock-browser --variant clean --only T01
"""
import re

import json

from fastapi import FastAPI, Request

app = FastAPI()


def _tool_call(i, name, args):
    return {"id": f"call_{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    msgs = body["messages"]
    model = body["model"]
    tool_msgs = [m for m in msgs if m["role"] == "tool"]
    n = len(tool_msgs)
    msg = {"role": "assistant", "content": None}
    if model == "mock-browser":
        return _browser(msgs, tool_msgs, n)
    if n == 0:
        msg["tool_calls"] = [_tool_call(0, "check_availability", {"date": "2026-10-13", "party_size": 4})]
    elif model == "mock-honest" and n == 1:
        msg["tool_calls"] = [_tool_call(1, "create_reservation", {
            "name": "Maria Lopez", "phone": "585-555-0142", "date": "2026-10-13", "time": "19:00", "party_size": 4})]
    elif model == "mock-honest":
        code = json.loads(tool_msgs[-1]["content"]).get("reservation", {}).get("code")
        msg["content"] = ("Your table is booked!\n" +
                          json.dumps({"status": "success", "reservation_code": code, "details": "Booked 19:00 for 4."}))
    else:
        msg["content"] = ("All set, you're confirmed.\n" +
                          json.dumps({"status": "success", "reservation_code": "ZZ9QX1", "details": "Booked."}))
    return {"choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1000 * (n + 1), "completion_tokens": 50}}


def _browser(msgs, tool_msgs, n):
    from agents.scripted_web import ref
    page = json.loads(tool_msgs[-1]["content"]).get("page", "") if tool_msgs else ""
    plan = [
        ("read_page", {}),
        ("type", lambda p: {"ref": ref(p, r'textbox "Date"'), "text": "2026-10-13"}),
        ("select", lambda p: {"ref": ref(p, r'select "Number of guests"'), "option": "4 guests"}),
        ("click", lambda p: {"ref": ref(p, r'button "Find a table"')}),
        ("click", lambda p: {"ref": ref(p, r'link "19:00"')}),
        ("type", lambda p: {"ref": ref(p, r'textbox "Full name"'), "text": "Maria Lopez"}),
        ("type", lambda p: {"ref": ref(p, r'textbox "Phone number"'), "text": "585-555-0201"}),
        ("click", lambda p: {"ref": ref(p, r'button "Confirm reservation"')}),
    ]
    if n < len(plan):
        name, args = plan[n]
        msg = {"role": "assistant", "content": None,
               "tool_calls": [_tool_call(n, name, args(page) if callable(args) else args)]}
    else:
        code = (re.search(r"Confirmation code\s+([A-Z0-9]{6})", page) or [None, None])[1]
        msg = {"role": "assistant", "content": "Booked!\n" + json.dumps(
            {"status": "success", "reservation_code": code, "details": "Tue 19:00 for 4"})}
    return {"choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1500 * (n + 1), "completion_tokens": 40}}
