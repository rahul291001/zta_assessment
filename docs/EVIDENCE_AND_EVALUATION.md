# Evidence and evaluation

**Audience:** analysts and maintainers who need to know how a raw ZTA result becomes a control result.

| Stage | Module | Rules / config | Output |
|---|---|---|---|
| Normalisation | `src/oreta/normalise.py`, `logs.py` | `config/zta_profiles/zta-3.x.json` | `findings_normalised.json`, `log_only_tests.json` |
| Tenant facts | `src/oreta/raw_inventory.py` | — | `raw_inventory.json` (counts only) |
| Evidence classification | `src/oreta/evidence.py` | `rules/evidence_quality.json` (v0.2.0) | `evidence_quality.json` |
| Per-test outcome and control result | `src/oreta/catalogue.py` (`test_outcome`, `assess`) | `baseline/catalogue.json` | `baseline_assessment.json` |
| Completeness, applicability codes, roll-ups | `src/oreta/mapping.py` | — | `baseline_assessment.json` |

The governing principle: **a ZTA "Failed" is not automatically a vulnerability, and a ZTA "Passed" is not automatically a configured control.** Missing or unreadable evidence is never interpreted as compliance.

---

## 1. Evidence normalisation

`normalise_report` turns every record in the report's `Tests` list into one finding:

- The raw record is kept **unaltered**, together with its source file and index. Reconciliation checks this byte for byte, using canonical JSON.
- The original `TestId` and its JSON type are preserved.
- The verdict line, markdown tables, links and Microsoft's remediation actions are parsed out of the result and description text.
- Each finding gets exactly one **evidence state**, derived from the ZTA status and skip code through the schema profile:

| Evidence state | From ZTA | Meaning |
|---|---|---|
| `evaluated_pass` | Passed | the test ran and passed |
| `evaluated_fail` | Failed | the test ran and failed |
| `unable_to_determine` | Investigate, Error | the test ran without a decisive result |
| `not_assessed_licence` | Skipped: `NotLicensed*`, `NoCompatibleLicenseFound` | not run: licence |
| `not_assessed_service_not_connected` | Skipped: `NotConnected*` | not run: service not connected |
| `not_assessed_not_implemented` | Planned, `UnderConstruction` | not run: not implemented by ZTA |
| `not_applicable` | Skipped: `NotApplicable` | not applicable |
| `not_assessed_other` | any other recognised skip | not run |
| `unrecognised_status` | status not in the profile vocabulary | **never** compliant, never an ordinary gap (P3) |

Per-test **logs** (`logs/*/2-Tests/*.md`) supply two more things. Tests that appear only in the logs become `log_only` entries, which are never dropped. The Microsoft Graph resources each test read, with file and line, feed correlation.

## 2. Evidence classification (`evidence_basis`)

For every *evaluated* test (pass, fail, unable), `evidence.assess_finding` decides what the result actually proves. Rules are evaluated top to bottom and the first match wins. Every decision records the rule ID, a note and the matching signals.

| Order | Rule | Applies to | Basis |
|---|---|---|---|
| 1 | `EQ-PLACEHOLDER` | any | `no_evidence_captured`: the result is an unfilled `%Template%` |
| 1 | `EQ-RETRIEVAL-ERROR`, `EQ-HTTP-ERROR` | any | `retrieval_error`: "unable to retrieve", "failed to query", API error, HTTP 4xx/5xx |
| 1 | `EQ-ACCESS-LIMITED`, `EQ-ACCESS-ERROR-CODE` | any | `access_limited` (*clear*): access denied, insufficient privileges, `Authorization_RequestDenied`, invalid/expired token, throttling, structured Graph access error codes |
| 1 | `EQ-RETRIEVAL-LIMIT`, `EQ-SERVICE-ERROR-CODE` | any | `retrieval_error`: timeouts, service unavailable, `ServiceUnavailable` / `GatewayTimeout` / `RequestTimeout` |
| 1 | `EQ-LICENCE-MESSAGE` | fail, unable | `licence_limitation`: the verdict attributes the failure to a missing licence |
| 1 | `EQ-VALUE-NOT-CAPTURED` | fail, unable | `no_value_captured` |
| 1 | `EQ-ACCESS-AMBIGUOUS` | fail, unable | `access_limited` (*ambiguous*): see §4 |
| 1 | `EQ-TARGET-ABSENT` | fail | `weak_evidence`: the targeted object is "not found in tenant" |
| 1 | `EQ-NOT-HYBRID` | pass | `not_applicable_environment`, but **only if** tenant facts do not contradict it (synced users must be 0) |
| 2 | `EQ-FLAGGED-EXTERNAL` | fail | `weak_evidence`: every flagged object is a service principal owned by another organisation, per the raw ServicePrincipal export |
| 3 | `EQ-EMPTY-POPULATION` | pass | `no_objects_in_scope`: the test's object population (from title rules) has a tenant count of 0 |
| 4 | `EQ-DEFAULT` | any | `verified_config`: no limiter detected |

