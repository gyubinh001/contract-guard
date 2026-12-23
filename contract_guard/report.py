"""Markdown and HTML rendering of a Contract Guard report."""

from __future__ import annotations

import html
import json
from typing import Optional

RISK_LABEL = {"high": "HIGH", "medium": "MEDIUM", "low": "LOW"}

REPO_URL = "https://github.com/gyubinh001/contract-guard"
SITE_URL = "https://gyubinh001.github.io/contract-guard"
VIDEO_URL = "https://youtu.be/aV0Q0Qz6iBk"
DEMO_URL = f"{SITE_URL}/demo/"
VERIFIER_URL = f"{DEMO_URL}verifier.html"

NAV_CSS = """
 .cg-nav{display:flex;justify-content:space-between;gap:10px 14px;flex-wrap:wrap;align-items:center;background:#0b1020;color:#e8ecf8;border:1px solid #26314f;border-radius:12px;padding:9px 14px;margin:0 0 18px;font-size:13px;line-height:1.4}
 .cg-nav a{color:#cfe0ff;text-decoration:none} .cg-nav a:hover{text-decoration:underline}
 .cg-nav .brand{color:#fff;font-weight:700;margin-right:12px} .cg-nav .links{display:flex;gap:6px 14px;flex-wrap:wrap}
"""


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def nav_bar(brand_label: str, brand_href: str, links: list[tuple[str, str]]) -> str:
    """A compact top navigation bar that works on both the dark and light pages."""
    items = "".join(f"<a href='{_e(href)}'>{_e(label)}</a>" for label, href in links)
    return (f"<nav class='cg-nav'><a class='brand' href='{_e(brand_href)}'>{_e(brand_label)}</a>"
            f"<span class='links'>{items}</span></nav>")


def demo_nav(active: str = "index", report_href: Optional[str] = None) -> str:
    """Navigation shared by the static demo pages (docs/demo/)."""
    links: list[tuple[str, str]] = []
    if active != "index":
        links.append(("Index", "index.html"))
    if report_href:
        links.append(("Report", report_href))
    if active != "verifier":
        links.append(("Interactive verifier", "verifier.html"))
    if active != "suite":
        links.append(("Red-team suite", "verifier_suite.html"))
    if active != "baseline":
        links.append(("Baseline", "baseline.html"))
    links.extend([("▶ Demo video", VIDEO_URL), ("GitHub", REPO_URL)])
    return nav_bar("← Contract Guard", "index.html", links)


