# Data flow

**Audience:** developers and reviewers who need the complete lifecycle of one assessment, from upload to report.

```mermaid
flowchart TD
  A["1 Upload<br/>(dashboard POST /api/runs or oreta run)"] --> B{"2 Data-class validation<br/>class · labels · authorisation ref"}
  B -- invalid --> X1["Rejected (HTTP 422 / CLI error)<br/>nothing stored"]
  B --> W["Workspace bind + lock<br/>source copied read-only, hash verified"]
  W --> C{"3 Archive validation<br/>size · entries · ratio · duplicates · traversal · links"}
  C -- rejected --> F["Run failed: diagnostics only"]
  C --> D{"4 Schema detection<br/>profile selection + compatibility check"}
  D -- fatal --> F
  D --> E["5 Parsing / 6 Normalisation<br/>findings + log-only tests + Graph data sources"]
  E --> R{"7 Test reconciliation"}
  R -- fails --> F
  R --> M["8 Control mapping<br/>resolve catalogue against this export"]
  M --> V["9 Evidence evaluation<br/>evidence basis → per-test outcome"]
  V --> DV["10 Deviation identification<br/>control result · assurance · completeness · applicability"]
  DV --> BV{"Baseline validation"}
  BV -- fatal --> F
  BV --> CO["11 Correlation<br/>shared config · thematic · corroboration"]
  CO --> S["12 Scoring and prioritisation<br/>correlated + individual views · sensitivity · buckets"]
  S --> FG["13 Findings generation<br/>recommendations · evidence gaps"]
  FG --> RD["Redaction → report/dashboard.json"]
  RD --> RP["14 Reporting<br/>CSV · JSON · XLSX · DOCX"]
  RP --> I{"Source unchanged?"}
  I -- changed --> F
  I --> P["Atomic publish → run_summary status ok"]
  P --> UI["Dashboard: overview · findings · evidence · actions · limitations · reports"]
  F --> UIF["Listed as Failed / Unsupported format; never served"]
```

Steps 4 to 14 run inside `pipeline._run` in a **private staging folder**. Nothing is published unless every check passes. Archive, schema and source-integrity failures stop the run immediately. Reconciliation and baseline-validation failures are recorded when they occur and enforced after all outputs are built (`strict=True`). The result is the same: the run is failed and nothing is published.

---

## 1. Upload

- **Dashboard:** the *New assessment* page posts the `.zip` plus `organisation`, `assessment`, `data_class` and (for customer data) `authorisation_ref` to `POST /api/runs`. The request passes the security middleware ([SECURITY_AND_DATA_HANDLING.md](SECURITY_AND_DATA_HANDLING.md)). The file streams to `workspaces/.incoming/<uuid>.part`, capped at 500 MB.
- **CLI:** `oreta run --input <zip or folder> --data-class … [--org … --assessment … --authorisation-ref …]`. Folder inputs are copied into a private snapshot and verified against their fingerprint.

## 2. Data-class validation

`workspace.check_data_class` requires one of `test_tenant`, `synthetic`, `customer`, and an authorisation reference of at least 3 characters for `customer`. Labels must match the label pattern. The CLI also refuses customer data outside a workspace, and any non-default data in the shared `out/` folder. Failures stop the request before anything is stored.

Then `workspace.bind` records `metadata.json`, or refuses a different export under the same labels. `workspace_lock` refuses concurrent runs, and the source copy is made read-only and its hash re-verified.

## 3. Archive validation

`discovery.open_export` → `_safe_extract`: the size, entry-count and compression-ratio limits are checked **before** extraction and the size limit again while streaming. Duplicate entries, unsafe paths, encrypted and corrupt archives are rejected. Symlink entries are skipped. Junk entries (`__MACOSX`, `.DS_Store`) are skipped and listed.

## 4. Schema detection

`find_report` locates the report **by content** (a JSON document with a non-empty test list carrying test IDs). `schema.select_profile` chooses a profile by version range, falling back to the closest schema signature. `schema.check` lists missing required fields or sections, unknown fields and sections, unrecognised vocabulary values and duplicate test IDs. **Fatal** problems stop the run with status `incompatible` and keep `compatibility.json` as the diagnostic. Everything else becomes a warning.

## 5. Parsing and 6. Normalisation

`normalise.normalise_report` creates one finding per test, preserving the raw record and its source index, and parsing verdict, tables, links and remediation actions. `logs.test_logs` parses per-test logs: log-only tests, skip reasons, and Graph resources with file and line. `raw_inventory` derives tenant facts (counts only) and an in-memory service-principal ownership index. `redact.build_redactor` builds the in-memory term map.