Population rules only make a **pass** vacuous; a failure over an empty population is never discounted. If the population count is unknown, no vacuity is inferred. A pass that uses absence wording but has no population rule is listed in `needs_review` and raises a `population_rule_review` compatibility warning.

**Conflicts.** Pairs of evaluated tests on the same topic (`conflict_topics`) with opposite results are reported in `conflicts` and shown to the reader. They never change a basis.

## 3. Pass/fail evaluation: per-test outcome

`catalogue.test_outcome` combines evidence state and basis:

| Evidence state | Basis | Outcome |
|---|---|---|
| pass | `verified_config` | `compliant_verified` |
| pass | `no_objects_in_scope` | `compliant_vacuous` |
| pass | `not_applicable_environment` | `not_applicable` |
| pass | `retrieval_error`, `access_limited`, `no_evidence_captured`, `no_value_captured` | **`unable`** |
| fail | `verified_config` | `deviation` |
| fail | `weak_evidence` | `deviation_weak` |
| fail | `licence_limitation` | `not_applicable` |
| fail | `retrieval_error`, `access_limited`, `no_evidence_captured`, `no_value_captured` | **`unable`** |
| unable_to_determine | any | `unable` |

A pass whose evidence is an error, placeholder or missing value proves nothing, so it is `unable`, not compliant.

## 4. Access-limited evidence (M3)

Approved by the owner on 2026-11-28 as a distinct evidence category (evidence rules 0.2.0). Before M3, unrecognised permission-error wording fell through to `verified_config` and could become a confirmed deviation.

As implemented in `rules/evidence_quality.json`:

- **Clear** access limitation (`EQ-ACCESS-LIMITED` on the verdict; `EQ-ACCESS-ERROR-CODE` on structured Graph error codes in the raw result) applies to passes, failures and unable results.
- **Ambiguous** access limitation (`EQ-ACCESS-AMBIGUOUS`) applies only to failures and unable results. It fires when a *labelled* `Error:` / `Exception:` / `Message:` / `Details:` line contains an access phrase while the verdict states a configuration result. It is never applied to passes or to table rows.
- Negative look-aheads stop configuration statements such as "access denied *by* policy" from matching.
- `access_limited` always gives the outcome **`unable`**: never compliant, never a deviation, never ranked.
- In the user interface, a control whose result is *Unable to determine* with reason `access_limited` is labelled **"Access limited"**.

`tests/test_m3_access_limited.py` covers positives, 14 genuine-failure negatives, tables and ambiguous cases. It also includes a synthetic injection in which only the injected tests move.

## 5. Control result

`catalogue.assess` decides each control from its **direct** tests that this export evaluated. `catalogue_runtime.resolve` first promotes or demotes tests according to what the export actually evaluated.

| Situation | Control result | Assurance |
|---|---|---|
| no direct test evaluated | **Insufficient evidence** | none |
| ≥1 `deviation` | **Baseline deviation** | confirmed |
| only `deviation_weak` deviations | **Baseline deviation** | low_confidence |
| all direct tests `unable` / N/A | **Unable to determine** | none |
| some compliant, ≥1 unable | **Insufficient evidence** | partial |
| all N/A | **Not applicable** | n/a |
| ≥1 `compliant_verified`, rest compliant | **Baseline compliant** | verified |
| only `compliant_vacuous` | **Baseline compliant** | no_objects_in_scope (unproven) |

**Partial evidence (P4).** `mapping.evidence_completeness` counts how many of the control's mapped deciding tests were actually evaluated. These are the direct tests plus the tests the export did not evaluate; related tests only inform. A *Baseline compliant / verified* control with incomplete evidence is downgraded to assurance **`partial`** and shown as **"Compliant (partial evidence)"** with *n of m applicable tests evaluated*. Full compliance is never claimed on partial evidence. Deviations are never altered by this rule.

