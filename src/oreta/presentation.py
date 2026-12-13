"""Shareable presentation dataset (``out/report/dashboard.json``).

The single source for the dashboard, API and exports. Everything is computed from pipeline
outputs (no hard-coded numbers) and the whole document passes through the redactor.
"""
from __future__ import annotations

import collections

from .recommendations import plain
from .redact import Redactor
from .redact import disclosure as redaction_disclosure

APPROVALS = {
    "G1": "Catalogue v0.1: formal approval rejected; superseded by v0.2",
    "G1/G4": "Catalogue v0.2: approved with conditions (2026-11-28); v0.3 Zero Trust pillar grouping approved (2026-12-02)",
    "G2": "Scoring methodology and weights: approved with conditions (2026-11-28)",
    "G3": "Correlation rules: approved with conditions (2026-11-28)",
    "G7": "MVP complete within its defined scope (owner, 2026-11-28); production readiness not established",
    "R1": "Security remediation: complete and independently retested (2026-11-28)",
    "M3": "Access-limited evidence category: approved and implemented (evidence rules 0.2.0, 2026-11-28)",
}


def _test_rows(findings, log_only, evidence, coverage, buckets, controls_by_test, red):
    rows = []
    disp = buckets["per_test"]
    for f in findings:
        t = f["original_id"]
        q = evidence["tests"].get(t, {})
        rows.append({
            "test_id": t, "title": f["title"], "pillar": f["source_pillar"], "category": f["category"],
            "zta_status": f["assessment_status"], "skip_reason": f["skip_reason"],
            "evidence_state": f["evidence_state"], "zta_risk": f["original_severity"],
            "user_impact": f["original_impact"], "effort": f["implementation_cost"],
            "minimum_license": f["minimum_license"],
            "result": red.evidence(f["technical_evidence"]["parsed"]["verdict_text"])
            if f["evidence_state"] in ("evaluated_pass", "evaluated_fail", "unable_to_determine") else None,
            "evidence_basis": q.get("basis"), "evidence_rule": q.get("rule"), "evidence_note": q.get("note"),
            "conflicts": q.get("conflicts", []),
            "controls": controls_by_test.get(t, []),
            "home": coverage["tests"].get(t, {}).get("home"),
            "future_ai_domain": coverage["tests"].get(t, {}).get("future_ai_domain", False),
            "disposition": disp.get(t),
            "source": {"file": f["source_file"], "index": f["source_index"]},
            # Microsoft's own explanation of the check (description text before "Remediation action"), as plain
            # text; used by the report's "Why it matters". Redacted like every shareable field.
            "zta_description": red.text(plain((f.get("description") or {}).get("rationale") or "")) or None,
        })
    for l in log_only:
        t = l["original_id"]
        rows.append({"test_id": t, "title": l["title"], "zta_status": "LogOnly", "evidence_state": "log_only",
                     "skip_reason": l["log_skip_reason"], "controls": controls_by_test.get(t, []),
                     "home": coverage["tests"].get(t, {}).get("home"), "disposition": disp.get(t),
                     "result": None, "evidence_note": l["note"], "source": {"file": l["source_file"]}})
    return sorted(rows, key=lambda r: r["test_id"])


def _with_log_evidence(group: dict, source_evidence: dict) -> dict:
    """L5: for configuration-object groups, the exact log file and line behind each member test."""
    if group.get("kind") != "shared_configuration":
        return group
    from .correlation import config_object, load_rules
    rules = load_rules()
    refs = {}
    for t in group["tests"]:
        for res, ev in source_evidence.get(t, {}).items():
            if config_object(res, rules) == group.get("configuration_object"):
                refs.setdefault(t, []).append({"resource": res, **ev})
    return {**group, "log_evidence": refs}


def _compat_view(c: dict | None) -> dict | None:
    """Shareable view of compatibility.json: no file paths (folder names may name the organisation)."""
    if c is None:
        return None
    logs = c.get("logs") or {}
    return {
        "profile": c["profile"], "profile_selection": c["profile_selection"],
        "validated_zta_versions": c["validated_zta_versions"], "compatible": c["compatible"],
        "warnings": [{k: v for k, v in w.items() if k != "files"} for w in c["warnings"]],
        "missing_optional_sections": c["missing_optional_sections"],
        "unknown_report_sections": c["unknown_report_sections"],
        "logs": {k: (len(v) if isinstance(v, list) else v) for k, v in logs.items()},
        "rule_versions": c.get("rule_versions", []),
    }


def _issue_view(issue: dict, recs: dict, group_recs: dict) -> dict:
    return {
        "issue_id": issue["issue_id"], "title": issue["title"], "priority": issue["priority"],
        "evidence_status": issue["evidence_status"], "backup_section": issue.get("backup_section"),
        "control_tests": issue["control_tests"],
        "top_rank": issue.get("top_rank"), "backup_rank": issue.get("backup_rank"),
        "overall_rank": issue.get("overall_rank"), "why_not_top": issue.get("why_not_top"),
        "tied_with_top": issue.get("tied_with_top", False), "redundant_with": issue.get("redundant_with"),
        "confirmed": issue["confirmed"], "max_tier": issue["max_tier"], "controls": issue["controls"],
        "test_ids": issue["test_ids"], "correlation": issue.get("correlation"),
        "control_scores": issue["control_scores"], "remediation_planning": issue["remediation_planning"],
        "recommendations": [recs[c] for c in issue["controls"] if c in recs],
        "group_recommendation": group_recs.get(issue["issue_id"]),
    }


