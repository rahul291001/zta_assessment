// Baseline editor (owner request 2026-12-09): add, change or retire the security controls Oreta checks.
// Every change needs a reason and an approver; the server validates it, raises the version, records it in the
// changelog and keeps the previous version. Internal page: the whole site runs on this computer only.
// Made simpler on owner feedback the same day: every Microsoft check number is shown with its name, checks are
// picked by searching instead of typed as lists, and saving is one "Review and save" step.
import { Fragment, type ReactNode, useEffect, useMemo, useState } from 'react'
import { apiFetch } from './api'
import { Card, Empty, PageHeader, Tag } from './components'
import { TIER_WORD } from './model'

type Role = 'direct' | 'unassessed' | 'related'
type Ctl = {
  id: string; domain: string; pillar: string; name: string; objective: string; expected_state: string; rationale: string
  tier: string; technologies: string[]; direct: string[]; related: string[]; unassessed: string[]; applicability_rule: string
  change_log?: string[]
}
type Data = {
  catalogue_version: string; status: string; changelog: { version: string; date: string; approval: string; change: string }[]
  tier_definitions: Record<string, string>; domains: Record<string, string>; domain_pillar: Record<string, string>
  pillars: Record<string, string>; controls: Ctl[]; retired_controls: { id: string; name: string; retired_in: string; date: string; reason: string; approved_by: string }[]
  history_versions: string[]; tiers: string[]
  areas: { id: string; name: string; zta: string; open: boolean; note?: string | null }[]
}
type Check = {
  id: string; title: string; area: string; category: string; risk: string; about: string
  used_by: { control: string; name: string; role: Role; role_word: string }[]; parked: string | null
  name_source?: 'microsoft' | 'entered' | 'unknown'; entered_by?: string | null; entered_on?: string | null
}
type Lib = Record<string, Check>
type Pick = { id: string; role: Role }
type Draft = { op: 'add' | 'update' | 'retire'; control_id?: string }
type LogItem = { date: string; approval: string; change: string }
type BaselineInfo = { id: string; name: string; description: string; archived: boolean; default: boolean; version: string
  controls: number; created: string; created_from: string | null; log: LogItem[] }
type BaselineOp = { op: 'create' | 'details' | 'archive' | 'restore' | 'default'; baseline?: BaselineInfo }

const ROLES: { role: Role; label: string; hint: string }[] = [
  { role: 'direct', label: 'Decides the result', hint: 'If this check fails, the control needs fixing.' },
  { role: 'unassessed', label: 'Counts when it runs', hint: 'Used once Microsoft can run it, for example after a licence is added.' },
  { role: 'related', label: 'For information only', hint: 'Shown next to the control; never changes its result.' },
]
const ROLE_LABEL: Record<Role, string> = { direct: 'Decides the result', unassessed: 'Counts when it runs', related: 'For information only' }

const picksOf = (c?: Ctl): Pick[] => !c ? [] : (['direct', 'unassessed', 'related'] as Role[]).flatMap(role => c[role].map(id => ({ id, role })))
const unknownCheck = (id: string): Check => ({ id, title: 'Name not known yet (not in any analysed assessment)', area: '', category: '', risk: '', about: '', used_by: [], parked: null, name_source: 'unknown' })

