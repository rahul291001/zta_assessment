"""Normalise ZTA test records into findings. Raw records are kept unaltered.

Nothing here judges evidence quality or compliance; it only restructures and parses.
"""
from __future__ import annotations

import re
from typing import Any

from .schema import Profile, default_profile

# ---- evidence states (docs/evidence-quality.md) -------------------------------------------
EVIDENCE_STATES = (
    "evaluated_pass", "evaluated_fail", "unable_to_determine", "not_assessed_licence",
    "not_assessed_service_not_connected", "not_assessed_not_implemented", "not_applicable",
    "not_assessed_other",
    "unrecognised_status",   # P3: status value outside the schema profile; never compliant, never a gap
)

MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
LEADING_MARKS = re.compile(r"^(?:[✅❌⚠✔✖❗️]\s*)+")
VERDICT_LABEL = re.compile(r"^\*\*(?:Pass|Passed|Fail|Failed|Investigate|Warning|Error)\*\*\s*:\s*",
                           re.IGNORECASE)
REMEDIATION_HEADING = re.compile(r"\*\*Remediation actions?\*\*", re.IGNORECASE)
TRACKING_QUERY = re.compile(r"\?wt\.mc_id=[^#]*(?:#.*)?$")
TABLE_SEP = re.compile(r"^\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")


def evidence_state(rec: dict, profile: Profile | None = None) -> str:
    """Evidence state from status / skip code, as declared by the ZTA schema profile (P1)."""
    return (profile or default_profile()).evidence_state(rec)


def as_list(v: Any) -> list:
    if v is None or v == "":
        return []
    return list(v) if isinstance(v, list) else [v]


def clean_url(url: str) -> str:
    """Drop Microsoft's tracking-only query (and the fragment that follows it)."""
    return TRACKING_QUERY.sub("", url)


def links(text: str) -> list[dict]:
    # Link text is kept verbatim (including stray whitespace) - it is quoted evidence.
    return [{"text": t, "url": clean_url(u)} for t, u in MD_LINK.findall(text or "")]


def verdict_text(result: str | None) -> str | None:
    """First non-empty line of TestResult with leading status marks/labels removed."""
    for line in (result or "").splitlines():
        s = line.strip()
        if s:
            s = LEADING_MARKS.sub("", s)
            s = VERDICT_LABEL.sub("", s)
            return s.strip()
    return None


def parse_tables(text: str) -> list[dict]:
    """Extract GitHub-style markdown tables as {headers, rows}."""
    tables, lines = [], [ln.strip() for ln in (text or "").splitlines()]
    i = 0
    while i < len(lines) - 1:
        if "|" in lines[i] and TABLE_SEP.match(lines[i + 1]):
            headers = [c.strip() for c in lines[i].strip("|").split("|")]
            rows, j = [], i + 2
            while j < len(lines) and "|" in lines[j]:
                rows.append([c.strip() for c in lines[j].strip("|").split("|")])
                j += 1
            tables.append({"headers": headers, "rows": rows})
            i = j
        else:
            i += 1
    return tables


def parse_result(result: str | None) -> dict:
    text = result or ""
    return {
        "verdict_text": verdict_text(text),
        "tables": parse_tables(text),
        "links": links(text),
        "marks": {"pass": text.count("✅"), "fail": text.count("❌"),
                  "warn": text.count("⚠")},
        "length": len(text.strip()),
    }


def parse_description(desc: str | None) -> dict:
    text = desc or ""
    m = REMEDIATION_HEADING.search(text)
    rationale = text[: m.start()].strip() if m else text.strip()
    remediation = text[m.end():].strip() if m else ""
    actions = []
    for line in remediation.splitlines():
        s = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", line).strip()
        if s:
            actions.append({"text": s, "links": links(s)})
    return {"rationale": rationale, "remediation_text": remediation or None,
            "has_remediation_section": bool(m), "remediation_actions": actions}


def normalise_test(rec: dict, index: int, source_file: str, profile: Profile | None = None) -> dict:
    p = profile or default_profile()
    raw_id = p.get(rec, "id")
    result = p.get(rec, "result")
    return {
        "original_id": str(raw_id),
        "original_id_type": type(raw_id).__name__,
        "title": p.get(rec, "title"),
        "assessment_status": p.get(rec, "status"),
        "skip_reason": p.get(rec, "skip_code") or None,
        "skip_reason_text": p.get(rec, "skip_text"),
        "evidence_state": p.evidence_state(rec),
        # canonical vocabulary values; an unrecognised value becomes None (listed in compatibility.json)
        "original_severity": p.value("risk", p.get(rec, "risk")),
        "original_impact": p.value("impact", p.get(rec, "impact")),
        "implementation_cost": p.value("effort", p.get(rec, "effort")),
        "minimum_license": as_list(p.get(rec, "licence")),
        "source_pillar": as_list(p.get(rec, "pillar")),
        "category": p.get(rec, "category"),
        "sfi_pillar": p.get(rec, "sfi_pillar"),
        "tags": as_list(p.get(rec, "tags")),
        "applies_to": as_list(p.get(rec, "applies_to")),
        "description": parse_description(p.get(rec, "description")),
        "technical_evidence": {"raw": result, "parsed": parse_result(result)},
        "source_file": source_file,
        "source_index": index,
        "raw": rec,
    }


def normalise_report(report: dict, source_file: str, profile: Profile | None = None) -> list[dict]:
    p = profile or default_profile()
    return [normalise_test(rec, i, source_file, p)
            for i, rec in enumerate(report[p.data["report"]["tests_section"]])]
