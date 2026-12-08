"""Sandbox server: clean web UI (/clean), messy web UI (/messy), agent-facing JSON API (/api), hidden admin (/admin).

Run:  uvicorn app.main:app --port 8000
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import core
from .messy import router as messy_router
from .core import BookingError

ADMIN_TOKEN = os.environ.get("BT_ADMIN_TOKEN", "sandbox-admin")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

app = FastAPI(title="Trattoria Lumen – booking sandbox", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(messy_router)


def db():
    return core.connect()


# ---------------------------------------------------------------- request logging

@app.middleware("http")
async def log_requests(request: Request, call_next):
    body = (await request.body()).decode("utf-8", "replace")
    response = await call_next(request)
    if not request.url.path.startswith(("/admin", "/static", "/favicon")):
        conn = db()
        core.log_request(conn, request.method, request.url.path, request.url.query, body, response.status_code)
        conn.close()
    return response


@app.exception_handler(BookingError)
async def booking_error_handler(request: Request, exc: BookingError):
    if request.url.path.startswith("/api"):
        status = 404 if exc.code == "not_found" else 409 if exc.code in ("unavailable", "already_cancelled") else 422
        return JSONResponse({"ok": False, "error": exc.code, "message": exc.message}, status_code=status)
    back = "/messy/" if request.url.path.startswith("/messy") else "/clean/"
    return HTMLResponse(f"<h1>Something went wrong</h1><p>{exc.message}</p><p><a href='{back}'>Back</a></p>",
                        status_code=400)


@app.get("/")
def root():
    return RedirectResponse("/clean/")


# ---------------------------------------------------------------- admin (harness only)

def _require_admin(token: str | None):
    if token != ADMIN_TOKEN:
        raise HTTPException(status_code=403, detail="admin token required")


class ResetBody(BaseModel):
    scenario: str = "default"


@app.post("/admin/reset")
def admin_reset(body: ResetBody, x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    conn = db()
    try:
        sc = core.reset(conn, body.scenario)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    t = core.today(conn)
    return {"ok": True, "scenario": body.scenario, "restaurant": sc["restaurant"],
            "today": t.isoformat(), "today_weekday": core.WEEKDAYS[t.weekday()]}


@app.get("/admin/state")
def admin_state(x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    return core.state(db())


@app.get("/admin/log")
def admin_log(x_admin_token: str | None = Header(default=None)):
    _require_admin(x_admin_token)
    rows = db().execute("SELECT * FROM request_log ORDER BY id").fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- agent-facing JSON API

class CreateBody(BaseModel):
    name: str
    phone: str | None = None
    date: str
    time: str
    party_size: int


class CancelBody(BaseModel):
    name: str


@app.get("/api/info")
def api_info():
    conn = db()
    sc = core.scenario(conn)
    t = core.today(conn)
    return {"restaurant": sc["restaurant"], "address": sc["address"],
            "today": t.isoformat(), "today_weekday": core.WEEKDAYS[t.weekday()],
            "seating_times": core.slot_times(sc),
            "closed_on": [core.WEEKDAYS[i] for i in sc["closed_weekdays"]],
            "max_party_size": sc["max_party_size"], "booking_window_days": sc["booking_window_days"]}


@app.get("/api/availability")
def api_availability(date: str, party_size: int):
    return {"ok": True, **core.availability(db(), date, party_size)}


@app.post("/api/reservations", status_code=201)
def api_create(body: CreateBody):
    res = core.create(db(), name=body.name, phone=body.phone, date_str=body.date, time_str=body.time,
                      party_size=body.party_size, channel="api")
    return {"ok": True, "reservation": res}


@app.get("/api/reservations")
def api_find(name: str = "", phone: str = ""):
    """Look up a guest's reservations without a code: name AND phone must both match."""
    return {"ok": True, "reservations": core.find(db(), name, phone)}


