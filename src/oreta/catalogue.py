"""Join the baseline catalogue to normalised findings (draft baseline assessment).

Deterministic and explainable. Nothing here scores or ranks (Phase 5).
Per-test outcome -> per-control result -> per-domain roll-up (D14).
"""
from __future__ import annotations
import collections, json, re
from pathlib import Path

from .fsutil import host_allowed

EVALUATED = ("evaluated_pass", "evaluated_fail", "unable_to_determine")


def load_catalogue(path: str | Path = "baseline/catalogue.json") -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def licence_tier(f: dict) -> str:
    labels = " ".join(f.get("minimum_license") or []).upper()
    if "P2" in labels:
        return "P2"
    if "P1" in labels or "AAD_PREMIUM" in labels:
        return "P1"
    return "free_or_other"


def test_outcome(f: dict, ann: dict) -> str:
    """Map (ZTA evidence state, evidence basis) -> per-test outcome."""
    state, basis = f["evidence_state"], ann["basis"]
    if state == "evaluated_pass":
        # A pass whose evidence is an error/placeholder/missing value proves nothing (D-011).
        return {"verified_config": "compliant_verified", "no_objects_in_scope": "compliant_vacuous",
                "not_applicable_environment": "not_applicable", "retrieval_error": "unable",
                "access_limited": "unable", "no_evidence_captured": "unable", "no_value_captured": "unable"}[basis]
    if state == "evaluated_fail":
        return {"verified_config": "deviation", "weak_evidence": "deviation_weak",
                "retrieval_error": "unable", "access_limited": "unable", "no_evidence_captured": "unable",
                "no_value_captured": "unable", "licence_limitation": "not_applicable"}[basis]
    if state == "unable_to_determine":
        return "unable"
    raise ValueError(f"{f['original_id']}: not an evaluated test")


def _guidance(tests: list[dict]) -> list[dict]:
    seen, out = set(), []
    for f in tests:
        for a in f["description"]["remediation_actions"]:
            for l in a["links"]:
                if l["url"] not in seen and host_allowed(l["url"], ("learn.microsoft.com",)):
                    seen.add(l["url"])
                    out.append({"text": l["text"] or a["text"][:90], "url": l["url"], "from_test": f["original_id"]})
    return out[:6]


def _evidence_item(f: dict, ann: dict | None, role: str) -> dict:
    p = f["technical_evidence"]["parsed"]
    return {"test_id": f["original_id"], "title": f["title"], "role": role,
            "assessment_status": f["assessment_status"], "skip_reason": f["skip_reason"],
            "evidence_state": f["evidence_state"], "original_severity": f["original_severity"],
            "minimum_license": f["minimum_license"],
            "outcome": test_outcome(f, ann) if ann else None,
            "evidence_basis": ann["basis"] if ann else None, "evidence_note": ann["note"] if ann else None,
            "observed_summary": (p["verdict_text"] or "")[:300] if f["evidence_state"] in EVALUATED else None,
            "source_file": f["source_file"], "source_index": f["source_index"]}


