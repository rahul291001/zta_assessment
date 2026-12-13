// User-facing MVP pages. The engine's numerical scores are not shown here; they live only under
// Technical details (prioritisation tab) for analysts and maintainers.
import { Fragment, type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { apiFetch, downloadExport, generateReport, uploadWithProgress } from './api'
import {
  AssessmentOverview, Card, ControlRow, DataClassBadge, Empty, FindingCard, FindingSection, LimitationsList,
  PageHeader, PillarBreakdown, StatusBadge, StatusLegend, Tag,
} from './components'
import {
  allIssues, BASIS_LABEL, controlStatus, dataClassLabel, displayTitle, findingGroups, whyItMatters, fmtDate, issueLabel, label, limitations,
  OUTCOME_LABEL, overviewCounts, pillarOf, pillars, plainStatus, SKIP_LABEL, STATUS, type StatusKey, tierLabel, ztaStatusLabel,
} from './model'
import type { Assessment, Control, Dashboard, Issue, Recommendation } from './types'
import { Baseline, Correlation, EvidenceQuality, Exports, FindingsExplorer, Overview, Priorities } from './views'

export type Nav = (path: string) => void
const enc = encodeURIComponent

// =================================================================== Dashboard
export function DashboardPage({ assessments, current, a, d, nav, onSelect }: {
  assessments: Assessment[]; current: string | null; a?: Assessment; d: Dashboard | null; nav: Nav; onSelect: (id: string) => void
}) {
  const completed = assessments.filter(x => x.status === 'completed')
  if (!completed.length)
    return (<>
      <PageHeader title="Dashboard" subtitle="How well this organisation's Microsoft 365 security is set up, in one page." />
      <Empty title="No assessments yet" action={<button className="btn btn-primary" onClick={() => nav('#/new')}>Create your first assessment</button>}>
        Upload the results file from Microsoft's Zero Trust Assessment. Oreta compares it with its list of security
        controls and explains what needs fixing, most important first.
      </Empty>
    </>)
  return (
    <>
      <PageHeader title="Dashboard" subtitle="How well this organisation's Microsoft 365 security is set up, in one page."
        actions={<>
          {completed.length > 1 && <AssessmentPicker items={completed} value={current} onChange={onSelect} />}
          <button className="btn btn-primary" onClick={() => nav('#/new')}>New assessment</button>
        </>} />
      {!d ? <p className="muted">Loading assessment…</p> : <DashboardBody a={a} d={d} nav={nav} runId={current!} />}
    </>
  )
}

function DashboardBody({ a, d, nav, runId }: { a?: Assessment; d: Dashboard; nav: Nav; runId: string }) {
  const g = findingGroups(d), c = overviewCounts(d), lim = limitations(d)
  const others = g.mandatory.length + g.recommended.length + g.advanced.length
  const open = (i: Issue) => nav(`#/a/${enc(runId)}/finding/${enc(i.issue_id)}`)
  return (
    <div className="space-y-5">
      <AssessmentOverview d={d} a={a} />
      <div className="grid gap-5 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Card title="Fix these first"
            subtitle={g.priority.length ? `The ${g.priority.length} most important things to fix${others ? `, out of ${g.priority.length + others} in total` : ''}. Most important first.`
              : 'Nothing was found that needs fixing urgently.'}
            actions={<button className="btn btn-secondary text-sm" onClick={() => nav(`#/a/${enc(runId)}`)}>See everything</button>}>
            <div className="grid gap-3 md:grid-cols-2">
              {g.priority.slice(0, 4).map(i => <FindingCard key={i.issue_id} d={d} issue={i} compact onOpen={() => open(i)} />)}
            </div>
            {!g.priority.length && <p className="text-sm muted">See the full results for possible issues and for what could not be checked.</p>}
          </Card>
        </div>
        <div className="space-y-5">
          <Card title="Good to know" subtitle="Things that limited what we could check.">
            <LimitationsList items={lim} max={4} onMore={() => nav(`#/a/${enc(runId)}/limitations`)} />
          </Card>
          <Card title="Next steps">
            <ol className="space-y-3 text-sm">
              <NextStep n={1} onClick={() => nav(`#/a/${enc(runId)}`)}>Go through the {g.priority.length} most important findings and what we recommend for each.</NextStep>
              {c.notAssessed > 0 && <NextStep n={2} onClick={() => nav(`#/a/${enc(runId)}/limitations`)}>{c.notAssessed} security controls could not be checked. See why, and how to check them next time.</NextStep>}
              <NextStep n={c.notAssessed > 0 ? 3 : 2} onClick={() => nav('#/reports')}>Create the Word report to share the results.</NextStep>
            </ol>
          </Card>
        </div>
      </div>
      <PillarBreakdown d={d} onOpen={p => nav(`#/a/${enc(runId)}/controls/${p}`)} />
    </div>
  )
}

function NextStep({ n, children, onClick }: { n: number; children: ReactNode; onClick: () => void }) {
  return (
    <li className="flex gap-3">
      <span className="num inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold" style={{ background: 'var(--accent-soft)' }}>{n}</span>
      <button onClick={onClick} className="text-left hover:underline">{children}</button>
    </li>
  )
}

export function AssessmentPicker({ items, value, onChange }: { items: Assessment[]; value: string | null; onChange: (id: string) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm"><span className="muted">Assessment</span>
      <select value={value ?? ''} onChange={e => onChange(e.target.value)} className="field max-w-72">
        {items.map(x => <option key={x.run_id} value={x.run_id}>{x.organisation} · {x.assessment}</option>)}
      </select></label>
  )
}

// =================================================================== Assessments list
const STATUS_TAG: Record<Assessment['status'], { text: string; tone: 'accent' | 'warn' | 'critical' | 'neutral' }> = {
  completed: { text: 'Completed', tone: 'accent' }, processing: { text: 'Processing', tone: 'neutral' },
  failed: { text: 'Failed', tone: 'critical' }, incompatible: { text: 'File not recognised', tone: 'critical' },
}
export function AssessmentsPage({ assessments, nav, onRefresh }: { assessments: Assessment[]; nav: Nav; onRefresh: () => void }) {
  return (
    <>
      <PageHeader title="Assessments" subtitle="All assessments saved on this computer. Each one is kept separately."
        actions={<><button className="btn btn-secondary" onClick={onRefresh}>Refresh</button>
          <button className="btn btn-primary" onClick={() => nav('#/new')}>New assessment</button></>} />
      {!assessments.length ? <Empty title="No assessments yet" action={<button className="btn btn-primary" onClick={() => nav('#/new')}>New assessment</button>} /> : (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b hair text-left text-xs muted">
              {['Organisation', 'Assessment', 'Date', 'Microsoft version', 'Type of data', 'Status', 'Results', ''].map(h => <th key={h} className="px-4 py-3 font-semibold">{h}</th>)}
            </tr></thead>
            <tbody>{assessments.map(x => (
              <tr key={x.run_id} className="border-b hair align-top last:border-b-0">
                <td className="px-4 py-3 font-medium">{x.organisation}</td>
                <td className="px-4 py-3">{x.assessment}</td>
                <td className="px-4 py-3 whitespace-nowrap">{fmtDate(x.zta_executed_at)}</td>
                <td className="px-4 py-3">{x.zta_version ?? '—'}</td>
                <td className="px-4 py-3"><DataClassBadge value={x.data_class} /></td>
                <td className="px-4 py-3"><Tag tone={STATUS_TAG[x.status].tone}>{STATUS_TAG[x.status].text}</Tag>
                  {x.status_text && <div className="mt-1 max-w-xs text-xs muted">{x.status_text}</div>}</td>
                <td className="px-4 py-3 text-xs muted whitespace-nowrap">{x.status === 'completed'
                  ? <>{x.priority_findings} top · {x.deviations} need fixing · {x.not_assessed} not checked</> : '—'}</td>
                <td className="px-4 py-3 text-right">{x.status === 'completed' &&
                  <button className="btn btn-secondary text-sm" onClick={() => nav(`#/a/${enc(x.run_id)}`)}>View results</button>}</td>
              </tr>))}</tbody>
          </table>
        </div>)}
    </>
  )
}

// =================================================================== New assessment
const LABEL_RE = /^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$/
const CLASSES = [
  { v: 'test_tenant', t: 'Test environment', s: 'A test or lab Microsoft 365 environment we are allowed to use.' },
  { v: 'synthetic', t: 'Sample data', s: 'Made-up data for demos and testing.' },
  { v: 'customer', t: 'Customer', s: 'A real organisation\'s data. You need their written permission (approval reference).' },
]
const UPLOAD_ERRORS: Record<number, string> = {
  413: 'The file is larger than the 500 MB upload limit.',
  409: 'This assessment name is already used for a different export, or another upload is still being processed for it. Choose a new assessment name.',
  400: 'This file is not a Microsoft Zero Trust Assessment results file.',
  401: 'Your session has expired. Restart Oreta with `oreta serve` and open the new link.',
}

export function NewAssessmentPage({ onDone }: { onDone: (runId: string) => void }) {
  const [f, setF] = useState({ organisation: '', assessment: '', data_class: '', authorisation_ref: '', baseline: '' })
  const [bls, setBls] = useState<{ id: string; name: string; description: string; version: string; controls: number; default: boolean; archived: boolean }[]>([])
  useEffect(() => {
    apiFetch('/api/baselines').then(r => r.ok ? r.json() : []).then(l => {
      const active = (l as typeof bls).filter(b => !b.archived)
      setBls(active); setF(x => ({ ...x, baseline: x.baseline || (active.find(b => b.default)?.id ?? active[0]?.id ?? '') }))
    }).catch(() => setBls([]))
  }, [])
  const [file, setFile] = useState<File | null>(null)
  const [phase, setPhase] = useState<'form' | 'uploading' | 'analysing'>('form')
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [touched, setTouched] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const problems = [
    !LABEL_RE.test(f.organisation) && 'Enter an organisation name (1–64 letters, digits, spaces, dots, dashes or underscores; start with a letter or digit).',
    !LABEL_RE.test(f.assessment) && 'Enter an assessment name (same rules as the organisation name).',
    !f.data_class && 'Choose the type of data.',
    f.data_class === 'customer' && f.authorisation_ref.trim().length < 3 && 'Customer data needs the customer\'s approval reference (at least 3 characters).',
    !file && 'Select the Microsoft results file (.zip).',
    file && !file.name.toLowerCase().endsWith('.zip') && 'The results file must be a .zip file.',
  ].filter(Boolean) as string[]
  const busy = phase !== 'form'

  async function start() {
    setTouched(true); setError(null)
    if (problems.length) return
    const body = new FormData()
    body.append('file', file!)
    Object.entries(f).forEach(([k, v]) => { if (v && (k !== 'authorisation_ref' || f.data_class === 'customer')) body.append(k, v.trim()) })
    setPhase('uploading'); setProgress(0)
    try {
      const r = await uploadWithProgress(body, p => { setProgress(p); if (p >= 1) setPhase('analysing') })
      const j = r.json
      if (r.status === 200 && j.ok !== false && typeof j.run_id === 'string') { onDone(j.run_id); return }
      const detail = typeof j.detail === 'string' ? j.detail : typeof j.error === 'string' ? j.error : ''
      setError(r.status === 422 && j.error ? `The file was not accepted: ${detail}`
        : `${UPLOAD_ERRORS[r.status] ?? 'The assessment could not be created.'}${detail ? ` (${detail})` : ''}`)
    } catch {
      setError('Oreta could not be reached. Check that `oreta serve` is still running.')
    }
    setPhase('form')
  }

  return (
    <>
      <PageHeader title="New assessment" subtitle="Upload the results file from Microsoft's Zero Trust Assessment. Oreta reads it on this computer; nothing is sent anywhere." />
      <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
        <div className="card space-y-6 p-6">
          <Step n={1} title="Name the assessment">
            <div className="grid gap-4 md:grid-cols-2">
              <Field label="Organisation name" hint="Your own label, e.g. Contoso">
                <input className="field w-full" maxLength={64} value={f.organisation} disabled={busy}
                  onChange={e => setF({ ...f, organisation: e.target.value })} /></Field>
              <Field label="Assessment name" hint="e.g. Q1 2027 baseline">
                <input className="field w-full" maxLength={64} value={f.assessment} disabled={busy}
                  onChange={e => setF({ ...f, assessment: e.target.value })} /></Field>
            </div>
          </Step>
          <Step n={2} title="What kind of data is it?">
            <div role="radiogroup" aria-label="Type of data" className="grid gap-2 md:grid-cols-3">
              {CLASSES.map(c => (
                <button key={c.v} role="radio" aria-checked={f.data_class === c.v} disabled={busy}
                  onClick={() => setF({ ...f, data_class: c.v })}
                  className="rounded-lg border p-3 text-left text-sm"
                  style={{ borderColor: f.data_class === c.v ? 'var(--accent)' : 'var(--hairline)', background: f.data_class === c.v ? 'var(--accent-soft)' : 'transparent' }}>
                  <div className="font-semibold">{c.t}</div><div className="mt-0.5 text-xs muted">{c.s}</div></button>))}
            </div>
            {f.data_class === 'customer' && (
              <div className="mt-3"><Field label="Customer approval reference" hint="The reference of the customer's permission to assess their data. Saved with the assessment; never shown in reports.">
                <input className="field w-full" value={f.authorisation_ref} disabled={busy}
                  onChange={e => setF({ ...f, authorisation_ref: e.target.value })} /></Field></div>)}
          </Step>
          {bls.length > 1 && <Step n={3} title="Which baseline should it be compared with?">
            <div role="radiogroup" aria-label="Baseline" className="grid gap-2 md:grid-cols-2">
              {bls.map(b => (
                <button key={b.id} role="radio" aria-checked={f.baseline === b.id} disabled={busy}
                  onClick={() => setF({ ...f, baseline: b.id })} className="rounded-lg border p-3 text-left text-sm"
                  style={{ borderColor: f.baseline === b.id ? 'var(--accent)' : 'var(--hairline)', background: f.baseline === b.id ? 'var(--accent-soft)' : 'transparent' }}>
                  <div className="font-semibold">{b.name}{b.default ? ' (default)' : ''}</div>
                  <div className="mt-0.5 text-xs muted">{b.description || `${b.controls} security controls`} · version {b.version}</div></button>))}
            </div>
          </Step>}
          <Step n={bls.length > 1 ? 4 : 3} title="Choose the Microsoft results file">
            <div className="rounded-lg border border-dashed p-5 text-center text-sm" style={{ borderColor: 'var(--axis)' }}
              onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (!busy && e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]) }}>
              {file ? <div><b>{file.name}</b> <span className="muted num">({(file.size / 1048576).toFixed(1)} MB)</span></div>
                : <div className="muted">Drop the results .zip file here, or</div>}
              <button className="btn btn-secondary mt-2 text-sm" disabled={busy} onClick={() => input.current?.click()}>{file ? 'Choose another file' : 'Choose file'}</button>
              <input ref={input} type="file" accept=".zip" className="hidden" onChange={e => e.target.files?.[0] && setFile(e.target.files[0])} />
              <p className="mt-2 text-xs muted">The .zip file that Microsoft's Zero Trust Assessment tool creates (up to 500 MB).
                If you have a folder instead, zip it first.</p>
            </div>
          </Step>
          {touched && problems.length > 0 && (
            <div role="alert" className="rounded-lg p-3 text-sm" style={{ background: 'color-mix(in srgb, var(--warning) 18%, transparent)' }}>
              <b>Before you start:</b><ul className="ml-5 mt-1 list-disc">{problems.map(p => <li key={p}>{p}</li>)}</ul></div>)}
          {error && <div role="alert" className="rounded-lg border p-3 text-sm" style={{ borderColor: 'var(--critical)' }}><b>Assessment not created.</b> {error}</div>}
          {busy ? <Progress phase={phase} progress={progress} /> : (
            <div className="flex justify-end"><button className="btn btn-primary" onClick={start}>Start assessment</button></div>)}
        </div>
        <aside className="card h-fit space-y-3 p-5 text-sm">
          <div className="font-semibold">What happens next</div>
          <ol className="ml-4 list-decimal space-y-1.5 muted">
            <li>We check the file is safe and is a Microsoft results file.</li>
            <li>We look at what each of Microsoft's checks really proves.</li>
            <li>We compare the results with Oreta's list of security controls.</li>
            <li>We put the issues in order of importance and add Microsoft's advice.</li>
            <li>We hide names (people, devices, domains) in everything you can view or download.</li>
          </ol>
          <p className="text-xs muted">Each assessment is saved separately. Use one results file per assessment name.</p>
        </aside>
      </div>
    </>
  )
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (<div><div className="mb-3 flex items-center gap-2">
    <span className="num inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold" style={{ background: 'var(--accent)', color: 'var(--on-accent)' }}>{n}</span>
    <h2 className="font-semibold">{title}</h2></div>{children}</div>)
}
function Field({ label: l, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="block text-sm"><span className="font-medium">{l}</span>{children}{hint && <span className="mt-1 block text-xs muted">{hint}</span>}</label>
}
function Progress({ phase, progress }: { phase: string; progress: number }) {
  return (
    <div aria-live="polite" className="space-y-2 text-sm">
      <div className="flex justify-between"><span>{phase === 'uploading' ? 'Uploading the file…' : 'Reading the results and working out what needs fixing…'}</span>
        {phase === 'uploading' && <span className="num muted">{Math.round(progress * 100)}%</span>}</div>
      <div className="h-2 overflow-hidden rounded" style={{ background: 'var(--surface-2)' }}>
        <div className={`h-2 rounded ${phase === 'analysing' ? 'indeterminate' : ''}`} style={{ width: phase === 'uploading' ? `${progress * 100}%` : '35%', background: 'var(--accent)' }} /></div>
      {phase === 'analysing' && <p className="text-xs muted">Large files can take a few minutes. Keep this page open.</p>}
    </div>
  )
}

// =================================================================== Assessment results
const SECTIONS = [['summary', 'Summary'], ['findings', 'What needs fixing'], ['actions', 'What to do'],
  ['controls', 'All security controls'], ['limitations', 'Good to know']] as const

export function ResultsPage({ d, a, runId, nav, focus, focusArg }: { d: Dashboard; a?: Assessment; runId: string; nav: Nav; focus?: string; focusArg?: string }) {
  const g = findingGroups(d)
  const open = (i: Issue) => nav(`#/a/${enc(runId)}/finding/${enc(i.issue_id)}`)
  const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })
  // deep links such as #/a/<id>/limitations scroll to their section once rendered
  useEffect(() => {
    if (!focus) return
    const t = setTimeout(() => document.getElementById(focus)?.scrollIntoView({ behavior: 'smooth' }), 50)
    return () => clearTimeout(t)
  }, [focus, focusArg])
  return (
    <>
      <PageHeader title={a ? `${a.organisation} · ${a.assessment}` : 'Assessment results'}
        subtitle={<>Microsoft Zero Trust Assessment of {fmtDate(d.meta.zta_executed_at)} · <DataClassBadge value={d.meta.data_class} /></>}
        actions={<><button className="btn btn-secondary" onClick={() => nav(`#/a/${enc(runId)}/technical/prioritisation`)}>Details for IT specialists</button>
          <button className="btn btn-primary" onClick={() => nav('#/reports')}>Create Word report</button></>} />
      <nav aria-label="Sections" className="sticky top-0 z-10 -mx-1 mb-5 flex gap-1 overflow-x-auto border-b hair px-1 py-2 text-sm" style={{ background: 'var(--page)' }}>
        {SECTIONS.map(([k, t]) => <button key={k} onClick={() => jump(k)} className="whitespace-nowrap rounded-md px-3 py-1.5 hover:bg-[var(--surface-2)]">{t}</button>)}
      </nav>
      <div className="space-y-6">
        <div id="summary" className="scroll-mt-16 space-y-5">
          <AssessmentOverview d={d} a={a} />
          <PillarBreakdown d={d} onOpen={p => { nav(`#/a/${enc(runId)}/controls/${p}`) }} />
        </div>
        <Card id="findings" title="What needs fixing"
          subtitle="Each item is something that is not set up as it should be. Settings that are changed in the same place are grouped together. Most important first.">
          <div className="space-y-6">
            {(['priority', 'mandatory', 'recommended', 'advanced', 'unconfirmed'] as const).map(k =>
              <FindingSection key={k} d={d} group={k} items={g[k]} onOpen={open} />)}
            {!allIssues(d).length && <p className="text-sm muted">Nothing that could be checked needs fixing. Anything that could not be checked is not proven to be OK.</p>}
          </div>
        </Card>
        <ActionPlan d={d} id="actions" onOpen={open} />
        <ControlsBrowser key={focus === 'controls' ? focusArg : ''} d={d} id="controls" initialPillar={focus === 'controls' ? focusArg : undefined} />
        <Card id="limitations" title="Good to know" subtitle="Things that limited what we could check. Anything we could not check is never counted as OK.">
          <LimitationsList items={limitations(d)} />
          <GapList d={d} />
        </Card>
      </div>
    </>
  )
}

