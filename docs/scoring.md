# Prioritisation methodology (v1.0.0, Gate G2 approved with conditions)

Status: **APPROVED WITH CONDITIONS** (Gate G2, owner decision 2026-11-28; conditions recorded in `config/scoring.json`). Version 1.0.0. The pipeline writes `out/prioritisation.json`.

## 1. What gets ranked (population)

| Bucket | Contents | Ranked? |
|---|---|---|
| Top 10 | Highest-priority issues with at least one **confirmed** baseline deviation | Yes |
| Additional findings (backup) | All other issues containing a baseline deviation, in priority order, each with a written reason for missing the Top 10 | Yes |
| Evidence gaps: unable | Evaluated tests whose evidence is a retrieval error, placeholder or missing value | No |
| Evidence gaps: not assessed | Tests ZTA skipped (licence, service not connected, not implemented) | No |
| Not applicable | Not-hybrid passes, licence-limited failures | No |
| Compliant (verified) | Passes over real, existing configuration | No |
| Compliant (unproven) | Passes over an empty population (no objects in scope) | No |
| Outside baseline | FUT-AI and deliberately uncatalogued tests | No |

Every ZTA test (359 report + log-only) receives exactly one disposition, and the run checks that the dispositions reconcile to the total (`buckets.reconciles`). Evidence gaps and compliant items stay visible, but they are never presented as vulnerabilities.

**Unit of ranking: the issue, not the test.** An issue is a deviating control or, after correlation (Gate G3), a group of deviating controls that share a root cause. Tests never compete with each other directly. This prevents a control with six failing tests from crowding out six distinct problems.

## 2. Control priority

```
priority = severity x confidence
severity = 0.40 x zta_risk + 0.35 x baseline_tier + 0.25 x degree_of_deviation
confidence = assurance_multiplier x applicability_multiplier
```

| Factor | Scale | Source | Why it is in |
|---|---|---|---|
| zta_risk | High 1.0 / Medium 0.6 / Low 0.3 (max over deviating direct tests) | `TestRisk` | Microsoft's own risk rating of the weakness |
| baseline_tier | mandatory 1.0 / recommended 0.6 / advanced 0.3 | catalogue tier | How fundamental the control is to Zero Trust. This replaces a separate "fundamental control" flag, so the same idea is not counted twice |
| degree_of_deviation | deviating / (deviating + verified-compliant) direct tests | test outcomes | Separates a control that is entirely absent from one that is partly in place. Vacuous, N/A and unable tests are excluded so they cannot dilute the ratio |
| assurance multiplier | confirmed 1.0 / low_confidence 0.5 | evidence engine | A deviation resting on weak evidence must not outrank a proven one |
| applicability multiplier | licence-unknown 0.8 / otherwise 1.0 | mapping engine | The feature may be unavailable under the tenant's licence; the export cannot confirm this |

Low confidence is applied once, through assurance. It is not applied a second time through applicability.

## 3. Deliberately NOT scored
- **ZTA "impact" (`TestImpact`).** The ZTA report labels this field **"User Impact"**, meaning the disruption that remediation causes to users. It is not the severity of the weakness. Using it as a severity factor would rank items higher because they are harder on users. It is shown next to each issue for remediation planning. *This departs from the candidate list in the project brief and needs your explicit confirmation.*
- **ZTA implementation cost (`TestImplementationCost`, "Implementation Effort").** Shown for planning, not scored.
- **Exposure / exploitability.** ZTA output does not consistently report affected-object counts, internet exposure or exploit availability. The factor is unscored for every item rather than guessed for some. If a later export supports it for all ranked items, it can be added as a fourth severity factor with its own weight (G2 again).

## 4. Issue priority (no double counting)
```
issue priority = p1 + beta x (p2 + decay x p3 + decay^2 x p4 + ...)     beta = 0.15, decay = 0.5
```
`p1` is the highest member priority. A root cause with several deviating controls ranks above any single member, but never above 1.3 x its strongest member. Adding more symptoms of the same cause cannot inflate it into the Top 10. Correlation groups that change Top 10 composition go through Gate G3.

## 5. Ordering, ties and eligibility
- Sort order: priority descending, then tier (mandatory first), then ZTA risk, then ID. Fully deterministic.
- Ties are declared. A backup item with the same priority as a Top 10 item is marked `tied_with_top` and reads "Treat as equal priority", never "below the cut-off".
- **Top 10 eligibility** requires at least one confirmed deviation. Weak-evidence-only issues go to the backup list with that reason.
- **No padding.** If fewer than 10 issues qualify, the output says "Only N distinct issues qualify; the list is not padded".
- **Backup sections** (G2 condition 7). The backup list holds confirmed deviations first, in priority order, then a separately labelled `unconfirmed_weak_evidence` section. An unconfirmed deviation is never positioned among confirmed security failures, even if its priority is higher. Every issue carries `evidence_status` (confirmed | unconfirmed).
- **Primary view** (G3). The correlated ranking is primary. The per-control ranking stays available as the "individual controls" view, and every grouped issue lists the findings of each member control (`control_tests`).

## 6. Explainability
Each ranked issue carries:
- per-control factor values and their sources;
- the weights used and the weighted contributions, which sum to severity;
- the confidence components;
- the deviating ZTA test IDs;
- remediation-planning data (user impact, effort);
- for backup items, the reason the issue missed the Top 10, including the factor with the largest shortfall against #10.

## 7. Sensitivity test (runs on every pipeline run)
Each severity weight is perturbed by ±25% (then renormalised), and the low-confidence and licence multipliers by ±0.1. For each variant the output records:
- the Jaccard overlap of the Top 10 with the baseline ranking;
- which items entered and which left the Top 10;
- the count of rank changes.

It also reports `always_in_top` (items that stay in the Top 10 under every variant) and `boundary_items` (items that move in or out under at least one variant).

## 8. G2 decision (owner, 2026-11-28): approved with conditions
1. Use the 0.40 ZTA risk + 0.35 control tier + 0.25 degree of deviation formula.
2. Keep evidence confidence separate from the underlying security severity. Severity and confidence are reported separately in every breakdown, export and in the executive report.
3. Exclude ZTA User Impact and Implementation Effort from severity.
4. Keep exposure and exploitability unscored unless reliable assessment evidence becomes available.
5. Make every score explainable and reproducible.
6. Preserve the distinction between confirmed deviations, insufficient evidence, not applicable and unable to determine.
7. Do not rank unconfirmed deviations as confirmed security failures (section 5, backup sections).

`tests/test_scoring.py::test_g2_approved_formula_is_unchanged` fails if any approved value drifts.

## 9. Known limitations
- Tier values come from the approved catalogue v0.2. Tier changes move rankings; the sensitivity report shows how much.
- ZTA risk has only three levels and tier has three, so ties are common. They are surfaced rather than hidden.
- On tenants where most controls are licence-uncertain, the 0.8 multiplier shifts the ranking towards controls that need no premium licence. This is intentional: it ranks what can be confirmed first.
