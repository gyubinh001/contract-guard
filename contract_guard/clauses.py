"""Clause splitting, text normalisation and exact-quote verification.

The verifier never lets a language model decide whether a quote exists.
It checks characters in code, and only returns offsets that were found.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, asdict
from difflib import SequenceMatcher
from typing import Optional

_KO_HEADING = re.compile(r"^\s*(제\s*\d+\s*조(?:\s*의\s*\d+)?)\s*(\([^)]*\))?\s*(.*)$")
_EN_HEADING = re.compile(r"^\s*(Article\s+\d+[A-Za-z]?)\s*(\([^)]*\))?\s*[:.\-]?\s*(.*)$", re.I)

_QUOTE_TRANSLATION = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u00a0": " ", "\u3000": " ",
})


@dataclass
class Clause:
    id: str                 # e.g. "제5조" or "Article 5"
    title: str              # e.g. "위약금"
    heading: str            # e.g. "제5조(위약금)"
    text: str               # full clause text including the heading
    start: int              # start offset in the original contract text
    end: int                # end offset in the original contract text
    number: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class QuoteCheck:
    ok: bool
    status: str                     # ok | clause_corrected | quote_not_found | quote_too_short
    clause_id: Optional[str]        # the clause the quote was actually found in
    cited_clause_id: str
    quote: str
    start: Optional[int] = None     # offsets in the original contract text
    end: Optional[int] = None
    clause_start: Optional[int] = None
    clause_end: Optional[int] = None
    normalized_quote: str = ""
    message: str = ""
    closest: Optional[dict] = None  # best fuzzy match for repair feedback

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """NFKC + quote unification + whitespace collapsing, with a map to original indices."""
    canon: list[str] = []
    index_map: list[int] = []
    prev_space = False
    for i, ch in enumerate(text):
        nch = unicodedata.normalize("NFKC", ch).translate(_QUOTE_TRANSLATION)
        for c in nch:
            if c.isspace():
                if prev_space:
                    continue
                canon.append(" ")
                index_map.append(i)
                prev_space = True
            else:
                canon.append(c)
                index_map.append(i)
                prev_space = False
    # strip leading/trailing space from canonical form
    while canon and canon[0] == " ":
        canon.pop(0)
        index_map.pop(0)
    while canon and canon[-1] == " ":
        canon.pop()
        index_map.pop()
    return "".join(canon), index_map


def normalize(text: str) -> str:
    return normalize_with_map(text)[0]


def split_contract(text: str) -> list[Clause]:
    """Split a Korean or English contract into clauses by article headings."""
    lines = text.splitlines(keepends=True)
    offsets = []
    pos = 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln)

    heads: list[tuple[int, int, str, str, str]] = []  # (line_index, char_offset, id, title, heading)
    for i, ln in enumerate(lines):
        m = _KO_HEADING.match(ln) or _EN_HEADING.match(ln)
        if not m:
            continue
        cid = re.sub(r"\s+", " ", m.group(1)).strip()
        title = (m.group(2) or "").strip().strip("()").strip()
        heading = ln.strip()
        heads.append((i, offsets[i], cid, title, heading))

    if not heads:
        # No headings: treat the whole document as one clause.
        stripped_start = len(text) - len(text.lstrip())
        return [Clause(id="Clause 1", title="", heading="", text=text.strip(),
                       start=stripped_start, end=len(text.rstrip()), number=1)]

    clauses: list[Clause] = []
    for k, (line_i, char_off, cid, title, heading) in enumerate(heads):
        end_line = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        chunk = "".join(lines[line_i:end_line]).strip()
        start = char_off + (len(lines[line_i]) - len(lines[line_i].lstrip()))
        end = start + len(chunk)
        num = 0
        mm = re.search(r"(\d+)", cid)
        if mm:
            num = int(mm.group(1))
        clauses.append(Clause(id=cid, title=title, heading=heading, text=chunk, start=start, end=end, number=num))
    return clauses


def contract_preamble(text: str, clauses: list[Clause]) -> str:
    if not clauses:
        return ""
    return text[: clauses[0].start].strip()


def verify_quote(quote: str, cited_clause_id: str, clauses: list[Clause],
                 min_chars: int = 8) -> QuoteCheck:
    """Deterministically check that `quote` is an exact contiguous substring.

    Returns offsets into the original contract text when found.
    """
    norm_quote = normalize(quote or "")
    if len(norm_quote.replace(" ", "")) < min_chars:
        return QuoteCheck(ok=False, status="quote_too_short", clause_id=None,
                          cited_clause_id=cited_clause_id, quote=quote or "",
                          normalized_quote=norm_quote,
                          message=f"Quote is shorter than {min_chars} characters and cannot be verified.")

    by_id = {c.id: c for c in clauses}
    cited = by_id.get(cited_clause_id)

    def find_in(clause: Clause) -> Optional[tuple[int, int]]:
        canon, imap = normalize_with_map(clause.text)
        idx = canon.find(norm_quote)
        if idx < 0:
            return None
        # The canonical text starts at the clause's first non-space character.
        lead = len(clause.text) - len(clause.text.lstrip())
        orig_start = clause.start + lead + imap[idx]
        orig_last = clause.start + lead + imap[idx + len(norm_quote) - 1]
        return orig_start, orig_last + 1

    if cited is not None:
        span = find_in(cited)
        if span:
            return QuoteCheck(ok=True, status="ok", clause_id=cited.id,
                              cited_clause_id=cited_clause_id, quote=quote,
                              start=span[0], end=span[1],
                              clause_start=cited.start, clause_end=cited.end,
                              normalized_quote=norm_quote,
                              message="Exact substring found in the cited clause.")

    # Not in the cited clause: does it exist verbatim in another clause?
    for c in clauses:
        if c.id == cited_clause_id:
            continue
        span = find_in(c)
        if span:
            return QuoteCheck(ok=True, status="clause_corrected", clause_id=c.id,
                              cited_clause_id=cited_clause_id, quote=quote,
                              start=span[0], end=span[1],
                              clause_start=c.start, clause_end=c.end,
                              normalized_quote=norm_quote,
                              message=f"Quote exists verbatim in {c.id}, not in the cited {cited_clause_id}.")

    # Not found anywhere: compute the closest span of the cited clause for repair feedback.
    closest = None
    if cited is not None:
        canon_c, imap_c = normalize_with_map(cited.text)
        q = norm_quote
        best = (0.0, 0, 0)
        # Slide a window around the quote's length over the cited clause.
        w = max(4, min(len(q), len(canon_c)))
        step = max(1, w // 4)
        for s in range(0, max(1, len(canon_c) - w + 1), step):
            seg = canon_c[s:s + w]
            r = SequenceMatcher(None, q, seg).ratio()
            if r > best[0]:
                best = (r, s, s + w)
        if best[0] > 0.35:
            lead = len(cited.text) - len(cited.text.lstrip())
            closest = {
                "clause_id": cited.id,
                "text": cited.text[imap_c[best[1]]: imap_c[best[2] - 1] + 1],
                "ratio": round(best[0], 3),
            }

    return QuoteCheck(ok=False, status="quote_not_found", clause_id=None,
                      cited_clause_id=cited_clause_id, quote=quote,
                      normalized_quote=norm_quote, closest=closest,
                      message="Quote is not an exact substring of any clause (paraphrased or fabricated).")


def clause_context(clauses: list[Clause], max_chars: int = 24000) -> str:
    """Format clauses for the scanner prompt."""
    out = []
    for c in clauses:
        out.append(f"[{c.id}] {c.text}")
    text = "\n\n".join(out)
    return text[:max_chars]
