"""Command line entry point for Contract Guard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import ContractGuard, detect_language
from .llm import get_client, DEFAULT_MODEL
from .report import render_markdown, render_report_html
from .tracing import start_tracing, render_trace_html
from .verifier import Verifier, load_statutes


def cmd_review(args) -> int:
    text = Path(args.contract).read_text(encoding="utf-8")
    outdir = Path(args.out) if args.out else Path("runs") / Path(args.contract).stem
    outdir.mkdir(parents=True, exist_ok=True)
    ctype = args.type or ("lease" if any(k in text for k in ("임대차", "임대인", "보증금", "차임")) else "employment")
    lang = detect_language(text)

    tracer = None
    if not args.no_trace:
        tracer = start_tracing(project_name="contract-guard")
    guard = ContractGuard(client=get_client(), verifier=Verifier(load_statutes()), tracer=tracer,
                          max_repair_rounds=args.max_repair_rounds)
    report = guard.review(text, filename=Path(args.contract).name, contract_type=ctype, language=lang,
                          run_label="cli")
    spans = []
    if tracer is not None:
        tracer.flush()
        spans = list(tracer.collector.spans)
        tracer.shutdown()

    (outdir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_markdown(report)
    (outdir / "report.md").write_text(md, encoding="utf-8")
    trace_html = render_trace_html(spans, title=f"Contract Guard — Future AGI trace — {Path(args.contract).name}") if spans else ""
    (outdir / "report.html").write_text(render_report_html(report, trace_html=""), encoding="utf-8")
    if spans:
        (outdir / "trace.json").write_text(json.dumps(spans, ensure_ascii=False, indent=2), encoding="utf-8")
        (outdir / "trace.html").write_text(trace_html, encoding="utf-8")

    s = report["stats"]
    print(f"\nContract Guard — {Path(args.contract).name} ({ctype}, {lang})")
    print(f"  raw scanner candidates : {s['initial_candidates']}")
    print(f"  verified warnings      : {s['verified']}")
    print(f"  blocked by verifier    : {s['blocked']}")
    print(f"  repaired after evals   : {s['repaired']}")
    print(f"  mean faithfulness      : {s['mean_faithfulness_verified']} (min {s['min_faithfulness_verified']})")
    print(f"  files                  : {outdir}/report.md · report.html" + (" · trace.html" if spans else ""))
    if args.print_md:
        print("\n" + md)
    return 0


def cmd_serve(args) -> int:
    from .server import serve
    serve(host=args.host, port=args.port)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="contract-guard",
                                 description="Contract Guard — citation-verified contract clause review agent")
    ap.add_argument("--version", action="version", version="contract-guard 1.0.0")
    sub = ap.add_subparsers(dest="command", required=True)

    r = sub.add_parser("review", help="review one contract text file")
    r.add_argument("contract")
    r.add_argument("--type", choices=["employment", "lease"], default=None)
    r.add_argument("--out", default=None)
    r.add_argument("--no-trace", action="store_true")
    r.add_argument("--max-repair-rounds", type=int, default=2)
    r.add_argument("--print-md", action="store_true")
    r.set_defaults(func=cmd_review)

    s = sub.add_parser("serve", help="run the local web demo (http://127.0.0.1:8765)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(func=cmd_serve)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
