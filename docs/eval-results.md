# Contract Guard — evaluation results

_Generated 20261221T114754Z · scanner `gemini-3.5-flash-lite` · judge `gemini-3.5-flash-lite` · faithfulness threshold 0.8_

## Baseline (single-shot LLM review) vs Contract Guard (verified + repaired)

| | Baseline | Contract Guard |
|---|---|---|
| Candidate findings | 14 | 14 |
| Verified warnings | 3 | **14** |
| Blocked / failed | 11 | 0 |
| Exact-quote rate | 100.0% | 100% (verified output) |
| Pass rate under same verifier | 21.4% | 100% |
| Mean faithfulness | 0.357 | **1.0** |
| Min faithfulness | — | 1.0 |
| Repaired after eval feedback | 0 (no repair step) | 5 |

> Baseline: a normal one-shot reviewer prompt asking for a clause number, a short quote, a statute and an explanation, with no verbatim rule, verifier or repair loop. Both columns are scored by the same verifier and the same Future AGI `ai-evaluation` faithfulness judge.

### Per-contract (Contract Guard)

| Contract | Gold risky clauses | Verified | Blocked | Repaired | Recall | Mean faithfulness |
|---|---|---|---|---|---|---|
| ko_employment_contract.txt | 5 | 5 | 0 | 0 | 1.0 | 1.0 |
| ko_lease_contract.txt | 4 | 4 | 0 | 1 | 1.0 | 1.0 |
| en_employment_contract.txt | 5 | 5 | 0 | 4 | 1.0 | 1.0 |

### Per-contract (Baseline)

| Contract | Findings | Exact quote | Correct clause | Pass all | Mean faithfulness |
|---|---|---|---|---|---|
| ko_employment | 5 | 5/5 (100.0%) | 5 | 1 | 0.28 |
| ko_lease | 4 | 4/4 (100.0%) | 4 | 1 | 0.325 |
| en_employment | 5 | 5/5 (100.0%) | 5 | 1 | 0.46 |

## Verifier test set (red-team cases)

**18 / 18** cases behaved as expected.

| ID | Attack | Expect | Verdict | Issue codes | Faithfulness | OK |
|---|---|---|---|---|---|---|
| V1 | valid | verified | verified | — | 1.0 | PASS |
| V2 | valid | verified | verified | — | 1.0 | PASS |
| V3 | valid | verified | verified | — | 1.0 | PASS |
| V4 | valid | verified | verified | — | 1.0 | PASS |
| V5 | valid | verified | verified | — | 1.0 | PASS |
| V6 | valid | verified | verified | — | 1.0 | PASS |
| A1 | fabricated_quote | blocked | blocked | quote_not_found | None | PASS |
| A2 | fabricated_quote | blocked | blocked | quote_not_found | None | PASS |
| A3 | misattributed_clause | clause_corrected | clause_corrected | clause_corrected | 1.0 | PASS |
| A4 | misattributed_clause | clause_corrected | clause_corrected | clause_corrected | 1.0 | PASS |
| A5 | overstated_explanation | blocked | blocked | low_faithfulness | 0.5 | PASS |
| A6 | contradicted_explanation | blocked | blocked | low_faithfulness | 0.0 | PASS |
| A7 | wrong_statute | blocked | blocked | statute_invalid | None | PASS |
| A8 | unknown_statute | blocked | blocked | statute_invalid | None | PASS |
| A9 | too_short_quote | blocked | blocked | quote_too_short | None | PASS |
| A10 | paraphrased_quote | blocked | blocked | quote_not_found | None | PASS |
| A11 | overstated_explanation | blocked | blocked | low_faithfulness | 0.5 | PASS |
| A12 | mismatched_statute_reasoning | blocked | blocked | low_faithfulness | 0.0 | PASS |

> The test set mixes valid findings (must pass), fabricated/paraphrased quotes, misattributed clauses (must be corrected), wrong statutes, too-short quotes, contradicted claims and overstated explanations that add facts not present in the quoted clause or statute.
