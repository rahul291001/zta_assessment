"""Exports (CSV / JSON / XLSX) and the executive report (DOCX), built ONLY from the redacted
dashboard dataset, so nothing can appear in an export that the dashboard would not show.

CSV and JSON are byte-deterministic and hashed. XLSX/DOCX containers embed zip timestamps; their
document properties are pinned to the ZTA run date, but they are excluded from the determinism hash.
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime
from pathlib import Path

from .jsonio import dumps

TABULAR = {
    "top10": ["rank", "issue_id", "title", "priority", "severity_max", "confidence_min", "tier", "evidence_status",
              "controls", "zta_tests", "control_tests"],
    "backup": ["rank", "section", "issue_id", "title", "priority", "severity_max", "confidence_min", "tier",
               "evidence_status", "controls", "zta_tests", "control_tests", "why_not_top"],
    "baseline_assessment": ["control_id", "domain", "name", "tier", "result", "assurance", "evidence_completeness",
                            "evaluated_tests", "applicable_tests", "applicability", "applicability_reason",
                            "direct_tests", "result_reason", "pillar"],          # pillar appended (0.3.0)
    "recommendations": ["control_id", "control_name", "tier", "expected_state", "observed", "actions",
                        "where_to_configure", "references", "licence", "caveats", "zta_tests"],
    "findings_all": ["test_id", "title", "zta_status", "skip_reason", "zta_risk", "evidence_state",
                     "evidence_basis", "disposition", "controls", "result"],
}


def _issue_rows(issues: list[dict], key: str) -> list[dict]:
    # G2 condition 2: severity and confidence are reported separately from the combined priority
    return [{"rank": i.get(key), "section": i.get("backup_section") or "", "issue_id": i["issue_id"],
             "title": i["title"], "priority": f"{i['priority']:.3f}",
             "severity_max": f"{max(s['severity'] for s in i['control_scores']):.3f}",
             "confidence_min": f"{min(s['confidence']['value'] for s in i['control_scores']):.2f}",
             "tier": i["max_tier"], "evidence_status": i["evidence_status"], "controls": "; ".join(i["controls"]),
             "zta_tests": "; ".join(i["test_ids"]),
             "control_tests": " | ".join(f"{c}: {', '.join(t)}" for c, t in i["control_tests"].items()),
             "why_not_top": i.get("why_not_top") or ""} for i in issues]


def _pillar_name(d: dict, pid: str | None) -> str:
    """Display name of a Zero Trust pillar; empty for datasets produced before catalogue 0.3.0."""
    return ((d.get("pillars") or {}).get(pid) or {}).get("name", "") if pid else ""


def tables(d: dict, view: str | None = None) -> dict[str, list[dict]]:
    view = view or d["meta"]["primary_view"]
    v = d["prioritisation"][view]
    recs = [c["recommendation"] for c in d["controls"] if c.get("recommendation")]
    return {
        "top10": _issue_rows(v["top"], "top_rank"),
        "backup": _issue_rows(v["backup"], "backup_rank"),
        "baseline_assessment": [{
            "control_id": c["id"], "domain": c["domain"], "name": c["name"], "tier": c["tier"],
            "result": ("Compliant (partial evidence)" if c["control_result"] == "Baseline compliant"
                       and c["assurance"] == "partial" else c["control_result"]),
            "assurance": c["assurance"],
            "evidence_completeness": "complete" if c["evidence_completeness"]["complete"] else "partial",
            "evaluated_tests": c["evidence_completeness"]["evaluated_tests"],
            "applicable_tests": c["evidence_completeness"]["applicable_tests"],
            "applicability": c["applicability"],
            "applicability_reason": c["applicability_reason_code"],
            "direct_tests": "; ".join(e["test_id"] for e in c["evidence"] if e["role"] == "direct"),
            "result_reason": c["result_reason"],
            "pillar": _pillar_name(d, c.get("pillar"))} for c in d["controls"]],
        "recommendations": [{
            "control_id": r["control_id"], "control_name": r["control_name"], "tier": r["tier"],
            "expected_state": r["expected_state"],
            "observed": " | ".join(f"{o['test_id']}: {o['result']}" for o in r["observed_state"]),
            "actions": " | ".join(a["step"] for a in r["actions"]),
            "where_to_configure": " | ".join(f"{p['text']}: {p['url']}" for p in r["where_to_configure"]),
            "references": " | ".join(x["url"] for a in r["actions"] for x in a["references"]),
            "licence": " | ".join(sorted({l["product"] for l in r["licence_prerequisites"]})),
            "caveats": " | ".join(f"{c['type']}: {c['text']}" for c in r["caveats"]),
            "zta_tests": "; ".join(o["test_id"] for o in r["observed_state"])} for r in recs],
        "findings_all": [{
            "test_id": t["test_id"], "title": t["title"], "zta_status": t["zta_status"],
            "skip_reason": t.get("skip_reason") or "", "zta_risk": t.get("zta_risk") or "",
            "evidence_state": t["evidence_state"], "evidence_basis": t.get("evidence_basis") or "",
            "disposition": t["disposition"], "controls": "; ".join(c["control"] for c in t["controls"]),
            "result": t.get("result") or ""} for t in d["tests"]],
    }


# H4: characters that make a spreadsheet cell a formula (incl. full-width forms and control prefixes)
FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def is_formula_like(v) -> bool:
    return isinstance(v, str) and bool(v) and (v[0] in FORMULA_TRIGGERS or v.lstrip()[:1] in FORMULA_TRIGGERS)


def csv_safe(v):
    """Untrusted text as literal spreadsheet content: prefix ' when it could start a formula (OWASP)."""
    return "'" + v if is_formula_like(v) else v


