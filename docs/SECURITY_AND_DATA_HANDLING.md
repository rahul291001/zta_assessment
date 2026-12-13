# Security and data handling

**Audience:** security reviewers, operators and maintainers. Every protection below is implemented in the code referenced and covered by the tests listed. The protections came from the independent review R1 (`docs/security-quality-review.md`, retested 2026-11-28) and were kept intact by the MVP redesign of 2026-12-02.

> Oreta is a **local, single-user prototype**. It is not production-ready, has no user accounts, and must not be exposed on a network.

---

## 1. Operating model

- **Offline.** Oreta reads one ZTA export from disk and writes results to disk. At runtime it makes no network calls, never connects to a tenant, never calls Microsoft APIs and changes nothing in any tenant.
- **No AI-generated findings.** All findings, explanations and recommendations are assembled deterministically from the export and the versioned catalogue and rules.

## 2. Local dashboard access restrictions (`src/oreta/api.py`, `cli.py`)

| Protection | Implementation | Test |
|---|---|---|
| Localhost binding | `oreta serve` refuses any `--host` other than `127.0.0.1` / `localhost`; uvicorn binds to `127.0.0.1` | — |
| **Host validation** (DNS rebinding) | only `127.0.0.1:<port>` and `localhost:<port>`; anything else → **421** | `test_dns_rebinding_host_rejected` (5 variants) |
| **Origin validation** | an `Origin` header must be the dashboard's own origin; otherwise → **403**, even with a valid token | `test_cross_origin_rejected_even_with_token` |
| Fetch-Metadata | `/api/*` requests with `Sec-Fetch-Site` other than `same-origin` / `none` → **403** | `test_cross_site_fetch_metadata_rejected` |
| CORS | preflight (`OPTIONS`) refused; no CORS headers are ever sent | `test_cors_preflight_refused_and_no_cors_headers` |
| **Session token** | a random 32-byte token per server start; every `/api/*` call except `/api/health` must send it in `X-Oreta-Session`; constant-time comparison (`hmac.compare_digest`); missing or wrong → **401** | `test_missing_or_wrong_session_token_rejected` |
| Token delivery | printed once as a URL **fragment** (`#session=…`), which browsers never send to servers or in referrers. The dashboard moves it to `sessionStorage` and removes it from the address bar (`dashboard/src/api.ts`) | — |
| Security headers | `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'`, `frame-ancestors 'none'`, …), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, COOP/CORP same-origin; `Cache-Control: no-store` on the API | `test_security_headers_and_no_docs` |
| No API docs | OpenAPI / docs endpoints disabled | same |
| Only the redacted layer is served | the API serves only `<run>/report/dashboard.json` and `<run>/report/exports/*`. Export names are resolved and must stay inside the exports folder; run IDs must match a strict pattern | `test_traversal_and_internal_outputs_not_served` |

**`GET /api/assessments`** (added 2026-12-02 for the Assessments page) sits behind the same middleware and token. It returns operator labels (organisation, assessment), data class, processing status and a small redacted overview read from `report/dashboard.json`. It does **not** return the authorisation reference (only `authorisation_recorded: true/false`), internal error text, file paths or any internal output. Failed runs are listed with a generic status message and are never served. Covered by `test_assessments_list_labels_status_and_no_secrets`.

**`GET /api/runs/{id}/report`** (added 2026-12-02) generates the assessment report in memory from the run's redacted `dashboard.json`, for completed runs only (`_run_dir`). It writes nothing to disk and sits behind the same guard. Covered by `test_generate_report_on_demand_is_guarded_and_writes_nothing`.

## 3. Upload validation and data-class separation