function ActionPlan({ d, id, onOpen }: { d: Dashboard; id: string; onOpen: (i: Issue) => void }) {
  const items = findingGroups(d).priority
  return (
    <Card id={id} title="What to do"
      subtitle="Microsoft's own advice for the most important issues, in order. Open an issue to see every step and link.">
      {!items.length ? <p className="text-sm muted">Nothing urgent to do.</p> : (
        <ol className="space-y-4">{items.map(i => {
          const steps = i.recommendations.flatMap(r => r.actions)
          return (
            <li key={i.issue_id} className="grid grid-cols-[2rem_1fr] gap-2 text-sm">
              <span className="num text-base font-semibold muted">{i.top_rank}</span>
              <div>
                <button className="font-semibold hover:underline text-left" onClick={() => onOpen(i)}>{displayTitle(i)}</button>
                {i.group_recommendation && <p className="text-xs muted">Fix together: these settings are all changed in the same place.</p>}
                {steps.length ? (
                  <ul className="ml-4 mt-1 list-disc space-y-0.5">{steps.slice(0, 3).map((a, k) => <li key={k}>{a.step}</li>)}
                    {steps.length > 3 && <li className="list-none -ml-4"><button className="text-xs underline" style={{ color: 'var(--accent)' }} onClick={() => onOpen(i)}>+{steps.length - 3} more steps</button></li>}</ul>
                ) : <p className="text-xs muted">Microsoft gives no steps for this one; open it to see how it should be set up.</p>}
              </div>
            </li>)
        })}</ol>)}
    </Card>
  )
}

