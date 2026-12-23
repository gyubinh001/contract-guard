# Submission checklist — Future AGI Hacks

**Deadline:** submit by **7 Jan 2027, 11:59 PM IST** (= 2027-01-08 03:29 KST). Registrations close **31 Dec 2026, 11:59 PM IST** (= 2027-01-01 03:29 KST). Round 1 (mentoring & elimination): 9–10 Jan. Final round: 16 Jan. Online, free, solo or up to 4.

**Entry:** Contract Guard — **Track 05 · Research and knowledge work**

## Links

| What | Link |
|---|---|
| GitHub repository | https://github.com/gyubinh001/contract-guard |
| Live demo (GitHub Pages) | https://gyubinh001.github.io/contract-guard/ |
| Interactive verifier (run the gates in your browser) | https://gyubinh001.github.io/contract-guard/demo/verifier.html |
| Demo video (2:34, public) | https://youtu.be/aV0Q0Qz6iBk |
| Architecture diagram | https://gyubinh001.github.io/contract-guard/architecture.svg |
| Report example (English employment) | https://gyubinh001.github.io/contract-guard/demo/report_en_employment.html |
| Trace example (English employment, 63 spans) | https://gyubinh001.github.io/contract-guard/demo/trace_en_employment.html |
| Red-team verdicts (18 / 18) | https://gyubinh001.github.io/contract-guard/demo/verifier_suite.html |
| Baseline comparison | https://gyubinh001.github.io/contract-guard/demo/baseline.html |

## Track

**Track 05 — Research and knowledge work**: *"Agents that find, check and explain information people can trust."*
Judges ask: *Does every claim link to a real source? How does it catch its own mistakes?*

- Every warning links to an exact quote with character offsets plus a curated statute article.
- It catches its own mistakes through a deterministic quote check, statute check, Future AGI faithfulness eval, a repair loop, and a block list for claims that still fail.

## Stack

- Python 3.12, `google-genai` (Gemini `gemini-3.5-flash-lite` scanner + judge), standard library web server.
- **Future AGI `ai-evaluation` 1.1.0** — `fi.evals.evaluate("faithfulness", model="gemini/gemini-3.5-flash-lite", augment=True, …)`.
- **Future AGI `fi-instrumentation-otel` 1.5.0** — `register(project_type=ProjectType.OBSERVE)`.
- **Future AGI `traceai-google-genai` 0.1.5** — `GoogleGenAIInstrumentor`.
- GitHub: https://github.com/gyubinh001/contract-guard
- Demo video: https://youtu.be/aV0Q0Qz6iBk

## Problem solved

Korean workers and tenants sign short contracts containing penalty stipulations (위약금), unlawful dismissal terms, blocked annual leave, waived renewal rights, rent increase above the statutory cap, or deposit forfeiture. A generic LLM reviewer will happily "quote" a clause that does not say that, cite the wrong statute, or add penalties that are not in the text — which in a legal context is worse than no review. Contract Guard delivers warnings that are *checkable*: verbatim quote, curated statute, judge-verified explanation, or nothing.

## Judging criteria → where the evidence is

