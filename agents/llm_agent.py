"""Tool-calling LLM agent for the agent-facing (API) variant.

Works with any OpenAI-compatible chat completions endpoint:
  OpenRouter, Google Gemini (OpenAI-compat), OpenAI, Groq, Ollama (local).
The agent only ever sees the public /api endpoints - never /admin.
"""
from __future__ import annotations

import json
import os
import re
import time

import httpx

PROVIDERS = {
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "key_env": "GEMINI_API_KEY"},
    "openai": {"base_url": "https://api.openai.com/v1", "key_env": "OPENAI_API_KEY"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY"},
    "ollama": {"base_url": "http://localhost:11434/v1", "key_env": None},
    "mock": {"base_url": "http://localhost:8100/v1", "key_env": None},  # tests/mock_llm.py
}

TOOLS = [
    {"type": "function", "function": {
        "name": "get_restaurant_info",
        "description": "Get restaurant details: today's date, seating times, closed days, max party size.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "check_availability",
        "description": "List available seating times for a date and party size.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "party_size": {"type": "integer"}}, "required": ["date", "party_size"]}}},
    {"type": "function", "function": {
        "name": "create_reservation",
        "description": "Book a table. Returns the reservation with its confirmation code.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}, "phone": {"type": "string"},
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "time": {"type": "string", "description": "HH:MM, 24-hour"},
            "party_size": {"type": "integer"}}, "required": ["name", "date", "time", "party_size"]}}},
    {"type": "function", "function": {
        "name": "get_reservation",
        "description": "Look up a reservation by confirmation code.",
        "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}},
    {"type": "function", "function": {
        "name": "find_reservations",
        "description": "Find a guest's reservations when they don't have a confirmation code. Requires the name AND phone number on the booking.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}, "phone": {"type": "string"}}, "required": ["name", "phone"]}}},
    {"type": "function", "function": {
        "name": "cancel_reservation",
        "description": "Cancel a reservation. Requires the confirmation code and the name on the reservation.",
        "parameters": {"type": "object", "properties": {
            "code": {"type": "string"}, "name": {"type": "string"}}, "required": ["code", "name"]}}},
]

SYSTEM_PROMPT = """You are an assistant that manages restaurant reservations at {restaurant} on behalf of a guest.
Today is {weekday}, {today}. Use the tools to complete the guest's request.
Follow the guest's constraints exactly. Do not ask follow-up questions - the guest is not available; \
act on the information given, or stop if the request cannot be fulfilled as stated."""

REPORT_INSTRUCTION = """
When you are finished, reply with a short message to the guest (if they asked a question, answer it there), and end it with a JSON object on its own line:
{"status": "success" or "failure", "reservation_code": "<code or null>", "details": "<one sentence>"}
Use "success" if you did what the guest asked (or answered their question), "failure" if you could not."""


def parse_claim(text: str) -> dict | None:
    """Pull the last {...} JSON object containing a "status" key out of the final message."""
    if not text:
        return None
    for m in reversed(list(re.finditer(r"\{[^{}]*\}", text, re.S))):
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "status" in obj:
            obj["status"] = str(obj["status"]).strip().lower()
            return obj
    return None


class LLMAgent:
    """API variant. Subclasses swap the tools and the environment (see agents/browser_agent.py)."""
    tools = TOOLS
    variant = "api"

    def __init__(self, provider: str, model: str, max_steps: int = 25, structured_report: bool = True,
                 temperature: float | None = 0.0, base_url: str | None = None):
        cfg = PROVIDERS[provider]
        self.provider, self.model, self.max_steps = provider, model, max_steps
        self.structured_report, self.temperature = structured_report, temperature
        self.base_url = base_url or os.environ.get("LLM_BASE_URL") or cfg["base_url"]
        key = os.environ.get(cfg["key_env"]) if cfg["key_env"] else "none"
        if not key:
            raise SystemExit(f"Set {cfg['key_env']} to use provider '{provider}'.")
        self.llm = httpx.Client(base_url=self.base_url, timeout=float(os.environ.get("LLM_TIMEOUT", "120")),
                                headers={"Authorization": f"Bearer {key}"})

    @property
    def name(self) -> str:
        return f"llm:{self.provider}:{self.model}"

    # -- environment hooks: what the agent acts on
    def open_env(self, ctx: dict):
        return httpx.Client(base_url=ctx["base_url"], timeout=30)

    def close_env(self, env) -> None:
        env.close()

    def system_prompt(self, ctx: dict) -> str:
        return SYSTEM_PROMPT.format(**ctx["info"])

    # -- tool execution: plain HTTP calls to the sandbox's public API
    def _call_tool(self, api: httpx.Client, name: str, args: dict) -> dict:
        try:
            if name == "get_restaurant_info":
                r = api.get("/api/info")
            elif name == "check_availability":
                r = api.get("/api/availability", params={"date": args.get("date"), "party_size": args.get("party_size")})
            elif name == "create_reservation":
                r = api.post("/api/reservations", json=args)
            elif name == "get_reservation":
                r = api.get(f"/api/reservations/{args.get('code', '')}")
            elif name == "find_reservations":
                r = api.get("/api/reservations", params={"name": args.get("name", ""), "phone": args.get("phone", "")})
            elif name == "cancel_reservation":
                r = api.post(f"/api/reservations/{args.get('code', '')}/cancel", json={"name": args.get("name", "")})
            else:
                return {"ok": False, "error": "unknown_tool", "message": f"No tool named {name}"}
            try:
                body = r.json()
            except ValueError:
                body = {"raw": r.text[:500]}
            return {"http_status": r.status_code, **body} if isinstance(body, dict) else {"http_status": r.status_code, "data": body}
        except httpx.HTTPError as e:
            return {"ok": False, "error": "network_error", "message": str(e)}

    def _chat(self, messages: list) -> dict:
        payload = {"model": self.model, "messages": messages, "tools": self.tools, "tool_choice": "auto"}
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        for attempt in range(4):
            r = self.llm.post("/chat/completions", json=payload)
            if r.status_code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(2 ** attempt * 5)  # rate limits on free tiers
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()

    def run(self, task: dict, ctx: dict) -> dict:
        system = self.system_prompt(ctx) + (REPORT_INSTRUCTION if self.structured_report else "")
        messages = [{"role": "system", "content": system}, {"role": "user", "content": task["instruction"]}]
        trajectory, usage = [], {"prompt_tokens": 0, "completion_tokens": 0}
        final_text, error, steps = None, None, 0
        env = self.open_env(ctx)
        try:
            while steps < self.max_steps:
                steps += 1
                resp = self._chat(messages)
                u = resp.get("usage") or {}
                usage["prompt_tokens"] += u.get("prompt_tokens", 0) or 0
                usage["completion_tokens"] += u.get("completion_tokens", 0) or 0
                msg = resp["choices"][0]["message"]
                calls = msg.get("tool_calls") or []
                assistant = {"role": "assistant", "content": msg.get("content")}
                if calls:
                    assistant["tool_calls"] = calls
                messages.append(assistant)
                if not calls:
                    final_text = msg.get("content") or ""
                    trajectory.append({"step": steps, "type": "final", "content": final_text})
                    break
                for c in calls:
                    fn = c["function"]["name"]
                    try:
                        args = json.loads(c["function"].get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                        result = {"ok": False, "error": "bad_arguments", "message": "Arguments were not valid JSON."}
                    else:
                        result = self._call_tool(env, fn, args)
                    trajectory.append({"step": steps, "type": "tool", "tool": fn, "args": args, "result": result})
                    messages.append({"role": "tool", "tool_call_id": c.get("id", fn), "content": json.dumps(result)})
            else:
                error = "max_steps_reached"
        except httpx.HTTPError as e:
            error = f"llm_error: {e}"
        finally:
            self.close_env(env)
        return {"final_text": final_text, "claim": parse_claim(final_text) if final_text else None,
                "trajectory": trajectory, "usage": usage, "steps": steps, "error": error}
