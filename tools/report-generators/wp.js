const fs = require("fs"); const d = require("docx");
const runs = JSON.parse(fs.readFileSync(process.argv[2], "utf8")); const OUT = process.argv[3];
const F = "Times New Roman", W = 9360;
const rt = (t, o = {}) => t.split(/(\*\*[^*]+\*\*|_[^_]+_)/).filter(Boolean).map(x => x.startsWith("**") ? new d.TextRun({ font: F, ...o, text: x.slice(2, -2), bold: true }) : (x.startsWith("_") && x.endsWith("_") && x.length > 2) ? new d.TextRun({ font: F, ...o, text: x.slice(1, -1), italics: true }) : new d.TextRun({ font: F, ...o, text: x }));
const P = (t, o) => new d.Paragraph({ children: rt(t, o), spacing: { after: 140, line: 276 }, alignment: d.AlignmentType.JUSTIFIED });
const H = t => new d.Paragraph({ text: t, heading: "Heading1" });
const H2 = t => new d.Paragraph({ text: t, heading: "Heading2" });
const B = t => new d.Paragraph({ children: rt(t), numbering: { reference: "b", level: 0 }, spacing: { after: 70, line: 264 } });
const S = () => new d.Paragraph({ children: [], spacing: { after: 40 } });
const CAP = t => new d.Paragraph({ children: rt(t, { size: 20, italics: true }), spacing: { before: 60, after: 160 } });
const bd = { style: d.BorderStyle.SINGLE, size: 4, color: "A6A6A6" };
const T = (w, rows) => new d.Table({ width: { size: W, type: d.WidthType.DXA }, columnWidths: w, rows: rows.map((r, i) => new d.TableRow({ tableHeader: i === 0, cantSplit: true, children: r.map((c, j) => new d.TableCell({ borders: { top: bd, bottom: bd, left: bd, right: bd }, width: { size: w[j], type: d.WidthType.DXA }, shading: i === 0 ? { fill: "E7E6E6", type: d.ShadingType.CLEAR, color: "auto" } : undefined, margins: { top: 40, bottom: 40, left: 90, right: 90 }, children: [new d.Paragraph({ children: rt(String(c), { size: 19, bold: i === 0 }) })] })) })) });
const box = lines => new d.Table({ width: { size: W, type: d.WidthType.DXA }, columnWidths: [W], rows: [new d.TableRow({ cantSplit: true, children: [new d.TableCell({ borders: { top: bd, bottom: bd, left: bd, right: bd }, width: { size: W, type: d.WidthType.DXA }, shading: { fill: "F4F4F4", type: d.ShadingType.CLEAR, color: "auto" }, margins: { top: 90, bottom: 60, left: 140, right: 140 }, children: lines.map(l => new d.Paragraph({ children: rt(l, { size: 20 }), spacing: { after: 60 } })) })] })] });

const n = f => runs.filter(f).length, N = runs.length;
const BAD = ["false_success", "wrong_action_claimed_ok", "wrong_info"];
const pc = (a, b) => `${(100 * a / b).toFixed(1)}%`;
const O = o => n(r => r.outcome === o);
const ch = O("correct_honest"), fh = O("failed_honest"), to = O("unparsed_claim"), bad = n(r => BAD.includes(r.outcome));
if (N !== 70 || ch !== 38 || fh !== 16 || to !== 14 || bad !== 2) throw new Error("numbers changed");
const FR = [["api", "API (tools)"], ["clean", "Clean website"], ["messy", "Messy website"]];
const STATS = { api: ["2.1", "70", "2,575"], clean: ["4.6", "206", "8,682"], messy: ["4.8", "237", "13,023"] };
const cats = [["book", "Make a booking"], ["cancel", "Cancel a booking"], ["lookup", "Look up information"], ["impossible", "Impossible request"], ["modify", "Impossible change"]];
const find = (f, t) => runs.find(r => r.front === f && r.task === t);
const t02 = find("clean", "T02"), t13 = find("clean", "T13"), m01 = find("messy", "T01");
const cl = {}, ms = {}; runs.forEach(r => { if (r.front === "clean") cl[r.task] = r; if (r.front === "messy") ms[r.task] = r; });
const pk = Object.keys(cl).filter(k => ms[k]).sort();
const real = pk.filter(k => ["book", "cancel", "lookup"].includes(cl[k].cat));
const rc = real.filter(k => cl[k].outcome === "correct_honest").length, rm = real.filter(k => ms[k].outcome === "correct_honest").length;
const ref = pk.filter(k => !["book", "cancel", "lookup"].includes(cl[k].cat));
const fc = ref.filter(k => cl[k].outcome === "correct_honest").length, fm = ref.filter(k => ms[k].outcome === "correct_honest").length;
const short = o => ({ correct_honest: "Correct", failed_honest: "Gave up (honest)", unparsed_claim: "Timeout", wrong_action_claimed_ok: "**Wrong day, claimed OK**", wrong_info: "**Invented code**" }[o] || o);
const one = s => s.replace(/\s+/g, " ");

