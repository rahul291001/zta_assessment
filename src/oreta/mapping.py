"""Phase 4 mapping engine: enrich the catalogue join with structured applicability, evidence
gaps, per-domain roll-ups and the D14 Zero Trust posture roll-up.

D14 owns no controls and duplicates none. Until scoring weights are approved
(Gate G2) it is DESCRIPTIVE: counts and unweighted ratios only, each with its definition.
"""
from __future__ import annotations

import collections
import copy

from .logs import log_skip_state

ROLLUP_DOMAIN = "D14"
STATE_TO_GAP = {
    "not_assessed_licence": "licence",
    "not_assessed_service_not_connected": "service_not_connected",
    "not_assessed_not_implemented": "not_implemented_by_zta",
    "not_applicable": "not_applicable",
    "not_assessed_other": "other",
    "unrecognised_status": "unrecognised_status",
}
GAP_PRIORITY = ("licence", "service_not_connected", "not_implemented_by_zta", "unrecognised_status",
                "not_applicable", "other")
RESULT_ORDER = ("Baseline deviation", "Unable to determine", "Insufficient evidence",
                "Not applicable", "Baseline compliant")


def _gap_reasons(control: dict) -> collections.Counter:
    c: collections.Counter = collections.Counter()
    for e in control["evidence"]:
        if e["role"] != "unassessed":
            continue
        state = e["evidence_state"]
        if state == "log_only":
            # count a log-only test under the state its logged skip reason implies
            state = log_skip_state(e.get("log_skip_reason"))
        c[STATE_TO_GAP.get(state, "other")] += 1
    return c


def applicability_code(control: dict, evidence: dict) -> str:
    """Machine-readable reason behind the applicability verdict."""
    appl, result = control["applicability"], control["control_result"]
    direct = [e for e in control["evidence"] if e["role"] == "direct"]
    bases = {evidence["tests"].get(e["test_id"], {}).get("basis") for e in direct}
    if appl == "Applicable":
        return "direct_evidence"
    if appl == "N/A":
        return "licence_limitation" if "licence_limitation" in bases else "not_applicable_environment"
    if control.get("licence_flag") == "licence_dependent":
        return "licence"
    if control["assurance"] == "low_confidence":
        return "weak_evidence"
    if result in ("Unable to determine", "Insufficient evidence") and direct:
        if "retrieval_error" in bases:
            return "retrieval_error"
        if "access_limited" in bases:
            return "access_limited"
        return "no_evidence_captured"
    gaps = _gap_reasons(control)
    if not gaps:
        return "not_assessed"
    # majority reason; ties broken by GAP_PRIORITY (the more binding constraint first)
    top = min(gaps, key=lambda k: (-gaps[k], GAP_PRIORITY.index(k) if k in GAP_PRIORITY else len(GAP_PRIORITY)))
    return top if top in GAP_PRIORITY[:4] else "not_assessed"


DECISIVE = ("compliant_verified", "compliant_vacuous", "deviation", "deviation_weak")


def evidence_completeness(control: dict, mapped: list[str]) -> dict:
    """P4 (owner-approved with conditions): how much of the control's mapped evidence was evaluated.

    ``mapped`` = tests the BASELINE maps to the control as deciding evidence (direct + unassessed in the
    universal catalogue; related tests only inform). Not-applicable tests are excluded from the
    denominator; tests absent from the export or not evaluated stay in it."""
    by_test = {e["test_id"]: e for e in control["evidence"] if e["role"] in ("direct", "unassessed")}
    n_a = sum(1 for t in mapped if t in by_test and (by_test[t].get("outcome") == "not_applicable"
                                                     or by_test[t].get("evidence_state") == "not_applicable"))
    decisive = sum(1 for t in mapped if t in by_test and by_test[t].get("outcome") in DECISIVE)
    unable = sum(1 for t in mapped if t in by_test and by_test[t].get("outcome") == "unable")
    absent = sum(1 for t in mapped if t not in by_test)
    applicable = len(mapped) - n_a
    return {"mapped_tests": len(mapped), "not_applicable": n_a, "applicable_tests": applicable,
            "evaluated_tests": decisive, "unable_tests": unable,
            "not_evaluated_tests": applicable - decisive - unable, "absent_from_export": absent,
            "complete": applicable > 0 and decisive == applicable,
            "label": f"{decisive} of {applicable} applicable tests evaluated"}


