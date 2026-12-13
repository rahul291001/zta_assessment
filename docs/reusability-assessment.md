# Reusability assessment: one engine, one baseline, many customer ZTA assessments

Date: 2026-11-28 · Status: **proposal for owner review. No code changed for this assessment** (D-029).
Method: code audit of `src/`, `baseline/`, `rules/`, `config/`, plus read-only experiments that run the current pipeline on deliberately varied synthetic ZTA exports. Every gap below was confirmed by experiment, not inferred.

## 1. Verdict

The engine is **mostly reusable already**. It has:
- no hard-coded test IDs or tenant values in processing code;
- report discovery by content;
- per-export catalogue resolution (D-025);
- isolated per-upload runs, with redaction built per export.

Three synthetic exports from a fictitious organisation, ZTA 3.9.0 and a different shape, run end to end without code changes.

It is **not yet safe for arbitrary ZTA versions**. There is no schema-compatibility layer: the code assumes ZTA 3.1 field names, status words and value spelling. When those differ, some cases fail loudly, which is acceptable. Others degrade **silently**, which is not acceptable:

| Variation (tested) | Current behaviour | Risk |
|---|---|---|
| `TestStatus` renamed (e.g. `Status`) | Run reports OK; **every test becomes "not assessed"** | **Critical:** silent loss of all results |
| Unrecognised status value (e.g. `Warning`) | Silently becomes "not assessed (other)"; no warning | High: a failure-like result is hidden in a gap bucket (not compliant, but invisible) |
| Risk value spelled differently (`high`) | Risk factor silently `None`, so priority is understated | High: ranking distorted without notice |
| `TestResultSummary` absent | Run aborts (reconciliation fatal) | Medium: a valid export is refused |
| Duplicate `TestId` | Run aborts | Correct to stop, but the message lacks a diagnostic report |
| `TenantInfo` absent; optional fields absent | Handled: facts unknown, no vacuity inferred | OK |
| Logs absent | Handled: no correlation evidence, so no groups | OK |
| Catalogue tests absent / unknown tests present | Handled (D-025/D-026): drift reported, explicit disposition | OK |

There is also one baseline-semantics gap on the current data (section 4, question 6). **5 controls are reported "Baseline compliant (verified)" although some of their own tests were not evaluated** (ORB-D02-01, D03-01, D03-04, D06-04, D07-07). The control is not *claimed* compliant for the missing tests, but the result does not say the evidence is partial.

## 2. Answers to the eight questions

### Q1. Hard-coded test IDs, tenant values, filenames, assumptions

