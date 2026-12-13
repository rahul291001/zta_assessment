// Plain-language presentation model. Pure functions over the redacted dashboard dataset: nothing here
// changes an engine result, score or rank. Scores are deliberately NOT used: ordering comes from the
// engine's own rank fields (top_rank / backup_rank) and grouping from its own flags and tiers.
import type { Control, Dashboard, Issue } from './types'

// ------------------------------------------------------------------ control status (user language)
export type StatusKey = 'deviation' | 'unconfirmed' | 'unable' | 'access_limited' | 'not_assessed' | 'incomplete'
  | 'not_applicable' | 'compliant_partial' | 'compliant_unproven' | 'compliant'

// Plain-English wording (owner request 2026-12-09: the website must make sense to people outside IT).
// The engine's terms are unchanged; only what people read is.
export const STATUS: Record<StatusKey, { label: string; color: string; icon: string; help: string }> = {
  deviation: { label: 'Needs fixing', color: 'var(--critical)', icon: '✕',
    help: 'This security control is not set up the way it should be. It needs to be changed.' },
  unconfirmed: { label: 'Possible issue', color: 'var(--serious)', icon: '✕',
    help: 'Something may be wrong here, but the proof is weak. Check it before acting.' },
  unable: { label: 'Could not be checked', color: 'var(--neutral)', icon: '?',
    help: 'Microsoft\'s assessment could not read this setting, for example because a data request failed. We do not know whether it is OK.' },
  access_limited: { label: 'Could not be checked (no access)', color: 'var(--neutral)', icon: '?',
    help: 'Microsoft\'s assessment was not allowed to read this setting. We do not know whether it is OK.' },
  not_assessed: { label: 'Not checked', color: 'var(--neutral)', icon: '?',
    help: 'This was not checked, usually because a licence or a connection to a Microsoft service was missing. It does not mean it is OK.' },
  incomplete: { label: 'Partly checked', color: 'var(--neutral)', icon: '?',
    help: 'Some parts passed, but other parts could not be checked, so we cannot say it is OK.' },
  not_applicable: { label: 'Does not apply', color: 'var(--neutral-2)', icon: '–',
    help: 'This security control does not apply to this organisation.' },
  compliant_partial: { label: 'OK (partly confirmed)', color: 'color-mix(in srgb, var(--good) 40%, var(--neutral-2))', icon: '◐',
    help: 'Everything we could check is OK, but some parts could not be checked.' },
  compliant_unproven: { label: 'OK (nothing to check)', color: 'color-mix(in srgb, var(--good) 40%, var(--neutral-2))', icon: '◐',
    help: 'Passed only because there was nothing to check yet (for example, no such apps exist). The setting itself is not proven.' },
  compliant: { label: 'OK', color: 'var(--good)', icon: '✓',
    help: 'Set up correctly. Everything was checked and passed.' },
}

/** ZTA's own status words in plain English. ZTA presents "Error" (its data request failed) as skipped; so do we. */
export const ZTA_STATUS_LABEL: Record<string, string> = {
  Passed: 'Passed', Failed: 'Failed', Investigate: 'Needs a closer look', Error: 'Skipped (data could not be read)',
  Skipped: 'Skipped', Planned: 'Not yet available from Microsoft', LogOnly: 'Recorded only',
}
export const ztaStatusLabel = (s?: string | null) => (s ? ZTA_STATUS_LABEL[s] ?? s : '—')

/** How important a security control is (baseline tier), in plain words. Same words as the Word report. */
export const TIER_WORD: Record<string, string> = { mandatory: 'Required', recommended: 'Recommended', advanced: 'Optional' }
export const STATUS_ORDER: StatusKey[] = ['deviation', 'unconfirmed', 'access_limited', 'unable', 'not_assessed', 'incomplete',
  'not_applicable', 'compliant_unproven', 'compliant_partial', 'compliant']

export function controlStatus(c: Control): StatusKey {
  switch (c.control_result) {
    case 'Baseline deviation': return c.assurance === 'low_confidence' ? 'unconfirmed' : 'deviation'
    case 'Baseline compliant':
      return c.assurance === 'partial' ? 'compliant_partial' : c.assurance === 'no_objects_in_scope' ? 'compliant_unproven' : 'compliant'
    case 'Unable to determine': return c.applicability_reason_code === 'access_limited' ? 'access_limited' : 'unable'
    case 'Insufficient evidence': return c.assurance === 'partial' ? 'incomplete' : 'not_assessed'
    case 'Not applicable': return 'not_applicable'
    default: return 'not_assessed'
  }
}