def render_markdown(report: dict) -> str:
    c = report["contract"]
    s = report["stats"]
    out = []
    out.append(f"# Contract Guard report — `{c['filename']}`\n")
    out.append(f"- Contract type: **{c['type']}** · language: **{c['language']}** · {c['chars']} characters · {len(c['clauses'])} clauses")
    out.append(f"- Scanner: `{report['models']['scanner']}` · Faithfulness judge: `{report['models']['judge']}` (threshold {report['models']['faithfulness_threshold']})")
    out.append(f"- Generated: {report['generated_at']}\n")
    out.append("## Summary\n")
    out.append("| Metric | Value |\n|---|---|\n"
               f"| Candidate findings from scanner | {s['initial_candidates']} |\n"
               f"| **Verified warnings** | **{s['verified']}** |\n"
               f"| **Blocked claims** | **{s['blocked']}** |\n"
               f"| Repaired after verifier feedback | {s['repaired']} |\n"
               f"| Clause attribution corrected | {s['corrected_attribution']} |\n"
               f"| Mean faithfulness (verified) | {s['mean_faithfulness_verified']} |\n"
               f"| Min faithfulness (verified) | {s['min_faithfulness_verified']} |\n")
    out.append("\n## Verified warnings\n")
    if not report["findings"]:
        out.append("_No warning passed verification._\n")
    for i, f in enumerate(report["findings"], 1):
        v = f["verification"]
        qc = v["quote_check"]
        faith = v["faithfulness"]
        out.append(f"### {i}. [{RISK_LABEL.get(str(f.get('risk_level','')).lower(), f.get('risk_level'))}] {f.get('clause_id')} — {f.get('risk_type')}\n")
        out.append(f"> {f.get('quote')}\n")
        out.append(f"- **설명 (한국어)**: {f.get('explanation')}")
        if f.get("explanation_en"):
            out.append(f"- **Explanation (EN)**: {f.get('explanation_en')}")
        out.append(f"- **Statute**: `{f.get('statute_id')}` — {v['statute_check'].get('statute_id')}")
        out.append(f"- **Verification**: quote `{qc['status']}` (offsets {qc.get('start')}–{qc.get('end')} in {qc.get('clause_id')}) · "
                   f"faithfulness **{faith.get('score')}** ≥ {faith.get('threshold')} · repairs: {v['repair_rounds']}"
                   + (" · clause attribution corrected" if v.get("corrected_attribution") else ""))
        out.append("")
    out.append("\n## Blocked claims (caught by the verifier)\n")
    if not report["blocked_claims"]:
        out.append("_The scanner produced no claim that failed verification._\n")
    for i, b in enumerate(report["blocked_claims"], 1):
        f = b["finding"]
        codes = ", ".join(r["code"] for r in b["reasons"]) or "unknown"
        out.append(f"### B{i}. {f.get('clause_id')} — {f.get('risk_type')} — blocked: `{codes}`\n")
        out.append(f"> {f.get('quote')}\n")
        out.append(f"- Explanation: {f.get('explanation')}")
        for r in b["reasons"]:
            out.append(f"- **{r['code']}**: {r.get('message','')}")
        if b.get("attempts"):
            out.append("- Attempt trail: " + " → ".join(
                f"r{a['round']}:{a['decision']}(quote={a['quote_status']}, faith={a['faithfulness_score']})" for a in b["attempts"]))
        out.append("")
    return "\n".join(out)


def highlight_contract(text: str, spans: list[dict]) -> str:
    """spans: [{start, end, cls, title}] — offsets in original text."""
    spans = sorted([s for s in spans if s.get("start") is not None and s.get("end") is not None and s["end"] > s["start"]],
                   key=lambda x: x["start"])
    pieces = []
    pos = 0
    for sp in spans:
        st, en = max(0, sp["start"]), min(len(text), sp["end"])
        if st < pos:
            continue
        pieces.append(_e(text[pos:st]))
        pieces.append(f"<mark class='{sp.get('cls','hl')}' title=\"{_e(sp.get('title',''))}\">{_e(text[st:en])}</mark>")
        pos = en
    pieces.append(_e(text[pos:]))
    return "".join(pieces)


