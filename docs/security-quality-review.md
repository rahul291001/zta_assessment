# Oreta MVP: independent technical and security quality review

Date: 2026-11-28 · Scope: commit `0444dde` (all code, rules, config, dashboard, tests) · Status: **findings for owner review; nothing remediated yet.**

Method: code inspection plus read-only experiments (`review_probes.py`, run against the unmodified code in temporary folders only). The working tree was verified unchanged before and after. Every finding below cites the experiment or code location that demonstrates it.

## Summary

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | none |
| High | 4 | H1-H4 |
| Medium | 7 | M1-M7 |
| Low | 7 | L1-L7 |
| Informational | 5 | I1-I5 |

**No Critical finding.**
- The core assessment chain is sound: reconciliation, traceability, determinism, schema handling, zip path-traversal defence and source immutability under normal operation all held under test.
- The High findings concern the **local API surface** (H1, H2), **redaction robustness** (H3) and **export injection** (H4). Each can expose or misuse assessment data in a realistic situation.
- **None of the recommended remediations changes the approved scoring, baseline, correlation rules or prioritisation methodology.** M3 touches the evidence-quality *rule file* and is flagged for your explicit decision.

## High

### H1 - Local API accepts any Host and any Origin (DNS rebinding and cross-site requests)
- **Evidence:** `GET /api/runs/default/dashboard` with `Host: attacker.example:8765` returned **200** and the full dashboard. A `POST /api/runs` with `Origin: https://attacker.example` returned **200** and processed the upload. No Host validation, Origin check or token exists (`src/oreta/api.py`).
- **Effect on a real assessment:** binding to 127.0.0.1 does not stop a malicious web page the analyst visits:
  - **DNS rebinding** makes the attacker's domain resolve to 127.0.0.1, after which the page can read every run's dashboard and exports, including customer workspaces. The data is redacted, but it is still a ranked list of the organisation's security weaknesses.
  - **Cross-site form posts** can push arbitrary zips into the pipeline (see M1, H2).
- **Remediation:**
  - Allow only `Host` values `127.0.0.1:<port>` / `localhost:<port>` (Starlette `TrustedHostMiddleware`).
  - Reject state-changing requests whose `Origin`/`Referer` is not the dashboard's own origin.
  - Add a per-session random token, printed by `oreta serve` and required on `POST`.
  - Keep the localhost-only binding.
- **Changes an approved decision?** No. It strengthens G7 condition 8.

### H2 - Dashboard upload bypasses data-class separation and customer authorisation
- **Evidence:** a run uploaded through the API is recorded as `data_class: "unclassified"`. It is stored in `out/runs/<hash>/`, and the raw zip in `data/uploads/<hash>.zip`, with no authorisation reference and no retention limit. The CLI enforces `--data-class` and `--authorisation-ref` for workspaces; the upload path does not.
- **Effect:** a customer export uploaded through the dashboard skips the control the owner required (customer data only with recorded authorisation). It is kept indefinitely next to test data, outside `workspaces/<class>/`.
- **Remediation:**
  - The upload form and API require data class, organisation and assessment labels, plus an authorisation reference for `customer`, and write into the same `workspaces/<class>/<org>/<assessment>/` structure as the CLI.
  - Uploaded zips are stored inside that workspace (immutable, fingerprinted) instead of a shared `data/uploads/`.
  - Add an explicit, documented deletion command for a workspace.
- **Changes an approved decision?** No. It applies D-031/D-032 to the second entry point.

### H3 - Redaction depends on optional entity exports; names leak when they are absent
- **Evidence:**
  - With the synthetic export's `User` folder removed, the shareable dashboard contains the user's display name ("Synthetic Alice Admin", quoted in a ZTA result). `compatibility.json` gives no warning.
  - `build_redactor` reads only `User` and `ServicePrincipal`. **Device and group names are never redacted**, even when exported, and device names often contain personal names.
- **Effect:** ZTA lets operators limit which entities are exported. On such an export, personal names in result text and tables reach CSV, XLSX, DOCX and the dashboard, which breaks G7 condition 7. Nothing tells the operator.
- **Remediation:**
  1. Extend the term sources to `Device`, `Group` and any other exported entity with `displayName`.
  2. Add structural redaction independent of entity exports: link texts pointing to user, device or group portal blades, and table cells under columns named like *User / Display Name / UPN / Owner / Device*.
  3. Add a compatibility warning `redaction_degraded` when the `User` export is missing.
  4. Add a test that runs the synthetic export without entity folders and asserts no synthetic name appears in any shareable output.
- **Changes an approved decision?** No.