// ------------------------------------------------------------------ Zero Trust pillars
// Datasets produced before catalogue 0.3.0 carry no pillar; this mirrors baseline/domains.json for them.
const LEGACY_DOMAIN_PILLAR: Record<string, string> = {
  D01: 'identity', D02: 'identity', D03: 'identity', D04: 'identity', D06: 'identity', D07: 'identity', D08: 'identity',
  D09: 'identity', D11: 'identity', D05: 'devices', D15: 'network', D13: 'data', D10: 'security_operations', D12: 'security_operations',
  D16: 'infrastructure', D17: 'ai',
}
type PillarMeta = Record<string, { name: string; status: string; note?: string | null; order?: number }>
const DEFAULT_PILLARS: PillarMeta = {
  identity: { name: 'Identity', status: 'baseline' }, devices: { name: 'Devices', status: 'baseline' },
  network: { name: 'Network', status: 'baseline' },
  infrastructure: { name: 'Infrastructure', status: 'not_covered', note: 'No baseline control yet.' },
  data: { name: 'Data', status: 'baseline' }, security_operations: { name: 'Security Operations', status: 'baseline' },
  ai: { name: 'AI', status: 'deferred', note: 'AI and Agent Security is deferred; not assessed in the MVP.' },
}
export const pillarOf = (c: Control) => c.pillar ?? LEGACY_DOMAIN_PILLAR[c.domain] ?? 'identity'

export interface PillarView { id: string; name: string; status: string; note?: string | null; controls: Control[]; counts: Partial<Record<StatusKey, number>> }
export function pillars(d: Dashboard): PillarView[] {
  const meta: PillarMeta = d.pillars ?? DEFAULT_PILLARS
  const ids = Object.keys(DEFAULT_PILLARS)
  const rank = (id: string, p: { order?: number }) => p.order ?? (ids.includes(id) ? ids.indexOf(id) : 99)
  return Object.entries(meta).sort(([a, p], [b, q]) => rank(a, p) - rank(b, q)).map(([id, p]) => {
    const controls = d.controls.filter(c => pillarOf(c) === id)
    const counts: Partial<Record<StatusKey, number>> = {}
    controls.forEach(c => { const k = controlStatus(c); counts[k] = (counts[k] ?? 0) + 1 })
    return { id, name: p.name, status: p.status, note: p.note, controls, counts }
  })
}
export function pillarName(d: Dashboard, id: string) { const m: PillarMeta = d.pillars ?? DEFAULT_PILLARS; return m[id]?.name ?? id }

// ------------------------------------------------------------------ overview numbers
export function overviewCounts(d: Dashboard) {
  const r14 = d.overview.rollup.D14
  const statuses = d.controls.map(controlStatus)
  const n = (...k: StatusKey[]) => statuses.filter(s => k.includes(s)).length
  return {
    controls: r14.controls_total, evaluated: r14.assessed_controls,
    confirmed: n('deviation'), unconfirmed: n('unconfirmed'),
    notAssessed: n('not_assessed', 'incomplete', 'unable', 'access_limited'), notApplicable: n('not_applicable'),
    mandatoryNotAssessed: r14.mandatory_not_assessed, mandatoryControls: r14.mandatory_controls,
    mandatoryDeviations: r14.mandatory_deviations,
    testsTotal: d.overview.tests_total,
    // ZTA shows "Error" checks as skipped (data could not be read), so they do not count as checks that ran
    testsEvaluated: ['Passed', 'Failed', 'Investigate'].reduce((s, k) => s + (d.overview.by_status[k] ?? 0), 0),
    testsCouldNotRead: d.overview.by_status.Error ?? 0,
  }
}

