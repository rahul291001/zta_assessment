# Oreta: Microsoft Zero Trust Assessment analysis

Oreta turns **one Microsoft Zero Trust Assessment (ZTA) export** into an understandable, evidence-backed security assessment of a Microsoft 365 / Entra ID tenant. It shows what was checked, which security controls deviate from a universal baseline, which findings matter most and why, what Microsoft recommends doing, and what the export could **not** show. It then produces a shareable, redacted report.

It runs **locally and offline**. It never connects to a tenant, never calls Microsoft APIs, never changes anything and uses no AI to generate findings.

> **Status:** MVP complete within its defined scope. Validated on one small, unlicensed real test tenant and on synthetic exports. **Licensed/customer validation is pending** data-owner authorisation. **Production readiness has not been established**: this is a local, single-user prototype.

## How it works, in one picture

```
ZTA export (.zip)
  → Layer A: assessment engine (src/oreta)
      validate · normalise · classify evidence · map to 69 controls in 7 Zero Trust pillars
      · correlate · prioritise (approved method) · recommend · redact
  → Layer B: local dashboard (dashboard/)
      Dashboard · Assessments · New assessment · Reports   (+ Technical details)
  → assessment report (DOCX) and CSV / XLSX / JSON exports
```

## Quick start (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock
.venv\Scripts\python -m pip install --no-deps -e .
cd dashboard; npm ci; npm run build; cd ..
.venv\Scripts\python -m oreta serve          # open the printed link including #session=...
```

Then choose **New assessment**, upload the ZTA `.zip`, and follow the results. Full instructions: [User guide](docs/USER_GUIDE.md) (users) and [Developer guide](docs/DEVELOPER_GUIDE.md) (installation, tests, `oreta validate`, maintenance).

Command line: `oreta run --input <zip|folder> --data-class <test_tenant|synthetic|customer> [--org … --assessment … --authorisation-ref …]`, `oreta serve`, `oreta validate`.

## Documentation

| Document | For | Contents |
|---|---|---|
| [Project overview](docs/PROJECT_OVERVIEW.md) | everyone | what Oreta is, the problem, users, capabilities, scope, inputs, outputs |
| [User guide](docs/USER_GUIDE.md) | users | step by step: start, upload, overview, findings, evidence, recommendations, limitations, reports, troubleshooting |
| [System architecture](docs/SYSTEM_ARCHITECTURE.md) | developers | frontend, backend, modules, configuration, storage, report generation (with diagram) |
| [Data flow](docs/DATA_FLOW.md) | developers, reviewers | the full lifecycle from upload to report; failure handling (with diagram) |
| [Zero Trust baseline methodology](docs/ZTA_BASELINE_METHODOLOGY.md) | analysts, maintainers | pillars, tiers, the 69-control catalogue, test mappings, coverage |
| [Evidence and evaluation](docs/EVIDENCE_AND_EVALUATION.md) | analysts | what each ZTA result proves; access-limited, licence and not-assessed handling |
| [Correlation and findings](docs/CORRELATION_AND_FINDINGS.md) | analysts | how deviations become findings; evidence required for grouping |
| [Scoring and prioritisation](docs/SCORING_AND_PRIORITISATION.md) | reviewers, maintainers | the approved method, its rationale, sensitivity testing and limits |
| [Security and data handling](docs/SECURITY_AND_DATA_HANDLING.md) | security reviewers | every protection, with tests; the redaction limitation |
| [Developer guide](docs/DEVELOPER_GUIDE.md) | developers | environment, installation, tests, validation, updating baseline, rules, scoring, reports |
| [Testing and validation](docs/TESTING_AND_VALIDATION.md) | reviewers | test inventory, datasets, verified results with dates |
| [Implementation register](docs/IMPLEMENTATION_REGISTER.md) | everyone | status of every capability |
| [Roadmap and limitations](docs/ROADMAP_AND_LIMITATIONS.md) | everyone | limitations, deferred items, production gaps, future opportunities |
| [Approvals record](docs/APPROVALS.md) | governance | product-owner decisions (G1–G7, R1, M3) |

Design records from earlier phases (kept for history): `docs/architecture.md`, `docs/catalogue-v0.2.md`, `docs/evidence-quality.md`, `docs/scoring.md`, `docs/correlation.md`, `docs/data-quality.md`, `docs/environment.md`, `docs/limitations.md`, `docs/security-quality-review.md`, `docs/m3-proposal.md`, `docs/reusability-assessment.md`, `docs/p1-p8-before-after.md`.

## Key principles

- **Missing evidence is never compliance.** Skipped, errored, throttled or placeholder results stay "not assessed" or "unable to determine".
- **Every result is traceable** to ZTA test IDs, the source record and, for correlations, the log file and line.
- **Deterministic.** The same export gives byte-identical JSON and CSV output.
- **Rules and data are separate from code** and versioned. Changes to the baseline, scoring or correlation go through product-owner approval gates ([APPROVALS.md](docs/APPROVALS.md)).
- **Fails closed.** A run that fails validation is never shown as a result.
- **Data stays separate.** Test-tenant, synthetic and customer data live in separate workspaces, and customer data needs the data owner's authorisation reference. Never commit `data/`, `out/` or `workspaces/`.

## Repository layout

```
src/oreta/     assessment engine, CLI and local API
dashboard/     React dashboard (build → dashboard/dist)
baseline/      control catalogue (generated from baseline/author/ and domains.json)
rules/         evidence-quality, correlation and recommendation rules
config/        scoring configuration, ZTA schema profiles
tests/         pytest suite, synthetic export generators, reference regression datasets
scripts/       governed reference updates, catalogue proposal renderer
docs/          documentation (above)
```
