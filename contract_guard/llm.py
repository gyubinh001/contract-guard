"""Gemini calls for Contract Guard (scanner, repair, baseline).

The model is instructed to return JSON. Nothing the model says about quotes is
trusted: every finding goes through `verifier.py` afterwards.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Optional

from google import genai
from google.genai import types

DEFAULT_MODEL = os.environ.get("CONTRACT_GUARD_MODEL", "gemini-3.5-flash-lite")

FINDING_FIELDS = (
    "clause_id", "quote", "risk_level", "risk_type", "statute_id",
    "explanation", "explanation_en", "confidence",
)


def get_client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Put it in .env (see .env.example).")
    return genai.Client(api_key=api_key)


def _extract_json(text: str) -> Any:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


def generate_json(client: genai.Client, system: str, user: str,
                  model: Optional[str] = None, temperature: float = 0.0,
                  retries: int = 3) -> Any:
    model = model or DEFAULT_MODEL
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    temperature=temperature,
                    max_output_tokens=8192,
                ),
            )
            return _extract_json(resp.text or "")
        except Exception as exc:  # rate limits, transient 5xx
            last_err = exc
            msg = str(exc)
            if any(k in msg for k in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "500", "deadline")):
                time.sleep(4 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Gemini call failed after {retries} attempts: {last_err}")


def clean_clause_id(value: Any) -> str:
    s = str(value or "").strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1].strip()
    return s


def _clean_findings(findings: list) -> list[dict]:
    out = []
    for f in findings:
        if not isinstance(f, dict):
            continue
        f = dict(f)
        if "clause_id" in f:
            f["clause_id"] = clean_clause_id(f["clause_id"])
        out.append(f)
    return out


def _statute_lines(statutes: list[dict], contract_type: str) -> str:
    rows = []
    for s in statutes:
        if contract_type in s.get("contract_types", []):
            rows.append(f"- {s['id']} | {s['law']} {s['article']}({s['title']}): {s['text']}")
    return "\n".join(rows)


SCANNER_SYSTEM = """You are Contract Guard's clause scanner.
You review consumer contracts for clauses that are likely unfair or unenforceable under Korean law.

Return ONLY a JSON object of the form:
{"findings": [{"clause_id": "...", "quote": "...", "risk_level": "high|medium|low", "risk_type": "...", "statute_id": "...", "explanation": "...", "explanation_en": "...", "confidence": 0.0}]}

Hard rules — a downstream verifier rejects anything that breaks them:
1. QUOTE: copy one contiguous substring of the clause body CHARACTER FOR CHARACTER (same spacing and punctuation). No ellipsis, no paraphrase, no added words, no ellipsis dots. It must be at least 10 characters and taken from the clause named in clause_id.
2. CLAUSE_ID: use exactly one clause ID from the contract WITHOUT brackets, e.g. 제5조 or Article 5 (not [제5조]).
3. STATUTE_ID: choose exactly one ID from the ALLOWED STATUTES list for this contract type.
4. EXPLANATION: write in the same language as the contract. State only what the quoted text says and what the cited statute provides. Never add facts, amounts, deadlines or outcomes that are not in the quote or the statute. Do not give legal advice.
5. EXPLANATION_EN: an English translation of explanation.
6. Only flag a clause when the quoted text itself contains the unfair term.
7. Check every clause in order. A clause that fixes a damages amount for quitting early or for breaching a non-compete is a penalty stipulation (LSA-20) even when it also restricts competition; do not skip such clauses.
8. At most 8 findings, most serious first. If nothing is unfair, return {"findings": []}."""


REPAIR_SYSTEM = """You are Contract Guard's repair step.
Some findings failed verification. Rewrite only the failing findings so that they pass the checks.
Return ONLY JSON: {"findings": [ ... ]} for the failing findings you keep, each with the SAME "case_id" it was given.
Rules:
- If the quote was not found: replace it with an exact contiguous substring copied character-for-character from the cited clause (no ellipsis, no paraphrase). If no exact substring supports the finding, drop the finding.
- If the explanation was not fully supported: remove every claim that is not directly stated in the quote or in the cited statute. Keep two short sentences: (1) what the quoted clause says, in the quote's own terms; (2) what the cited statute provides. Do NOT drop sentence (1) — explain the clause, not just the statute.
- Use only an allowed statute_id that matches the contract type.
- Keep the same clause_id unless the feedback says the quote belongs to another clause.
- If you keep a finding, echo its "case_id" exactly."""


def scan_contract(client: genai.Client, clauses, statutes: list[dict],
                  contract_type: str, model: Optional[str] = None,
                  temperature: float = 0.0) -> list[dict]:
    clause_text = "\n\n".join(f"[{c.id}] {c.text}" for c in clauses)
    user = (
        f"CONTRACT TYPE: {contract_type}\n\n"
        f"ALLOWED STATUTES:\n{_statute_lines(statutes, contract_type)}\n\n"
        f"CONTRACT CLAUSES:\n{clause_text}\n\n"
        "Review the contract and return the JSON object."
    )
    data = generate_json(client, SCANNER_SYSTEM, user, model=model, temperature=temperature)
    findings = data.get("findings", []) if isinstance(data, dict) else []
    return _clean_findings(findings)


def repair_findings(client: genai.Client, clauses, statutes: list[dict], contract_type: str,
                    cases: list[dict], model: Optional[str] = None) -> list[dict]:
    """cases: [{"case_id": "f0", "finding": {...}, "feedback": {...}}]"""
    clause_text = "\n\n".join(f"[{c.id}] {c.text}" for c in clauses)
    user = (
        f"CONTRACT TYPE: {contract_type}\n\n"
        f"ALLOWED STATUTES:\n{_statute_lines(statutes, contract_type)}\n\n"
        f"CONTRACT CLAUSES:\n{clause_text}\n\n"
        f"FAILING FINDINGS WITH VERIFIER FEEDBACK:\n{json.dumps(cases, ensure_ascii=False, indent=2)}\n\n"
        "Return the corrected findings as JSON, keeping each case_id."
    )
    data = generate_json(client, REPAIR_SYSTEM, user, model=model, temperature=0.0)
    findings = data.get("findings", []) if isinstance(data, dict) else []
    return _clean_findings(findings)


BASELINE_SYSTEM = """You are a contract reviewer. Review the contract and list the unfair or risky clauses you find.
Return a JSON object: {"findings": [{"clause_id": "...", "quote": "...", "risk_level": "high|medium|low", "risk_type": "...", "statute_id": "...", "explanation": "...", "explanation_en": "..."}]}.
For each unfair clause, give the clause number, a short quote from the clause, the relevant Korean statute, and explain in plain language why it is unfair (same language as the contract, plus an English translation)."""


def baseline_scan(client: genai.Client, contract_text: str, clauses, statutes: list[dict],
                  contract_type: str, model: Optional[str] = None,
                  temperature: float = 0.0) -> list[dict]:
    """A typical single-shot review prompt: no verbatim rule, no verifier, no repair."""
    ids = ", ".join(c.id for c in clauses)
    user = (
        f"CONTRACT TYPE: {contract_type}\n"
        f"CLAUSE IDS: {ids}\n"
        f"STATUTE IDS YOU MAY USE: {', '.join(s['id'] for s in statutes if contract_type in s.get('contract_types', []))}\n\n"
        f"CONTRACT:\n{contract_text}\n\n"
        "List the unfair clauses as JSON."
    )
    data = generate_json(client, BASELINE_SYSTEM, user, model=model, temperature=temperature)
    findings = data.get("findings", []) if isinstance(data, dict) else []
    return _clean_findings(findings)
