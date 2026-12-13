# System architecture

**Audience:** developers and technical reviewers. Only components that exist in the repository are described.

## 1. Overview

Oreta has two layers:

- **Layer A: assessment engine** (Python, `src/oreta/`). It validates, normalises, evaluates, maps, correlates, scores and prioritises one ZTA export, then writes deterministic JSON results plus a redacted presentation dataset and exports.
- **Layer B: user-facing MVP** (React dashboard, `dashboard/`, served by a local FastAPI service). Upload, assessment list, overview, findings, evidence, actions, limitations and reports. It reads **only** the redacted presentation layer and never shows the engine's numerical scores outside *Technical details*.

```mermaid
flowchart LR
  subgraph User["Analyst's machine (localhost only)"]
    B["Browser: React dashboard<br/>dashboard/dist"]
    CLI["CLI: oreta run / validate / serve<br/>src/oreta/cli.py"]
    subgraph API["Local API: FastAPI + uvicorn<br/>src/oreta/api.py"]
      G["Guard middleware<br/>Host · Origin · Fetch-Metadata · session token · headers"]
      R["/api/assessments · /api/runs<br/>/api/runs/{id}/dashboard · /exports · /report"]
      U["POST /api/runs (upload)"]
    end
    subgraph Engine["Assessment engine: src/oreta"]
      P["pipeline.py (orchestration, staging, atomic publish)"]
      D["discovery · fsutil · schema"]
      N["normalise · logs · reconcile · raw_inventory"]
      E["evidence"]
      M["catalogue_runtime · catalogue · mapping · coverage"]
      C["correlation"]
      S["scoring"]
      RC["recommendations"]
      X["redact · presentation · exports"]
    end
    CFG[("Versioned rules and config<br/>baseline/ · rules/ · config/")]
    WS[("Storage<br/>workspaces/class/org/assessment/<br/>out/ (default test tenant)")]
  end
  B -- "HTTP + X-Oreta-Session" --> G --> R
  G --> U
  U --> WSL["workspace.py<br/>classify · bind · lock"] --> P
  CLI --> P
  P --> D --> N --> E --> M --> C --> S --> RC --> X
  CFG -.-> D & E & M & C & S & RC
  X --> WS
  R -- "reads report/ only" --> WS
```

## 2. Frontend (`dashboard/`)

| Item | Detail |
|---|---|
| Stack | React 19, TypeScript, Vite 8, Tailwind CSS 4, `@tanstack/react-table` |
| Build output | `dashboard/dist/`, served by the API at `/` (static files) |
| Routing | hash routes: `#/dashboard`, `#/assessments`, `#/new`, `#/reports`, `#/a/<run>` (results, with sections `limitations`, `controls/<pillar>`), `#/a/<run>/finding/<issue>`, `#/a/<run>/technical/<tab>` |

| File | Responsibility |
|---|---|
| `src/App.tsx` | application shell (sidebar with 4 primary items), router, current-assessment selection, data loading and caching |
| `src/api.ts` | session-token capture from the URL fragment; `apiFetch`; `uploadWithProgress` (XHR, for upload progress); `downloadExport` |
| `src/model.ts` | **presentation model**: pure functions that translate engine results into user language (control status, pillar grouping, finding groups, plain-language reasons, limitations). Uses engine rank order and flags only, never scores |
| `src/components.tsx` | MVP building blocks: assessment overview, pillar breakdown, finding cards and sections, limitations list, status badges |
| `src/pages.tsx` | Dashboard, Assessments, New assessment, Results, Finding detail, Reports, Technical details pages |
| `src/views.tsx`, `src/ui.tsx` | the earlier analyst views (ranking without scores, correlation, evidence quality, baseline by sub-area, coverage, all tests, exports), now reached only through *Technical details* |
| `src/types.ts` | TypeScript shapes of `dashboard.json` and `/api/assessments` |

## 3. Backend (`src/oreta/`)

| Module | Responsibility |
|---|---|
| `cli.py` | `oreta run` (one export → workspace or `out/`), `oreta validate` (default run + determinism + full test suite), `oreta serve` (local API + dashboard) |
| `api.py` | FastAPI app: security middleware, upload, assessment listing, serving the redacted report layer |
| `workspace.py` | data classes, label validation, workspace paths, binding one export per workspace, per-workspace lock, fingerprints |
| `pipeline.py` | orchestration; staging folder; atomic publication; failed-run isolation; source-integrity check; output hashing |
| `discovery.py`, `fsutil.py` | safe zip extraction (limits, duplicates, traversal), report location by content, link-safe file walking, folder snapshot, URL host allow-listing |
| `schema.py` | schema profile selection (`config/zta_profiles/`), compatibility report, rule-file version check |
| `normalise.py`, `logs.py` | one finding per test with the raw record preserved; per-test logs, log-only tests, Graph data sources with file and line |
| `reconcile.py` | proves no test was lost, duplicated or altered; per-pillar totals against the report summary |
| `raw_inventory.py` | tenant facts (counts only) and an in-memory service-principal ownership index |
| `evidence.py` | evidence-quality rule engine (`rules/evidence_quality.json`) |
| `catalogue_runtime.py` | resolves the universal catalogue against this export; version drift |
| `catalogue.py` | per-test outcome, per-control result, applicability, baseline validation checks |
| `mapping.py` | evidence completeness (P4), applicability codes, evidence gaps, roll-ups per sub-area, per pillar and overall (D14) |
| `coverage.py` | where every test lands (control / FUT-AI / uncatalogued); completeness and consistency |
| `correlation.py` | shared-configuration groups, thematic groups, corroboration, redundant controls (`rules/correlation.json`) |
| `scoring.py` | control and issue priority, Top 10 and backup, buckets and reconciliation, sensitivity (`config/scoring.json`) |
| `recommendations.py` | deterministic recommendations and evidence-gap next steps, copied from the export (`rules/recommendation_context.json`) |
| `redact.py` | identifier redaction and its disclosure statement |
| `presentation.py` | builds the redacted `report/dashboard.json`, the single source for the dashboard, API and exports |
| `exports.py` | CSV, JSON and XLSX exports, built only from `dashboard.json` |
| `report.py` | the assessment report (DOCX), built only from `dashboard.json`; used at the end of each run and by `GET /api/runs/{id}/report` |
| `regression.py` | reference-dataset summary and diff |
| `jsonio.py` | deterministic JSON (sorted keys) and hashing |

