# Developer guide

**Audience:** developers maintaining or extending Oreta. Commands are PowerShell on Windows 11, the development and validation platform.

---

## 1. Prerequisites and supported environment

| Component | Recorded verified environment | Environment used on 2026-12-02 (this redesign) | Notes |
|---|---|---|---|
| OS | Windows 11 (10.0.26200) | Windows 11 (10.0.26200) | — |
| Python | **3.14.6**, the only version recorded as verified with a passing `oreta validate` (`docs/environment.md`, 2026-11-28) | **3.15.2** (`.venv` on the development machine) | see below |
| Python packages | exactly as pinned in `requirements.lock` | as pinned (`tests/test_environment.py` passed) | — |
| Node.js / npm | 24.18.0 / 11.16.0 | 26.13.1 / 11.20.0 | dashboard build only |
| Browser | current Chromium-based (Edge) | — | — |

**Python versions, stated precisely:**

- `pyproject.toml` declares `requires-python = ">=3.11"`. This is only the **packaging floor**, not a compatibility claim.
- **3.11, 3.12 and 3.13 have not been tested and are not verified.**
- **3.14.6** is the recorded verified environment.
- The 2026-12-02 redesign was tested on **3.15.2**, the only interpreter installed on the development machine at that time. On 3.15.2, the full test suite ran with the results in [TESTING_AND_VALIDATION.md](TESTING_AND_VALIDATION.md). `oreta validate` could **not** be completed because the reference export is not present on that machine. Treat 3.15.2 as tested, not verified, until a full `oreta validate` passes on it.

## 2. Installation

```powershell
git clone <repo-url> oreta
cd oreta
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock      # exact, tested versions
.venv\Scripts\python -m pip install --no-deps -e .

cd dashboard
npm ci                                                         # uses package-lock.json
npm run build                                                  # type-check + build to dashboard/dist
cd ..
```

On machines where PowerShell runs in *constrained language mode*, `npm.ps1` cannot start. Call `cmd /c "npm.cmd ci"` and `cmd /c "npm.cmd run build"` instead.

## 3. Environment setup and reference data

Tenant data is never committed (`data/`, `out/` and `workspaces/` are git-ignored). For the full regression, copy the owner's authorised test-tenant export to:

```
data\test_tenant\ZeroTrustReport.zip      (sha256 06adf3a7fb0ac3fc…, see tests/reference/registry.json)
```

Without it, real-data tests are **skipped** under `pytest`, and `oreta validate` **fails** (by design, L6).

## 4. Dependencies

| Group | Packages (pinned in `requirements.lock`) |
|---|---|
| API | fastapi, starlette, uvicorn, python-multipart, pydantic |
| Reports | openpyxl (XLSX), python-docx (DOCX), lxml |
| Tests | pytest, httpx |
| Dashboard (`dashboard/package.json`) | react 19, react-dom, @tanstack/react-table, tailwindcss 4, vite 8, typescript, oxlint |

The engine core (`pipeline.py` and its stages) uses only the Python standard library. Adding a heavy dependency, a network call or an LLM call is a Gate G5 change.

## 5. Configuration

