# Implementation register

Status of every major capability as of **2026-12-02**, verified against the source code and tests. Statuses: **Implemented** · **Partially implemented** · **Deferred** · **Not implemented** · **Requires customer validation**.

"Requires customer validation" marks capabilities that are implemented and tested on the test tenant and synthetic data, but whose behaviour on a licensed or customer export has not been observed.

## Ingestion and validation

| Capability | Description | Status | Implementation reference | Limitations |
|---|---|---|---|---|
| ZIP and folder ingestion | Reads a ZTA export from a zip or folder; locates the report by content | Implemented | `discovery.open_export`, `find_report` | Dashboard accepts zip only; folders via CLI |
| Archive safety limits | Size (2 GiB), entry count (200,000), ratio (250:1); streaming check | Implemented | `discovery.check_archive`, `_copy_limited`; `tests/test_archive_limits_m1_m2.py` | — |
| Duplicate entry detection | Exact, case and separator variants rejected | Implemented | `discovery.check_archive` | — |
| Path traversal, symlink and junction protection | Unsafe paths rejected; links and junctions never followed; folder snapshot | Implemented | `discovery._extract_all`, `fsutil.walk_files`, `snapshot_tree` | Symlink test needs OS privilege |
| Schema profiles and compatibility report | Version- or signature-based profile; fatal vs warning; rule-file version checks | Implemented | `schema.py`, `config/zta_profiles/zta-3.x.json` | One profile (3.x); validated on 3.1.0 only |
| Normalisation with raw preservation | One finding per test; raw record kept byte for byte | Implemented | `normalise.py` | — |
| Per-test logs and log-only tests | Log parsing, Graph data sources with file and line | Implemented | `logs.py` | Log header format per profile |
| Reconciliation | Fails the run on lost, duplicated or altered tests or summary mismatch | Implemented | `reconcile.py` | Absent summary section reported, not reconciled |

## Evidence and baseline

| Capability | Description | Status | Implementation reference | Limitations |
|---|---|---|---|---|
| Evidence-quality classification | 9 bases, rule ID and signals per test | Implemented; requires customer validation | `evidence.py`, `rules/evidence_quality.json` 0.2.0 | English ZTA 3.1 titles (L1); unseen error wording (L11) |
| Access-limited evidence (M3) | Clear and ambiguous access/throttling → `unable` | Implemented | `EQ-ACCESS-*` rules; `tests/test_m3_access_limited.py` | Pattern-based |
| Vacuous-pass detection | Passed with no objects in scope → compliant (unproven) | Implemented | `EQ-EMPTY-POPULATION`, population rules | Needs tenant facts |
| Conflict detection | Opposite results on the same topic surfaced | Implemented | `evidence.detect_conflicts` | 2 topics defined |
| Universal baseline catalogue | 69 controls, tiers, mappings, FUT-AI and uncatalogued lists | Implemented | `baseline/catalogue.json` 0.3.0, `baseline/author/` | 15 rationales are authoring notes (L14) |
| Zero Trust pillar grouping | 7 ZTA pillars; per-pillar roll-up; shown in dashboard and report | Implemented (2026-12-02) | `baseline/domains.json`, `mapping.pillar_rollup`, `model.pillars` | Infrastructure has no control; AI deferred |
| Per-export catalogue resolution and drift | Promotion, demotion, unknown tests preserved | Implemented | `catalogue_runtime.py` | — |
| Control evaluation | Deviation, compliant, insufficient evidence, unable, N/A, with assurance | Implemented | `catalogue.assess` | — |
| Partial-evidence handling (P4) | Compliant on incomplete evidence shown as partial | Implemented | `mapping.evidence_completeness`, `enrich` | — |
| Applicability and licence inference | Reason codes; licence inferred from ZTA skips | Implemented; requires customer validation | `catalogue.assess`, `mapping.applicability_code` | Not confirmed from SKUs |
| Coverage and test dispositions | Every test gets a home and exactly one disposition | Implemented | `coverage.py`, `scoring.buckets` | — |
| AI and Agent Security domain | Standalone AI controls | Deferred | `FUT-AI` parking in catalogue | 10 tests parked |
| Infrastructure-pillar controls | Controls for the ZTA Infrastructure pillar | Not implemented | — | 1 test in the reference export, mapped under D12 |

## Correlation, scoring and findings

| Capability | Description | Status | Implementation reference | Limitations |
|---|---|---|---|---|
| Shared-configuration correlation | Groups deviating controls reading one Graph object | Implemented; requires customer validation | `correlation.shared_configuration_groups`, `rules/correlation.json` 1.0.0 | Needs logs (L5) |
| Thematic (potential) groups | Context-only topic groups | Implemented | `correlation.thematic_groups` | Never scored; single-control groups possible (L4) |
| Corroboration and redundant controls | Avoids double counting | Implemented | `correlation.corroborations`, `redundant_controls` | One rule (test 21866) |
| Prioritisation (G2 method) | 0.40 / 0.35 / 0.25 severity × confidence; β 0.15, decay 0.5; Top 10 needs a confirmed deviation | Implemented, **unchanged** | `scoring.py`, `config/scoring.json` 1.0.0 | Expert-designed weights (not statistically validated) |
| Correlated and individual views | Primary correlated ranking; per-control view kept | Implemented | `pipeline._run`, `scoring.rank` | — |
| Sensitivity testing | 10 perturbation variants per run | Implemented | `scoring.sensitivity` | Shows stability on tested data only |
| Recommendations | Steps, links, portal blades, licence, caveats copied from the export | Implemented | `recommendations.py` | Only what ZTA provides |
| Evidence-gap next steps | ZTA's skip reasons per unassessed control | Implemented | `recommendations.gap_next_steps` | — |

