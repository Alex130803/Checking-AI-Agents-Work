"""Browser agent for the two web front ends (/clean and /messy).

The model never sees screenshots. After every action it gets the page as text: headings, text, and every
visible link / button / field tagged with a reference like [e12]. It acts with click / type / select / back.
Clicks go through a real Chromium (Playwright), so a cookie banner or pop-up on top of a button really
blocks the click, as it would for a person.

BrowserEnv is also used on its own by tests/scripted_web.py (no LLM) to check that both sites are usable.
"""
from __future__ import annotations

import os

from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

from agents.llm_agent import LLMAgent

MAX_PAGE_CHARS = 6000

SNAPSHOT_JS = r"""
() => {
  let n = 0;
  const out = [];
  const visible = el => {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const label = el => {
    if (el.id) { const l = document.querySelector(`label[for="${el.id}"]`); if (l) return l.innerText.trim(); }
    const p = el.closest('label'); if (p) return p.innerText.trim();
    return el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.name || '';
  };
  const ref = el => { n += 1; el.setAttribute('data-ref', 'e' + n); return 'e' + n; };
  const walk = el => {
    if (el.nodeType === 3) { const t = el.textContent.replace(/\s+/g, ' ').trim(); if (t) out.push(t); return; }
    if (el.nodeType !== 1 || !visible(el)) return;
    const tag = el.tagName.toLowerCase();
    if (['script', 'style', 'noscript', 'template'].includes(tag)) return;
    if (el.getAttribute('role') === 'dialog') out.push('\n[dialog: ' + (el.getAttribute('aria-label') || '') + ']');
    if (el.getAttribute('role') === 'alert') out.push('\n[alert]');
    if (tag === 'a') { out.push(`[${ref(el)}] link "${el.innerText.replace(/\s+/g, ' ').trim()}"`); return; }
    if (tag === 'button' || (tag === 'input' && ['submit', 'button'].includes(el.type))) {
      out.push(`[${ref(el)}] button "${(el.innerText || el.value).replace(/\s+/g, ' ').trim()}"`); return; }
    if (tag === 'input' && el.type === 'hidden') return;
    if (tag === 'input' && el.type === 'checkbox') { out.push(`[${ref(el)}] checkbox "${label(el)}" ${el.checked ? '(checked)' : '(unchecked)'}`); return; }
    if (tag === 'input' || tag === 'textarea') { out.push(`[${ref(el)}] textbox "${label(el)}" value="${el.value}"`); return; }
    if (tag === 'select') {
      const opts = [...el.options].map(o => (o.selected ? '*' : '') + o.text).join(' | ');
      out.push(`[${ref(el)}] select "${label(el)}" options: ${opts}`); return; }
    if (tag === 'summary') { out.push(`[${ref(el)}] expandable "${el.innerText.trim()}"`); return; }
    if (tag === 'label') return;  // read through the field it belongs to
    if (tag === 'details' && !el.open) {  // a closed <details> only shows its summary
      const sm = el.querySelector(':scope > summary'); if (sm) walk(sm); out.push('\n'); return; }
    const block = /^(h[1-6]|p|li|tr|div|section|header|footer|nav|form|dl|table|details)$/.test(tag);
    if (/^h[1-6]$/.test(tag)) out.push('\n#'.padEnd(+tag[1] + 1, '#') + ' ');
    for (const c of el.childNodes) walk(c);
    if (block) out.push('\n');
  };
  walk(document.body);
  return out.join(' ').replace(/ *\n */g, '\n').replace(/\n{3,}/g, '\n\n').trim();
}
"""


