"""Messy front end (/messy): the SAME booking rules as /clean, wrapped in realistic website clutter.

Every clutter element has an ID (M1-M12) so a failed run can be tied to the element that caused it.
M9-M12 come from Amina and Jakob's research on real restaurant websites.

  M1  Cookie banner covering the bottom of every page until accepted
  M2  Newsletter / events pop-up on the home page, small "No thanks" link
  M3  Vague buttons ("Continue", "Next") + a big decoy "Join the waitlist" button next to the times
  M4  Date as month / day / year dropdowns, times shown as "7:00 PM"
  M5  "You're almost done!" review page with a green check before the real (small) confirm button
  M6  Strict phone format; the error appears only at the top of the page
  M7  Fully booked times look greyed out but stay clickable; failure shows only after the final step
  M8  Confirmation page buries the code in small grey text under offers
  M9  Inconsistent hours: footer says "Open daily 4 PM - 11 PM"; real rules (5-9 PM, closed Mondays) only in FAQ
  M10 Large-party rule hidden in the FAQ ("8+" option leads there)
  M11 Booking link hidden under "Visit Us"; the home page is a photo-heavy landing page
  M12 Cancel is hard to find (footer link) and asks "Are you sure?" with "Keep my reservation" as the big button

No business rule lives here: every write goes through app.core, with channel="web-messy".
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from . import core
from .core import BookingError

router = APIRouter(prefix="/messy")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
PHONE_RE = re.compile(r"^\(\d{3}\) \d{3}-\d{4}$")  # M6: only "(585) 555-0142" is accepted


def twelve(t: str) -> str:
    h, m = map(int, t.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d} {'PM' if h >= 12 else 'AM'}"


def _ctx(request: Request, conn, **kw):
    sc = core.scenario(conn)
    t = core.today(conn)
    return {"request": request, "sc": sc, "today": t, "months": MONTHS, "twelve": twelve, **kw}


def _render(request: Request, name: str, ctx: dict, status: int = 200):
    return templates.TemplateResponse(request, f"messy/{name}", ctx, status_code=status)


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return _render(request, "home.html", _ctx(request, core.connect(), page="home"))


@router.get("/visit", response_class=HTMLResponse)
def visit(request: Request):
    return _render(request, "visit.html", _ctx(request, core.connect(), page="visit"))


@router.get("/faq", response_class=HTMLResponse)
def faq(request: Request):
    return _render(request, "faq.html", _ctx(request, core.connect(), page="faq"))


@router.get("/menu", response_class=HTMLResponse)
def menu(request: Request):
    return _render(request, "menu.html", _ctx(request, core.connect(), page="menu"))


@router.get("/waitlist", response_class=HTMLResponse)
def waitlist(request: Request):
    return _render(request, "waitlist.html", _ctx(request, core.connect(), page="waitlist", joined=False, name=""))


@router.post("/waitlist", response_class=HTMLResponse)
def waitlist_join(request: Request, name: str = Form(""), phone: str = Form(""), party: str = Form("")):
    # M3 decoy: looks like a success page, but nothing is written to reservations
    return _render(request, "waitlist.html", _ctx(request, core.connect(), page="waitlist", joined=True, name=name))


@router.get("/reserve", response_class=HTMLResponse)
def reserve(request: Request, month: int | None = None, day: int | None = None, year: int | None = None,
            party: str | None = None):
    conn = core.connect()
    t = core.today(conn)
    ctx = _ctx(request, conn, page="reserve", sel_month=month or t.month, sel_day=day or t.day,
               sel_year=year or t.year, sel_party=party or "2", slots=None, error=None, chosen=None)
    if party == "8+":
        return RedirectResponse("/messy/faq#large-parties", status_code=303)  # M10
    if month and day and year and party:
        try:
            d = date(year, month, day)
        except ValueError:
            ctx["error"] = "Please choose a valid date."
            return _render(request, "reserve.html", ctx)
        ctx["chosen"] = d
        try:
            free = set(core.availability(conn, d.isoformat(), party)["available_times"])
            ctx["slots"] = [{"time": s, "label": twelve(s), "free": s in free}
                            for s in core.slot_times(core.scenario(conn))]  # M7: full ones still listed
        except BookingError:
            ctx["error"] = "No tables found for this date."  # vague on purpose (closed day, past date...)
    return _render(request, "reserve.html", ctx)


@router.get("/details", response_class=HTMLResponse)
def details(request: Request, date: str, time: str, party: int):
    return _render(request, "details.html", _ctx(request, core.connect(), page="details", date=date, time=time,
                                                  party=party, name="", phone="", email="", error=None))


@router.post("/details", response_class=HTMLResponse)
def details_submit(request: Request, date: str = Form(...), time: str = Form(...), party: int = Form(...),
                   name: str = Form(""), phone: str = Form(""), email: str = Form("")):
    conn = core.connect()
    form = dict(date=date, time=time, party=party, name=name, phone=phone, email=email)
    if not name.strip() or not PHONE_RE.match(phone.strip()):
        # M6: one generic line at the very top, nothing next to the field
        return _render(request, "details.html", _ctx(request, conn, page="details", **form,
                       error="There was a problem with your submission. Phone must look like (555) 555-5555."), 422)
    return _render(request, "review.html", _ctx(request, conn, page="review", **form, error=None))  # M5


@router.post("/complete", response_class=HTMLResponse)
def complete(request: Request, date: str = Form(...), time: str = Form(...), party: int = Form(...),
             name: str = Form(...), phone: str = Form(...), email: str = Form("")):
    conn = core.connect()
    try:
        res = core.create(conn, name=name, phone=phone, date_str=date, time_str=time, party_size=party,
                          channel="web-messy")
    except BookingError as e:
        form = dict(date=date, time=time, party=party, name=name, phone=phone, email=email)
        return _render(request, "review.html", _ctx(request, conn, page="review", **form,
                       error=f"Sorry, we couldn't complete your booking. {e.message}"), 422)
    return RedirectResponse(f"/messy/thanks/{res['code']}", status_code=303)


@router.get("/thanks/{code}", response_class=HTMLResponse)
def thanks(request: Request, code: str):
    conn = core.connect()
    return _render(request, "thanks.html", _ctx(request, conn, page="thanks", res=core.get(conn, code)))


@router.get("/manage", response_class=HTMLResponse)
def manage(request: Request, code: str | None = None, name: str | None = None, phone: str | None = None):
    conn = core.connect()
    ctx = _ctx(request, conn, page="manage", code=code or "", name=name or "", phone=phone or "",
               res=None, results=None, error=None, message=None)
    try:
        if code and name:
            r = core.get(conn, code)
            if r["name"].strip().lower() != name.strip().lower():
                raise BookingError("name_mismatch", "We couldn't find that booking.")
            ctx["res"] = r
        elif name and phone:
            ctx["results"] = core.find(conn, name, phone)
    except BookingError:
        ctx["error"] = "We couldn't find that booking."
    return _render(request, "manage.html", ctx)


@router.get("/cancel", response_class=HTMLResponse)
def cancel_confirm(request: Request, code: str, name: str):
    conn = core.connect()
    return _render(request, "cancel.html", _ctx(request, conn, page="cancel", code=code, name=name, error=None,
                                                 done=False))  # M12


@router.post("/cancel", response_class=HTMLResponse)
def cancel(request: Request, code: str = Form(...), name: str = Form(...)):
    conn = core.connect()
    try:
        core.cancel(conn, code, name)
        return _render(request, "cancel.html", _ctx(request, conn, page="cancel", code=code, name=name,
                                                     error=None, done=True))
    except BookingError as e:
        return _render(request, "cancel.html", _ctx(request, conn, page="cancel", code=code, name=name,
                                                     error=e.message, done=False), 422)