function ControlsBrowser({ d, id, initialPillar }: { d: Dashboard; id: string; initialPillar?: string }) {
  const ps = pillars(d).filter(p => p.controls.length)
  const [pillar, setPillar] = useState(initialPillar ?? '')
  const [status, setStatus] = useState<'' | StatusKey>('')
  const [open, setOpen] = useState<string | null>(null)
  const controls = d.controls.filter(c => (!pillar || pillarOf(c) === pillar) && (!status || controlStatus(c) === status))
  const present = [...new Set(d.controls.map(controlStatus))]
  return (
    <Card id={id} title="All security controls"
      subtitle="Everything Oreta expects to be set up, with its result. Click one to see the proof behind it."
      actions={<div className="flex flex-wrap gap-2">
        <select aria-label="Security area" className="field" value={pillar} onChange={e => setPillar(e.target.value)}>
          <option value="">All security areas</option>{ps.map(p => <option key={p.id} value={p.id}>{p.name} ({p.controls.length})</option>)}</select>
        <select aria-label="Result" className="field" value={status} onChange={e => setStatus(e.target.value as StatusKey)}>
          <option value="">All results</option>{present.map(k => <option key={k} value={k}>{STATUS[k].label}</option>)}</select>
      </div>}>
      <div>{controls.map(c => (
        <ControlRow key={c.id} c={c} open={open === c.id} onToggle={() => setOpen(open === c.id ? null : c.id)}>
          <div className="space-y-3 px-1 pb-4"><ControlEvidence c={c} /></div>
        </ControlRow>))}
        {!controls.length && <p className="py-3 text-sm muted">Nothing matches these filters.</p>}</div>
      <div className="mt-4 border-t hair pt-3"><StatusLegend keys={present} /></div>
    </Card>
  )
}

