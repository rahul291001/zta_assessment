#!/usr/bin/env python3
"""Phase 3: join baseline catalogue to normalised findings -> draft baseline assessment."""
import json, sys
from pathlib import Path
from oreta.catalogue import load_catalogue, assess

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
cat = load_catalogue("baseline/catalogue.json")
findings = json.loads((out / "findings_normalised.json").read_text())
log_only = json.loads((out / "log_only_tests.json").read_text())
res = assess(cat, findings, log_only)
(out / "baseline_assessment_draft.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
v = res["validation"]
print("controls:", len(res["controls"]), "| validation passed:", v["all_passed"])
for c in v["checks"]:
    print("  ", "PASS" if c["passed"] else "FAIL", c["check"], "|", c["detail"][:140])
print("results:", res["results_summary"]); print("applicability:", res["applicability_summary"])
print("assurance:", res["assurance_summary"]); print("stats:", json.dumps({k: v for k, v in res["mapping_stats"].items() if k != "tests_in_multiple_controls"}))
print("multi-mapped tests:", res["mapping_stats"]["tests_in_multiple_controls"])
