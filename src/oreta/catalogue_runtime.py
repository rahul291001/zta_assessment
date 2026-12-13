"""Resolve the universal catalogue against ONE uploaded export (any ZTA version / licence level).

The catalogue says which ZTA tests belong to which control. Whether a test was evaluated is a
property of the export, not of the catalogue (the v0.1 field definition of ``unassessed`` is
"tests ... NOT evaluated in the uploaded export"). So, per run:

  * a catalogue test that this export EVALUATED and that belongs to the control as direct or
    unassessed decides the control status (role ``direct``);
  * a test this export did NOT evaluate is reported as an evidence gap (role ``unassessed``);
  * ``related`` tests stay informative only;
  * a catalogue test that is absent from this export is reported as version drift;
  * a test in the export that the catalogue does not know is reported as drift and gets an explicit
    disposition downstream (never dropped).

The catalogue file itself is never modified. On the first tenant this resolution is the identity
(every direct test was evaluated, no unassessed test was), which a test asserts.
"""
from __future__ import annotations

import copy

EVALUATED = ("evaluated_pass", "evaluated_fail", "unable_to_determine")


def resolve(cat: dict, findings: list[dict], log_only: list[dict]) -> tuple[dict, dict]:
    present = {f["original_id"]: f["evidence_state"] for f in findings}
    present.update({l["original_id"]: "log_only" for l in log_only})
    evaluated = {t for t, s in present.items() if s in EVALUATED}
    eff = copy.deepcopy(cat)
    promoted, demoted, missing = [], [], set()
    for c in eff["controls"]:
        belongs = c["direct"] + [t for t in c["unassessed"] if t not in c["direct"]]
        missing |= {t for t in belongs + c["related"] if t not in present}
        direct = [t for t in belongs if t in evaluated]
        unassessed = [t for t in belongs if t in present and t not in evaluated]
        promoted += [(c["id"], t) for t in direct if t not in c["direct"]]
        demoted += [(c["id"], t) for t in c["direct"] if t in present and t not in evaluated]
        c["direct"], c["unassessed"] = direct, unassessed
        c["related"] = [t for t in c["related"] if t in present]
    known = {t for c in cat["controls"] for r in ("direct", "related", "unassessed") for t in c[r]}
    known |= set(cat.get("future_ai_domain") or {}) | set(cat.get("uncatalogued") or {})
    new = sorted(set(present) - known)
    drift = {
        "catalogue_tests_missing_from_export": sorted(missing),
        "export_tests_unknown_to_catalogue": {
            "evaluated": [t for t in new if t in evaluated],
            "not_evaluated": [t for t in new if t not in evaluated],
        },
        "promoted_to_direct": [{"control": c, "test": t} for c, t in sorted(promoted)],
        "demoted_to_unassessed": [{"control": c, "test": t} for c, t in sorted(demoted)],
    }
    drift["has_version_drift"] = bool(missing or new)
    return eff, drift


# Baseline validation checks that describe catalogue-vs-export DRIFT rather than an error in this
# run. They are reported (run_summary.catalogue_drift, dashboard) but do not abort the run.
DRIFT_CHECKS = {
    "every referenced test ID exists in the assessment",
    "no duplicate direct-test sets between controls",
    # after resolution, a control whose tests are all absent from this export is empty: that is drift;
    # the raw catalogue's own quality is enforced by tests/test_catalogue_v02.py
    "no control without any mapped test",
}


def parked_tests(cat: dict) -> set[str]:
    """Tests the catalogue deliberately keeps outside the baseline (future AI domain / uncatalogued)."""
    return set(cat.get("future_ai_domain") or {}) | set(cat.get("uncatalogued") or {})


def fatal_failures(validation: dict, drift: dict, parked: set[str] = frozenset()) -> list[str]:
    # Unmapped evaluated tests are acceptable when the catalogue has never seen them (newer ZTA) or
    # deliberately parks them outside the baseline: both get an explicit disposition downstream
    # ("unmapped_evaluated_new_test" / "outside_baseline"), so nothing is dropped.
    allowed = set(drift["export_tests_unknown_to_catalogue"]["evaluated"]) | set(parked)
    out = []
    for c in validation["checks"]:
        if c["passed"] or c["check"] in DRIFT_CHECKS:
            continue
        if c["check"] == "every evaluated test mapped directly to >=1 control":
            listed = [t.strip(" '[]") for t in c["detail"].split("unmapped=")[-1].strip("[]").split(",")]
            listed = [t for t in listed if t]
            if listed and all(t in allowed for t in listed):
                continue
        out.append(c["check"])
    return out
