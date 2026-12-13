import { type ColumnDef } from '@tanstack/react-table'
import { Fragment, useMemo, useState } from 'react'
import { downloadExport } from './api'
import { pillarName, pillarOf, pillars, plainStatus, ztaStatusLabel } from './model'
import type { Control, Dashboard, Issue, Recommendation, TestRow } from './types'
import {
  DataTable, human, Pill, pct, ResultBadge, ResultBar, ResultLegend, Section, StatTile,
} from './ui'

// =================================================================== Overview (coverage by security area)
const ZTA_NAME: Record<string, string> = { identity: 'Identity', devices: 'Devices', network: 'Network', infrastructure: 'Infrastructure',
  data: 'Data', security_operations: 'SecOps', ai: 'AI' }
const RAN = new Set(['Passed', 'Failed', 'Investigate'])

/** Per security area: the area's controls, and Microsoft's own checks for that area (ran or skipped, and why). */
export function areaCoverage(d: Dashboard) {
  return pillars(d).map(p => {
    const zta = d.pillars?.[p.id]?.zta_pillar ?? ZTA_NAME[p.id] ?? p.name
    const tests = d.tests.filter(t => (t.pillar ?? []).includes(zta))
    const ran = tests.filter(t => RAN.has(t.zta_status)).length
    const skipped: Record<string, number> = {}
    tests.filter(t => !RAN.has(t.zta_status) && t.zta_status !== 'LogOnly').forEach(t => {
      const why = t.zta_status === 'Error' ? 'Data could not be read' : (t.skip_reason || 'No reason given by Microsoft')
      skipped[why] = (skipped[why] ?? 0) + 1
    })
    const checked = p.controls.filter(c => ['Baseline deviation', 'Baseline compliant'].includes(c.control_result)).length
    const fix = p.controls.filter(c => c.control_result === 'Baseline deviation').length
    const inBaseline = tests.filter(t => t.controls.length > 0).length
    return { ...p, tests: tests.length, ran, skipped, checked, fix, inBaseline }
  })
}

