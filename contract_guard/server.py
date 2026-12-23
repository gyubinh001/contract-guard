"""Local web demo for Contract Guard — standard library only.

    python -m contract_guard serve      -> http://127.0.0.1:8765
"""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .agent import ContractGuard, detect_language
from .clauses import split_contract
from .llm import get_client
from .report import render_report_html, render_markdown, nav_bar
from .tracing import start_tracing, render_trace_html
from .verifier import Verifier, load_statutes

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
_RESULTS: dict[str, dict] = {}
_LOCK = threading.Lock()
MAX_BODY = 400_000  # a pasted contract, not an upload endpoint


def resolve_sample(name: str) -> Path | None:
    """Return a sample.txt path inside samples/, or None (rejects traversal)."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    fp = (SAMPLES / name).resolve()
    try:
        fp.relative_to(SAMPLES.resolve())
    except ValueError:
        return None
    if not fp.is_file() or fp.suffix != ".txt":
        return None
    return fp

UI = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract Guard — live</title>
<style>
body{margin:0;background:#f5f7fb;color:#101828;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif}
.wrap{max-width:980px;margin:0 auto;padding:34px 22px 70px}
h1{font-size:34px;letter-spacing:-.02em;margin:6px 0 6px} .lead{color:#667085;font-size:15px;max-width:760px}
.pill{display:inline-block;background:#101828;color:#fff;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600}
.samples{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0 10px}
.samples button{background:#fff;border:1px solid #d0d5dd;border-radius:999px;padding:7px 13px;font-size:13px;cursor:pointer}
.samples button:hover{border-color:#2e5bff;color:#2e5bff}
textarea{width:100%;height:380px;box-sizing:border-box;border:1px solid #d0d5dd;border-radius:14px;padding:14px;font-family:'Noto Sans KR',ui-monospace,Menlo,monospace;font-size:13px;line-height:1.6;background:#fff}
.row{display:flex;gap:10px;align-items:center;margin-top:12px;flex-wrap:wrap}
select{padding:8px 10px;border-radius:10px;border:1px solid #d0d5dd;font-size:13px;background:#fff}
.go{background:#2e5bff;color:#fff;border:0;border-radius:10px;padding:11px 18px;font-size:14px;font-weight:700;cursor:pointer}
.go:disabled{opacity:.5;cursor:wait}
.note{color:#667085;font-size:12.5px;margin-top:10px;line-height:1.6}
.steps{background:#fff;border:1px solid #e4e7ec;border-radius:14px;padding:14px 18px;margin-top:18px;font-size:13px;color:#475467}
.steps code{background:#f2f4f7;border-radius:5px;padding:1px 5px}
</style></head><body><div class="wrap">
<span class="pill">Contract Guard</span>
<h1>Verify before you warn.</h1>
<p class="lead">Paste a contract. The agent scans it with Gemini, then every warning must pass three checks before it is shown: an <b>exact verbatim quote</b> from the cited clause, a <b>curated statute</b>, and a <b>Future AGI <code>ai-evaluation</code> faithfulness judge</b>. Failures are repaired once and re-checked; anything still failing is blocked.</p>
<div class="samples">
 <button onclick="loadSample('ko_employment_contract.txt')">Korean employment contract</button>
 <button onclick="loadSample('ko_lease_contract.txt')">Korean housing lease</button>
 <button onclick="loadSample('en_employment_contract.txt')">English employment contract</button>
</div>
<textarea id="contract" placeholder="Paste contract text here, or pick a sample above..."></textarea>
<div class="row">
 <select id="ctype"><option value="auto">Type: auto</option><option value="employment">employment</option><option value="lease">lease</option></select>
 <button class="go" id="go" onclick="review()">Review contract (live)</button>
 <span id="status" class="note"></span>
</div>
<div class="steps">
 <b>Checks a finding must pass</b><br>
 1. <code>verify.quote</code> — the quote is a contiguous substring of the cited clause (character offsets computed in code, not by the model).<br>
 2. <code>verify.statute</code> — the statute ID is in the curated reference and matches the contract type.<br>
 3. <code>verify.faithfulness</code> — Future AGI <code>ai-evaluation</code> <code>evaluate("faithfulness", model="gemini/…", augment=True)</code> scores the explanation against quoted clause + statute text (threshold 0.8).<br>
 4. <code>agent.repair</code> — failing findings get the verifier's feedback and are re-checked; still failing → <b>blocked</b>, never shown as a warning.
</div>
</div>
<script>
async function loadSample(name){
  const r = await fetch('/api/sample/' + encodeURIComponent(name));
  document.getElementById('contract').value = await r.text();
  document.getElementById('ctype').value = name.includes('lease') ? 'lease' : 'employment';
}
async function review(){
  const text = document.getElementById('contract').value.trim();
  if(!text){ document.getElementById('status').textContent = 'Paste a contract first.'; return; }
  const btn = document.getElementById('go'); btn.disabled = true;
  document.getElementById('status').textContent = 'Running scan → verify → repair → verify (live Gemini calls)…';
  try{
    const r = await fetch('/api/review', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({text, type: document.getElementById('ctype').value})});
    const j = await r.json();
    if(j.error){ throw new Error(j.error); }
    window.location = '/result/' + j.id;
  }catch(e){ document.getElementById('status').textContent = 'Error: ' + e.message; btn.disabled = false; }
}
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quieter logs
        pass

    def _send(self, code: int, body: bytes, content_type: str = "text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self._send(200, UI.encode("utf-8"))
        if path.startswith("/api/sample/"):
            name = path[len("/api/sample/"):]
            fp = resolve_sample(name)
            if fp is None:
                return self._send(404, b"not found", "text/plain")
            return self._send(200, fp.read_text(encoding="utf-8").encode("utf-8"), "text/plain; charset=utf-8")
        if path.startswith("/result/"):
            rid = path[len("/result/"):]
            item = _RESULTS.get(rid)
            if not item:
                return self._send(404, b"result not found", "text/plain")
            return self._send(200, item["report_html"].encode("utf-8"))
        if path.startswith("/trace/"):
            rid = path[len("/trace/"):]
            item = _RESULTS.get(rid)
            if not item:
                return self._send(404, b"trace not found", "text/plain")
            return self._send(200, item["trace_html"].encode("utf-8"))
        if path.startswith("/report.md/"):
            rid = path[len("/report.md/"):]
            item = _RESULTS.get(rid)
            if not item:
                return self._send(404, b"not found", "text/plain")
            return self._send(200, item["md"].encode("utf-8"), "text/markdown; charset=utf-8")
        return self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if urlparse(self.path).path != "/api/review":
            return self._send(404, b"not found", "text/plain")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                return self._send(413, json.dumps({"error": f"body must be 1–{MAX_BODY} bytes"}).encode("utf-8"),
                                  "application/json; charset=utf-8")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("expected a JSON object")
            text = str(payload.get("text", ""))
            if not text.strip():
                raise ValueError("empty contract")
            ctype = payload.get("type") or "auto"
            if ctype == "auto":
                ctype = "lease" if any(k in text for k in ("임대차", "임대인", "보증금", "차임")) else "employment"
            lang = detect_language(text)

            tracer = start_tracing(project_name="contract-guard")
            guard = ContractGuard(client=get_client(), verifier=Verifier(load_statutes()), tracer=tracer)
            report = guard.review(text, filename="pasted_contract.txt", contract_type=ctype, language=lang,
                                  run_label="web")
            tracer.flush()
            spans = list(tracer.collector.spans)
            tracer.shutdown()
            trace_html = render_trace_html(spans, title="Contract Guard — Future AGI trace — live review")
            rid = uuid.uuid4().hex[:10]
            nav_html = nav_bar("← New review", "/", [("Open Future AGI trace →", f"/trace/{rid}"),
                                                      ("report.md", f"/report.md/{rid}")])
            html_page = render_report_html(report, trace_html="", title="Contract Guard — live review",
                                           nav_html=nav_html, trace_href=f"/trace/{rid}")
            with _LOCK:
                _RESULTS[rid] = {"report": report, "report_html": html_page, "trace_html": trace_html,
                                 "md": render_markdown(report)}
            body = json.dumps({"id": rid, "stats": report["stats"]}).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8")
        except Exception as exc:
            body = json.dumps({"error": str(exc)[:500]}).encode("utf-8")
            return self._send(500, body, "application/json; charset=utf-8")


def serve(host: str = "127.0.0.1", port: int = 8765):
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Contract Guard live demo: http://{host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
