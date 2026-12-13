"""Deterministic, explainable prioritisation (Phase 5).

Weights and scales live in ``config/scoring.json``, which is versioned and PROPOSED until
Gate G2. Nothing is hard-coded here except the structure of the method:

  control priority  = severity x confidence
    severity        = sum(weight_f x factor_f)   for f in zta_risk, baseline_tier, degree_of_deviation
    confidence      = assurance multiplier x applicability multiplier
  issue priority    = max member priority + beta x sum of the other members' priorities, each
                      weighted by decay^(k-2) (diminishing returns: a root cause is not counted twice)

Population: only issues containing a Baseline deviation are ranked. Evidence gaps, N/A,
compliant and out-of-baseline tests are reported in separate, reconcilable buckets.
"""
from __future__ import annotations

import collections
import copy
import itertools
from pathlib import Path

from .jsonio import read_json

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "scoring.json"
DEVIATING = ("deviation", "deviation_weak")


def load_config(path: Path = CONFIG_PATH) -> dict:
    return read_json(path)


# ----------------------------------------------------------------------------- control level
def control_factors(control: dict, findings: dict, cfg: dict) -> dict:
    direct = [e for e in control["evidence"] if e["role"] == "direct"]
    dev = [e for e in direct if e["outcome"] in DEVIATING]
    verified = [e for e in direct if e["outcome"] == "compliant_verified"]
    risks = [findings[e["test_id"]]["original_severity"] for e in dev]
    scale_r = cfg["factor_scales"]["zta_risk"]
    known_risks = [r for r in risks if r in scale_r]
    risk = max((scale_r[r] for r in known_risks), default=None)
    tier = cfg["factor_scales"]["baseline_tier"].get(control["tier"])
    degree = len(dev) / (len(dev) + len(verified)) if dev else 0.0
    return {
        "zta_risk": {"value": risk, "source": "max TestRisk of deviating direct tests",
                     "inputs": {e["test_id"]: findings[e["test_id"]]["original_severity"] for e in dev}},
        "baseline_tier": {"value": tier, "source": "catalogue tier (proposed, G1)", "inputs": control["tier"]},
        "degree_of_deviation": {"value": round(degree, 4),
                                "source": "deviating / (deviating + verified-compliant) direct tests; vacuous, N/A and unable tests excluded",
                                "inputs": {"deviating": len(dev), "verified_compliant": len(verified),
                                           "excluded": len(direct) - len(dev) - len(verified)}},
    }


def control_confidence(control: dict, cfg: dict) -> dict:
    m = cfg["confidence_multipliers"]
    a = m["assurance"].get(control["assurance"], 1.0)
    code = control.get("applicability_reason_code")
    b = m["applicability"].get(code, m["applicability"]["default"])
    return {"assurance": {"value": a, "inputs": control["assurance"]},
            "applicability": {"value": b, "inputs": code}, "value": round(a * b, 4)}


def score_control(control: dict, findings: dict, cfg: dict) -> dict:
    f = control_factors(control, findings, cfg)
    w = cfg["severity_weights"]
    missing = [k for k in w if f[k]["value"] is None]
    severity = sum(w[k] * f[k]["value"] for k in w if f[k]["value"] is not None)
    conf = control_confidence(control, cfg)
    return {"control": control["id"], "factors": f, "weights": w, "missing_factors": missing,
            "severity": round(severity, 4), "confidence": conf,
            "priority": round(severity * conf["value"], 4),
            "contributions": {k: round(w[k] * (f[k]["value"] or 0), 4) for k in w}}


# ----------------------------------------------------------------------------- issue level
def aggregate(priorities: list[float], cfg: dict) -> float:
    agg = cfg["issue_aggregation"]
    p = sorted(priorities, reverse=True)
    if not p:
        return 0.0
    bonus = sum(x * agg["decay"] ** k for k, x in enumerate(p[1:]))
    return round(p[0] + agg["beta"] * bonus, 4)


