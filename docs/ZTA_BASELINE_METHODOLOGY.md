# Zero Trust baseline methodology

**Audience:** analysts, supervisors and maintainers of the baseline catalogue.

| Item | Value |
|---|---|
| Active catalogue | `baseline/catalogue.json`, version **0.3.0** |
| Generated from | `baseline/author/` (`controls_a.py`, `controls_b.py`, `coverage_v02.py`, `structure.py`) and `baseline/domains.json`. **Never edit `catalogue.json` by hand**: `tests/test_catalogue_v02.py` checks that it equals the regenerated output |
| Approval | G1/G4: catalogue 0.2.0 approved with conditions on 2026-11-28; 0.3.0 Zero Trust pillar grouping approved by the owner on 2026-12-02 |
| Validated against | ZTA 3.1.0 test IDs and titles (`validated_zta_versions`) |

---

## 1. Purpose

The baseline is a **universal, tenant-independent** set of Microsoft 365 / Entra ID security controls. It turns hundreds of individual ZTA checks into a smaller set of controls an organisation can reason about. Each control states an objective, an expected state, a tier and a rationale, and lists the ZTA tests that evidence it.

It contains no tenant-specific content. Approval condition 6 and `tests/test_catalogue_v02.py::test_condition6_no_tenant_specific_wording` enforce that.

## 2. Structure

```
pillar (7, Zero Trust Assessment pillars)
  └─ sub-area (D-code: D01–D13, D15)
       └─ control (69, e.g. ORB-D03-03)
            └─ ZTA tests: direct / related / unassessed
```

### 2.1 Zero Trust pillars (since 0.3.0)

Controls are grouped by the pillars the Microsoft Zero Trust Assessment itself uses. This was decided by the owner on 2026-12-02 to replace the 14-domain presentation. Each sub-area belongs to exactly one pillar (`baseline/domains.json → domain_pillar`).

| Pillar | Status | Sub-areas | Controls |
|---|---|---|---|
| Identity | baseline | D01 IAM, D02 Authentication & MFA, D03 Privileged Identity, D04 Conditional Access, D06 App security & permissions, D07 Enterprise apps & external access, D08 Identity Protection, D09 SSPR, D11 Token & session security | 43 |
| Devices | baseline | D05 Device identity & compliance | 9 |
| Network | baseline | D15 Network security | 4 |
| Infrastructure | **not covered** | none yet. The ZTA 3.1 reference export contains a single Infrastructure test, which is mapped under D12 | 0 |
| Data | baseline | D13 Information protection & data security | 4 |
| Security Operations | baseline | D10 Logging, monitoring & audit; D12 Defender & security operations | 9 |
| AI | **deferred** | `FUT-AI` (AI and Agent Security, not scored in the MVP) | 0 |

Infrastructure and AI are listed with zero controls in every roll-up, dashboard and report, so they are never silently omitted.

**Mapping check.** On the reference export, the ZTA pillar tags of each sub-area's tests agree with this mapping. The exception is D10 Logging, monitoring & audit, whose tests are tagged half Identity and half SecOps by ZTA. It is placed under Security Operations by function.

### 2.2 Sub-areas and control identifiers

- The D-codes are **stable identifiers**, kept inside every control ID (`ORB-<D-code>-<nn>`). They were *not* renumbered in 0.3.0, so correlation rules, golden files and historical references stay valid.
- **D14** ("Zero Trust Architecture and Security Posture") owns no controls. It is the computed **overall roll-up** across all controls: counts and unweighted ratios only, never a posture score. It appears in data as `rollup.D14` and in the UI as the assessment overview.

### 2.3 Control fields

| Field | Meaning |
|---|---|
| `id`, `domain`, `pillar` | identifier, sub-area, Zero Trust pillar |
| `name`, `objective`, `expected_state` | what the control is, why it exists, what "configured" looks like |
| `tier` | mandatory / recommended / advanced (§3) |
| `rationale` | why the control matters; shown to users as "Why it matters" |
| `direct` | ZTA tests that **decide** the control |
| `related` | tests that inform but never decide |
| `unassessed` | tests that belong to the control but were not evaluated in the reference export |
| `applicability_rule` | tenant-independent wording on when the control applies (40 controls carry one) |
| `technologies`, `related_controls`, `change_log` | context and history |

## 3. Control tiers

Defined in `catalogue.json → tier_definitions`:

| Tier | Definition | Controls |
|---|---|---|
| **Mandatory** | Fundamental protections whose absence commonly enables account or tenant compromise | 8 |
| **Recommended** | Standard hardening expected in a reasonably secured tenant | 48 |
| **Advanced** | Defence-in-depth, optional-product or add-on controls | 13 |