There are no environment variables for normal operation. Behaviour is controlled by versioned files (see [SYSTEM_ARCHITECTURE.md §4](SYSTEM_ARCHITECTURE.md#4-configuration-versioned-separate-from-code)). The only test-related variable is `ORETA_REQUIRE_REFERENCE_DATA=1`, set by `oreta validate`, which turns missing reference data into failures.

## 6. Running the application

```powershell
.venv\Scripts\python -m oreta run --data-class test_tenant          # default export -> out\
.venv\Scripts\python -m oreta run --input <zip|folder> --data-class synthetic --org "Org" --assessment "Name"
.venv\Scripts\python -m oreta run --input <zip|folder> --data-class customer --org "Org" --assessment "Name" --authorisation-ref "<ref>"
.venv\Scripts\python -m oreta serve [--port 8765]                    # open the printed #session= link
```

For dashboard development with hot reload, run `oreta serve`, then `cd dashboard; npm run dev`. The Vite dev server proxies `/api` to `127.0.0.1:8765`. Because of the Host and Origin checks, use the built dashboard served by `oreta serve` for end-to-end checks.

> **Caution:** a failed run removes the previous results in its output folder (failed-run isolation, M4). Running `oreta validate` without the reference export therefore clears `out\`.

## 7. Running tests

```powershell
.venv\Scripts\python -m pytest -q                 # whole suite (real-data tests skip without the reference export)
.venv\Scripts\python -m pytest -q tests\test_api.py
.venv\Scripts\python -m pytest -q -m "not realdata"
cd dashboard; npm run build; npm run lint         # type-check, build and lint the dashboard
```

## 8. Running validation

```powershell
.venv\Scripts\python -m oreta validate
```

Steps: (1) pipeline run on the default test-tenant export into `out\`; (2) a second run, whose output hash must be identical; (3) the full test suite with `ORETA_REQUIRE_REFERENCE_DATA=1`. Exit code 0 means everything passed.

## 9. Updating the baseline

Since 2026-12-09 the live baseline `baseline/catalogue.json` is changed only through `oreta.baseline_edit`,
normally from the **Baseline** page of the internal website (`oreta serve` → Baseline). Do not hand-edit the file.

1. On the Baseline page choose **Add a control**, **Edit** or **Retire**. Editable: name, goal, expected setting,
   why it matters, importance (tier), security area (`pillar`), products, the ZTA checks (`direct`, `unassessed`,
   `related`, picked by searching their names) and when it applies. The ID never changes.
2. Enter the reason and the approver (product-owner approval, G1/G4), then **Review and save**, then **Confirm and save**.
3. The server validates the whole baseline (IDs, security area, tier, wording free of customer
   specifics, ZTA check IDs, no duplicate deciding sets, and no ZTA check losing its place: a retired control's
   checks are parked under `uncatalogued` with reason code `retired_control`; a parked check added to a control is
   taken off the parked lists). Edits bump the patch version,
   adds and retirements the minor version; the changelog, the control's own `change_log` and `status` record the
   approver, date and reason. The previous version is kept as `baseline/history/catalogue-<version>.json`.
4. Run the full test suite. Reference results will change with the baseline; record the approval with
   `python scripts\update_reference.py --dataset all --reason "<approval reference + what changed>"`.
5. Assessments already analysed keep the version they were made with; analyse them again to apply the change.

**Grouping (0.4.0, owner decision 2026-12-09).** The seven Zero Trust Assessment security areas (Identity, Devices,
Network, Infrastructure, Data, Security Operations, AI) are the only grouping shown anywhere. Each control stores its
area in `pillar`; the D-codes survive only as stable prefixes inside control IDs, and a control's area does not have to
follow its prefix (ORB-D12-05 sits in Infrastructure). `baseline/domains.json` lists the areas and, in
`new_control_prefix`, the prefix a new control in each area receives (Infrastructure D16, AI D17). Structural changes
to that file are made by hand, with approval.

`baseline/author/` is the history of how the approved versions were built. `coverage_v02.py` rebuilds only the frozen
snapshot `baseline/history/catalogue-0.3.0.json` (reading the frozen `history/domains-0.3.0.json`); it never overwrites
the live file. `release_0_4_0.py` applied the approved 0.4.0 change once (Infrastructure and AI opened).

**Several baselines (owner decision 2026-12-09).** `oreta.baselines.Registry` keeps the list in
`baseline/baselines.json` (created on the first change; until then only the Oreta baseline exists). The Oreta
baseline is `baseline/catalogue.json`; every other baseline is `baseline/library/<id>/catalogue.json` with its own
`history/`. On the Baseline page: **New baseline** (empty, or a copy of another), **Rename / describe**, **Copy**,
**Make default**, **Archive** / **Restore**; each needs a reason and an approver and is logged on the baseline. "Delete"
is archive only: an archived baseline is not offered for new assessments but is kept with its history; the default and
the last active baseline cannot be archived. The upload form offers every active baseline (default preselected); the
run records `baseline_name` and `catalogue_version`, and the report and results show which baseline was used. API:
`GET/POST /api/baselines`; the control endpoints take `?baseline=<id>` (GET) or `"baseline"` (POST body).
Tests never touch the real `baseline/` folder: an autouse fixture in `tests/conftest.py` fails any test that does.

## 10. Updating control mappings

Mappings live in each control (`direct`, `related`, `unassessed`, editable on the Baseline page) and in the
catalogue's `uncatalogued` section (`future_ai_domain` is empty since 0.4.0: its checks now sit in the AI controls).
The Baseline page's **Coverage by security area** card lists, per area, Microsoft's checks that are in no control yet.

- Every ZTA test must end up in a control, in `FUT-AI` or in `UNCATALOGUED` with a reason. `coverage.json` flags any test without a home.
- Do not force unrelated tests into controls.
- New controls need at least two tests.
- `scripts/render_catalogue_proposal.py` renders a catalogue proposal for review.

## 11. Extending evidence rules

Edit `rules/evidence_quality.json`:

- add patterns to an existing `text_rules` entry, or add a new rule at the correct precedence (first match wins);
- bump `version` and add a `changelog` entry;
- add positive **and** negative tests (see `tests/test_evidence_rules.py`, `tests/test_m3_access_limited.py`);
- JSON regexes need `\\b`, not `\b`. A test catches control characters.

A new evidence basis also needs a mapping in `catalogue.test_outcome`, a label in `dashboard/src/model.ts` (`BASIS_LABEL`) and documentation. Rule changes can change outcomes on future datasets, so they need explicit owner approval.

## 12. Updating scoring

Scoring is **approved methodology (G2)**. Do not change it without written owner approval.

- Values live in `config/scoring.json`. Bump `version` and record the approval in `status` / `approval_conditions`.
- `tests/test_scoring.py::test_g2_approved_formula_is_unchanged` pins the approved values and must be updated deliberately in the same change.
- Re-run the reference datasets and log the change with `scripts/update_reference.py`.
- Update [SCORING_AND_PRIORITISATION.md](SCORING_AND_PRIORITISATION.md).

By owner decision (2026-12-02), **no scoring value or formula is rendered anywhere in the dashboard (including Technical details) or in the assessment report**. Numerical values exist only in `prioritisation.json` (internal) and the machine-readable exports. Do not reintroduce them in the UI or report.

## 13. Updating correlation

Edit `rules/correlation.json`: `object_rules` (Graph URL → configuration-object key), `object_labels`, `thematic_hypotheses`, `corroboration`. Changes that alter Top 10 composition are Gate G3 changes. Add tests in `tests/test_correlation.py`, bump the version, and log reference updates.

## 14. Modifying report templates

The assessment report is generated in code by `src/oreta/report.py` (python-docx; `exports.executive_report` delegates to it), built only from `dashboard.json`. It is organised per failed ZTA check (`report.ordered_findings`) and must not show internal control IDs (`ORB-…`). When changing it:

- keep the phrases the tests rely on (data-class line, "approved with conditions", "not presented as confirmed security failures", the redaction statement);
- never add scoring values, the formula or the numeric `why_not_top` text (`tests/test_mvp_report.py::test_report_contains_no_scoring_values_or_formula` enforces this);
- keep machine-readable formats stable: append CSV columns at the end; do not rename or remove columns (`TABULAR` in `exports.py`);
- run `tests/test_exports.py`, `tests/test_mvp_report.py`, `tests/test_classification_m5_l3.py`, `tests/test_redaction_limitation_disclosure.py` and the injection tests.

## 15. Modifying the dashboard

- Engine-to-user translation belongs in `dashboard/src/model.ts`. Do not invent new severity thresholds; use engine ranks and flags.
- Every new API call must go through `apiFetch` (session header). Never add CORS or relax the CSP.
- New API endpoints belong behind the existing middleware in `api.py` and must serve only `report/` content or non-sensitive metadata. Add security tests in `tests/test_api.py`.
- Build and lint before committing (`npm run build`, `npm run lint`).