## 7. Test reconciliation

`reconcile.reconcile` fails the run if findings ≠ report tests, IDs are duplicated, any raw record was altered, an ID or its type changed, an evidence state is unknown, the per-pillar totals differ from `TestResultSummary`, or log-only tests overlap report tests. A missing summary section is reported, not claimed as reconciled.

## 8. Control mapping

`catalogue_runtime.resolve` adapts the universal catalogue to this export (promotion, demotion, drift). `coverage.coverage` gives every test a home (control, FUT-AI or uncatalogued); a test without a home would be a silent drop and is reported.

## 9. Evidence evaluation

`evidence.evaluate` assigns each evaluated test an evidence basis with the rule and signals, and detects conflicts. `catalogue.test_outcome` turns state + basis into an outcome. See [EVIDENCE_AND_EVALUATION.md](EVIDENCE_AND_EVALUATION.md).

## 10. Deviation identification

`catalogue.assess` decides each control (deviation / compliant / insufficient evidence / unable to determine / N/A) with assurance and applicability. `mapping.enrich` adds evidence completeness (partial evidence never counts as full compliance), applicability reason codes, evidence gaps, conflicts and roll-ups per sub-area, per pillar and overall. Baseline validation checks (unique IDs, every evaluated test mapped, every evaluated test annotated, …) run here. Failures that are not merely version drift are recorded as fatal. The pipeline still finishes its remaining steps for diagnosis, then fails the run before publication, together with any reconciliation failure.

## 11. Correlation

`correlation.correlate` builds evidenced shared-configuration groups from the Graph resources in the logs, plus thematic (potential) groups, corroborations and redundant controls. See [CORRELATION_AND_FINDINGS.md](CORRELATION_AND_FINDINGS.md).

## 12. Scoring and prioritisation

`scoring.rank` runs twice (individual and correlated); the correlated view is primary. `scoring.buckets` gives every test one disposition and proves the buckets reconcile. `scoring.sensitivity` re-ranks under 10 perturbations. See [SCORING_AND_PRIORITISATION.md](SCORING_AND_PRIORITISATION.md).

## 13. Findings generation

`recommendations.build` assembles each deviating control's expected state, observed state (redacted), Microsoft's remediation steps and links, portal links, licence prerequisites, planning labels and caveats. It also builds the group recommendations and "how to assess" next steps for controls that could not be assessed. `presentation.build` combines everything into `report/dashboard.json`, and the redactor processes the whole document.

## 14. Reporting

`exports.build_all` writes the CSV, JSON, XLSX and DOCX exports from `dashboard.json` only. Then the source fingerprint is compared with the one taken before the run. If the source changed, the results are discarded. On success, `pipeline._publish` copies the staging folder into place, writing `run_summary.json` (`status: ok`) last.

## Failure handling and incomplete data

| Situation | Behaviour |
|---|---|
| Invalid classification or labels | request refused; nothing stored |
| Different export under existing labels / workspace busy | refused (HTTP 409) |
| Archive limits, duplicates, unsafe paths, corrupt or encrypted zip, not a ZTA export | run fails with a specific message (HTTP 400 on upload) |
| Fatal schema incompatibility | status `incompatible`; `compatibility.json` kept as diagnostic |
| Reconciliation or baseline validation failure | status `failed` (HTTP 422 on upload, with the check names) |
| Source changed during the run | results discarded, status `failed` |
| Any failure | earlier results in that output folder are **removed**; only diagnostics remain; the API never serves the run; the Assessments page lists it as *Failed* / *Unsupported format* |
| Missing optional sections, unknown fields or values, unvalidated ZTA version | run continues; each item becomes a compatibility warning and a visible limitation |
| Missing per-test logs | run continues; no configuration-object correlation; `logs_absent` warning |
| Tests skipped by ZTA (licence, service not connected, not implemented) | controls become *Not assessed*; listed with ZTA's reasons; never compliant |
| Errors, access refusals, throttling, placeholders | outcome `unable`; *Unable to determine* / *Access limited*; never compliant, never a deviation |
| Missing User inventory | free-text result content withheld from shareable outputs |
| Missing Group or Device inventory | redaction incomplete; disclosed everywhere |
| Tests unknown to the catalogue | preserved with an explicit disposition; version-drift warning |
