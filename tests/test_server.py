import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.server import resolve_sample


class ServerTests(unittest.TestCase):
    def test_valid_samples(self):
        for name in ("ko_employment_contract.txt", "ko_lease_contract.txt", "en_employment_contract.txt"):
            fp = resolve_sample(name)
            self.assertIsNotNone(fp)
            self.assertTrue(fp.is_file())

    def test_rejects_traversal_and_non_txt(self):
        for name in ("../README.md", "../../etc/passwd", "..\\README.md", "sub/x.txt", ".env",
                     "gold.json", "ko_employment_contract.txt/../../README.md", "", "/etc/passwd"):
            self.assertIsNone(resolve_sample(name), name)


if __name__ == "__main__":
    unittest.main()
