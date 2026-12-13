"""Reconciliation: prove no finding is lost, duplicated or altered.

A failing check fails the run.
"""
from __future__ import annotations

import collections

from .jsonio import canonical
from .normalise import EVIDENCE_STATES
from .schema import Profile, default_profile


def _pillar_totals(report: dict, p: Profile) -> dict[str, dict[str, int]]:
    """Recompute the summary section: per pillar, Passed and the profile's counted statuses."""
    counted = set(p.data["report"]["summary_counted_statuses"])
    out: dict[str, dict[str, int]] = collections.defaultdict(lambda: {"Passed": 0, "Total": 0})
    for t in report[p.data["report"]["tests_section"]]:
        status = p.status(p.get(t, "status"))
        if status not in counted:
            continue
        pillars = p.get(t, "pillar")
        for pillar in pillars if isinstance(pillars, list) else [pillars]:
            out[str(pillar)]["Total"] += 1
            out[str(pillar)]["Passed"] += status == "Passed"
    return out


def reconcile(report: dict, findings: list[dict], log_only: list[dict], profile: Profile | None = None) -> dict:
    p = profile or default_profile()
    tests = report[p.data["report"]["tests_section"]]
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    check("finding count equals report test count", len(findings) == len(tests),
          f"{len(findings)} findings / {len(tests)} tests")
    ids = [f["original_id"] for f in findings]
    dupes = sorted(k for k, n in collections.Counter(ids).items() if n > 1)
    check("test IDs unique after normalisation to string", not dupes, f"duplicates={dupes}")
    altered = [f["original_id"] for i, (f, t) in enumerate(zip(findings, tests))
               if canonical(f["raw"]) != canonical(t) or f["source_index"] != i]
    check("every raw record preserved unaltered at its source index", not altered, f"altered={altered}")
    id_types = [f["original_id"] for f, t in zip(findings, tests)
                if f["original_id_type"] != type(p.get(t, "id")).__name__ or f["original_id"] != str(p.get(t, "id"))]
    check("original TestId and its type preserved", not id_types, f"mismatch={id_types}")
    bad_state = sorted(f["original_id"] for f in findings if f["evidence_state"] not in EVIDENCE_STATES)
    check("every finding has a known evidence state", not bad_state, f"{bad_state}")

    summary_section = p.data["report"]["summary_section"]
    summary = report.get(summary_section) or {}
    computed = _pillar_totals(report, p)
    mismatches = []
    pillars = sorted({k[: -len("Total")] for k in summary if k.endswith("Total")} | set(computed))
    for pillar in pillars:
        c = computed.get(pillar, {"Passed": 0, "Total": 0})
        for kind in ("Passed", "Total"):
            want = summary.get(f"{pillar}{kind}")
            if want is not None and want != c[kind]:
                mismatches.append(f"{pillar}{kind}: report={want} computed={c[kind]}")
    if summary:
        check("per-pillar totals match TestResultSummary (Pass+Fail+Error+Investigate)",
              not mismatches, "; ".join(mismatches) or f"{len(pillars)} pillars")
    else:
        # P2: an absent summary is reported in compatibility.json; it cannot be reconciled, so it is not
        # claimed as reconciled - but its absence alone does not make the export invalid.
        check(f"per-pillar totals match {summary_section} (section absent: not reconciled)", True,
              "summary section absent; totals recomputed from the tests only")

    overlap = sorted({l["original_id"] for l in log_only} & set(ids))
    check("log-only tests are disjoint from report tests", not overlap, f"{overlap}")

    states = collections.Counter(f["evidence_state"] for f in findings)
    statuses = collections.Counter(f["assessment_status"] for f in findings)
    skip_codes = collections.Counter(f["skip_reason"] for f in findings if f["skip_reason"])
    accounted = sum(states.values())
    check("every report test accounted for in exactly one evidence state", accounted == len(tests),
          f"{accounted} / {len(tests)}")

    return {
        "checks": [{"check": n, "passed": p, "detail": d} for n, p, d in checks],
        "all_passed": all(p for _, p, _ in checks),
        "counts": {
            "report_tests": len(tests),
            "log_only_tests": len(log_only),
            "total_reconcilable": len(tests) + len(log_only),
            "by_status": dict(sorted(statuses.items())),
            "by_evidence_state": dict(sorted(states.items())),
            "by_skip_code": dict(sorted(skip_codes.items())),
            "id_types": dict(sorted(collections.Counter(f["original_id_type"] for f in findings).items())),
            "evaluated_by_pillar": {p: computed[p]["Total"] for p in sorted(computed)},
        },
    }
