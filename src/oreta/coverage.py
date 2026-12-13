"""Catalogue coverage: where does every ZTA test (report + log-only) land?

Every test must have a home: one or more controls (direct / related / unassessed), the
future AI domain, or an explicit uncatalogued reason. A test that has no home is a silent drop.
"""
from __future__ import annotations

import collections

ROLES = ("direct", "related", "unassessed")


def is_ai_tagged(f: dict) -> bool:
    return "AI" in (f.get("source_pillar") or []) or "AI" in (f.get("tags") or [])


def coverage(cat: dict, findings: list[dict], log_only: list[dict]) -> dict:
    tests = {f["original_id"]: f for f in findings}
    for lo in log_only:
        tests.setdefault(lo["original_id"], {**lo, "source_pillar": [], "tags": []})
    homes: dict[str, list[dict]] = collections.defaultdict(list)
    for c in cat["controls"]:
        for role in ROLES:
            for t in c.get(role, []):
                homes[t].append({"control": c["id"], "domain": c["domain"], "role": role})
    fut = cat.get("future_ai_domain") or {}
    unc = cat.get("uncatalogued") or {}

    per_test, problems = {}, []
    for tid in sorted(tests):
        f = tests[tid]
        entry = {"controls": homes.get(tid, []), "future_ai_domain": is_ai_tagged(f)}
        if tid in fut:
            entry["parked"] = {"bucket": "FUT-AI", **fut[tid]}
        if tid in unc:
            entry["parked"] = {"bucket": "uncatalogued", **unc[tid]}
        if tid in fut and tid in unc:
            problems.append(f"{tid}: in both future_ai_domain and uncatalogued")
        if entry["controls"] and "parked" in entry:
            problems.append(f"{tid}: mapped to a control and also parked")
        entry["home"] = ("control" if entry["controls"] else
                         entry["parked"]["bucket"] if "parked" in entry else "NONE")
        per_test[tid] = entry
    # catalogue tests absent from this export are version drift, not an inconsistency
    not_in_export = sorted((set(homes) | set(fut) | set(unc)) - set(tests))
    no_home = sorted(t for t, e in per_test.items() if e["home"] == "NONE")
    empty_controls = sorted(c["id"] for c in cat["controls"] if not any(c.get(r) for r in ROLES))
    if empty_controls:
        problems.append(f"controls with no test: {empty_controls}")
    homes_count = collections.Counter(e["home"] for e in per_test.values())
    return {
        "catalogue_version": cat.get("catalogue_version"),
        "total_tests": len(per_test),
        "complete": not no_home,
        "consistent": not problems,
        "problems": problems,
        "no_home": no_home,
        "catalogue_tests_not_in_export": not_in_export,
        "by_home": dict(sorted(homes_count.items())),
        "ai_tagged": sorted(t for t, e in per_test.items() if e["future_ai_domain"]),
        "tests": per_test,
    }
