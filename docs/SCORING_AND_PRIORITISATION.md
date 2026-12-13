# Scoring and prioritisation

**Audience:** technical reviewers, supervisors and future maintainers. Normal users do not need this document: the dashboard shows findings in priority order and in plain language, and never shows the numbers described here.

| Item | Value |
|---|---|
| Implementation | `src/oreta/scoring.py` |
| Configuration | `config/scoring.json`, version **1.0.0** |
| Approval | Gate G2: *approved with conditions* by the product owner, 2026-11-28 (conditions are listed in `config/scoring.json` → `approval_conditions`) |
| Output | `prioritisation.json` (internal), and the `prioritisation` section of `report/dashboard.json` (redacted) |
| Guard test | `tests/test_scoring.py::test_g2_approved_formula_is_unchanged` fails if any approved value changes |

> The MVP redesign of 2026-12-02 did **not** change the scoring method, its configuration or its output. By owner decision (2026-12-02), the scoring calculation was **removed from every user-facing surface**: the dashboard, including Technical details, and the assessment report. It remains in `prioritisation.json` and the machine-readable exports (see [§10](#10-where-scores-are-shown)). This document is now the only human-readable description of the calculation. On the four synthetic reference datasets, `prioritisation.json` is byte-identical before and after the redesign (see [TESTING_AND_VALIDATION.md](TESTING_AND_VALIDATION.md)).

---

## 1. Purpose

A Zero Trust Assessment export typically produces dozens of failed checks. Oreta must say which ones to fix first, in a way that is:

- **deterministic**: the same export always gives the same order;
- **explainable**: every position can be traced to named inputs and weights;
- **evidence-aware**: a deviation that rests on weak evidence must not outrank a proven one;
- **honest about ties and gaps**: no padding of the Top 10, no hidden ties, no ranking of unassessed controls.

The score is an **ordering device**, not a measure of security posture. Oreta deliberately produces no overall security score.

## 2. What is ranked

Only **issues that contain a baseline deviation** are ranked. An *issue* is either:

- a single deviating control; or
- a group of deviating controls that read the **same Microsoft Graph configuration object** (an evidenced correlation group, see [CORRELATION_AND_FINDINGS.md](CORRELATION_AND_FINDINGS.md)).

Tests never compete with each other directly, so a control with six failing tests cannot crowd out six distinct problems.

Everything else receives a separate, reconcilable **disposition** (`scoring.buckets`). Every ZTA test, including log-only tests, ends up in exactly one bucket, and the run checks that the buckets add up to the total:

| Disposition | Meaning | Ranked? |
|---|---|---|
| `top_issue` | belongs to a Top 10 issue | yes |
| `backup_issue` | belongs to an issue on the additional (backup) list | yes |
| `compliant_verified` | passed on verified configuration | no |
| `compliant_unproven` | passed only because nothing was in scope | no |
| `not_applicable` | not applicable to the environment or licence | no |
| `evidence_gap_unable` | evaluated, but the result proves nothing (error, access refused, placeholder) | no |
| `evidence_gap_not_assessed` | ZTA skipped the test (licence, service not connected, not implemented) | no |
| `outside_baseline` | parked in FUT-AI or deliberately uncatalogued | no |
| `unmapped_evaluated_new_test` / `evidence_gap_unmapped` | unknown to the catalogue (newer ZTA version) | no |
| `unrecognised_status` | ZTA status not in the schema profile | no |

## 3. Control priority

```
priority   = severity × confidence
severity   = 0.40 × zta_risk + 0.35 × baseline_tier + 0.25 × degree_of_deviation
confidence = assurance_multiplier × applicability_multiplier
```

### 3.1 Severity factors

| Factor | Weight | Scale | Source (code: `control_factors`) |
|---|---|---|---|
| ZTA risk | **0.40** | High 1.0 · Medium 0.6 · Low 0.3 | the highest `TestRisk` among the control's **deviating direct** tests. An unrecognised risk value stays unknown (`missing_factors`) and is never guessed |
| Control tier | **0.35** | mandatory 1.0 · recommended 0.6 · advanced 0.3 | the control's tier in the baseline catalogue |
| Degree of deviation | **0.25** | 0–1 | deviating ÷ (deviating + verified-compliant) direct tests. Vacuous passes, N/A and unable tests are excluded, so they cannot dilute the ratio |

The weights sum to 1.0, so severity lies between 0 and 1.

### 3.2 Confidence multipliers

| Multiplier | Value | Applied when |
|---|---|---|
| Assurance: confirmed | 1.0 | at least one deviating direct test rests on verified configuration |
| Assurance: low confidence | **0.5** | the deviation rests only on weak evidence (`deviation_weak`) |
| Applicability: licence | **0.8** | every deviating test is labelled by ZTA as needing Entra ID P1/P2 while ZTA skipped other P1/P2 tests as not licensed, so the feature may be unavailable (`applicability_reason_code = licence`) |
| Applicability: otherwise | 1.0 | — |

Low confidence is applied once, through assurance. It is not applied a second time through applicability.

### 3.3 Worked example (reference test-tenant run)

Control `ORB-D01-01` (recommended tier), one deviating direct test (21787, ZTA risk High), confirmed, direct evidence:

```
severity   = 0.40 × 1.0 + 0.35 × 0.6 + 0.25 × 1.0 = 0.40 + 0.21 + 0.25 = 0.86
confidence = 1.0 × 1.0 = 1.0
priority   = 0.86
```

Every ranked control carries this breakdown (`factors`, `weights`, `contributions`, `confidence`) in `prioritisation.json` and in the technical view.

## 4. Issue priority and aggregation

```
issue priority = p1 + β × (p2 + d × p3 + d² × p4 + …)      β = 0.15, d (decay) = 0.5
```

`p1` is the highest member priority; the others follow in descending order. Consequences:

- A group of controls on one configuration object ranks above any single member.
- Because the geometric series is bounded, an issue can never exceed **1.3 ×** its strongest member (1 + 0.15 × 2). Adding more symptoms of the same cause cannot inflate an issue into the Top 10.

`tests/test_scoring.py::test_aggregate_diminishing_returns` checks the bound.

## 5. Ordering, eligibility and ties

| Rule | Implementation |
|---|---|
| Sort order | priority descending, then tier (mandatory first), then highest ZTA risk, then issue ID. Fully deterministic |
| **Top 10 eligibility** | `top_eligibility.requires_confirmed_deviation = true`: an issue must contain at least one *confirmed* deviation. Issues whose controls are all *redundant* (fully explained by a corroborating test, see §6) are not eligible either |
| No padding | if fewer than 10 issues qualify, the output says *"Only N distinct issues qualify for the Top 10; the list is not padded."* |
| Ties | a backup issue with exactly the cut-off priority is marked `tied_with_top` and described as equal priority, placed below by the documented tie-break |
| Backup sections | confirmed deviations first (priority order), then a separately labelled `unconfirmed_weak_evidence` section. An unconfirmed deviation is never positioned among confirmed security failures, even when its number is higher (G2 condition 7) |
| Reason for each backup item | `why_not_top`: below the cut-off (with the factor of largest shortfall against the last Top 10 item), tied, unconfirmed, or redundant |

## 6. Interaction with correlation

The pipeline ranks twice:

| View | Groups used | Role |
|---|---|---|
| `correlated` (**primary**) | evidenced shared-configuration groups (`correlation.scoring_groups`) and redundant controls | shown everywhere by default (G3 decision) |
| `individual` | none: one issue per deviating control | kept so every individual finding stays visible; exported as `top10_individual_controls.csv` / `backup_individual_controls.csv` |

- Only **evidenced shared-configuration** groups are merged into one issue. Thematic (*potential*) groups are never merged for scoring.
- A control can belong to only one scored group; larger groups claim controls first (`correlation.correlate`).
- A control whose entire deviation is corroboration of other deviating controls (`redundant_controls`) is kept on the backup list but not ranked independently, to avoid double counting.
- `top_composition_change` records which controls enter or leave the Top 10 because of correlation. On the reference test tenant, correlation added 8 controls to the Top 10 composition (because 12 controls collapse into 3 configuration-object issues) and removed none.

## 7. Factors deliberately excluded

Recorded in `config/scoring.json → not_scored_factors`:

| Factor | Why it is not scored |
|---|---|
| ZTA **User Impact** (`TestImpact`) | ZTA labels it "User Impact": the disruption caused by *remediation*, not the severity of the weakness. Scoring it would rank items higher because they are harder on users. Shown for remediation planning only |
| ZTA **Implementation Effort** (`TestImplementationCost`) | an effort estimate, not a severity. Shown for planning only |
| **Exposure / exploitability** | ZTA output does not consistently report affected-object counts, internet exposure or exploit availability. The factor is left unscored for every item rather than guessed for some |

## 8. Sensitivity testing

`scoring.sensitivity` runs on **every** pipeline run, for both views. It builds 10 variants:

- each of the 3 severity weights perturbed by **±25 %** and the weights renormalised (6 variants);
- the low-confidence and licence multipliers each moved by **±0.1** (4 variants).

For each variant it records the Jaccard overlap of the Top 10 with the baseline ranking, the items that entered and left, and the number of rank changes. It also reports `always_in_top` and `boundary_items`.

| Dataset | View | Minimum Top 10 overlap | Boundary items |
|---|---|---|---|
| Reference test tenant (run recorded 2026-11-30) | correlated (primary) | **1.0** | none |
| Reference test tenant | individual | 0.8182 | ORB-D07-05, ORB-D09-01 |
| Rich synthetic licensed-like export | correlated | 0.67 (limitation L3) | reported per run |

**What this does and does not show.** Sensitivity testing shows that, *on the tested datasets and within the tested perturbation ranges*, the Top 10 is stable or changes only at its boundary, and it shows exactly which items are boundary items. It does **not** show that the selected weights are objectively optimal, and it does not validate them statistically. Stability is lower when many controls deviate, because the coarse three-level scales create ties near the cut-off (limitation L3).

## 9. Rationale for the weights: honest statement

The weights 0.40 / 0.35 / 0.25, the multipliers 0.5 / 0.8 and the aggregation constants β = 0.15, decay = 0.5 are **expert-designed choices**, approved by the product owner under Gate G2. They are **not** statistically fitted or empirically validated values: no labelled dataset of "correct" priorities exists to fit them against.

The reasoning behind each choice:

- **ZTA risk carries the most weight (0.40)** because it is Microsoft's own per-test risk rating, the only externally sourced severity signal in the export.
- **Control tier (0.35)** encodes how fundamental the control is to Zero Trust. It replaces a separate "fundamental control" flag so the same idea is not counted twice.
- **Degree of deviation (0.25)** separates a control that is entirely absent from one that is partly in place. It gets the lowest weight because it depends on how many tests happen to map to a control.
- **Low confidence halves priority (0.5)** so that a weak-evidence deviation cannot outrank an equivalent proven one. Unconfirmed deviations are additionally barred from the Top 10.
- **Licence uncertainty reduces priority by 20 % (0.8)**: the feature may not be available under the tenant's licence, and the export cannot confirm this. This intentionally ranks what can be confirmed first.
- **β = 0.15 and decay = 0.5** let a root cause with several symptoms rank above any single symptom, while bounding the effect at 1.3×.

Any change to a weight, scale, multiplier or constant is a Gate G2 change: it needs product-owner approval, a new configuration version, and a logged reference update.

## 10. Where scores are shown

| Surface | Numbers shown? |
|---|---|
| Dashboard, Assessments, Results, Finding detail, Reports pages | **No.** Findings appear in engine rank order with plain-language labels ("Priority finding 3", "Mandatory control deviation", "Unconfirmed deviation") |
| Executive report (DOCX), all sections | **No**. Section 6 explains in words how findings are ordered, without values or formula |
| Dashboard → *Technical details → Ranking* | **No**: rank order, both views, plain-language reasons only |
| `top10.csv`, `backup.csv`, `*_individual_controls.csv`, `assessment.json`, XLSX | yes (machine-readable; format unchanged) |
| `prioritisation.json` | yes (internal, not shareable) |

## 11. Known limitations

- Weights are expert-designed and owner-approved, not statistically validated (§9).
- ZTA risk and tier each have only three levels, so ties are common. They are declared, not hidden.
- On tenants where many controls are licence-uncertain, the 0.8 multiplier shifts the ranking towards controls that need no premium licence. This is intended.
- Exposure and exploitability are unscored for lack of evidence in the export.
- The factor `source` text inside `prioritisation.json` still reads "catalogue tier (proposed, G1)". This is a stale label from before the G1 approval. Changing it would change the hash of `prioritisation.json`, so it is recorded here instead.
