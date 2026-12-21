import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.clauses import split_contract, verify_quote, normalize


class ClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ko_emp = (ROOT / "samples" / "ko_employment_contract.txt").read_text(encoding="utf-8")
        cls.ko_lease = (ROOT / "samples" / "ko_lease_contract.txt").read_text(encoding="utf-8")
        cls.en_emp = (ROOT / "samples" / "en_employment_contract.txt").read_text(encoding="utf-8")

    def test_split_korean_employment(self):
        clauses = split_contract(self.ko_emp)
        self.assertEqual(len(clauses), 10)
        self.assertEqual([c.id for c in clauses][:2], ["제1조", "제2조"])
        c5 = next(c for c in clauses if c.id == "제5조")
        self.assertEqual(c5.title, "위약금")
        self.assertTrue(c5.text.startswith("제5조(위약금)"))
        self.assertEqual(self.ko_emp[c5.start:c5.start + 3], "제5조")
        self.assertEqual(self.ko_emp[c5.start:c5.end], c5.text)

    def test_split_english(self):
        clauses = split_contract(self.en_emp)
        self.assertEqual(len(clauses), 10)
        self.assertEqual(clauses[0].id, "Article 1")
        self.assertEqual(clauses[-1].id, "Article 10")
        self.assertEqual(clauses[4].title, "Penalty")

    def test_exact_quote_ok_with_offsets(self):
        clauses = split_contract(self.ko_emp)
        q = "근로자가 계약기간 만료 전에 퇴사하는 경우, 근로자는 잔여 기간 임금의 3개월분에 해당하는 금액을 위약금으로 사용자에게 지급한다."
        r = verify_quote(q, "제5조", clauses)
        self.assertTrue(r.ok)
        self.assertEqual(r.status, "ok")
        self.assertEqual(r.clause_id, "제5조")
        self.assertEqual(self.ko_emp[r.start:r.end], q)

    def test_whitespace_normalised_quote(self):
        clauses = split_contract(self.ko_emp)
        q = "근로자가  계약기간 만료 전에  퇴사하는 경우"
        r = verify_quote(q, "제5조", clauses)
        self.assertTrue(r.ok)
        self.assertEqual(r.status, "ok")

    def test_paraphrase_rejected(self):
        clauses = split_contract(self.ko_emp)
        q = "회사 사정에 따라 연차휴가를 사용하지 못할 수 있고, 미사용 연차 수당도 지급하지 않는다."
        r = verify_quote(q, "제8조", clauses)
        self.assertFalse(r.ok)
        self.assertEqual(r.status, "quote_not_found")
        self.assertIsNotNone(r.closest)
        self.assertEqual(r.closest["clause_id"], "제8조")

    def test_misattributed_clause_corrected(self):
        clauses = split_contract(self.ko_emp)
        q = "근로자가 계약기간 만료 전에 퇴사하는 경우, 근로자는 잔여 기간 임금의 3개월분에 해당하는 금액을 위약금으로 사용자에게 지급한다."
        r = verify_quote(q, "제6조", clauses)
        self.assertTrue(r.ok)
        self.assertEqual(r.status, "clause_corrected")
        self.assertEqual(r.clause_id, "제5조")

    def test_fabricated_quote_rejected(self):
        clauses = split_contract(self.ko_emp)
        q = "근로자는 퇴사 시 잔여 기간 임금의 6개월분을 위약금으로 지급한다."
        r = verify_quote(q, "제5조", clauses)
        self.assertFalse(r.ok)
        self.assertEqual(r.status, "quote_not_found")

    def test_too_short_quote(self):
        clauses = split_contract(self.ko_emp)
        r = verify_quote("위약금", "제5조", clauses)
        self.assertFalse(r.ok)
        self.assertEqual(r.status, "quote_too_short")

    def test_english_quote(self):
        clauses = split_contract(self.en_emp)
        q = "If the Employee resigns before the end of the contract term, the Employee shall pay the Company an amount equal to three months of the remaining-term wage as a penalty."
        r = verify_quote(q, "Article 5", clauses)
        self.assertTrue(r.ok)
        self.assertEqual(self.en_emp[r.start:r.end], q)

    def test_lease_split(self):
        clauses = split_contract(self.ko_lease)
        self.assertEqual(len(clauses), 9)
        self.assertEqual(clauses[3].id, "제4조")
        self.assertEqual(clauses[3].title, "보증금의 반환")


if __name__ == "__main__":
    unittest.main()
