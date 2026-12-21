import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.clauses import split_contract
from contract_guard.verifier import Verifier, Faithfulness, load_statutes


class VerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / "samples" / "ko_employment_contract.txt").read_text(encoding="utf-8")
        cls.clauses = split_contract(cls.text)
        cls.verifier = Verifier(load_statutes())

    def finding(self, **kw):
        base = {
            "clause_id": "제5조",
            "quote": "근로자가 계약기간 만료 전에 퇴사하는 경우, 근로자는 잔여 기간 임금의 3개월분에 해당하는 금액을 위약금으로 사용자에게 지급한다.",
            "risk_level": "high", "risk_type": "penalty_stipulation", "statute_id": "LSA-20",
            "explanation": "이 조항은 계약기간 만료 전 퇴사 시 잔여 기간 임금의 3개월분을 위약금으로 지급하도록 정하고 있습니다.",
            "explanation_en": "Three months of wages as penalty.",
            "confidence": 0.9,
        }
        base.update(kw)
        return base

    def test_statute_valid(self):
        self.assertTrue(self.verifier.check_statute("LSA-20", "employment")["ok"])

    def test_statute_wrong_contract_type(self):
        r = self.verifier.check_statute("LSA-20", "lease")
        self.assertFalse(r["ok"])
        self.assertIn("not for lease", r["message"])

    def test_statute_unknown(self):
        self.assertFalse(self.verifier.check_statute("LSA-999", "employment")["ok"])

    def test_verified_when_checks_pass(self):
        fake = Faithfulness(score=1.0, passed=True, reason="ok")
        with patch.object(self.verifier, "judge_faithfulness", return_value=fake) as m:
            r = self.verifier.verify_finding(self.finding(), self.clauses, "employment", "ko")
        self.assertEqual(r["decision"], "verified")
        self.assertEqual(r["quote_check"]["status"], "ok")
        self.assertEqual(r["faithfulness"]["score"], 1.0)
        m.assert_called_once()
        # quote is returned as the original span from the contract text
        self.assertEqual(self.text[r["quote_check"]["start"]:r["quote_check"]["end"]], r["finding"]["quote"])

    def test_blocked_when_faithfulness_low(self):
        fake = Faithfulness(score=0.5, passed=False, reason="overstated")
        with patch.object(self.verifier, "judge_faithfulness", return_value=fake):
            r = self.verifier.verify_finding(self.finding(), self.clauses, "employment", "ko")
        self.assertEqual(r["decision"], "needs_repair")
        codes = [i["code"] for i in r["issues"]]
        self.assertIn("low_faithfulness", codes)
        fb = self.verifier.feedback_for_repair(r)
        self.assertIn("low_faithfulness", fb["problems"])

    def test_deterministic_failure_skips_judge(self):
        with patch.object(self.verifier, "judge_faithfulness", side_effect=AssertionError("should not be called")):
            r = self.verifier.verify_finding(self.finding(quote="근로자는 퇴사 시 잔여 기간 임금의 6개월분을 위약금으로 지급한다."), self.clauses, "employment", "ko")
        self.assertNotEqual(r["decision"], "verified")
        self.assertEqual(r["quote_check"]["status"], "quote_not_found")
        self.assertTrue(r["faithfulness"]["skipped"])
        fb = self.verifier.feedback_for_repair(r)
        self.assertIn("quote_not_found", fb["problems"])
        self.assertTrue(any("Closest text" in s for s in fb["instructions"]))

    def test_clause_corrected_is_verified_but_flagged(self):
        fake = Faithfulness(score=1.0, passed=True, reason="ok")
        with patch.object(self.verifier, "judge_faithfulness", return_value=fake):
            r = self.verifier.verify_finding(self.finding(clause_id="제6조"), self.clauses, "employment", "ko")
        self.assertEqual(r["decision"], "verified")
        self.assertTrue(r["corrected"])
        self.assertEqual(r["finding"]["clause_id"], "제5조")

    def test_wrong_statute_blocks(self):
        fake = Faithfulness(score=1.0, passed=True, reason="ok")
        with patch.object(self.verifier, "judge_faithfulness", return_value=fake):
            r = self.verifier.verify_finding(self.finding(statute_id="LSA-20"), self.clauses, "lease", "ko")
        self.assertNotEqual(r["decision"], "verified")
        self.assertIn("statute_invalid", [i["code"] for i in r["issues"]])


if __name__ == "__main__":
    unittest.main()