def render_report_html(report: dict, trace_html: Optional[str] = None, title: Optional[str] = None,
                       nav_html: str = "", trace_href: Optional[str] = None) -> str:
    c = report["contract"]
    s = report["stats"]
    marks = []
    for f in report["findings"]:
        qc = f["verification"]["quote_check"]
        if qc.get("start") is not None and qc.get("end") is not None:
            marks.append({"start": qc["start"], "end": qc["end"], "cls": f"hl-{str(f.get('risk_level','')).lower()}",
                          "title": f"{f.get('clause_id')} · {f.get('risk_type')}"})
    contract_html = highlight_contract(c["text"], marks)

    cards = []
    for i, f in enumerate(report["findings"], 1):
        v = f["verification"]
        faith = v["faithfulness"]
        risk = str(f.get("risk_level", "")).lower()
        repaired = v["repair_rounds"] > 0
        corrected = v.get("corrected_attribution")
        trail = "".join(
            f"<span class='step {a['decision']}'>{'scan' if a['round']==0 else 'repair '+str(a['round'])}: "
            f"quote={_e(a['quote_status'])} · faith={_e(a['faithfulness_score'])}</span>" for a in f.get("attempt_trail", []))
        cards.append(f"""
        <article class="card risk-{_e(risk)}">
          <header><span class="num">{i}</span><span class="clause">{_e(f.get('clause_id'))}</span>
            <span class="risk">{_e(RISK_LABEL.get(risk, risk))}</span><span class="rtype">{_e(f.get('risk_type'))}</span></header>
          <blockquote>{_e(f.get('quote'))}</blockquote>
          <p class="ko">{_e(f.get('explanation'))}</p>
          <p class="en">{_e(f.get('explanation_en'))}</p>
          <div class="checks">
            <span class="ok">✓ exact quote <b>{_e(f['verification']['quote_check']['status'])}</b></span>
            <span class="ok">✓ statute <b>{_e(f.get('statute_id'))}</b></span>
            <span class="ok">✓ faithfulness <b>{_e(faith.get('score'))}</b> / threshold {_e(faith.get('threshold'))}</span>
            {f'<span class="fixed">↻ repaired in round {v["repair_rounds"]}</span>' if repaired else ''}
            {f'<span class="fixed">↻ clause corrected from {_e(f["verification"]["quote_check"].get("cited_clause_id"))}</span>' if corrected else ''}
          </div>
          <div class="trail">{trail}</div>
        </article>""")

    blocked = []
    for b in report["blocked_claims"]:
        f = b["finding"]
        reasons = "".join(f"<li><code>{_e(r['code'])}</code> {_e(r.get('message',''))[:260]}</li>" for r in b["reasons"])
        trail = "".join(f"<span class='step {a['decision']}'>r{a['round']}: {_e(a['decision'])} · quote={_e(a['quote_status'])} · faith={_e(a['faithfulness_score'])}</span>"
                        for a in b.get("attempts", []))
        blocked.append(f"""
        <article class="card blocked">
          <header><span class="clause">{_e(f.get('clause_id'))}</span><span class="risk">BLOCKED</span>
            <span class="rtype">{_e(f.get('risk_type'))}</span></header>
          <blockquote>{_e(f.get('quote'))}</blockquote>
          <p class="ko">{_e(f.get('explanation'))}</p>
          <ul class="reasons">{reasons}</ul>
          <div class="trail">{trail}</div>
        </article>""")

    trace_block = f"<section class='panel'><h2>Future AGI trace</h2>{trace_html}</section>" if trace_html else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title or 'Contract Guard — verified contract review')}</title>
