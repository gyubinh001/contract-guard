"""Future AGI tracing for Contract Guard.

Uses Future AGI's open-source `fi-instrumentation-otel` (register) and
`traceai-google-genai` to capture every Gemini call, plus custom spans for the
deterministic checks and the faithfulness evals.

By default spans are exported to a local JSONL/JSON collector so the project
runs with zero credentials on the hosted platform. If FI_API_KEY and
FI_SECRET_KEY are configured, `register()` exports to Future AGI's collector
as well (leave `local_exporter=None` to use only the hosted exporter).
"""

from __future__ import annotations

import contextlib
import html
import json
import os
import time
from typing import Any, Optional

from fi_instrumentation import register
from fi_instrumentation.fi_types import ProjectType
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from traceai_google_genai import GoogleGenAIInstrumentor


def _safe(v: Any, limit: int = 4000) -> Any:
    if isinstance(v, (str, int, float, bool)) or v is None:
        s = str(v) if not isinstance(v, str) else v
        return s if len(s) <= limit else s[:limit] + f"… ({len(s)} chars)"
    try:
        s = json.dumps(v, ensure_ascii=False, default=str)
        return s if len(s) <= limit else s[:limit] + f"… ({len(s)} chars)"
    except Exception:
        return str(v)[:limit]


class LocalSpanCollector(SpanExporter):
    """Collects spans in memory and can write them as JSON."""

    def __init__(self) -> None:
        self.spans: list[dict] = []

    def export(self, spans) -> SpanExportResult:
        for s in spans:
            ctx = s.context
            parent = s.parent
            self.spans.append({
                "name": s.name,
                "trace_id": format(ctx.trace_id, "032x") if ctx else None,
                "span_id": format(ctx.span_id, "016x") if ctx else None,
                "parent_id": format(parent.span_id, "016x") if parent else None,
                "start_ns": s.start_time,
                "end_ns": s.end_time,
                "duration_ms": round((s.end_time - s.start_time) / 1e6, 2) if s.end_time and s.start_time else None,
                "attributes": {k: _safe(v) for k, v in (s.attributes or {}).items()},
                "events": [{"name": e.name, "attributes": {k: _safe(v) for k, v in (e.attributes or {}).items()}}
                           for e in (s.events or [])],
                "status": {"status_code": str(s.status.status_code) if s.status else "UNSET",
                           "description": (s.status.description if s.status else "") or ""},
            })
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def to_json(self) -> str:
        return json.dumps(self.spans, ensure_ascii=False, indent=2)


class Tracer:
    """Small wrapper around the OpenTelemetry tracer returned by Future AGI."""

    def __init__(self, provider, collector: LocalSpanCollector, tracer, project_name: str):
        self.provider = provider
        self.collector = collector
        self.tracer = tracer
        self.project_name = project_name
        self._instrumentor = None

    @contextlib.contextmanager
    def span(self, name: str, **attrs: Any):
        with self.tracer.start_as_current_span(name) as sp:
            for k, v in attrs.items():
                if v is not None:
                    sp.set_attribute(k, _safe(v, 8000) if not isinstance(v, (int, float, bool)) else v)
            try:
                yield sp
            except Exception as exc:  # record and re-raise
                sp.record_exception(exc)
                sp.set_status(trace.Status(trace.StatusCode.ERROR, str(exc)[:300]))
                raise

    def set(self, sp, **attrs: Any) -> None:
        for k, v in attrs.items():
            if v is not None:
                sp.set_attribute(k, _safe(v, 8000) if not isinstance(v, (int, float, bool)) else v)

    def flush(self) -> None:
        try:
            self.provider.force_flush()
        except Exception:
            pass

    def shutdown(self) -> None:
        try:
            self.provider.shutdown()
        except Exception:
            pass
        if self._instrumentor is not None:
            try:
                self._instrumentor.uninstrument()
            except Exception:
                pass