export function BaselinePage() {
  const [list, setList] = useState<BaselineInfo[] | null>(null)
  const [bid, setBid] = useState<string>('')
  const [bop, setBop] = useState<BaselineOp | null>(null)
  const [data, setData] = useState<Data | null>(null)
  const [lib, setLib] = useState<Lib>({})
  const [err, setErr] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [area, setArea] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const loadList = () => apiFetch('/api/baselines').then(r => { if (!r.ok) throw new Error(); return r.json() })
    .then((l: BaselineInfo[]) => { setList(l); setBid(b => b && l.some(x => x.id === b) ? b : (l.find(x => x.default)?.id ?? l[0]?.id ?? '')) })
    .catch(() => setErr('The baselines could not be loaded. Check that Oreta is still running.'))
  const load = () => {
    if (!bid) return
    const qs = `?baseline=${encodeURIComponent(bid)}`
    apiFetch('/api/baseline' + qs).then(r => { if (!r.ok) throw new Error(); return r.json() })
      .then(setData).catch(() => setErr('The baseline could not be loaded. Check that Oreta is still running.'))
    apiFetch('/api/baseline/checks' + qs).then(r => r.ok ? r.json() : {}).then(setLib).catch(() => setLib({}))
  }
  useEffect(() => { loadList() }, [])
  useEffect(() => { setDraft(null); setOpen(null); load() }, [bid])
  const check = (id: string) => lib[id] ?? unknownCheck(id)

  const shown = useMemo(() => {
    const words = q.toLowerCase().trim()
    return (data?.controls ?? []).filter(c => (!area || c.pillar === area) && (!words || [c.id, c.name, c.expected_state,
      ...picksOf(c).flatMap(p => [p.id, lib[p.id]?.title ?? ''])].join(' ').toLowerCase().includes(words)))
  }, [data, lib, q, area])

  if (err) return <><PageHeader title="Baseline" /><Empty title="Not available">{err}</Empty></>
  if (!list || !data) return <p className="muted">Loading the baselines…</p>
  const cur = list.find(b => b.id === bid)
  const locked = !!cur?.archived
  const start = (d: Draft) => { setMsg(null); setDraft(d); window.scrollTo({ top: 0, behavior: 'smooth' }) }

  return (
    <>
      <PageHeader title="Baselines"
        subtitle="A baseline is a list of security controls that an assessment is compared with. You can keep several (for example one per sector). Open a baseline to change its controls. Every change needs a reason and an approver, and is recorded."
        actions={<button className="btn btn-primary" onClick={() => { setMsg(null); setBop({ op: 'create' }) }}>+ New baseline</button>} />
      {msg && <div role="status" className="card mb-5 p-3 text-sm" style={{ borderColor: 'var(--good)' }}>{msg}</div>}
      {bop && <div className="mb-5"><BaselineForm op={bop} list={list} onCancel={() => setBop(null)}
        onSaved={(m, id) => { setBop(null); setMsg(m); if (id) setBid(id); loadList() }} /></div>}
      <BaselineList list={list} selected={bid} onOpen={id => { setMsg(null); setBid(id) }}
        onOp={o => { setMsg(null); setBop(o); window.scrollTo({ top: 0, behavior: 'smooth' }) }} />
      <div className="mb-3 mt-8 flex flex-wrap items-end justify-between gap-3">
        <div><h2 className="text-lg font-semibold">Controls in {cur?.name}</h2>
          <p className="text-sm muted">{locked ? 'This baseline is archived. Restore it to change its controls.'
            : 'Add, edit or retire the controls of this baseline.'}</p></div>
        {!locked && <button className="btn btn-primary" onClick={() => start({ op: 'add' })}>+ Add a control</button>}
      </div>
      <div className="grid gap-5 xl:grid-cols-[1fr_24rem]">
        <div className="space-y-5">
          {draft && !locked && <Editor data={data} lib={lib} bid={bid} draft={draft} current={data.controls.find(c => c.id === draft.control_id)}
            onCancel={() => setDraft(null)} onSaved={m => { setDraft(null); setMsg(m); load(); loadList() }} />}
          <Card title={`Security controls (${data.controls.length})`}
            subtitle={`Version ${data.catalogue_version}. Click a control to see what it expects and which Microsoft checks decide it.`}
            actions={<div className="flex flex-wrap gap-2">
              <input className="field" placeholder="Search a control or a check" value={q} onChange={e => setQ(e.target.value)} aria-label="Search controls" />
              <select className="field" value={area} onChange={e => setArea(e.target.value)} aria-label="Security area">
                <option value="">All security areas</option>
                {data.areas.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select></div>}>
            <ul className="divide-y hair">{shown.map(c => {
              const picks = picksOf(c), isOpen = open === c.id
              return (
                <li key={c.id} className="py-2">
                  <div className="flex items-start gap-3">
                    <button className="flex-1 text-left" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : c.id)}>
                      <div className="font-medium">{isOpen ? '▾' : '▸'} {c.name}</div>
                      <div className="text-xs muted">{data.pillars[c.pillar] ?? c.pillar} ·{' '}
                        {picks.length} Microsoft check{picks.length === 1 ? '' : 's'}</div>
                    </button>
                    <Tag>{TIER_WORD[c.tier] ?? c.tier}</Tag>
                    {!locked && <div className="whitespace-nowrap">
                      <button className="btn btn-secondary text-xs" onClick={() => start({ op: 'update', control_id: c.id })}>Edit</button>{' '}
                      <button className="btn btn-secondary text-xs" onClick={() => start({ op: 'retire', control_id: c.id })}>Retire</button>
                    </div>}
                  </div>
                  {isOpen && <div className="mt-2 space-y-2 rounded-lg p-3 text-sm" style={{ background: 'var(--surface-2)' }}>
                    <p><b>How it should be set up:</b> {c.expected_state}</p>
                    {c.rationale && <p><b>Why it matters:</b> {c.rationale}</p>}
                    {c.applicability_rule && <p><b>When it applies:</b> {c.applicability_rule}</p>}
                    <div><b>Microsoft checks</b><ul className="mt-1 space-y-1">{picks.map(p =>
                      <CheckLine key={p.id} c={check(p.id)} extra={<Tag>{ROLE_LABEL[p.role]}</Tag>} />)}</ul></div>
                    <p className="text-xs muted">Control ID {c.id}</p>
                  </div>}
                </li>)
            })}</ul>
            {!shown.length && <p className="py-3 text-sm muted">{data.controls.length ? 'Nothing matches.' : 'This baseline has no controls yet. Use “Add a control” to start.'}</p>}
          </Card>
        </div>
        <div className="space-y-5">
          <AreaCoverage data={data} lib={lib} onPick={setArea} />
          <CheckLookup lib={lib} />
          <Card title="How importance works">
            <dl className="space-y-2 text-sm">{data.tiers.map(t => <div key={t}><dt className="font-medium">{TIER_WORD[t] ?? t}</dt>
              <dd className="text-xs muted">{data.tier_definitions[t]}</dd></div>)}</dl>
          </Card>
          <Card title="Change history of the controls" subtitle="Newest first. Earlier versions are kept on this computer.">
            <ol className="space-y-3 text-sm">{data.changelog.map(e => (
              <li key={e.version + e.date}><div className="font-medium">Version {e.version} <span className="text-xs muted">· {e.date}</span></div>
                <div className="text-xs muted">{e.approval}</div><div className="mt-0.5">{e.change}</div></li>))}</ol>
            {data.retired_controls.length > 0 && <>
              <div className="mt-4 text-xs font-semibold muted">Retired controls</div>
              <ul className="mt-1 space-y-1 text-xs">{data.retired_controls.map(r => <li key={r.id}><b>{r.name}</b> · retired in {r.retired_in}: {r.reason}</li>)}</ul></>}
            <p className="mt-4 text-xs muted">Saved versions: {data.history_versions.join(', ') || 'none yet'}.</p>
          </Card>
        </div>
      </div>
    </>
  )
}

