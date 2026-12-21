# Submission checklist — Future AGI Hacks

**Deadline:** submit by **7 Jan 2027, 11:59 PM IST** (= 2027-01-08 03:29 KST). Registrations close **31 Dec 2026, 11:59 PM IST** (= 2027-01-01 03:29 KST). Round 1 (mentoring & elimination): 9–10 Jan. Final round: 16 Jan. Online, free, solo or up to 4.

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
- Static demo of real runs (GitHub Pages): https://gyubinh001.github.io/contract-guard/

## Problem solved

Korean workers and tenants sign short contracts containing penalty stipulations (위약금), unlawful dismissal terms, blocked annual leave, waived renewal rights, rent increase above the statutory cap, or deposit forfeiture. A generic LLM reviewer will happily "quote" a clause that does not say that, cite the wrong statute, or add penalties that are not in the text — which in a legal context is worse than no review. Contract Guard delivers warnings that are *checkable*: verbatim quote, curated statute, judge-verified explanation, or nothing.

## Checklist

- [x] Public GitHub repo with a clear README — `gyubinh001/contract-guard`
- [x] Setup steps another team could follow — README "Quick start", `.env.example`, `requirements.txt`
- [x] 2–3 minute demo video — `docs/demo.mp4` (2:34, English narration; script in `docs/demo-script.md`). Not yet uploaded to YouTube — upload needs the user's consent because it is a public post in their name.
- [x] Track, stack and problem solved — this file + README
- [x] Screenshots of Future AGI traces and evals (bonus) — `docs/screenshots/*.png` (captured from the real-run pages in `docs/demo/`: trace×3, report×3, verifier_suite, baseline, index)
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

## Files to cite in the submission form

- Repo: https://github.com/gyubinh001/contract-guard
- README: https://github.com/gyubinh001/contract-guard#readme
- Evaluation tables: `docs/eval-results.md`
- Demo landing: https://gyubinh001.github.io/contract-guard/
- Report example: https://gyubinh001.github.io/contract-guard/report_en_employment.html
- Trace example: https://gyubinh001.github.io/contract-guard/trace_en_employment.html
- Red-team verdicts: https://gyubinh001.github.io/contract-guard/verifier_suite.html

## Notes

- Not legal advice; statute reference is a curated excerpt set (see `contract_guard/statutes.json`).
- Future AGI hosted account created via Google OAuth is on the early-access waitlist; tracing uses the open-source Future AGI instrumentation with a local span exporter, and switches to the hosted collector if `FI_API_KEY` / `FI_SECRET_KEY` are provided.