export function Overview({ d, go }: { d: Dashboard; go: (v: string, arg?: string) => void }) {
  const o = d.overview, r14 = o.rollup.D14
  // ZTA shows "Error" checks (its data request failed) as skipped, so they are not counted as checks that ran
  const evaluated = (o.by_status.Passed ?? 0) + (o.by_status.Failed ?? 0) + (o.by_status.Investigate ?? 0)
  const couldNotRead = o.by_status.Error ?? 0
  const mandatoryChecked = r14.mandatory_controls - r14.mandatory_not_assessed
  const deviations = o.control_results['Baseline deviation'] ?? 0
  const areas = areaCoverage(d)
  // P4: partial-evidence compliance gets its own segment; it is never drawn as full compliance
  const shown = (c: Control) => (c.control_result === 'Baseline compliant' && c.assurance === 'partial' ? 'Compliant (partial evidence)' : c.control_result)
  const results = (cs: Control[]) => cs.reduce<Record<string, number>>((m, c) => ({ ...m, [shown(c)]: (m[shown(c)] ?? 0) + 1 }), {})
  const noneChecked = areas.filter(a => a.controls.length && !a.checked).map(a => a.name)
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Microsoft checks" value={<span className="num">{o.tests_total}</span>}
          sub={<>{evaluated} ran · {o.tests_total - evaluated} skipped{couldNotRead ? ` (${couldNotRead} because data could not be read)` : ''}{o.log_only_tests ? ` · ${o.log_only_tests} recorded only` : ''}</>} />
        <StatTile label="Need fixing" value={<span className="num">{deviations}</span>}
          sub={<>of {r14.controls_total} security controls · {r14.mandatory_deviations} of them required</>} />
        <StatTile label="Could be checked" value={pct(r14.assessment_coverage)}
          sub={<>{r14.assessed_controls} of {r14.controls_total} security controls</>} />
        <StatTile label="Required controls checked" value={<span className="num">{mandatoryChecked} of {r14.mandatory_controls}</span>}
          sub={r14.mandatory_not_assessed
            ? `${r14.mandatory_not_assessed} could not be checked (missing licence, service connection or data)`
            : 'All required security controls could be checked'} />
      </div>

      <Section title="Coverage by security area"
        subtitle="For each area: how many of Oreta's controls could be checked, and how many of Microsoft's own checks for that area ran. An area is only partly covered when Microsoft skipped checks, usually because a licence or service is missing; the reasons are listed below. Grey is not a pass.">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b hair text-left text-xs muted">
              <th className="py-1.5 pr-3">Security area</th><th className="pr-3">Controls</th><th className="pr-3 min-w-[12rem]">Results</th>
              <th className="pr-3 text-right">Could be checked</th><th className="pr-3 text-right">Need fixing</th>
              <th className="pr-3 text-right">Microsoft checks ran</th><th className="text-right">In a control</th></tr></thead>
            <tbody>{areas.map(a => (
              <tr key={a.id} className="border-b hair align-middle last:border-b-0">
                <td className="py-2 pr-3">{a.controls.length
                  ? <button className="font-medium hover:underline" onClick={() => go('baseline', a.id)}>{a.name}</button>
                  : <span className="font-medium">{a.name}</span>}</td>
                <td className="num pr-3">{a.controls.length || '—'}</td>
                <td className="pr-3">{a.controls.length ? <ResultBar results={results(a.controls)} total={a.controls.length} label={a.name} />
                  : <span className="text-xs muted">No controls in this version of the baseline</span>}</td>
                <td className="num pr-3 text-right">{a.controls.length ? `${a.checked} of ${a.controls.length}` : '—'}</td>
                <td className="num pr-3 text-right">{a.controls.length ? a.fix : '—'}</td>
                <td className="num pr-3 text-right">{a.tests ? `${a.ran} of ${a.tests}` : '—'}</td>
                <td className="num text-right" title="Microsoft checks for this area that belong to an Oreta control">{a.tests ? `${a.inBaseline} of ${a.tests}` : '—'}</td>
              </tr>))}</tbody>
          </table>
        </div>
        <div className="pt-3"><ResultLegend /></div>
        <p className="mt-2 text-xs muted">A Microsoft check can belong to more than one area (for example Data and AI), so it is counted in each.
          {noneChecked.length > 0 && <> Areas where no control could be checked: {noneChecked.join(', ')}.</>}</p>
      </Section>

      <Section title="Why Microsoft checks were skipped, by area" subtitle="Skipped checks leave controls 'not checked'. Fixing the cause (often a licence or a connection) is how coverage goes up.">
        <div className="grid gap-4 md:grid-cols-2">{areas.filter(a => Object.keys(a.skipped).length).map(a => (
          <div key={a.id}><div className="font-medium">{a.name} <span className="text-xs muted">· {a.tests - a.ran} of {a.tests} skipped</span></div>
            <ul className="mt-1 space-y-0.5 text-xs">{Object.entries(a.skipped).sort((x, y) => y[1] - x[1]).map(([why, n]) =>
              <li key={why} className="flex justify-between gap-3"><span>{why}</span><span className="num">{n}</span></li>)}</ul></div>))}
          {areas.every(a => !Object.keys(a.skipped).length) && <p className="text-sm">Every Microsoft check ran.</p>}
        </div>
      </Section>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Overall roll-up" subtitle="Counts and simple ratios across every control. There is no overall posture score.">
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="muted">Share of checked controls that need fixing</dt><dd className="num text-right">{pct(r14.deviation_rate_of_assessed)}</dd>
            <dt className="muted">Areas with no checked control</dt><dd className="text-right">{noneChecked.join(', ') || 'none'}</dd>
            <dt className="muted">Unknown whether it applies</dt><dd className="num text-right">{o.applicability.Unknown ?? 0} controls</dd>
            {Object.entries(o.applicability_reasons).filter(([k]) => !['direct_evidence', 'licence_limitation', 'not_applicable_environment'].includes(k)).map(([k, n]) => (
              <Fragment key={k}><dt className="muted pl-4 text-xs">· {human(k)}</dt><dd className="num text-right text-xs">{n}</dd></Fragment>
            ))}
          </dl>
        </Section>
        <Section title="What the export could see" subtitle={`Evidence state of all ${o.tests_total} report tests. Licence: ${o.licence_inference.basis}`}>
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            {Object.entries(o.by_evidence_state).sort((a, b) => b[1] - a[1]).map(([k, n]) => (
              <Fragment key={k}><dt className="muted">{human(k)}</dt><dd className="num text-right">{n}</dd></Fragment>
            ))}
            <dt className="muted pt-2">Tenant scale (counts)</dt><dd className="pt-2 text-right text-xs muted">
              {['tenant_overview.UserCount', 'tenant_overview.GuestCount', 'tenant_overview.ApplicationCount', 'tenant_overview.DeviceCount', 'service_principals.customer_owned']
                .map(k => `${k.split('.')[1]} ${o.tenant_scale[k] ?? '?'}`).join(' · ')}</dd>
          </dl>
        </Section>
      </div>
    </div>
  )
}