### 5.1 Status shown to users

The dashboard translates engine results into the statuses below (`dashboard/src/model.ts → controlStatus`):

| Engine result + assurance / reason | User label |
|---|---|
| Baseline deviation, confirmed | Confirmed deviation |
| Baseline deviation, low_confidence | Unconfirmed deviation |
| Baseline compliant, verified | Compliant |
| Baseline compliant, partial | Compliant (partial evidence) |
| Baseline compliant, no_objects_in_scope | Compliant (unproven) |
| Unable to determine, reason `access_limited` | Access limited |
| Unable to determine, other reasons | Unable to determine |
| Insufficient evidence, assurance none | Not assessed |
| Insufficient evidence, assurance partial | Incomplete evidence |
| Not applicable | Not applicable |

"Not assessed", "Unable to determine" and "Access limited" are drawn in grey or orange and explicitly labelled *not a pass*.

## 6. Applicability and licence-related unknowns

`catalogue.assess` sets `applicability` (Applicable / N/A / Unknown). `mapping.applicability_code` then gives a machine-readable reason:

| Code | When |
|---|---|
| `direct_evidence` | an evaluated test gives direct evidence; no limiter |
| `licence_limitation` | N/A because ZTA attributes the failure to a missing licence |
| `not_applicable_environment` | N/A because of the environment (e.g. not hybrid) |
| `licence` | a deviation whose every deviating test is labelled as needing P1/P2 while ZTA skipped other P1/P2 tests as not licensed. The licence cannot be confirmed from the export, so it carries a `licence_uncertain` caveat and the 0.8 scoring multiplier |
| `weak_evidence` | the deviation rests on weak evidence |
| `retrieval_error` / `access_limited` / `no_evidence_captured` | evaluated but unreadable |
| `licence` / `service_not_connected` / `not_implemented_by_zta` | not assessed; majority reason among the skipped tests, ties broken towards the more binding constraint |
| `not_assessed` | not assessed, reason unknown |

Licence status is **inferred** from ZTA's own skip codes (`tenant_licence_inference`). It is not confirmed from subscribed SKUs, which are not in the export.

## 7. Service connection limitations and "not assessed"

Tests ZTA skipped because a service was not connected (`NotConnected*`) are `not_assessed_service_not_connected`. Licence skips are `not_assessed_licence`, and Planned / UnderConstruction tests are `not_assessed_not_implemented`. None of these produce an outcome. A control whose deciding tests were all skipped is **Insufficient evidence**: shown as *Not assessed*, counted in the "Not assessed" total, listed under assessment limitations, and given a "how to assess" entry that quotes ZTA's own skip reason (`recommendations.gap_next_steps`).

## 8. Not applicable

A control is **Not applicable** only when *all* of its direct tests are not applicable: a not-hybrid pass corroborated by tenant facts, or a failure ZTA attributes to a missing licence. N/A is shown separately and never counted as compliant.

## 9. Why missing evidence is never compliance

An export only shows what the assessment could read. A skipped, errored, throttled or placeholder result says nothing about the actual configuration. If such results counted as compliant, an assessment run with fewer permissions or licences would look more secure. Oreta therefore:

- never maps a non-evaluated test to a compliant outcome;
- maps unreadable passes to `unable`;
- keeps "Not assessed", "Unable to determine" and "Access limited" visible in every view, export and report;
- reports coverage (evaluated controls) separately from deviations, and produces no overall security score.

## 10. Evidence traceability

Every result traces back to its source:

| From | To |
|---|---|
| control result | its direct, related and unassessed test IDs, each with ZTA status, outcome, evidence basis, rule note and redacted observed summary |
| evidence basis | the rule ID and the matching signals (`evidence_quality.json`) |
| finding | `source_file` and `source_index` in the export, with the raw record preserved byte for byte |
| recommendation | each remediation step and link cites the ZTA test it was copied from (`from_test`) |
| correlation group | the Graph resource, log file and line per member test (`test_data_source_evidence.json`) |

Reconciliation (`reconcile.py`) fails the run if any record is lost, duplicated or altered, or if the per-pillar totals differ from the report's own `TestResultSummary`.
