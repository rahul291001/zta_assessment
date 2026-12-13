# Architecture

```
ZTA export (folder | zip)
   |  discovery.py     locate report by content; manifest (sha256 per file); junk skipped
   v
report JSON + logs + raw entity exports
   |  normalise.py     one finding per test, raw record kept verbatim (+ parsed verdict/tables/links/remediation)
   |  logs.py          log-only tests (in logs, not in report); log Status is never used
   |  raw_inventory.py tenant facts as counts (no identifiers), each with its source
   |  reconcile.py     no test lost/duplicated/altered; per-pillar totals == TestResultSummary
   v
findings_normalised.json, log_only_tests.json, raw_inventory.json, reconciliation.json, manifest.json
   |  catalogue.py     baseline/catalogue.json x findings -> per-test outcome -> per-control result
   v
evidence_quality.json (evidence.py) -> baseline_assessment.json (catalogue.py + mapping.py) -> coverage.json
   -> correlation.json (correlation.py) -> prioritisation_preview.json (scoring.py; PROPOSED until G2/G3)
```

Principles
- Baseline data (`baseline/`) is separate from processing (`src/oreta/`) and never imports it.
- Determinism: sorted-key JSON, LF, stable ordering; `run_summary.json` records each output's sha256 and an overall `output_hash`.
- Fail closed: any failed reconciliation or baseline-validation check makes the run exit non-zero.
- No network access at runtime.

## Phase 4: mapping engine and D14 (`mapping.py`)
- Enriches the catalogue join (which stays golden-locked to v0.1 behaviour) with:
  - `applicability_reason_code` per control: direct_evidence | licence | licence_limitation | weak_evidence | retrieval_error | access_limited | no_evidence_captured | service_not_connected | not_implemented_by_zta | not_applicable_environment | not_assessed. When gap reasons tie, the more binding constraint wins: licence > not connected > not implemented.
  - `evidence_gaps`: counts of non-evaluated tests per reason; log-only tests are counted under their logged skip reason.
  - `conflicts`: conflict topics touching the control's direct/related tests.
- `rollup.domains`: per domain, result counts, deviations by tier, assessment coverage and deviation rate of assessed controls. A ratio is `null`, never 0, when nothing was assessed.
- `rollup.D14`: a descriptive Zero Trust posture roll-up over all other domains. It owns no controls, carries no weights and produces no score until Gate G2. It reports the domains with no assessed control, so gaps stay visible.

## Catalogue resolution per export (`catalogue_runtime.py`)
The universal catalogue says which tests belong to which control. Before the join, it is resolved against the uploaded export:
- evaluated tests (direct or unassessed) decide status;
- non-evaluated tests are gaps;
- tests absent from the export, and export tests unknown to the catalogue, are reported as `catalogue_drift`.

The catalogue file is never changed. Drift is non-fatal (see D-025, D-026); reconciliation stays fail-closed.

## Reusability layer (P1-P8)
- `schema.py` + `config/zta_profiles/*.json`: profile selection and the pre-normalisation compatibility check. Output: `compatibility.json` (fatal or warnings; rule-version table).
- `workspace.py`: source fingerprints (before and after; immutable), refusal of outputs inside the source, `workspaces/<org>/<assessment>/` bound to one source.
- `mapping.evidence_completeness`: P4 completeness and the `partial` assurance.
- `regression.py` + `tests/reference/`: reference-dataset registry and expected summaries; `scripts/update_reference.py --reason` is the only way to change them.
- Universal content lives only in `baseline/`, `rules/` and `config/` (guarded by `tests/test_baseline_purity.py`). Customer data lives only in `data/`, `out/` and `workspaces/` (git-ignored).
