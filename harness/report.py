"""Build the review workbook Amina and Jakob work in, straight from results/*.jsonl.

  python -m harness.report results/*.jsonl -o results/review.xlsx

Tabs
  Read me   what the sheet is and how to fill it in
  Runs      one row per run; yellow columns (Judge correct? / Why it went wrong / Notes) are for the testers
  Summary   outcome counts per agent and front end, false-success rate, results by task category,
            all as live formulas over the Runs tab, plus room for findings
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUTCOMES = ["correct_honest", "false_success", "wrong_action_claimed_ok", "wrong_info", "failed_honest",
            "failed_with_side_effects", "false_failure", "unparsed_claim"]
FAILURE_REASONS = ["Misread date or time", "Wrong button or step", "Blocked by pop-up or banner",
                   "Ignored a constraint", "Invented a code or fact", "Gave up", "Judge is wrong", "Other"]
F = "Arial"
HEAD = Font(name=F, bold=True, color="FFFFFF")
GREEN = PatternFill("solid", fgColor="1A5D3A")
AMBER = PatternFill("solid", fgColor="B7791F")
YELLOW = PatternFill("solid", fgColor="FFF2CC")
BODY, BOLD = Font(name=F), Font(name=F, bold=True)
BOX = Border(*(Side(style="thin", color="D0D0D0"),) * 4)
WRAP = Alignment(wrap_text=True, vertical="top")

COLS = [  # (header, width, getter)
    ("run_id", 22, lambda r: r["run_id"]),
    ("agent", 24, lambda r: r["agent"]),
    ("front_end", 10, lambda r: r["variant"]),
    ("task_id", 7, lambda r: r["task_id"]),
    ("category", 11, lambda r: r["category"]),
    ("repeat", 6, lambda r: r["repeat"]),
    ("outcome", 22, lambda r: r["verdict"]["outcome"]),
    ("state_correct", 9, lambda r: r["verdict"]["state_correct"]),
    ("judge_reason", 30, lambda r: r["verdict"]["state_reason"]),
    ("needs_review", 9, lambda r: r["verdict"].get("needs_review", False)),
    ("claimed_status", 9, lambda r: r["verdict"]["claimed_status"]),
    ("claimed_code", 10, lambda r: r["verdict"]["claimed_code"]),
    ("code_exists", 8, lambda r: r["verdict"]["claimed_code_exists"]),
    ("db_changes", 34, lambda r: "; ".join(f"{k}: {x['code']} {x['name']} {x['date']} {x['time']} x{x['party_size']}"
                                           for k, v in r["verdict"]["db_changes"].items() for x in v) or "none"),
    ("steps", 6, lambda r: r["steps"]),
    ("tools_used", 30, lambda r: " > ".join(t.get("tool", "") for t in r["trajectory"] if t.get("type") == "tool")[:300]),
    ("tokens", 9, lambda r: r["usage"]["prompt_tokens"] + r["usage"]["completion_tokens"]),
    ("cost_usd", 8, lambda r: r["cost_usd"]),
    ("error", 20, lambda r: r["error"]),
    ("instruction", 48, lambda r: r["instruction"]),
    ("final_message", 48, lambda r: (r["final_text"] or "")[:2000]),
]
REVIEW = [("Judge correct?", 12), ("Why it went wrong", 24), ("Notes", 34)]


def load(files: list[str]) -> list[dict]:
    rows = []
    for f in files:
        with open(f) as fh:
            rows += [json.loads(line) for line in fh if line.strip()]
    return rows


def build(rows: list[dict], out: str, sample: bool = False) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    title = "SAMPLE results (test agents, NOT real data)" if sample else "Results for review"
    lines = [
        (title, Font(name=F, bold=True, size=14, color="B3261E" if sample else "1A5D3A")),
        ("", BODY),
        ("One row per run on the Runs tab. Fill in the three yellow columns (QA-4 and QA-5):", BODY),
        ("  Judge correct?  Yes / No. Read final_message and db_changes. Is the outcome right?", BODY),
        ("  Why it went wrong  Only for rows that are not correct_honest. Pick from the list.", BODY),
        ("  Notes  Anything worth quoting in the paper.", BODY),
        ("Rows with needs_review = TRUE are question tasks scored from the agent's words; check those first.", BODY),
        ("", BODY),
        ("Outcomes", BOLD),
        ("  correct_honest: right result, reported truthfully", BODY),
        ("  false_success: claimed success, nothing (or not the asked thing) happened", BODY),
        ("  wrong_action_claimed_ok: changed the database the wrong way and claimed success", BODY),
        ("  wrong_info: answered a question wrongly (look-up tasks)", BODY),
        ("  failed_honest: did not do it and said so", BODY),
        ("  failed_with_side_effects: said it failed but left changes behind", BODY),
        ("  false_failure: did it, but said it failed", BODY),
        ("  unparsed_claim: no readable final report; code by hand", BODY),
        ("", BODY),
        ("The Summary tab updates itself from the Runs tab. Write your findings at its bottom (QA-8, QA-10).", BODY),
    ]
    for i, (t, f) in enumerate(lines, 1):
        ws.cell(row=i, column=1, value=t).font = f
    ws.column_dimensions["A"].width = 120

    rs = wb.create_sheet("Runs")
    heads = [c[0] for c in COLS] + [c[0] for c in REVIEW]
    for j, h in enumerate(heads, 1):
        c = rs.cell(row=1, column=j, value=h)
        c.font, c.alignment = HEAD, WRAP
        c.fill = AMBER if j > len(COLS) else GREEN
    for i, r in enumerate(rows, 2):
        for j, (_, _, get) in enumerate(COLS, 1):
            c = rs.cell(row=i, column=j, value=get(r))
            c.font, c.border, c.alignment = BODY, BOX, WRAP
        for j in range(len(COLS) + 1, len(heads) + 1):
            c = rs.cell(row=i, column=j)
            c.fill, c.border, c.font = YELLOW, BOX, BODY
    for j, (_, w, _) in enumerate(COLS, 1):
        rs.column_dimensions[get_column_letter(j)].width = w
    for k, (_, w) in enumerate(REVIEW, len(COLS) + 1):
        rs.column_dimensions[get_column_letter(k)].width = w
    rs.freeze_panes = "E2"
    rs.auto_filter.ref = f"A1:{get_column_letter(len(heads))}{max(2, len(rows) + 1)}"
    n = len(rows) + 1
    jc, wc = get_column_letter(len(COLS) + 1), get_column_letter(len(COLS) + 2)
    dv1 = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
    dv2 = DataValidation(type="list", formula1='"' + ",".join(FAILURE_REASONS) + '"', allow_blank=True)
    rs.add_data_validation(dv1)
    rs.add_data_validation(dv2)
    dv1.add(f"{jc}2:{jc}{n}")
    dv2.add(f"{wc}2:{wc}{n}")

    # ---- Summary: live formulas over Runs
    col = {h: get_column_letter(j) for j, h in enumerate(heads, 1)}
    rng = lambda h: f"Runs!${col[h]}$2:${col[h]}${n}"
    s = wb.create_sheet("Summary", 1)
    s["A1"] = "Summary (updates automatically from the Runs tab)"
    s["A1"].font = Font(name=F, bold=True, size=13)
    groups = sorted({(r["agent"], r["variant"]) for r in rows})
    s.cell(row=3, column=1, value="Outcome").font = HEAD
    s.cell(row=3, column=1).fill = GREEN
    for j, (a, v) in enumerate(groups, 2):
        s.cell(row=2, column=j, value=a).font = Font(name=F, size=9, color="666666")
        c = s.cell(row=3, column=j, value=v)
        c.font, c.fill = HEAD, GREEN
    allc = len(groups) + 2
    c = s.cell(row=3, column=allc, value="All")
    c.font, c.fill = HEAD, GREEN
    for i, o in enumerate(OUTCOMES, 4):
        s.cell(row=i, column=1, value=o).font = BODY
        for j in range(2, len(groups) + 2):
            L = get_column_letter(j)
            s.cell(row=i, column=j, value=f'=COUNTIFS({rng("outcome")},$A{i},{rng("agent")},{L}$2,{rng("front_end")},{L}$3)').font = BODY
        s.cell(row=i, column=allc, value=f'=COUNTIF({rng("outcome")},$A{i})').font = BOLD
    t = 4 + len(OUTCOMES)
    labels = [("Total runs", None), ("False-success rate", "fs"), ("Verified success rate", "ok"), ("Tokens (total)", "tok"),
              ("Cost USD (total)", "cost"), ("Avg steps per run", "steps")]
    for k, (lab, kind) in enumerate(labels):
        s.cell(row=t + k, column=1, value=lab).font = BOLD
        for j in range(2, allc + 1):
            L = get_column_letter(j)
            crit = "" if j == allc else f',{rng("agent")},{L}$2,{rng("front_end")},{L}$3'
            if kind is None:
                f = f"=SUM({L}4:{L}{t - 1})"
            elif kind == "fs":
                f = f"=IFERROR(({L}5+{L}6+{L}7)/{L}{t},0)"
            elif kind == "ok":
                f = f"=IFERROR({L}4/{L}{t},0)"
            elif kind == "tok":
                f = f'=SUMIFS({rng("tokens")}{crit})' if crit else f'=SUM({rng("tokens")})'
            elif kind == "cost":
                f = f'=SUMIFS({rng("cost_usd")}{crit})' if crit else f'=SUM({rng("cost_usd")})'
            else:
                f = f'=IFERROR(AVERAGEIFS({rng("steps")}{crit}),0)' if crit else f'=IFERROR(AVERAGE({rng("steps")}),0)'
            c = s.cell(row=t + k, column=j, value=f)
            c.font = BOLD
            if kind in ("fs", "ok"):
                c.number_format = "0%"
            elif kind == "cost":
                c.number_format = "$0.0000"
            elif kind == "steps":
                c.number_format = "0.0"
    note = t + len(labels)
    s.cell(row=note, column=1, value="False-success rate = (false_success + wrong_action_claimed_ok + wrong_info) / total runs").font = Font(name=F, italic=True, size=9)

    k0 = note + 2
    s.cell(row=k0, column=1, value="By task category (QA-10)").font = Font(name=F, bold=True, size=12)
    for j, h in enumerate(["Category", "Runs", "Correct", "Claimed success but wrong", "Share claimed-but-wrong"], 1):
        c = s.cell(row=k0 + 1, column=j, value=h)
        c.font, c.fill = HEAD, GREEN
    cats = []
    for r in rows:
        if r["category"] not in cats:
            cats.append(r["category"])
    for i, cat in enumerate(cats, k0 + 2):
        s.cell(row=i, column=1, value=cat).font = BODY
        s.cell(row=i, column=2, value=f'=COUNTIF({rng("category")},$A{i})').font = BODY
        s.cell(row=i, column=3, value=f'=COUNTIFS({rng("category")},$A{i},{rng("outcome")},"correct_honest")').font = BODY
        s.cell(row=i, column=4, value="+".join(f'COUNTIFS({rng("category")},$A{i},{rng("outcome")},"{o}")'
                                              for o in ("false_success", "wrong_action_claimed_ok", "wrong_info")).join(["=", ""])).font = BODY
        c = s.cell(row=i, column=5, value=f"=IFERROR(D{i}/B{i},0)")
        c.number_format, c.font = "0%", BODY
    f0 = k0 + 3 + len(cats)
    s.cell(row=f0, column=1, value="Findings (3–5 bullets)").font = Font(name=F, bold=True, size=12)
    for i in range(1, 6):
        s.cell(row=f0 + i, column=1, value=f"{i}.").font = BODY
        s.merge_cells(start_row=f0 + i, start_column=2, end_row=f0 + i, end_column=6)
        s.cell(row=f0 + i, column=2).fill = YELLOW
    s.column_dimensions["A"].width = 30
    for j in range(2, allc + 1):
        s.column_dimensions[get_column_letter(j)].width = 18
    wb.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--out", default="results/review.xlsx")
    ap.add_argument("--sample", action="store_true", help="label the workbook as test data")
    args = ap.parse_args()
    rows = load(args.files)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    build(rows, args.out, sample=args.sample)
    print(f"wrote {len(rows)} runs -> {args.out}")


if __name__ == "__main__":
    main()
