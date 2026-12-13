# Roadmap and limitations

Implemented features and possible future enhancements are kept strictly apart. Nothing under *Future opportunities* exists today.

## 1. Current MVP functionality (implemented)

- Upload → automatic analysis → results → report, in a local dashboard with four primary sections (Dashboard, Assessments, New assessment, Reports) and a secondary *Technical details* area.
- Plain-language findings in engine priority order, with evidence, recommended actions and limitations, and without numerical scores in the main views.
- Universal baseline of 69 controls in 7 Zero Trust pillars (catalogue 0.3.0).
- Evidence-quality classification (rules 0.2.0, including access-limited evidence).
- Evidenced correlation (rules 1.0.0) and approved prioritisation (scoring 1.0.0), both unchanged by the MVP redesign.
- Redaction, data-class separation, workspace isolation, archive safety and failed-run isolation, plus the other R1 protections.
- Assessment report (DOCX, generated on request) and CSV / XLSX / JSON exports.

The detailed status of each capability is in [IMPLEMENTATION_REGISTER.md](IMPLEMENTATION_REGISTER.md).

## 2. Technical limitations

| # | Limitation | Effect | Status |
|---|---|---|---|
| L1 | Population-scope (vacuous-pass) rules match ZTA 3.1 **English** test titles | new or renamed titles get no vacuity inference; a `population_rule_review` warning appears when absence wording is used | open |
| L2 | Validated on **one** real tenant (small, unlicensed) plus synthetic exports | behaviour on licensed tenants is evidenced only synthetically | pending authorisation |
| L3 | Top 10 boundary less stable when many controls deviate | rich synthetic minimum Top 10 overlap 0.67 under sensitivity variants (test tenant 1.0); ties are declared | accepted; G2 governs changes |
| L4 | A potential thematic group can contain a single control | reads oddly; no scoring effect | recorded (G3) |
| L5 | Correlation needs per-test logs | without logs no configuration-object groups form | reported as `logs_absent` |
| L6 | Scale test budget | 3,000 unknown tests + 5,000 users: about 20 s recorded on the original validation machine, but **186–236 s on the 2026-12-02 development machine**, which fails the 120 s budget test (`test_scale_3000_future_tests_and_5000_users`). The run itself was correct. Cause not investigated; possibly machine-specific (antivirus scanning of many small files is plausible but unverified) | **open** |
| L7 | Report is DOCX only | PDF via Word | accepted |
| L8 | Local prototype: per-session token, no user accounts | not deployable on a network | by design |
| L9 | Synthetic log assignment is artificial | synthetic correlation sizes say nothing about real tenants | accepted |
| L10 | Plain-text group/device names unredacted without their inventories | **redaction incomplete**; disclosed everywhere | deferred by the owner (2026-11-28) |
| L11 | Retrieval/access wording outside the versioned patterns becomes `verified_config` | possible false confirmed deviation on unseen wording | mitigated by M3; open residual |
| L12 | Only Python 3.14.6 recorded as verified; the 2026-12-02 work ran on 3.15.2 | other versions unverified | open |
| L13 | Production readiness not established | — | open |
| L14 | 15 catalogue controls carry rationale text written as **authoring notes** (e.g. "v0.1 has only …") | the dashboard and report show the control's approved *objective* as "Why it matters" for them instead. The rationale text itself still needs rewriting | **open: needs G1/G4 content approval** |
| L15 | Infrastructure pillar has no controls; AI is deferred | those areas are not assessed | open |
| L16 | Licence status is inferred from ZTA skip codes, not subscribed SKUs | licence-uncertain deviations carry a caveat and the 0.8 multiplier | by design |
| L17 | No command to delete a workspace | delete folders manually | open |
| L18 | Folder upload is CLI-only; the dashboard accepts `.zip` | zip the folder first | open |
| L19 | `prioritisation.json` factor source text still reads "catalogue tier (proposed, G1)" | cosmetic; changing it would change the output hash | recorded |

The earlier register (`docs/limitations.md`) holds L1–L13 with their history.

## 3. Deferred features

- AI and Agent Security domain (`FUT-AI`, 10 tests parked).
- Withholding result text when the Group or Device inventory is missing (R1-residual option, deferred by the owner).
- 4 `deferred_candidate` tests (secure Wi-Fi profiles, device clean-up rules), awaiting an owner decision.

## 4. Customer validation requirements

- A licensed or customer export (`ref-2-licensed-tenant`) may be processed **only** with the data owner's authorisation reference recorded.
- Expected outcomes must then be reviewed and recorded with `scripts/update_reference.py`, with an approval reason.
- Until then, **no customer validation is claimed**.

## 5. Production-readiness gaps

- Authentication and authorisation for multiple users; audit logging.
- A hosted deployment model (TLS, secrets management, data retention and deletion policies).
- Verified support for additional Python versions and operating systems; CI with the reference export.
- Performance characterisation on large licensed tenants (see L6).
- Independent penetration testing of the API beyond the R1 retest.
- Complete redaction (L10) or a decision to withhold.

## 6. Future opportunities (not implemented)

- Infrastructure-pillar controls; an AI/Agent Security pillar once the owner approves.
- Comparison of two assessments of the same organisation over time.
- Native PDF report output.
- Dashboard folder upload (client-side zipping) and a workspace deletion action.
- Rewriting the 15 authoring-note rationales (L14) under G1/G4.
- Additional ZTA schema profiles as new ZTA versions are validated.