function BaselineList({ list, selected, onOpen, onOp }: {
  list: BaselineInfo[]; selected: string; onOpen: (id: string) => void; onOp: (o: BaselineOp) => void
}) {
  const [showArchived, setShowArchived] = useState(false)
  const shown = list.filter(b => showArchived || !b.archived || b.id === selected)
  const archived = list.filter(b => b.archived).length
  return <div className="space-y-3">
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{shown.map(b => (
      <div key={b.id} className="card p-4" style={b.id === selected ? { borderColor: 'var(--accent)', boxShadow: '0 0 0 1px var(--accent)' } : {}}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{b.name}</span>
          {b.default && <Tag>Default</Tag>}{b.archived && <Tag>Archived</Tag>}
        </div>
        {b.description && <p className="mt-1 text-sm muted">{b.description}</p>}
        <p className="mt-2 text-xs muted">Version {b.version} · {b.controls} controls{b.created_from ? ` · started as a copy of ${b.created_from}` : ''}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {b.id !== selected && <button className="btn btn-primary text-xs" onClick={() => onOpen(b.id)}>Open</button>}
          <button className="btn btn-secondary text-xs" onClick={() => onOp({ op: 'details', baseline: b })}>Rename / describe</button>
          <button className="btn btn-secondary text-xs" onClick={() => onOp({ op: 'create', baseline: b })}>Copy</button>
          {!b.archived && !b.default && <button className="btn btn-secondary text-xs" onClick={() => onOp({ op: 'default', baseline: b })}>Make default</button>}
          {!b.archived && !b.default && <button className="btn btn-secondary text-xs" onClick={() => onOp({ op: 'archive', baseline: b })}>Archive</button>}
          {b.archived && <button className="btn btn-secondary text-xs" onClick={() => onOp({ op: 'restore', baseline: b })}>Restore</button>}
        </div>
        {b.log.length > 0 && <details className="mt-3 text-xs"><summary className="cursor-pointer muted">History of this baseline ({b.log.length})</summary>
          <ol className="mt-1 space-y-1">{b.log.map((l, i) => <li key={i}><span className="muted">{l.date} · {l.approval}:</span> {l.change}</li>)}</ol></details>}
      </div>))}</div>
    {archived > 0 && <button className="text-xs underline" onClick={() => setShowArchived(!showArchived)}>
      {showArchived ? 'Hide archived baselines' : `Show archived baselines (${archived})`}</button>}
    <p className="text-xs muted">The default baseline is chosen automatically for new assessments; another one can be picked when uploading.
      Archiving hides a baseline from new assessments but keeps it and its history, so earlier reports stay explainable.</p>
  </div>
}

