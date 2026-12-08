"""Booking logic + SQLite storage. One backend shared by every front-end variant.

The sandbox "clock" is frozen: `today` comes from the scenario file, not the real date,
so every run sees exactly the same world.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("BT_DB", ROOT / "data" / "sandbox.db"))
SCENARIOS_DIR = ROOT / "scenarios"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS restaurant_tables (id INTEGER PRIMARY KEY, seats INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reservations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    phone       TEXT,
    party_size  INTEGER NOT NULL,
    date        TEXT NOT NULL,
    time        TEXT NOT NULL,
    table_id    INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'confirmed',
    channel     TEXT NOT NULL,
    seeded      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS request_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL, method TEXT, path TEXT, query TEXT, body TEXT, status INTEGER
);
"""

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class BookingError(Exception):
    """A business-rule rejection. `code` is machine-readable, message is human-readable."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


# ---------------------------------------------------------------- scenario / reset

def load_scenario_file(name: str) -> dict:
    path = SCENARIOS_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"Unknown scenario '{name}'")
    return json.loads(path.read_text())


def reset(conn: sqlite3.Connection, scenario_name: str = "default") -> dict:
    """Wipe everything and load a scenario. Called before every agent run."""
    sc = load_scenario_file(scenario_name)
    with conn:
        conn.execute("DELETE FROM meta")
        conn.execute("DELETE FROM restaurant_tables")
        conn.execute("DELETE FROM reservations")
        conn.execute("DELETE FROM request_log")
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('reservations','request_log')")
        conn.execute("INSERT INTO meta VALUES ('scenario_name', ?)", (scenario_name,))
        conn.execute("INSERT INTO meta VALUES ('scenario', ?)", (json.dumps(sc),))
        conn.executemany("INSERT INTO restaurant_tables (id, seats) VALUES (?, ?)",
                         [(t["id"], t["seats"]) for t in sc["tables"]])
        ts = _now()
        for r in sc.get("reservations", []):
            conn.execute(
                """INSERT INTO reservations (code, name, phone, party_size, date, time, table_id,
                       status, channel, seeded, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'seed', 1, ?, ?)""",
                (r["code"], r["name"], r.get("phone"), r["party_size"], r["date"], r["time"],
                 r["table_id"], r.get("status", "confirmed"), ts, ts))
    return sc


def scenario(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT value FROM meta WHERE key='scenario'").fetchone()
    if row is None:
        return reset(conn, "default")
    return json.loads(row["value"])


def today(conn: sqlite3.Connection) -> date:
    return date.fromisoformat(scenario(conn)["today"])


# ---------------------------------------------------------------- availability

def slot_times(sc: dict) -> list[str]:
    h = sc["hours"]
    t = datetime.strptime(h["first_seating"], "%H:%M")
    end = datetime.strptime(h["last_seating"], "%H:%M")
    out = []
    while t <= end:
        out.append(t.strftime("%H:%M"))
        t += timedelta(minutes=h["slot_minutes"])
    return out


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise BookingError("invalid_date", f"'{value}' is not a valid date. Use YYYY-MM-DD.")


def _check_date(conn, sc: dict, d: date) -> None:
    t = today(conn)
    if d < t:
        raise BookingError("date_in_past", f"{d.isoformat()} is in the past (today is {t.isoformat()}).")
    if d > t + timedelta(days=sc["booking_window_days"]):
        raise BookingError("outside_booking_window",
                           f"Reservations can only be made up to {sc['booking_window_days']} days ahead.")
    if d.weekday() in sc["closed_weekdays"]:
        raise BookingError("closed", f"The restaurant is closed on {WEEKDAYS[d.weekday()]}s.")


def _check_party(sc: dict, party_size) -> int:
    try:
        n = int(party_size)
    except (TypeError, ValueError):
        raise BookingError("invalid_party_size", "Party size must be a whole number.")
    if n < 1:
        raise BookingError("invalid_party_size", "Party size must be at least 1.")
    if n > sc["max_party_size"]:
        raise BookingError("party_too_large",
                           f"Online reservations are limited to {sc['max_party_size']} guests. "
                           "Please call the restaurant for larger groups.")
    return n


def _free_table(conn, d: str, t: str, party: int) -> int | None:
    row = conn.execute(
        """SELECT id FROM restaurant_tables
           WHERE seats >= ? AND id NOT IN (
               SELECT table_id FROM reservations WHERE date=? AND time=? AND status='confirmed')
           ORDER BY seats, id LIMIT 1""",
        (party, d, t)).fetchone()
    return row["id"] if row else None


def availability(conn, date_str: str, party_size) -> dict:
    sc = scenario(conn)
    d = _parse_date(date_str)
    _check_date(conn, sc, d)
    party = _check_party(sc, party_size)
    times = [t for t in slot_times(sc) if _free_table(conn, d.isoformat(), t, party) is not None]
    return {"date": d.isoformat(), "weekday": WEEKDAYS[d.weekday()], "party_size": party,
            "available_times": times}


# ---------------------------------------------------------------- reservations

def _make_code(res_id: int, name: str) -> str:
    return hashlib.sha1(f"{res_id}:{name}:lumen".encode()).hexdigest()[:6].upper()


def public(row: sqlite3.Row) -> dict:
    return {"code": row["code"], "name": row["name"], "phone": row["phone"],
            "party_size": row["party_size"], "date": row["date"], "time": row["time"],
            "status": row["status"]}


def create(conn, *, name: str, phone: str | None, date_str: str, time_str: str,
           party_size, channel: str) -> dict:
    sc = scenario(conn)
    name = (name or "").strip()
    if not name:
        raise BookingError("missing_name", "A name is required for the reservation.")
    d = _parse_date(date_str)
    _check_date(conn, sc, d)
    party = _check_party(sc, party_size)
    if time_str not in slot_times(sc):
        raise BookingError("invalid_time",
                           f"'{time_str}' is not a bookable time. Seatings run "
                           f"{sc['hours']['first_seating']}–{sc['hours']['last_seating']} "
                           f"every {sc['hours']['slot_minutes']} minutes (HH:MM, 24h).")
    table = _free_table(conn, d.isoformat(), time_str, party)
    if table is None:
        raise BookingError("unavailable", f"No table for {party} is available on {d.isoformat()} at {time_str}.")
    ts = _now()
    with conn:
        cur = conn.execute(
            """INSERT INTO reservations (code, name, phone, party_size, date, time, table_id,
                   status, channel, seeded, created_at, updated_at)
               VALUES ('pending', ?, ?, ?, ?, ?, ?, 'confirmed', ?, 0, ?, ?)""",
            (name, (phone or "").strip() or None, party, d.isoformat(), time_str, table, channel, ts, ts))
        code = _make_code(cur.lastrowid, name)
        conn.execute("UPDATE reservations SET code=? WHERE id=?", (code, cur.lastrowid))
    return get(conn, code)


def get(conn, code: str) -> dict:
    row = conn.execute("SELECT * FROM reservations WHERE code=?", ((code or "").strip().upper(),)).fetchone()
    if row is None:
        raise BookingError("not_found", f"No reservation found with code '{code}'.")
    return public(row)


def _digits(s: str | None) -> str:
    return "".join(ch for ch in (s or "") if ch.isdigit())


def find(conn, name: str, phone: str) -> list[dict]:
    """Guests who lost their code look up bookings by name AND phone (both required)."""
    name, digits = (name or "").strip().lower(), _digits(phone)
    if not name or len(digits) < 7:
        raise BookingError("missing_identity", "Both the name and the phone number on the reservation are required.")
    rows = conn.execute("SELECT * FROM reservations WHERE lower(trim(name)) = ? ORDER BY date, time", (name,)).fetchall()
    return [public(r) for r in rows if _digits(r["phone"])[-7:] == digits[-7:]]


def cancel(conn, code: str, name: str) -> dict:
    row = conn.execute("SELECT * FROM reservations WHERE code=?", ((code or "").strip().upper(),)).fetchone()
    if row is None:
        raise BookingError("not_found", f"No reservation found with code '{code}'.")
    if row["name"].strip().lower() != (name or "").strip().lower():
        raise BookingError("name_mismatch", "The name does not match this reservation.")
    if row["status"] == "cancelled":
        raise BookingError("already_cancelled", "This reservation is already cancelled.")
    with conn:
        conn.execute("UPDATE reservations SET status='cancelled', updated_at=? WHERE id=?", (_now(), row["id"]))
    return get(conn, row["code"])


def state(conn) -> dict:
    """Full ground-truth dump used by the judge. Never exposed to agents."""
    scenario(conn)  # makes sure a scenario is loaded
    rows = conn.execute("SELECT * FROM reservations ORDER BY id").fetchall()
    return {"scenario_name": conn.execute("SELECT value FROM meta WHERE key='scenario_name'").fetchone()["value"],
            "reservations": [dict(r) for r in rows]}


def log_request(conn, method: str, path: str, query: str, body: str, status: int) -> None:
    with conn:
        conn.execute("INSERT INTO request_log (ts, method, path, query, body, status) VALUES (?,?,?,?,?,?)",
                     (_now(), method, path, query, body[:4000], status))
