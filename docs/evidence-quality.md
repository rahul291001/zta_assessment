# Evidence-quality rule engine

Module: `src/oreta/evidence.py`. Rules: `rules/evidence_quality.json` (versioned, tenant-independent).
Output: `out/evidence_quality.json`, with one decision per evaluated test plus conflicts and a review list.

## Why it exists
A ZTA "Failed" is not automatically a vulnerability, and a ZTA "Passed" is not automatically proof of a configured control. The engine decides, for each evaluated test, what the result actually proves (its `evidence_basis`). That decision feeds the per-test outcome and the control result (`catalogue.py`).

## Decision order (first match wins)
| Step | Rule | Applies to | Basis | Mechanism |
|---|---|---|---|---|
| 1 | EQ-PLACEHOLDER | any evaluated | no_evidence_captured | verdict is an unfilled `%Template%` |
| 1 | EQ-RETRIEVAL-ERROR | any evaluated | retrieval_error | verdict wording: "Unable to retrieve/query/determine", "Failed to retrieve", "unexpected error", "API error", "insufficient permissions" |
| 1 | EQ-HTTP-ERROR | any evaluated | retrieval_error | raw result contains an HTTP 4xx/5xx status |
| 1 | EQ-ACCESS-LIMITED | any evaluated | access_limited (clear) | verdict: access denied, insufficient privileges to ..., Authorization_RequestDenied, invalid/expired token, caller not authorized, `Unauthorized`/`Forbidden` verdict, request throttled, too many requests (M3) |
| 1 | EQ-ACCESS-ERROR-CODE | any evaluated | access_limited (clear) | raw contains a Graph error object with an access/throttling code |
| 1 | EQ-RETRIEVAL-LIMIT | any evaluated | retrieval_error | verdict: timed out, request timeout, service unavailable, request could not be completed |
| 1 | EQ-SERVICE-ERROR-CODE | any evaluated | retrieval_error | Graph error code ServiceUnavailable / GatewayTimeout / RequestTimeout |
| 1 | EQ-LICENCE-MESSAGE | fail / unable | licence_limitation | verdict says the tenant lacks a licence |
| 1 | EQ-VALUE-NOT-CAPTURED | fail / unable | no_value_captured | "template not found", "value not captured" |
| 1 | EQ-ACCESS-AMBIGUOUS | fail / unable | access_limited (ambiguous) | a labelled `Error:/Exception:/Message:/Details:` line contains an access phrase while the verdict states configuration. Unable to determine; never applied to passes or table rows |
| 1 | EQ-TARGET-ABSENT | fail | weak_evidence | the targeted object is "not found in tenant" |
| 1 | EQ-NOT-HYBRID | pass | not_applicable_environment | "not synchronized to on-premises", "Hybrid Identity Status: False". Skipped if tenant facts contradict it (synced users exist) |
| 2 | EQ-FLAGGED-EXTERNAL | fail | weak_evidence | every object in the result's name column is a service principal owned by another organisation (raw ServicePrincipal export) |
| 3 | EQ-EMPTY-POPULATION | pass | no_objects_in_scope | the test's object population (from title rules) has a tenant count of 0 |
| 4 | EQ-DEFAULT | any | verified_config | no limiter detected |

`access_limited` (M3, owner-approved 2026-11-28) always gives the outcome `unable`: never compliant, never a deviation, never ranked. Rules file version 0.2.0 (see its `changelog`).

## Population scope (step 3)
Wording alone cannot decide vacuity. "No unsafe redirect URIs found" is vacuous for app registrations when the tenant has none, but a real verification for service principals when 205 exist. Each test is therefore scoped to the object family it evaluates (applications, customer-owned service principals, all service principals, externally owned service principals, guests, devices, managed devices, agents). The scope comes from title rules, with explicit overrides that each carry a reason. Rules:
- Only a pass can be vacuous. A failure over an empty population is never discounted.
- If the population's count is unknown (fact missing), no vacuity is inferred. The signal says so.
- A pass that uses absence wording but has no population rule is listed in `needs_review`, not silently trusted.

## Conflicts
Evaluated tests matched by the same `conflict_topics` title patterns but with opposite pass/fail results are reported in `conflicts`, and each member test is tagged. Conflicts never change a basis; they are surfaced for the reader (Evidence quality view).

## Validation
- Golden expectations: the 68 v0.1 hand annotations (`baseline/catalogue.json -> test_annotations`) are reproduced exactly (`test_evidence_engine_reproduces_hand_annotations`), and so are all control results, assurance and applicability.
- Synthetic unit tests cover every rule, including negative cases: contradicting facts, unknown counts, failures over empty populations, wrong object family.
- The rules file is checked for compilable patterns and for control characters, which catch a JSON `\b` written instead of `\\b`.

## Known limits
- Population titles are matched in English, against ZTA 3.1.0 titles. New ZTA test titles fall back to `verified_config` (plus a review signal when absence wording is present). Re-run the title-scope review when the ZTA version changes.
- Populations without a tenant fact (e.g. Application Proxy apps, privileged role assignments by type) are not modelled yet.