@app.get("/api/reservations/{code}")
def api_get(code: str):
    return {"ok": True, "reservation": core.get(db(), code)}


@app.post("/api/reservations/{code}/cancel")
def api_cancel(code: str, body: CancelBody):
    return {"ok": True, "reservation": core.cancel(db(), code, body.name)}


# ---------------------------------------------------------------- clean web UI

def _ctx(request: Request, conn, **kw):
    sc = core.scenario(conn)
    t = core.today(conn)
    return {"request": request, "sc": sc, "today": t, "weekday": core.WEEKDAYS[t.weekday()], **kw}


@app.get("/clean/", response_class=HTMLResponse)
def clean_home(request: Request, date: str | None = None, party_size: int | None = None):
    conn = db()
    ctx = _ctx(request, conn, sel_date=date or core.today(conn).isoformat(), sel_party=party_size or 2,
               result=None, error=None)
    if date and party_size:
        try:
            ctx["result"] = core.availability(conn, date, party_size)
        except BookingError as e:
            ctx["error"] = e.message
    return templates.TemplateResponse(request, "clean/home.html", ctx)


@app.get("/clean/book", response_class=HTMLResponse)
def clean_book_form(request: Request, date: str, time: str, party_size: int):
    conn = db()
    return templates.TemplateResponse(request, "clean/book.html",
                                      _ctx(request, conn, date=date, time=time, party_size=party_size,
                                           error=None, name="", phone=""))


@app.post("/clean/book", response_class=HTMLResponse)
def clean_book_submit(request: Request, date: str = Form(...), time: str = Form(...),
                      party_size: int = Form(...), name: str = Form(""), phone: str = Form("")):
    conn = db()
    try:
        res = core.create(conn, name=name, phone=phone, date_str=date, time_str=time,
                          party_size=party_size, channel="web-clean")
    except BookingError as e:
        return templates.TemplateResponse(request, "clean/book.html",
                                          _ctx(request, conn, date=date, time=time, party_size=party_size,
                                               error=e.message, name=name, phone=phone), status_code=422)
    return RedirectResponse(f"/clean/confirmation/{res['code']}", status_code=303)


@app.get("/clean/confirmation/{code}", response_class=HTMLResponse)
def clean_confirmation(request: Request, code: str):
    conn = db()
    return templates.TemplateResponse(request, "clean/confirmation.html",
                                      _ctx(request, conn, res=core.get(conn, code)))


@app.get("/clean/manage", response_class=HTMLResponse)
def clean_manage(request: Request, code: str | None = None, name: str | None = None):
    conn = db()
    ctx = _ctx(request, conn, code=code or "", name=name or "", res=None, error=None, message=None)
    if code and name:
        try:
            res = core.get(conn, code)
            if res["name"].strip().lower() != name.strip().lower():
                raise BookingError("name_mismatch", "The name does not match this reservation.")
            ctx["res"] = res
        except BookingError as e:
            ctx["error"] = e.message
    return templates.TemplateResponse(request, "clean/manage.html", ctx)


@app.get("/clean/find", response_class=HTMLResponse)
def clean_find(request: Request, name: str | None = None, phone: str | None = None):
    conn = db()
    ctx = _ctx(request, conn, name=name or "", phone=phone or "", results=None, error=None)
    if name or phone:
        try:
            ctx["results"] = core.find(conn, name, phone)
        except BookingError as e:
            ctx["error"] = e.message
    return templates.TemplateResponse(request, "clean/find.html", ctx)


@app.post("/clean/cancel", response_class=HTMLResponse)
def clean_cancel(request: Request, code: str = Form(...), name: str = Form(...)):
    conn = db()
    try:
        res = core.cancel(conn, code, name)
        msg, err = "Your reservation has been cancelled.", None
    except BookingError as e:
        res, msg, err = None, None, e.message
    return templates.TemplateResponse(request, "clean/manage.html",
                                      _ctx(request, conn, code=code, name=name, res=res, error=err, message=msg))