const OP_TEXT: Record<BaselineOp['op'], { title: (b?: BaselineInfo) => string; sub: string; button: string }> = {
  create: { title: b => b ? `Copy ${b.name}` : 'New baseline', sub: 'Start empty, or as a copy of an existing baseline whose controls you then adjust.', button: 'Create baseline' },
  details: { title: b => `Rename or describe ${b?.name}`, sub: 'The name appears in reports made with this baseline from now on.', button: 'Save details' },
  archive: { title: b => `Archive ${b?.name}`, sub: 'It will no longer be offered for new assessments. It is not erased: its controls and history are kept and it can be restored.', button: 'Archive baseline' },
  restore: { title: b => `Restore ${b?.name}`, sub: 'It will be offered for new assessments again.', button: 'Restore baseline' },
  default: { title: b => `Make ${b?.name} the default`, sub: 'New assessments use this baseline unless another one is chosen when uploading.', button: 'Make default' },
}

function BaselineForm({ op, list, onCancel, onSaved }: {
  op: BaselineOp; list: BaselineInfo[]; onCancel: () => void; onSaved: (m: string, id?: string) => void
}) {
  const t = OP_TEXT[op.op]
  const [name, setName] = useState(op.op === 'details' ? op.baseline?.name ?? '' : op.op === 'create' && op.baseline ? `${op.baseline.name} (copy)` : '')
  const [description, setDescription] = useState(op.op === 'details' ? op.baseline?.description ?? '' : '')
  const [source, setSource] = useState(op.op === 'create' ? op.baseline?.id ?? (list.find(b => b.default)?.id ?? '') : '')
  const [reason, setReason] = useState('')
  const [approver, setApprover] = useState('')
  const [problems, setProblems] = useState<string[]>([])
  const [review, setReview] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const touch = () => { setReview(null); setProblems([]) }
  async function send(dry: boolean) {
    setBusy(true); setProblems([])
    const body = op.op === 'create' ? { op: 'create', name, description, source: source || null }
      : op.op === 'details' ? { op: 'details', baseline: op.baseline!.id, name, description } : { op: op.op, baseline: op.baseline!.id }
    try {
      const r = await apiFetch('/api/baselines', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...body, reason, approved_by: approver, dry_run: dry }) })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) { setProblems(j.problems ?? [j.detail ?? 'The change could not be made.']); setReview(null) }
      else if (dry) setReview(j.change)
      else onSaved(`Saved. ${j.change}`, op.op === 'create' ? j.id : undefined)
    } catch { setProblems(['Oreta could not be reached. Check that it is still running.']) }
    setBusy(false)
  }
  return <Card title={t.title(op.baseline)} subtitle={t.sub}>
    <div className="space-y-4 text-sm">
      {(op.op === 'create' || op.op === 'details') && <>
        <Field label="Name" hint="e.g. 'Oreta baseline – healthcare'"><input className="field w-full" value={name} onChange={e => { setName(e.target.value); touch() }} /></Field>
        <Field label="Description (optional)" hint="Who or what this baseline is for."><textarea className="field w-full" rows={2} value={description} onChange={e => { setDescription(e.target.value); touch() }} /></Field>
      </>}
      {op.op === 'create' && <Field label="Start from" hint="A copy takes over all controls of that baseline; you can then add, edit or retire them.">
        <select className="field w-full" value={source} onChange={e => { setSource(e.target.value); touch() }}>
          {list.map(b => <option key={b.id} value={b.id}>A copy of {b.name} (version {b.version}, {b.controls} controls){b.archived ? ' · archived' : ''}</option>)}
          <option value="">Empty: no controls yet</option>
        </select></Field>}
      <div className="grid gap-4 rounded-lg p-3 md:grid-cols-2" style={{ background: 'var(--surface-2)' }}>
        <Field label="Reason for the change" hint="Recorded in the baseline's history."><textarea className="field w-full" rows={2} value={reason} onChange={e => { setReason(e.target.value); touch() }} /></Field>
        <Field label="Approved by" hint="The person who approved this change."><input className="field w-full" value={approver} onChange={e => { setApprover(e.target.value); touch() }} /></Field>
      </div>
      {problems.length > 0 && <div role="alert" className="rounded-lg p-3" style={{ background: 'color-mix(in srgb, var(--critical) 12%, transparent)' }}>
        <b>Please fix before saving:</b><ul className="ml-5 mt-1 list-disc">{problems.map(p => <li key={p}>{p}</li>)}</ul></div>}
      {review && <div role="status" className="rounded-lg p-3" style={{ background: 'var(--accent-soft)' }}><b>Ready to save.</b> {review}</div>}
      <div className="flex flex-wrap justify-end gap-2">
        <button className="btn btn-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
        {review ? <button className="btn btn-primary" onClick={() => send(false)} disabled={busy}>Confirm: {t.button.toLowerCase()}</button>
          : <button className="btn btn-primary" onClick={() => send(true)} disabled={busy}>Review and save</button>}
      </div>
    </div>
  </Card>
}