### H4 - Formula injection in XLSX and CSV exports
- **Evidence:**
  - A result value `=HYPERLINK("https://evil.example","Open")` is written by `exports.to_csv` as a quoted cell starting with `=`.
  - openpyxl stores the same string as a **live formula** (`data_type 'f'`, verified).
  - Third-party application names, which an attacker controls by publishing a multi-tenant app, appear in ZTA result text (e.g. the ownerless-app table in 21867). Tenant redaction only covers *customer-owned* apps.
- **Effect:** opening an Oreta export in Excel can execute attacker-chosen formulas: phishing hyperlinks, data exfiltration through `WEBSERVICE`, or historically DDE. A consultancy deliverable would carry the payload.
- **Remediation:** neutralise every text cell that begins with `=`, `+`, `-`, `@`, tab or carriage return. Prefix a `'` in CSV, and set the cell explicitly as a string in XLSX. Add tests for both formats.
- **Changes an approved decision?** No.

## Medium

### M1 - No decompression-bomb or entry-count limit
- **Evidence:** a 205 KB zip expanding to over 200 MB was fully extracted and processed. `_safe_extract` checks paths but not uncompressed size, compression ratio or entry count. The API limits only the *compressed* upload (500 MB).
- **Effect:** a malformed or malicious archive, reachable cross-site per H1, can exhaust disk or memory on the analyst's machine.
- **Remediation:** before extracting, sum `ZipInfo.file_size` and reject above a configurable cap (e.g. 2 GB); reject ratios above ~100:1 per entry and archives over ~200,000 entries; enforce the cap while streaming as well. Report a clear incompatibility error.
- **Changes an approved decision?** No.

### M2 - Duplicate entry names in a zip are resolved silently
- **Evidence:** a zip carrying two different `assessment-output.json` entries at the same path processed with `ok: True`. One copy silently won: test 21787 became "Passed" instead of "Failed".
- **Effect:** a damaged or tampered archive can substitute evidence without notice, so the assessment is based on an unverifiable copy.
- **Remediation:** treat duplicate entry names as a fatal ingestion error, listed in `compatibility.json`.
- **Changes an approved decision?** No.

### M3 - Unrecognised error wording is classified as verified configuration
- **Evidence:** failed results reading "Access denied when reading the policy.", "Insufficient privileges to complete the operation.", "Error: Authorization_RequestDenied" and "The request could not be completed (timeout)." are all classified `verified_config` (rule `EQ-DEFAULT`). They therefore count as **confirmed** deviations and can enter the Top 10.
- **Effect:** on another tenant, or a ZTA version that words retrieval failures differently, permission errors become confirmed security findings. This is a false positive at the top of a client report.
- **Remediation:**
  - Add generic retrieval-failure patterns to `rules/evidence_quality.json` (access denied, insufficient privileges, `Authorization_RequestDenied`, `Forbidden`, timeout or throttling, Graph error codes). These are not tenant-specific.
  - Add a review signal when a failed verdict is very short or has no tables.
  - Re-run every reference dataset to show the effect; the test tenant is expected to be unaffected, and that would be verified.
- **Changes an approved decision?** No change to scoring, baseline or correlation. It **is a change to the evidence-quality rule file** and can change outcomes on future datasets, so it needs your explicit approval.

### M4 - Failed runs can leave plausible-looking outputs behind
- **Evidence:**
  - After a source-integrity failure the run reports "results discarded", yet `prioritisation.json` and `report/dashboard.json` remain on disk. The API lists any folder that has a `run_summary.json` and a dashboard, so it would serve them.
  - More generally, outputs are written file by file into the final folder. A crash mid-run leaves new and old files mixed. Only fatal schema incompatibility clears earlier outputs.
- **Effect:** an analyst could present results from a run whose source changed, or a mix of two runs.
- **Remediation:** write every run into a staging folder and swap it into place atomically only after reconciliation, validation and the integrity check pass. On failure, keep only the diagnostics (`compatibility.json`, `run_summary.json` with `status: failed`), and have the API refuse runs whose status is not `ok`.
- **Changes an approved decision?** No.

### M5 - The default output folder is shared and unclassified
- **Evidence:** `oreta run --input <any export>` without `--org` writes into `out/`, recorded as `data_class: unclassified`. The dashboard's "default" run then shows whichever organisation was processed last, overwriting the test-tenant results.
- **Effect:** test-tenant and customer results can overwrite or be confused with each other in the one place most people look first.
- **Remediation:** require `--data-class` for every run. Keep `out/` only for the default test-tenant input, or route every run to a workspace. Show `unclassified` as a warning in the dashboard.
- **Changes an approved decision?** No.