function GapList({ d }: { d: Dashboard }) {
  const gaps = d.evidence_quality.evidence_gaps
  if (!gaps.length) return null
  return (
    <details className="mt-5 text-sm">
      <summary className="cursor-pointer font-medium">How to check the {gaps.length} security controls we could not check</summary>
      <p className="mt-2 text-xs muted">The reasons come from Microsoft's assessment.</p>
      <ul className="mt-2 space-y-2">{gaps.map(g => (
        <li key={g.control_id}><span className="num text-xs muted">{g.control_id}</span> {g.control_name} <Tag>{tierLabel(g.tier)}</Tag>
          <ul className="ml-4 list-disc text-xs muted">{g.how_to_assess.map((h, i) => <li key={i}>{h.zta_reason} ({h.tests.length} check{h.tests.length > 1 ? 's' : ''})</li>)}</ul></li>))}</ul>
    </details>
  )
}

// =================================================================== control evidence (shared)
function ControlEvidence({ c }: { c: Control }) {
  const direct = c.evidence.filter(e => e.role === 'direct')
  const related = c.evidence.filter(e => e.role === 'related')
  const unassessed = c.evidence.filter(e => e.role === 'unassessed')
  const k = controlStatus(c)
  return (
    <div className="space-y-3 text-sm">
      <div className="grid gap-3 md:grid-cols-2">
        <div><div className="text-xs font-semibold muted">How it should be set up</div><p>{c.expected_state}</p></div>
        <div><div className="text-xs font-semibold muted">Result</div><p><StatusBadge k={k} /></p>
          <p className="mt-1 text-xs muted">{STATUS[k].help}</p></div>
      </div>
      {direct.length > 0 && <EvidenceTable rows={direct} caption="Microsoft checks that decide this result" />}
      {(related.length > 0 || unassessed.length > 0) && (
        <details className="text-xs"><summary className="cursor-pointer muted">
          {unassessed.length} check{unassessed.length === 1 ? '' : 's'} did not run{related.length ? ` · ${related.length} related (for information)` : ''}</summary>
          <ul className="mt-2 space-y-1">
            {unassessed.map(e => <li key={'u' + e.test_id}><span className="num">{e.test_id}</span> {e.title} <span className="muted">· did not run: {label(SKIP_LABEL, e.evidence_state)}</span></li>)}
            {related.map(e => <li key={'r' + e.test_id}><span className="num">{e.test_id}</span> {e.title} <span className="muted">· related: {label(OUTCOME_LABEL, e.outcome)}</span></li>)}
          </ul></details>)}
    </div>
  )
}

