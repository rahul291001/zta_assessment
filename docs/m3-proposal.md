# M3 proposal: recognising access and retrieval limitations in failed ZTA results

Status: **APPROVED WITH A NEW EVIDENCE CATEGORY and IMPLEMENTED** (owner, 2026-11-28). Section 8 records what was built and where it differs from this proposal.
Scope: `rules/evidence_quality.json` (evidence-quality rule file) and its tests. No change to the baseline, scoring, correlation, prioritisation or evidence model, unless option B in section 3 is chosen.

## 1. The problem
Today a failed result is a *retrieval error* only if it matches the ZTA 3.1 wording: "Unable to retrieve/query/determine", "Failed to retrieve", "unexpected error", "API error", "insufficient permissions", or an `HTTP/x 4xx/5xx` status line. Other wording falls through to `verified_config`, which makes it a **confirmed** deviation that can enter the Top 10. The review showed this for "Access denied when reading the policy.", "Insufficient privileges to complete the operation.", "Error: Authorization_RequestDenied" and "The request could not be completed (timeout)."

## 2. Which messages are access or retrieval limitations
Two independent signals. Either one is enough.

**A. Retrieval phrase in the verdict.** The verdict is the first line of the result, which is the part that states the outcome. Matching is case-insensitive and word-bounded.

| Category | Pattern (proposed) | Examples |
|---|---|---|
| Access refused | `access (is )?denied`, `insufficient privileges?`, `authorization_requestdenied`, `forbidden`, `(not authori[sz]ed\|unauthori[sz]ed)` **not followed by** `users/apps/devices/access` | "Access denied when reading the policy", "Error: Authorization_RequestDenied" |
| Authentication | `(invalid\|expired) authentication token`, `consent (is )?required` **not followed by** `for` | "Expired authentication token" |
| Throttling / availability | `throttl\w*`, `too many requests`, `service (is )?unavailable` | "Request was throttled (429)" |
| Timeouts (narrow) | `timed out`, `(request\|operation\|call\|query) (timed out\|timeout)` | "The request timed out" |
| Incomplete request | `request (could not be\|was not) completed` | "The request could not be completed" |

**B. Structured error anywhere in the raw result.** An HTTP status line `HTTP/x 4xx/5xx` (already a rule), or a Graph error object `"code": "<Authorization_RequestDenied|Forbidden|Unauthorized|InvalidAuthenticationToken|ExpiredAuthenticationToken|TooManyRequests|ServiceUnavailable|GatewayTimeout>"`.

## 3. Distinguishing them from genuine configuration failures
- Phrases are matched only in the **verdict line** (signal A) or as **structured error syntax** (signal B), never as loose words in tables or descriptions. A genuine failure verdict states a configuration fact ("Guest access is not restricted"); a retrieval failure states that the assessment could not read something.
- Patterns are **multi-word or code-shaped**. "access" alone, "timeout" alone and "unauthorized" before a noun ("Unauthorized users can register applications") do not match.
- **Ambiguous messages** are results where an error phrase appears in the result body but the verdict is a configuration statement, or where only a weak single-word cue is present. Two options:
  - **Option A (recommended, no model change):** classify as the existing basis `weak_evidence`. The outcome becomes `deviation_weak`: low confidence (×0.5), listed in the *unconfirmed* backup section, never in the Top 10, with a review signal naming the matched text.
  - **Option B:** a new basis `ambiguous_retrieval`. This extends the evidence model (docs/evidence-quality.md), so it would need explicit approval. I do not recommend it; option A expresses the same uncertainty with what is already approved.
- **A pass with error wording** already becomes `unable` (D-011). Unchanged.

## 4. How evidence and confidence are preserved
- Raw evidence is untouched; reclassification only changes `evidence_basis` and therefore the outcome.
- Each decision records the rule ID (`EQ-RETRIEVAL-ERROR-2`, `EQ-GRAPH-ERROR-CODE`, `EQ-AMBIGUOUS-RETRIEVAL`) and the exact matched text in `signals`, shown in the Evidence quality view.
- A clear retrieval error becomes `unable`. The control result is "Unable to determine" or "Insufficient evidence", and the test appears under evidence gaps with ZTA's own text, so it is visible and never discarded.
- Ambiguous cases stay deviations but are **unconfirmed** (G2 condition 7), so they cannot appear as confirmed security failures.
- `compatibility.json` gets a counter `tests_reclassified_as_retrieval_limitation`, so a reviewer sees how many results the new rules touched in each run.

## 5. Tests that demonstrate legitimate deviations are not hidden
1. **Positive:** every pattern category with realistic variants, including Graph error JSON and HTTP lines, becomes `retrieval_error`.
2. **Adversarial negatives:** genuine deviations containing near-miss words must stay `verified_config`. Examples: "Guest access is not restricted", "Administrators have access to Self-Service Password Reset", "Access reviews are not configured", "Token protection is not enforced", "Session timeout is set to 24 hours", "Unauthorized users can register applications", "Users can consent to apps from unverified publishers".
3. **Ambiguous:** an error phrase only in the body plus a configuration verdict gives `weak_evidence`, the unconfirmed backup section, and no Top 10 entry.
4. **Reference regression:** every reference dataset must stay **byte-identical**. Measured in advance, read-only: the refined patterns reclassify **0 of 68** evaluated test-tenant results.
5. **Rich synthetic injection:** inject each error variant into a deviating test of the rich synthetic export. Only those tests may move to evidence gaps; every other confirmed deviation and the rest of the Top 10 must stay unchanged.
6. **Pass-with-error** continues to give `unable`.

## 6. Pre-assessment already performed (read-only, no code changed)
- Candidate patterns against all 68 evaluated test-tenant results: **0 newly reclassified**.
- Against the 7 error messages from the review: **7 of 7 recognised**.
- Against 8 genuine-deviation sentences: **0 matched**, after narrowing the timeout pattern. The first draft wrongly matched "Session timeout is set to 24 hours", which is exactly the kind of false hit the adversarial tests are there to catch.

## 7. Decision requested
Approve M3 with option A (recommended), approve with option B, or keep it deferred. Implementation would bump `rules/evidence_quality.json` to 0.2.0 and update the evidence-quality documentation. It would be shown to leave every reference dataset unchanged.

## 8. As implemented (owner decision 2026-11-28, D-035)
- **New basis.** `access_limited`, in place of option A or B. Outcome `unable` (never compliant, never a deviation, never ranked).
- **Ambiguous cases.** `access_limited` with `certainty: "ambiguous"`, giving "unable to determine", as the owner required. Option A (`weak_evidence`) was not used.
- **Ambiguity is detected only from labelled error lines.** Lines such as `Error:`, `Exception:`, `Message:` or `Details:`. Table rows and prose are never matched, and passes are never moved by the ambiguous rule.
- **Timeouts and service unavailability** are not access limitations. They map to the existing `retrieval_error`.
- **Existing ZTA 3.1 rules keep precedence.** HTTP 4xx/5xx lines and "Unable to retrieve ..." remain `retrieval_error`, with the same outcome, so golden expectations are unchanged.
- **Patterns narrowed beyond section 2** after adversarial tests:
  - access denied *by/for/to*;
  - bare insufficient privileges;
  - bare throttling.
- **Result.** 0 test-tenant results and 0 results in any reference dataset changed basis.
- **Tests.** `tests/test_m3_access_limited.py`.