### M6 - Concurrent uploads share one temporary file
- **Evidence:** every upload streams to `data/uploads/incoming.zip.part` (`api.py`).
- **Effect:** two uploads at once (two browser tabs, or a cross-site post per H1) can interleave bytes. The run ID is the hash of one stream while the file holds another, so results can be attributed to the wrong export.
- **Remediation:** use a unique temporary file per request inside the destination workspace, and verify the hash after the move.
- **Changes an approved decision?** No.

### M7 - Python dependencies are not locked
- **Evidence:** no requirements lock or `*.lock` file exists; `pyproject.toml` uses `>=` ranges only. The dashboard does have `package-lock.json`.
- **Effect:** on another machine, a newer fastapi, starlette, openpyxl or python-docx can change behaviour or output. Starlette already warns about a deprecated test-client dependency. Reproducibility across environments is not guaranteed.
- **Remediation:** add a pinned lock file (e.g. `requirements.lock` with hashes) generated from the working environment, install from it in the README, and test on Python 3.11 (the declared minimum) as well as 3.14.
- **Changes an approved decision?** No.

## Low

| ID | Finding | Evidence | Effect | Remediation | Changes approved decision? |
|---|---|---|---|---|---|
| L1 | Ingestion errors end in Python tracebacks with misleading messages | truncated zip / fake zip: "input must be a folder or a zip file"; report with empty `Tests`: "no ZTA report"; CLI exits with a traceback (`DiscoveryError` not caught in `cmd_run`) | the operator cannot tell a corrupt archive from a wrong file | catch discovery and zip errors; distinct messages ("archive is corrupt", "report has no tests"); write `compatibility.json` | No |
| L2 | Link host validation uses substring matching | `https://attacker.example/entra.microsoft.com/login` passes the portal check; `...?learn.microsoft.com` passes the guidance check | a crafted export can put attacker links labelled as Microsoft guidance into recommendations and the report | parse the URL and compare the exact hostname (or a strict suffix) against an allow-list | No |
| L3 | Exports carry no data-class label; the CSV result column shows "Baseline compliant" for partial-evidence controls | `exports.py` writes no `data_class`; the partial state is only in a separate column | a synthetic or test-tenant report can be mistaken for a customer deliverable; a CSV reader may miss partial evidence | add data class and method status to the DOCX title block, XLSX "about" sheet and CSV metadata; render the CSV result as "Compliant (partial evidence)" | No (presentation of the approved P4 state) |
| L4 | Folder ingestion follows symbolic links | `rglob`, `read_json` and `fingerprint` read link targets | a folder containing links can pull files from outside the export into the assessment | skip or refuse symlinks during discovery and fingerprinting; report them | No |
| L5 | Correlation traceability stops at the Graph resource | `test_data_sources.json` stores resources, not the log file they came from | a reviewer cannot open the exact log line that justified a group | store the log file and line per resource | No |
| L6 | Real-data tests skip silently when `data/test_tenant/` is absent | `pytest.skip` in fixtures | a clean checkout or CI shows green without the test-tenant regression | add a `--require-reference-data` mode (used by `oreta validate`) that fails instead of skipping | No |
| L7 | Folder sources are read in place, not snapshotted | integrity is checked before and after only | a change made and reverted during a run goes undetected | copy folder inputs to a private staging area, fingerprint the copy, process the copy | No |

## Informational

| ID | Note |
|---|---|
| I1 | The local API has no authentication for other local users or processes (by design, G7 condition 8). `/api/docs` is exposed. H1's token would also cover local misuse. |
| I2 | Licence-uncertain deviations can enter the Top 10 (confidence 0.8, approved under G2). Each carries a `licence_uncertain` caveat. Reviewed and consistent with the approved method; no change recommended. |
| I3 | API 400 errors echo local filesystem paths; acceptable locally, but trimming them is recommended. |
| I4 | DOCX and XLSX are excluded from determinism hashes (zip container timestamps); documented in D-021. CSV and JSON are byte-deterministic. |
| I5 | Confirmed strengths: zip path traversal blocked for `../`, absolute, drive-letter, backslash and nested forms (no file escaped); deterministic outputs; reconciliation fail-closed; per-test traceability to source file and index for every prioritised issue; every recommendation URL copied from its cited test; P1-P8 compatibility behaviour; data-class separation in CLI workspaces; an all-skipped assessment yields "Only 0 distinct issues qualify" and a complete report without errors. |

## Review areas mapped to findings