| Item | Where | Classification |
|---|---|---|
| Test IDs in processing code | none (`src/` contains no test IDs) | ✓ |
| Test IDs in **rules** (correlation corroboration 21866 to 21812/21813 context; thematic groups; population override 21824) | `rules/*.json` | Universal ZTA-catalogue knowledge, **version-specific**: harmless when the test is absent (rules don't fire), but unvalidated for other ZTA versions |
| Test IDs in **baseline** (`baseline/catalogue.json`) | baseline | Correct by design: the baseline maps ZTA test IDs to controls |
| Tenant values | none in code; tenant facts computed per run | ✓ |
| Tenant-specific wording in baseline | removed (D-023) and guarded by a test | ✓ |
| Tenant-specific hand annotations | `baseline/catalogue_v0.1.json` (regression anchor) | ✗ **Lives in `baseline/`**: customer data inside the universal baseline folder |
| File names | report found by content ✓; `logs/*/2-Tests/*.md` layout and `# Test:` / `Skipping test:` / `Invoking Graph:` log wording | ZTA 3.x log format; absent logs degrade gracefully |
| Field names | `TestId`, `TestStatus`, `TestSkipped`, `SkippedReason`, `TestResult`, `TestRisk`, `TestImpact`, `TestImplementationCost`, `TestMinimumLicense`, `TestPillar`, `TestTitle`, `TestDescription` | ZTA 3.x schema, **hard-coded** |
| Value vocabularies | statuses `Passed/Failed/Investigate/Error/Skipped/Planned`; skip codes `NotLicensed*`, `NotConnected*`, `NoCompatibleLicenseFound`, `UnderConstruction`, `NotApplicable`; risk `High/Medium/Low` | ZTA 3.x, **hard-coded, case-sensitive** |
| Report sections | `TestResultSummary` (required), `TenantInfo.TenantOverview`, `TenantInfo.AgentOverview` (optional) | Summary must become optional |
| Entity exports | `User`, `ServicePrincipal`, `Application`, `Device` `<Entity>-N.json {"value": [...]}` | Optional, graceful |
| Text patterns | evidence rules (English ZTA result wording), population rules (English 3.1 titles), remediation heading `**Remediation action**` | ZTA output is English; patterns are tied to the 3.1 wording and have review flags |
| Default input path `data/ZeroTrustReport.zip` | CLI default only | Convenience, not an assumption |

### Q2. Components that work with arbitrary ZTA folders (verified)
- Discovery by content, from a folder or zip, with zip-slip protection and junk skipping.
- Log-only detection; manifest with sha256.
- Reconciliation logic, apart from the summary dependency.
- Raw inventory and tenant facts (absent sections give `unknown`, never `0`).
- Evidence engine fallback: no limiter detected gives `verified_config`, and unmatched absence wording gives a review flag.
- Catalogue runtime resolution, version drift, coverage and dispositions.
- Mapping, D14 roll-up, scoring, correlation (log-dependent, degrades gracefully), recommendations (copied per test), redaction (built from each export), presentation, exports, API (per-upload isolated runs).

### Q3. Components specific to the current export version (ZTA 3.x)
- Field names and value vocabularies (Q1).
- Log layout and wording.
- English text patterns in `rules/evidence_quality.json`.
- Population title rules (ZTA 3.1 titles).
- ID-keyed rules in `rules/correlation.json` and `rules/recommendation_context.json`.
- The parsing of a few specific results (21866 recommendations table, 21812 GA count).
- `TestResultSummary` semantics (Pass+Fail+Error+Investigate per pillar).

### Q4. Support for different ZTA versions and schema variations
See section 3 (P1-P3).

### Q5. Universal baseline separate from customer data
- Mostly in place. `baseline/catalogue.json` is tenant-independent and test-guarded, and customer data lives only in `data/` and `out/`, both git-ignored.
- **Gap:** `baseline/catalogue_v0.1.json` carries the first tenant's hand annotations. Fix in P5.
- **Gap:** there is no notion of *organisation* or *assessment*. Runs are keyed by input hash only. Fix in P6.

### Q6. Missing tests never automatically compliant
- At **test** level this holds. Missing, skipped, unknown and not-evaluated tests can never produce a compliant outcome; outcomes come only from evaluated results.
- At **control** level there is a gap. A control is "compliant (verified)" when all of its *evaluated* tests pass, even if other tests that belong to it were skipped or absent (5 controls on the current data). Fix in P4.
- **Gap:** an unrecognised status is classified as "not assessed", so it cannot become compliant, but it is not flagged either. Fix in P2.

### Q7. Unknown tests preserved and reported
- Holds for unknown **test IDs** (D-026: `unmapped_evaluated_new_test` / `evidence_gap_unmapped`, plus a drift warning).
- **Gap:** unknown **statuses, skip codes and field-name changes** are not reported. Fix in P2 and P3.

### Q8. A second organisation without code or baseline edits
- Demonstrated for exports that share the ZTA 3.x schema. Each upload gets its own run, redaction map and outputs, and the baseline is never edited.
- To be safe for *any* organisation's export, P1-P3 are needed so that a schema difference produces an explicit compatibility result instead of silent misclassification.

## 3. Proposed solution

| # | Change | Fixes | Changes results on the current export? |
|---|---|---|---|
| **P1** | **ZTA schema profiles** (`config/zta_profiles/zta-3.x.json`): field-name aliases, status, skip-code and risk vocabularies (case-insensitive), log layout and wording, and which sections are required or optional. The profile is chosen by content signature and `CurrentVersion`. An unknown version uses the closest profile, with a compatibility warning. New ZTA versions need a new profile *file*, never code. | Q1, Q3, Q4 | No (identity on 3.1) |
| **P2** | **Schema validation and compatibility report** (`out/compatibility.json`, shown in the dashboard and listed in the comparison report). It records: profile used, required fields missing (**fatal, with a clear message**, e.g. "TestStatus missing in 359/359 records"), unknown fields, unrecognised statuses, skip codes and risk values (each with test IDs), absent optional sections, log-format mismatches, duplicate IDs, catalogue drift, and population-title review flags. | Silent-degradation cases; G7 conditions 2, 3, 5 | No |
| **P3** | **New evidence state `unrecognised_status`**. It is never compliant, never ranked as a deviation, and has its own disposition. Unrecognised risk values become `risk: unknown`, listed in the compatibility report, never silently `None`. | Q6, Q7 | No |
| **P4** | **Partial-evidence qualifier at control level**. When a control is compliant on its evaluated tests but other tests in its mapping were not evaluated or are absent, its assurance becomes `partial` ("Baseline compliant – partial evidence: n of m tests evaluated"). The result category is unchanged. | Q6 | **Yes:** assurance of 5 controls goes from `verified` to `partial`. **Needs your approval** (it touches the result presentation approved under G1/G2) |
| **P5** | **Baseline purity**. Move `baseline/catalogue_v0.1.json` (tenant hand annotations) to `tests/golden/`. Enforce by test that `baseline/`, `rules/` and `config/` contain no customer identifiers, no tenant facts and no hand annotations. | Q5 | No |
| **P6** | **Assessment workspaces**. `oreta run --org <label> --assessment <label>` (and the same labels in the upload form) writes to `workspaces/<org>/<assessment-id>/`, holding `input.sha256`, a read-only reference to the source, outputs and `metadata.json` (profile, versions, hashes, timestamps). The source is never written, and its sha256 is checked before and after the run. Labels are the user's own text, never derived from tenant data. | Q5, Q8; G7 condition 6 | No |
| **P7** | **Rule-pack version validation**. Every rule file declares `validated_zta_versions`. On another version, the rules still run, but the compatibility report says "rules validated on 3.1.0; this export is 3.x". No automatic rule changes. | Q3; G7 condition 4 | No |
| **P8** | **Reference-dataset regression**. A registry of reference exports (currently the first tenant; the licensed tenant becomes reference #2 *after* its run is reviewed) with expected summary numbers, so every code change is checked against every reference without tuning to any of them. | Q8; G7 conditions 4, 5 | No |

Order: P2+P3 first (they stop silent degradation), then P1, P5, P6, P7, P8, and P4 only if approved. Each step must keep the current export's analysis outputs byte-identical (P4 excepted), as was done for D-025.

## 4. What I need from you
1. **Approve, amend or reject P1-P8.** P4 changes the assurance shown for 5 controls on the current data. The others leave current results unchanged.
2. **Licensed-export validation**: confirmation that the data owner has authorised access and processing, and the location of the export. I recommend running it **after P1-P3**. Then any schema difference shows up as a compatibility finding rather than a silent misclassification, and the comparison report you asked for will be trustworthy.