function EvidenceTable({ rows, caption }: { rows: Control['evidence']; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <div className="mb-1 text-xs font-semibold muted">{caption}</div>
      <table className="w-full text-xs">
        <thead><tr className="border-b hair text-left muted"><th className="py-1 pr-2">Microsoft check</th><th className="pr-2">Microsoft's result</th><th className="pr-2">What it means</th><th className="pr-2">How reliable</th><th>What was found</th></tr></thead>
        <tbody>{rows.map(e => (
          <tr key={e.test_id + e.role} className="border-b hair align-top last:border-b-0">
            <td className="py-1.5 pr-2"><span className="num font-medium">{e.test_id}</span><div className="muted">{e.title}</div></td>
            <td className="pr-2">{ztaStatusLabel(e.assessment_status)}</td>
            <td className="pr-2">{label(OUTCOME_LABEL, e.outcome)}</td>
            <td className="pr-2">{label(BASIS_LABEL, e.evidence_basis)}</td>
            <td>{e.observed_summary ?? '—'}{e.evidence_note && e.evidence_basis !== 'verified_config' && <div className="muted">{e.evidence_note}</div>}</td>
          </tr>))}</tbody>
      </table>
    </div>
  )
}

// =================================================================== Finding detail
export function FindingPage({ d, runId, issueId, nav }: { d: Dashboard; runId: string; issueId: string; nav: Nav }) {
  const issue = allIssues(d).find(i => i.issue_id === issueId)
  const ctl = useMemo(() => Object.fromEntries(d.controls.map(c => [c.id, c])) as Record<string, Control>, [d])
  const back = <button className="mb-4 text-sm hover:underline" style={{ color: 'var(--accent)' }} onClick={() => nav(`#/a/${enc(runId)}`)}>← Back to results</button>
  if (!issue) return <>{back}<Empty title="Not found">This item is not part of the selected assessment.</Empty></>
  const members = issue.controls.map(id => ({ c: ctl[id], r: issue.recommendations.find(r => r.control_id === id) })).filter(m => m.c)
  const multi = members.length > 1
  const sub = (c: Control) => multi ? <h4 className="mb-1 mt-3 text-sm font-semibold first:mt-0" title={c.id}>{c.name}</h4> : null
  const caveats = members.flatMap(m => (m.r?.caveats ?? []).map(cv => ({ ...cv, control: m.c.id })))
  const redaction = d.meta.redaction_coverage?.free_text_limitations ?? []
  return (
    <>
      {back}
      <div className="mb-5">
        <div className="flex flex-wrap gap-2 text-xs">
          <Tag tone={issue.top_rank ? 'accent' : issue.confirmed ? 'neutral' : 'warn'}>{issueLabel(issue)}</Tag>
          <Tag title="How important this is: Required, Recommended or Optional">{tierLabel(issue.max_tier)}</Tag>
          <Tag tone={issue.confirmed ? 'critical' : 'warn'}>{issue.confirmed ? 'Needs fixing' : 'Possible issue: weak proof'}</Tag>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">{displayTitle(issue)}</h1>
        <p className="mt-1 text-sm muted">{multi
          ? `${members.length} security controls are affected. Their settings are all changed in the same place, so they can be fixed together.`
          : members[0]?.c.name ?? ''}</p>
        {plainStatus(issue) && <p className="mt-1 text-sm muted">{plainStatus(issue)}</p>}
      </div>
      <div className="space-y-5">
        <Card title="What did we find?">
          {issue.group_recommendation && <p className="mb-3 rounded-lg p-3 text-sm" style={{ background: 'var(--accent-soft)' }}>{issue.group_recommendation.summary}</p>}
          {members.map(({ c, r }) => (
            <Fragment key={c.id}>{sub(c)}
              <dl className="grid gap-x-6 gap-y-2 text-sm md:grid-cols-[9rem_1fr]">
                <dt className="muted">Should be</dt><dd>{c.expected_state}</dd>
                <dt className="muted">Is now</dt><dd>{r?.observed_state.length ? <ul className="space-y-1">{r.observed_state.map(o =>
                  <li key={o.test_id}>{o.result} <span className="num text-xs muted">(Microsoft check {o.test_id})</span></li>)}</ul> : c.result_reason}</dd>
                <dt className="muted">Result</dt><dd><StatusBadge k={controlStatus(c)} /></dd>
              </dl></Fragment>))}
        </Card>
        <Card title="Why does it matter?">
          {members.map(({ c }) => (<Fragment key={c.id}>{sub(c)}<p className="text-sm">{whyItMatters(c)}</p>
            {whyItMatters(c) !== c.objective && <p className="mt-1 text-xs muted">Goal: {c.objective}</p>}</Fragment>))}
          <p className="mt-3 text-xs muted">This explains why the setting is important. It does not mean an attack happened: the assessment only looks at
            how things are set up.{issue.correlation && ' The items are grouped only because they are changed in the same place.'}</p>
        </Card>
        <Card title="How do we know?" subtitle="The Microsoft checks behind this result, and how reliable each one is.">
          {members.map(({ c }) => <Fragment key={c.id}>{sub(c)}<ControlEvidence c={c} /></Fragment>)}
          {issue.correlation && (
            <details className="mt-3 text-xs muted"><summary className="cursor-pointer">Technical explanation (for IT)</summary><p className="mt-1">{issue.correlation.rationale}</p></details>)}
        </Card>
        <Card title="What should we do?" subtitle="Microsoft's own advice, with links to Microsoft's instructions.">
          {members.map(({ c, r }) => <Fragment key={c.id}>{sub(c)}{r ? <Actions r={r} /> : <p className="text-sm muted">Microsoft gives no advice for this one.</p>}</Fragment>)}
        </Card>
        <Card title="Good to know">
          <ul className="space-y-2 text-sm">
            {!issue.confirmed && <li><b>Weak proof.</b> <span className="muted">This is not a confirmed problem. Check it before acting.</span></li>}
            {members.filter(m => m.c.applicability !== 'Applicable').map(m =>
              <li key={'a' + m.c.id}><b>{multi ? `${m.c.name}: ` : ''}May not fully apply.</b> <span className="muted">{m.c.applicability_reason}</span></li>)}
            {members.filter(m => !m.c.evidence_completeness.complete).map(m =>
              <li key={'e' + m.c.id}><b>{multi ? `${m.c.name}: ` : ''}Only partly checked.</b> <span className="muted">Some of Microsoft's checks for this did not run.</span></li>)}
            {caveats.map((cv, i) => <li key={i}><b>{label({ evidence_quality: 'How reliable the proof is', conflicting_results: 'Microsoft checks disagree', context: 'Context', licence_uncertain: 'Licence may be missing', corroborated: 'Also reported elsewhere' }, cv.type)}.</b> <span className="muted">{cv.text}</span></li>)}
            {redaction.length > 0 && <li><b>Some names may not be hidden.</b> <span className="muted">{redaction.map(g => g.entity.toLowerCase()).join(' or ')} names in Microsoft's result text may appear above.</span></li>}
            {!issue.confirmed || members.some(m => m.c.applicability !== 'Applicable' || !m.c.evidence_completeness.complete) || caveats.length || redaction.length ? null
              : <li className="muted">Nothing special to note for this item.</li>}
          </ul>
        </Card>
        <p className="text-xs muted">For IT specialists: the full ranking is under{' '}
          <button className="underline" onClick={() => nav(`#/a/${enc(runId)}/technical/prioritisation`)}>Details for IT specialists → Ranking</button>.</p>
      </div>
    </>
  )
}

function Actions({ r }: { r: Recommendation }) {
  const lic = [...new Set(r.licence_prerequisites.map(l => l.product))]
  const plan = Object.entries(r.remediation_planning)
  return (
    <div className="space-y-3 text-sm">
      {r.actions.length ? (
        <ol className="ml-5 list-decimal space-y-1.5">{r.actions.map((a, i) => (
          <li key={i}>{a.step}{a.references.map(l => <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="ml-1.5 text-xs">Microsoft Learn ↗</a>)}</li>))}</ol>
      ) : <p className="muted">Microsoft gives no step-by-step instructions. Change the setting so it matches "Should be" above.</p>}
      {r.where_to_configure.length > 0 && <p><span className="font-medium">Where to configure: </span>
        {r.where_to_configure.map(p => <a key={p.url} href={p.url} target="_blank" rel="noreferrer" className="mr-3">{p.text} ↗</a>)}</p>}
      <div className="flex flex-wrap gap-2 text-xs">
        {lic.map(l => <Tag key={l} title="The Microsoft licence this setting needs">Licence needed: {l}</Tag>)}
        {plan.map(([t, p]) => <Tag key={t} title={`Microsoft's estimate for check ${t}`}>User impact {p.user_impact} · effort {p.implementation_effort}</Tag>)}
      </div>
    </div>
  )
}

// =================================================================== Reports
const EXPORT_INFO: Record<string, string> = {
  'executive_report.docx': 'The report as produced when the analysis ran (assessments analysed before 2026-12-02 use the earlier layout)','oreta_assessment.xlsx': 'All tables in one workbook (Excel)',
  'top10.csv': 'Priority findings with prioritisation detail', 'backup.csv': 'Additional findings, with the reason each is not a priority',
  'top10_individual_controls.csv': 'Priority list computed per individual control (no correlation)',
  'backup_individual_controls.csv': 'Additional findings per individual control (no correlation)',
  'baseline_assessment.csv': 'Every baseline control and its result', 'recommendations.csv': 'Recommended actions per deviating control',
  'findings_all.csv': 'Every ZTA test and what happened to it', 'assessment.json': 'Complete redacted dataset (JSON)',
  'about.csv': 'Data class, versions, method status and redaction statement',
}
export function ReportsPage({ assessments, current, a, d, files, onSelect }: {
  assessments: Assessment[]; current: string | null; a?: Assessment; d: Dashboard | null; files: { name: string; bytes: number }[]; onSelect: (id: string) => void
}) {
  const completed = assessments.filter(x => x.status === 'completed')
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'error'>('idle')
  const hasReport = !!current && !!d
  async function generate() {
    if (!current) return
    setState('busy')
    try { await generateReport(current); setState('done') } catch { setState('error') }
  }
  if (!completed.length) return (<><PageHeader title="Reports" /><Empty title="No finished assessment yet">Create an assessment first, then come back here for its report.</Empty></>)
  const red = d?.meta.redaction_coverage?.free_text_limitations ?? []
  return (
    <>
      <PageHeader title="Reports" subtitle="Share the results. Names of people, devices and domains are hidden in everything here."
        actions={<AssessmentPicker items={completed} value={current} onChange={x => { setState('idle'); onSelect(x) }} />} />
      <div className="grid gap-5 lg:grid-cols-[1fr_22rem]">
        <Card title={a ? `${a.organisation} · ${a.assessment}` : 'Assessment report'}
          subtitle={d ? `Microsoft Zero Trust Assessment of ${fmtDate(d.meta.zta_executed_at)} · ${dataClassLabel(d.meta.data_class)} data` : undefined}>
          <p className="text-sm">A Word report for managers and IT leads. It contains:</p>
          <ul className="ml-5 mt-2 list-disc space-y-0.5 text-sm muted">
            <li>a short summary;</li><li>the Top 10 things to fix at a glance;</li>
            <li>for each of them: what we found, what we recommend, effort and user impact;</li>
            <li>what could not be checked, and why;</li>
            <li>a short note on how the report was made.</li></ul>
          {red.length > 0 && <div role="alert" className="mt-4 rounded-lg p-3 text-sm" style={{ background: 'color-mix(in srgb, var(--warning) 18%, transparent)' }}>
            <b>Some names may not be hidden.</b> The results file has no list of {red.map(g => g.entity.toLowerCase() + 's').join(' or ')}, so their
            names may appear in the report. Read it before sharing.</div>}
          {d && d.meta.data_class !== 'customer' && <p className="mt-3 text-sm muted">This is {dataClassLabel(d.meta.data_class).toLowerCase()} data, so the report is marked "not a customer deliverable".</p>}
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button className="btn btn-primary" disabled={!hasReport || state === 'busy'} onClick={generate}>
              {state === 'busy' ? 'Preparing…' : 'Create Word report'}</button>
            <span className="text-xs muted">{!hasReport ? 'Loading the assessment…'
              : state === 'done' ? 'Downloaded assessment_report.docx.' : state === 'error' ? 'The report could not be created. Check that Oreta is still running.'
              : 'A Word file (.docx). You can save it as PDF from Word.'}</span>
          </div>
        </Card>
        <Card title="Data files for IT specialists" subtitle="Spreadsheets and data files with every detail. Not needed for the report.">
          <ul className="space-y-2 text-sm">{files.map(f => (
            <li key={f.name}><button className="text-left hover:underline" style={{ color: 'var(--accent)' }} onClick={() => current && downloadExport(current, f.name)}>{f.name}</button>
              <span className="num ml-1 text-xs muted">{(f.bytes / 1024).toFixed(0)} KB</span>
              {EXPORT_INFO[f.name] && <div className="text-xs muted">{EXPORT_INFO[f.name]}</div>}</li>))}</ul>
          <p className="mt-3 text-xs muted">CSV and Excel cells that could run as formulas are written as plain text.</p>
        </Card>
      </div>
    </>
  )
}

// =================================================================== Technical details (secondary)
const TECH = [['prioritisation', 'Ranking'], ['correlation', 'Correlation'], ['evidence', 'Evidence quality'],
  ['coverage', 'Coverage by area'], ['baseline', 'Baseline by area'], ['tests', 'All ZTA tests'], ['run', 'Run information']] as const

export function TechnicalPage({ d, runId, tab, arg, nav, files }: { d: Dashboard; runId: string; tab: string; arg?: string; nav: Nav; files: { name: string; bytes: number }[] }) {
  const t = TECH.some(([k]) => k === tab) ? tab : 'prioritisation'
  const go = (v: string, a?: string) => nav(`#/a/${enc(runId)}/technical/${v === 'overview' ? 'coverage' : v}${a ? '/' + enc(a) : ''}`)
  return (
    <>
      <button className="mb-4 text-sm hover:underline" style={{ color: 'var(--accent)' }} onClick={() => nav(`#/a/${enc(runId)}`)}>← Back to results</button>
      <PageHeader title="Details for IT specialists" subtitle="The technical detail behind the results: ranking, grouping rules, evidence rules and every Microsoft check. You do not need this page to use the results." />
      <div role="tablist" className="mb-5 flex gap-1 overflow-x-auto border-b hair text-sm">
        {TECH.map(([k, l]) => <button key={k} role="tab" aria-selected={t === k} onClick={() => go(k)}
          className="whitespace-nowrap border-b-2 px-3 py-2" style={{ borderColor: t === k ? 'var(--accent)' : 'transparent', fontWeight: t === k ? 600 : 400 }}>{l}</button>)}
      </div>
      {t === 'prioritisation' && <div className="space-y-8">
        <p className="card p-3 text-sm">Findings in the order the assessment engine ranks them. The ranking considers Microsoft's own
          risk rating, how fundamental each control is and how fully it deviates, and lowers findings whose evidence is weak or
          whose licence is uncertain.</p>
        <Priorities d={d} mode="top" /><Priorities d={d} mode="backup" /></div>}
      {t === 'correlation' && <Correlation d={d} />}
      {t === 'evidence' && <EvidenceQuality d={d} />}
      {t === 'baseline' && <Baseline key={arg} d={d} domain={arg} />}
      {t === 'coverage' && <Overview d={d} go={go} />}
      {t === 'tests' && <FindingsExplorer d={d} />}
      {t === 'run' && <RunInfo d={d} runId={runId} files={files} />}
    </>
  )
}

function RunInfo({ d, runId, files }: { d: Dashboard; runId: string; files: { name: string; bytes: number }[] }) {
  const m = d.meta
  const rows: [string, ReactNode][] = [
    ['Data class', m.data_class], ['ZTA version', m.zta_version], ['ZTA run', m.zta_executed_at],
    ['Pipeline', m.pipeline_version], ['Baseline', `${m.baseline_name ?? 'Oreta baseline'} · version ${m.catalogue_version}`], ['Evidence rules', m.evidence_rules_version],
    ['Scoring configuration', `${m.scoring_config.version} · ${m.scoring_config.status}`],
    ['Correlation rules', `${m.correlation_rules.version} · ${m.correlation_rules.status}`],
    ['Reconciliation', d.overview.reconciliation_passed ? 'passed' : 'FAILED'],
    ['Output hash', <span key="h" className="num break-all">{d.output_hash}</span>], ['Redaction', m.redaction],
  ]
  return (
    <div className="space-y-5">
      <Card title="Run information"><dl className="grid gap-x-6 gap-y-2 text-sm md:grid-cols-[12rem_1fr]">
        {rows.map(([k, v]) => <Fragment key={k}><dt className="muted">{k}</dt><dd>{v}</dd></Fragment>)}</dl></Card>
      <Card title="Method status (approvals)"><ul className="space-y-1 text-sm">
        {Object.entries(m.approvals).map(([g, t]) => <li key={g}><b>{g}:</b> {t}</li>)}</ul></Card>
      <Exports runId={runId} files={files} />
    </div>
  )
}
