import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.report import (demo_nav, highlight_contract, nav_bar, render_index_html,
                                   render_report_html, render_suite_html, render_baseline_html, _e)
from contract_guard.tracing import render_trace_html


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cache = ROOT / "eval" / "cache" / "guarded_ko_employment.json"
        if cache.exists():
            obj = json.loads(cache.read_text(encoding="utf-8"))
            cls.report, cls.spans = obj["report"], obj["spans"]
        else:  # minimal fallback report so the tests do not depend on ignored cache files
            cls.report = {"contract": {"filename": "x.txt", "type": "employment", "language": "ko", "chars": 5,
                                       "text": "abcde", "clauses": []},
                          "models": {"scanner": "m", "judge": "j", "faithfulness_threshold": 0.8},
                          "generated_at": "t", "findings": [], "blocked_claims": [],
                          "stats": {"verified": 0, "blocked": 0, "repaired": 0, "mean_faithfulness_verified": None,
                                    "min_faithfulness_verified": None, "initial_candidates": 0}}
            cls.spans = []

    def test_escaping(self):
        self.assertEqual(_e("<script>&\"'"), "&lt;script&gt;&amp;&quot;&#x27;")

    def test_highlight_contract_offsets(self):
        out = highlight_contract("hello world", [{"start": 6, "end": 11, "cls": "hl-high", "title": "t"}])
        self.assertIn("<mark class='hl-high' title=\"t\">world</mark>", out)
        self.assertTrue(out.startswith("hello "))

    def test_nav_bar_and_demo_nav(self):
        n = nav_bar("← Back", "index.html", [("Verifier", "verifier.html")])
        self.assertIn("cg-nav", n)
        self.assertIn("href='verifier.html'", n)
        d = demo_nav("suite")
        self.assertIn("verifier.html", d)
        self.assertIn("youtu.be/aV0Q0Qz6iBk", d)
        self.assertNotIn("verifier_suite.html'", d.replace("index.html'", ""))  # active page omitted

    def test_report_html_nav_and_trace_link(self):
        html = render_report_html(self.report, title="T", nav_html=demo_nav("report", "report_x.html"),
                                  trace_href="trace_x.html")
        self.assertIn("cg-nav", html)
        self.assertIn("trace_x.html", html)
        self.assertIn("Open Future AGI trace", html)
        self.assertNotIn("<script>alert", html)

    def test_trace_html_nav(self):
        if not self.spans:
            self.skipTest("no cached spans")
        html = render_trace_html(self.spans, title="Tr", nav_html=demo_nav("trace", "report_x.html"))
        self.assertIn("cg-nav", html)
        self.assertIn("Contract Guard", html)
        self.assertIn("<h1>Tr</h1>", html)

    def test_suite_and_baseline_have_nav(self):
        results = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))
        s = render_suite_html(results)
        b = render_baseline_html(results)
        for page in (s, b):
            self.assertIn("cg-nav", page)
            self.assertIn("verifier.html", page)
        self.assertIn("18 / 18", s)

    def test_index_has_video_and_verifier_links(self):
        cache = [ROOT / "eval" / "cache" / f"guarded_{slug}.json"
                 for slug in ("ko_employment", "ko_lease", "en_employment")]
        if all(p.exists() for p in cache):
            reports = [json.loads(p.read_text(encoding="utf-8"))["report"] for p in cache]
        else:  # CI has no ignored eval/cache: build minimal report objects with the fields index uses
            reports = [{
                "contract": {"filename": f"{slug}_contract.txt", "type": "employment", "language": "ko"},
                "stats": {"initial_candidates": 5, "verified": 5, "repaired": 0, "mean_faithfulness_verified": 1.0},
                "gold": {"recall": 1.0},
            } for slug in ("ko_employment", "ko_lease", "en_employment")]
        meta = {"verified": 14, "repaired": 5, "suite_ok": 18, "suite_total": 18, "mean_faithfulness": 1.0,
                "baseline_findings": 14, "baseline_exact_rate": "100.0%", "baseline_pass_rate": "21.4%",
                "baseline_mean_faithfulness": 0.357, "suite_blocked": 10, "suite_corrected": 2}
        html = render_index_html(reports, meta)
        self.assertIn("verifier.html", html)
        self.assertIn("youtu.be/aV0Q0Qz6iBk", html)
        self.assertIn("demo_thumbnail.jpg", html)
        self.assertIn("14", html)
        self.assertIn("18/18", html)


if __name__ == "__main__":
    unittest.main()