// =================================================================== Priorities (Top 10 + backup)
function RecommendationBlock({ r }: { r: Recommendation }) {
  return (
    <div className="space-y-3 rounded-lg p-3" style={{ background: 'var(--surface-2)' }}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{r.control_id} · {r.control_name}</span><Pill>{r.tier}</Pill>
      </div>
      <div className="grid gap-3 text-sm md:grid-cols-2">
        <div><div className="text-xs font-semibold muted">Expected (baseline)</div><p>{r.expected_state}</p></div>
        <div><div className="text-xs font-semibold muted">Observed (ZTA)</div>
          <ul className="space-y-1">{r.observed_state.map(o => <li key={o.test_id}><span className="num muted text-xs">{o.test_id}</span> {o.result}</li>)}</ul></div>
      </div>
      {r.actions.length > 0 && (
        <div className="text-sm"><div className="text-xs font-semibold muted">Microsoft remediation (from the ZTA test)</div>
          <ol className="ml-4 list-decimal space-y-1">{r.actions.map((a, i) => (
            <li key={i}>{a.step} {a.references.map(l => <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="ml-1 text-xs">[docs]</a>)}
              <span className="ml-1 text-xs muted">({a.from_test})</span></li>))}</ol></div>
      )}
      {r.where_to_configure.length > 0 && (
        <div className="text-sm"><span className="text-xs font-semibold muted">Where: </span>
          {r.where_to_configure.map(p => <a key={p.url} href={p.url} target="_blank" rel="noreferrer" className="mr-3">{p.text}</a>)}</div>
      )}
      <div className="flex flex-wrap gap-2 text-xs">
        {r.licence_prerequisites.map((l, i) => <Pill key={i} title={`ZTA label: ${l.zta_label}`}>Licence: {l.product}</Pill>)}
        {Object.entries(r.remediation_planning).map(([t, p]) => <Pill key={t}>{t}: user impact {p.user_impact} · effort {p.implementation_effort}</Pill>)}
      </div>
      {r.caveats.length > 0 && (
        <ul className="space-y-1 text-xs">{r.caveats.map((c, i) => (
          <li key={i} className="rounded px-2 py-1" style={{ background: 'color-mix(in srgb, var(--warning) 18%, transparent)' }}>
            <b>{human(c.type)}:</b> {c.text}</li>))}</ul>
      )}
    </div>
  )
}