| Area | Result |
|---|---|
| 1 Data isolation | H2, M5 (gaps in the upload and default paths); CLI workspaces sound |
| 2 Ingestion security | traversal sound; M1, M2, L1, L4 |
| 3 Source integrity | sound in normal operation; M4, L7 |
| 4 Traceability | sound per test and recommendation; L5 for correlation |
| 5 Evidence sufficiency | M3 (false confirmed deviations from unrecognised error wording); I2 |
| 6 Dashboard and export consistency | same source dataset, consistent numbers; H4, L3 |
| 7 Error handling and unknown data | P1-P3 sound; L1; all-skipped case sound |
| 8 API and dashboard security | H1, H2, M6, I1, I3; L2 |
| 9 Regression and reproducibility | deterministic and regression-covered; M7, L6 |
| 10 Reuse across organisations and versions | H3 (depends on entity exports), M3 (pattern coverage), L1 (English titles, already in the limitations register) |

## Proposed remediation order (on approval)
1. H1, H2, M6 (API surface).
2. H3 (redaction).
3. H4 (export injection).
4. M4 (atomic runs).
5. M1, M2 (ingestion limits).
6. M5, L3 (classification everywhere).
7. M7, L6 (reproducibility).
8. M3, only if you approve the evidence-rule change.
9. L1, L2, L4, L5, L7.

Each step would be shown to leave all reference datasets unchanged, unless you approve a change.

---

# Remediation record (R1, owner approval 2026-11-28; M3 deferred)

All approved findings were fixed in controlled steps, each with regression tests and a comparison of test-tenant outputs. The fixes were then **independently retested**: a separate script (not the pytest suite) attacked a real `oreta serve` process over HTTP and replayed every original exploit through the real CLI.

## Status per finding

| ID | Fix (commit) | Regression tests | Independent retest | Changes approved decision? |
|---|---|---|---|---|
| H1 | Host allow-list (DNS rebinding); Origin allow-list; Fetch-Metadata check; per-session token in a custom header (constant-time compare, delivered in the URL fragment); CORS preflight refused; CSP / frame / no-store / no-referrer headers; API docs removed (`1b2de20`) | `tests/test_api.py` (host, origin, token, preflight, headers, traversal) | 12/12 PASS: rebinding Host 421, wrong port 421, no or forged token 401, cross-origin POST 403 even with token, same-origin POST without token 401, cross-site fetch 403, preflight 403 | No |
| H2 | uploads require data class, organisation, assessment (+ authorisation ref for customer) and use `workspaces/<class>/<org>/<assessment>/{source,output}`; read-only stored zip; API serves only classified, completed runs (`1b2de20`) | `tests/test_api.py` (7 classification cases, binding, isolation) | 4/4 PASS | No |
| H3 | entity terms (users, sign-in/registration details, devices, groups, apps, agents); structural redaction (object-detail links, identity table columns, GUIDs, e-mail/UPN); fail-safe withholding of ZTA result text when the User export is missing; coverage recorded (`240d617`) | `tests/test_redaction_h3.py` (11) | 3/3 PASS: original exploit no longer leaks; device name redacted; `redaction_degraded` raised | No |
| H4 | CSV `'`-prefix and XLSX explicit string cells (quotePrefix) for every formula-like value (`876d03b`) | `tests/test_export_injection_h4.py` (11 payload variants, end to end) | 2/2 PASS: 0 formula cells | No |
| M1 | entry, declared-size and ratio limits before extraction; streaming size enforcement; no overwrite during extraction (`a1240db`) | `tests/test_archive_limits_m1_m2.py` | PASS: original 200 MB bomb rejected before extraction | No |
| M2 | exact, case-variant and separator-variant duplicate entries rejected (`a1240db`) | same | PASS | No |
| M4 | staging folder + atomic publication; failures leave only diagnostics; destination guard protects non-Oreta folders (`3954779`) | `tests/test_atomic_runs_m4.py` (7) | PASS: failed run over a valid one leaves no servable report | No |
| M5 | `--data-class` mandatory; customer data only in workspaces; shared `out/` only for the default test-tenant export; unclassified warning in the dashboard (`f2a7a19`) | `tests/test_classification_m5_l3.py` | 2/2 PASS | No |
| M6 | unique temporary file per upload, hash re-verified after the move, per-workspace lock (`1b2de20`) | `tests/test_api.py` (concurrency, busy workspace) | 2/2 PASS: 4 concurrent real uploads isolated, no temp files left | No |
| M7 | `requirements.lock` (exact pins), drift test, `docs/environment.md` (`8fcfab4`) | `tests/test_environment.py` | PASS | No |
| L1 | distinct messages for corrupt, encrypted, non-zip, empty and report-less inputs; no CLI tracebacks (`b239f49`) | `tests/test_low_findings.py` | 2/2 PASS | No |
| L2 | https + exact allow-listed hostname, parsed (`b239f49`) | 10 URL variants + end-to-end spoofed links | n/a (unit and end-to-end tests) | No |
| L3 | data class + method status in DOCX, XLSX and `about.csv`; CSV shows "Compliant (partial evidence)" (`f2a7a19`) | `tests/test_classification_m5_l3.py` | n/a | No (presentation of the approved P4 state) |
| L4 | symlinks **and Windows directory junctions** never followed; zip symlink entries not materialised; reported (`b239f49`) | junction test (no admin rights needed); symlink test (skipped without the privilege) | PASS: junction not followed | No |
| L5 | `test_data_source_evidence.json` (log file + line per Graph resource); shown per correlation group; `correlation.json` unchanged (`b239f49`) | `tests/test_low_findings.py` | PASS | No |
| L6 | `oreta validate` makes missing reference data fail instead of skipping (`8fcfab4`) | `tests/test_reference_datasets.py` | n/a | No |
| L7 | folder inputs processed from a private snapshot verified against the original fingerprint (`b239f49`) | snapshot and tamper tests | n/a | No |
| M3 | **deferred**: proposal in `docs/m3-proposal.md` | n/a | n/a | needs separate approval |

