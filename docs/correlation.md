# Correlation engine (v1.0.0, Gate G3 approved with conditions)

Module: `src/oreta/correlation.py`. Rules: `rules/correlation.json`. Output: `out/correlation.json`.

Correlation never groups findings by domain alone. Every group says why its members belong together and how strong that link is.

## Three kinds of link

| Kind | Label | Evidence required | Affects scoring? |
|---|---|---|---|
| Shared configuration object | `evidenced_shared_configuration` | Deviating tests in **different controls** read the same Microsoft Graph configuration object, per the ZTA per-test logs (`out/test_data_sources.json`) | Yes: scored as **one issue** (pending G3) |
| Thematic hypothesis | `potential_common_weakness` | ≥2 member tests deviate; the members sit on different objects, so no common cause is evidenced | No: context only |
| Corroboration | `corroboration` | One test's evidence rows independently report another control's weakness | No merge. A control whose *entire* deviation is corroboration of other ranked controls is not ranked independently |

### Why the configuration object is a sound technical link
ZTA logs every Graph read a test makes. When, say, seven failing tests all read `policies/authorizationPolicy`, the deviations are settings on that one policy object (default user role permissions, guest settings, self-service settings). They are changed on one administrative surface and in one change. Presenting them as one remediation workstream is technically grounded.

The *root cause* is a different claim: "the defaults were never reviewed" is plausible but not proven by the export. So `root_cause_status` stays `potential`.

Inventory reads (`users`, `servicePrincipals`, `subscribedSkus`, `directory/recommendations`, ...) do not count as a configuration link: two tests that both list users share no setting.

### Overlap rule
A control can belong to only one scored group. Larger evidenced groups claim their controls first; a group left with fewer than two unclaimed controls is not scored. It remains visible in `groups`.

### Redundancy (no double counting)
If every deviating test of a control is a corroboration source, and every evidence row of that source maps to another deviating control, the control's deviation adds no new weakness. It stays in the backup list with the reason, so nothing is dropped, but it cannot take a Top 10 slot.

Example: ORB-D10-01 "Entra recommendations addressed" fails only because of two recommendations. Those two are the GA count (ORB-D03-03) and user consent (ORB-D06-01).

## Validation
- Unit tests on synthetic data cover: object normalisation (inventory reads excluded), the two-control minimum, one scoring group per control, thematic groups never scored, and redundancy only when *all* rows are explained.
- Real data:
  - three evidenced groups (authorization policy: 7 controls; authentication methods policy: 3; device registration policy: 2);
  - one redundant control (ORB-D10-01);
  - the grouped ranking still accounts for every deviating control, and all 362 tests reconcile.