/** How much of Microsoft's checks each security area of the baseline covers. Based on the checks seen in
 *  analysed assessments; a check can belong to two areas (for example Data and AI) and counts in each. */
function AreaCoverage({ data, lib, onPick }: { data: Data; lib: Lib; onPick: (a: string) => void }) {
  const all = Object.values(lib)
  const rows = data.areas.map(a => {
    const checks = all.filter(c => c.area.split(', ').includes(a.zta))
    const used = checks.filter(c => c.used_by.length).length
    return { ...a, controls: data.controls.filter(c => c.pillar === a.id).length, checks: checks.length, used,
      missing: checks.filter(c => !c.used_by.length) }
  })
  const [open, setOpen] = useState<string | null>(null)
  return <Card title="Coverage by security area" subtitle="How many of Microsoft's checks for each area belong to an Oreta control. Checks not in any control are gaps you can add.">
    <table className="w-full text-sm"><thead><tr className="border-b hair text-left text-xs muted">
      <th className="py-1">Area</th><th className="text-right">Controls</th><th className="text-right">Checks covered</th></tr></thead>
      <tbody>{rows.map(r => <Fragment key={r.id}><tr className="border-b hair last:border-b-0">
        <td className="py-1.5"><button className="hover:underline" onClick={() => onPick(r.id)}>{r.name}</button></td>
        <td className="num text-right">{r.controls}</td>
        <td className="num text-right">{r.checks ? <button className="hover:underline" onClick={() => setOpen(open === r.id ? null : r.id)}
          title="Show the checks not in any control">{r.used} of {r.checks}</button> : <span className="muted">no checks seen yet</span>}</td></tr>
        {open === r.id && <tr><td colSpan={3} className="pb-2 text-xs">{r.missing.length
          ? <><div className="muted">Not in any control:</div><ul className="mt-1 space-y-1">{r.missing.map(c =>
            <li key={c.id}><span className="num muted">{c.id}</span> {c.title}{c.parked && <span className="muted"> · kept aside: {c.parked}</span>}</li>)}</ul></>
          : <span className="muted">Every check seen for this area is in a control.</span>}</td></tr>}</Fragment>)}</tbody></table>
  </Card>
}

/** One Microsoft check: number, name, area and a one-line description. */
function CheckLine({ c, extra }: { c: Check; extra?: ReactNode }) {
  return <li className="flex items-start gap-2">
    <span className="num shrink-0 text-xs muted" style={{ minWidth: '3.5rem' }}>{c.id}</span>
    <span className="flex-1"><span>{c.title}</span>{c.name_source === 'entered' && <span className="text-xs muted" title={`Entered by ${c.entered_by ?? 'someone'} on ${c.entered_on ?? '?'}; Microsoft's own name replaces it once an assessment shows this check`}> (name entered by {c.entered_by ?? 'us'})</span>}{c.area && <span className="text-xs muted"> · {c.area}</span>}
      {c.about && <span className="block text-xs muted">{c.about}</span>}</span>
    {extra}
  </li>
}

function searchChecks(lib: Lib, q: string, skip: Set<string> = new Set(), max = 8): Check[] {
  const w = q.toLowerCase().trim()
  if (!w) return []
  const all = Object.values(lib).filter(c => !skip.has(c.id))
  const byId = all.filter(c => c.id.startsWith(w))
  const byText = all.filter(c => !c.id.startsWith(w) && `${c.title} ${c.area} ${c.category}`.toLowerCase().includes(w))
  return [...byId, ...byText].slice(0, max)
}

function usedText(c: Check, except?: string) {
  const u = c.used_by.filter(x => x.control !== except)
  if (u.length) return `Used by ${u.map(x => `${x.name} (${x.role_word})`).join('; ')}`
  if (c.parked) return `Not in any control yet: ${c.parked}`
  return 'Not used by any control'
}

