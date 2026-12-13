"""ZTA per-test logs (``logs/<run>/2-Tests/<id>.md``).

Logged ``Status`` is meaningless (skipped tests are logged "Pass") and is never used as a
result (docs/data-quality.md). Logs are used only to find tests that ZTA ran but left
out of the report JSON ("log-only" tests) and to read their skip reason.
"""
from __future__ import annotations

import re
from pathlib import Path

from .discovery import ExportBundle
from .schema import Profile, default_profile
LICENCE_HINT = re.compile(r"\b(P1|P2|licen[cs]e|licensed|Governance plan|Premium|Intune)\b", re.I)
SERVICE_HINT = re.compile(r"not connected|disconnected", re.I)
LOG_ONLY_NOTE = ("Present in test logs but absent from the report JSON. Logged 'Status' is not "
                 "treated as a result; skip reason taken from the log body.")


def log_skip_state(reason: str | None) -> str:
    if not reason:
        return "not_assessed_other"
    if SERVICE_HINT.search(reason):
        return "not_assessed_service_not_connected"
    if LICENCE_HINT.search(reason):
        return "not_assessed_licence"
    return "not_assessed_other"


def parse_log(path: Path, profile: Profile | None = None) -> dict | None:
    pat = (profile or default_profile()).log_patterns()
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    test_id = title = reason = None
    for line in text.splitlines():
        if test_id is None:
            m = pat["header"].match(line)
            if m:
                test_id, title = m["id"], m["title"]
                continue
        m = pat["skip"].search(line)
        if m:
            reason = m["reason"]
    if test_id is None:
        return None
    resources = sorted({m.lower().rstrip("/") for m in pat["graph_url"].findall(text)})
    lines: dict[str, int] = {}
    for n, line in enumerate(text.splitlines(), 1):
        for m in pat["graph_url"].findall(line):
            lines.setdefault(m.lower().rstrip("/"), n)
    return {"test_id": test_id, "title": title, "log_skip_reason": reason, "graph_resources": resources,
            "graph_resource_lines": dict(sorted(lines.items()))}


def test_logs(bundle: ExportBundle, profile: Profile | None = None, stats: dict | None = None) -> list[dict]:
    """All per-test logs in all runs, sorted by (run, id). ``stats`` receives found/unparsed counts."""
    pat = (profile or default_profile()).log_patterns()
    out, unparsed, found = [], [], 0
    logs_dir = bundle.export_dir / pat["directory"]
    if logs_dir.is_dir():
        for p in sorted(logs_dir.glob(pat["glob"])):
            found += 1
            rec = parse_log(p, profile)
            if rec:
                rec["source_file"] = bundle.rel(p)
                rec["run"] = p.parent.parent.name
                out.append(rec)
            else:
                unparsed.append(bundle.rel(p))
    if stats is not None:
        stats.update({"logs_directory_present": logs_dir.is_dir(), "log_files_found": found,
                      "log_files_parsed": len(out), "log_files_unparsed": unparsed})
    return out


def data_sources(logs: list[dict]) -> dict[str, list[str]]:
    """Test ID -> Microsoft Graph resources the test read (from its log), merged across runs."""
    out: dict[str, set[str]] = {}
    for rec in logs:
        out.setdefault(rec["test_id"], set()).update(rec.get("graph_resources", []))
    return {k: sorted(v) for k, v in sorted(out.items())}


def data_source_evidence(logs: list[dict]) -> dict[str, dict[str, dict]]:
    """L5: test -> resource -> {log, line}: where each Graph read was recorded. The log path starts at the
    logs folder, so no export folder name (which could name the organisation) leaves the run."""
    out: dict[str, dict[str, dict]] = {}
    for rec in logs:
        path = rec["source_file"]
        i = path.find("logs/")
        rel = path[i:] if i >= 0 else path.rsplit("/", 1)[-1]
        for res, line in rec.get("graph_resource_lines", {}).items():
            out.setdefault(rec["test_id"], {}).setdefault(res, {"log": rel, "line": line})
    return {t: dict(sorted(v.items())) for t, v in sorted(out.items())}


def log_only_tests(logs: list[dict], report_ids: set[str]) -> list[dict]:
    seen, out = set(), []
    for rec in logs:
        tid = rec["test_id"]
        if tid in report_ids or tid in seen:
            continue
        seen.add(tid)
        out.append({"original_id": tid, "title": rec["title"],
                    "evidence_state": log_skip_state(rec["log_skip_reason"]),
                    "log_skip_reason": rec["log_skip_reason"], "note": LOG_ONLY_NOTE,
                    "source_file": rec["source_file"]})
    return sorted(out, key=lambda r: r["original_id"])
