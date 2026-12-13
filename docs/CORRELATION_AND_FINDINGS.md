# Correlation and findings

**Audience:** analysts and maintainers.

| Item | Value |
|---|---|
| Implementation | `src/oreta/correlation.py`, `src/oreta/recommendations.py`, `src/oreta/scoring.py` (`build_issues`) |
| Rules | `rules/correlation.json`, version **1.0.0** |
| Approval | Gate G3: *approved with conditions*, 2026-11-28. Only evidenced shared-configuration groups are scored as one issue; thematic groups stay *potential*; no padding; full backup list with reasons |
| Outputs | `correlation.json`, `recommendations.json`, `test_data_sources.json`, `test_data_source_evidence.json` |

---

## 1. From deviation to finding

1. Each **deviating control** (result *Baseline deviation*) is a candidate finding.
2. Correlation looks for **evidence** that several deviating controls share one technical cause.
3. Controls in an evidenced shared-configuration group are merged into **one issue**. Every other deviating control is an issue of its own (`scoring.build_issues`).
4. Issues are ranked ([SCORING_AND_PRIORITISATION.md](SCORING_AND_PRIORITISATION.md)) and split into the Top 10 and the additional (backup) list.
5. Each issue is presented as a **finding**: title, affected controls, the expected state, what ZTA observed, why the control matters, the supporting evidence, Microsoft's remediation steps and any limitations.

Every individual finding stays visible. A grouped issue lists the deviating tests of each member control (`control_tests`), and the `individual` view ranks every control separately.

## 2. Correlation types

`correlation.py` never groups by domain or pillar alone. It recognises three kinds of link, each labelled with how strong it is:

| Kind | Label | Evidence required | Effect on scoring |
|---|---|---|---|
| **Shared configuration object** | `evidenced_shared_configuration` | deviating tests in **different controls** read the **same Microsoft Graph configuration object**, per ZTA's per-test logs, in at least `min_controls` = 2 controls | merged into one issue (primary, correlated view) |
| **Thematic hypothesis** | `potential_common_weakness` | analyst-defined topic groups (`thematic_hypotheses`), with at least `min_deviating` = 2 deviating tests | **none**: context only |
| **Corroboration** | — | one test's evidence independently reports another control's weakness (`corroboration` rules) | attached as a caveat; may make a control *redundant* |

### 2.1 Shared configuration object

- `logs.data_sources` extracts the Graph URLs each test called. `config_object` maps each URL to a configuration-object key with the `object_rules` regular expressions (for example `policies/authorizationPolicy` → `authorizationpolicy`; `identity/conditionalAccess/policies` → `conditionalaccess/policies`).
- Readable labels come from `object_labels` (e.g. "Tenant authorization policy (default user role permissions, guest and self-service settings)").
- Every group records its member tests per control and the exact log file and line behind each member (`log_evidence`, shown under Technical details → Correlation).
- A control can sit in only **one scored group**; larger groups claim controls first.

On the reference test tenant (run recorded 2026-11-30), three evidenced groups formed:

| Group | Controls |
|---|---|
| `SC-AUTHORIZATIONPOLICY` | 7 (ORB-D01-01, ORB-D05-02, ORB-D06-01, ORB-D06-02, ORB-D07-04, ORB-D07-05, ORB-D09-01) |
| `SC-AUTHENTICATIONMETHODSPOLICY` | 3 (ORB-D02-03, ORB-D02-04, ORB-D02-05) |
| `SC-DEVICEREGISTRATIONPOLICY` | 2 (ORB-D05-01, ORB-D05-03) |

Without per-test logs, no configuration-object groups can form. The run then reports `logs_absent` and ranks per control (limitation L5).

### 2.2 Contextual common-weakness groups

