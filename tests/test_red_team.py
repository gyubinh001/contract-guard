"""Offline regression test for the 18-case verifier red-team set.

The quote and statute gates are deterministic. For the faithfulness gate the
test injects the score recorded by the real Future AGI eval run on 2026-12-21
(eval/results.json), so the whole 18-case suite runs without an API key.

A deterministic failure must never call the judge at all.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.clauses import split_contract
from contract_guard.verifier import Faithfulness, Verifier, load_statutes


class RedTeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((ROOT / "eval" / "verifier_cases.json").read_text(encoding="utf-8"))["cases"]
        recorded = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))["verifier_suite"]
        cls.recorded = {s["id"]: s for s in recorded}
        cls.verifier = Verifier(load_statutes())
        cls.texts = {fn: (ROOT / "samples" / fn).read_text(encoding="utf-8") for fn in
                     ("ko_employment_contract.txt", "ko_lease_contract.txt", "en_employment_contract.txt")}

    def test_all_18_cases_offline(self):
        for case in self.cases:
            with self.subTest(case=case["id"], attack=case.get("attack")):
                rec = self.recorded[case["id"]]
                score = rec["faithfulness_score"]
                clauses = split_contract(self.texts[case["contract"]])
                if score is None:
                    # deterministic gate must fail before the judge is consulted
                    patch_ctx = patch.object(self.verifier, "judge_faithfulness",
                                             side_effect=AssertionError("judge called after deterministic failure"))
                else:
                    fake = Faithfulness(score=score, passed=score >= self.verifier.threshold, reason="recorded score")
                    patch_ctx = patch.object(self.verifier, "judge_faithfulness", return_value=fake)
                with patch_ctx:
                    res = self.verifier.verify_finding(case["finding"], clauses, case["contract_type"], case["language"])
                codes = [i["code"] for i in res["issues"]]
                decision = res["decision"]
                verdict = "verified" if decision == "verified" else "blocked"
                if res.get("corrected"):
                    verdict = "clause_corrected"
                expectation = case["expect"]
                if expectation == "verified":
                    ok = decision == "verified" and not res.get("corrected")
                elif expectation == "blocked":
                    ok = decision != "verified" and any(c in codes for c in case["expect_codes"])
                else:  # clause_corrected
                    ok = decision == "verified" and bool(res.get("corrected")) and "clause_corrected" in codes
                self.assertTrue(ok, f"{case['id']}: verdict={verdict} codes={codes} expected={expectation}")
                self.assertEqual(verdict, rec["verdict"], f"{case['id']}: recorded verdict mismatch")


if __name__ == "__main__":
    unittest.main()