// No scoring values are rendered anywhere in the dashboard (owner decision 2026-12-02): issues appear in the
// engine's rank order with plain-language reasons only.
function IssueCard({ issue, open, onToggle }: { issue: Issue; open: boolean; onToggle: () => void }) {
  const rank = issue.top_rank ?? issue.backup_rank
  return (
    <div className="card">
      <button onClick={onToggle} aria-expanded={open} className="grid w-full grid-cols-[2.5rem_1fr] items-center gap-3 p-3 text-left">
        <span className="num text-lg font-semibold muted">{issue.top_rank ? `#${rank}` : `B${rank}`}</span>
        <span>
          <span className="font-medium">{issue.title}</span>
          <span className="ml-2 inline-flex flex-wrap gap-1 align-middle">
            <Pill>{issue.max_tier}</Pill>
            {issue.controls.length > 1 && <Pill tone="accent">{issue.controls.length} controls · one config object</Pill>}
            {!issue.confirmed && <Pill tone="warn">unconfirmed: weak evidence</Pill>}
            {issue.tied_with_top && <Pill tone="warn">tied with Top 10</Pill>}
            {issue.redundant_with && <Pill tone="warn">duplicates {issue.redundant_with.join(', ')}</Pill>}
          </span>
          <span className="block text-xs muted">ZTA tests {issue.test_ids.join(', ')}</span>
        </span>
      </button>
      {open && (
        <div className="space-y-4 border-t hair p-4">
          {plainStatus(issue) && <p className="text-sm"><b>Why not a priority finding:</b> {plainStatus(issue)}</p>}
          {issue.group_recommendation && (
            <div className="text-sm"><p>{issue.group_recommendation.summary}</p>
              <p className="mt-1 text-xs muted">Technical link: {issue.correlation?.rationale}</p></div>
          )}
          <div className="text-xs"><span className="font-semibold muted">Findings in this issue: </span>
            {Object.entries(issue.control_tests).map(([c, ts]) => <span key={c} className="mr-3"><b>{c}</b> {ts.join(', ')}</span>)}</div>
          {issue.recommendations.map(r => <RecommendationBlock key={r.control_id} r={r} />)}
        </div>
      )}
    </div>
  )
}

export function Priorities({ d, mode }: { d: Dashboard; mode: 'top' | 'backup' }) {
  const [view, setView] = useState<'correlated' | 'individual'>(d.meta.primary_view)
  const [open, setOpen] = useState<string | null>(null)
  const v = d.prioritisation[view]
  const items = mode === 'top' ? v.top : v.backup
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{mode === 'top' ? 'Top 10 priority issues' : 'Additional findings: backup priorities'}</h1>
          <p className="text-sm muted">{mode === 'top' ? v.top_statement : `${v.backup.length} further deviations, ranked, each with the reason it missed the Top 10.`}</p>
        </div>
        <div role="radiogroup" aria-label="Ranking view" className="flex rounded-lg border hair p-0.5 text-sm">
          {(['correlated', 'individual'] as const).map(k => (
            <button key={k} role="radio" aria-checked={view === k} onClick={() => setView(k)}
              className="rounded-md px-3 py-1" style={view === k ? { background: 'var(--accent)', color: 'var(--on-accent)' } : {}}>
              {d.prioritisation[k].label}{k === d.meta.primary_view ? ' (primary)' : ''}</button>))}
        </div>
      </div>
      <div className="space-y-2">
        {items.map((i, k) => (
          <div key={i.issue_id}>
            {mode === 'backup' && i.backup_section !== items[k - 1]?.backup_section && (
              <h2 className="mb-2 mt-4 text-sm font-semibold">
                {i.backup_section === 'unconfirmed_weak_evidence'
                  ? 'Unconfirmed deviations (weak evidence): not presented as confirmed security failures'
                  : 'Confirmed deviations'}</h2>)}
            <IssueCard issue={i} open={open === i.issue_id} onToggle={() => setOpen(open === i.issue_id ? null : i.issue_id)} />
          </div>))}
        {items.length === 0 && <p className="card p-4 text-sm muted">No items in this list.</p>}
      </div>
      {mode === 'backup' && <FindingsExplorer d={d} title="All findings" />}
    </div>
  )
}