Four thematic hypotheses are defined: `TH-EXTERNAL` (external collaboration), `TH-PASSWORD` (password policy), `TH-DEVICE-ADMIN` (local administrator and device recovery) and `TH-CONSENT` (application consent). Each states in its rationale why a single root cause is **not** evidenced, for example because the settings live on different objects. These groups are shown as *potential* and are never merged for scoring.

### 2.3 Corroboration and duplicate handling

`CO-ENTRA-RECOMMENDATIONS` reads the failed test **21866** (unaddressed Microsoft Entra recommendations). It maps rows that mention "global admin" to ORB-D03-03 and rows that mention "consent" to ORB-D06-01. The corroborated controls get a `corroborated` caveat.

If **every** deviating test of a control is such a corroborating source, and every row of that source maps to other deviating controls, the control is **redundant** (`redundant_controls`). Ranking it as an independent issue would count the same weaknesses twice. It stays on the backup list with the reason *"Fully explained by findings ranked on their own (…); kept for completeness and not counted twice."* On the reference test tenant, ORB-D10-01 is redundant (explained by ORB-D03-03 and ORB-D06-01).

**Duplicate recommendations.** Within a control, remediation steps are de-duplicated case-insensitively, and portal links by URL (`recommendations.control_recommendation`). For a grouped issue, the group recommendation lists the shared configuration object and the portal links of all member controls without duplicates.

## 3. Avoiding unsupported root-cause claims

- Every group carries `root_cause_status: "potential"`. Even for an evidenced shared-configuration group, Oreta only claims that the settings sit on one administrative surface. The rationale states that *"the settings were never hardened"* is plausible but unproven.
- The executive report says: *"no common root cause beyond the shared configuration object is claimed."*
- The finding detail page says: *"The controls are grouped because they share one configuration object; no common root cause beyond that is claimed."*
- "Why it matters" text comes from the approved catalogue `rationale`. The page adds that the assessment evidences configuration only and that no compromise or exposure was observed.
- Recommendations are assembled deterministically (`recommendations.py`): expected state from the catalogue, observed state from the redacted ZTA verdict lines, and actions, references and portal links **copied from the export**. Each one cites its test. URLs are never written from memory. Only `learn.microsoft.com` references and settings-blade links on allow-listed Microsoft portal hosts are kept, and object-specific links are dropped.

## 4. How findings are displayed

| Surface | Grouping | Order | Numbers |
|---|---|---|---|
| Dashboard → *Most important findings* | first 4 priority findings | engine rank | none |
| Results → *Security findings* | **Priority findings** · **Mandatory**, **Recommended**, **Advanced control deviations** (other confirmed deviations by tier) · **Unconfirmed deviations (weak evidence)** | engine rank within each group | none |
| Finding detail | *What is the issue? · Why does it matter? · What evidence supports it? · What should be done? · What are the limitations?* | — | none |
| Results → *Recommended actions* | the remediation steps of each priority finding | engine rank | none |
| Executive report | same groups as Results; tables for additional findings | engine rank | none |
| Technical details → Ranking / Correlation | full engine ranking (both views), groups, log evidence | engine rank | none |
| Machine-readable exports (`top10.csv`, `backup.csv`, `assessment.json`, XLSX) | — | engine rank | yes (unchanged format) |

Labels come only from engine fields, so no new severity thresholds are introduced:

| Engine field | Label |
|---|---|
| `top_rank = n` | "Priority finding n" |
| backup, `confirmed`, `max_tier` | "*Tier* control deviation" (shown as "Additional finding" with the tier tag) |
| backup, not `confirmed` | "Unconfirmed deviation" |
| `tied_with_top` | "Equal in priority to the last priority finding; listed after it by the documented tie-break." |
| `redundant_with` | "Fully explained by findings ranked on their own (…); kept for completeness and not counted twice." |

The shortest explanation of why an issue is not a priority finding is generated from these flags (`exports.plain_status` / `model.plainStatus`). The numeric explanation (`why_not_top`, which includes the cut-off value and factor shortfall) remains in the technical views and in `backup.csv`.