def build(*, run_summary: dict, report_meta: dict, assessment: dict, findings: list, log_only: list,
          evidence: dict, coverage: dict, correlation: dict, recommendations: dict, prioritisation: dict,
          reconciliation: dict, inventory: dict, red: Redactor, compatibility: dict | None = None,
          source_evidence: dict | None = None) -> dict:
    controls_by_test: dict[str, list[dict]] = collections.defaultdict(list)
    for c in assessment["controls"]:
        for role in ("direct", "related", "unassessed"):
            for t in c["assessment_mapping"][role]:
                controls_by_test[t].append({"control": c["id"], "role": role})
    recs, grecs = recommendations["controls"], recommendations["groups"]
    views = {k: {"label": v["label"], "top_statement": v["top_statement"],
                 "top": [_issue_view(i, recs, grecs) for i in v["top"]],
                 "backup": [_issue_view(i, recs, grecs) for i in v["backup"]],
                 "sensitivity": v["sensitivity"], "buckets": v["buckets"]["counts"]}
             for k, v in prioritisation["views"].items()}
    views["correlated"]["composition_change"] = prioritisation["top_composition_change"]
    primary = prioritisation["primary_view"]
    controls = []
    for c in assessment["controls"]:
        controls.append({k: c[k] for k in (
            "id", "domain", "name", "objective", "expected_state", "tier", "technologies", "rationale",
            "control_result", "assurance", "result_reason", "applicability", "applicability_reason",
            "applicability_reason_code", "licence_flag", "evidence_gaps", "conflicts", "test_status",
            "microsoft_guidance", "related_controls", "evidence_completeness")} | {
            "pillar": c.get("pillar"),
            "evidence": [{**{k: e.get(k) for k in ("test_id", "title", "role", "assessment_status", "evidence_state",
                                                    "outcome", "evidence_basis", "evidence_note",
                                                    "original_severity", "minimum_license")},
                          "observed_summary": red.evidence(e.get("observed_summary"))} for e in c["evidence"]],
            "recommendation": recs.get(c["id"]),
            "gap_next_steps": recommendations["evidence_gaps"].get(c["id"]),
        })
    tests = _test_rows(findings, log_only, evidence, coverage, prioritisation["views"][primary]["buckets"],
                       controls_by_test, red)
    eq_rows = [t for t in tests if t.get("evidence_basis")]
    doc = {
        "meta": {
            "zta_version": report_meta.get("CurrentVersion"), "zta_executed_at": report_meta.get("ExecutedAt"),
            "pipeline_version": run_summary["pipeline_version"],
            "catalogue_version": run_summary["catalogue_version"],
            "baseline_name": run_summary.get("baseline_name") or "Oreta baseline",
            "evidence_rules_version": run_summary["evidence_rules_version"],
            "scoring_config": {"version": prioritisation["config_version"], "status": prioritisation["config_status"],
                               "not_scored_factors": prioritisation["not_scored_factors"]},
            "correlation_rules": {"version": correlation["rules_version"], "status": correlation["rules_status"]},
            "approvals": APPROVALS,
            "primary_view": primary,
            "redaction": redaction_disclosure(red.coverage),
            "data_class": run_summary.get("data_class", "unclassified"),
            "redaction_coverage": red.coverage,
        },
        "overview": {
            "tests_total": reconciliation["counts"]["report_tests"],
            "log_only_tests": reconciliation["counts"]["log_only_tests"],
            "by_status": reconciliation["counts"]["by_status"],
            "by_evidence_state": reconciliation["counts"]["by_evidence_state"],
            "evaluated_by_pillar": reconciliation["counts"]["evaluated_by_pillar"],
            "reconciliation_passed": run_summary["reconciliation_passed"],
            "baseline_validation_passed": run_summary["baseline_validation_passed"],
            "control_results": assessment["results_summary"],
            "applicability": assessment["applicability_summary"],
            "applicability_reasons": assessment["applicability_reason_summary"],
            "assurance": assessment["assurance_summary"],
            "rollup": assessment["rollup"],
            "licence_inference": assessment["tenant_licence_inference"],
            "tenant_scale": {k: v["value"] for k, v in inventory["tenant_facts"].items()},
            "coverage": {"complete": coverage["complete"], "by_home": coverage["by_home"]},
            "catalogue_drift": run_summary["catalogue_drift"],
        },
        "domains": assessment["rollup"]["domains"],
        "pillars": assessment["rollup"].get("pillars"),          # catalogue 0.3.0: primary grouping
        "controls": controls,
        "prioritisation": views,
        "correlation": {"groups": [_with_log_evidence(g, source_evidence or {}) for g in correlation["groups"]],
                        "corroborations": correlation["corroborations"],
                        "redundant_controls": correlation["redundant_controls"]},
        "evidence_quality": {
            "rules_version": evidence["rules_version"], "summary": evidence["summary"],
            "conflicts": evidence["conflicts"], "needs_review": evidence["needs_review"],
            "tests": eq_rows,
            "evidence_gaps": list(recommendations["evidence_gaps"].values()),
        },
        "tests": tests,
        "compatibility": _compat_view(compatibility),
        "output_hash": run_summary["output_hash"],
    }
    return red.obj(doc)
