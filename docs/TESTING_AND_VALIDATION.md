# Testing and validation

**Audience:** reviewers and maintainers. Only results that were actually observed are reported, with their date and scope.

## 1. How to run

```powershell
.venv\Scripts\python -m pytest            # full suite; real-data tests skip without the reference export
.venv\Scripts\python -m oreta validate    # pipeline + determinism + suite; missing reference data FAILS (L6)
cd dashboard; npm run build; npm run lint # dashboard type-check, build, lint
```

## 2. Test inventory

| Area | Files | What they prove |
|---|---|---|
| Unit: normalisation, discovery, reconciliation | `test_normalise.py`, `test_discovery_reconcile.py` | raw preservation, report found by content, path traversal rejected, reconciliation catches dropped or altered tests |
| Unit: evidence rules | `test_evidence_rules.py`, `test_m3_access_limited.py`, `test_partial_evidence.py` | every rule incl. negatives; access-limited (M3); partial evidence (P4) |
| Unit: mapping, catalogue | `test_mapping.py`, `test_catalogue_v02.py`, `test_baseline_purity.py` | applicability codes, roll-ups incl. **pillar roll-up**, catalogue regenerated from source, approval conditions, **v0.3 pillars**, no tenant wording |
| Unit: correlation, scoring | `test_correlation.py`, `test_scoring.py` | groups, corroboration, redundancy; aggregation bound, ties, no padding, **approved formula unchanged** |
| Recommendations and redaction | `test_recommendations_redaction.py`, `test_redaction_h3.py`, `test_redaction_limitation_disclosure.py` | links copied from the export, identifiers redacted, incomplete-redaction disclosure |
| Exports and report | `test_exports.py`, `test_export_injection_h4.py`, `test_classification_m5_l3.py`, **`test_mvp_report.py`** | exports reconcile with the dashboard; formula injection neutralised; data class stated; **report contains no scoring values or formula; existing CSV columns kept, `pillar` appended** |
| Security / API | `test_api.py` | Host, Origin, Fetch-Metadata, token, CORS, headers, traversal; upload classification; workspace binding; concurrency; **`/api/assessments` exposes no secrets; on-demand report is guarded and writes nothing** |
| Robustness | `test_archive_limits_m1_m2.py`, `test_atomic_runs_m4.py`, `test_low_findings.py`, `test_compatibility.py`, `test_workspaces.py` | zip bombs, duplicates, atomic publication, junctions/symlinks, schema handling, workspace rules |
| Integration (real data) | `test_realdata_pipeline.py` and `realdata`-marked tests | reference test-tenant numbers, golden reproduction, determinism, zip/folder equivalence |
| Synthetic and scale | `test_synthetic_export.py`, `test_rich_synthetic.py` | synthetic exports end to end; licensed-like tenant; 3,000 unknown tests + 5,000 users within 120 s |
| Regression | `test_reference_datasets.py` | every reference dataset reproduces its recorded summary |
| Environment and hygiene | `test_environment.py`, `test_no_tenant_data_committed.py` | installed packages match the lock; no tenant identifiers in tracked files |

Bold items were added on 2026-12-02.

## 3. Datasets

| Dataset | Kind | Data class | Status |
|---|---|---|---|
| `ref-1-first-tenant` | owner's authorised test-tenant export (ZTA 3.1.0, small, unlicensed) | test_tenant | expectation recorded; **source not present on the 2026-12-02 machine** |
| `syn-logs`, `syn-logs-new-test`, `syn-no-logs-new-test` | synthetic (generator `tests/fixtures/synthetic/make_export.py`) | synthetic | run on every test run |
| `syn-rich-licensed-like` | synthetic licensed-like, ~300 evaluated tests (`make_rich_export.py`, seed 42) | synthetic | run on every test run |
| `ref-2-licensed-tenant` | real licensed export | customer | **PENDING** data-owner authorisation; not processed |

Synthetic data is used to test mechanisms, never as evidence about real security posture.

## 4. Results recorded on 2026-12-02 (MVP redesign)

**Environment:** Windows 11 10.0.26200, **Python 3.15.2** (`.venv`), packages exactly as in `requirements.lock`, Node 26.13.1 / npm 11.20.0. The reference export `data/test_tenant/ZeroTrustReport.zip` was **not present**.

### 4.1 Full test suite

| Run | Passed | Skipped | Failed |
|---|---|---|---|
| Before any change | 328 | 33 | 1 |
| After all changes | **336** | 33 | 1 |