// =================================================================== Findings explorer (search/filter every test)
export function FindingsExplorer({ d, title = 'Findings explorer', preset }: { d: Dashboard; title?: string; preset?: Partial<Record<string, string>> }) {
  const [q, setQ] = useState('')
  const [f, setF] = useState<Record<string, string>>({ disposition: '', area: '', zta_risk: '', evidence_state: '', ...preset })
  const ctlArea = useMemo(() => Object.fromEntries(d.controls.map(c => [c.id, pillarOf(c)])), [d])
  const rows = useMemo(() => d.tests.filter(t =>
    (!f.disposition || t.disposition === f.disposition) && (!f.zta_risk || t.zta_risk === f.zta_risk) &&
    (!f.evidence_state || t.evidence_state === f.evidence_state) &&
    (!f.area || t.controls.some(c => ctlArea[c.control] === f.area))), [d, f, ctlArea])
  const opts = (k: keyof TestRow) => [...new Set(d.tests.map(t => t[k] as string).filter(Boolean))].sort()
  const cols: ColumnDef<TestRow, any>[] = [
    { accessorKey: 'test_id', header: 'Test', cell: c => <span className="num">{c.getValue()}</span> },
    { accessorKey: 'title', header: 'Title', cell: c => <span>{c.getValue()}{c.row.original.future_ai_domain && <> <Pill>AI</Pill></>}</span> },
    { accessorKey: 'zta_risk', header: 'ZTA risk' },
    { accessorKey: 'zta_status', header: 'ZTA status', cell: c => <span className="text-xs" title={String(c.getValue())}>{ztaStatusLabel(c.getValue() as string)}{c.row.original.skip_reason ? ` · ${c.row.original.skip_reason}` : ''}</span> },
    { accessorKey: 'evidence_basis', header: 'Evidence basis', cell: c => <span className="text-xs">{human(c.getValue())}</span> },
    { accessorKey: 'disposition', header: 'Disposition', cell: c => <span className="text-xs">{human(c.getValue())}</span> },
    { id: 'controls', header: 'Controls', accessorFn: r => r.controls.map(c => c.control).join(' '), cell: c => <span className="text-xs">{c.getValue() || human(c.row.original.home)}</span> },
  ]
  const Sel = ({ k, label, values, name = human }: { k: string; label: string; values: string[]; name?: (v: string) => string }) => (
    <label className="text-xs muted">{label}<br />
      <select value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} className="mt-0.5 rounded border hair bg-[var(--surface)] px-1.5 py-1 text-sm text-[var(--ink)]">
        <option value="">All</option>{values.map(v => <option key={v} value={v}>{name(v)}</option>)}</select></label>
  )
  return (
    <Section title={title} subtitle="Every ZTA test, including skipped and log-only tests, with its disposition. Nothing is omitted.">
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <label className="text-xs muted">Search<br /><input value={q} onChange={e => setQ(e.target.value)} placeholder="ID, title, control…"
          className="mt-0.5 w-64 rounded border hair bg-[var(--surface)] px-2 py-1 text-sm text-[var(--ink)]" /></label>
        <Sel k="disposition" label="Disposition" values={opts('disposition')} />
        <Sel k="area" label="Security area" values={pillars(d).filter(p => p.controls.length).map(p => p.id)} name={v => pillarName(d, v)} />
        <Sel k="zta_risk" label="ZTA risk" values={opts('zta_risk')} />
        <Sel k="evidence_state" label="Evidence state" values={opts('evidence_state')} />
      </div>
      <DataTable data={rows} columns={cols} globalFilter={q} />
    </Section>
  )
}