The tier feeds prioritisation (weight 0.35, see [SCORING_AND_PRIORITISATION.md](SCORING_AND_PRIORITISATION.md)) and groups additional findings in the UI and report. Tier changes are Gate G1/G4 changes.

## 4. ZTA test mappings

| Mapping | Count (catalogue) |
|---|---|
| direct test links | 68 |
| related test links | 5 |
| unassessed test links | 272 |
| distinct ZTA tests mapped to at least one control | 340 |
| tests parked in `FUT-AI` (AI and Agent Security, deferred) | 10 |
| tests deliberately uncatalogued (`not_a_security_control` 6, `deferred_candidate` 4, `out_of_scope` 2), each with a written reason | 12 |

On the reference test-tenant export, that accounts for all **362** tests (359 report tests plus 3 log-only): 340 in controls, 10 in FUT-AI and 12 uncatalogued (`coverage.json → by_home`).

### 4.1 Per-export resolution

Whether a test was evaluated is a property of the **export**, not of the catalogue. For each run, `catalogue_runtime.resolve`:

- **promotes** a catalogue test that this export evaluated, and that belongs to the control as direct or unassessed, to a deciding (`direct`) test;
- **demotes** a direct test that this export did not evaluate to `unassessed` (an evidence gap);
- keeps `related` tests informative only;
- reports catalogue tests absent from the export, and export tests unknown to the catalogue, as **version drift**.

So a licensed tenant that evaluates more tests automatically gets more decided controls, without any catalogue change. 34 controls have no direct test in the catalogue itself, because their tests were not evaluated in the small unlicensed reference export. They are decided whenever an export evaluates their tests.

### 4.2 Unknown tests

A test in the export that the catalogue does not know (for example from a newer ZTA version):

- is **never dropped**: it gets the disposition `unmapped_evaluated_new_test` (evaluated) or `evidence_gap_unmapped`;
- raises a compatibility warning (`unknown_test_evaluated` / `unknown_test_not_evaluated`) and a "ZTA version differs from the baseline" limitation in the UI;
- is listed under Technical details → All ZTA tests;
- does not abort the run (`catalogue_runtime.fatal_failures` allows it).

## 5. Assessment coverage

Coverage describes **what the export could evidence**. It is not security posture.

| Measure | Definition (`mapping.domain_rollup`) |
|---|---|
| assessed controls | controls whose result is *Baseline deviation* or *Baseline compliant* |
| assessment coverage | assessed controls ÷ all controls |
| deviation rate of assessed | deviations ÷ assessed controls (unweighted; not a security score) |
| mandatory not assessed | mandatory controls whose result is *Insufficient evidence* or *Unable to determine* |

The same counts are produced per sub-area (`rollup.domains`), per pillar (`rollup.pillars`, since 0.3.0) and overall (`rollup.D14`). On the reference test tenant, 32 of 69 controls were assessed and 36 could not be assessed, including 5 of 8 mandatory controls. Of the other three mandatory controls, 2 deviate and 1 is compliant on partial evidence (ORB-D03-01).

## 6. How the baseline is maintained

1. Edit the author sources in `baseline/author/` (controls in `controls_a.py` / `controls_b.py`; v0.2 links, new controls, FUT-AI and uncatalogued lists in `coverage_v02.py`; pillars in `baseline/domains.json`).
2. Regenerate: `python baseline/author/coverage_v02.py`, run from the repository root.
3. Run the tests: `test_catalogue_v02.py` (regeneration, approval conditions, pillars, v0.1 mappings preserved) and `test_baseline_purity.py`.
4. Run the reference regression. Any change to results needs product-owner approval (Gate G1/G4) and a logged expectation update with `scripts/update_reference.py --reason "…"`.

Rules for changes: no tenant-specific wording; do not force unrelated tests into controls; every new control needs at least two tests (the no-padding rule); keep AI/Agent Security deferred as its own area.

## 7. Control catalogue

Tests per control are the catalogue's own lists (direct / related / unassessed), before per-export resolution.
<!-- generated from baseline/catalogue.json 0.3.0 -->

### Identity (43 controls)

