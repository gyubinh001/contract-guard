"""Contract Guard orchestrator: scan -> verify -> repair -> verify -> report."""

from __future__ import annotations

import contextlib
import re
from datetime import datetime, timezone
from typing import Any, Optional

from .clauses import split_contract, clause_context
from .llm import (DEFAULT_MODEL, get_client, scan_contract, repair_findings)
from .verifier import Verifier, load_statutes

_HANGUL = re.compile(r"[\uac00-\ud7a3]")


def detect_language(text: str) -> str:
    return "ko" if len(_HANGUL.findall(text)) >= 20 else "en"


class ContractGuard:
    def __init__(self, client=None, verifier: Optional[Verifier] = None,
                 model: Optional[str] = None, tracer=None,
                 max_repair_rounds: int = 2):
        self.client = client or get_client()
        self.statutes = load_statutes()
        self.verifier = verifier or Verifier(self.statutes)
        self.model = model or DEFAULT_MODEL
        self.tracer = tracer
        self.max_repair_rounds = max_repair_rounds

    @contextlib.contextmanager
    def _span(self, name: str, **attrs):
        if self.tracer is None:
            yield None
            return
        with self.tracer.span(name, **attrs) as sp:
            yield sp

    def _set(self, sp, **attrs):
        if sp is not None and self.tracer is not None:
            self.tracer.set(sp, **attrs)

    def review(self, contract_text: str, filename: str = "contract.txt",
               contract_type: Optional[str] = None, language: Optional[str] = None,
               run_label: str = "") -> dict:
        language = language or detect_language(contract_text)
        if contract_type is None:
            contract_type = "lease" if any(k in contract_text for k in ("임대차", "임대인", "보증금", "차임")) else "employment"
        started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        with self._span("contract_guard.review", contract_file=filename, contract_type=contract_type,
                        contract_language=language, scanner_model=self.model,
                        judge_model=self.verifier.judge_model,
                        faithfulness_threshold=self.verifier.threshold) as root:
            with self._span("contract.split_clauses", chars=len(contract_text)) as sp:
                clauses = split_contract(contract_text)
                self._set(sp, clauses=len(clauses), clause_ids=", ".join(c.id for c in clauses))

            with self._span("agent.scan", step="scan", findings_expected_max=8) as sp:
                raw = scan_contract(self.client, clauses, self.statutes, contract_type, model=self.model)
                self._set(sp, findings_returned=len(raw))

            items: list[dict] = []
            for i, f in enumerate(raw):
                items.append({"case_id": f"f{i}", "finding": f, "attempts": [], "dropped": False,
                              "last": None, "repair_rounds_used": 0})

            with self._span("verify.round.0", candidates=len(items)) as sp:
                verified_n = 0
                for it in items:
                    res = self.verifier.verify_finding(it["finding"], clauses, contract_type, language,
                                                       tracer=self.tracer, case_id=it["case_id"])
                    it["last"] = res
                    it["attempts"].append(_attempt_summary(0, res))
                    verified_n += int(res["decision"] == "verified")
                self._set(sp, verified=verified_n, needs_repair=len(items) - verified_n)

            repair_rounds_executed = 0
            for r in range(1, self.max_repair_rounds + 1):
                pending = [it for it in items if it["last"] and it["last"]["decision"] != "verified" and not it["dropped"]]
                if not pending:
                    break
                repair_rounds_executed = r
                cases = [{"case_id": it["case_id"], "finding": it["last"]["finding"],
                          "feedback": self.verifier.feedback_for_repair(it["last"])} for it in pending]
                with self._span(f"agent.repair.round.{r}", failing=len(cases)) as sp:
                    repaired = repair_findings(self.client, clauses, self.statutes, contract_type, cases, model=self.model)
                    self._set(sp, repaired_returned=len(repaired),
                              returned_case_ids=", ".join(str(x.get("case_id", "?")) for x in repaired))
                by_id = {str(x.get("case_id")): x for x in repaired if x.get("case_id") is not None}
                # fall back to positional matching if the model dropped case_id
                unmatched = [x for x in repaired if str(x.get("case_id")) not in {it["case_id"] for it in pending}]
                with self._span(f"verify.round.{r}", candidates=len(pending)) as sp:
                    verified_n = 0
                    for it in pending:
                        nf = by_id.get(it["case_id"])
                        if nf is None and unmatched:
                            nf = unmatched.pop(0)
                        if nf is None:
                            it["dropped"] = True
                            continue
                        nf = {k: v for k, v in nf.items() if k != "case_id"}
                        res = self.verifier.verify_finding(nf, clauses, contract_type, language,
                                                           tracer=self.tracer, case_id=it["case_id"])
                        it["finding"] = nf
                        it["last"] = res
                        it["repair_rounds_used"] = r
                        it["attempts"].append(_attempt_summary(r, res))
                        verified_n += int(res["decision"] == "verified")
                    self._set(sp, verified=verified_n, still_failing=len(pending) - verified_n)

            verified: list[dict] = []
            blocked: list[dict] = []
            for it in items:
                res = it["last"]
                if res and res["decision"] == "verified":
                    f = dict(res["finding"])
                    f["verification"] = {
                        "quote_check": res["quote_check"],
                        "statute_check": res["statute_check"],
                        "faithfulness": res["faithfulness"],
                        "corrected_attribution": res["corrected"],
                        "repair_rounds": it["repair_rounds_used"],
                        "attempts": len(it["attempts"]),
                    }
                    f["attempt_trail"] = it["attempts"]
                    verified.append(f)
                else:
                    reasons = [] if not res else [i for i in res["issues"] if i.get("severity") != "fixed"]
                    if it["dropped"]:
                        reasons.append({"code": "dropped_in_repair",
                                        "message": "Repair step dropped the finding: no exact quote supported it."})
                    blocked.append({
                        "case_id": it["case_id"],
                        "finding": it["finding"],
                        "reasons": reasons,
                        "faithfulness": res["faithfulness"] if res else None,
                        "attempts": it["attempts"],
                        "dropped": it["dropped"],
                    })

            # sort verified findings: risk (high>medium>low), then position in the contract
            order = {"high": 0, "medium": 1, "low": 2}
            verified.sort(key=lambda f: (order.get(str(f.get("risk_level", "")).lower(), 3),
                                         (f["verification"]["quote_check"].get("start") or 0)))
            scores = [f["verification"]["faithfulness"]["score"] for f in verified
                      if f["verification"]["faithfulness"].get("score") is not None]
            stats = {
                "initial_candidates": len(items),
                "verified": len(verified),
                "blocked": len(blocked),
                "repaired": sum(1 for f in verified if f["verification"]["repair_rounds"] > 0),
                "corrected_attribution": sum(1 for f in verified if f["verification"]["corrected_attribution"]),
                "repair_rounds_executed": repair_rounds_executed,
                "mean_faithfulness_verified": round(sum(scores) / len(scores), 3) if scores else None,
                "min_faithfulness_verified": min(scores) if scores else None,
                "initial_verified": sum(1 for it in items if it["attempts"] and it["attempts"][0]["decision"] == "verified"),
                "initial_failed": sum(1 for it in items if it["attempts"] and it["attempts"][0]["decision"] != "verified"),
            }
            self._set(root, **{f"contract_guard.{k}": (v if v is not None else -1) for k, v in stats.items()})

            report = {
                "project": "Contract Guard",
                "generated_at": started_at,
                "run_label": run_label,
                "contract": {
                    "filename": filename,
                    "type": contract_type,
                    "language": language,
                    "chars": len(contract_text),
                    "text": contract_text,
                    "clauses": [c.to_dict() for c in clauses],
                },
                "models": {"scanner": self.model, "judge": self.verifier.judge_model,
                           "faithfulness_threshold": self.verifier.threshold},
                "findings": verified,
                "blocked_claims": blocked,
                "stats": stats,
                "premise": "Contract Guard는 계약서 조항을 인용할 때 반드시 원문 그대로의 인용(verbatim quote)과 "
                           "관련 법령, 그리고 인용문이 설명을 뒷받침하는지에 대한 Future AGI faithfulness 평가를 "
                           "모두 통과한 경고만 검증된 경고로 출력합니다.",
            }
            return report


def _attempt_summary(round_no: int, res: dict) -> dict:
    return {
        "round": round_no,
        "decision": res["decision"],
        "quote_status": res["quote_check"]["status"],
        "found_clause": res["quote_check"]["clause_id"],
        "faithfulness_score": res["faithfulness"]["score"],
        "passed": res["faithfulness"]["passed"],
        "issue_codes": [i["code"] for i in res["issues"] if i.get("severity") != "fixed"],
        "quote": res["finding"].get("quote"),
        "explanation": res["finding"].get("explanation"),
        "statute_id": res["finding"].get("statute_id"),
    }
