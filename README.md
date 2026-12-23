# Contract Guard

**A contract-clause agent that only warns you when its citation survives verification.**

Future AGI Hacks 2026–2027 · **Track 05 — Research and knowledge work** · Theme: *AI agents hallucinate. Build ones that don't.*

**▶ Demo video (2:34, narrated): https://youtu.be/aV0Q0Qz6iBk** · **Live demo: https://gyubinh001.github.io/contract-guard/** · **Interactive verifier: https://gyubinh001.github.io/contract-guard/demo/verifier.html**

![Contract Guard architecture](docs/architecture.svg)

Contract Guard reads a Korean or English consumer contract (employment or housing lease), asks Gemini for risky clauses, and then **refuses to show any warning unless three checks pass**:

1. **Exact quote** — the quoted text is a verbatim, contiguous substring of the clause it cites (character offsets are computed in code; the model never decides this).
2. **Curated statute** — the cited Korean statute article is one of the bundled reference excerpts and matches the contract type.
3. **Future AGI faithfulness eval** — `fi.evals.evaluate("faithfulness", model="gemini/…", augment=True)` scores the explanation against the quoted clause + statute text; it must reach **0.8**.

A finding that fails is sent back to the model with the verifier's feedback, re-checked, and — if it still fails — **blocked and never shown as a warning**.

---

## Results (real runs, 2026-12-21)

Three contracts (Korean employment, Korean housing lease, English employment; 14 gold risky clauses). Same scanner model `gemini-3.5-flash-lite`, same faithfulness judge, same threshold. Full numbers: [`docs/eval-results.md`](docs/eval-results.md) · raw: [`eval/results.json`](eval/results.json).

| | Baseline single-shot reviewer | **Contract Guard** |
|---|---|---|
| Candidate findings | 14 | 14 |
| Warnings that pass the verifier | 3 | **14** |
| Pass rate under the same verifier | 21.4% | **100%** |
| Mean faithfulness (Future AGI `ai-evaluation`) | 0.357 | **1.000** (min 1.000) |
| Exact-quote rate of output | 100.0% | **100%** |
| Repaired after eval feedback | 0 (no repair step) | **5** |
| Gold risky-clause recall | — | **100%** (14/14) |

