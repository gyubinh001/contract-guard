#!/usr/bin/env python3
"""Build docs/demo/verifier.html — an interactive, offline verifier page.

The page runs the *deterministic* gates (exact-quote substring with character
offsets and curated-statute lookup) live in the browser, using the real
contracts, statutes and red-team cases from this repository. The Future AGI
`ai-evaluation` faithfulness score cannot be recomputed without the model, so
the page shows the score recorded by the real run on 2026-12-21 and labels it
clearly as recorded. No network calls, no API keys.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contract_guard.clauses import split_contract  # noqa: E402
from contract_guard.report import demo_nav, REPO_URL, VIDEO_URL  # noqa: E402

SAMPLES = ROOT / "samples"
DEMO = ROOT / "docs" / "demo"
OUT = DEMO / "verifier.html"

CONTRACT_FILES = [
    "ko_employment_contract.txt",
    "ko_lease_contract.txt",
    "en_employment_contract.txt",
]


def build_data() -> dict:
    statutes = json.loads((ROOT / "contract_guard" / "statutes.json").read_text(encoding="utf-8"))["statutes"]
    results = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))
    suite_cases = json.loads((ROOT / "eval" / "verifier_cases.json").read_text(encoding="utf-8"))["cases"]
    recorded_suite = {s["id"]: s for s in results.get("verifier_suite", [])}
    gold = json.loads((SAMPLES / "gold.json").read_text(encoding="utf-8"))

    contracts: dict[str, dict] = {}
    for fname in CONTRACT_FILES:
        text = (SAMPLES / fname).read_text(encoding="utf-8")
        clauses = split_contract(text)
        contracts[fname] = {
            "filename": fname,
            "type": gold[fname]["contract_type"],
            "language": "ko" if any("\uac00" <= ch <= "\ud7a3" for ch in text[:200]) else "en",
            "clauses": [c.to_dict() for c in clauses],
        }

    suite = []
    for c in suite_cases:
        rec = recorded_suite.get(c["id"], {})
        suite.append({
            "id": c["id"],
            "group": "suite",
            "attack": c.get("attack", "valid"),
            "contract": c["contract"],
            "contract_type": c["contract_type"],
            "expect": c["expect"],
            "expect_codes": c.get("expect_codes", []),
            "finding": c["finding"],
            "recorded": {
                "verdict": rec.get("verdict"),
                "decision": rec.get("decision"),
                "codes": rec.get("codes", []),
                "faithfulness_score": rec.get("faithfulness_score"),
                "faithfulness_passed": rec.get("faithfulness_passed"),
                "quote_status": rec.get("quote_status"),
                "passed_expected": rec.get("passed_expected"),
            },
        })

    data_json = json.loads((DEMO / "data.json").read_text(encoding="utf-8"))
    findings = []
    n = 0
    for slug, rep in data_json.get("reports", {}).items():
        fname = rep["contract"]["filename"]
        ctype = rep["contract"]["type"]
        for f in rep.get("findings", []):
            n += 1
            v = f["verification"]
            faith = v["faithfulness"]
            corrected = bool(v.get("corrected_attribution"))
            findings.append({
                "id": f"F{n}",
                "group": "findings",
                "attack": "verified finding",
                "contract": fname,
                "contract_type": ctype,
                "expect": "clause_corrected" if corrected else "verified",
                "expect_codes": [],
                "finding": {
                    "clause_id": f["clause_id"],
                    "quote": f["quote"],
                    "risk_level": f.get("risk_level", ""),
                    "risk_type": f.get("risk_type", ""),
                    "statute_id": f.get("statute_id", ""),
                    "explanation": f.get("explanation", ""),
                    "explanation_en": f.get("explanation_en", ""),
                },
                "repair_rounds": v.get("repair_rounds", 0),
                "recorded": {
                    "verdict": "clause_corrected" if corrected else "verified",
                    "decision": "verified",
                    "codes": ["clause_corrected"] if corrected else [],
                    "faithfulness_score": faith.get("score"),
                    "faithfulness_passed": faith.get("passed"),
                    "quote_status": v["quote_check"].get("status"),
                    "passed_expected": True,
                },
            })

    return {
        "threshold": results.get("faithfulness_threshold", 0.8),
        "generated": results.get("generated_at"),
        "models": {"scanner": results.get("scanner_model"), "judge": results.get("judge_model")},
        "contracts": contracts,
        "statutes": statutes,
        "cases": suite + findings,
    }


HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract Guard — interactive verifier</title>
<style>
:root{--bg:#0b1020;--panel:#131b33;--panel2:#0f1730;--line:#26314f;--ink:#e8ecf8;--mut:#8fa0c8;--blue:#4f7cff;--green:#2fbf71;--red:#ef6f5c;--amber:#f0b429;--soft:#cfe0ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif;line-height:1.5}
.wrap{max-width:1180px;margin:0 auto;padding:30px 22px 70px}
a{color:var(--soft)} h1{font-size:32px;letter-spacing:-.02em;margin:8px 0 8px} .lead{color:#b6c2e0;max-width:900px;font-size:15px}
.note{color:var(--mut);font-size:12.5px} .pill{display:inline-block;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700;border:1px solid currentColor;letter-spacing:.02em}
.good{color:#7ee2a8}.bad{color:#ff9b8a}.warn{color:#ffd479}.muted{color:var(--mut)} .code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0 14px}
.tab{background:var(--panel);color:var(--soft);border:1px solid var(--line);border-radius:999px;padding:8px 14px;font-size:13px;cursor:pointer}
.tab.active{background:#2e5bff;border-color:#2e5bff;color:#fff;font-weight:700}
.layout{display:grid;grid-template-columns:330px 1fr;gap:16px;align-items:start}
@media(max-width:900px){.layout{grid-template-columns:1fr}}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px}
.cases{max-height:640px;overflow:auto;display:flex;flex-direction:column;gap:6px}
.case-btn{display:flex;justify-content:space-between;gap:8px;align-items:center;text-align:left;background:var(--panel2);border:1px solid var(--line);border-radius:9px;padding:8px 10px;color:var(--ink);cursor:pointer;font-size:12.5px}
.case-btn:hover{border-color:#4f7cff}.case-btn.active{outline:2px solid #4f7cff;background:#172247}
.case-btn .id{font-weight:700;font-family:ui-monospace,Menlo,monospace;margin-right:5px}
.case-btn .atk{color:var(--mut);font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.detail h2{margin:0 0 4px;font-size:20px} .meta{color:var(--mut);font-size:12px;margin-bottom:10px}
.quote{background:var(--panel2);border-left:3px solid var(--line);border-radius:0 8px 8px 0;padding:9px 12px;font-family:'Noto Sans KR',ui-monospace,Menlo,monospace;font-size:13px;margin:8px 0;white-space:pre-wrap}
.explain{font-size:13.5px;color:#d5dcf3;margin:8px 0}
.gates{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0}
@media(max-width:700px){.gates{grid-template-columns:1fr}}
.gate{background:var(--panel2);border:1px solid var(--line);border-radius:11px;padding:11px 12px;min-height:118px}
.gate .head{display:flex;justify-content:space-between;gap:6px;align-items:center;font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
.gate b{display:block;font-size:13.5px;margin:4px 0 3px} .gate .msg{font-size:11.5px;color:#aabbdf;line-height:1.45;word-break:break-word}
.verdict{border-radius:11px;padding:11px 14px;margin:12px 0;font-weight:700;font-size:14px;border:1px solid var(--line);background:var(--panel2);display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center}
.verdict.ok{border-color:#1f7a4b;background:#0e2a20;color:#8ff0b8}
.verdict.blocked{border-color:#7a2f28;background:#2a1210;color:#ffb3a6}
.verdict.corrected{border-color:#2e5bff;background:#111b45;color:#bcd0ff}
.clausebox{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:12px;white-space:pre-wrap;font-family:'Noto Sans KR',ui-monospace,Menlo,monospace;font-size:12.8px;line-height:1.8}
mark.hit{background:#1f3a7a;color:#fff;border-bottom:2px solid var(--blue);padding:1px 0}
.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
button.act{background:#2e5bff;color:#fff;border:0;border-radius:9px;padding:9px 14px;font-weight:700;font-size:13px;cursor:pointer}
button.alt{background:var(--panel2);color:var(--soft);border:1px solid var(--line);border-radius:9px;padding:8px 12px;font-size:12.5px;cursor:pointer}
button.act:hover,button.alt:hover{filter:brightness(1.15)}
textarea,select{background:var(--panel2);color:var(--ink);border:1px solid var(--line);border-radius:9px;padding:9px 10px;font-size:13px;font-family:inherit}
textarea{width:100%;min-height:92px;font-family:'Noto Sans KR',ui-monospace,Menlo,monospace;line-height:1.6}
select{max-width:100%}
label{display:block;color:var(--mut);font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;margin:10px 0 4px}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-top:10px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;font-size:12.5px;vertical-align:top} th{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.05em}
.hidden{display:none}
.cg-nav{display:flex;justify-content:space-between;gap:10px 14px;flex-wrap:wrap;align-items:center;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:9px 14px;margin:0 0 18px;font-size:13px;line-height:1.4}
.cg-nav a{color:var(--soft);text-decoration:none} .cg-nav a:hover{text-decoration:underline}
.cg-nav .brand{color:#fff;font-weight:700;margin-right:12px} .cg-nav .links{display:flex;gap:6px 14px;flex-wrap:wrap}
.small{font-size:11.5px;color:var(--mut)} .kv{display:inline-block;margin-right:8px}
</style></head><body><div class="wrap">
__NAV__
<h1>Run the verifier yourself</h1>
<p class="lead">This page runs Contract Guard's <b>deterministic gates live in your browser</b> — the exact-substring quote check with character offsets and the curated Korean statute check — on the real contracts and the 18-case red-team set. The <b>Future AGI <code>ai-evaluation</code> faithfulness score</b> needs the model, so the pages that show it are the scores <b>recorded by the real run</b> (2026-12-21, judge <code>__JUDGE__</code>, threshold __THRESHOLD__).</p>
<p class="note">No network calls, no API key, nothing is sent anywhere. For a live scored run: <code>python -m contract_guard serve</code> (needs a free <code>GEMINI_API_KEY</code>).</p>
<div class="tabs">
 <button class="tab active" data-tab="suite" onclick="showTab('suite')">1 · Red-team cases (18)</button>
 <button class="tab" data-tab="findings" onclick="showTab('findings')">2 · Verified findings (14)</button>
 <button class="tab" data-tab="own" onclick="showTab('own')">3 · Try your own quote</button>
 <button class="alt" style="margin-left:auto" onclick="runAll()">Run all 18 live →</button>
</div>

<div id="suite-summary" class="panel" style="margin-bottom:14px"></div>

<section id="tab-suite" class="layout">
 <div class="panel"><div class="cases" id="suite-list"></div></div>
 <div class="panel detail" id="suite-detail"></div>
</section>

<section id="tab-findings" class="layout hidden">
 <div class="panel"><div class="cases" id="findings-list"></div></div>
 <div class="panel detail" id="findings-detail"></div>
</section>

<section id="tab-own" class="panel hidden">
 <div class="toolbar" style="margin-top:0">
  <select id="own-contract" onchange="onContractChange()"></select>
  <select id="own-clause" onchange="onClauseChange()"></select>
  <select id="own-statute"></select>
 </div>
 <div class="toolbar">
  <button class="alt" onclick="loadExact()">Load an exact quote from a verified finding</button>
  <button class="alt" onclick="loadFake()">Fabricate / paraphrase it</button>
  <button class="alt" onclick="document.getElementById('own-quote').value='위약금'">Too short (위약금)</button>
 </div>
 <label for="own-quote">Quote the agent claims is in the clause</label>
 <textarea id="own-quote"></textarea>
 <div class="toolbar"><button class="act" onclick="runOwn()">Run the deterministic gates</button></div>
 <div id="own-result"></div>
</section>

<p class="small" style="margin-top:22px">Contract Guard is a review aid, not legal advice. The statute reference is a curated excerpt set (21 articles from 근로기준법 · 주택임대차보호법 · 상가건물 임대차보호법). Repo: <a href="__REPO__">github.com/gyubinh001/contract-guard</a> · <a href="__VIDEO__">2:34 demo video</a>.</p>
</div>
<script id="cg-data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('cg-data').textContent);
const THRESHOLD = DATA.threshold;
const QUOTE_MAP = {'\u2018':"'", '\u2019':"'", '\u201c':'"', '\u201d':'"', '\u2013':'-', '\u2014':'-', '\u00a0':' ', '\u3000':' '};

function esc(s){
  return String(s === null || s === undefined ? '' : s)
    .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
}

// Mirrors contract_guard/clauses.py::normalize_with_map (NFKC, quote unification, whitespace collapse)
function normalizeWithMap(text){
  const canon = [], imap = [];
  let prevSpace = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    let nch = ch.normalize('NFKC');
    let out = '';
    for (const c of nch) out += (QUOTE_MAP[c] !== undefined ? QUOTE_MAP[c] : c);
    for (const c of out) {
      if (/\s/.test(c)) {
        if (prevSpace) continue;
        canon.push(' '); imap.push(i); prevSpace = true;
      } else {
        canon.push(c); imap.push(i); prevSpace = false;
      }
    }
  }
  while (canon.length && canon[0] === ' ') { canon.shift(); imap.shift(); }
  while (canon.length && canon[canon.length-1] === ' ') { canon.pop(); imap.pop(); }
  return {text: canon.join(''), map: imap};
}
function normalize(text){ return normalizeWithMap(text).text; }

// Mirrors contract_guard/clauses.py::verify_quote
function verifyQuote(quote, citedId, clauses){
  const nq = normalize(quote || '');
  if (nq.replaceAll(' ', '').length < 8) {
    return {ok:false, status:'quote_too_short', clause_id:null, cited_clause_id:citedId,
            message:'Quote is shorter than 8 characters and cannot be verified.'};
  }
  const byId = new Map(clauses.map(c => [c.id, c]));
  function findIn(c){
    const norm = normalizeWithMap(c.text);
    const idx = norm.text.indexOf(nq);
    if (idx < 0) return null;
    const lead = c.text.length - c.text.trimStart().length;
    const origStart = c.start + lead + norm.map[idx];
    const origLast = c.start + lead + norm.map[idx + nq.length - 1];
    return [origStart, origLast + 1];
  }
  const cited = byId.get(citedId);
  if (cited) {
    const span = findIn(cited);
    if (span) return {ok:true, status:'ok', clause_id:cited.id, cited_clause_id:citedId,
                      start:span[0], end:span[1], clause_start:cited.start, clause_end:cited.end,
                      message:'Exact substring found in the cited clause.'};
  }
  for (const c of clauses) {
    if (c.id === citedId) continue;
    const span = findIn(c);
    if (span) return {ok:true, status:'clause_corrected', clause_id:c.id, cited_clause_id:citedId,
                      start:span[0], end:span[1], clause_start:c.start, clause_end:c.end,
                      message:'Quote exists verbatim in ' + c.id + ', not in the cited ' + citedId + '.'};
  }
  return {ok:false, status:'quote_not_found', clause_id:null, cited_clause_id:citedId,
          message:'Quote is not an exact substring of any clause (paraphrased or fabricated).'};
}

function checkStatute(statuteId, ctype){
  const s = DATA.statutes.find(x => x.id === statuteId);
  if (!s) return {ok:false, statute:null, message:'Unknown statute_id "' + statuteId + '"; cite one of the curated statute IDs.'};
  if (ctype && !s.contract_types.includes(ctype))
    return {ok:false, statute:s, message:s.id + ' (' + s.law + ' ' + s.article + ') is not for ' + ctype + ' contracts.'};
  return {ok:true, statute:s, message:'Statute ID is in the curated reference and matches the contract type.'};
}

function clauseFor(contractFile, clauseId){
  const c = DATA.contracts[contractFile];
  return c ? c.clauses.find(x => x.id === clauseId) : null;
}

function highlightClause(contractFile, clauseId, qc){
  const clause = clauseFor(contractFile, clauseId);
  if (!clause) return '';
  let html = esc(clause.text);
  if (qc && qc.ok && qc.start !== null && qc.start !== undefined && qc.clause_id === clauseId) {
    const rs = Math.max(0, qc.start - clause.start), re = Math.min(clause.text.length, qc.end - clause.start);
    if (re > rs) html = esc(clause.text.slice(0, rs)) + '<mark class="hit">' + esc(clause.text.slice(rs, re)) + '</mark>' + esc(clause.text.slice(re));
  }
  return html;
}

function gateCard(title, status, cls, headline, msg){
  return '<div class="gate"><div class="head"><span>' + esc(title) + '</span><span class="pill ' + cls + '">' + esc(status) + '</span></div>' +
         '<b class="' + cls + '">' + esc(headline) + '</b><div class="msg">' + msg + '</div></div>';
}

function evalCase(c){
  const contract = DATA.contracts[c.contract];
  const qc = verifyQuote(c.finding.quote, c.finding.clause_id, contract.clauses);
  const st = checkStatute(c.finding.statute_id, c.contract_type);
  const score = c.recorded.faithfulness_score;
  const hasScore = score !== null && score !== undefined;
  const faithPassed = hasScore && score >= THRESHOLD;
  let verdict;
  if (!qc.ok || !st.ok) verdict = 'blocked';
  else if (!faithPassed) verdict = 'blocked';
  else verdict = (qc.status === 'clause_corrected') ? 'clause_corrected' : 'verified';
  return {qc, st, score, hasScore, faithPassed, verdict, matches: verdict === c.expect};
}

function renderDetail(c, ev, targetId){
  const contract = DATA.contracts[c.contract];
  const f = c.finding;
  let h = '';
  h += '<div class="meta">' + esc(c.id) + ' · ' + esc(c.attack.replaceAll('_',' ')) + ' · ' + esc(c.contract) + ' · ' + esc(c.contract_type) + ' contract · <span class="code">' + esc(f.clause_id) + '</span></div>';
  h += '<h2>Quote claimed for <span class="code">' + esc(f.clause_id) + '</span></h2>';
  h += '<div class="quote">' + esc(f.quote) + '</div>';
  if (f.explanation) h += '<div class="explain">' + esc(f.explanation) + '</div>';

  // Gate 1
  let qcls = ev.qc.ok ? (ev.qc.status === 'clause_corrected' ? 'warn' : 'good') : 'bad';
  let qlabel = ev.qc.ok ? (ev.qc.status === 'clause_corrected' ? 'CORRECTED' : 'PASS') : 'BLOCKED';
  let qmsg = '<span class="code">' + esc(ev.qc.status) + '</span> — ' + esc(ev.qc.message);
  if (ev.qc.ok) qmsg += '<br>character offsets in the contract: <b>' + ev.qc.start + '–' + ev.qc.end + '</b> (clause ' + esc(ev.qc.clause_id) + ')';
  const g1 = gateCard('Gate 1 · Exact quote (live)', qlabel, qcls, ev.qc.status, qmsg);

  // Gate 2
  let scls = ev.st.ok ? 'good' : 'bad';
  let slabel = ev.st.ok ? 'PASS' : 'BLOCKED';
  let smsg = '<span class="code">' + esc(f.statute_id || '(none)') + '</span> — ' + esc(ev.st.message);
  if (ev.st.ok && ev.st.statute) smsg += '<br>' + esc(ev.st.statute.law) + ' ' + esc(ev.st.statute.article) + ' (' + esc(ev.st.statute.title) + ')';
  const g2 = gateCard('Gate 2 · Curated statute (live)', slabel, scls, f.statute_id || 'missing', smsg);

  // Gate 3 (recorded)
  let fcls = ev.faithPassed ? 'good' : 'bad';
  let flabel = ev.hasScore ? (ev.faithPassed ? 'PASS' : 'BLOCKED') : 'NOT CALLED';
  let fhead = ev.hasScore ? ('score ' + ev.score + ' / threshold ' + THRESHOLD) : 'deterministic gate failed first';
  let fmsg = ev.hasScore
    ? 'Recorded Future AGI <code>ai-evaluation</code> faithfulness score from the real run (not re-run in this browser).'
    : 'The verifier skips the LLM judge when a deterministic gate fails — no Future AGI eval call is spent.';
  const g3 = gateCard('Gate 3 · Faithfulness (recorded)', flabel, fcls, fhead, fmsg);

  h += '<div class="gates">' + g1 + g2 + g3 + '</div>';

  let vcls = ev.verdict === 'verified' ? 'ok' : (ev.verdict === 'clause_corrected' ? 'corrected' : 'blocked');
  let vtext = ev.verdict === 'verified' ? '✓ VERIFIED WARNING' : (ev.verdict === 'clause_corrected' ? '↻ VERIFIED AFTER CLAUSE CORRECTION' : '✕ BLOCKED — never shown as a warning');
  h += '<div class="verdict ' + vcls + '"><span>' + vtext + '</span><span class="small">expected: ' + esc(c.expect) + ' · ' +
       (ev.matches ? '<b class="good">matches expected ✓</b>' : '<b class="bad">does not match expected ✗</b>') +
       (c.repair_rounds ? ' · repaired in round ' + c.repair_rounds : '') + '</span></div>';

  const foundClause = ev.qc.ok && ev.qc.clause_id ? ev.qc.clause_id : f.clause_id;
  h += '<h3 style="margin:14px 0 4px;font-size:14px">Clause text — verified span highlighted</h3>';
  h += '<div class="clausebox">' + highlightClause(c.contract, foundClause, ev.qc) + '</div>';
  h += '<p class="small" style="margin-top:10px">The two deterministic gates above ran just now in your browser with JavaScript. Gate 3 is the score recorded in <code>eval/results.json</code> by the real Future AGI eval run.</p>';
  document.getElementById(targetId).innerHTML = h;
}

let SUITE = DATA.cases.filter(c => c.group === 'suite');
let FINDINGS = DATA.cases.filter(c => c.group === 'findings');
let curSuite = 'V1', curFinding = FINDINGS.length ? FINDINGS[0].id : null;

function listCases(list, targetListId, targetDetailId, activeId, pickName){
  const box = document.getElementById(targetListId);
  box.innerHTML = list.map(c => {
    const ev = evalCase(c);
    const cls = ev.verdict === 'verified' ? 'good' : (ev.verdict === 'clause_corrected' ? 'warn' : 'bad');
    return '<button class="case-btn ' + (c.id === activeId ? 'active' : '') + '" onclick="' + pickName + '(\'' + c.id + '\')">' +
      '<span><span class="id">' + esc(c.id) + '</span><span class="atk">' + esc(c.attack.replaceAll('_',' ')) + '</span></span>' +
      '<span class="pill ' + cls + '">' + esc(ev.verdict.replaceAll('_',' ')) + '</span></button>';
  }).join('');
}

function pickSuite(id){ curSuite = id; renderSuite(); }
function pickFinding(id){ curFinding = id; renderFindings(); }
function renderSuite(){
  listCases(SUITE, 'suite-list', 'suite-detail', curSuite, 'pickSuite');
  const c = SUITE.find(x => x.id === curSuite) || SUITE[0];
  renderDetail(c, evalCase(c), 'suite-detail');
}
function renderFindings(){
  listCases(FINDINGS, 'findings-list', 'findings-detail', curFinding, 'pickFinding');
  const c = FINDINGS.find(x => x.id === curFinding) || FINDINGS[0];
  renderDetail(c, evalCase(c), 'findings-detail');
}

function runAll(){
  let ok = 0;
  const rows = SUITE.map(c => {
    const ev = evalCase(c);
    if (ev.matches) ok++;
    return '<tr><td><b>' + esc(c.id) + '</b></td><td>' + esc(c.attack.replaceAll('_',' ')) + '</td><td>' + esc(c.expect) + '</td><td class="' +
      (ev.verdict === 'verified' ? 'good' : ev.verdict === 'clause_corrected' ? 'warn' : 'bad') + '"><b>' + esc(ev.verdict) + '</b></td><td>' +
      (ev.qc.ok ? (ev.qc.status === 'clause_corrected' ? 'corrected' : 'ok') : esc(ev.qc.status)) + '</td><td>' +
      (ev.st.ok ? 'ok' : 'statute_invalid') + '</td><td>' + (ev.hasScore ? esc(ev.score) : '—') + '</td><td>' +
      (ev.matches ? '<span class="good">✓</span>' : '<span class="bad">✗</span>') + '</td></tr>';
  }).join('');
  const box = document.getElementById('suite-summary');
  box.innerHTML = '<b style="font-size:16px">Live deterministic re-check: ' + ok + ' / ' + SUITE.length + ' match the expected verdicts.</b>' +
    '<span class="note"> — quote + statute gates computed now in your browser; faithfulness column is the recorded Future AGI score.</span>' +
    '<div style="overflow:auto"><table><thead><tr><th>ID</th><th>Attack</th><th>Expected</th><th>Computed verdict</th><th>Quote gate</th><th>Statute gate</th><th>Faithfulness (recorded)</th><th>Match</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
}

function showTab(name){
  ['suite','findings','own'].forEach(t => document.getElementById('tab-' + t).classList.toggle('hidden', t !== name));
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
}

// -------- tab 3: try your own quote --------
function onContractChange(){
  const file = document.getElementById('own-contract').value;
  const c = DATA.contracts[file];
  const cs = document.getElementById('own-clause');
  cs.innerHTML = c.clauses.map(x => '<option value="' + esc(x.id) + '">' + esc(x.id) + (x.title ? ' — ' + esc(x.title) : '') + '</option>').join('');
  const st = document.getElementById('own-statute');
  const sorted = [...DATA.statutes].sort((a,b) => (b.contract_types.includes(c.type) ? 1 : 0) - (a.contract_types.includes(c.type) ? 1 : 0));
  st.innerHTML = sorted.map(s => '<option value="' + esc(s.id) + '">' + esc(s.id) + ' — ' + esc(s.law) + ' ' + esc(s.article) + (s.contract_types.includes(c.type) ? '' : ' (wrong contract type)') + '</option>').join('');
  // preselect the statute of the first verified finding for this contract, if any
  const f = FINDINGS.find(x => x.contract === file);
  if (f) { cs.value = f.finding.clause_id; st.value = f.finding.statute_id; document.getElementById('own-quote').value = f.finding.quote; }
  else { document.getElementById('own-quote').value = c.clauses[0].text.slice(0, 80); }
  document.getElementById('own-result').innerHTML = '';
}
function onClauseChange(){
  const file = document.getElementById('own-contract').value;
  const cid = document.getElementById('own-clause').value;
  const f = DATA.cases.find(x => x.contract === file && x.finding.clause_id === cid);
  if (f && f.recorded.verdict !== 'clause_corrected') document.getElementById('own-quote').value = f.finding.quote;
  document.getElementById('own-result').innerHTML = '';
}
function selectedFinding(){
  const file = document.getElementById('own-contract').value;
  const cid = document.getElementById('own-clause').value;
  return DATA.cases.find(x => x.contract === file && x.finding.clause_id === cid);
}
function loadExact(){
  const f = selectedFinding();
  if (!f) return;
  document.getElementById('own-quote').value = f.finding.quote;
  document.getElementById('own-statute').value = f.finding.statute_id;
  runOwn();
}
function loadFake(){
  const q = document.getElementById('own-quote').value;
  let f = q.replace('3개월', '6개월').replace('3 months', '6 months').replace('7일', '3일').replace('7 days', '3 days').replace('30일', '7일').replace('30 days', '7 days');
  if (f === q) f = q + ' (추가 조항)';
  document.getElementById('own-quote').value = f;
  runOwn();
}
function runOwn(){
  const file = document.getElementById('own-contract').value;
  const c = DATA.contracts[file];
  const cid = document.getElementById('own-clause').value;
  const sid = document.getElementById('own-statute').value;
  const quote = document.getElementById('own-quote').value;
  const qc = verifyQuote(quote, cid, c.clauses);
  const st = checkStatute(sid, c.type);
  const rec = DATA.cases.find(x => x.contract === file && x.finding.clause_id === cid && normalize(x.finding.quote) === normalize(quote));
  let h = '<div class="gates">';
  let qcls = qc.ok ? (qc.status === 'clause_corrected' ? 'warn' : 'good') : 'bad';
  let qlabel = qc.ok ? (qc.status === 'clause_corrected' ? 'CORRECTED' : 'PASS') : 'BLOCKED';
  let qmsg = '<span class="code">' + esc(qc.status) + '</span> — ' + esc(qc.message);
  if (qc.ok) qmsg += '<br>offsets: <b>' + qc.start + '–' + qc.end + '</b> in clause ' + esc(qc.clause_id);
  h += gateCard('Gate 1 · Exact quote (live)', qlabel, qcls, qc.status, qmsg);
  let scls = st.ok ? 'good' : 'bad';
  let smsg = '<span class="code">' + esc(sid) + '</span> — ' + esc(st.message);
  if (st.ok && st.statute) smsg += '<br>' + esc(st.statute.law) + ' ' + esc(st.statute.article) + ' (' + esc(st.statute.title) + ')';
  h += gateCard('Gate 2 · Curated statute (live)', st.ok ? 'PASS' : 'BLOCKED', scls, sid, smsg);
  let fcls = 'muted', flabel = 'NOT RUN HERE';
  let fhead = 'Future AGI faithfulness judge';
  let fmsg = 'In the agent this gate runs only after Gates 1 and 2 pass: <code>fi.evals.evaluate("faithfulness", model="gemini/…", augment=True)</code>. Run <code>python -m contract_guard serve</code> for a live scored review.';
  if (qc.ok && st.ok && rec && rec.recorded.faithfulness_score !== null) {
    const sc = rec.recorded.faithfulness_score;
    fcls = sc >= THRESHOLD ? 'good' : 'bad'; flabel = sc >= THRESHOLD ? 'PASS (recorded)' : 'BLOCKED (recorded)';
    fhead = 'recorded score ' + sc + ' / threshold ' + THRESHOLD;
    fmsg = 'This exact claim is in the real run (' + esc(rec.id) + '), so its recorded Future AGI score is shown. It is not recomputed in the browser.';
  } else if (!qc.ok || !st.ok) {
    fhead = 'skipped — deterministic gate failed'; fmsg = 'The agent blocks this claim before spending a Future AGI judge call.';
  }
  h += gateCard('Gate 3 · Faithfulness', flabel, fcls, fhead, fmsg) + '</div>';
  let verdict, vcls;
  if (!qc.ok || !st.ok) { verdict = '✕ BLOCKED at the deterministic gate — never reaches the judge'; vcls = 'blocked'; }
  else if (rec && rec.recorded.faithfulness_score !== null && rec.recorded.faithfulness_score < THRESHOLD) { verdict = '✕ BLOCKED — recorded faithfulness below threshold'; vcls = 'blocked'; }
  else if (rec && rec.recorded.faithfulness_score !== null) { verdict = '✓ VERIFIED (live gates + recorded faithfulness ' + rec.recorded.faithfulness_score + ')'; vcls = 'ok'; }
  else { verdict = '→ PASSES the live deterministic gates — would now go to the Future AGI faithfulness judge'; vcls = 'corrected'; }
  h += '<div class="verdict ' + vcls + '"><span>' + verdict + '</span></div>';
  const foundClause = qc.ok && qc.clause_id ? qc.clause_id : cid;
  h += '<div class="clausebox">' + highlightClause(file, foundClause, qc) + '</div>';
  document.getElementById('own-result').innerHTML = h;
}

document.getElementById('own-contract').innerHTML = Object.values(DATA.contracts).map(c => '<option value="' + esc(c.filename) + '">' + esc(c.filename) + '</option>').join('');
onContractChange();
renderSuite();
renderFindings();
runAll();
</script>
</body></html>"""


def main() -> int:
    data = build_data()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    nav = demo_nav("verifier")
    html = (HTML
            .replace("__NAV__", nav)
            .replace("__JUDGE__", data["models"]["judge"] or "gemini")
            .replace("__THRESHOLD__", str(data["threshold"]))
            .replace("__REPO__", REPO_URL)
            .replace("__VIDEO__", VIDEO_URL)
            .replace("__DATA__", payload))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({len(html):,} bytes) — {len(data['cases'])} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