def build_issues(controls: list[dict], groups: list[dict] | None) -> list[dict]:
    """Issues = correlation groups of deviating controls; ungrouped deviating controls stand alone."""
    deviating = {c["id"] for c in controls if c["control_result"] == "Baseline deviation"}
    issues, used = [], set()
    for g in groups or []:
        members = sorted(set(g["controls"]) & deviating - used)
        if len(members) >= 2:
            issues.append({"issue_id": g["id"], "title": g["title"], "controls": members,
                           "correlation": {k: g[k] for k in ("id", "label", "rationale", "configuration_object",
                                                             "root_cause_status", "members") if k in g}})
            used |= set(members)
    names = {c["id"]: c["name"] for c in controls}
    for cid in sorted(deviating - used):
        issues.append({"issue_id": cid, "title": names[cid], "controls": [cid], "correlation": None})
    return issues


def rank(assessment: dict, findings_list: list[dict], cfg: dict, groups: list[dict] | None = None,
         redundant: dict | None = None) -> dict:
    findings = {f["original_id"]: f for f in findings_list}
    by_id = {c["id"]: c for c in assessment["controls"]}
    scored = {cid: score_control(by_id[cid], findings, cfg)
              for cid, c in by_id.items() if c["control_result"] == "Baseline deviation"}
    issues = build_issues(assessment["controls"], groups)
    for i in issues:
        members = [scored[c] for c in i["controls"]]
        i["priority"] = aggregate([m["priority"] for m in members], cfg)
        i["confirmed"] = any(by_id[c]["assurance"] == "confirmed" for c in i["controls"])
        i["max_tier"] = min((by_id[c]["tier"] for c in i["controls"]),
                            key=["mandatory", "recommended", "advanced"].index)
        i["control_scores"] = members
        i["evidence_status"] = "confirmed" if i["confirmed"] else "unconfirmed"
        # G3 condition 2: every individual finding reference is kept, per member control
        i["control_tests"] = {c: sorted(e["test_id"] for e in by_id[c]["evidence"]
                                        if e["role"] == "direct" and e["outcome"] in DEVIATING)
                              for c in i["controls"]}
        i["test_ids"] = sorted({e["test_id"] for c in i["controls"] for e in by_id[c]["evidence"]
                                if e["role"] == "direct" and e["outcome"] in DEVIATING})
        i["remediation_planning"] = {t: {"user_impact": findings[t]["original_impact"],
                                         "implementation_effort": findings[t]["implementation_cost"]}
                                     for t in i["test_ids"]}
    tier_rank = {"mandatory": 0, "recommended": 1, "advanced": 2}
    issues.sort(key=lambda i: (-i["priority"], tier_rank[i["max_tier"]],
                               -max(m["factors"]["zta_risk"]["value"] or 0 for m in i["control_scores"]),
                               i["issue_id"]))
    n = cfg["top_n"]
    need_confirmed = cfg["top_eligibility"]["requires_confirmed_deviation"]
    redundant = redundant or {}
    for i in issues:
        if i["controls"] and all(c in redundant for c in i["controls"]):
            i["redundant_with"] = sorted({t for c in i["controls"] for t in redundant[c]["explained_by_controls"]})
    eligible = [i for i in issues if (i["confirmed"] or not need_confirmed) and "redundant_with" not in i]
    top = eligible[:n]
    top_ids = {i["issue_id"] for i in top}
    for k, i in enumerate(top, 1):
        i["top_rank"] = k
    cutoff = top[-1]["priority"] if len(top) == n else None
    backup = []
    for pos, i in enumerate(issues, 1):
        i["overall_rank"] = pos
        if i["issue_id"] in top_ids:
            continue
        if "redundant_with" in i:
            why = ("Its deviation is entirely explained by evidence that corroborates "
                   + ", ".join(i["redundant_with"]) + ", which are ranked as their own issues. "
                   "Kept here so nothing is dropped, but not ranked independently, to avoid double counting.")
        elif need_confirmed and not i["confirmed"]:
            why = f"Only low-confidence (weak-evidence) deviations: not eligible for the Top {n} until confirmed."
        elif cutoff is not None and i["priority"] == cutoff:
            tied = [t["top_rank"] for t in top if t["priority"] == cutoff]
            why = (f"Tied with Top {n} item(s) #{', #'.join(map(str, tied))} at priority {cutoff:.3f}; "
                   "placed below by the documented deterministic tie-break (tier, then ZTA risk, then ID). "
                   "Treat as equal priority.")
            i["tied_with_top"] = True
        elif cutoff is not None:
            why = (f"Priority {i['priority']:.3f} is below the Top {n} cut-off ({cutoff:.3f})."
                   + _shortfall(i, top[-1]))
        else:
            why = "Not eligible for the Top list."
        backup.append({**i, "why_not_top": why})
    # G2 condition 7: unconfirmed deviations are never ranked among confirmed failures.
    # Confirmed deviations come first (priority order); unconfirmed follow as a labelled section.
    backup = [i for i in backup if i["confirmed"]] + [i for i in backup if not i["confirmed"]]
    for k, i in enumerate(backup, 1):
        i["backup_rank"] = k
        i["backup_section"] = "confirmed_deviation" if i["confirmed"] else "unconfirmed_weak_evidence"
    return {
        "config_version": cfg["version"], "config_status": cfg["status"],
        "top": top, "backup": backup,
        "top_statement": (f"Top {n}: {len(top)} issues." if len(top) == n else
                          f"Only {len(top)} distinct issues qualify for the Top {n}; the list is not padded."),
        "not_scored_factors": cfg["not_scored_factors"],
    }


