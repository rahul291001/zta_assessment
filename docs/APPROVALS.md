# Approvals record

Product-owner decisions referenced by the configuration files ("see APPROVALS.md") and by `src/oreta/presentation.py → APPROVALS`. Only decisions recorded in the repository are listed here.

| Gate | Scope | Decision | Date | Recorded in |
|---|---|---|---|---|
| G1 | Catalogue v0.1 | Formal approval rejected; superseded by v0.2 | — | `presentation.APPROVALS` |
| G1/G4 | Catalogue v0.2 (controls, tiers, mappings, coverage) | Approved with 6 conditions | 2026-11-28 | `baseline/catalogue.json → status, approval_conditions` |
| G1/G4 | Catalogue v0.3: controls grouped by Zero Trust Assessment pillars (Identity, Devices, Network, Infrastructure, Data, Security Operations, AI); control IDs, mappings and tiers unchanged | **Approved by the product owner** | 2026-12-02 | `baseline/author/coverage_v02.py → APPROVAL, CHANGELOG`; `tests/reference/CHANGELOG.md` |
| G2 | Scoring methodology and weights (config 1.0.0) | Approved with 7 conditions | 2026-11-28 | `config/scoring.json → status, approval_conditions` |
| G2 (presentation) | Remove the scoring calculation (values, breakdown, formula) from the dashboard, including Technical details, and from the assessment report. Method, configuration and machine-readable exports unchanged. This supersedes the earlier practice of showing severity and confidence separately in the executive report (G2 condition 2 still holds in the exports) | **Decided by the product owner** | 2026-12-02 | this record; `tests/test_mvp_report.py` |
| G3 | Correlation rules (1.0.0) | Approved with conditions: only evidenced shared-configuration groups are scored as one issue; thematic groups stay potential; no padding; full backup list with reasons | 2026-11-28 | `rules/correlation.json → status` |
| G7 | MVP acceptance | MVP complete within its defined scope; production readiness not established | 2026-11-28 | `presentation.APPROVALS` |
| R1 | Security review remediation | Complete and independently retested (33/33 retest checks) | 2026-11-28 | `docs/security-quality-review.md` |
| M3 | Access-limited evidence category | Approved and implemented (evidence rules 0.2.0) | 2026-11-28 | `rules/evidence_quality.json → changelog` |
| R1-residual | Group/device free-text redaction | Deferred; disclosure mandatory | 2026-11-28 | `docs/security-quality-review.md`, `docs/limitations.md` L10 |

Gate meanings (from the project's governance): **G1/G4** baseline catalogue; **G2** scoring; **G3** correlation rules affecting the Top 10; **G5** stack changes, network or LLM calls, heavy dependencies; **G6** destructive actions; **G7** MVP acceptance.

**Pending:** validation on a licensed or customer export (`tests/reference/registry.json → ref-2-licensed-tenant`) awaits data-owner authorisation. No customer validation is claimed.