// ------------------------------------------------------------------ findings (engine ranking, no scores)
export type FindingGroup = 'priority' | 'mandatory' | 'recommended' | 'advanced' | 'unconfirmed'
export const GROUP_TITLE: Record<FindingGroup, string> = {
  priority: 'Top 10: fix these first', mandatory: 'Other issues in required controls', recommended: 'Other issues in recommended controls',
  advanced: 'Other issues in optional controls', unconfirmed: 'Possible issues to confirm',
}
export const GROUP_HELP: Record<FindingGroup, string> = {
  priority: 'The most important things to fix, most important first.',
  mandatory: 'More things to fix in controls every organisation should have.',
  recommended: 'More things to fix in controls most organisations should have.',
  advanced: 'More things to fix in extra-protection controls, often needing add-on products.',
  unconfirmed: 'The proof for these is weak. Check them before acting; they are not confirmed problems.',
}

export const primaryView = (d: Dashboard) => d.prioritisation[d.meta.primary_view]

export function findingGroups(d: Dashboard): Record<FindingGroup, Issue[]> {
  const v = primaryView(d)
  const confirmed = v.backup.filter(i => i.confirmed)
  return {
    priority: v.top,
    mandatory: confirmed.filter(i => i.max_tier === 'mandatory'),
    recommended: confirmed.filter(i => i.max_tier === 'recommended'),
    advanced: confirmed.filter(i => i.max_tier === 'advanced'),
    unconfirmed: v.backup.filter(i => !i.confirmed),
  }
}

export function allIssues(d: Dashboard): Issue[] { const v = primaryView(d); return [...v.top, ...v.backup] }

export function issueLabel(i: Issue): string {
  if (i.top_rank) return `Top 10 · #${i.top_rank}`
  if (!i.confirmed) return 'Possible issue'
  return 'Other issue'
}

/** Why an issue is not in the Top 10, from the engine's flags (mirrors exports.plain_status), in plain words. */
export function plainStatus(i: Issue): string {
  if (i.top_rank) return ''
  if (i.redundant_with?.length) return 'Already covered by other findings; listed so nothing is hidden.'
  if (!i.confirmed) return 'The proof is weak; check before acting.'
  if (i.tied_with_top) return 'Just as important as the last Top 10 finding.'
  return 'Needs fixing, but less urgent than the Top 10.'
}

/** Short display title: grouped issues are named after their configuration object (engine title unchanged). */
export const displayTitle = (i: Issue) => i.title.replace(/^Deviations concentrated in one configuration object:\s*/, '')

/** "Why it matters" text. Some catalogue rationales are authoring notes (e.g. "v0.1 has only …"); for those
 *  the control's approved objective is shown instead. Mirrors exports.why_it_matters. */
const AUTHORING_NOTE = /\bv0\.\d\b|\bZTA\b|not covered by any|\(D\d\d-\d\d\)|wording/i
export const whyItMatters = (c: Control) => (c.rationale && !AUTHORING_NOTE.test(c.rationale) ? c.rationale : c.objective)

export const tierLabel = (t: string) => TIER_WORD[t] ?? t.charAt(0).toUpperCase() + t.slice(1)