## 4. Configuration (versioned, separate from code)

| File | Version | Governs |
|---|---|---|
| `baseline/catalogue.json` (generated from `baseline/author/`, `baseline/domains.json`) | 0.3.0 | controls, pillars, sub-areas, tiers, test mappings, FUT-AI and uncatalogued tests |
| `rules/evidence_quality.json` | 0.2.0 | evidence-basis rules, populations, conflicts |
| `rules/correlation.json` | 1.0.0 | configuration-object patterns, thematic groups, corroboration |
| `rules/recommendation_context.json` | see file | context caveats on recommendations |
| `config/scoring.json` | 1.0.0 | weights, scales, multipliers, aggregation, Top N, sensitivity |
| `config/zta_profiles/zta-3.x.json` | profile `zta-3.x` | ZTA field names, vocabularies, skip codes, log layout (ZTA 3.0 to below 4.0; validated on 3.1.0) |

Every rule-bearing file declares `validated_zta_versions`. A run on another ZTA version produces a `rules_not_validated_for_version` warning.

## 5. Data storage

There is no database. All state is files:

| Location | Contents | Shareable? |
|---|---|---|
| `workspaces/<class>/<org>/<assessment>/metadata.json` | labels, data class, authorisation reference, source fingerprint | no |
| `…/source/<hash>.zip` | read-only copy of the uploaded export | no |
| `…/output/*.json` | internal analysis outputs (raw tenant data) | **no** |
| `…/output/report/dashboard.json` | redacted presentation dataset | yes, after review |
| `…/output/report/exports/` | redacted CSV, JSON, XLSX, DOCX | yes, after review |
| `out/` | the default test-tenant run (same layout as `output/`) | as above |
| `workspaces/.incoming/` | temporary upload files (removed after each upload) | no |

## 6. Report generation

`exports.build_all` runs at the end of every successful pipeline run and writes into `report/exports/`:

| File | Content |
|---|---|
| `executive_report.docx` | assessment report (`src/oreta/report.py`), organised around the failed **ZTA checks**: executive summary; findings at a glance; per-check detail (ZTA risk, recommendation level from the control tier, user impact of the fix, effort, licence, what was found, Microsoft's description, target configuration, Microsoft's remediation steps and links, settings to fix together); results needing confirmation; what could not be assessed; about. No scoring values, formula or internal control IDs |
| `oreta_assessment.xlsx` | an *about* sheet plus one sheet per CSV table |
| `top10.csv`, `backup.csv`, `top10_individual_controls.csv`, `backup_individual_controls.csv` | ranked issues with priority, severity and confidence (format unchanged) |
| `baseline_assessment.csv` | every control and its result; `pillar` column appended in 0.3.0 |
| `recommendations.csv`, `findings_all.csv`, `assessment.json`, `about.csv` | recommendations, every test's disposition, the full redacted dataset, run metadata |

The *Generate Assessment Report* button on the Reports page calls `GET /api/runs/{id}/report`. The server runs the same `exports.executive_report` on that run's redacted `dashboard.json`, **in memory**, and returns `assessment_report.docx`. Nothing is written to the run folder, and assessments analysed before the current report layout also get the current layout. Datasets without pillar data have their pillar table derived from `baseline/domains.json`. The `executive_report.docx` stored at analysis time remains downloadable among the exports. CSV and JSON exports are byte-deterministic. DOCX and XLSX embed container timestamps, so they are excluded from hashes.

## 7. Component interactions (one upload)

1. The browser sends `POST /api/runs` with the file and the form fields. The guard middleware checks Host, Origin, Fetch-Metadata and the session token.
2. `check_data_class` and `workspace_dir` validate the fields. The upload streams to a unique temporary file, enforcing the size limit.
3. Under `workspace_lock`, `bind` records the metadata (or refuses a different export). The zip is copied to `source/`, made read-only and its hash re-verified.
4. `pipeline.run` executes in a worker thread, into a staging folder ([DATA_FLOW.md](DATA_FLOW.md)), and publishes atomically on success.
5. The API returns the `run_id`. The dashboard reloads `/api/assessments` and opens `#/a/<run_id>`, which fetches `report/dashboard.json` and the export list.