// =================================================================== Baseline (domains -> controls -> tests)
function ControlDetail({ c }: { c: Control }) {
  return (
    <div className="space-y-3 border-t hair p-4 text-sm">
      <div className="grid gap-3 md:grid-cols-2">
        <div><div className="text-xs font-semibold muted">Objective</div><p>{c.objective}</p></div>
        <div><div className="text-xs font-semibold muted">Expected state</div><p>{c.expected_state}</p></div>
        <div><div className="text-xs font-semibold muted">Result reason</div><p>{c.result_reason}</p>
          <p className="mt-1 text-xs muted">Evidence: {c.evidence_completeness.label}
            {c.evidence_completeness.unable_tests > 0 && ` · ${c.evidence_completeness.unable_tests} unable`}
            {c.evidence_completeness.not_evaluated_tests > 0 && ` · ${c.evidence_completeness.not_evaluated_tests} not evaluated`}
            {c.evidence_completeness.absent_from_export > 0 && ` · ${c.evidence_completeness.absent_from_export} absent from this export`}
            {c.evidence_completeness.not_applicable > 0 && ` · ${c.evidence_completeness.not_applicable} not applicable`}</p></div>
        <div><div className="text-xs font-semibold muted">Applicability · {c.applicability} ({human(c.applicability_reason_code)})</div><p>{c.applicability_reason}</p></div>
      </div>
      <table className="w-full text-xs">
        <thead><tr className="muted text-left"><th>Test</th><th>Role</th><th>ZTA status</th><th>Outcome</th><th>Evidence basis</th><th>Observed / note</th></tr></thead>
        <tbody>{c.evidence.map(e => (
          <tr key={e.test_id + e.role} className="border-t hair align-top">
            <td className="num py-1">{e.test_id}<div className="muted">{e.title}</div></td><td>{e.role}</td>
            <td>{e.assessment_status ?? human(e.evidence_state)}</td><td>{human(e.outcome)}</td><td>{human(e.evidence_basis)}</td>
            <td>{e.observed_summary}{e.evidence_note && <div className="muted">{e.evidence_note}</div>}</td>
          </tr>))}</tbody>
      </table>
      {c.gap_next_steps && c.gap_next_steps.how_to_assess.length > 0 && (
        <div><div className="text-xs font-semibold muted">How to assess this control</div>
          <ul className="ml-4 list-disc text-xs">{c.gap_next_steps.how_to_assess.map((h, i) => <li key={i}>{h.zta_reason} <span className="muted">({h.tests.join(', ')})</span></li>)}</ul></div>
      )}
      {c.microsoft_guidance.length > 0 && (
        <div className="text-xs"><span className="font-semibold muted">Microsoft guidance: </span>
          {c.microsoft_guidance.map(g => <a key={g.url} href={g.url} target="_blank" rel="noreferrer" className="mr-3">{g.text}</a>)}</div>
      )}
    </div>
  )
}

export function Baseline({ d, domain: area }: { d: Dashboard; domain?: string }) {
  const [open, setOpen] = useState<string | null>(null)
  const [sel, setSel] = useState(area && pillars(d).some(p => p.id === area) ? area : '')
  const groups = pillars(d).filter(p => p.controls.length && (!sel || p.id === sel))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-xl font-semibold">Baseline by security area</h1>
          <p className="text-sm muted">Baseline version {d.meta.catalogue_version}: {d.controls.length} controls. Only the checks that decide a control change its result; related checks inform.</p></div>
        <select value={sel} onChange={e => setSel(e.target.value)} aria-label="Security area" className="rounded border hair bg-[var(--surface)] px-2 py-1 text-sm">
          <option value="">All security areas</option>{pillars(d).filter(p => p.controls.length).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
      </div>
      {groups.map(p => (
        <section key={p.id} className="space-y-2">
          <h2 className="text-sm font-semibold">{p.name} <span className="font-normal muted">· {p.controls.length} controls</span></h2>
          {p.controls.map(c => (
            <div key={c.id} className="card">
              <button onClick={() => setOpen(open === c.id ? null : c.id)} aria-expanded={open === c.id}
                className="grid w-full grid-cols-[7rem_1fr_auto_auto] items-center gap-3 p-3 text-left text-sm">
                <span className="num text-xs muted">{c.id}</span><span className="font-medium">{c.name}</span>
                <Pill>{c.tier}</Pill><ResultBadge result={c.control_result} assurance={c.assurance}
                  completeness={`${c.evidence_completeness.evaluated_tests}/${c.evidence_completeness.applicable_tests} tests evaluated`} />
              </button>
              {open === c.id && <ControlDetail c={c} />}
            </div>
          ))}
        </section>
      ))}
    </div>
  )
}