def _shortfall(issue: dict, last_top: dict) -> str:
    a = max(issue["control_scores"], key=lambda m: m["priority"])
    b = max(last_top["control_scores"], key=lambda m: m["priority"])
    gaps = {k: round(b["contributions"][k] - a["contributions"][k], 4) for k in a["contributions"]}
    if a["confidence"]["value"] < b["confidence"]["value"]:
        gaps["confidence"] = round(b["confidence"]["value"] - a["confidence"]["value"], 4)
    worst = max(gaps, key=lambda k: (gaps[k], k))
    return f" Largest shortfall vs #{last_top.get('top_rank', 'cut-off')}: {worst} ({gaps[worst]:+.3f})." if gaps[worst] > 0 else ""


# ----------------------------------------------------------------------------- buckets + reconciliation
def buckets(assessment: dict, findings_list: list[dict], log_only: list[dict], coverage: dict,
            ranked: dict) -> dict:
    """Assign every test exactly one disposition; prove it reconciles."""
    ranked_tests: dict[str, str] = {}
    for section in ("top", "backup"):
        for i in ranked[section]:
            for t in i["test_ids"]:
                ranked_tests.setdefault(t, f"{section}:{i['issue_id']}")
    evaluated = {f["original_id"] for f in findings_list
                 if f["evidence_state"] in ("evaluated_pass", "evaluated_fail", "unable_to_determine")}
    outcomes: dict[str, str] = {}
    for c in assessment["controls"]:
        for e in c["evidence"]:
            if e["role"] == "direct" and e.get("outcome"):
                outcomes.setdefault(e["test_id"], e["outcome"])
    disp: dict[str, str] = {}
    all_ids = [f["original_id"] for f in findings_list] + [l["original_id"] for l in log_only]
    unrecognised = {f["original_id"] for f in findings_list if f["evidence_state"] == "unrecognised_status"}
    for t in all_ids:
        home = coverage["tests"].get(t, {}).get("home", "NONE")
        if t in unrecognised:
            # P3: own disposition; never compliant, never folded into an ordinary evidence gap
            disp[t] = "unrecognised_status"
        elif t in ranked_tests:
            disp[t] = ranked_tests[t].split(":")[0] + "_issue"
        elif t in outcomes:
            o = outcomes[t]
            disp[t] = {"compliant_verified": "compliant_verified", "compliant_vacuous": "compliant_unproven",
                       "not_applicable": "not_applicable", "unable": "evidence_gap_unable",
                       "deviation": "UNRANKED_DEVIATION", "deviation_weak": "UNRANKED_DEVIATION"}[o]
        elif home in ("FUT-AI", "uncatalogued"):
            disp[t] = "outside_baseline"
        elif t in evaluated:
            # evaluated by ZTA but unknown to the catalogue (newer ZTA version): never hidden in a gap bucket
            disp[t] = "unmapped_evaluated_new_test"
        elif home == "control":
            disp[t] = "evidence_gap_not_assessed"
        else:
            disp[t] = "evidence_gap_unmapped"
    counts = collections.Counter(disp.values())
    return {"per_test": dict(sorted(disp.items())), "counts": dict(sorted(counts.items())),
            "reconciles": sum(counts.values()) == len(set(all_ids)) == len(all_ids)
                          and "UNRANKED_DEVIATION" not in counts}