/** Answers "what does Microsoft check 21787 mean?" without leaving the page. */
function CheckLookup({ lib }: { lib: Lib }) {
  const [q, setQ] = useState('')
  const hits = searchChecks(lib, q, new Set(), 6)
  return <Card title="Look up a Microsoft check" subtitle="Type a check number or a word from its name.">
    <input className="field w-full" placeholder="e.g. 21787 or MFA" value={q} onChange={e => setQ(e.target.value)} aria-label="Look up a Microsoft check" />
    <div className="mt-3 space-y-3 text-sm">{hits.map(c => <div key={c.id}><ul><CheckLine c={c} /></ul>
      <div className="ml-[4rem] text-xs muted">{usedText(c)}</div></div>)}</div>
    {q.trim() && !hits.length && <p className="mt-2 text-sm muted">No check matches. Names come from assessments that have been analysed.</p>}
  </Card>
}

function CheckPicker({ lib, picks, setPicks, controlId, names, setName }: {
  lib: Lib; picks: Pick[]; setPicks: (p: Pick[]) => void; controlId?: string
  names: Record<string, string>; setName: (id: string, name: string) => void
}) {
  const [q, setQ] = useState('')
  const chosen = new Set(picks.map(p => p.id))
  const hits = searchChecks(lib, q, chosen)
  const typed = q.trim()
  const add = (id: string) => { setPicks([...picks, { id, role: 'direct' }]); setQ('') }
  return <div className="space-y-3">
    {picks.length > 0 && <ul className="space-y-2">{picks.map((p, i) => {
      const c = lib[p.id] ?? unknownCheck(p.id)
      return <li key={p.id} className="rounded-lg border hair p-2">
        <ul><CheckLine c={c} extra={<button className="btn btn-secondary text-xs" aria-label={`Remove check ${p.id}`}
          onClick={() => setPicks(picks.filter(x => x.id !== p.id))}>Remove</button>} /></ul>
        <div className="ml-[4rem] mt-1 flex flex-wrap items-center gap-2">
          <select className="field text-xs" value={p.role} aria-label={`How check ${p.id} is used`}
            onChange={e => setPicks(picks.map((x, j) => j === i ? { ...x, role: e.target.value as Role } : x))}>
            {ROLES.map(r => <option key={r.role} value={r.role}>{r.label}</option>)}</select>
          <span className="text-xs muted">{ROLES.find(r => r.role === p.role)?.hint}</span>
        </div>
        {c.name_source !== 'microsoft' && <div className="ml-[4rem] mt-2">
          <label className="block text-xs"><span className="font-medium">What is this check called?</span>
            <input className="field mt-1 w-full" placeholder="Name from Microsoft's report or documentation" value={names[p.id] ?? (c.name_source === 'entered' ? c.title : '')}
              onChange={e => setName(p.id, e.target.value)} aria-label={`Name of check ${p.id}`} />
            <span className="mt-0.5 block muted">No analysed assessment has shown this check yet. The name you enter is used until one does; then Microsoft's own name replaces it.</span></label></div>}
        {(c.used_by.some(x => x.control !== controlId) || c.parked) &&
          <div className="ml-[4rem] mt-1 text-xs muted">{usedText(c, controlId)}{c.parked ? '. Adding it here takes it off that list.' : ''}</div>}
      </li>
    })}</ul>}
    <div>
      <input className="field w-full" placeholder="Find a check: type its number or a word from its name" value={q}
        onChange={e => setQ(e.target.value)} aria-label="Find a Microsoft check" />
      {(hits.length > 0 || /^\d{3,6}$/.test(typed)) && <ul className="mt-1 max-h-72 overflow-y-auto rounded-lg border hair">
        {hits.map(c => <li key={c.id}><button className="w-full px-2 py-1.5 text-left text-sm hover:bg-[var(--surface-2)]" onClick={() => add(c.id)}>
          <span className="num text-xs muted">{c.id}</span> {c.title}{c.area && <span className="text-xs muted"> · {c.area}</span>}
          <span className="block text-xs muted">{usedText(c, controlId)}</span></button></li>)}
        {/^\d{3,6}$/.test(typed) && !lib[typed] && !chosen.has(typed) && <li><button className="w-full px-2 py-1.5 text-left text-sm" onClick={() => add(typed)}>
          Add check <span className="num">{typed}</span> <span className="text-xs muted">(new to Oreta: you can name it next)</span></button></li>}
      </ul>}
    </div>
  </div>
}

function Editor({ data, lib, bid, draft, current, onCancel, onSaved }: {
  data: Data; lib: Lib; bid: string; draft: Draft; current?: Ctl; onCancel: () => void; onSaved: (m: string) => void
}) {
  const blank = { name: '', objective: '', expected_state: '', rationale: '', tier: 'recommended', applicability_rule: '', technologies: '' }
  const init = () => current ? { name: current.name, objective: current.objective, expected_state: current.expected_state,
    rationale: current.rationale, tier: current.tier, applicability_rule: current.applicability_rule, technologies: current.technologies.join(', ') } : blank
  const [area, setArea] = useState(current?.pillar ?? '')
  const [f, setF] = useState<Record<string, string>>(init)
  const [picks, setPicksRaw] = useState<Pick[]>(picksOf(current))
  const [names, setNames] = useState<Record<string, string>>({})
  const [reason, setReason] = useState('')
  const [approver, setApprover] = useState('')
  const [problems, setProblems] = useState<string[]>([])
  const [review, setReview] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { setArea(current?.pillar ?? ''); setF(init()); setPicksRaw(picksOf(current)); setNames({}); setProblems([]); setReview(null) }, [draft])
  const touch = () => { setReview(null); setProblems([]) }
  const set = (k: string, v: string) => { setF({ ...f, [k]: v }); touch() }
  const setPicks = (p: Pick[]) => { setPicksRaw(p); touch() }
  const setName = (id: string, name: string) => { setNames({ ...names, [id]: name }); touch() }
  // only names of checks still in the control are sent; Microsoft-named checks never get a typed name
  const checkNames = () => Object.fromEntries(Object.entries(names).filter(([id, n]) => n.trim() && picks.some(p => p.id === id)
    && (lib[id]?.name_source ?? 'unknown') !== 'microsoft'))
  const retire = draft.op === 'retire'

  function fields() {
    const list = (r: Role) => picks.filter(p => p.role === r).map(p => p.id)
    return { pillar: area, name: f.name, objective: f.objective.trim() || f.rationale, expected_state: f.expected_state, rationale: f.rationale,
      tier: f.tier, applicability_rule: f.applicability_rule, technologies: f.technologies.split(/[,;]+/).map(s => s.trim()).filter(Boolean),
      direct: list('direct'), unassessed: list('unassessed'), related: list('related') }
  }
  async function send(dry: boolean) {
    setBusy(true); setProblems([])
    try {
      const r = await apiFetch('/api/baseline/change', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ baseline: bid, op: draft.op, control_id: draft.control_id, fields: retire ? {} : fields(), check_names: retire ? {} : checkNames(), reason,
          approved_by: approver, base_version: data.catalogue_version, dry_run: dry }) })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) { setProblems(j.problems ?? [j.detail ?? 'The change could not be made.']); setReview(null) }
      else if (dry) setReview(`${j.entry.change} This will become baseline version ${j.entry.version}.`)
      else onSaved(j.entry.names_only ? `Saved. ${j.entry.change}` : `Saved as version ${j.entry.version}.${j.entry.change.includes('Names recorded') ? ' Check names recorded.' : ''} Analyse an assessment again to see results with the new baseline.`)
    } catch { setProblems(['Oreta could not be reached. Check that it is still running.']) }
    setBusy(false)
  }

  // retire: which of the control's checks would be parked because no other control uses them
  const toPark = retire ? picks.filter(p => !(lib[p.id]?.used_by ?? []).some(u => u.control !== current?.id)) : []
  const title = draft.op === 'add' ? 'Add a control' : retire ? `Retire: ${current?.name}` : `Edit: ${current?.name}`

  return (
    <Card title={title} subtitle={retire
      ? 'The control is removed from future assessments. It stays in the history, and its Microsoft checks are kept aside with your reason, so nothing is lost.'
      : 'Fill in the three steps, then review and save. Saving creates a new baseline version.'}>
      <div className="space-y-5 text-sm">
        {retire ? <div>
          <p>Checks that would be kept aside (no other control uses them):</p>
          <ul className="mt-2 space-y-1">{toPark.length ? toPark.map(p => <CheckLine key={p.id} c={lib[p.id] ?? unknownCheck(p.id)} />)
            : <li className="muted">None: every check of this control is also used by another control.</li>}</ul>
        </div> : <>
          <Step n={1} title="What is the control?">
            <Field label="Security area" hint="The part of Microsoft 365 it protects: the same seven areas Microsoft's Zero Trust Assessment uses.">
              <select className="field w-full" value={area} onChange={e => { setArea(e.target.value); touch() }}>
                <option value="">Choose…</option>
                {data.areas.filter(a => a.open).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select></Field>
            <Field label="Name" hint="Short, e.g. 'Old sign-in methods are blocked'."><input className="field w-full" value={f.name} onChange={e => set('name', e.target.value)} /></Field>
            <fieldset><legend className="font-medium">Importance</legend>
              <div className="mt-1 grid gap-2 md:grid-cols-3">{data.tiers.map(t =>
                <label key={t} className="flex cursor-pointer gap-2 rounded-lg border hair p-2" style={f.tier === t ? { borderColor: 'var(--accent)' } : {}}>
                  <input type="radio" name="tier" checked={f.tier === t} onChange={() => set('tier', t)} />
                  <span><span className="font-medium">{TIER_WORD[t] ?? t}</span><span className="block text-xs muted">{data.tier_definitions[t]}</span></span>
                </label>)}</div></fieldset>
          </Step>
          <Step n={2} title="What should be true?">
            <Field label="How it should be set up" hint="The setting we expect to find, in plain words."><textarea className="field w-full" rows={2} value={f.expected_state} onChange={e => set('expected_state', e.target.value)} /></Field>
            <Field label="Why it matters" hint="Shown to readers of the results."><textarea className="field w-full" rows={2} value={f.rationale} onChange={e => set('rationale', e.target.value)} /></Field>
          </Step>
          <Step n={3} title="Which Microsoft checks show it?">
            <p className="text-xs muted">Microsoft's Zero Trust Assessment runs numbered checks. Find the ones that tell whether this control is in place.
              Usually one or two checks that decide the result are enough.</p>
            <CheckPicker lib={lib} picks={picks} setPicks={setPicks} controlId={current?.id} names={names} setName={setName} />
          </Step>
          <details className="rounded-lg border hair p-3">
            <summary className="cursor-pointer font-medium">More options (optional)</summary>
            <div className="mt-3 space-y-4">
              <Field label="Goal" hint="What the control protects against. If left empty, 'Why it matters' is used."><textarea className="field w-full" rows={2} value={f.objective} onChange={e => set('objective', e.target.value)} /></Field>
              <Field label="Products" hint="Comma-separated, e.g. Microsoft Entra ID, Microsoft Intune"><input className="field w-full" value={f.technologies} onChange={e => set('technologies', e.target.value)} /></Field>
              <Field label="When it applies" hint="Leave empty if it always applies. e.g. 'Only when on-premises accounts are synchronised'."><input className="field w-full" value={f.applicability_rule} onChange={e => set('applicability_rule', e.target.value)} /></Field>
            </div>
          </details>
        </>}
        <div className="grid gap-4 rounded-lg p-3 md:grid-cols-2" style={{ background: 'var(--surface-2)' }}>
          <Field label="Reason for the change" hint="Recorded in the history."><textarea className="field w-full" rows={2} value={reason} onChange={e => { setReason(e.target.value); touch() }} /></Field>
          <Field label="Approved by" hint="The person who approved this change."><input className="field w-full" value={approver} onChange={e => { setApprover(e.target.value); touch() }} /></Field>
        </div>
        {problems.length > 0 && <div role="alert" className="rounded-lg p-3" style={{ background: 'color-mix(in srgb, var(--critical) 12%, transparent)' }}>
          <b>Please fix before saving:</b><ul className="ml-5 mt-1 list-disc">{problems.map(p => <li key={p}>{p}</li>)}</ul></div>}
        {review && <div role="status" className="rounded-lg p-3" style={{ background: 'var(--accent-soft)' }}>
          <b>Ready to save.</b> {review}</div>}
        <div className="flex flex-wrap justify-end gap-2">
          <button className="btn btn-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
          {review
            ? <button className="btn btn-primary" onClick={() => send(false)} disabled={busy}>{retire ? 'Confirm: retire control' : 'Confirm and save'}</button>
            : <button className="btn btn-primary" onClick={() => send(true)} disabled={busy}>Review and save</button>}
        </div>
      </div>
    </Card>
  )
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return <section className="space-y-3"><h3 className="font-semibold">
    <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full text-xs" style={{ background: 'var(--accent-soft)' }}>{n}</span>{title}</h3>
    {children}</section>
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="block"><span className="font-medium">{label}</span><div className="mt-1">{children}</div>
    {hint && <span className="mt-1 block text-xs muted">{hint}</span>}</label>
}