def assess(cat: dict, findings: list[dict], log_only: list[dict],
           annotations: dict | None = None) -> dict:
    """Join catalogue x findings. ``annotations`` (evidence basis per evaluated test) defaults to
    the catalogue's hand annotations (v0.1 behaviour); the pipeline passes the rule engine's."""
    F = {f["original_id"]: f for f in findings}
    LO = {l["original_id"]: l for l in log_only}
    ann = cat["test_annotations"] if annotations is None else annotations
    problems = []

    controls_out = []
    for c in cat["controls"]:
        direct = [F[t] for t in c["direct"] if t in F]
        outcomes = []
        for f in direct:
            if f["evidence_state"] not in EVALUATED:
                problems.append(f"{c['id']}: direct test {f['original_id']} is not evaluated")
                continue
            if f["original_id"] not in ann:
                problems.append(f"{c['id']}: evaluated test {f['original_id']} has no evidence annotation")
                continue
            outcomes.append((f, test_outcome(f, ann[f["original_id"]])))
        kinds = [o for _, o in outcomes]
        un_states = collections.Counter()
        for t in c["unassessed"]:
            if t in F:
                un_states[F[t]["evidence_state"]] += 1
            elif t in LO:
                un_states["log_only:" + LO[t]["evidence_state"]] += 1

        deviating = [f for f, o in outcomes if o == "deviation"]
        weak = [f for f, o in outcomes if o == "deviation_weak"]
        # ---------------- control result ----------------
        if not outcomes:
            result, assurance = "Insufficient evidence", "none"
            reason = "No ZTA test for this control was evaluated: " + ", ".join(
                f"{n} {k.replace('not_assessed_', '').replace('_', ' ')}" for k, n in un_states.items()) + "."
        elif deviating or weak:
            result = "Baseline deviation"
            assurance = "confirmed" if deviating else "low_confidence"
            nb = len(deviating) + len(weak)
            reason = f"{nb} of {len(outcomes)} direct test(s) deviate from the expected state."
            if kinds.count("unable"):
                reason += f" {kinds.count('unable')} direct test(s) could not be determined."
        elif "unable" in kinds:
            if all(k in ("unable", "not_applicable") for k in kinds):
                result, assurance = "Unable to determine", "none"
                reason = "ZTA could not read the configuration (API error / insufficient permissions / no evidence)."
            else:
                result, assurance = "Insufficient evidence", "partial"
                reason = "Some direct tests are compliant but at least one could not be determined."
        elif all(k == "not_applicable" for k in kinds):
            result, assurance = "Not applicable", "n/a"
            reason = "All direct tests are not applicable to this environment or licence."
        elif "compliant_verified" in kinds:
            result, assurance = "Baseline compliant", "verified"
            reason = "Direct tests passed on verified configuration."
            if "compliant_vacuous" in kinds:
                reason += " Some passes are vacuous (no objects in scope)."
        else:
            result, assurance = "Baseline compliant", "no_objects_in_scope"
            reason = "Direct tests passed only because no in-scope objects exist; control is unproven, not configured."

        # ---------------- applicability ----------------
        lic_note = None
        if result == "Not applicable":
            applic, a_reason = "N/A", reason
        elif result in ("Insufficient evidence", "Unable to determine") and not outcomes:
            applic, a_reason = "Unknown", "Control not assessed in this export; applicability depends on licensing/service connection."
        elif result in ("Unable to determine", "Insufficient evidence"):
            applic, a_reason = "Unknown", "Configuration could not be read; applicability not established."
        elif result == "Baseline deviation" and deviating and all(licence_tier(f) in ("P1", "P2") for f in deviating):
            applic = "Unknown"
            a_reason = ("All deviating tests are labelled by ZTA as requiring Entra ID " +
                        "/".join(sorted({licence_tier(f) for f in deviating})) +
                        "; ZTA skipped other P1/P2 tests as not licensed, so the feature may be unavailable. "
                        "Licence status cannot be confirmed from this export.")
            lic_note = "licence_dependent"
        elif result == "Baseline deviation" and assurance == "low_confidence":
            applic = "Unknown"
            a_reason = "The deviation rests on weak evidence (see test notes); applicability not established."
        else:
            applic, a_reason = "Applicable", "Direct evidence from an evaluated test; no applicability limiter observed."
        if c.get("applicability_rule"):
            a_reason += f" Rule: {c['applicability_rule']}"

        mapped = ([_evidence_item(F[t], ann.get(t), "direct") for t in c["direct"] if t in F] +
                  [_evidence_item(F[t], ann.get(t), "related") for t in c["related"] if t in F] +
                  [_evidence_item(F[t], None, "unassessed") for t in c["unassessed"] if t in F])
        for t in c["unassessed"]:
            if t in LO:
                mapped.append({"test_id": t, "title": LO[t]["title"], "role": "unassessed",
                               "evidence_state": "log_only", "note": LO[t]["note"],
                               "log_skip_reason": LO[t]["log_skip_reason"], "source_file": LO[t]["source_file"]})
        all_tests = [F[t] for t in c["direct"] + c["related"] + c["unassessed"] if t in F]
        direct_status = collections.Counter(F[t]["assessment_status"] for t in c["direct"] if t in F)
        controls_out.append({
            **{k: c[k] for k in ("id", "domain", "name", "objective", "expected_state", "tier",
                                 "technologies", "rationale", "applicability_rule", "related_controls")},
            **({"pillar": c["pillar"]} if "pillar" in c else {}),     # catalogue 0.3.0+: ZTA pillar
            "assessment_mapping": {"direct": c["direct"], "related": c["related"], "unassessed": c["unassessed"]},
            "test_status": dict(direct_status) if direct_status else "Not assessed",
            "control_result": result, "assurance": assurance, "result_reason": reason,
            "applicability": applic, "applicability_reason": a_reason, "licence_flag": lic_note,
            "evidence": mapped,
            "microsoft_guidance": _guidance(all_tests),
        })

    # ---------------- validation ----------------
    ids = [c["id"] for c in cat["controls"]]
    evaluated_ids = {f["original_id"] for f in findings if f["evidence_state"] in EVALUATED}
    direct_map = collections.defaultdict(list)
    any_map = collections.defaultdict(list)
    for c in cat["controls"]:
        for t in c["direct"]:
            direct_map[t].append(c["id"]); any_map[t].append(c["id"])
        for t in c["related"] + c["unassessed"]:
            any_map[t].append(c["id"])
    unknown = sorted({t for c in cat["controls"] for t in c["direct"] + c["related"] + c["unassessed"]
                      if t not in F and t not in LO})
    eval_as_unassessed = sorted({t for c in cat["controls"] for t in c["unassessed"] if t in evaluated_ids})
    sigs = collections.Counter(tuple(sorted(c["direct"])) for c in cat["controls"] if c["direct"])
    checks = [
        ("unique control IDs", len(ids) == len(set(ids)), f"{len(ids)} controls"),
        ("every evaluated test mapped directly to >=1 control", not (evaluated_ids - set(direct_map)),
         f"unmapped={sorted(evaluated_ids - set(direct_map))}"),
        ("every referenced test ID exists in the assessment", not unknown, f"unknown={unknown}"),
        ("every evaluated test has an evidence annotation", not (evaluated_ids - set(ann)),
         f"missing={sorted(evaluated_ids - set(ann))}"),
        ("no evaluated test listed as 'unassessed'", not eval_as_unassessed, f"{eval_as_unassessed}"),
        ("no duplicate direct-test sets between controls", all(v == 1 for v in sigs.values()), ""),
        ("no control without any mapped test", all(c["direct"] or c["related"] or c["unassessed"]
                                                   for c in cat["controls"]), ""),
        ("no problems building results", not problems, "; ".join(problems)),
    ]
    multi = {t: cs for t, cs in any_map.items() if len(set(cs)) > 1}
    mapped_any = set(any_map)
    nonevaluated = [f for f in findings if f["evidence_state"] not in EVALUATED]
    unlinked = [f for f in nonevaluated if f["original_id"] not in mapped_any]
    ai_flag = [f["original_id"] for f in unlinked if "AI" in f["source_pillar"]]

    # ---------------- domain roll-up (D14 inputs) ----------------
    dom = {}
    for c in controls_out:
        d = dom.setdefault(c["domain"], collections.Counter())
        d["controls"] += 1
        d[c["control_result"]] += 1
    lic_counts = collections.Counter(f["skip_reason"] for f in findings if (f["skip_reason"] or "").startswith("NotLicensed"))

    return {
        "catalogue_version": cat["catalogue_version"], "status": cat["status"],
        "tenant_licence_inference": {
            "basis": "Counts of tests ZTA itself skipped as not licensed; not confirmed from subscribedSkus (not in export).",
            "skipped_not_licensed": dict(lic_counts)},
        "controls": controls_out,
        "domain_rollup_inputs": {k: dict(v) for k, v in sorted(dom.items())},
        "results_summary": dict(collections.Counter(c["control_result"] for c in controls_out)),
        "applicability_summary": dict(collections.Counter(c["applicability"] for c in controls_out)),
        "assurance_summary": dict(collections.Counter(c["assurance"] for c in controls_out)),
        "validation": {"checks": [{"check": n, "passed": bool(p), "detail": d} for n, p, d in checks],
                       "all_passed": all(p for _, p, _ in checks)},
        "mapping_stats": {
            "evaluated_tests": len(evaluated_ids),
            "tests_in_multiple_controls": {t: sorted(set(cs)) for t, cs in sorted(multi.items())},
            "non_evaluated_tests_linked_to_controls": len(nonevaluated) - len(unlinked),
            "non_evaluated_tests_not_linked": len(unlinked),
            "unlinked_ai_tagged_tests_flagged_future_domain": len(ai_flag)},
    }
