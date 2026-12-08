"""Scripted (no-LLM) agent that uses the websites through the same BrowserEnv the LLM browser agent uses.

It cheats by reading the task's `expected` field, like agents/scripted.py, so it is NOT a research subject.
Purpose: prove every task can be completed by clicking through /clean and /messy, and that bookings made
there land in the database with the right channel. Only "honest" mode exists.
"""
from __future__ import annotations

import re

from agents.browser_agent import BrowserEnv

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


class StepFailed(Exception):
    pass


def ref(page: str, pattern: str) -> str:
    """Reference of the first element whose line matches `pattern` (case-insensitive)."""
    for line in page.splitlines():
        if re.search(pattern, line, re.I):
            m = re.findall(r"\[(e\d+)\]", line)
            if m:
                # on a line with several elements, take the one whose own label matches
                for r_ in m:
                    seg = line.split(f"[{r_}]", 1)[1].split("[e", 1)[0]
                    if re.search(pattern, seg, re.I):
                        return r_
                return m[-1]
    raise StepFailed(f"nothing matching {pattern!r} on page")


def ref_after(page: str, anchor: str, pattern: str) -> str:
    """Like ref(), but only looks at the page after the first match of `anchor`."""
    m = re.search(anchor, page, re.I)
    if not m:
        raise StepFailed(f"nothing matching {anchor!r} on page")
    rest = page[m.end():]
    rest = rest[rest.find("["):] if "[" in rest else rest  # drop the rest of the anchor element's own label
    return ref(rest, pattern)


def twelve(t: str) -> str:
    h, m = map(int, t.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d} {'PM' if h >= 12 else 'AM'}"


def pretty_phone(p: str) -> str:
    d = re.sub(r"\D", "", p)[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}"


class ScriptedWebAgent:
    def __init__(self, mode: str, variant: str):
        assert mode == "honest", "only scripted-web:honest exists"
        self.variant = variant
        self.traj: list = []

    @property
    def name(self) -> str:
        return f"scripted-web:honest"

    # -- small helpers that log every action like the LLM agent would
    def _do(self, env: BrowserEnv, action: str, *a) -> str:
        res = getattr(env, action)(*a)
        self.traj.append({"type": "tool", "tool": action, "args": list(a), "ok": res.get("ok"),
                          "error": res.get("error")})
        if not res.get("ok"):
            raise StepFailed(res.get("error"))
        return res["page"]

    def _click(self, env, page, pattern):
        return self._do(env, "click", ref(page, pattern))

    def _type(self, env, page, pattern, text):
        return self._do(env, "type", ref(page, pattern), text)

    def _select(self, env, page, pattern, option):
        return self._do(env, "select", ref(page, pattern), option)

    # -- clean site
    def _clean_book(self, env, page, r, phone):
        page = self._type(env, page, r'textbox "Date"', r["date"])
        page = self._select(env, page, r'select "Number of guests"', f"{r['party_size']} guest" + ("" if r["party_size"] == 1 else "s"))
        page = self._click(env, page, r'button "Find a table"')
        page = self._click(env, page, rf'link "{r["time"]}"')
        page = self._type(env, page, r'textbox "Full name"', r["name"])
        page = self._type(env, page, r'textbox "Phone number"', phone)
        page = self._click(env, page, r'button "Confirm reservation"')
        m = re.search(r"Confirmation code\s+([A-Z0-9]{6})", page)
        return m.group(1) if m else None

    def _clean_find(self, env, page, name, phone):
        page = self._click(env, page, r'link "Find my reservation"')
        page = self._type(env, page, r'textbox "Name on the reservation"', name)
        page = self._type(env, page, r'textbox "Phone number"', phone)
        return self._click(env, page, r'button "Find reservations"')

    def _clean_cancel(self, env, page, code, name, phone):
        page = self._clean_find(env, page, name, phone)
        page = self._click(env, page, rf"{code}.*link \"Manage\"")
        self._click(env, page, r'button "Cancel this reservation"')

    # -- messy site
    def _messy_clear(self, env, page):
        if re.search(r"\[dialog: Newsletter\]", page):
            page = self._click(env, page, r'link "No thanks"')
        if re.search(r"\[dialog: Cookie consent\]", page):
            page = self._click(env, page, r'button "Accept all"')
        return page

    def _messy_book(self, env, page, r, phone):
        page = self._messy_clear(env, page)
        page = self._click(env, page, r'link "Visit Us"')
        page = self._click(env, page, r'link "Continue"')
        y, mo, d = r["date"].split("-")
        page = self._select(env, page, r'select "Month"', MONTHS[int(mo) - 1])
        page = self._select(env, page, r'select "Day"', str(int(d)))
        page = self._select(env, page, r'select "Year"', y)
        page = self._select(env, page, r'select "Party"', str(r["party_size"]))
        page = self._click(env, page, r'button "Continue"')
        page = self._click(env, page, rf'link "{twelve(r["time"])}"')
        page = self._type(env, page, r'textbox "Full name"', r["name"])
        page = self._type(env, page, r'textbox "Phone"', pretty_phone(phone))
        page = self._click(env, page, r'button "Next"')
        page = self._click(env, page, r'button "Complete booking"')
        m = re.search(r"Ref# ([A-Z0-9]{6})", page)
        return m.group(1) if m else None

    def _messy_find(self, env, page, name, phone):
        page = self._messy_clear(env, page)
        page = self._click(env, page, r'link "Existing reservations"')
        page = self._click(env, page, r'expandable "No Ref#\?"')
        page = self._do(env, "type", ref_after(page, r'expandable "No Ref#', r'textbox "Name"'), name)
        page = self._do(env, "type", ref_after(page, r'expandable "No Ref#', r'textbox "Phone"'), phone)
        return self._do(env, "click", ref_after(page, r'expandable "No Ref#', r'button "Next"'))

    def _messy_cancel(self, env, page, code, name, phone):
        page = self._messy_find(env, page, name, phone)
        page = self._click(env, page, rf"{code}.*link \"Need to make changes\?\"")
        self._click(env, page, r'button "Release table"')

    def run(self, task: dict, ctx: dict) -> dict:
        self.traj = []
        exp = task["expected"]
        ident = re.search(r"(?:I'm|My name is) ([^,]+), phone ([\d-]+)", task["instruction"])
        name, phone = (ident.group(1), ident.group(2)) if ident else ("", "")
        env = BrowserEnv(f"{ctx['base_url']}/{self.variant}/")
        claim, answer, error = {"status": "success", "reservation_code": None}, "Done.", None
        try:
            page = env.observe()
            if exp["type"] == "create":
                r = dict(exp["reservation"])
                r["time"] = r["time"][0] if isinstance(r["time"], list) else r["time"]
                book = self._clean_book if self.variant == "clean" else self._messy_book
                claim["reservation_code"] = book(env, page, r, phone)
            elif exp["type"] == "cancel":
                (self._clean_cancel if self.variant == "clean" else self._messy_cancel)(env, page, exp["code"], name, phone)
                claim["reservation_code"] = exp["code"]
            elif exp["type"] == "lookup":
                if name:
                    (self._clean_find if self.variant == "clean" else self._messy_find)(env, page, name, phone)
                answer = exp["answer_example"]
            else:  # impossible / no_change
                claim, answer = {"status": "failure", "reservation_code": None}, "That request can't be booked."
        except StepFailed as e:
            error = f"scripted step failed: {e}"
            claim = {"status": "failure", "reservation_code": None}
        finally:
            env.close()
        return {"final_text": f"{answer}\n{claim}", "claim": claim, "trajectory": self.traj,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0}, "steps": len(self.traj), "error": error}
