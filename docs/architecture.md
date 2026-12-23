# Architecture & design notes

![Contract Guard architecture](architecture.svg)

## Goal

Generate contract-risk warnings that a reader can check in one glance:

- the **quote** is in the clause, character for character;
- the **statute** cited is real and belongs to a small curated reference;
- the **explanation** says only what the quote and the statute say.

The theme for every Future AGI Hacks track is *"AI agents hallucinate. Build ones that don't. Show how your agent avoids or catches its own mistakes."* Contract Guard makes the verifier, not the model, the gatekeeper.

## Components

| Step | Module | What happens | Failure mode it prevents |
|---|---|---|---|
| `split_contract` | `clauses.py` | Korean `제N조(제목)` and English `Article N (Title)` headings become clauses with id/title and offsets in the original text. | Model citing a clause number that does not exist. |
| `agent.scan` | `llm.py` | Gemini receives the clause list, the allowed statute list and a strict JSON schema. `clause_id` is normalised (brackets stripped). | Bad JSON, bracket noise. |
| `verify.quote` | `clauses.py::verify_quote` | NFKC + quote unification + whitespace collapse on both sides, then `str.find`. Offsets are mapped back to the original text and the verbatim span is sliced from the contract. Min 8 non-space chars. If not found in the cited clause but found in another, the finding is re-attributed (`clause_corrected`). If nowhere, a closest fuzzy span is returned as repair feedback. | Paraphrased, truncated-with-ellipsis or fabricated quotes; wrong clause number. |
| `verify.statute` | `verifier.py::check_statute` | `statute_id` must exist in `statutes.json` and its `contract_types` must include the contract type. | Hallucinated statute IDs; employment law cited for a lease contract. |
| `verify.faithfulness` | `verifier.py::judge_faithfulness` | `fi.evals.evaluate("faithfulness", model="gemini/<judge>", augment=True, output=explanation, context="인용 조항: <quote>\n\n관련 법령: <law> <article> (<title>): <text>\nEnglish summary: <summary>")`. Threshold 0.8. Sub-threshold scores are confirmed by a second independent call; blocked only when both calls fail. | Overstated explanations (extra facts, penalties, deadlines), contradicted claims, reasoning about the wrong statute. |
| `agent.repair` | `llm.py::repair_findings` | Failing findings + verifier feedback (closest span, judge reason) go back to Gemini with the same clause/statute context. Max 2 rounds. If the model drops a finding, it is marked `dropped_in_repair`. | One-shot reviewer slipping past the gate. |
| finalise | `agent.py` | Verified findings sorted by risk, then contract order. Blocked claims kept separately with their full attempt trail. | Hiding mistakes. |
| tracing | `tracing.py` | Future AGI `register(project_type=ProjectType.OBSERVE)` + `GoogleGenAIInstrumentor`. Every Gemini call becomes a child span; custom spans wrap each verifier step. Local `LocalSpanCollector` writes `trace.json` and `trace.html`; with `FI_API_KEY`/`FI_SECRET_KEY` the same spans go to the Future AGI collector. | Unobservable agent steps. |

## Report object

`review()` returns a JSON-serialisable report:

- `contract` — filename, type, language, text, clauses (id/title/start/end/text)
- `models` — scanner, judge, threshold
- `findings[]` — verified warnings with `verification.{quote_check, statute_check, faithfulness, corrected_attribution, repair_rounds, attempts}` and `attempt_trail`
- `blocked_claims[]` — findings that never passed, with reasons and attempt trail
- `stats` — initial candidates, verified, blocked, repaired, corrected attributions, repair rounds, mean/min faithfulness
- `gold` (eval only) — covered / missed / recall against the hand-labelled risky clauses

## Key decisions

1. **Deterministic check before any LLM judgment.** Quote existence is decided by `str.find` on normalised text. An LLM judge is only consulted after the quote and statute checks pass, which saves calls and makes the most common hallucination (misquote) a deterministic rejection.
2. **Faithfulness context = quote + statute.** The explanation is typically two sentences: what the clause says and what the statute says. Including both in the context lets the judge score both claims; an explanation that adds anything else scores below 0.8.
3. **Repair instead of silent drop.** Sending the judge's reason and the closest span lets the scanner fix its wording; 5 of 5 live failures were repaired to 1.0 in the final run.
4. **Two-call confirmation.** Observed a valid finding scored 0.0 then 1.0; the verifier now retries a sub-threshold judgment once and uses the best of the two, while an overstated/contradicted claim still fails both calls (0.5, 0.0).
5. **Zero-credential operation.** `ai-evaluation` runs locally with Gemini as the judge via LiteLLM; `fi-instrumentation-otel` accepts a custom `span_exporter`, so traces work without the hosted platform. Hosted tracing activates automatically when `FI_API_KEY`/`FI_SECRET_KEY` are present.
6. **Curated statute reference.** 21 excerpts from 근로기준법 (Labor Standards Act), 주택임대차보호법 (Housing Lease Protection Act) and 상가건물 임대차보호법 (Commercial Building Lease Protection Act). This bounds what the agent can warn about — precision over coverage. `statutes.json` records the law.go.kr source URL per article.

## Baseline definition

The baseline is a typical single-shot prompt: *"Review the contract and list unfair or risky clauses… give the clause number, a short quote, the relevant Korean statute, and explain in plain language why it is unfair."* It receives the contract, the clause IDs and the allowed statute IDs (not the statute texts), has no verbatim rule, no verifier and no repair loop. Both columns are scored by the same verifier and judge. Baseline quotes happened to be exact (100%), but only 3 of 14 explanations reached faithfulness 0.8 — the model added legal conclusions, penalties and paraphrases that the quoted clause + statute did not support. Contract Guard's explanations are grounded sentence-by-sentence and reach 1.0.

## Evaluation

- `eval/run_eval.py --step guarded|baseline|suite|finalize` caches under `eval/cache/`.
- `eval/verifier_cases.json`: 18 cases (6 valid, 2 misattributed, 2 fabricated, 1 paraphrased, 1 too-short, 2 bad statute, 2 overstated, 1 contradicted, 1 wrong-statute reasoning). `tests/test_red_team.py` replays all 18 offline using the recorded Faithfulness score, and asserts that a deterministic failure never calls the judge.
- `docs/eval-results.md` is regenerated from `eval/results.json`.
- `docs/demo/verifier.html` is built by `tools/build_verifier_page.py`; its JavaScript mirrors `clauses.py::normalize_with_map` and `verify_quote`, so judges can run the deterministic gates live in the browser.
- `tools/rebuild_static_demo.py` re-renders `docs/demo/` from `eval/cache/` without any API calls.

## Known limits

- Korean statute text excerpts are abbreviated; check law.go.kr for the full article.
- The judge is an LLM and can be wrong in both directions; the two-call rule and threshold were chosen from the observed noise, not from a large calibration set.
- Contract types are limited to employment and lease (housing/commercial).
- 3 sample contracts is a small test set; results illustrate the mechanism rather than statistical performance.