| Control | Sub-area | Name | Tier | Tests: direct / related / unassessed |
|---|---|---|---|---|
| ORB-D01-01 | D01 | Tenant creation restricted to authorised role | recommended | 1 / 0 / 1 |
| ORB-D01-02 | D01 | Cloud-native authentication without unnecessary federation | recommended | 2 / 0 / 0 |
| ORB-D01-03 | D01 | Hybrid identity infrastructure hardened | recommended | 0 / 0 / 8 |
| ORB-D01-04 | D01 | Access governed through reviews and entitlement management | recommended | 0 / 0 / 4 |
| ORB-D02-01 | D02 | Phishing-resistant and passwordless methods enabled | recommended | 3 / 0 / 3 |
| ORB-D02-02 | D02 | Weak authentication methods disabled | recommended | 1 / 0 / 0 |
| ORB-D02-03 | D02 | FIDO2 security key attestation enforced | advanced | 1 / 0 / 0 |
| ORB-D02-04 | D02 | Authenticator push notifications hardened against MFA fatigue | recommended | 2 / 0 / 0 |
| ORB-D02-05 | D02 | Temporary Access Pass limited to one-time use | advanced | 1 / 0 / 1 |
| ORB-D02-06 | D02 | Password attack resistance (banned passwords, smart lockout) | recommended | 4 / 0 / 0 |
| ORB-D02-07 | D02 | Password expiration disabled | recommended | 1 / 0 / 0 |
| ORB-D02-08 | D02 | Legacy MFA and SSPR policies migrated to Authentication Methods policy | recommended | 1 / 0 / 0 |
| ORB-D03-01 | D03 | Privileged accounts use phishing-resistant authentication | mandatory | 1 / 2 / 1 |
| ORB-D03-02 | D03 | Privileged accounts are cloud-native | recommended | 1 / 0 / 0 |
| ORB-D03-03 | D03 | Global Administrator population minimised and resilient | mandatory | 2 / 1 / 1 |
| ORB-D03-04 | D03 | Privileged roles not held by guests, workload identities or inactive applications | recommended | 3 / 0 / 2 |
| ORB-D03-05 | D03 | Privileged roles activated just-in-time through PIM | mandatory | 0 / 0 / 7 |
| ORB-D03-06 | D03 | Sensitive administrative changes protected | recommended | 0 / 0 / 4 |
| ORB-D03-07 | D03 | Administrative scope limited by least privilege | recommended | 0 / 0 / 6 |
| ORB-D04-01 | D04 | Legacy authentication blocked | mandatory | 0 / 0 / 2 |
| ORB-D04-02 | D04 | Strong authentication enforced through Conditional Access | mandatory | 0 / 0 / 5 |
| ORB-D04-03 | D04 | High-risk authentication flows restricted | recommended | 0 / 0 / 2 |
| ORB-D04-04 | D04 | Conditional Access uses device and network signals | recommended | 0 / 0 / 4 |
| ORB-D06-01 | D06 | Application consent governed | mandatory | 3 / 1 / 0 |
| ORB-D06-02 | D06 | Application registration restricted to authorised users | recommended | 1 / 0 / 0 |
| ORB-D06-03 | D06 | Application credentials minimised, short-lived and policy-enforced | recommended | 6 / 0 / 2 |
| ORB-D06-04 | D06 | Redirect URIs are safe | recommended | 3 / 0 / 1 |
| ORB-D06-05 | D06 | Deprecated authentication libraries and modules retired | recommended | 2 / 0 / 1 |
| ORB-D07-01 | D07 | Enterprise applications with high-privilege permissions have owners | recommended | 2 / 0 / 0 |
| ORB-D07-02 | D07 | Enterprise application access scoped | recommended | 2 / 0 / 0 |
| ORB-D07-03 | D07 | Multi-tenant applications protected by app instance property lock | recommended | 1 / 0 / 0 |
| ORB-D07-04 | D07 | External collaboration and guest invitations restricted | recommended | 3 / 0 / 0 |
| ORB-D07-05 | D07 | Guest directory access restricted | recommended | 1 / 0 / 1 |
| ORB-D07-06 | D07 | Cross-tenant access defaults restrict outbound collaboration; tenant restrictions v2 configured | recommended | 2 / 0 / 1 |
| ORB-D07-07 | D07 | Guest lifecycle governed | recommended | 3 / 0 / 5 |
| ORB-D08-01 | D08 | Risk-based Conditional Access for user and sign-in risk | mandatory | 0 / 0 / 4 |
| ORB-D08-02 | D08 | Risk detections triaged | recommended | 0 / 0 / 7 |
| ORB-D09-01 | D09 | Administrators blocked from self-service password reset | recommended | 1 / 1 / 0 |
| ORB-D09-02 | D09 | Self-service password reset configured securely | recommended | 0 / 0 / 4 |
| ORB-D11-01 | D11 | Guest sign-in sessions limited | recommended | 1 / 0 / 0 |
| ORB-D11-02 | D11 | Token protection enforced | advanced | 0 / 0 / 2 |
| ORB-D11-03 | D11 | Privileged users have short-lived sign-in sessions | recommended | 0 / 0 / 1 |
| ORB-D11-04 | D11 | Session controls for sensitive cloud apps | advanced | 0 / 0 / 2 |