// =================================================================== Correlation
export function Correlation({ d }: { d: Dashboard }) {
  const label = (l: string) => l === 'evidenced_shared_configuration' ? <Pill tone="accent">evidenced: shared configuration object</Pill> : <Pill>potential common weakness</Pill>
  return (
    <div className="space-y-4">
      <div><h1 className="text-xl font-semibold">Correlation groups</h1>
        <p className="text-sm muted">Only evidenced links (same configuration object, per ZTA logs) may be scored as one issue (G3 pending). Potential groups are context. Root causes stay "potential" unless the export proves them.</p></div>
      {d.correlation.groups.map(g => (
        <Section key={g.id} title={g.title} subtitle={<>{label(g.label)} <span className="ml-2 text-xs">root cause: {g.root_cause_status}</span></>}>
          <p className="text-sm">{g.rationale}</p>
          <p className="mt-2 text-xs muted">Controls: {g.controls.join(', ')} · ZTA tests: {g.tests.join(', ')}</p>
          {g.log_evidence && Object.keys(g.log_evidence).length > 0 && (
            <details className="mt-2 text-xs"><summary className="cursor-pointer muted">Log evidence (file and line per test)</summary>
              <ul className="mt-1 space-y-0.5">{Object.entries(g.log_evidence).map(([t, refs]) => refs.map(r => (
                <li key={t + r.resource} className="num">{t}: {r.resource} - {r.log}:{r.line}</li>)))}</ul></details>)}
        </Section>
      ))}
      <Section title="Corroboration" subtitle="Evidence from one test that independently reports another control's weakness.">
        <ul className="space-y-1 text-sm">{d.correlation.corroborations.map((c, i) => (
          <li key={i}><span className="num">{c.source_test}</span> → {c.control}: “{c.evidence_rows.join('; ')}”</li>))}</ul>
        {Object.entries(d.correlation.redundant_controls).map(([k, v]) => (
          <p key={k} className="mt-2 text-xs muted">{k} is not ranked independently: its deviation is fully explained by {v.explained_by_controls.join(', ')}.</p>))}
      </Section>
    </div>
  )
}

