"""Rule-based correlation of findings (Phase 6). Every group states WHY its members belong
together and how strong that link is:

  shared_configuration      deviating tests in different controls read the same Graph
                            configuration object (evidence: ZTA per-test logs). Label:
                            ``evidenced_shared_configuration``. Only these may be scored as one
                            issue, and only after Gate G3 when they change Top 10 composition.
  thematic_hypothesis       analyst-defined topic groups; label ``potential_common_weakness``.
                            Context only - never merged for scoring.
  corroboration             one test's evidence independently reports another control's
                            weakness. Attached as supporting evidence; never merged for scoring.

Never groups by domain alone. Rules live in ``rules/correlation.json``.
"""
from __future__ import annotations

import re
from pathlib import Path

from .evidence import flagged_object_names
from .jsonio import read_json

RULES_PATH = Path(__file__).resolve().parents[2] / "rules" / "correlation.json"


def load_rules(path: Path = RULES_PATH) -> dict:
    return read_json(path)


def config_object(resource: str, rules: dict) -> str | None:
    for r in rules["shared_configuration"]["object_rules"]:
        m = re.match(r["pattern"], resource)
        if m:
            key = r["key"]
            for i, g in enumerate(m.groups(), 1):
                key = key.replace("{%d}" % i, g)
            return key
    return None


def _direct_outcomes(assessment: dict) -> dict[str, list[tuple[str, str]]]:
    """test -> [(control, outcome)] for direct mappings."""
    out: dict[str, list[tuple[str, str]]] = {}
    for c in assessment["controls"]:
        for e in c["evidence"]:
            if e["role"] == "direct" and e.get("outcome"):
                out.setdefault(e["test_id"], []).append((c["id"], e["outcome"]))
    return out


def shared_configuration_groups(assessment: dict, data_sources: dict, rules: dict) -> list[dict]:
    sc = rules["shared_configuration"]
    outcomes = _direct_outcomes(assessment)
    by_object: dict[str, dict[str, set[str]]] = {}
    for tid, pairs in outcomes.items():
        for cid, outcome in pairs:
            if outcome not in sc["outcomes"]:
                continue
            for res in data_sources.get(tid, []):
                obj = config_object(res, rules)
                if obj:
                    by_object.setdefault(obj, {}).setdefault(cid, set()).add(tid)
    groups = []
    for obj, members in sorted(by_object.items()):
        if len(members) < sc["min_controls"]:
            continue
        tests = sorted({t for ts in members.values() for t in ts})
        label = sc["object_labels"].get(obj, obj)
        groups.append({
            "id": "SC-" + re.sub(r"[^A-Za-z0-9]+", "-", obj).strip("-").upper(),
            "kind": "shared_configuration", "label": "evidenced_shared_configuration",
            "root_cause_status": "potential",
            "title": f"Deviations concentrated in one configuration object: {label}",
            "configuration_object": obj, "controls": sorted(members), "tests": tests,
            "members": {c: sorted(ts) for c, ts in sorted(members.items())},
            "rationale": (f"{len(tests)} deviating ZTA tests across {len(members)} controls read the same Microsoft Graph "
                          f"configuration object ('{obj}', per the ZTA test logs). They are remediated on one "
                          "administrative surface. That the settings were never hardened is a plausible but unproven root cause."),
            "evidence": {t: [r for r in data_sources.get(t, []) if config_object(r, rules) == obj] for t in tests},
        })
    return groups


def thematic_groups(assessment: dict, rules: dict) -> list[dict]:
    outcomes = _direct_outcomes(assessment)
    groups = []
    for h in rules["thematic_hypotheses"]:
        dev = {t: [c for c, o in outcomes.get(t, []) if o in ("deviation", "deviation_weak")] for t in h["tests"]}
        dev = {t: cs for t, cs in dev.items() if cs}
        if len(dev) < h["min_deviating"]:
            continue
        groups.append({
            "id": h["id"], "kind": "thematic_hypothesis", "label": "potential_common_weakness",
            "root_cause_status": "potential", "title": h["title"],
            "controls": sorted({c for cs in dev.values() for c in cs}), "tests": sorted(dev),
            "not_deviating": sorted(set(h["tests"]) - set(dev)),
            "rationale": h["rationale"],
        })
    return groups


def corroborations(findings: dict, rules: dict) -> list[dict]:
    out = []
    for r in rules["corroboration"]:
        f = findings.get(r["source_test"])
        if not f or f["evidence_state"] != "evaluated_fail":
            continue
        rows = flagged_object_names(f, r["column_pattern"])
        mapped = {row for rr in r["row_rules"] for row in rows if re.search(rr["pattern"], row)}
        all_mapped = bool(rows) and mapped == set(rows)
        for rr in r["row_rules"]:
            hits = [row for row in rows if re.search(rr["pattern"], row)]
            if hits:
                out.append({"id": r["id"], "source_test": r["source_test"], "control": rr["control"],
                            "evidence_rows": hits, "source_rows_total": len(rows),
                            "source_fully_mapped": all_mapped, "explanation": r["explanation"]})
    return out


def redundant_controls(assessment: dict, corrs: list[dict]) -> dict[str, dict]:
    """Controls whose ENTIRE deviation is corroboration of other deviating controls.

    Ranking them as independent issues would double-count those root causes."""
    deviating = {c["id"] for c in assessment["controls"] if c["control_result"] == "Baseline deviation"}
    fully = {}
    for x in corrs:
        if x["source_fully_mapped"] and x["control"] in deviating:
            fully.setdefault(x["source_test"], set()).add(x["control"])
    out = {}
    for c in assessment["controls"]:
        if c["id"] not in deviating:
            continue
        dev_tests = {e["test_id"] for e in c["evidence"]
                     if e["role"] == "direct" and e.get("outcome") in ("deviation", "deviation_weak")}
        targets = set().union(*(fully.get(t, set()) for t in dev_tests)) - {c["id"]} if dev_tests else set()
        if dev_tests and all(t in fully for t in dev_tests) and targets:
            out[c["id"]] = {"explained_by_controls": sorted(targets), "source_tests": sorted(dev_tests)}
    return out


def correlate(assessment: dict, findings_list: list[dict], data_sources: dict, rules: dict | None = None) -> dict:
    rules = rules or load_rules()
    findings = {f["original_id"]: f for f in findings_list}
    shared = shared_configuration_groups(assessment, data_sources, rules)
    # A control may sit in only one SCORED group: larger evidenced groups claim controls first.
    scoring, used = [], set()
    for g in sorted(shared, key=lambda g: (-len(g["controls"]), g["id"])):
        free = [c for c in g["controls"] if c not in used]
        if len(free) >= rules["shared_configuration"]["min_controls"]:
            scoring.append({**g, "controls": free})
            used |= set(free)
    corrs = corroborations(findings, rules)
    return {
        "rules_version": rules["version"], "rules_status": rules["status"],
        "groups": shared + thematic_groups(assessment, rules),
        "scoring_groups": scoring,
        "corroborations": corrs,
        "redundant_controls": redundant_controls(assessment, corrs),
    }