| Criterion | Weight | Evidence |
|---|---|---|
| **Real problem, real value** | 25% | Korean employment & housing-lease contracts, 21 curated articles from 근로기준법 · 주택임대차보호법 · 상가건물임대차보호법 (`contract_guard/statutes.json`, law.go.kr source per article), and three realistic sample contracts with hand-labelled risky clauses (`samples/gold.json`). "Who it is for" is in the submission description and README. |
| **Works live** | 25% | 2:34 narrated demo of real runs ([YouTube](https://youtu.be/aV0Q0Qz6iBk)), static pages rendered from the real runs ([demo](https://gyubinh001.github.io/contract-guard/demo/)), the local web demo (`python -m contract_guard serve`), and an **interactive browser verifier** that re-runs the deterministic gates on the 18 red-team cases with zero credentials ([verifier.html](https://gyubinh001.github.io/contract-guard/demo/verifier.html)). |
| **Doesn't hallucinate** | 25% | Three fail-closed gates (exact substring + offsets → curated statute → Future AGI `ai-evaluation` faithfulness ≥ 0.8), max-2-round repair, and a block list that is never shown as a warning. Red-team set **18 / 18**: 10 blocked, 2 auto-corrected, 6 valid verified; single-shot baseline passes only 3 / 14 (21.4%) under the same verifier vs **14 / 14** (100%) for Contract Guard. |
| **Agent design** | 25% | Agent loop: `split_contract` → `agent.scan` (Gemini tool call) → deterministic verifier tools → feedback-driven `agent.repair` planner (bounded) → re-verify / fail-closed block. Every step is an OpenTelemetry span (25 / 29 / 63 spans per run). The agent never acts on a contract: every warning is a review aid for a human to decide on — "not legal advice". |
| **Bonus: Future AGI tracing & evals** | +10 | `ai-evaluation` faithfulness on every candidate and every repair; `fi-instrumentation-otel` + `traceai-google-genai` trace of every full run; shown in the trace pages and the demo video. One thing fixed because a trace/eval showed it was wrong: a single LLM judge call was noisy (valid finding scored 0.0 once, 1.0 on retry) → two-call confirmation rule (17/18 → 18/18), and the repair prompt now explains both clause and statute. |

## Checklist

- [x] Public GitHub repo with a clear README — `gyubinh001/contract-guard`
- [x] Setup steps another team could follow — README "Quick start", `.env.example`, `requirements.txt`
- [x] 2–3 minute demo video — **https://youtu.be/aV0Q0Qz6iBk** (2:34, English narration, Public; local copy `docs/demo.mp4`; script in `docs/demo-script.md`)
- [x] Track, stack and problem solved — this file + README
- [x] Screenshots of Future AGI traces and evals (bonus) — `docs/screenshots/*.png` (captured from the real-run pages in `docs/demo/`: trace×3, report×3, verifier_suite, baseline, index, verifier playground)
- [x] One paragraph: how the agent avoids hallucinating — README "How the agent avoids hallucinating"

## Evidence (real runs, 2026-12-21)

| | Value |
|---|---|
| Contracts evaluated | 3 (Korean employment, Korean lease, English employment) |
| Verified warnings | 14 / 14 gold risky clauses (recall 100%) |
| Repaired after faithfulness eval feedback | 5 |
| Mean / min faithfulness of verified warnings | 1.000 / 1.000 (threshold 0.8) |
| Baseline single-shot reviewer pass rate under the same verifier | 3 / 14 (21.4%), mean faithfulness 0.357 |
| Verifier red-team set | 18 / 18 as expected (6 valid verified, 2 misattributed corrected, 10 blocked) |
| Trace spans per guarded run | 25, 29, 63 (Future AGI `fi-instrumentation-otel` + `traceai-google-genai`) |
| Offline unit tests | 28 (quote matcher, offsets, statute checks, verifier decisions, 18-case red-team regression, report rendering, server input validation) |

## Files to cite in the submission form

- Repo: https://github.com/gyubinh001/contract-guard
- README: https://github.com/gyubinh001/contract-guard#readme
- Evaluation tables: https://github.com/gyubinh001/contract-guard/blob/main/docs/eval-results.md
- Demo video: https://youtu.be/aV0Q0Qz6iBk
- Demo landing: https://gyubinh001.github.io/contract-guard/demo/
- Interactive verifier: https://gyubinh001.github.io/contract-guard/demo/verifier.html
- Report example: https://gyubinh001.github.io/contract-guard/demo/report_en_employment.html
- Trace example: https://gyubinh001.github.io/contract-guard/demo/trace_en_employment.html
- Red-team verdicts: https://gyubinh001.github.io/contract-guard/demo/verifier_suite.html
- Architecture: https://gyubinh001.github.io/contract-guard/architecture.svg

## Notes

- Not legal advice; statute reference is a curated excerpt set (see `contract_guard/statutes.json`).
- Future AGI hosted account created via Google OAuth is on the early-access waitlist; tracing uses the open-source Future AGI instrumentation with a local span exporter, and switches to the hosted collector if `FI_API_KEY` / `FI_SECRET_KEY` are provided.
- The interactive verifier page runs the deterministic gates live in the browser (JavaScript mirrors `clauses.py`); faithfulness scores displayed there are the values recorded in `eval/results.json` from the real Future AGI eval run, clearly labelled as recorded. Live scored runs are available via `python -m contract_guard serve` with a Gemini API key.