- The 8 additional passing tests are the new tests listed in §2.
- **Skipped (33):** 32 need the reference test-tenant export (31 real-data tests plus the `ref-1` regression), and 1 needs the OS symlink privilege. They are environmental, not code failures.
- **Failed (1), before and after:** `test_rich_synthetic.py::test_scale_3000_future_tests_and_5000_users`. The run completed correctly (`res.ok`), but took 235.5 s before and 186–220 s after the change (two runs), against a 120 s budget. The final full run on 2026-12-02 reported `1 failed, 336 passed, 33 skipped` in 369.6 s. It is pre-existing and unrelated to the redesign. It is recorded as open limitation L6.

### 4.2 Scores, rankings and results unchanged

The 4 synthetic reference datasets were run against their recorded expectations after the catalogue 0.3.0 change, using `regression.summary` and `diff`. **Each showed exactly 3 differences**:

| Difference | Reason |
|---|---|
| `catalogue_version` 0.2.0 → 0.3.0 | approved pillar grouping |
| hash of `baseline_assessment.json` | new `pillar` field per control and `rollup.pillars` |
| hash of `coverage.json` | embeds the catalogue version |

Everything else in the regression summary was **identical**:

- per-control result, assurance and evidence completeness for all 69 controls;
- the results summary and every test's evidence basis;
- correlation groups and redundant controls;
- for both views, every Top 10 and backup issue ID with its priority (to 4 decimals), backup sections, top statements and dispositions;
- the hashes of `prioritisation.json`, `correlation.json`, `evidence_quality.json`, `recommendations.json`, `findings_normalised.json` and `reconciliation.json`.

**Scores, Top 10 membership, ranking, correlation outputs and evidence classifications are therefore unchanged.** The expectations were re-recorded with `scripts/update_reference.py` and the reason logged in `tests/reference/CHANGELOG.md` (2026-12-02). The `ref-1-first-tenant` expectation could not be re-recorded without its export. Once the export is restored, run:

```powershell
.venv\Scripts\python scripts\update_reference.py --dataset ref-1-first-tenant --reason "G1/G4 2026-12-02 pillar grouping (catalogue 0.3.0): catalogue_version and baseline_assessment/coverage hashes only"
```

and confirm that its diff shows only those three kinds of change.

### 4.3 `oreta validate`

**Not passed on 2026-12-02.** Step 1 failed with `input not found: data\test_tenant\ZeroTrustReport.zip`, by design (L6). Per failed-run isolation (M4), this also cleared the previous default run in `out/`. The previous dashboard dataset and its key analysis files were restored from a copy taken just before, and the exports were rebuilt from it. The rebuilt CSV/JSON exports matched their recorded hashes, except `about.csv` (content identical in substance; cause of the byte difference not determined). `manifest.json`, `findings_normalised.json` and the other internal files of that run could not be restored without the export.

### 4.4 Dashboard

- `npm run build` (TypeScript type-check + Vite build): passed.
- `npm run lint` (oxlint): no errors. The new code has one warning (a standard fetch-on-mount effect); the other warnings are in pre-existing files.
- Manual check with headless Edge against `oreta serve` (port 8799): Dashboard, Assessments, New assessment, Results, Finding detail, Reports and Technical details rendered for three assessments. These were the restored default test-tenant run (pre-0.3.0 dataset, pillars derived on the fly), an existing synthetic workspace (ZTA 2.6.0) and a new synthetic demo (`workspaces/synthetic/fabrikam-demo/mvp-walkthrough`, rich synthetic generator).
- On-demand report generation was checked against both legacy datasets. No score appears in the report body, and the pillar table reconciles with the reference run (21 deviations, 11 compliant, 36 not assessed, 1 N/A).

## 5. Earlier independent results (for history)

| Date | Scope | Result | Source |
|---|---|---|---|
| 2026-11-28 | Independent security retest of R1 (real `oreta serve` over HTTP, real CLI) | **33/33 checks PASS** | `docs/security-quality-review.md` |
| 2026-11-28 | Full suite after R1 | 283 passed, 1 skipped; `oreta validate` exit 0 | same |
| 2026-11-28 | Full suite after M3 and disclosure work, on Python 3.14.6 | 360 passed, 1 skipped; `oreta validate` exit 0 | same |

These earlier results come from the project records. They were not re-run on 2026-12-02 except as part of the current suite above.

## 6. Known limitations of the test evidence

- No real licensed or customer export has been processed (pending authorisation).
- Real-data tests and `oreta validate` were not run on 2026-12-02 (export absent).
- Python 3.15.2 is tested, not verified. 3.14.6 remains the verified version. 3.11–3.13 have never been tested.
- The scale budget test fails on the 2026-12-02 machine (L6).
- The dashboard has no automated UI tests. Its behaviour is checked by build, lint and manual rendering.