# ----------------------------------------------------------------------------- sensitivity
def sensitivity(assessment: dict, findings_list: list[dict], cfg: dict, groups=None, redundant=None) -> dict:
    base = rank(assessment, findings_list, cfg, groups, redundant)
    base_top = [i["issue_id"] for i in base["top"]]
    runs = []
    wp, mp = cfg["sensitivity"]["weight_perturbation"], cfg["sensitivity"]["multiplier_perturbation"]
    variants = []
    for k, sign in itertools.product(sorted(cfg["severity_weights"]), (-1, 1)):
        c = copy.deepcopy(cfg)
        c["severity_weights"][k] *= 1 + sign * wp
        tot = sum(c["severity_weights"].values())
        c["severity_weights"] = {x: v / tot for x, v in c["severity_weights"].items()}
        variants.append((f"weight {k} {'+' if sign > 0 else '-'}{int(wp * 100)}%", c))
    for path, sign in itertools.product((("assurance", "low_confidence"), ("applicability", "licence")), (-1, 1)):
        c = copy.deepcopy(cfg)
        v = c["confidence_multipliers"][path[0]][path[1]]
        c["confidence_multipliers"][path[0]][path[1]] = round(min(1.0, max(0.0, v + sign * mp)), 4)
        variants.append((f"multiplier {path[1]} {'+' if sign > 0 else '-'}{mp}", c))
    for name, c in variants:
        r = rank(assessment, findings_list, c, groups, redundant)
        top = [i["issue_id"] for i in r["top"]]
        inter = len(set(top) & set(base_top))
        union = len(set(top) | set(base_top)) or 1
        runs.append({"variant": name, "top_jaccard": round(inter / union, 4),
                     "entered": sorted(set(top) - set(base_top)), "left": sorted(set(base_top) - set(top)),
                     "rank_changes_in_top": sum(1 for a, b in zip(top, base_top) if a != b)})
    stable = [i for i in base_top if all(i not in r["left"] for r in runs)]
    return {"variants": runs, "min_top_jaccard": min(r["top_jaccard"] for r in runs) if runs else 1.0,
            "always_in_top": stable,
            "boundary_items": sorted({x for r in runs for x in r["entered"] + r["left"]})}


def top_diff(before: dict, after: dict) -> dict:
    """Which controls are represented in the Top N before vs after applying correlation groups."""
    def controls(r):
        return {c for i in r["top"] for c in i["controls"]}
    b, a = controls(before), controls(after)
    return {"controls_added_to_top": sorted(a - b), "controls_removed_from_top": sorted(b - a),
            "changes_composition": a != b,
            "issues_before": [i["issue_id"] for i in before["top"]],
            "issues_after": [i["issue_id"] for i in after["top"]]}
