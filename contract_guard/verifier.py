"""The citation verifier: deterministic quote + statute checks, then a
Future AGI `ai-evaluation` faithfulness judge over the quoted clause + statute.

A finding is only "verified" when all three checks pass.
"""

from __future__ import annotations

import json
import os
import warnings
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional

from fi.evals import evaluate as fi_evaluate

from .clauses import QuoteCheck, verify_quote, normalize

warnings.filterwarnings("ignore", message="NLI model not available")
warnings.filterwarnings("ignore", message="Failed to load NLI model")

STATUTES_PATH = Path(__file__).with_name("statutes.json")
DEFAULT_THRESHOLD = float(os.environ.get("CONTRACT_GUARD_FAITHFULNESS_THRESHOLD", "0.8"))
DEFAULT_JUDGE_MODEL = os.environ.get("CONTRACT_GUARD_JUDGE_MODEL", "gemini-3.5-flash-lite")


def load_statutes(path: Path | str = STATUTES_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["statutes"]


def _clean_reason(raw: str) -> str:
    raw = raw or ""
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict) and "reason" in obj:
            return str(obj["reason"]).strip()
    except Exception:
        pass
    return raw.strip()


@dataclass
class Faithfulness:
    score: Optional[float] = None
    passed: bool = False
    threshold: float = DEFAULT_THRESHOLD
    reason: str = ""
    engine: str = "local+llm"
    eval_name: str = "faithfulness"
    judge_model: str = DEFAULT_JUDGE_MODEL
    latency_ms: float = 0.0
    skipped: bool = False
    attempts: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Verifier:
    def __init__(self, statutes: Optional[list[dict]] = None,
                 threshold: float = DEFAULT_THRESHOLD,
                 judge_model: str = DEFAULT_JUDGE_MODEL,
                 use_llm_judge: bool = True):
        self.statutes = statutes if statutes is not None else load_statutes()
        self.by_id = {s["id"]: s for s in self.statutes}
        self.threshold = threshold
        self.judge_model = judge_model
        self.use_llm_judge = use_llm_judge

    # -------- deterministic checks -------------------------------------
    def check_statute(self, statute_id: Optional[str], contract_type: str) -> dict:
        if not statute_id or statute_id not in self.by_id:
            return {"ok": False, "statute": None,
                    "message": f"Unknown statute_id {statute_id!r}; cite one of the curated statute IDs."}
        s = self.by_id[statute_id]
        if contract_type and contract_type not in s.get("contract_types", []):
            return {"ok": False, "statute": s,
                    "message": f"{statute_id} ({s['law']} {s['article']}) is not for {contract_type} contracts."}
        return {"ok": True, "statute": s, "message": "Statute ID is in the curated reference and matches the contract type."}

    def judge_faithfulness(self, explanation: str, quote: str, clause_id: str,
                           statute: Optional[dict], contract_type: str,
                           language: str = "ko") -> Faithfulness:
        if not explanation or not explanation.strip():
            return Faithfulness(score=0.0, passed=False, threshold=self.threshold,
                                reason="Explanation is empty.", skipped=True)
        statute_text = ""
        if statute:
            statute_text = (f"\n\n관련 법령({statute['law']} {statute['article']} {statute['title']}): "
                            f"{statute['text']}\nEnglish summary: {statute['summary_en']}")
        context = f"인용 조항({clause_id}): {quote}{statute_text}"
        if not self.use_llm_judge:
            r = fi_evaluate("faithfulness", engine="local", output=explanation, context=context)
            score = r.score
            return Faithfulness(score=score, passed=(score is not None and score >= self.threshold),
                                threshold=self.threshold, reason=_clean_reason(r.reason),
                                engine="local", judge_model="local-heuristic", latency_ms=r.latency_ms or 0.0)
        try:
            # A single LLM judge call is noisy (we saw a valid finding scored 0.0 once and 1.0 on retry).
            # A finding is blocked only when two independent judge calls both score it below threshold;
            # the first call that reaches the threshold confirms it.
            attempts = []
            best: Optional[Faithfulness] = None
            for _ in range(2):
                r = fi_evaluate("faithfulness", model=f"gemini/{self.judge_model}", augment=True,
                                output=explanation, context=context)
                score = r.score
                passed = score is not None and score >= self.threshold
                cur = Faithfulness(score=score, passed=passed, threshold=self.threshold,
                                   reason=_clean_reason(r.reason), engine="local+llm",
                                   judge_model=self.judge_model, latency_ms=float(r.latency_ms or 0.0),
                                   skipped=(r.status == "failed"))
                attempts.append({"score": score, "passed": passed, "reason": cur.reason[:300]})
                if best is None or (cur.score is not None and (best.score is None or cur.score > best.score)):
                    best = cur
                if passed:
                    break
            best.attempts = attempts
            return best
        except Exception as exc:  # judge outage must never silently pass a finding
            return Faithfulness(score=None, passed=False, threshold=self.threshold,
                                reason=f"Faithfulness judge failed: {exc}", skipped=True)

    # -------- full verification -----------------------------------------
    def verify_finding(self, finding: dict, clauses, contract_type: str,
                       language: str = "ko", tracer=None, case_id: str = "") -> dict:
        quote = str(finding.get("quote", ""))
        cited_id = str(finding.get("clause_id", ""))

        import contextlib

        @contextlib.contextmanager
        def _span(name, **attrs):
            if tracer is None:
                yield None
                return
            with tracer.span(name, **attrs) as sp:
                yield sp

        with _span("verify.quote", case_id=case_id, clause_id=cited_id, quote=quote) as sp:
            qc: QuoteCheck = verify_quote(quote, cited_id, clauses)
            if sp is not None:
                tracer.set(sp, **{"verify.quote.status": qc.status, "verify.quote.exact": bool(qc.ok),
                                  "verify.quote.found_in": qc.clause_id or ""})

        with _span("verify.statute", case_id=case_id, statute_id=str(finding.get("statute_id", ""))) as sp:
            effective_clause_id = qc.clause_id if qc.ok and qc.clause_id else cited_id
            statute_check = self.check_statute(str(finding.get("statute_id", "")), contract_type)
            statute = statute_check["statute"] if statute_check["ok"] else None
            if sp is not None:
                tracer.set(sp, **{"verify.statute.ok": bool(statute_check["ok"]),
                                  "verify.statute.message": statute_check["message"]})

        issues: list[dict] = []
        if not qc.ok:
            issues.append({"code": qc.status, "message": qc.message,
                           "closest": qc.closest, "cited_clause_id": cited_id})
        elif qc.status == "clause_corrected":
            issues.append({"code": "clause_corrected", "message": qc.message,
                           "cited_clause_id": cited_id, "actual_clause_id": qc.clause_id,
                           "severity": "fixed"})
        if not statute_check["ok"]:
            issues.append({"code": "statute_invalid", "message": statute_check["message"]})

        explanation = str(finding.get("explanation", ""))
        if qc.ok and statute_check["ok"]:
            with _span("verify.faithfulness", case_id=case_id, eval="faithfulness",
                       judge_model=self.judge_model, threshold=self.threshold,
                       explanation=explanation) as sp:
                faith = self.judge_faithfulness(
                    explanation=explanation, quote=qc.quote, clause_id=effective_clause_id,
                    statute=statute, contract_type=contract_type, language=language)
                if sp is not None:
                    tracer.set(sp, **{"eval.name": "faithfulness", "eval.score": faith.score if faith.score is not None else -1.0,
                                      "eval.passed": bool(faith.passed), "eval.reason": faith.reason[:400],
                                      "eval.latency_ms": faith.latency_ms})
            if not faith.passed:
                issues.append({"code": "low_faithfulness",
                               "message": f"Faithfulness score {faith.score} is below threshold {faith.threshold}: {faith.reason[:300]}"})
        else:
            faith = Faithfulness(score=None, passed=False, threshold=self.threshold,
                                 reason="Not evaluated: deterministic check failed.", skipped=True)

        # normalized finding: use the verbatim original substring as quote when found
        norm_finding = dict(finding)
        norm_finding["clause_id"] = effective_clause_id
        if qc.ok and qc.start is not None and qc.end is not None:
            norm_finding["quote"] = _original_span(clauses, qc.clause_id, qc.start, qc.end)
        for k in ("risk_level", "risk_type", "statute_id", "explanation", "explanation_en", "confidence"):
            norm_finding.setdefault(k, "")

        blocking = [i for i in issues if i.get("severity") != "fixed"]
        decision = "verified" if not blocking else "needs_repair"
        return {
            "finding": norm_finding,
            "quote_check": qc.to_dict(),
            "statute_check": {"ok": statute_check["ok"], "message": statute_check["message"],
                              "statute_id": norm_finding.get("statute_id")},
            "faithfulness": faith.to_dict(),
            "issues": issues,
            "decision": decision,
            "corrected": qc.status == "clause_corrected",
        }

    def feedback_for_repair(self, result: dict) -> dict:
        """Compact, actionable feedback for the scanner."""
        f = result["finding"]
        fb = {"clause_id": f.get("clause_id"), "quote": f.get("quote"),
              "problems": [], "instructions": []}
        for issue in result["issues"]:
            if issue.get("severity") == "fixed":
                continue
            code = issue["code"]
            fb["problems"].append(code)
            if code == "quote_not_found":
                hint = None
                if issue.get("closest"):
                    hint = f"Closest text in {issue['closest']['clause_id']}: \"{issue['closest']['text']}\""
                fb["instructions"].append(
                    "Quote is not an exact substring. Copy a verbatim contiguous span from the cited clause, "
                    "or drop the finding if no exact span supports it." + (f" {hint}" if hint else ""))
            elif code == "quote_too_short":
                fb["instructions"].append("Quote is too short; copy at least 10 characters verbatim.")
            elif code == "statute_invalid":
                fb["instructions"].append("Use one allowed statute_id that matches the contract type.")
            elif code == "low_faithfulness":
                fb["instructions"].append(
                    f"Explanation was only {result['faithfulness']['score']} faithful: "
                    f"{result['faithfulness']['reason'][:300]}. Remove anything not stated in the quote or statute.")
        return fb


def _original_span(clauses, clause_id: Optional[str], start: int, end: int) -> str:
    for c in clauses:
        if c.id == clause_id:
            return c.text[max(0, start - c.start): max(0, end - c.start)]
    return ""