| Rule | Where | Test |
|---|---|---|
| Every run declares a data class: `test_tenant`, `synthetic` or `customer` | `cli.py` (`--data-class` required), `api.py` upload, `workspace.check_data_class` | `test_upload_requires_same_classification_as_cli`, `test_classification_m5_l3.py` |
| **Customer data needs an authorisation reference** (data owner's approval, at least 3 characters) | `workspace.check_data_class` | same |
| Customer data only ever goes into its own workspace; the shared `out/` folder only holds the default test-tenant export | `cli._out_dir` | `test_classification_m5_l3.py` |
| Organisation and assessment labels: 1–64 letters, digits, space, dot, dash or underscore, starting with a letter or digit (blocks `../` and similar) | `workspace.LABEL` / `slug` | `test_upload_requires_same_classification_as_cli` |
| Upload size limit 500 MB (streamed, checked while receiving) | `api.MAX_UPLOAD_BYTES` | — |
| Every shareable output states its data class; non-customer reports say "not a customer deliverable" | `exports.py` | `test_exports_carry_data_class_and_method_status` |

The New Assessment page applies the same rules client-side for early feedback. The server remains authoritative.

## 4. Workspace isolation

```
workspaces/<data class>/<organisation>/<assessment>/
    metadata.json      data class, labels, authorisation reference, source name and fingerprint
    source/<hash>.zip  read-only copy of the uploaded export
    output/            internal results (raw tenant data: never share)
        report/        redacted, shareable layer (dashboard.json, exports/)
```

- Test-tenant, synthetic and customer data are physically separated by the first folder level.
- **One export per workspace.** Re-running the same export refreshes it. A *different* export under the same labels is refused (HTTP 409 / CLI error) (`workspace.bind`).
- The stored source zip is made read-only and its hash is re-verified after the copy.
- The source export is **immutable**: it is fingerprinted before and after each run, and any change discards the results (`pipeline._run`). Outputs can never be written inside a source folder (`workspace.assert_outside`).
- `data/`, `out/` and `workspaces/` are git-ignored. `tests/test_no_tenant_data_committed.py` scans tracked files for the reference tenant's identifiers.

## 5. Archive safety (`src/oreta/discovery.py`)

| Protection | Limit / behaviour | Test |
|---|---|---|
| **ZIP bomb**: total expanded size | 2 GiB, checked from headers **before** extraction and again while streaming (headers can lie) | `test_archive_limits_m1_m2.py` |
| ZIP bomb: entry count | 200,000 | same |
| ZIP bomb: compression ratio | 250:1 per entry (entries ≥ 1 MiB) | same |
| **Duplicate archive entries** | exact, case-variant and separator-variant duplicates are rejected; extraction never overwrites a file | same |
| Path traversal | any entry resolving outside the extraction folder is rejected (`../`, absolute, drive-letter and backslash forms, per the R1 review) | `test_discovery_reconcile.py::test_zip_path_traversal_rejected` |
| Corrupt, truncated, encrypted, non-zip or empty inputs | rejected with a distinct message, no traceback | `test_low_findings.py` |
| Report located by content | the report is the JSON with a non-empty test list carrying test IDs; file names are not trusted. Several *different* candidate reports → rejected | `test_discovery_reconcile.py` |

## 6. Symlink and junction handling (`src/oreta/fsutil.py`)

- Symbolic links **and Windows directory junctions** are never followed during discovery, fingerprinting or snapshotting. Junctions need no admin rights to create, and were found to be followed during the R1 retest, which is why they are covered.
- Symlink entries inside zips are never materialised.
- Folder inputs are processed from a **private snapshot**, verified against the original fingerprint (L7).
- Skipped links are reported (`symlinks_skipped` compatibility warning).
- Tests: junction test (no privilege needed); the symlink test is skipped where the OS does not permit creating symlinks.

## 7. CSV/XLSX formula injection protection (`src/oreta/exports.py`)

- Any text value starting with `=`, `+`, `-`, `@`, tab or carriage return, including their full-width forms and after leading whitespace, is treated as formula-like.
- **CSV:** such values are prefixed with `'`.
- **XLSX:** every text value is written as an explicit string cell. Formula-like values also get `quotePrefix`, so they stay literal when edited.
- Test: `tests/test_export_injection_h4.py` (11 payload variants, end to end, 0 formula cells).

## 8. Redaction (`src/oreta/redact.py`)

Shareable outputs (`report/dashboard.json`, all exports, the executive report) pass through the redactor. Internal outputs are not redacted and never leave the machine through the API.

| Layer | Covers |
|---|---|
| Entity terms | tenant name and ID, account, domains; user names and UPNs; sign-in / registration names; device, group, application, agent names; customer-owned service principals, read from every identity export present. Replaced by stable tokens such as `[user-1]` and `[group-2]`. The term map lives in memory only |
| Structural (no export needed) | portal links to user, device and group detail blades; cells under identity columns of markdown tables; object GUIDs; e-mail addresses and UPNs; `*.onmicrosoft.com` names |
| Fail-safe | if the **User** export is missing although the tenant has users, free-text ZTA result content is **withheld** from shareable outputs (`redaction_degraded`) |

Matching is word-bounded. Single all-lowercase display names are skipped because they identify nobody and would corrupt ordinary prose.

### 8.1 Incomplete redaction limitation (deferred by the owner, 2026-11-28)

When the export has a User inventory but **no Group or Device inventory**, group or device names written as **plain text** inside ZTA results cannot be matched by term and **may remain unredacted**. Portal links and identity table columns are still redacted structurally. **Complete redaction is not claimed.** The limitation is disclosed wherever it applies:

- `compatibility.json` warning `redaction_incomplete`; `redaction_coverage.complete = false`;
- the redaction statement in `dashboard.json`, `about.csv`, the XLSX *about* sheet and the executive report: "LIMITATION: … Redaction is not complete; review before sharing.";
- the dashboard: an assessment limitation on the Dashboard and Results pages, a note on every finding page, and a warning beside the *Generate Assessment Report* button.

The reference test tenant is affected (it has no Group inventory). Tests: `tests/test_redaction_limitation_disclosure.py`, `tests/test_redaction_h3.py`.

## 9. Failed-run isolation (`src/oreta/pipeline.py`, M4)

- Every run is written into a private **staging folder** and published only after reconciliation, baseline validation and the source-integrity check pass.
- Publication copies files rather than renaming them (renames fail on managed Windows machines while antivirus scans new files). `run_summary.json` is removed first and copied last, so an interrupted publication never reads as a valid run.
- On failure, earlier results in the destination are **removed** and only diagnostics remain (`run_summary.json` with `status: failed` or `incompatible`, plus `compatibility.json` when available).
- The API serves a run only if `run_summary.status == "ok"` and its report exists.
- The destination must be new, empty or an Oreta output folder, so an unrelated folder is never overwritten.
- Test: `tests/test_atomic_runs_m4.py`.

Practical consequence: running `oreta validate` or `oreta run` when the input is missing **deletes the previous results in that output folder**. This is intended, because a failed run must never look like a valid one.

## 10. Concurrent upload protection (M6)

- Each upload streams to a **unique** temporary file (`workspaces/.incoming/<uuid>.part`), which is removed afterwards.
- An exclusive per-workspace lock (`.lock`, created with `O_EXCL`) refuses a second concurrent run into the same workspace (HTTP 409 "busy"). The Assessments page shows such a workspace as *Processing*.
- The stored copy's hash is re-verified against the received bytes.
- Tests: `test_concurrent_uploads_unique_temp_files_and_isolation` (4 parallel uploads), `test_busy_workspace_refused`.

## 11. Link safety in recommendations (L2)

Only `https` links with an **exact** allow-listed host are kept: `learn.microsoft.com` for guidance; Entra, Azure, Intune, admin, security, Purview and compliance portals for "where to configure". Object-specific links (containing GUIDs or redactable names) are dropped. Every link is copied from the export and cites its test.

## 12. Dependency pinning (M7)

- Python packages are pinned exactly in `requirements.lock`. `tests/test_environment.py` fails if installed versions drift.
- Dashboard packages are locked in `dashboard/package-lock.json` (`npm ci`).
- No runtime network dependencies.

## 13. Security limitations

- Local prototype: there is no authentication against other local users or processes beyond the per-session token. Do not run it on a shared machine or expose the port.
- The session token lives in the tab's `sessionStorage` until the tab closes, and a new one is issued on every server start.
- Redaction is incomplete when Group or Device inventories are missing (§8.1). Always review shareable outputs before distribution.
- Internal outputs (`workspaces/**/output/*.json`, `out/*.json`) contain raw tenant data. Protect them with normal file-system controls. Oreta has no workspace deletion command; delete a workspace folder manually when it is no longer needed.
- Evidence rules recognise retrieval and access-error wording through versioned patterns (M3). Wording outside those patterns could still be classified as configuration (limitation L11).
- Only the environments listed in [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md) have been tested.
