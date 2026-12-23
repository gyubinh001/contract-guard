"""Run the Contract Guard evaluation: baseline vs guarded, plus the verifier test set.

Usage:
    python eval/run_eval.py                      # everything (may take several minutes)
    python eval/run_eval.py --step guarded --contract ko_employment_contract.txt
    python eval/run_eval.py --step baseline --contract ko_lease_contract.txt
    python eval/run_eval.py --step suite
    python eval/run_eval.py --step finalize

Each step caches its output under eval/cache/ so a long run can be split.
Outputs:
    eval/results.json          machine-readable numbers
    docs/eval-results.md       human-readable tables
    docs/demo/                 static pages rendered from the real runs
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.agent import ContractGuard, detect_language          # noqa: E402
from contract_guard.clauses import split_contract                         # noqa: E402
from contract_guard.llm import get_client, baseline_scan, DEFAULT_MODEL   # noqa: E402
from contract_guard.report import (render_markdown, render_report_html, render_index_html,
                                   render_suite_html, render_baseline_html, demo_nav)  # noqa: E402
from contract_guard.tracing import start_tracing, render_trace_html       # noqa: E402
from contract_guard.verifier import Verifier, load_statutes               # noqa: E402

SAMPLES = ROOT / "samples"
GOLD = json.loads((SAMPLES / "gold.json").read_text(encoding="utf-8"))
SLUGS = {
    "ko_employment_contract.txt": "ko_employment",
    "ko_lease_contract.txt": "ko_lease",
    "en_employment_contract.txt": "en_employment",
}
CACHE = ROOT / "eval" / "cache"
DOCS_DEMO = ROOT / "docs" / "demo"


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def baseline_metrics(findings, clauses, contract_type, language, verifier):
    rows = []
    for f in findings:
        r = verifier.verify_finding(f, clauses, contract_type, language)
        qc = r["quote_check"]
        rows.append({
            "clause_id": f.get("clause_id"),
            "quote": f.get("quote"),
            "explanation": f.get("explanation"),
            "statute_id": f.get("statute_id"),
            "quote_status": qc["status"],
            "exact_quote": bool(qc["ok"]),
            "correct_clause": qc["status"] == "ok",
            "faithfulness_score": r["faithfulness"]["score"],
            "faithfulness_passed": r["faithfulness"]["passed"],
            "statute_ok": r["statute_check"]["ok"],
            "passed_all": r["decision"] == "verified",
            "issue_codes": [i["code"] for i in r["issues"] if i.get("severity") != "fixed"],
        })
    n = len(rows)
    return {
        "findings": n,
        "exact_quote_count": sum(r["exact_quote"] for r in rows),
        "correct_clause_count": sum(r["correct_clause"] for r in rows),
        "statute_ok_count": sum(r["statute_ok"] for r in rows),
        "faithfulness_passed_count": sum(r["faithfulness_passed"] for r in rows),
        "passed_all_count": sum(r["passed_all"] for r in rows),
        "exact_quote_rate": round(100 * sum(r["exact_quote"] for r in rows) / n, 1) if n else None,
        "pass_rate": round(100 * sum(r["passed_all"] for r in rows) / n, 1) if n else None,
        "mean_faithfulness": _mean([r["faithfulness_score"] for r in rows]),
        "rows": rows,
    }


def step_guarded(fnames, verifier, client, max_repair_rounds=2):
    CACHE.mkdir(parents=True, exist_ok=True)
    DOCS_DEMO.mkdir(parents=True, exist_ok=True)
    for fname in fnames:
        slug = SLUGS[fname]
        gold = GOLD[fname]
        text = (SAMPLES / fname).read_text(encoding="utf-8")
        ctype = gold["contract_type"]
        lang = detect_language(text)
        print(f"[guarded] {fname} ...", flush=True)

        tracer = start_tracing(project_name="contract-guard")
        guard = ContractGuard(client=client, verifier=verifier, tracer=tracer,
                              max_repair_rounds=max_repair_rounds)
        report = guard.review(text, filename=fname, contract_type=ctype, language=lang, run_label="eval")
        tracer.flush()
        spans = list(tracer.collector.spans)
        trace_html = render_trace_html(spans, title=f"Contract Guard — Future AGI trace — {fname}",
                                       nav_html=demo_nav("trace", report_href=f"report_{slug}.html"))
        tracer.shutdown()

        gold_clauses = set(gold["risky_clauses"])
        verified_clauses = {f["clause_id"] for f in report["findings"]}
        report["gold"] = {
            "risky_clauses": gold["risky_clauses"],
            "covered": sorted(gold_clauses & verified_clauses),
            "missed": sorted(gold_clauses - verified_clauses),
            "extra": sorted(verified_clauses - gold_clauses),
            "recall": round(len(gold_clauses & verified_clauses) / len(gold_clauses), 3),
        }
        report_html = render_report_html(report, trace_html="", title=f"Contract Guard — {fname}",
                                          nav_html=demo_nav("report", report_href=f"report_{slug}.html"),
                                          trace_href=f"trace_{slug}.html")
        (CACHE / f"guarded_{slug}.json").write_text(json.dumps({"report": report, "spans": spans}, ensure_ascii=False), encoding="utf-8")
        (CACHE / f"report_{slug}.html").write_text(report_html, encoding="utf-8")
        (CACHE / f"trace_{slug}.html").write_text(trace_html, encoding="utf-8")
        (DOCS_DEMO / f"report_{slug}.html").write_text(report_html, encoding="utf-8")
        (DOCS_DEMO / f"trace_{slug}.html").write_text(trace_html, encoding="utf-8")
        print(f"    verified={report['stats']['verified']} blocked={report['stats']['blocked']} "
              f"repaired={report['stats']['repaired']} mean_faith={report['stats']['mean_faithfulness_verified']} "
              f"recall={report['gold']['recall']}", flush=True)
        time.sleep(1)


def step_baseline(fnames, verifier, client):
    CACHE.mkdir(parents=True, exist_ok=True)
    statutes = verifier.statutes
    for fname in fnames:
        slug = SLUGS[fname]
        gold = GOLD[fname]
        text = (SAMPLES / fname).read_text(encoding="utf-8")
        ctype = gold["contract_type"]
        lang = detect_language(text)
        print(f"[baseline] {fname} ...", flush=True)
        clauses = split_contract(text)
        bfs = baseline_scan(client, text, clauses, statutes, ctype)
        bm = baseline_metrics(bfs, clauses, ctype, lang, verifier)
        (CACHE / f"baseline_{slug}.json").write_text(json.dumps(bm, ensure_ascii=False), encoding="utf-8")
        print(f"    baseline findings={bm['findings']} exact_quote_rate={bm['exact_quote_rate']} "
              f"pass_rate={bm['pass_rate']} mean_faith={bm['mean_faithfulness']}", flush=True)
        time.sleep(1)


def step_suite(verifier):
    CACHE.mkdir(parents=True, exist_ok=True)
    suite = json.loads((ROOT / "eval" / "verifier_cases.json").read_text(encoding="utf-8"))["cases"]
    contracts_cache = {fn: (SAMPLES / fn).read_text(encoding="utf-8") for fn in GOLD}
    suite_results = []
    print("[verifier suite] running ...", flush=True)
    for case in suite:
        text = contracts_cache[case["contract"]]
        clauses = split_contract(text)
        res = verifier.verify_finding(case["finding"], clauses, case["contract_type"], case["language"])
        codes = [i["code"] for i in res["issues"]]
        decision = res["decision"]
        verdict = "verified" if decision == "verified" else "blocked"
        if res.get("corrected"):
            verdict = "clause_corrected"
        if case["expect"] == "verified":
            ok = decision == "verified" and not res.get("corrected")
        elif case["expect"] == "blocked":
            ok = decision != "verified" and any(c in codes for c in case["expect_codes"])
        else:  # clause_corrected
            ok = decision == "verified" and res.get("corrected") and "clause_corrected" in codes
        suite_results.append({
            "id": case["id"], "attack": case.get("attack", "valid"), "contract": case["contract"],
            "expect": case["expect"], "expect_codes": case["expect_codes"],
            "verdict": verdict, "decision": decision, "codes": codes,
            "faithfulness_score": res["faithfulness"]["score"],
            "faithfulness_passed": res["faithfulness"]["passed"],
            "quote_status": res["quote_check"]["status"],
            "found_clause": res["quote_check"]["clause_id"],
            "explanation": case["finding"].get("explanation"),
            "quote": case["finding"].get("quote"),
            "statute_id": case["finding"].get("statute_id"),
            "passed_expected": bool(ok),
        })
        print(f"    {case['id']} [{case.get('attack','valid')}] expect={case['expect']} "
              f"verdict={verdict} codes={codes} faith={res['faithfulness']['score']} ok={ok}", flush=True)
        time.sleep(0.5)
    (CACHE / "suite.json").write_text(json.dumps(suite_results, ensure_ascii=False, indent=2), encoding="utf-8")


def step_finalize(verifier):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    reports: dict[str, dict] = {}
    baseline: dict[str, dict] = {}
    docs_demo = DOCS_DEMO
    docs_demo.mkdir(parents=True, exist_ok=True)
    for fname in GOLD:
        slug = SLUGS[fname]
        gp = CACHE / f"guarded_{slug}.json"
        if gp.exists():
            obj = json.loads(gp.read_text(encoding="utf-8"))
            reports[slug] = obj["report"]
        bp = CACHE / f"baseline_{slug}.json"
        if bp.exists():
            baseline[slug] = json.loads(bp.read_text(encoding="utf-8"))
    suite_results = []
    if (CACHE / "suite.json").exists():
        suite_results = json.loads((CACHE / "suite.json").read_text(encoding="utf-8"))

    baseline_total = sum(b["findings"] for b in baseline.values()) if baseline else 0
    baseline_exact = sum(b["exact_quote_count"] for b in baseline.values()) if baseline else 0
    baseline_pass = sum(b["passed_all_count"] for b in baseline.values()) if baseline else 0
    all_base_scores = [r["faithfulness_score"] for b in baseline.values() for r in b["rows"]]
    baseline_agg = {
        "findings": baseline_total,
        "exact_quote_rate": round(100 * baseline_exact / baseline_total, 1) if baseline_total else None,
        "pass_rate": round(100 * baseline_pass / baseline_total, 1) if baseline_total else None,
        "mean_faithfulness": _mean(all_base_scores),
        "passed_all_count": baseline_pass,
        "exact_quote_count": baseline_exact,
    }
    verified_total = sum(r["stats"]["verified"] for r in reports.values()) if reports else 0
    blocked_total = sum(r["stats"]["blocked"] for r in reports.values()) if reports else 0
    repaired_total = sum(r["stats"]["repaired"] for r in reports.values()) if reports else 0
    guard_scores = [f["verification"]["faithfulness"]["score"] for r in reports.values() for f in r["findings"]]
    guarded_agg = {
        "verified": verified_total,
        "blocked": blocked_total,
        "repaired": repaired_total,
        "mean_faithfulness": _mean(guard_scores),
        "min_faithfulness": min([s for s in guard_scores if s is not None], default=None),
        "exact_quote_rate": 100.0 if verified_total else None,
        "initial_candidates": sum(r["stats"]["initial_candidates"] for r in reports.values()) if reports else 0,
    }
    suite_ok = sum(s["passed_expected"] for s in suite_results)
    results = {
        "generated_at": stamp,
        "scanner_model": DEFAULT_MODEL,
        "judge_model": verifier.judge_model,
        "faithfulness_threshold": verifier.threshold,
        "baseline": baseline,
        "baseline_aggregate": baseline_agg,
        "guarded": {k: {kk: vv for kk, vv in r["stats"].items()} | {"gold": r["gold"]} for k, r in reports.items()},
        "guarded_aggregate": guarded_agg,
        "verifier_suite": suite_results,
        "verifier_suite_summary": {"total": len(suite_results), "passed_expected": suite_ok,
                                   "failed_expected": len(suite_results) - suite_ok},
    }
    (ROOT / "eval" / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (docs_demo / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (docs_demo / "data.json").write_text(json.dumps({
        "results": results,
        "reports": {k: {kk: vv for kk, vv in r.items() if kk != "contract"} |
                    {"contract": {kk: vv for kk, vv in r["contract"].items() if kk != "text"}} for k, r in reports.items()},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "eval-results.md").write_text(_render_results_md(results, reports), encoding="utf-8")
    meta = {
        "verified": verified_total, "blocked": blocked_total, "repaired": repaired_total,
        "mean_faithfulness": guarded_agg["mean_faithfulness"],
        "baseline_findings": baseline_total,
        "baseline_exact_rate": f"{baseline_agg['exact_quote_rate']}%" if baseline_agg["exact_quote_rate"] is not None else "—",
        "baseline_mean_faithfulness": baseline_agg["mean_faithfulness"],
        "baseline_pass_rate": f"{baseline_agg['pass_rate']}%" if baseline_agg["pass_rate"] is not None else "—",
        "suite_ok": results["verifier_suite_summary"]["passed_expected"],
        "suite_total": results["verifier_suite_summary"]["total"],
        "suite_blocked": sum(1 for x in results.get("verifier_suite", []) if x.get("verdict") == "blocked"),
        "suite_corrected": sum(1 for x in results.get("verifier_suite", []) if x.get("verdict") == "clause_corrected"),
    }
    (docs_demo / "index.html").write_text(render_index_html(list(reports.values()), meta), encoding="utf-8")
    (docs_demo / "verifier_suite.html").write_text(render_suite_html(results), encoding="utf-8")
    (docs_demo / "baseline.html").write_text(render_baseline_html(results), encoding="utf-8")
    print("FINALIZED", json.dumps({"guarded": guarded_agg, "baseline": baseline_agg,
                                   "suite": results["verifier_suite_summary"]}, ensure_ascii=False), flush=True)


def _render_results_md(results: dict, reports: dict) -> str:
    g = results["guarded_aggregate"]
    b = results["baseline_aggregate"]
    out = ["# Contract Guard — evaluation results\n",
           f"_Generated {results['generated_at']} · scanner `{results['scanner_model']}` · judge `{results['judge_model']}` · faithfulness threshold {results['faithfulness_threshold']}_\n",
           "## Baseline (single-shot LLM review) vs Contract Guard (verified + repaired)\n",
           "| | Baseline | Contract Guard |\n|---|---|---|",
           f"| Candidate findings | {b['findings']} | {g.get('initial_candidates')} |",
           f"| Verified warnings | {b['passed_all_count'] if b['passed_all_count'] is not None else '—'} | **{g['verified']}** |",
           f"| Blocked / failed | {(b['findings'] - (b['passed_all_count'] or 0)) if b['findings'] else '—'} | {g['blocked']} |",
           f"| Exact-quote rate | {b['exact_quote_rate']}% | 100% (verified output) |",
           f"| Pass rate under same verifier | {b['pass_rate']}% | 100% |",
           f"| Mean faithfulness | {b['mean_faithfulness']} | **{g['mean_faithfulness']}** |",
           f"| Min faithfulness | — | {g['min_faithfulness']} |",
           f"| Repaired after eval feedback | 0 (no repair step) | {g['repaired']} |",
           "\n> Baseline: a normal one-shot reviewer prompt asking for a clause number, a short quote, a statute and an explanation, with no verbatim rule, verifier or repair loop. Both columns are scored by the same verifier and the same Future AGI `ai-evaluation` faithfulness judge.\n"]
    out.append("### Per-contract (Contract Guard)\n")
    out.append("| Contract | Gold risky clauses | Verified | Blocked | Repaired | Recall | Mean faithfulness |\n|---|---|---|---|---|---|---|")
    for slug, r in reports.items():
        s = r["stats"]
        out.append(f"| {r['contract']['filename']} | {len(r['gold']['risky_clauses'])} | {s['verified']} | {s['blocked']} | {s['repaired']} | {r['gold']['recall']} | {s['mean_faithfulness_verified']} |")
    out.append("\n### Per-contract (Baseline)\n")
    out.append("| Contract | Findings | Exact quote | Correct clause | Pass all | Mean faithfulness |\n|---|---|---|---|---|---|")
    for slug, bm in results["baseline"].items():
        out.append(f"| {slug} | {bm['findings']} | {bm['exact_quote_count']}/{bm['findings']} ({bm['exact_quote_rate']}%) | {bm['correct_clause_count']} | {bm['passed_all_count']} | {bm['mean_faithfulness']} |")
    out.append("\n## Verifier test set (red-team cases)\n")
    ss = results["verifier_suite_summary"]
    out.append(f"**{ss['passed_expected']} / {ss['total']}** cases behaved as expected.\n")
    out.append("| ID | Attack | Expect | Verdict | Issue codes | Faithfulness | OK |\n|---|---|---|---|---|---|---|")
    for s in results["verifier_suite"]:
        out.append(f"| {s['id']} | {s['attack']} | {s['expect']} | {s['verdict']} | {', '.join(s['codes']) or '—'} | {s['faithfulness_score']} | {'PASS' if s['passed_expected'] else 'FAIL'} |")
    out.append("\n> The test set mixes valid findings (must pass), fabricated/paraphrased quotes, misattributed clauses (must be corrected), wrong statutes, too-short quotes, contradicted claims and overstated explanations that add facts not present in the quoted clause or statute.\n")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", choices=["all", "guarded", "baseline", "suite", "finalize"], default="all")
    ap.add_argument("--contract", default=None, help="file name under samples/ (for guarded/baseline steps)")
    ap.add_argument("--max-repair-rounds", type=int, default=2)
    args = ap.parse_args()

    statutes = load_statutes()
    verifier = Verifier(statutes)
    client = None if args.step in ("finalize",) else get_client()
    fnames = [args.contract] if args.contract else list(GOLD.keys())

    if args.step in ("all", "guarded"):
        step_guarded(fnames, verifier, client, args.max_repair_rounds)
    if args.step in ("all", "baseline"):
        step_baseline(fnames, verifier, client)
    if args.step in ("all", "suite"):
        step_suite(verifier)
    if args.step in ("all", "finalize"):
        step_finalize(verifier)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