## Security and data handling

| Capability | Description | Status | Implementation reference | Limitations |
|---|---|---|---|---|
| Localhost API with Host/Origin/Fetch-Metadata checks | DNS-rebinding and cross-site protection | Implemented | `api.create_app` guard | — |
| Session token | Per-start random token in a custom header | Implemented | `api.py`, `dashboard/src/api.ts` | Single local user |
| Data-class separation and customer authorisation | Required on CLI and upload | Implemented | `workspace.check_data_class`, `cli._out_dir` | — |
| Workspace isolation, one export per workspace | Per class/org/assessment folders; read-only source | Implemented | `workspace.py` | No deletion command (L17) |
| Concurrent upload protection | Unique temp files; per-workspace lock | Implemented | `api.upload`, `workspace_lock` | — |
| Failed-run isolation (atomic publication) | Staging, publish on success, diagnostics only on failure | Implemented | `pipeline.run`, `_publish`, `_fail` | Failed runs remove previous results in that folder |
| Source immutability | Fingerprint before and after; outputs never inside the source | Implemented | `workspace.fingerprint`, `assert_outside` | — |
| Redaction | Entity terms, structural redaction, fail-safe withholding | Partially implemented | `redact.py` | Incomplete without Group/Device inventories (L10), disclosed |
| Formula-injection protection | CSV `'` prefix; XLSX string cells with quotePrefix | Implemented | `exports.csv_safe`, `to_xlsx` | — |
| Link allow-listing | https + exact Microsoft hosts | Implemented | `fsutil.host_allowed` | — |
| Dependency pinning | `requirements.lock`, `package-lock.json`, drift test | Implemented | `tests/test_environment.py` | Verified on Python 3.14.6 only |

## User-facing MVP (2026-12-02)

| Capability | Description | Status | Implementation reference | Limitations |
|---|---|---|---|---|
| Simplified navigation | Dashboard, Assessments, New assessment, Reports; Technical details secondary | Implemented | `dashboard/src/App.tsx` | — |
| Dashboard | Overview, top findings, limitations, next steps, pillar breakdown; no scores | Implemented | `pages.DashboardPage` | — |
| Assessments list | Labels, date, ZTA version, class, processing status, summary | Implemented | `pages.AssessmentsPage`, `GET /api/assessments` | — |
| New assessment workflow | 3-step form, client validation, upload progress, clear errors | Implemented | `pages.NewAssessmentPage`, `api.uploadWithProgress` | Zip only; analysis progress is indeterminate |
| Results page | Summary, findings by group, recommended actions, controls and evidence, limitations | Implemented | `pages.ResultsPage` | — |
| Finding detail | Issue · why · evidence · actions · limitations | Implemented | `pages.FindingPage` | Grouped findings with many controls are long |
| Scoring calculation removed from users | No scoring value or formula anywhere in the dashboard (incl. Technical details) or the report; values remain only in `prioritisation.json` and machine-readable exports | Implemented (owner decision 2026-12-02) | `views.tsx`, `pages.tsx`, `exports.executive_report`; `tests/test_mvp_report.py` | CSV/JSON/XLSX exports still carry the values |
| Report generation | On-demand DOCX organised per failed ZTA check (risk, recommendation, user impact, remediation); no control IDs or scores; existing exports unchanged except an appended `pillar` column | Implemented | `GET /api/runs/{id}/report`, `report.py` | DOCX only (L7). Assessments analysed before 2026-12-02 lack Microsoft's description text, so "Why it matters" falls back to the control rationale |
| Technical details | Ranking (order and reasons, no scores), correlation, evidence quality, baseline, coverage, all tests, run info | Implemented | `pages.TechnicalPage`, `views.tsx` | — |
| Dark theme | Light/dark toggle | Implemented | `App.tsx`, `index.css` | — |

## Validation

| Capability | Description | Status | Implementation reference | Limitations |
|---|---|---|---|---|
| Automated test suite | 370 tests (2026-12-02: 336 passed, 33 skipped, 1 failed: scale budget, L6) | Implemented | `tests/` | 33 skip without the reference export or symlink privilege |
| Reference-dataset regression | 1 real + 4 synthetic datasets; governed updates | Implemented | `regression.py`, `scripts/update_reference.py` | ref-1 expectation still at catalogue 0.2.0 until re-recorded with its export |
| `oreta validate` | Pipeline + determinism + full suite | Implemented | `cli.cmd_validate` | Not run successfully on 2026-12-02 (export absent) |
| Licensed/customer validation | Real licensed export | Requires customer validation | `registry.json → ref-2-licensed-tenant` (PENDING) | Awaiting data-owner authorisation |
| Production deployment | Multi-user, hosted | Not implemented | — | Production readiness not established |