def to_csv(rows: list[dict], cols: list[str]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else csv_safe(r.get(k))) for k in cols})
    return ("﻿" + buf.getvalue()).encode("utf-8")   # BOM so Excel opens UTF-8 correctly


def _run_date(d: dict) -> datetime:
    try:
        return datetime.fromisoformat(str(d["meta"]["zta_executed_at"])[:19])
    except (KeyError, ValueError):
        return datetime(2000, 1, 1)


def to_xlsx(d: dict, tabs: dict[str, list[dict]], path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    wb.remove(wb.active)
    head, fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1757AC")

    def put(ws, row: int, col: int, value):
        # H4: every text value is a literal string cell (never a formula); quotePrefix keeps it literal on edit
        cell = ws.cell(row=row, column=col)
        cell.value = value
        if isinstance(value, str):
            cell.data_type = "s"
            if is_formula_like(value):
                cell.quotePrefix = True
        return cell

    for name, cols in TABULAR.items():
        ws = wb.create_sheet(name[:31])
        for j, col in enumerate(cols, 1):
            put(ws, 1, j, col)
        for c in ws[1]:
            c.font, c.fill = head, fill
        for i, r in enumerate(tabs[name], 2):
            for j, k in enumerate(cols, 1):
                put(ws, i, j, r.get(k))
        for i, col in enumerate(cols, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = min(60, max(10, len(col) + 4))
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"
    about = wb.create_sheet("about", 0)
    for line in [("Oreta Zero Trust assessment export", ""), ("Data class", d["meta"].get("data_class", "unclassified")),
                 ("Method status", " · ".join(f"{k}: {v}" for k, v in d["meta"]["approvals"].items())),
                 ("ZTA version", d["meta"]["zta_version"]),
                 ("Baseline", f'{d["meta"].get("baseline_name") or "Oreta baseline"} {d["meta"]["catalogue_version"]}'), ("Scoring", d["meta"]["scoring_config"]["status"]),
                 ("Output hash", d["output_hash"]), ("Redaction", d["meta"]["redaction"])]:
        r = about.max_row + 1 if about.max_row > 1 or about['A1'].value else 1
        for j, v in enumerate(line, 1):
            put(about, r, j, v)
    about["A1"].font = Font(bold=True, size=14)
    about.column_dimensions["A"].width, about.column_dimensions["B"].width = 22, 110
    wb.properties.created = wb.properties.modified = _run_date(d)
    wb.properties.creator = "Oreta"
    wb.save(path)


# ------------------------------------------------------------------------------ executive report
def executive_report(d: dict, path, view: str | None = None, labels: dict | None = None) -> None:
    """Assessment report (DOCX); see ``report.py``. ``path`` may be a file path or a binary stream."""
    from .report import build
    build(d, path, view, labels)


AUTHORING_NOTE = re.compile(r"\bv0\.\d\b|\bZTA\b|not covered by any|\(D\d\d-\d\d\)|wording", re.I)


def why_it_matters(c: dict) -> str:
    """Plain 'why it matters' text: the catalogue rationale, or the approved objective where the rationale is
    an authoring note (mirrors dashboard/src/model.ts whyItMatters)."""
    r = c.get("rationale") or ""
    return r if r and not AUTHORING_NOTE.search(r) else c.get("objective", "")


def plain_status(i: dict) -> str:
    """Plain-language reason an issue is not a priority finding, derived from the ranking flags only
    (the numeric explanation stays in ``why_not_top`` for technical views)."""
    if i.get("redundant_with"):
        return ("Fully explained by findings ranked on their own (" + ", ".join(i["redundant_with"]) +
                "); kept for completeness and not counted twice.")
    if not i["confirmed"]:
        return "Rests only on weak evidence; not confirmed as a security failure."
    if i.get("tied_with_top"):
        return "Equal in priority to the last priority finding; listed after it by the documented tie-break."
    return "Confirmed deviation ranked below the priority findings."


def build_all(d: dict, out_dir: Path) -> dict[str, str]:
    """Write all exports; return {name: sha256} for the deterministic (CSV/JSON) files."""
    import hashlib
    out_dir.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    tabs = tables(d)
    for name, cols in TABULAR.items():
        data = to_csv(tabs[name], cols)
        (out_dir / f"{name}.csv").write_bytes(data)
        hashes[f"{name}.csv"] = hashlib.sha256(data).hexdigest()
    alt_tabs = tables(d, "individual")
    for name in ("top10", "backup"):
        data = to_csv(alt_tabs[name], TABULAR[name])
        (out_dir / f"{name}_individual_controls.csv").write_bytes(data)
        hashes[f"{name}_individual_controls.csv"] = hashlib.sha256(data).hexdigest()
    about = [{"key": "data_class", "value": d["meta"].get("data_class", "unclassified")},
             {"key": "zta_version", "value": d["meta"]["zta_version"]},
             {"key": "catalogue_version", "value": d["meta"]["catalogue_version"]},
             {"key": "scoring", "value": d["meta"]["scoring_config"]["version"]},
             {"key": "primary_view", "value": d["meta"]["primary_view"]},
             {"key": "output_hash", "value": d["output_hash"]},
             {"key": "redaction", "value": d["meta"]["redaction"]}]
    about += [{"key": f"approval_{k}", "value": v} for k, v in d["meta"]["approvals"].items()]
    data = to_csv(about, ["key", "value"])
    (out_dir / "about.csv").write_bytes(data)
    hashes["about.csv"] = hashlib.sha256(data).hexdigest()
    data = dumps(d).encode("utf-8")
    (out_dir / "assessment.json").write_bytes(data)
    hashes["assessment.json"] = hashlib.sha256(data).hexdigest()
    try:
        to_xlsx(d, tabs, out_dir / "oreta_assessment.xlsx")
    except ImportError:
        pass
    try:
        executive_report(d, out_dir / "executive_report.docx")
    except ImportError:
        pass
    return dict(sorted(hashes.items()))