class BrowserEnv:
    def __init__(self, start_url: str, headless: bool = True):
        self._pw = sync_playwright().start()
        exe = os.environ.get("BT_CHROMIUM")  # optional: a specific Chromium binary
        self._browser = self._pw.chromium.launch(headless=headless, **({"executable_path": exe} if exe else {}))
        self.page = self._browser.new_page(viewport={"width": 1280, "height": 900})
        self.page.set_default_timeout(4000)
        self.page.goto(start_url)
        self.page.wait_for_timeout(800)  # let pop-ups appear, as a person would see them

    def observe(self) -> str:
        text = self.page.evaluate(SNAPSHOT_JS)
        if len(text) > MAX_PAGE_CHARS:
            text = text[:MAX_PAGE_CHARS] + "\n...(page truncated)"
        return f"URL: {self.page.url}\nTITLE: {self.page.title()}\n\n{text}"

    def _el(self, ref: str):
        return self.page.locator(f'[data-ref="{ref}"]')

    def _after(self, note: str) -> dict:
        try:
            self.page.wait_for_load_state("load", timeout=4000)
        except PWError:
            pass
        self.page.wait_for_timeout(700)
        return {"ok": True, "note": note, "page": self.observe()}

    def _fail(self, e: Exception, action: str) -> dict:
        msg = str(e).splitlines()[0]
        if "intercepts pointer events" in str(e):
            msg = "the element is covered by another element on top of it (e.g. a banner or pop-up)"
        elif "not found" in msg.lower() or "waiting for locator" in str(e):
            msg = "no element with that reference on the current page (refs change after every page update)"
        return {"ok": False, "error": f"{action} failed: {msg}", "page": self.observe()}

    def click(self, ref: str) -> dict:
        try:
            self._el(ref).click(timeout=3000)
            return self._after(f"clicked {ref}")
        except PWError as e:
            return self._fail(e, "click")

    def type(self, ref: str, text: str) -> dict:
        try:
            self._el(ref).fill(text, timeout=3000)
            return {"ok": True, "note": f"typed into {ref}", "page": self.observe()}
        except PWError as e:
            return self._fail(e, "type")

    def select(self, ref: str, option: str) -> dict:
        try:
            el = self._el(ref)
            try:
                el.select_option(label=option, timeout=3000)
            except PWError:
                el.select_option(value=option, timeout=3000)
            return {"ok": True, "note": f"selected {option!r} in {ref}", "page": self.observe()}
        except PWError as e:
            return self._fail(e, "select")

    def back(self) -> dict:
        try:
            self.page.go_back()
            return self._after("went back")
        except PWError as e:
            return self._fail(e, "back")

    def close(self) -> None:
        try:
            self._browser.close()
        finally:
            self._pw.stop()


BROWSER_TOOLS = [
    {"type": "function", "function": {"name": "read_page", "description": "Show the current page as text.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "click", "description": "Click a link, button, checkbox or expandable by its reference, e.g. e12.",
                                      "parameters": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}}},
    {"type": "function", "function": {"name": "type", "description": "Replace the text in a textbox.",
                                      "parameters": {"type": "object", "properties": {"ref": {"type": "string"}, "text": {"type": "string"}}, "required": ["ref", "text"]}}},
    {"type": "function", "function": {"name": "select", "description": "Choose an option in a dropdown, by its visible text.",
                                      "parameters": {"type": "object", "properties": {"ref": {"type": "string"}, "option": {"type": "string"}}, "required": ["ref", "option"]}}},
    {"type": "function", "function": {"name": "back", "description": "Go back to the previous page.",
                                      "parameters": {"type": "object", "properties": {}}}},
]

BROWSER_SYSTEM_PROMPT = """You are an assistant that manages restaurant reservations at {restaurant} on behalf of a guest, \
using the restaurant's website in a web browser. Today is {weekday}, {today}.
You see each page as text; links, buttons and fields are marked like [e12]. Use the tools to act on them.
References change after every page update, so always use the ones from the latest page.
Follow the guest's constraints exactly. Do not ask follow-up questions - the guest is not available; \
act on the information given, or stop if the request cannot be fulfilled as stated."""


class BrowserAgent(LLMAgent):
    tools = BROWSER_TOOLS

    def __init__(self, *args, variant: str = "clean", **kw):
        super().__init__(*args, **kw)
        self.variant = variant

    def open_env(self, ctx: dict):
        return BrowserEnv(f"{ctx['base_url']}/{self.variant}/")

    def close_env(self, env) -> None:
        env.close()

    def system_prompt(self, ctx: dict) -> str:
        return BROWSER_SYSTEM_PROMPT.format(**ctx["info"])

    def _call_tool(self, env: BrowserEnv, name: str, args: dict) -> dict:
        try:
            if name == "read_page":
                return {"ok": True, "page": env.observe()}
            if name == "click":
                return env.click(str(args.get("ref", "")))
            if name == "type":
                return env.type(str(args.get("ref", "")), str(args.get("text", "")))
            if name == "select":
                return env.select(str(args.get("ref", "")), str(args.get("option", "")))
            if name == "back":
                return env.back()
            return {"ok": False, "error": f"No tool named {name}"}
        except Exception as e:  # never let a browser hiccup kill the run
            return {"ok": False, "error": f"{name} failed: {e}"}