def start_tracing(project_name: str = "contract-guard", local: bool = True) -> Tracer:
    """Register a Future AGI tracer provider and instrument google-genai."""
    collector = LocalSpanCollector()
    has_cloud = bool(os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"))
    kwargs = dict(project_name=project_name, project_type=ProjectType.OBSERVE,
                  set_global_tracer_provider=True, batch=False, verbose=False)
    if local:
        kwargs["span_exporter"] = collector
    elif not has_cloud:
        # No hosted credentials: fall back to local collection rather than failing.
        kwargs["span_exporter"] = collector
    provider = register(**kwargs)
    instrumentor = GoogleGenAIInstrumentor()
    instrumentor.instrument(tracer_provider=provider)
    tracer = trace.get_tracer("contract-guard")
    t = Tracer(provider, collector, tracer, project_name)
    t._instrumentor = instrumentor
    t.cloud = has_cloud and not local
    return t


# --------------------------------------------------------------------------
# Trace tree + HTML renderer (used for docs/screenshots and the static demo)
# --------------------------------------------------------------------------

def build_tree(spans: list[dict]) -> list[dict]:
    by_id: dict[str, dict] = {}
    nodes: list[dict] = []
    for s in sorted(spans, key=lambda x: x.get("start_ns") or 0):
        n = dict(s, children=[])
        nodes.append(n)
        if s.get("span_id"):
            by_id[s["span_id"]] = n
    roots: list[dict] = []
    for n in nodes:
        pid = n.get("parent_id")
        if pid and pid in by_id and by_id[pid] is not n:
            by_id[pid]["children"].append(n)
        else:
            roots.append(n)
    return roots


def tree_to_dicts(roots: list[dict]) -> list[dict]:
    return roots


def _flatten(roots: list[dict]) -> list[dict]:
    out = []

    def walk(n, depth):
        out.append((depth, n))
        for c in n.get("children", []):
            walk(c, depth + 1)

    for r in roots:
        walk(r, 0)
    return out


def render_trace_html(spans: list[dict], title: str = "Contract Guard — Future AGI trace",
                      nav_html: str = "") -> str:
    roots = build_tree(spans)
    flat = _flatten(roots)
    if not flat:
        return "<html><body><p>No spans recorded.</p></body></html>"
    t0 = min((n.get("start_ns") or 0) for _, n in flat)
    t1 = max((n.get("end_ns") or 0) for _, n in flat)
    total = max(1, t1 - t0)
    rows = []
    for depth, n in flat:
        name = html.escape(str(n.get("name", "")))
        dur = n.get("duration_ms") or 0
        left = 100.0 * ((n.get("start_ns") or t0) - t0) / total
        width = max(0.6, 100.0 * ((n.get("end_ns") or 0) - (n.get("start_ns") or 0)) / total)
        attrs = n.get("attributes") or {}
        interesting = {k: v for k, v in attrs.items() if not k.startswith("gen_ai.input.messages") and k not in ("input.value", "output.value", "gen_ai.system_instructions")}
        attr_html = "".join(
            f"<span class='kv'><span class='k'>{html.escape(str(k))}</span>={html.escape(str(v))[:260]}</span>"
            for k, v in list(interesting.items())[:8]
        )
        cls = "span"
        if name.startswith("verify.faithfulness"):
            cls += " eval"
        if name.startswith("agent.repair") or name.startswith("verify.decision"):
            cls += " repair"
        if "GenerateContent" in name:
            cls += " llm"
        rows.append(
            f"<div class='row {cls}' style='margin-left:{depth*22}px'>"
            f"<div class='line'><span class='name'>{name}</span>"
            f"<span class='dur'>{dur:.0f} ms</span></div>"
            f"<div class='bar'><span style='left:{left:.2f}%;width:{width:.2f}%'></span></div>"
            f"<div class='attrs'>{attr_html}</div></div>"
        )
    span_count = len(flat)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
 body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Noto Sans KR',sans-serif;background:#0b1020;color:#e8ecf8;margin:0;padding:28px}}
 h1{{font-size:22px;margin:0 0 4px}} p.sub{{color:#8fa0c8;margin:0 0 18px;font-size:13px}}
 .legend{{display:flex;gap:14px;font-size:12px;color:#9fb0d6;margin-bottom:14px}}
 .dot{{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}}
 .span{{border-left:2px solid #26314f;padding:4px 0 4px 10px;margin:3px 0;font-size:12.5px}}
 .line{{display:flex;justify-content:space-between;gap:10px}}
 .name{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:#cfe0ff}}
 .llm .name{{color:#ffd479}} .eval .name{{color:#7ee2a8}} .repair .name{{color:#ff9b8a}}
 .dur{{color:#8fa0c8;font-variant-numeric:tabular-nums}}
 .bar{{position:relative;height:5px;background:#141c33;border-radius:3px;margin:3px 0 2px}}
 .bar span{{position:absolute;height:5px;background:#4f7cff;border-radius:3px}}
 .eval .bar span{{background:#2fbf71}} .llm .bar span{{background:#f0b429}} .repair .bar span{{background:#ef6f5c}}
 .attrs{{display:flex;flex-wrap:wrap;gap:4px 10px;color:#94a5ca;font-size:11px}}
 .kv{{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
 .k{{color:#6b7ba3;margin-right:3px}}
 .cg-nav{{display:flex;justify-content:space-between;gap:10px 14px;flex-wrap:wrap;align-items:center;background:#131b33;border:1px solid #26314f;border-radius:12px;padding:9px 14px;margin:0 0 18px;font-size:13px;line-height:1.4}}
 .cg-nav a{{color:#cfe0ff;text-decoration:none}} .cg-nav a:hover{{text-decoration:underline}}
 .cg-nav .brand{{color:#fff;font-weight:700;margin-right:12px}} .cg-nav .links{{display:flex;gap:6px 14px;flex-wrap:wrap}}
</style></head><body>
{nav_html}
<h1>{html.escape(title)}</h1>
<p class="sub">Future AGI <code>fi-instrumentation-otel</code> + <code>traceai-google-genai</code> · {span_count} spans · trace id <code>{html.escape(str(flat[0][1].get('trace_id')))}</code></p>
<div class="legend"><span><i class="dot" style="background:#4f7cff"></i>agent step</span>
<span><i class="dot" style="background:#f0b429"></i>Gemini call (traceAI)</span>
<span><i class="dot" style="background:#2fbf71"></i>Future AGI faithfulness eval</span>
<span><i class="dot" style="background:#ef6f5c"></i>repair / decision</span></div>
{''.join(rows)}
</body></html>"""