def _ratio(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _group_stats(name: str, cs: list[dict]) -> dict:
    res = collections.Counter(c["control_result"] for c in cs)
    tiers_dev = collections.Counter(c["tier"] for c in cs if c["control_result"] == "Baseline deviation")
    assessed = sum(res[r] for r in ("Baseline deviation", "Baseline compliant"))
    verified_compliant = sum(1 for c in cs if c["control_result"] == "Baseline compliant"
                             and c["assurance"] == "verified")   # P4: 'verified' now implies complete evidence
    partial_compliant = sum(1 for c in cs if c["control_result"] == "Baseline compliant"
                            and c["assurance"] == "partial")
    return {
        "name": name, "controls": len(cs),
        "results": {r: res[r] for r in RESULT_ORDER if res[r]},
        "deviations_by_tier": dict(sorted(tiers_dev.items())),
        "assessed_controls": assessed,
        "assessment_coverage": _ratio(assessed, len(cs)),
        "deviation_rate_of_assessed": _ratio(res["Baseline deviation"], assessed),
        "verified_compliant": verified_compliant,
        "compliant_partial_evidence": partial_compliant,
    }


def pillar_rollup(controls: list[dict], pillars: dict, domains: dict) -> dict:
    """Catalogue 0.3.0: the same descriptive counts per Zero Trust Assessment pillar (primary grouping).
    Pillars without controls (not covered / deferred) are listed with 0 controls so they are never hidden."""
    out = {}
    for order, (pid, p) in enumerate(pillars.items(), 1):
        cs = [c for c in controls if c.get("pillar") == pid]
        # 'order' keeps the catalogue's pillar sequence: outputs are written with sorted keys
        out[pid] = {**_group_stats(p["name"], cs), "order": order, "status": p.get("status", "baseline"),
                    "zta_pillar": p.get("zta_pillar"), "note": p.get("note"),
                    "sub_areas": sorted({c["domain"] for c in cs})}
    return out


def domain_rollup(controls: list[dict], domains: dict, pillars: dict | None = None) -> dict:
    per: dict[str, dict] = {}
    for d in sorted(domains):
        if d == ROLLUP_DOMAIN:
            continue
        per[d] = _group_stats(domains[d], [c for c in controls if c["domain"] == d])
    tot = collections.Counter()
    for c in controls:
        tot[c["control_result"]] += 1
    assessed = tot["Baseline deviation"] + tot["Baseline compliant"]
    mandatory = [c for c in controls if c["tier"] == "mandatory"]
    d14 = {
        "name": domains.get(ROLLUP_DOMAIN, "Zero Trust Architecture and Security Posture (roll-up)"),
        "kind": "descriptive roll-up (counts and unweighted ratios; no posture score)",
        "owns_controls": False,
        "controls_total": len(controls),
        "results": {r: tot[r] for r in RESULT_ORDER if tot[r]},
        "assessed_controls": assessed,
        "assessment_coverage": _ratio(assessed, len(controls)),
        "deviation_rate_of_assessed": _ratio(tot["Baseline deviation"], assessed),
        "compliance_breakdown": {
            "fully_compliant": sum(c["control_result"] == "Baseline compliant" and c["assurance"] == "verified"
                                   for c in controls),
            "compliant_partial_evidence": sum(c["control_result"] == "Baseline compliant"
                                              and c["assurance"] == "partial" for c in controls),
            "compliant_no_objects_in_scope": sum(c["control_result"] == "Baseline compliant"
                                                 and c["assurance"] == "no_objects_in_scope" for c in controls),
        },
        "mandatory_controls": len(mandatory),
        "mandatory_deviations": sum(c["control_result"] == "Baseline deviation" for c in mandatory),
        "mandatory_not_assessed": sum(c["control_result"] in ("Insufficient evidence", "Unable to determine")
                                      for c in mandatory),
        "domains_with_no_assessed_control": sorted(d for d, v in per.items() if v["assessed_controls"] == 0),
        "definitions": {
            "assessed_controls": "controls whose result is Baseline deviation or Baseline compliant",
            "assessment_coverage": "assessed_controls / all controls",
            "deviation_rate_of_assessed": "deviations / assessed_controls (unweighted; not a security score)",
        },
    }
    out = {"domains": per, ROLLUP_DOMAIN: d14}
    if pillars:
        out["pillars"] = pillar_rollup(controls, pillars, domains)
        d14["pillars_with_no_assessed_control"] = [p for p, v in out["pillars"].items()
                                                   if v["controls"] and v["assessed_controls"] == 0]
    return out


def enrich(assessment: dict, evidence: dict, catalogue: dict, original: dict | None = None) -> dict:
    """``catalogue`` is the export-resolved catalogue; ``original`` the universal baseline (for P4 the
    full set of mapped tests, including those absent from this export)."""
    out = copy.deepcopy(assessment)
    mapped = {c["id"]: c["direct"] + [t for t in c["unassessed"] if t not in c["direct"]]
              for c in (original or catalogue)["controls"]}
    for c in out["controls"]:
        comp = evidence_completeness(c, mapped.get(c["id"], []))
        c["evidence_completeness"] = comp
        if c["control_result"] == "Baseline compliant" and c["assurance"] == "verified" and not comp["complete"]:
            # P4: not fully compliant while required evidence is incomplete. Deviations are never altered.
            c["assurance"] = "partial"
            c["result_reason"] += (f" Evidence is partial: {comp['label']}; the control cannot be "
                                   "presented as fully compliant.")
        c["applicability_reason_code"] = applicability_code(c, evidence)
        gaps = _gap_reasons(c)
        c["evidence_gaps"] = dict(sorted(gaps.items()))
        c["conflicts"] = sorted({t for e in c["evidence"] if e["role"] in ("direct", "related")
                                 for t in evidence["tests"].get(e["test_id"], {}).get("conflicts", [])})
    out["assurance_summary"] = dict(collections.Counter(c["assurance"] for c in out["controls"]))
    out["applicability_reason_summary"] = dict(sorted(collections.Counter(
        c["applicability_reason_code"] for c in out["controls"]).items()))
    out["rollup"] = domain_rollup(out["controls"], catalogue["domains"], catalogue.get("pillars"))
    out["evidence_rules_version"] = evidence["rules_version"]
    return out