### Devices (9 controls)

| Control | Sub-area | Name | Tier | Tests: direct / related / unassessed |
|---|---|---|---|---|
| ORB-D05-01 | D05 | Local administrator accounts on devices are managed | recommended | 2 / 0 / 3 |
| ORB-D05-02 | D05 | BitLocker recovery key access restricted | recommended | 1 / 0 / 0 |
| ORB-D05-03 | D05 | Device registration limits enforced | recommended | 1 / 0 / 1 |
| ORB-D05-04 | D05 | Endpoint privilege management deployed | advanced | 1 / 0 / 0 |
| ORB-D05-05 | D05 | Device compliance policies defined and enforced | recommended | 0 / 0 / 7 |
| ORB-D05-06 | D05 | Device storage encrypted | recommended | 0 / 0 / 2 |
| ORB-D05-07 | D05 | Operating system updates enforced | recommended | 0 / 0 / 3 |
| ORB-D05-08 | D05 | Endpoint attack surface hardened | recommended | 0 / 0 / 8 |
| ORB-D05-09 | D05 | Mobile application data protected | recommended | 0 / 0 / 6 |

### Network (4 controls)

| Control | Sub-area | Name | Tier | Tests: direct / related / unassessed |
|---|---|---|---|---|
| ORB-D15-01 | D15 | Secure remote access through Entra Private Access configured | advanced | 3 / 0 / 12 |
| ORB-D15-02 | D15 | Secure Internet Access traffic protection configured | advanced | 3 / 0 / 13 |
| ORB-D15-03 | D15 | Perimeter protection for Azure workloads (firewall, WAF, DDoS) | recommended | 0 / 0 / 25 |
| ORB-D15-04 | D15 | Global Secure Access deployed and integrated with Conditional Access | advanced | 0 / 0 / 8 |

### Data (4 controls)

| Control | Sub-area | Name | Tier | Tests: direct / related / unassessed |
|---|---|---|---|---|
| ORB-D13-01 | D13 | Sensitivity labels deployed and enforced | recommended | 0 / 0 / 13 |
| ORB-D13-02 | D13 | Data loss prevention policies enabled | recommended | 0 / 0 / 3 |
| ORB-D13-03 | D13 | Automatic classification and labelling | advanced | 0 / 0 / 9 |
| ORB-D13-04 | D13 | Rights management and message encryption enabled | recommended | 0 / 0 / 9 |

### Security Operations (9 controls)

| Control | Sub-area | Name | Tier | Tests: direct / related / unassessed |
|---|---|---|---|---|
| ORB-D10-01 | D10 | Microsoft Entra recommendations reviewed and addressed | recommended | 2 / 0 / 2 |
| ORB-D10-02 | D10 | Entra logs routed to a monitoring platform | mandatory | 0 / 0 / 4 |
| ORB-D10-03 | D10 | Security telemetry centralised in a SIEM | advanced | 0 / 0 / 16 |
| ORB-D10-04 | D10 | Privileged role activity alerted | recommended | 0 / 0 / 4 |
| ORB-D12-01 | D12 | Endpoint threat protection deployed | recommended | 0 / 0 / 11 |
| ORB-D12-02 | D12 | Email and collaboration threat protection configured | recommended | 0 / 0 / 11 |
| ORB-D12-03 | D12 | Threat detection and incident response operationalised | advanced | 0 / 0 / 13 |
| ORB-D12-04 | D12 | Identity threat detection deployed on identity infrastructure | advanced | 0 / 0 / 4 |
| ORB-D12-05 | D12 | Cloud workload posture management enabled | advanced | 0 / 0 / 3 |

## 8. Known limitations

- Validated against ZTA 3.1.0 test IDs and titles only. Other versions resolve automatically but are flagged (`rules_not_validated_for_version`).
- Mappings were reviewed on one small, unlicensed real tenant and on synthetic exports. Licensed/customer validation is pending authorisation.
- Infrastructure has no control yet, and AI/Agent Security is deferred.
- D10's tests span the Identity and SecOps pillars in ZTA's own tagging. It is placed under Security Operations.
- The full design history of catalogue v0.2 is in `docs/catalogue-v0.2.md`.