**Verifier red-team set: 18 / 18 behaved as expected.** (You can re-run the deterministic gates for all 18 cases live in your browser at [the interactive verifier](https://gyubinh001.github.io/contract-guard/demo/verifier.html) — no key, no network calls.)

| Case type | n | Result |
|---|---|---|
| Valid findings | 6 | all verified (faithfulness 1.0) |
| Misattributed clause (quote exists, wrong clause cited) | 2 | auto-corrected to the right clause and verified |
| Fabricated quote | 2 | blocked (`quote_not_found`) |
| Paraphrased quote (not verbatim) | 1 | blocked (`quote_not_found`) |
| Too-short quote | 1 | blocked (`quote_too_short`) |
| Wrong / unknown statute ID | 2 | blocked (`statute_invalid`) |
| Overstated explanation (adds facts not in quote/statute) | 2 | blocked (`low_faithfulness`, score 0.5) |
| Contradicted explanation | 1 | blocked (`low_faithfulness`, score 0.0) |
| Explanation reasons about a different statute | 1 | blocked (`low_faithfulness`, score 0.0) |

> The three guarded runs blocked 0 live claims because all 5 failures were successfully repaired in the loop (1.0 on re-eval). The red-team set exercises the blocking path: **10 blocked, 2 corrected**.

### One thing we fixed because a trace / eval showed it was wrong

- The eval showed a **valid** red-team finding (rent-increase cap, V4) scored **0.0 once and 1.0 on an immediate re-run** — a single LLM judge call was noisy. The verifier now gives any sub-threshold explanation a **second independent judge call** and only blocks when both fail (`contract_guard/verifier.py`). Before that change V4 was falsely blocked (17/18 → **18/18**).
- The trace/eval also showed our first repair prompt produced statute-only explanations (faithfulness 1.0 but not explaining the clause). The repair prompt now **requires both sentences** — what the quoted clause says, then what the cited statute provides — and the repaired findings read like: *"본 조항은 회사가 사업상 필요에 따라 7일 전 통지로 근로자를 즉시 해고할 수 있고 … 근로기준법 제23조는 사용자는 근로자에게 정당한 이유 없이 해고 … 하지 못한다고 규정한다."*

---

## How this maps to the judging criteria

| Criterion | Weight | Where to look |
|---|---|---|
| **Real problem, real value** | 25% | Korean workers and tenants; 21 curated statute articles from 근로기준법 · 주택임대차보호법 · 상가건물 임대차보호법 (`contract_guard/statutes.json`, law.go.kr source per article); 3 realistic contracts with gold risky clauses (`samples/gold.json`). |
| **Works live** | 25% | **2:34 narrated demo** ([YouTube](https://youtu.be/aV0Q0Qz6iBk), `docs/demo.mp4`); static pages rendered from the real runs; local live web demo (`python -m contract_guard serve`); **interactive browser verifier** that re-runs the deterministic gates on the 18 red-team cases with zero credentials ([verifier.html](https://gyubinh001.github.io/contract-guard/demo/verifier.html)). |
| **Doesn't hallucinate** | 25% | Three fail-closed gates (exact substring + offsets → curated statute → Future AGI `ai-evaluation` faithfulness ≥ 0.8), bounded repair loop, and a **blocked** list never shown as a warning. Red-team **18 / 18** (10 blocked, 2 auto-corrected, 6 verified); baseline 3 / 14 vs Contract Guard **14 / 14**. |
| **Agent design** | 25% | `split_contract` → `agent.scan` (Gemini) → deterministic verifier tools → feedback-driven `agent.repair` (max 2 rounds) → re-verify or fail-closed block. Every step is an OTel span (25 / 29 / 63 spans per run). The agent takes no action on a contract; every warning is a review aid for a human — *not legal advice*. |
| **Bonus: Future AGI tracing & evals** | +10 | `ai-evaluation` faithfulness on every candidate and every repair; `fi-instrumentation-otel` + `traceai-google-genai` trace of every full run, shown in the trace pages and the demo video. One thing fixed because an eval showed it wrong: judge noise (0.0 → 1.0 on retry) → two-call confirmation (17/18 → 18/18), and the repair prompt now explains clause + statute. |

## Demo video & screenshots

- **2:34 English demo video** (narrated, public): **[https://youtu.be/aV0Q0Qz6iBk](https://youtu.be/aV0Q0Qz6iBk)** · local copy [`docs/demo.mp4`](docs/demo.mp4)
- Report page — exact quotes highlighted, verification badges, repair trail:

  ![Contract Guard report](docs/screenshots/report_en_employment.png)

- **Interactive verifier** — deterministic quote + statute gates run live in the browser on the 18 red-team cases and your own quote:

  ![Interactive verifier](docs/screenshots/verifier_playground.png)

- Future AGI trace — `fi-instrumentation-otel` + `traceai-google-genai` spans around every Gemini call and faithfulness eval:

  ![Future AGI trace](docs/screenshots/trace_ko_employment.png)

- Verifier red-team set — 18/18 as expected:

  ![Verifier red-team](docs/screenshots/verifier_suite.png)

---

## How it works

```
contract text
   │  split_contract()            제N조 / Article N  → clause id, title, offsets
   ▼
[1] agent.scan        Gemini returns findings: clause_id, quote, statute_id, explanation, explanation_en
   ▼
[2] verify.quote      deterministic: is `quote` an exact contiguous substring of the cited clause?
   │                  (not found → `quote_not_found`; found in another clause → corrected)
   ▼
[3] verify.statute    statute_id ∈ curated 21-article reference, matches contract type?
   ▼
[4] verify.faithfulness   Future AGI `ai-evaluation` faithfulness (local heuristic + Gemini judge, threshold 0.8)
   ▼
   ├── pass  → verified warning (quote highlighted in the contract text)
   └── fail  → [5] agent.repair  (Gemini gets the exact verifier feedback; max 2 rounds)
                 ├── re-verify → pass → verified (marked "repaired in round n")
                 └── still failing / dropped → BLOCKED (listed separately, never a warning)
```

### The three Future AGI pieces

| Future AGI tool | How Contract Guard uses it |
|---|---|
| **`ai-evaluation`** (`fi.evals.evaluate`) | `evaluate("faithfulness", model="gemini/gemini-3.5-flash-lite", augment=True, output=explanation, context="인용 조항: <quote> … 관련 법령: <statute text + English summary>")`. Score ≥ 0.8 passes. Called for every candidate finding and again after every repair. |
| **`fi-instrumentation-otel`** (`register`) | `register(project_name="contract-guard", project_type=ProjectType.OBSERVE, …)` creates the OTel tracer provider. With `FI_API_KEY`/`FI_SECRET_KEY` set it exports to Future AGI; without credentials it writes the same spans to a local JSON collector (`trace.json` / `trace.html`) so the project runs on a zero-credential free tier. |
| **`traceai-google-genai`** (`GoogleGenAIInstrumentor`) | Instruments every Gemini `GenerateContent` call. Custom spans (`contract.split_clauses`, `agent.scan`, `verify.quote`, `verify.statute`, `verify.faithfulness`, `agent.repair.round.N`, `verify.round.N`, `contract_guard.review`) nest around them, so one run is a single step-by-step trace (25–63 spans per contract). |

Example traces: [`docs/demo/trace_ko_employment.html`](docs/demo/trace_ko_employment.html) · [`docs/demo/trace_en_employment.html`](docs/demo/trace_en_employment.html).

### How the agent avoids hallucinating (submission paragraph)

Contract Guard never trusts the language model about its own grounding. Every candidate warning must pass a deterministic exact-substring check with character offsets computed in Python, cite a statute ID that exists in a small curated reference for that contract type, and be scored by Future AGI's `ai-evaluation` **faithfulness** judge against the quoted clause plus the cited statute text. A failure triggers one or two repair rounds that feed the judge's reason back to the model; anything that still fails is moved to a **"Blocked by the verifier"** list and is never rendered as a warning. The output therefore cannot contain a quote that is not in the contract, a statute outside the reference, or an explanation the judge does not find fully supported. On the red-team test set the verifier blocked 10 of 10 fabricated, paraphrased, overstated, contradicted or mis-cited claims, and auto-corrected 2 misattributed quotes.

---

## Quick start

Requires Python 3.10+ (tested on 3.12) and a Gemini API key (Google AI Studio free tier). No card, no paid API.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # put GEMINI_API_KEY=... in .env

# option A — export the key in your shell
export GEMINI_API_KEY=...

# 1) review a contract (writes report.json/.md/.html + trace.json/.html)
python -m contract_guard review samples/ko_employment_contract.txt --out runs/ko_emp

# 2) local web demo (paste a contract, live Gemini review)
python -m contract_guard serve            # http://127.0.0.1:8765

# 3) tests (offline, no key needed)
python -m unittest discover -s tests -t .

# 4) reproduce the evaluation (uses Gemini calls; ~5–8 minutes, split with --step)
python eval/run_eval.py --step guarded --contract ko_employment_contract.txt
python eval/run_eval.py --step guarded --contract ko_lease_contract.txt
python eval/run_eval.py --step guarded --contract en_employment_contract.txt
python eval/run_eval.py --step baseline --contract ko_employment_contract.txt   # ×3
python eval/run_eval.py --step suite
python eval/run_eval.py --step finalize
```

Environment variables (`.env.example`): `GEMINI_API_KEY`, optional `CONTRACT_GUARD_MODEL`, `CONTRACT_GUARD_JUDGE_MODEL`, `CONTRACT_GUARD_FAITHFULNESS_THRESHOLD` (default 0.8), and optional `FI_API_KEY` / `FI_SECRET_KEY` for hosted Future AGI tracing.

> Note: `gemini-2.5-flash` returned 404 “no longer available to new users” on this key; the project defaults to `gemini-3.5-flash-lite`, and the judge model string is `gemini/gemini-3.5-flash-lite` for LiteLLM inside `ai-evaluation`.

## Repository layout

```
contract_guard/
  clauses.py       clause splitter (제N조 / Article N), normalisation, exact-quote verification with offsets
  llm.py           Gemini calls: scanner, repair, baseline (JSON output, retry/backoff)
  verifier.py      3 checks + repair feedback + the Future AGI ai-evaluation faithfulness judge (2-call confirm)
  agent.py         scan → verify → repair → verify orchestrator, stats, report object
  tracing.py       Future AGI fi-instrumentation register + traceAI google-genai + local span collector + HTML waterfall
  report.py        Markdown / HTML report, highlighted contract, static demo pages
  server.py        local web demo (standard library only)
  cli.py           `python -m contract_guard review|serve`
  statutes.json    21 curated Korean statute excerpts (근로기준법 · 주택임대차보호법 · 상가건물 임대차보호법)
samples/           3 synthetic contracts + gold.json (expected risky clauses)
eval/              run_eval.py, verifier_cases.json (18 red-team cases), results.json, cache/, runs/
tests/             28 offline unit tests (quote matcher, offsets, statute checks, verifier decisions,
                   18-case red-team regression, report/nav rendering, server input validation)
docs/
  eval-results.md  full tables
  architecture.md  design notes, failure modes, decisions
  architecture.svg  one-page architecture + judging-criteria map
  submission.md    submission checklist answers (track, stack, problem, hallucination paragraph, links)
  demo-script.md   2–3 minute English demo video script
  demo.mp4         rendered 2:34 demo video (English narration)
  screenshots/     PNG captures of the demo pages
  demo/            static pages rendered from the real runs (GitHub Pages)
    verifier.html  interactive verifier: runs the deterministic gates live in the browser
tools/
  screenshot_demo.py    re-capture docs/screenshots from docs/demo
  build_verifier_page.py  regenerate docs/demo/verifier.html from the real cases
  rebuild_static_demo.py  re-render docs/demo/ from eval/cache without API calls
```

## Limitations & honest notes

- **Not legal advice.** The statute reference is a small curated excerpt set for grounding; verify against law.go.kr and consult a professional before acting.
- **Precision over coverage.** A clause is only flagged when it matches an allowed statute in the reference; clauses whose legal basis is outside the bundled 21 articles are not warned about.
- **LLM judge noise.** `ai-evaluation` with `augment=True` runs a local heuristic then a Gemini judge; scores are occasionally noisy (we observed 0.0 → 1.0 on the same input), which is why the verifier confirms sub-threshold scores with a second call.
- **Synthetic contracts.** The three sample contracts are written for this project (not copied from real agreements) so the repository is self-contained.
- **Hosted Future AGI platform.** The Future AGI app account created for this project is on the early-access waitlist; tracing therefore exports to a local span collector by default, using Future AGI's open-source `fi-instrumentation-otel` and `traceai-google-genai`. Setting `FI_API_KEY`/`FI_SECRET_KEY` switches to the hosted collector.

## License

MIT — see [`LICENSE`](LICENSE).