<style>
 :root{{--bg:#f5f7fb;--ink:#101828;--mut:#667085;--line:#e4e7ec;--card:#ffffff;--red:#d92d20;--amber:#dc6803;--green:#079455;--blue:#2e5bff}}
 *{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif;line-height:1.5}}
 .wrap{{max-width:1240px;margin:0 auto;padding:28px 22px 60px}}
 .top{{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:16px}}
 h1{{font-size:30px;margin:0 0 4px;letter-spacing:-.02em}} .sub{{color:var(--mut);font-size:13.5px;margin:0}}
 .badge{{display:inline-block;background:#101828;color:#fff;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600;margin-right:6px}}
 .chips{{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0 22px}}
 .chip{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;min-width:128px}}
 .chip b{{display:block;font-size:22px;letter-spacing:-.02em}} .chip span{{color:var(--mut);font-size:12px}}
 .chip.good b{{color:var(--green)}} .chip.bad b{{color:var(--red)}}
 .grid{{display:grid;grid-template-columns:1.05fr .95fr;gap:18px;align-items:start}}
 @media(max-width:960px){{.grid{{grid-template-columns:1fr}}}}
 .panel{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px}}
 .panel h2{{font-size:15px;margin:0 0 12px;color:var(--mut);text-transform:uppercase;letter-spacing:.08em}}
 .contract{{white-space:pre-wrap;font-family:'Noto Sans KR',ui-monospace,Menlo,monospace;font-size:13.2px;line-height:1.85}}
 mark.hl-high{{background:#fee4e2;border-bottom:2px solid var(--red);padding:1px 0}}
 mark.hl-medium{{background:#fef0c7;border-bottom:2px solid var(--amber);padding:1px 0}}
 mark.hl-low{{background:#dcfae6;border-bottom:2px solid var(--green);padding:1px 0}}
 .card{{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--blue);border-radius:12px;padding:14px 16px;margin-bottom:12px}}
 .card.risk-high{{border-left-color:var(--red)}} .card.risk-medium{{border-left-color:var(--amber)}} .card.risk-low{{border-left-color:var(--green)}}
 .card.blocked{{border-left-color:#98a2b3;opacity:.94}}
 .card header{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px}}
 .num{{background:#101828;color:#fff;border-radius:999px;width:22px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700}}
 .clause{{font-weight:700;font-size:15px}} .risk{{font-size:11px;font-weight:800;letter-spacing:.04em;border:1px solid currentColor;border-radius:6px;padding:1px 6px;color:var(--mut)}}
 .risk-high .risk{{color:var(--red)}} .risk-medium .risk{{color:var(--amber)}} .risk-low .risk{{color:var(--green)}} .blocked .risk{{color:#667085}}
 .rtype{{color:var(--mut);font-size:12px;margin-left:auto}}
 blockquote{{margin:8px 0;padding:8px 12px;background:#f9fafb;border-left:3px solid var(--line);font-family:'Noto Sans KR',ui-monospace,Menlo,monospace;font-size:13px;border-radius:0 8px 8px 0}}
 .ko{{margin:8px 0 2px;font-size:14px}} .en{{margin:2px 0 8px;color:var(--mut);font-size:12.5px}}
 .checks{{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}}
 .checks span{{font-size:11px;border-radius:999px;padding:2px 8px;background:#ecfdf3;color:#067647;border:1px solid #abefc6}}
 .checks span.fixed{{background:#eef4ff;color:#2e5bff;border-color:#c7d7fe}}
 .trail{{margin-top:7px;display:flex;gap:5px;flex-wrap:wrap}} .step{{font-size:10.5px;border-radius:5px;padding:2px 6px;background:#f2f4f7;color:#475467;font-family:ui-monospace,Menlo,monospace}}
 .step.verified{{background:#ecfdf3;color:#067647}} .step.needs_repair{{background:#fef3f2;color:#b42318}}
 ul.reasons{{margin:6px 0;padding-left:18px;font-size:12.5px;color:#b42318}}
 .blocked .trail{{margin-top:6px}}
 .foot{{color:var(--mut);font-size:12px;margin-top:24px}}
 .trace-link{{display:inline-block;margin-top:4px;background:#101828;color:#fff;text-decoration:none;border-radius:8px;padding:7px 12px;font-size:12.5px;font-weight:600}}
{NAV_CSS}
</style></head><body><div class="wrap">
{nav_html}
<div class="top">
 <div><div><span class="badge">Contract Guard</span><span class="badge" style="background:#2e5bff">Future AGI Hacks · Track 05</span></div>
 <h1>Citation-verified contract review</h1>
 <p class="sub">{_e(c['filename'])} · {_e(c['type'])} contract · {_e(c['language'])} · {_e(report['models']['scanner'])} scanner · Future AGI <code>ai-evaluation</code> faithfulness judge ({_e(report['models']['judge'])})</p></div>
 <div style="text-align:right"><p class="sub">generated {_e(report['generated_at'])}</p>
 {f'<a class="trace-link" href="{_e(trace_href)}">Open Future AGI trace →</a>' if trace_href else ''}</div>
</div>
<div class="chips">
 <div class="chip good"><b>{s['verified']}</b><span>verified warnings</span></div>
 <div class="chip bad"><b>{s['blocked']}</b><span>claims blocked by verifier</span></div>
 <div class="chip"><b>{s['repaired']}</b><span>repaired after eval feedback</span></div>
 <div class="chip"><b>{s['mean_faithfulness_verified']}</b><span>mean faithfulness (verified)</span></div>
 <div class="chip"><b>{s['min_faithfulness_verified']}</b><span>min faithfulness (verified)</span></div>
 <div class="chip"><b>{s['initial_candidates']}</b><span>raw scanner candidates</span></div>
</div>
<div class="grid">
 <section class="panel"><h2>Contract — verified quotes highlighted</h2><div class="contract">{contract_html}</div></section>
 <div>
  <section class="panel" style="margin-bottom:14px"><h2>Verified warnings — every quote, statute and explanation checked</h2>
   {''.join(cards) if cards else '<p class="sub">No verified warnings.</p>'}
  </section>
  <section class="panel"><h2>Blocked by the verifier — never shown as findings</h2>
   {''.join(blocked) if blocked else '<p class="sub">Nothing was blocked in this run.</p>'}
  </section>
 </div>
</div>
{trace_block}
<p class="foot">Contract Guard는 법률 자문이 아닙니다. 인용 검증 결과는 검토 보조 자료이며, 실제 분쟁 전에는 변호사·노동청·주택임대차 상담 등 전문가 확인이 필요합니다.</p>
</div></body></html>"""


def render_index_html(reports: list[dict], meta: dict) -> str:
    """Static demo landing page listing the real evaluation results."""
    rows = []
    for r in reports:
        s = r["stats"]
        slug = r["contract"]["filename"].replace("_contract.txt", "")
        rows.append(f"<tr><td><b>{_e(r['contract']['filename'])}</b><br><span class='muted'>{_e(r['contract']['type'])} · {_e(r['contract']['language'])}</span></td>"
                    f"<td>{s['initial_candidates']}</td><td class='good'>{s['verified']}</td><td>{s['repaired']}</td>"
                    f"<td>{r['gold']['recall']}</td><td>{s['mean_faithfulness_verified']}</td>"
                    f"<td class='links'><a href='report_{_e(slug)}.html'>report</a> · <a href='trace_{_e(slug)}.html'>trace</a></td></tr>")
    nav = nav_bar("Contract Guard", "#top", [
        ("Interactive verifier", "verifier.html"),
        ("Baseline", "baseline.html"),
        ("Red-team suite", "verifier_suite.html"),
        ("Architecture", "../architecture.svg"),
        ("▶ Demo video", VIDEO_URL),
        ("GitHub", REPO_URL),
    ])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract Guard — Future AGI Hacks</title><style>
body{{margin:0;background:#0b1020;color:#e8ecf8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif}}
.wrap{{max-width:1120px;margin:0 auto;padding:30px 24px 70px}}
.eyebrow{{color:#8fa0c8;letter-spacing:.12em;text-transform:uppercase;font-size:12px}}
h1{{font-size:42px;letter-spacing:-.03em;margin:8px 0 10px}} .lead{{color:#b6c2e0;font-size:17px;max-width:900px;line-height:1.55}}
.cta{{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0 4px}}
.cta a{{display:inline-block;border-radius:10px;padding:11px 16px;font-size:14px;font-weight:700;text-decoration:none}}
.cta .primary{{background:#2e5bff;color:#fff}} .cta .secondary{{background:#131b33;color:#cfe0ff;border:1px solid #26314f}}
.cta a:hover{{filter:brightness(1.12)}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:26px 0}}
.stat{{background:#131b33;border:1px solid #26314f;border-radius:14px;padding:14px 16px}} .stat b{{display:block;font-size:28px}} .stat span{{color:#8fa0c8;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#131b33;border:1px solid #26314f;border-radius:14px;overflow:hidden}}
th,td{{padding:11px 12px;border-bottom:1px solid #26314f;text-align:left;font-size:13.5px}} th{{color:#8fa0c8;font-weight:600;font-size:11.5px;text-transform:uppercase;letter-spacing:.06em}}
.good{{color:#7ee2a8}} .bad{{color:#ff9b8a}} .muted{{color:#8fa0c8;font-size:12px}}
a{{color:#cfe0ff}} .cards{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:22px}}
.box{{background:#131b33;border:1px solid #26314f;border-radius:14px;padding:18px}} .box h3{{margin:0 0 8px;font-size:16px}} .box p{{color:#b6c2e0;font-size:13.5px;margin:0 0 8px;line-height:1.55}}
.two{{display:grid;grid-template-columns:1.05fr .95fr;gap:18px;margin-top:28px;align-items:start}}
@media(max-width:900px){{.two{{grid-template-columns:1fr}} .grid{{grid-template-columns:1fr 1fr}}}}
.video{{position:relative;width:100%;aspect-ratio:16/9;border-radius:14px;overflow:hidden;border:1px solid #26314f;background:#0f1730 url('demo_thumbnail.jpg') center/cover no-repeat}}
.video a.play{{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-decoration:none}}
.video a.play span{{background:rgba(11,16,32,.86);color:#fff;border:1px solid #4f7cff;border-radius:999px;padding:11px 18px;font-size:14px;font-weight:700}}
.video a.play:hover span{{background:#2e5bff}}
.panel{{background:#131b33;border:1px solid #26314f;border-radius:14px;padding:18px}} .panel h2{{margin:0 0 10px;font-size:18px}}
.gates{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0}}
.gate{{background:#0f1730;border:1px solid #26314f;border-radius:10px;padding:11px 12px}} .gate b{{display:block;font-size:13px;color:#fff}} .gate span{{font-size:12px;color:#8fa0c8;line-height:1.45;display:block;margin-top:3px}}
pre{{background:#0f1730;border:1px solid #26314f;border-radius:10px;padding:12px 14px;overflow-x:auto;font-size:12px;line-height:1.6;color:#cfe0ff}}
.arch{{width:100%;border-radius:12px;border:1px solid #26314f;background:#fff;margin-top:10px}}
.section{{margin-top:30px}}
{NAV_CSS}
</style></head><body id="top"><div class="wrap">
{nav}
<div class="eyebrow">Future AGI Hacks 2026–2027 · Track 05 · Research &amp; knowledge work</div>
<h1>Contract Guard</h1>
<p class="lead">A contract-clause agent that only warns you when its quote is an exact substring of the clause, its statute is from a curated reference, and a Future AGI <code>ai-evaluation</code> faithfulness judge scores its explanation as fully supported. Claims that fail are repaired and re-checked; anything still failing is blocked — never shown.</p>
<div class="cta">
 <a class="primary" href="{_e(VIDEO_URL)}" target="_blank" rel="noopener">▶ Watch the 2:34 demo</a>
 <a class="secondary" href="verifier.html">Try the verifier in your browser →</a>
 <a class="secondary" href="{_e(REPO_URL)}" target="_blank" rel="noopener">GitHub repo</a>
</div>
<div class="grid">
 <div class="stat"><b>{meta.get('verified', 0)}</b><span>verified warnings · 3 contracts</span></div>
 <div class="stat"><b>{meta.get('repaired', 0)}</b><span>claims repaired after eval feedback</span></div>
 <div class="stat"><b>{meta.get('suite_ok', 0)}/{meta.get('suite_total', 0)}</b><span>red-team cases caught or corrected</span></div>
 <div class="stat"><b>{meta.get('mean_faithfulness', '—')}</b><span>mean faithfulness (verified)</span></div>
</div>
<h3 style="margin:24px 0 8px">Live run results</h3>
<table><thead><tr><th>Contract</th><th>Raw candidates</th><th>Verified</th><th>Repaired</th><th>Gold recall</th><th>Mean faithfulness</th><th>Artifacts</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<div class="two">
 <div class="panel">
  <h2>Watch the demo (2:34, narrated)</h2>
  <div class="video"><a class="play" href="{_e(VIDEO_URL)}" target="_blank" rel="noopener" aria-label="Watch the Contract Guard demo on YouTube"><span>▶ Watch on YouTube · 2:34</span></a></div>
  <p class="muted" style="margin-top:8px">Live run → trace → repair → red-team set → baseline comparison. Also <a href="{_e(VIDEO_URL)}">on YouTube</a> · local file <code>docs/demo.mp4</code>.</p>
 </div>
 <div class="panel">
  <h2>Three gates before any warning</h2>
  <div class="gates">
   <div class="gate"><b>1 · Exact quote</b><span>Deterministic substring search with character offsets in Python — never the model.</span></div>
   <div class="gate"><b>2 · Curated statute</b><span>21 Korean statute articles in <code>statutes.json</code>, matched to the contract type.</span></div>
   <div class="gate"><b>3 · Faithfulness</b><span>Future AGI <code>ai-evaluation</code> scores the explanation against quote + statute (≥ 0.8).</span></div>
  </div>
  <p class="muted">A failure goes back to the model with the judge's reason and the exact clause text (max 2 repair rounds). Still failing → <b>blocked</b>, never a warning.</p>
  <p><a href="verifier.html"><b>Run the deterministic gates yourself in the browser →</b></a></p>
 </div>
</div>
<div class="cards">
 <div class="box"><h3>Baseline vs Guarded</h3><p class="muted">Same 3 contracts, same verifier, same Future AGI judge</p>
 <p>Baseline single-shot reviewer: {meta.get('baseline_findings', 0)} findings, exact-quote rate <b>{meta.get('baseline_exact_rate', '—')}</b>, pass rate under the verifier <b>{meta.get('baseline_pass_rate', '—')}</b>, mean faithfulness <b>{meta.get('baseline_mean_faithfulness', '—')}</b>.</p>
 <p>Contract Guard: <b>{meta.get('verified', 0)}</b> verified warnings, <b>100%</b> exact quote &amp; curated statute, mean faithfulness <b>{meta.get('mean_faithfulness', '—')}</b>, <b>{meta.get('repaired', 0)}</b> repaired after the eval showed the first explanation was not fully supported.</p>
 <p><a href="baseline.html">Baseline findings, scored →</a></p></div>
 <div class="box"><h3>Verifier red-team set</h3><p>18 cases: 6 valid findings, 2 misattributed quotes (auto-corrected), 2 fabricated + 1 paraphrased quote, 1 too-short quote, 2 wrong/unknown statutes, 2 overstated explanations, 1 contradicted claim, 1 mismatched-statute reasoning.</p>
 <p><a href="verifier_suite.html">All 18 verifier verdicts →</a> · <a href="verifier.html">try them live →</a></p>
 <p class="muted">Guarded runs blocked 0 claims because all {meta.get('repaired', 0)} failures were successfully repaired in the loop; the red-team set shows the blocking path ({meta.get('suite_blocked', 0)} blocked, {meta.get('suite_corrected', 0)} corrected).</p></div>
</div>
<div class="section panel">
 <h2>Run it yourself</h2>
 <p class="muted">Python 3.10+ and a free Gemini API key (Google AI Studio). No card, no paid API.</p>
 <pre>python3 -m venv .venv &amp;&amp; . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # GEMINI_API_KEY=...
python -m contract_guard serve            # live local demo → http://127.0.0.1:8765
python -m unittest discover -s tests -t .  # offline tests</pre>
 <p class="muted">Architecture and fidelity notes: <a href="../architecture.svg">architecture diagram</a> · <a href="{_e(REPO_URL)}#readme">README</a> · <a href="{_e(REPO_URL)}/blob/main/docs/submission.md">submission checklist</a></p>
</div>
<p class="muted" style="margin-top:22px">Repo: <a href="{_e(REPO_URL)}">github.com/gyubinh001/contract-guard</a> · Agent: Future AGI <code>fi-instrumentation-otel</code> + <code>traceai-google-genai</code> + <code>ai-evaluation</code> · Not legal advice.</p>
</div></body></html>"""


def render_suite_html(results: dict) -> str:
    rows = []
    for s in results.get("verifier_suite", []):
        ok = s["passed_expected"]
        cls = "good" if ok else "bad"
        rows.append(f"<tr><td><b>{_e(s['id'])}</b></td><td>{_e(s['attack'])}</td><td>{_e(s['expect'])}</td>"
                    f"<td class='{cls}'><b>{_e(s['verdict'])}</b></td><td>{_e(', '.join(s['codes']) or '—')}</td>"
                    f"<td>{_e(s['faithfulness_score'])}</td><td>{_e(s['statute_id'])}</td></tr>"
                    f"<tr class='detail'><td></td><td colspan='6'><q>{_e(s['quote'])}</q><br><span class='muted'>{_e(s['explanation'])}</span></td></tr>")
    ss = results.get("verifier_suite_summary", {})
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Contract Guard — verifier test set</title><style>
body{{margin:0;background:#0b1020;color:#e8ecf8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:40px 24px 70px}} a{{color:#cfe0ff}} h1{{font-size:30px;margin:6px 0}} p.lead{{color:#b6c2e0}}
table{{width:100%;border-collapse:collapse;background:#131b33;border:1px solid #26314f;border-radius:14px;overflow:hidden;margin-top:18px}}
th,td{{padding:9px 11px;border-bottom:1px solid #26314f;text-align:left;font-size:13px;vertical-align:top}} th{{color:#8fa0c8;font-size:11px;text-transform:uppercase;letter-spacing:.06em}}
.good{{color:#7ee2a8}} .bad{{color:#ff9b8a}} .muted{{color:#8fa0c8;font-size:12px}} tr.detail td{{border-bottom:1px solid #26314f;padding-top:0}} q{{color:#cfe0ff;font-family:ui-monospace,Menlo,monospace;font-size:12px}}
{NAV_CSS}
</style></head><body><div class="wrap">
{demo_nav("suite")}
<h1>Verifier test set — {ss.get('passed_expected')} / {ss.get('total')} as expected</h1>
<p class="lead">Each case is run through the real verifier: deterministic exact-quote check → statute check → Future AGI <code>ai-evaluation</code> faithfulness judge (threshold {results.get('faithfulness_threshold')}). <a href="verifier.html">Run the deterministic gates for these 18 cases live in your browser →</a></p>
<table><thead><tr><th>ID</th><th>Attack</th><th>Expect</th><th>Verdict</th><th>Codes</th><th>Faith.</th><th>Statute</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
</div></body></html>"""


def render_baseline_html(results: dict) -> str:
    rows = []
    for slug, b in results.get("baseline", {}).items():
        for r in b["rows"]:
            cls = "good" if r["passed_all"] else "bad"
            rows.append(f"<tr><td>{_e(slug)}</td><td><b>{_e(r['clause_id'])}</b></td><td>{_e(r['quote_status'])}</td>"
                        f"<td>{_e(r['statute_id'])}</td><td class='{cls}'>{_e(r['faithfulness_score'])}</td>"
                        f"<td>{_e(', '.join(r['issue_codes']) or '—')}</td></tr>"
                        f"<tr class='detail'><td></td><td colspan='5'><q>{_e(r['quote'])}</q><br><span class='muted'>{_e(r['explanation'])}</span></td></tr>")
    b = results.get("baseline_aggregate", {})
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Contract Guard — baseline findings</title><style>
body{{margin:0;background:#0b1020;color:#e8ecf8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:40px 24px 70px}} a{{color:#cfe0ff}} h1{{font-size:30px;margin:6px 0}} p.lead{{color:#b6c2e0}}
table{{width:100%;border-collapse:collapse;background:#131b33;border:1px solid #26314f;border-radius:14px;overflow:hidden;margin-top:18px}}
th,td{{padding:9px 11px;border-bottom:1px solid #26314f;text-align:left;font-size:13px;vertical-align:top}} th{{color:#8fa0c8;font-size:11px;text-transform:uppercase;letter-spacing:.06em}}
.good{{color:#7ee2a8}} .bad{{color:#ff9b8a}} .muted{{color:#8fa0c8;font-size:12px}} tr.detail td{{border-bottom:1px solid #26314f;padding-top:0}} q{{color:#cfe0ff;font-family:ui-monospace,Menlo,monospace;font-size:12px}}
{NAV_CSS}
</style></head><body><div class="wrap">
{demo_nav("baseline")}
<h1>Baseline single-shot reviewer — {b.get('passed_all_count')} / {b.get('findings')} findings pass the verifier</h1>
<p class="lead">A typical reviewer prompt with no verbatim rule, no statute text, no verifier and no repair loop. Scored by the same verifier and judge: exact-quote rate {b.get('exact_quote_rate')}%, pass rate {b.get('pass_rate')}%, mean faithfulness {b.get('mean_faithfulness')}.</p>
<table><thead><tr><th>Contract</th><th>Clause</th><th>Quote</th><th>Statute</th><th>Faith.</th><th>Issues</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
</div></body></html>"""