// ------------------------------------------------------------------ assessment limitations
export interface Limitation { level: 'critical' | 'warning' | 'info'; title: string; text: string }
export function limitations(d: Dashboard): Limitation[] {
  const o = d.overview, c = overviewCounts(d), out: Limitation[] = []
  const basis = d.evidence_quality.summary.by_basis
  if (d.meta.data_class === 'unclassified')
    out.push({ level: 'critical', title: 'No data type was chosen', text: 'This assessment was created without saying whether it is customer, test or sample data. Do not share it; create it again through New assessment.' })
  const red = d.meta.redaction_coverage?.free_text_limitations ?? []
  if (red.length)
    out.push({ level: 'warning', title: 'Some names may not be hidden', text: `The export did not include a list of ${red.map(g => g.entity.toLowerCase() + 's').join(' or ')}, so their names may still appear in Microsoft's result text. Read the results before sharing them.` })
  if (c.notAssessed)
    out.push({ level: 'warning', title: `${c.notAssessed} of ${c.controls} security controls could not be checked`, text: c.mandatoryNotAssessed
      ? `${c.mandatoryNotAssessed} of them are required controls. Something that could not be checked is not the same as OK.`
      : 'None of them are required controls. Something that could not be checked is not the same as OK.' })
  const lic = Object.values(o.licence_inference?.skipped_not_licensed ?? {}).reduce((s, n) => s + n, 0)
  if (lic)
    out.push({ level: 'warning', title: 'Missing licences', text: `${lic} Microsoft checks were skipped because the organisation does not seem to have the licence they need (${Object.keys(o.licence_inference.skipped_not_licensed).map(k => k.replace('NotLicensed', '')).join(', ')}).` })
  const notConnected = o.by_evidence_state.not_assessed_service_not_connected ?? 0
  if (notConnected)
    out.push({ level: 'warning', title: 'Some Microsoft services were not connected', text: `${notConnected} Microsoft checks did not run because the assessment was not connected to the service they need.` })
  if (c.testsCouldNotRead)
    out.push({ level: 'info', title: 'Some data could not be read', text: `${c.testsCouldNotRead} Microsoft checks were skipped because a data request failed while the assessment ran. Microsoft's own report also shows these as skipped. Running the assessment again usually fixes this.` })
  if (basis.access_limited)
    out.push({ level: 'warning', title: 'Access was refused', text: `For ${basis.access_limited} result(s) the assessment was not allowed to read the setting. These are shown as "could not be checked", never as OK or as needing fixing.` })
  const compat = (d.compatibility?.warnings ?? []).filter(w => w.code !== 'redaction_incomplete')
  if (compat.length)
    out.push({ level: 'warning', title: 'The export looks slightly different from usual', text: `${compat.length} part(s) of this export differ from the Microsoft format Oreta knows. Results that depend on them should be double-checked: ${compat.slice(0, 3).map(w => w.message).join(' · ')}` })
  if (o.catalogue_drift.has_version_drift)
    out.push({ level: 'info', title: 'Newer or older Microsoft assessment version', text: `${o.catalogue_drift.catalogue_tests_missing_from_export.length} checks Oreta expects are not in this export, and ${o.catalogue_drift.export_tests_unknown_to_catalogue.evaluated.length + o.catalogue_drift.export_tests_unknown_to_catalogue.not_evaluated.length} checks in it are new to Oreta. Nothing was left out of the results.` })
  if (d.evidence_quality.conflicts.length)
    out.push({ level: 'info', title: 'Microsoft checks disagree', text: d.evidence_quality.conflicts.map(x => `${x.description}: passed ${x.passed_tests.join(', ')} but failed ${x.failed_tests.join(', ')}`).join(' · ') })
  if (c.unconfirmed)
    out.push({ level: 'info', title: `${c.unconfirmed} possible issue(s)`, text: 'The proof for these is weak, so they are listed separately from the confirmed issues.' })
  if (d.meta.data_class !== 'customer' && d.meta.data_class !== 'unclassified')
    out.push({ level: 'info', title: `${dataClassLabel(d.meta.data_class)} data`, text: 'This is not real customer data. Do not give it to a customer as their results.' })
  return out
}

// ------------------------------------------------------------------ evidence wording
export const BASIS_LABEL: Record<string, string> = {
  verified_config: 'Based on the real setting', no_objects_in_scope: 'Passed only because there was nothing to check',
  not_applicable_environment: 'Does not apply here', weak_evidence: 'Weak proof',
  retrieval_error: 'Data could not be read (skipped)', access_limited: 'Not allowed to read the setting',
  licence_limitation: 'Caused by a missing licence', no_evidence_captured: 'Nothing was recorded',
  no_value_captured: 'Value was not recorded',
}
export const OUTCOME_LABEL: Record<string, string> = {
  deviation: 'Needs fixing', deviation_weak: 'Possible issue (weak proof)', compliant_verified: 'OK',
  compliant_vacuous: 'OK (nothing to check)', not_applicable: 'Does not apply', unable: 'Could not be checked',
}
export const SKIP_LABEL: Record<string, string> = {
  not_assessed_licence: 'licence missing', not_assessed_service_not_connected: 'service not connected',
  not_assessed_not_implemented: 'not yet available from Microsoft', not_assessed_other: 'skipped', not_applicable: 'does not apply',
  log_only: 'recorded only', unrecognised_status: 'unknown result from Microsoft',
}
export const label =(m: Record<string, string>, k?: string | null) => (k ? m[k] ?? k.replace(/_/g, ' ') : '—')

export const fmtDate =(s?: string | null) => {
  if (!s) return '—'
  const t = new Date(s)
  return isNaN(t.getTime()) ? s.slice(0, 10) : t.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}
export const dataClassLabel = (s?: string) => ({ test_tenant: 'Test tenant', synthetic: 'Synthetic', customer: 'Customer' } as Record<string, string>)[s ?? ''] ?? (s ?? '—')