Independent retest result: **33/33 checks PASS** (after correcting one faulty check in the retest script itself: an empty string counts as a "substring" of `=+-@`).

## New issue found during remediation and fixed
- **Windows directory junctions were followed** (L4 extension). A junction, which needs no admin rights, inside an export folder pulled files from outside it into discovery and fingerprints. Fixed by treating junctions as links; covered by a regression test and by the independent retest.

## Effect on the test-tenant assessment (original vs current reference outputs)
| Output | Result |
|---|---|
| findings, reconciliation, evidence quality, baseline assessment, coverage, correlation, recommendations, prioritisation | **identical** |
| Top 10, backup, findings, recommendations CSVs | **identical** |
| `compatibility.json` | + `redaction` coverage section (H3) |
| `run_summary.json` | + `status`, `data_class` (M4/M5), new output hashes |
| `baseline_assessment.csv` | the 5 partial-evidence controls labelled "Compliant (partial evidence)" (L3) |
| new: `about.csv`, `test_data_source_evidence.json` | L3, L5 |
| dashboard | + data class, redaction coverage, log evidence per correlation group |

No finding, compliance status, evidence classification, score, correlation or priority changed. Reference-dataset expectations were updated twice, for the new compatibility section and the new L5 output only, each with a logged reason (`tests/reference/CHANGELOG.md`).

## Residual risks (accepted or open)
- **Plain-text group or device names without an entity export.** If the User export is present but the Group (or Device) export is absent, group or device names written as plain text in a result cannot be matched by term. Links and table columns are still redacted structurally. The test tenant has no Group export (coverage shows `Group: null`). Option: withhold result text whenever a Group or Device count is non-zero but its export is missing. This would withhold the test tenant's result text, so it is not done without the owner's decision (R1-residual).
- Folder-symlink behaviour is tested only where the OS permits creating symlinks; the junction case is tested on Windows.
- Only Python 3.14.6 is verified; 3.11-3.13 are not tested (`docs/environment.md`).
- M3 (unrecognised retrieval-error wording): approved and implemented after this record; see the owner decisions below.

Tests: 140 → **283 passed** (1 skipped: OS privilege). `oreta validate`: exit 0.

## Owner decisions after the remediation record (2026-11-28)
| Item | Decision | Implementation evidence |
|---|---|---|
| M3 | Approved with a distinct `access_limited` evidence category | Evidence rules 0.2.0 (D-035). `tests/test_m3_access_limited.py`: positives; 14 genuine-failure negatives; tables; ambiguous cases → unable; rich synthetic injection (only injected tests move, never ranked, raw text and log evidence preserved). Test tenant and all reference datasets: 0 basis changes |
| R1-residual (group/device free text) | Deferred; disclosure mandatory | `redaction_incomplete` warning, dashboard banner, and the redaction statement in `about.csv`, XLSX and DOCX; `coverage.complete = false` (D-036). `tests/test_redaction_limitation_disclosure.py` |
| MVP | Complete within its current defined scope | D-037. R1 complete and retested; M3 implemented; redaction limitation deferred and disclosed; licensed/customer validation pending; production readiness not established |
| Environment | Only Python 3.14 verified | `docs/environment.md` corrected |

The suite after these changes: 360 passed, 1 skipped (OS privilege); `oreta validate` exit 0. Test-tenant findings, compliance, evidence bases, scores, correlation and priorities are byte-identical to the R1 state.