// =================================================================== Evidence quality
export function EvidenceQuality({ d }: { d: Dashboard }) {
  const eq = d.evidence_quality
  const byBasis = Object.entries(eq.summary.by_basis).sort((a, b) => b[1] - a[1])
  const maxB = Math.max(...byBasis.map(b => b[1]))
  const cols: ColumnDef<TestRow, any>[] = [
    { accessorKey: 'test_id', header: 'Test', cell: c => <span className="num">{c.getValue()}</span> },
    { accessorKey: 'title', header: 'Title' },
    { accessorKey: 'zta_status', header: 'ZTA status' },
    { accessorKey: 'evidence_basis', header: 'What the result proves', cell: c => human(c.getValue()) },
    { accessorKey: 'evidence_rule', header: 'Rule', cell: c => <span className="num text-xs">{c.getValue()}</span> },
    { accessorKey: 'evidence_note', header: 'Note', cell: c => <span className="text-xs">{c.getValue()}</span> },
  ]
  return (
    <div className="space-y-5">
      <div><h1 className="text-xl font-semibold">Evidence quality</h1>
        <p className="text-sm muted">A ZTA "Failed" is not automatically a vulnerability, and a "Passed" is not automatically a configured control. Rules {eq.rules_version}.</p></div>
      {d.compatibility && (
        <Section title="Compatibility" subtitle={`Schema profile ${d.compatibility.profile} (validated on ZTA ${d.compatibility.validated_zta_versions.join(', ')}); this export: ZTA ${d.compatibility.profile_selection.zta_version}${d.compatibility.profile_selection.version_supported ? '' : ' (outside every profile range)'}.`}>
          {d.compatibility.warnings.length === 0 ? <p className="text-sm">No compatibility issues: every field, value and section matched the schema profile.</p> : (
            <ul className="space-y-1 text-sm">{d.compatibility.warnings.map((w, i) => (
              <li key={i}><Pill tone="warn">{human(w.code)}</Pill> {w.message}
                {w.test_ids && <span className="ml-1 text-xs muted">({w.count} test{w.count === 1 ? '' : 's'}: {w.test_ids.join(', ')}{(w.count ?? 0) > w.test_ids.length ? ', …' : ''})</span>}</li>))}</ul>
          )}
          {d.compatibility.missing_optional_sections.length > 0 && <p className="mt-2 text-xs muted">Optional sections absent: {d.compatibility.missing_optional_sections.join(', ')}</p>}
        </Section>
      )}
      <Section title="What each evaluated result actually proves" subtitle="Number of evaluated tests per evidence basis.">
        <div className="space-y-1.5">{byBasis.map(([k, n]) => (
          <div key={k} className="grid grid-cols-[14rem_1fr_3rem] items-center gap-3 text-sm">
            <span>{human(k)}</span>
            <div className="h-3 rounded-r" style={{ width: `${(n / maxB) * 100}%`, background: k === 'verified_config' ? 'var(--seq)' : 'var(--neutral)' }} />
            <span className="num text-right">{n}</span></div>))}</div>
      </Section>
      {eq.conflicts.length > 0 && (
        <Section title="Conflicting results" subtitle="Surfaced, never hidden.">
          {eq.conflicts.map(c => <p key={c.topic} className="text-sm"><b>{c.description}:</b> passed {c.passed_tests.join(', ')} vs failed {c.failed_tests.join(', ')}. {c.explanation}</p>)}
        </Section>
      )}
      <Section title="Evaluated tests and their evidence basis"><DataTable data={eq.tests} columns={cols} pageSize={20} /></Section>
      <Section title="Evidence gaps: how to assess what the export could not see" subtitle="ZTA's own skip reasons, grouped per control.">
        <div className="space-y-2 text-sm">{eq.evidence_gaps.map(g => (
          <div key={g.control_id}><b>{g.control_id}</b> {g.control_name} <Pill>{g.tier}</Pill>
            <ul className="ml-4 list-disc text-xs muted">{g.how_to_assess.map((h, i) => <li key={i}>{h.zta_reason} ({h.tests.length} test{h.tests.length > 1 ? 's' : ''})</li>)}</ul></div>))}</div>
      </Section>
    </div>
  )
}

// =================================================================== Exports
export function Exports({ runId, files }: { runId: string; files: { name: string; bytes: number }[] }) {
  return (
    <Section title="Exports" subtitle="Generated from the same redacted report data as this dashboard.">
      {files.length === 0 ? <p className="text-sm muted">No exports generated for this run yet.</p> : (
        <ul className="space-y-1 text-sm">{files.map(f => (
          <li key={f.name}><button className="underline" style={{ color: 'var(--accent)' }} onClick={() => downloadExport(runId, f.name)}>{f.name}</button> <span className="num text-xs muted">{(f.bytes / 1024).toFixed(1)} KB</span></li>))}</ul>
      )}
    </Section>
  )
}
