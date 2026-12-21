# Demo video script — 2–3 minutes (English)

Target length: **2:40**. Screen: static demo pages (GitHub Pages) + terminal for the live run.

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:15 | `index.html` hero | "Every day people sign contracts they cannot check. This is Contract Guard: a contract-clause agent that only warns you when its citation survives verification. It is our entry for Track 05, Research and knowledge work." |
| 0:15–0:35 | `report_ko_employment.html` contract text with highlights | "We give it a Korean employment contract. Gemini scans the clauses and proposes risky ones. Normally that is where an LLM reviewer stops — and hallucinates. Here, nothing is shown until three checks pass." |
| 0:35–0:55 | report cards, verification chips | "First, the quote must be a verbatim substring of the clause it cites. The character offsets are computed in Python, not by the model. Second, the statute must exist in our curated Korean law reference and match the contract type. Third, a Future AGI ai-evaluation faithfulness judge scores the explanation against the quoted clause plus the statute text. The threshold is zero point eight." |
| 0:55–1:20 | `trace_en_employment.html` waterfall, zoom on verify spans | "Future AGI fi-instrumentation-otel and traceai-google-genai record every step of a run — the Gemini calls in amber, the deterministic checks in blue, the faithfulness eval in green, and the repair loop in red. Here we see the English employment contract: five findings, four failed the first faithfulness judgment, and all four went through repair." |
| 1:20–1:45 | report_en_employment.html repaired card "repaired in round 1" | "The repair step gets the judge's reason and the exact clause text back. It rewrites the explanation to say only what the quote and statute say. On re-evaluation, the faithfulness score goes from point five to one point zero. Any finding that still fails is blocked — it is moved to a separate list and never shown as a warning." |
| 1:45–2:05 | `verifier_suite.html` | "We tested the verifier against a red-team set of eighteen cases: fabricated quotes, paraphrased quotes, a quote that is too short, misattributed clauses, wrong or unknown statute IDs, overstated explanations, a contradicted explanation. Eighteen out of eighteen behaved as expected: ten blocked, two misattributed quotes corrected to the right clause, six valid findings verified." |
| 2:05–2:25 | `baseline.html` + results table | "Compare with a typical single-shot reviewer on the same three contracts: only three of fourteen findings pass the same verifier, with a mean faithfulness of zero point three six. Contract Guard outputs fourteen verified warnings, every quote exact, every explanation scoring one point zero — and repairs five claims along the way." |
| 2:25–2:40 | `index.html` + repo | "It runs free on a Gemini API key, with Future AGI's open-source ai-evaluation and tracing packages. The repo has the agent, the curated statutes, the red-team set, the traces and a one-command local demo. That is Contract Guard — verify before you warn." |

## Capture notes

- Static pages are generated from real runs: `eval/run_eval.py --step finalize` → `docs/demo/`.
- Terminal shot for "live": `python -m contract_guard review samples/en_employment_contract.txt --out runs/demo` → prints verified / blocked / repaired / mean faithfulness and writes `report.html` + `trace.html`.
- No credentials or API keys on screen; keep `.env` out of frame.