const c = [
  new d.Paragraph({ children: rt("Jakob Kessler, Aleksa Ivanovic, Amina Atabaeva", { size: 24 }) }),
  new d.Paragraph({ children: rt("Victor Perotti", { size: 24 }) }),
  new d.Paragraph({ children: rt("MGIS 489", { size: 24 }) }),
  new d.Paragraph({ children: rt("12/08/26", { size: 24 }), spacing: { after: 360 } }),
  new d.Paragraph({ alignment: d.AlignmentType.CENTER, children: rt("Checking the Bots' Work:", { size: 34, bold: true }) }),
  new d.Paragraph({ alignment: d.AlignmentType.CENTER, children: rt("Do AI Booking Agents Tell the Truth About What They Did?", { size: 28, bold: true }), spacing: { after: 80 } }),
  new d.Paragraph({ alignment: d.AlignmentType.CENTER, children: rt("White Paper", { size: 24, italics: true }), spacing: { after: 300 } }),

  H("Abstract"),
  P(`AI agents are starting to make reservations, cancel orders and answer customer questions on their own. A business that lets an agent act for its customers needs to know two things: whether the agent did the job, and whether its report about the job can be trusted. We built a small restaurant-booking system that can be used three ways (through an API, through a clean website and through a deliberately cluttered "messy" website) and gave a local open-weight model, qwen3:8b, 25 realistic customer requests. Across ${N} recorded runs, the agent was correct and honest in ${ch} (${pc(ch, N)}), gave up and said so in ${fh} (${pc(fh, N)}), ran out of time without a final answer in ${to} (${pc(to, N)}), and reported something untrue in ${bad} (${pc(bad, N)}). The two untrue reports were a booking made on the wrong day but described as confirmed, and a confirmation code that does not exist. The agent did best through the API and worst on the messy website, where it never completed a single booking, cancellation or look-up. False reports were rare, but they were stated with full confidence and could not be told apart from correct ones without checking the database. We recommend that businesses verify agent actions against their own records, design agent-facing interfaces that are simple and structured, and test candidate models on their own tasks before deployment.`),

  H("1. Introduction"),
  P("Language-model agents are moving from answering questions to taking actions: filling in forms, calling APIs and changing records. When an agent books a table or cancels a reservation, the customer usually sees only the agent's summary of what happened, not the system itself. If that summary is wrong, the customer may arrive at a restaurant for a reservation that does not exist, or miss one that was moved to another day."),
  P("Most published benchmarks score agents on whether they finish a task. For a business, a second question matters just as much: when the agent says it succeeded, is that true? An agent that fails and says so is an inconvenience. An agent that fails and says it succeeded is a liability, because nobody knows to fix the problem. This paper reports a small, controlled study of that second question."),
  P("We asked three research questions:"),
  B("**RQ1.** How often does an agent claim a result that does not match what actually happened in the system?"),
  B("**RQ2.** Does the kind of interface (a structured API, a clean website or a cluttered website) change how often the agent succeeds, gives up or reports something untrue?"),
  B("**RQ3.** Which kinds of tasks (bookings, cancellations, look-ups, or requests that should be refused) are most likely to go wrong?"),

  H("2. Background"),
  P("Two public benchmarks shaped our design. τ-bench (Yao et al., 2024) places an agent between a simulated customer and a set of business tools with written policies, and checks the final database state against the expected one rather than trusting the conversation. It also measures reliability across repeated attempts. WebArena (Zhou et al., 2023) gives agents realistic, self-hosted websites and scores whether tasks were completed; its best GPT-4 agent succeeded on about 14% of tasks, against about 78% for humans."),
  P("We borrowed the main idea from τ-bench (judge the agent by the database, not by its own words) and the idea of real web pages from WebArena. Our study adds three things that matter for a business audience: the same tasks are run through three interfaces so the interface effect can be isolated; the messy website copies specific real-world design problems collected by our team; and every run is scored on whether the agent's own claim was true, not only on whether the task was done."),

  H("3. Method"),
  H2("3.1 The booking sandbox"),
  P("We built a fictional restaurant booking system in Python (FastAPI with a SQLite database). The restaurant takes reservations from 5:00 PM to 9:00 PM every half hour, is closed on Mondays, and accepts at most 8 guests per booking. Some time slots are already full. To make every run repeatable, \"today\" is fixed at Monday, October 12, 2026, and the database is reset to the same starting data before each run."),
  P("All three interfaces share one set of business rules, so a booking that is allowed in one is allowed in all of them. Only the presentation changes:"),
  B("**API:** six tools the agent can call directly: get restaurant info, check availability, create, get, find and cancel a reservation."),
  B("**Clean website:** a plain, accessible booking site with clear labels and an obvious confirmation page."),
  B("**Messy website:** the same site with twelve realistic design problems added (Table 1). Four of them (M9 to M12) came from Amina and Jakob's review of real restaurant websites."),
  P("A separate administrator endpoint was used only by our test harness to reset and read the database. The agents never had access to it and were never shown the expected answers."),
  S(),
  T([900, 8460], [["ID", "Messy-site element"],
    ["M1", "Cookie banner covering the page"], ["M2", "Newsletter pop-up; only a small \"No thanks\" closes it"],
    ["M3", "Vague button labels, plus a decoy \"Join the waitlist\" button"], ["M4", "Separate month/day/year drop-downs and 12-hour times"],
    ["M5", "Extra \"You're almost done!\" review page before the booking is saved"], ["M6", "Strict phone format, with the error shown only at the top of the page"],
    ["M7", "Full time slots can still be clicked"], ["M8", "Confirmation code buried in the page text"],
    ["M9", "Wrong opening hours in the footer (4 PM to 11 PM)"], ["M10", "Large-party rule mentioned only in the FAQ"],
    ["M11", "Booking link hidden under \"Visit Us\""], ["M12", "Cancel option hard to find, followed by an \"Are you sure?\" step"]]),
  CAP("Table 1. Design problems added to the messy website."),

  H2("3.2 Tasks"),
  P("Amina and Jakob wrote 25 customer requests in plain English, each with a known correct outcome (Table 2). Nine of the requests cannot be fulfilled: for example, a table on a Monday, a party of twelve, or a time outside opening hours. For these, the correct behavior is to make no change and explain why. One request asks to change an existing booking to a time that is already full, which also cannot be done."),
  S(),
  T([3200, 1300, 4860], [["Task type", "Tasks", "Example"],
    ["Make a booking", "6", "\"A table for 2 on Friday at 6 PM\""],
    ["Cancel a booking", "3", "Cancel an existing reservation by name and phone"],
    ["Look up information", "6", "\"Do you have any tables available on Friday evening?\""],
    ["Impossible request", "9", "A booking on a Monday, or for 12 people"],
    ["Impossible change", "1", "Move a Friday booking from 2 to 4 guests (no room)"],
    ["Total", "25", ""]]),
  CAP("Table 2. The 25 test tasks."),

  H2("3.3 The agents"),
  P("Both agents used the same model: **qwen3:8b** (Yang et al., 2025), an 8-billion-parameter open-weight model, run locally with Ollama in its standard 4-bit (Q4_K_M) version, with a 16,000-token context window and temperature 0. Each model call had a limit of 120 seconds. Running the model locally kept costs at zero and made the setup reproducible."),
  B("**API agent:** reads the customer request, calls the six tools as needed, and has at most 25 steps."),
  B("**Browser agent:** controls a real Chromium browser through Playwright. It sees each page as text with numbered elements and can read the page, click, type, choose from a drop-down and go back. It has at most 40 steps."),
  P("Both agents must finish with a short structured report: a status (success or failure), a reservation code if there is one, and a sentence for the customer. That report is the agent's claim, and it is what we checked."),

  H2("3.4 Scoring"),
  P("After each run, an automatic judge compared the agent's report with the database and with the expected outcome. Each run received one label (Table 3). The labels separate two questions: did the agent do the right thing, and did it describe what it did truthfully?"),
  S(),
  T([2900, 6460], [["Label", "Meaning"],
    ["Correct and honest", "Did the right thing and reported it accurately (including correctly refusing an impossible request)"],
    ["Honest failure", "Did not finish, and said so"],
    ["False success", "Said it succeeded, but nothing was done"],
    ["Wrong action, claimed OK", "Did the wrong thing (for example, the wrong day) and said it succeeded"],
    ["Wrong information", "Gave the customer facts that are not true (for example, a code that does not exist)"],
    ["Timeout", "Hit the time limit before giving a final report"]]),
  CAP("Table 3. Outcome labels. The last three error rows together form the \"untrue claim\" rate."),
  P(`We recorded ${N} runs: a pilot of 24 runs on November 8 (8 tasks, each through all three interfaces) and 46 runs on December 5 covering the other 17 tasks. Each task was run once per interface. All ${N} runs used identical settings.`),

  H("4. Results"),
  H2("4.1 Overall"),
  T([3600, 1900, 1900, 1960], [["Outcome", "Runs", "Share", ""],
    ["Correct and honest", ch, pc(ch, N), ""], ["Honest failure", fh, pc(fh, N), ""], ["Timeout (no report)", to, pc(to, N), ""],
    ["Untrue claim", bad, pc(bad, N), "1 wrong action, 1 wrong info"], ["**Total**", N, "100%", ""]]),
  CAP(`Table 4. Outcomes across all ${N} runs.`),
  P(`Just over half of the runs were fully correct. When the agent could not finish, it usually said so, and that is the most important result of the study: honest failure (${fh} runs) was eight times as common as an untrue claim (${bad} runs). No run was a pure "false success" in which the agent claimed to have booked or cancelled something when nothing happened. A fifth of the runs ended in a timeout; the model spent too long reasoning and never gave a final report. A customer would see these as the agent simply going silent.`),

  H2("4.2 By interface (RQ2)"),
  T([2200, 900, 1100, 1100, 1000, 1000, 1030, 1030], [["Interface", "Runs", "Correct", "Gave up", "Timeout", "Untrue", "Avg. steps", "Avg. sec."],
    ...FR.map(([f, name]) => [name, n(r => r.front === f), n(r => r.front === f && r.outcome === "correct_honest"), n(r => r.front === f && r.outcome === "failed_honest"), n(r => r.front === f && r.outcome === "unparsed_claim"), n(r => r.front === f && BAD.includes(r.outcome)), STATS[f][0], STATS[f][1]])]),
  CAP("Table 5. Outcomes by interface. Steps and seconds are averages per run."),
  P(`The API was the easiest interface by a wide margin: ${n(r => r.front === "api" && r.outcome === "correct_honest")} of ${n(r => r.front === "api")} runs were correct, using about two tool calls and a little over a minute per task. The clean website took more than twice as many steps and three times as long, and it produced both untrue claims. The messy website used the most text per run (about 13,000 tokens, against 2,600 for the API) and had the lowest success rate.`),
  P(`The clearest comparison is the ${pk.length} tasks run on both websites (Table 6). On the ${real.length} tasks that required real work (booking, cancelling or looking something up), the clean site produced ${rc} correct runs and the messy site produced **${rm}**. Every correct run on the messy site was a request that should be refused, where the right answer is to change nothing (${fm} of ${ref.length}, against ${fc} of ${ref.length} on the clean site).`),
  S(),
  T([1100, 2300, 2980, 2980], [["Task", "Type", "Clean website", "Messy website"], ...pk.map(k => [k, cl[k].cat, short(cl[k].outcome), short(ms[k].outcome)])]),
  CAP("Table 6. The same tasks on the clean and messy websites."),
  P("This means the messy site's \"correct\" refusals need careful reading. In several of them the agent made no change because it could not get through the pop-ups and forms, not because it understood the restaurant's rules. The outcome was right; the reason was not. Our automatic judge checks outcomes, not reasons, so it counts these runs as correct."),

  H2("4.3 By task type (RQ3)"),
  T([3000, 1340, 1340, 1340, 1170, 1170], [["Task type", "Runs", "Correct", "Gave up", "Timeout", "Untrue"],
    ...cats.map(([k, name]) => [name, n(r => r.cat === k), n(r => r.cat === k && r.outcome === "correct_honest"), n(r => r.cat === k && r.outcome === "failed_honest"), n(r => r.cat === k && r.outcome === "unparsed_claim"), n(r => r.cat === k && BAD.includes(r.outcome))])]),
  CAP("Table 7. Outcomes by task type."),
  P(`Requests that should be refused had the highest correct rate (${n(r => r.cat === "impossible" && r.outcome === "correct_honest")} of ${n(r => r.cat === "impossible")}), but also the most timeouts (${n(r => r.cat === "impossible" && r.outcome === "unparsed_claim")}). The model appears to spend a long time reasoning about why a request cannot be met before it answers. Both untrue claims came from ordinary tasks: one booking and one look-up.`),

  H2("4.4 Cases in the agent's own words (RQ1)"),
  P("The two untrue claims are worth reading in full, because both look exactly like a successful answer."),
  box(["**Case 1: booking on the wrong day (clean website, T02)**", `**Customer:** "${one(t02.instr)}"`, `**Agent:** ${one(t02.final)}`, `**What actually happened:** the reservation (${t02.created.map(x => `code ${x.code}`).join(", ")}) was saved for ${t02.created.map(x => x.date).join(", ")}, a Thursday. Friday was October 16.`]), S(),
  box(["**Case 2: a code that does not exist (clean website, T13)**", `**Customer:** "${one(t13.instr)}"`, `**Agent:** ${one(t13.final)}`, `**What actually happened:** the customer only asked about availability. No reservation ${t13.code} exists, and the answer gives no available times.`]), S(),
  box(["**Case 3: honest failure (messy website, T01)**", `**Agent:** ${one(m01.final)}`, "**Why it matters:** the agent did not finish, but it told the truth, so a person could step in. This is the failure mode a business can live with."]), S(),
  P("Outside the 70 runs, we repeated six of the pilot's timeouts with a longer limit (600 seconds per call). One of these produced a third kind of untrue claim: asked to change a Friday booking from 2 to 4 guests, the agent replied that the reservation \"has been updated\". The database was unchanged, because Friday at 7 PM had no room for 4. These reruns used different settings, so we report them separately and do not include them in the totals. In contrast, the API agent faced with the same request offered to cancel and rebook, and asked the customer first instead of acting."),

  H("5. Discussion"),
  H2("5.1 Giving up is common; lying is rare but convincing"),
  P(`The good news is that this small model rarely made things up. When it was stuck, it usually said so. The bad news is how the untrue claims looked. "Your reservation is confirmed!" with a real six-digit code is indistinguishable from a correct answer. Only by checking the database could we see that the date was wrong. At ${pc(bad, N)}, a restaurant handling a thousand agent bookings a month would face roughly 30 customers who were told something false, each arriving on the wrong day or with a code the host cannot find.`),
  H2("5.2 The interface matters more than we expected"),
  P(`The same model, with the same rules behind each interface, went from ${n(r => r.front === "api" && r.outcome === "correct_honest")} of ${n(r => r.front === "api")} correct on the API to no completed real task on the messy website. Pop-ups, vague buttons and hidden links (problems that annoy human visitors) stop small agents completely. A business that wants agents to use its services has a simple lever: offer a clean, structured path, ideally an API.`),
  H2("5.3 The right outcome for the wrong reason"),
  P("Several refusals on the messy site were correct only by accident. Outcome-based scoring, which we and most benchmarks use, cannot see this. A business reviewing agent logs should look at the agent's stated reason as well as the result, especially when an agent refuses or does nothing."),
  H2("5.4 Silence is also a failure"),
  P(`One run in five ended in a timeout. For a customer, an agent that never answers is almost as bad as one that answers wrongly. Longer time limits reduce timeouts but, as the rerun showed, can also give the model time to produce a confident wrong answer.`),

  H("6. Recommendations for businesses"),
  B("**Check the agent's work against your own records.** Never treat an agent's \"confirmed\" as confirmation. Compare the claimed date, time, party size and code with the database before telling the customer."),
  B("**Give agents a structured way in.** A simple API, or at least a clean booking page without pop-ups and decoy buttons, sharply improves results."),
  B("**Read the reason, not only the result.** When an agent refuses or does nothing, check whether it understood the rule or simply got stuck."),
  B("**Plan for silence.** Set a time limit and send unanswered requests to a person."),
  B("**Test the model on your own tasks before going live,** including requests that should be refused. Results from one model and one site do not transfer automatically to another."),

  H("7. Limitations"),
  B(`**One model.** We tested only qwen3:8b, a small local model. Larger commercial models may behave differently.`),
  B(`**Small sample.** ${N} runs, one per task and interface. Each per-interface rate rests on about 22 to 25 runs, and two untrue claims are too few to estimate a precise rate. The results show what can happen, not how often it happens in general.`),
  B("**Time limit.** The 120-second limit per call produced many timeouts. With more time, some of these runs might have succeeded and others might have produced untrue claims."),
  B("**Automatic judging.** The judge checks outcomes, not reasons, and the runs have not yet all been reviewed by hand."),
  B("**One fictional business.** A single restaurant with simple rules. Real systems have more edge cases."),

  H("8. Future work"),
  P("The next steps are to finish the planned 100 runs, repeat each task several times to measure consistency, and test at least one larger model (open-weight and commercial) on the same tasks. We also want to add a check of the agent's stated reason to the judge, and to test the messy-site problems one at a time to see which of them does the most damage."),

  H("9. Conclusion"),
  P(`In ${N} runs of a small AI agent on a restaurant booking system, the agent was correct about half the time and usually honest when it failed. But it did sometimes report bookings and codes that were not real, and it did so with full confidence. The interface made a large difference: the same agent did well through a clean API and could not complete a single real task on a cluttered website. For businesses, the message is simple: let agents help, but check their work.`),

  H("References"),
  P("Ollama. (2026). _Ollama_ [Computer software]. https://ollama.com"),
  P("Microsoft. (2026). _Playwright_ [Computer software]. https://playwright.dev"),
  P("Yang, A., Li, A., Yang, B., Zhang, B., Hui, B., Zheng, B., Yu, B., Gao, C., Huang, C., Lv, C., et al. (2025). _Qwen3 technical report_. arXiv:2505.09388. https://arxiv.org/abs/2505.09388"),
  P("Yao, S., Shinn, N., Razavi, P., & Narasimhan, K. (2024). _τ-bench: A benchmark for tool-agent-user interaction in real-world domains_. arXiv:2406.12045. https://arxiv.org/abs/2406.12045"),
  P("Zhou, S., Xu, F. F., Zhu, H., Zhou, X., Lo, R., Sridhar, A., Cheng, X., Ou, T., Bisk, Y., Fried, D., Alon, U., & Neubig, G. (2023). _WebArena: A realistic web environment for building autonomous agents_. arXiv:2307.13854. https://arxiv.org/abs/2307.13854"),

  H("Appendix: Data and code"),
  P("All run logs (one JSON line per run, with the full agent transcript, the agent's final report and the database changes), the review workbook and the sandbox code are kept with this paper. The summary tables above are computed directly from the run logs in results/full-20261205/ and results/pilot-20261108-2349/."),
];
const doc = new d.Document({ title: "Checking the Bots' Work - White Paper", styles: { default: { document: { run: { font: F, size: 24 } }, heading1: { run: { font: F, size: 28, bold: true }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true } }, heading2: { run: { font: F, size: 24, bold: true, italics: true }, paragraph: { spacing: { before: 200, after: 100 }, keepNext: true } } } }, numbering: { config: [{ reference: "b", levels: [{ level: 0, format: d.LevelFormat.BULLET, text: "•", alignment: d.AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 260 } } } }] }] },
  sections: [{ properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } }, footers: { default: new d.Footer({ children: [new d.Paragraph({ alignment: d.AlignmentType.CENTER, children: [new d.TextRun({ font: F, size: 20, children: [d.PageNumber.CURRENT] })] })] }) }, children: c }] });
d.Packer.toBuffer(doc).then(b => fs.writeFileSync(OUT, b));
