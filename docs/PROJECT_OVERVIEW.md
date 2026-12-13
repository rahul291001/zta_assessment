# Oreta: project overview

## What Oreta is

Oreta is an evidence-driven analysis product for **Microsoft Zero Trust Assessment (ZTA)** exports. It turns one raw ZTA export into an understandable, prioritised and traceable security assessment of a Microsoft 365 / Entra ID tenant:

- a baseline result for every one of **69 security controls**, grouped by the Zero Trust pillars;
- the most important findings, in priority order, with the evidence behind them;
- Microsoft's own remediation guidance for each finding;
- an honest account of what the export could not show;
- a shareable, redacted assessment report and machine-readable exports.

It runs **locally and offline**. It never connects to a tenant, never calls Microsoft APIs, never changes anything and never uses AI to generate findings.

## The problem it solves

A ZTA export contains hundreds of test results. Read directly, it is hard to use:

- a *Failed* result may really be a permission error, a missing licence or an empty template;
- a *Passed* result may only mean that nothing was in scope;
- many checks are skipped (licensing, services not connected), and a skipped check is easily mistaken for a pass;
- related failures on the same configuration object look like many separate problems;
- nothing says which issues to fix first.

Oreta decides what each result actually **proves**, measures it against a universal baseline, groups failures that share an evidenced cause, ranks the issues deterministically, and never treats missing evidence as compliance.

## Intended users

| User | Uses Oreta to |
|---|---|
| Cybersecurity analyst / consultant | assess a tenant, review evidence, prepare a client report |
| IT manager / security lead | understand the most important issues and what to do next |
| First-time user | follow the upload → results → report journey without learning the method |
| Developer / maintainer | extend rules, mappings and the baseline under governance ([DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)) |

## Core capabilities

| Capability | Documented in |
|---|---|
| Safe ingestion of a ZTA export (zip or folder), schema profiles, compatibility report | [DATA_FLOW.md](DATA_FLOW.md), [SECURITY_AND_DATA_HANDLING.md](SECURITY_AND_DATA_HANDLING.md) |
| Normalisation with full traceability; reconciliation of every test | [EVIDENCE_AND_EVALUATION.md](EVIDENCE_AND_EVALUATION.md) |
| Evidence-quality classification, including access-limited evidence | [EVIDENCE_AND_EVALUATION.md](EVIDENCE_AND_EVALUATION.md) |
| Universal baseline of 69 controls in 7 Zero Trust pillars | [ZTA_BASELINE_METHODOLOGY.md](ZTA_BASELINE_METHODOLOGY.md) |
| Evidence-backed correlation of findings | [CORRELATION_AND_FINDINGS.md](CORRELATION_AND_FINDINGS.md) |
| Deterministic, explainable prioritisation (approved method) | [SCORING_AND_PRIORITISATION.md](SCORING_AND_PRIORITISATION.md) |
| Recommendations copied from Microsoft's guidance in the export | [CORRELATION_AND_FINDINGS.md](CORRELATION_AND_FINDINGS.md) |
| Redaction, data-class separation, workspace isolation | [SECURITY_AND_DATA_HANDLING.md](SECURITY_AND_DATA_HANDLING.md) |
| Local dashboard: dashboard, assessments, new assessment, results, finding detail, reports, technical details | [USER_GUIDE.md](USER_GUIDE.md) |
| Assessment report (DOCX) and CSV / XLSX / JSON exports | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) |

## Product architecture (high level)

- **Layer A, assessment engine** (`src/oreta/`, Python): validation → normalisation → evidence evaluation → baseline mapping → correlation → scoring and prioritisation → recommendations → redaction → report data and exports. Deterministic, driven by versioned rule and configuration files.
- **Layer B, user-facing MVP** (`dashboard/`, React; served by a local FastAPI service): upload, assessment list, overview, findings, evidence, recommended actions, limitations, reports. It shows results in plain language and keeps the engine's numerical scores in a secondary *Technical details* area.

Details: [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md).

## MVP scope

Included: everything in *Core capabilities*, for one export per assessment, on one local machine, for one user at a time.

## Supported input

- A Microsoft Zero Trust Assessment export as a `.zip` (dashboard or CLI) or an unzipped folder (CLI only).
- Report schema: profile `zta-3.x` (ZTA 3.0 to below 4.0). Rules, mappings and scoring were **validated on ZTA 3.1.0**. Other versions run, but raise explicit warnings.
- Per-test logs are optional but needed for configuration-object correlation.

## Expected outputs

Per assessment (`workspaces/<class>/<org>/<assessment>/output/`): internal JSON analysis files, the redacted `report/dashboard.json`, and `report/exports/` (assessment report DOCX, XLSX, CSVs, JSON, `about.csv`). See [SYSTEM_ARCHITECTURE.md §6](SYSTEM_ARCHITECTURE.md#6-report-generation).

## Current limitations (summary)

- Validated on **one** small, unlicensed real test tenant plus synthetic exports. **Licensed/customer validation is pending** data-owner authorisation.
- Some evidence rules depend on ZTA 3.1 English test titles.
- Redaction is **incomplete** when the export lacks Group or Device inventories (disclosed every time).
- Infrastructure has no baseline controls yet, and AI/Agent Security is deferred.
- Local single-user prototype: **production readiness has not been established**.

Full list: [ROADMAP_AND_LIMITATIONS.md](ROADMAP_AND_LIMITATIONS.md).

## Out of scope

- live tenant access or Microsoft API calls; automatic remediation;
- business-context questionnaires or risk acceptance workflows;
- AI-generated findings or prose;
- user accounts, multi-user access, hosted or network deployment;
- an overall security score;
- PDF generation (convert the DOCX in Word).
