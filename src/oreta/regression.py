"""P8: reference-dataset regression.

``summary(out_dir)`` reduces a run to a tenant-free, reviewable fingerprint: per-control results and
assurance, ranking composition, correlation groups, dispositions, evidence bases, compatibility codes
and the hash of every analysis output. Expected summaries live in ``tests/reference/expected/`` and
change only through ``scripts/update_reference.py --reason ...`` (logged in tests/reference/CHANGELOG.md).
"""
from __future__ import annotations

import collections
from pathlib import Path

from .jsonio import read_json

REGISTRY = Path(__file__).resolve().parents[2] / "tests" / "reference" / "registry.json"


def summary(out_dir: Path) -> dict:
    o = {p.name: read_json(p) for p in Path(out_dir).glob("*.json")}
    a, prio, corr = o["baseline_assessment.json"], o["prioritisation.json"], o["correlation.json"]
    rs, compat = o["run_summary.json"], o["compatibility.json"]

    def ranking(v):
        return {"top": [[i["issue_id"], round(i["priority"], 4)] for i in v["top"]],
                "backup": [[i["issue_id"], round(i["priority"], 4), i["backup_section"]] for i in v["backup"]],
                "top_statement": v["top_statement"], "buckets": v["buckets"]["counts"]}

    return {
        "tests": rs["counts"]["report_tests"], "log_only": rs["counts"]["log_only_tests"],
        "by_status": rs["counts"]["by_status"], "by_evidence_state": rs["counts"]["by_evidence_state"],
        "schema_profile": compat["profile"], "compatible": compat["compatible"],
        "compatibility_warning_codes": dict(sorted(collections.Counter(w["code"] for w in compat["warnings"]).items())),
        "catalogue_version": rs["catalogue_version"],
        "controls": {c["id"]: [c["control_result"], c["assurance"],
                               f'{c["evidence_completeness"]["evaluated_tests"]}/{c["evidence_completeness"]["applicable_tests"]}']
                     for c in a["controls"]},
        "results_summary": a["results_summary"],
        "evidence_basis": {t: d["basis"] for t, d in o["evidence_quality.json"]["tests"].items()},
        "correlation_groups": sorted([g["id"], g["label"], sorted(g["controls"])] for g in corr["groups"]),
        "redundant_controls": sorted(corr["redundant_controls"]),
        "prioritisation": {k: ranking(v) for k, v in prio["views"].items()},
        "catalogue_drift": {"missing": len(rs["catalogue_drift"]["catalogue_tests_missing_from_export"]),
                            "unknown": rs["catalogue_drift"]["export_tests_unknown_to_catalogue"]},
        "analysis_output_hashes": rs["outputs"],
    }


def diff(expected, actual, path="") -> list[str]:
    if type(expected) is not type(actual):
        return [f"{path}: expected {expected!r} got {actual!r}"]
    if isinstance(expected, dict):
        out = []
        for k in sorted(set(expected) | set(actual)):
            if k not in actual:
                out.append(f"{path}/{k}: missing (expected {expected[k]!r})")
            elif k not in expected:
                out.append(f"{path}/{k}: unexpected {actual[k]!r}")
            else:
                out += diff(expected[k], actual[k], f"{path}/{k}")
        return out
    return [] if expected == actual else [f"{path}: expected {expected!r} got {actual!r}"]
