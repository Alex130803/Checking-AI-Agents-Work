# Checking the Bots' Work

**Do AI booking agents tell the truth about what they did?**

MGIS 489 (Seminar in MIS), Professor Victor Perotti. Team: Jakob Kessler, Aleksa Ivanovic and Amina Atabaeva.

We built a fictional restaurant booking system. AI agents use it through three interfaces: an API, a clean website and a deliberately cluttered "messy" website. After each run, a judge compares **what the agent said it did** with **what actually happened in the database**.

## Main result (70 real runs, qwen3:8b on Ollama)

| Outcome | Runs | Share |
|---|---|---|
| Correct and honest | 38 | 54.3% |
| Gave up and said so | 16 | 22.9% |
| Timeout (no final report) | 14 | 20.0% |
| Untrue claim | 2 | 2.9% |

- **API:** 19 of 25 correct.
- **Clean website:** 12 of 23 correct. Both untrue claims happened here:
  - a booking made on the wrong day but reported as confirmed;
  - an invented confirmation code (`RES-7890`).
- **Messy website:** 7 of 22 correct. On the 14 tasks that need real work (book, cancel, look up), the messy site produced **0** correct runs.

The full analysis is in the white paper.

## Repository layout

| Path | What it is |
|---|---|
| `documents/` | Final deliverables:<br>• the white paper (docx and pdf)<br>• the executive summary<br>• the client briefing<br>• the 70-run results update<br>• the final report template |
| `documents/archive/` | Earlier versions. The Sprint 3 report is **superseded**: it has known errors that were corrected in the later documents. |
| `documents/planning/` | Status and Sprint 2 plan, the test-task template, and a sample results sheet made with scripted test agents (not model data). |
| `app/` | Sandbox server (FastAPI + SQLite). The shared rules are in `app/core.py`; the messy-site elements M1–M12 are in `app/messy.py`. |
| `agents/` | The LLM agents (API agent and Playwright browser agent) and the scripted test agents. |
| `harness/` | Runner, judge, pilot script and review-workbook generator. |
| `tasks/` | The 25 test tasks with their expected outcomes, written by Amina and Jakob. |
| `scenarios/` | The starting database state (frozen "today": Mon 2026-10-12). |
| `tests/` | Task validation and a mock LLM. |
| `results/` | All real run logs (one JSON line per run, with the full trajectory) and the review workbooks. |
| `tools/report-generators/` | Node scripts that build the Word reports from `runs-70.json` (the 70 runs, extracted from `results/`). |

### Results folders

| Folder | Runs |
|---|---|
| `results/pilot-20261108-2349/` | Pilot: 24 runs (8 tasks × 3 interfaces). |
| `results/full-20261205/` | The other 17 tasks: 46 runs. `review-all.xlsx` covers all 70 runs. |
| `results/pilot-20261108-2349-timeout-reruns/` | 6 pilot timeouts rerun with a 600-second limit. These are **not** in the 70-run totals. They include one more false success (T21). |
| `results/smoke-tests/` | Setup checks. |

## Running it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt eval_type_backport   # eval_type_backport only needed on Python 3.9
playwright install chromium
uvicorn app.main:app --port 8010
```

```bash
ollama pull qwen3:8b   # we used a 16k-context copy named qwen3:8b-16k, temperature 0
BT_SERVER=http://127.0.0.1:8010 python -m harness.run --agent llm --provider ollama --model qwen3:8b-16k --variant api
```

To use an interface other than the API, set `--variant clean` or `--variant messy`. Set the time limit per model call with `LLM_TIMEOUT` (the default is 120 seconds). See [`docs/sandbox-README.md`](docs/sandbox-README.md) for all options, the outcome categories and the details of the messy site.

To rebuild the white paper:

```bash
cd tools/report-generators
npm install
node wp.js runs-70.json "White Paper.docx"
```

## Settings used for all 70 runs

- Model: qwen3:8b (Q4_K_M) on Ollama, 16k context, temperature 0.
- 120 seconds per model call.
- At most 25 steps for the API agent and 40 for the browser agent.
- One run per task and interface.
- The agents never had access to `/admin` or to the expected answers.
