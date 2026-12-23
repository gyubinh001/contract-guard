#!/usr/bin/env python3
"""Re-render docs/demo/ from the cached real runs without any API calls.

Reads eval/results.json (kept as-is, including its generated_at) and the cached
guarded runs under eval/cache/, then rewrites the static HTML pages using the
current renderers (navigation, trace links, video embed, etc.).

    python tools/rebuild_static_demo.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.report import (demo_nav, render_index_html, render_report_html,  # noqa: E402
                                   render_suite_html, render_baseline_html)
from contract_guard.tracing import render_trace_html  # noqa: E402

CACHE = ROOT / "eval" / "cache"
DEMO = ROOT / "docs" / "demo"
ORDER = ["ko_employment", "ko_lease", "en_employment"]


def main() -> int:
    results = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))
    reports = []
    for slug in ORDER:
        obj = json.loads((CACHE / f"guarded_{slug}.json").read_text(encoding="utf-8"))
        report, spans = obj["report"], obj["spans"]
        reports.append(report)
        fname = report["contract"]["filename"]
        report_html = render_report_html(
            report, trace_html="", title=f"Contract Guard — {fname}",
            nav_html=demo_nav("report", report_href=f"report_{slug}.html"),
            trace_href=f"trace_{slug}.html",
        )
        trace_html = render_trace_html(
            spans, title=f"Contract Guard — Future AGI trace — {fname}",
            nav_html=demo_nav("trace", report_href=f"report_{slug}.html"),
        )
        (DEMO / f"report_{slug}.html").write_text(report_html, encoding="utf-8")
        (DEMO / f"trace_{slug}.html").write_text(trace_html, encoding="utf-8")
        print(f"{slug}: report + trace ({len(spans)} spans)")

    g = results["guarded_aggregate"]
    b = results["baseline_aggregate"]
    suite = results.get("verifier_suite", [])
    ss = results.get("verifier_suite_summary", {})
    meta = {
        "verified": g.get("verified", 0), "blocked": g.get("blocked", 0), "repaired": g.get("repaired", 0),
        "mean_faithfulness": g.get("mean_faithfulness"),
        "baseline_findings": b.get("findings", 0),
        "baseline_exact_rate": f"{b.get('exact_quote_rate')}%" if b.get("exact_quote_rate") is not None else "—",
        "baseline_mean_faithfulness": b.get("mean_faithfulness"),
        "baseline_pass_rate": f"{b.get('pass_rate')}%" if b.get("pass_rate") is not None else "—",
        "suite_ok": ss.get("passed_expected", 0), "suite_total": ss.get("total", 0),
        "suite_blocked": sum(1 for x in suite if x.get("verdict") == "blocked"),
        "suite_corrected": sum(1 for x in suite if x.get("verdict") == "clause_corrected"),
    }
    (DEMO / "index.html").write_text(render_index_html(reports, meta), encoding="utf-8")
    (DEMO / "verifier_suite.html").write_text(render_suite_html(results), encoding="utf-8")
    (DEMO / "baseline.html").write_text(render_baseline_html(results), encoding="utf-8")
    print("index, verifier_suite, baseline written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
