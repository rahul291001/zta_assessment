# P1-P8 implementation: before-and-after comparison (reference export)

Date: 2026-11-28 · Dataset: first reference export (ZTA 3.1.0), `data/ZeroTrustReport.zip` (sha256 `06adf3a7…04f1`, unchanged).
Method: every pipeline output was snapshotted before any P1-P8 code change. After each step and at the end, the full outputs were diffed structurally against that snapshot.

## Result

**The reference export is unchanged, except for the approved P4 presentation change.**

| Output | Before → after |
|---|---|
| findings_normalised, log_only_tests, reconciliation, manifest, raw_inventory, test_data_sources | identical |
| evidence_quality, coverage, correlation, recommendations | identical |
| prioritisation (Top 10, backup, both views, buckets, sensitivity) | identical |
| exports: top10, backup, findings_all, recommendations (CSV), both individual-control CSVs | identical |
| baseline_assessment | 101 differences, all P4 (below) |
| baseline_assessment.csv export | P4 columns added; 5 assurance values |
| compatibility.json | new output (P2/P7): compatible, profile `zta-3.x`, **0 warnings**, all 6 rule files validated for 3.1.0 |
| run_summary | new keys: schema_profile, compatibility_warnings, source_integrity (unchanged), new output hashes |

## The 101 baseline-assessment differences

| Difference | Count | Cause |
|---|---|---|
| `evidence_completeness` added to every control | 69 | P4: evaluated vs applicable mapped tests |
| `assurance`: verified → **partial** | 5 | P4 |
| `result_reason` extended ("Evidence is partial: n of m…") | 5 | P4 |
| per-domain `compliant_partial_evidence` added | 14 | P4 |
| per-domain `verified_compliant` reduced (D02, D03, D06, D07) | 4 | P4: "verified" now means complete evidence |
| `assurance_summary` verified 9 → 4, partial 0 → 5 | 2 | P4 |
| D14 `compliance_breakdown` added (4 fully / 5 partial / 2 nothing in scope) | 1 | P4 |
| D14 `kind` label: "scoring awaits Gate G2" → "counts and unweighted ratios; no posture score" | 1 | stale text after G2 approval; wording only |

**No control result changed** (21 deviation, 11 compliant, 34 insufficient evidence, 2 unable, 1 N/A). No deviation changed. No ranking, correlation or recommendation changed.

The five controls now shown as "Compliant – partial evidence":

| Control | Evidence |
|---|---|
| ORB-D02-01 Phishing-resistant and passwordless methods enabled | 3 of 6 applicable tests evaluated |
| ORB-D03-01 Privileged accounts use phishing-resistant authentication | 1 of 2 |
| ORB-D03-04 Privileged roles not held by guests, workload identities or inactive applications | 3 of 5 |
| ORB-D06-04 Redirect URIs are safe | 3 of 4 |
| ORB-D07-07 Guest lifecycle governed | 3 of 8 |

Of the 11 compliant controls, **4 are fully compliant**, 5 have partial evidence, and 2 are compliant only because nothing is in scope.

## What each step added (reference export unchanged at every step except P4)

| Step | What changed | Verified |
|---|---|---|
| P1 schema profiles | `config/zta_profiles/zta-3.x.json` holds every schema assumption (field aliases, case-insensitive vocabularies, skip codes, log layout, sections). Normaliser, log parser, reconciliation and discovery read through it. | all analysis outputs byte-identical |
| P2 compatibility report | `compatibility.json`. Fatal problems stop the run and clear stale outputs (missing or empty required field, e.g. renamed `TestStatus`; duplicate IDs). Everything else is reported: unknown sections, fields and values; unsupported or unvalidated versions; missing summary (no longer fatal); log format; catalogue drift; population-rule review flags. Shown in the dashboard without file paths. | byte-identical; 11 synthetic mutation tests |
| P3 unknown statuses | evidence state and disposition `unrecognised_status`: never compliant, never a gap, listed in All Findings and the compatibility report | synthetic test |
| P4 partial evidence | completeness per control; compliant with incomplete evidence becomes `partial`; deviations untouched | the change above, exactly |
| P5 clean baseline | v0.1 catalogue and hand annotations moved to `tests/golden/`; author sources hold no tenant wording; guard tests over baseline, rules, config and author string literals | both catalogues byte-identical |
| P6 workspaces | source fingerprint before and after each run (a change aborts); outputs inside the source refused; `--org/--assessment` workspaces bound to one source | byte-identical; 7 tests |
| P7 rule versions | `validated_zta_versions` in the catalogue, scoring config, profile and every rule file; warnings when an export's version is not validated | byte-identical; 3 tests |
| P8 regression | registry of reference datasets (1 real, 3 synthetic, licensed export PENDING); expected summaries change only with a logged reason | 5 regression tests |

Tests: 140 → **176 passing**.
