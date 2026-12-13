"""Evidence-quality rule engine.

Derives, for every evaluated ZTA test, an ``evidence_basis`` (docs/evidence-quality.md) from:
  * the finding itself (verdict line, raw result text, parsed tables),
  * tenant facts (counts from ``raw_inventory``),
  * an in-memory service-principal ownership index (never emitted),
using the versioned, tenant-independent rules in ``rules/evidence_quality.json``.

Each decision records the rule that fired and the signals that support it, so it can be
explained and audited. Nothing here is specific to one tenant.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass
from pathlib import Path

from .jsonio import read_json

EVALUATED = ("evaluated_pass", "evaluated_fail", "unable_to_determine")
MD_LINK_TEXT = re.compile(r"\[([^\]]*)\]\([^)]*\)")
RULES_PATH = Path(__file__).resolve().parents[2] / "rules" / "evidence_quality.json"


@dataclass(frozen=True)
class Context:
    facts: dict
    sp_owner_index: dict[str, set[str]]


def load_rules(path: Path = RULES_PATH) -> dict:
    return read_json(path)


def fact_value(facts: dict, names: list[str]):
    """First available fact value among ``names`` (None when unknown)."""
    for n in names:
        v = (facts.get(n) or {}).get("value")
        if v is not None:
            return n, v
    return None, None


def population_for(finding: dict, rules: dict) -> tuple[str | None, str]:
    tid = finding["original_id"]
    override = rules["population_overrides"].get(tid)
    if override is not None:
        return override["population"], f"override: {override['reason']}"
    title = finding.get("title") or ""
    for r in rules["population_title_rules"]:
        if re.search(r["pattern"], title):
            return r["population"], f"title matches /{r['pattern']}/"
    return None, "no population rule matched the title"


def _text(finding: dict, field: str, rules: dict | None = None) -> str:
    if field == "verdict":
        return finding["technical_evidence"]["parsed"].get("verdict_text") or ""
    raw = finding["technical_evidence"].get("raw") or ""
    if field == "error_lines":
        # only lines explicitly labelled as an error/message (never table rows or prose); M3
        return "\n".join(m.group(0).strip() for m in re.finditer(rules["error_line_pattern"], raw))
    return raw


def _strip_md(cell: str) -> str:
    return MD_LINK_TEXT.sub(r"\1", cell).strip().strip("*").strip()


def flagged_object_names(finding: dict, pattern: str) -> list[str]:
    names: list[str] = []
    for t in finding["technical_evidence"]["parsed"]["tables"]:
        cols = [i for i, h in enumerate(t["headers"]) if re.search(pattern, _strip_md(h))]
        if not cols:
            continue
        c = cols[0]
        names += [_strip_md(row[c]) for row in t["rows"] if len(row) > c and _strip_md(row[c])]
    return names


def _decision(basis: str, rule_id: str, note: str, signals: list[str], certainty: str | None = None) -> dict:
    d = {"basis": basis, "rule": rule_id, "note": note, "signals": signals}
    if certainty:
        d["certainty"] = certainty
    return d


def assess_finding(finding: dict, rules: dict, ctx: Context) -> dict:
    state = finding["evidence_state"]
    if state not in EVALUATED:
        raise ValueError(f"{finding['original_id']}: not evaluated")
    signals: list[str] = []

    # 1. text rules (placeholder, retrieval errors, access limitations, licence, missing value, absent target, not hybrid)
    for r in rules["text_rules"]:
        if state not in r["applies_to"]:
            continue
        text = _text(finding, r["field"], rules)
        for pat in r["patterns"]:
            m = re.search(pat, text, flags=re.M)
            if not m:
                continue
            sig = m.group(0).strip()[:80]
            sigs = [f"{r['field']} matches /{pat}/: '{sig}'"]
            cf = r.get("corroborating_fact")
            if cf:
                v = (ctx.facts.get(cf["fact"]) or {}).get("value")
                if v is None:
                    sigs.append(f"fact {cf['fact']} unavailable (not corroborated)")
                elif v == cf["expected"]:
                    sigs.append(f"corroborated: {cf['fact']} = {v}")
                else:
                    sigs.append(f"CONTRADICTED: {cf['fact']} = {v} (expected {cf['expected']})")
                    continue  # do not apply a rule the tenant facts contradict
            return _decision(r["basis"], r["id"], r["note"].format(signal=sig), sigs, r.get("certainty"))

    # 2. failed test whose flagged objects are all externally owned service principals
    fr = rules["flagged_objects_rule"]
    if state in fr["applies_to"]:
        names = flagged_object_names(finding, fr["name_column_pattern"])
        if names and ctx.sp_owner_index:
            classes = [ctx.sp_owner_index.get(n.casefold()) for n in names]
            if all(c == {"external"} for c in classes):
                return _decision(fr["basis"], fr["id"], fr["note"].format(n=len(names)),
                                 [f"{len(names)} flagged object(s) resolved in raw ServicePrincipal export; "
                                  "all appOwnerOrganizationId != tenant"])
            signals.append(f"{len(names)} flagged object(s); ownership not uniformly external")

    # 3. passed test over an empty population -> vacuous pass
    pop, why = population_for(finding, rules)
    if state == "evaluated_pass" and pop:
        pdef = rules["populations"][pop]
        fname, count = fact_value(ctx.facts, pdef["facts"])
        if count == 0:
            return _decision("no_objects_in_scope", "EQ-EMPTY-POPULATION",
                             f"Passed with no {pdef['label']} in scope ({fname} = 0); the control is unproven, not configured.",
                             [f"population '{pop}' ({why})", f"fact {fname} = 0"])
        signals.append(f"population '{pop}' = {count} ({fname})" if fname else
                       f"population '{pop}': count unknown, vacuity not assessed")
    elif pop:
        signals.append(f"population '{pop}' ({why})")

    if state == "evaluated_pass" and re.search(rules["absence_wording"], _text(finding, "verdict")) and not pop:
        signals.append("REVIEW: verdict uses absence wording but no population rule applies")

    # 4. default
    return _decision("verified_config", "EQ-DEFAULT",
                     "No evidence-quality limiter detected; result taken as observed configuration.", signals)


def detect_conflicts(findings: list[dict], rules: dict) -> list[dict]:
    """Pairs of evaluated tests on the same topic with opposite pass/fail results."""
    out = []
    ev = [f for f in findings if f["evidence_state"] in ("evaluated_pass", "evaluated_fail")]
    for topic in rules["conflict_topics"]:
        members = [f for f in ev if all(re.search(p, f.get("title") or "") for p in topic["title_patterns"])]
        passed = sorted(f["original_id"] for f in members if f["evidence_state"] == "evaluated_pass")
        failed = sorted(f["original_id"] for f in members if f["evidence_state"] == "evaluated_fail")
        if passed and failed:
            out.append({"topic": topic["id"], "description": topic["description"],
                        "passed_tests": passed, "failed_tests": failed,
                        "explanation": topic["explanation"]})
    return out


def evaluate(findings: list[dict], facts: dict, sp_owner_index: dict[str, set[str]],
             rules: dict | None = None) -> dict:
    rules = rules or load_rules()
    ctx = Context(facts, sp_owner_index)
    per_test = {f["original_id"]: assess_finding(f, rules, ctx)
                for f in findings if f["evidence_state"] in EVALUATED}
    conflicts = detect_conflicts(findings, rules)
    for c in conflicts:
        for tid in c["passed_tests"] + c["failed_tests"]:
            per_test[tid].setdefault("conflicts", []).append(c["topic"])
    review = sorted(t for t, d in per_test.items() if any(s.startswith("REVIEW") for s in d["signals"]))
    return {
        "rules_version": rules["version"],
        "tests": dict(sorted(per_test.items())),
        "conflicts": conflicts,
        "needs_review": review,
        "summary": {
            "by_basis": dict(sorted(collections.Counter(d["basis"] for d in per_test.values()).items())),
            "by_rule": dict(sorted(collections.Counter(d["rule"] for d in per_test.values()).items())),
        },
    }


def annotations(evidence: dict) -> dict:
    """Convert engine output to the {test_id: {basis, note}} shape the catalogue join consumes."""
    return {t: {"basis": d["basis"], "note": d["note"]} for t, d in evidence["tests"].items()}
