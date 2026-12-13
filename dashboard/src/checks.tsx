// Microsoft checks map (owner request 2026-12-09): every Microsoft Zero Trust Assessment check Oreta knows about,
// by Microsoft's security area, and where each one sits in a chosen baseline. Names come from the analysed
// assessments (Microsoft's own text); the baseline itself only stores check numbers.
import { useEffect, useMemo, useState } from 'react'
import { apiFetch } from './api'
import { Card, Empty, PageHeader, Tag } from './components'

type Use = { control: string; name: string; role: 'direct' | 'unassessed' | 'related'; role_word: string; area: string }
type Check = {
  id: string; title: string; area: string; areas: string[]; category: string; risk: string; about: string
  seen_in: number; zta_versions: string[]; used_by: Use[]; parked: string | null
  name_source?: 'microsoft' | 'entered' | 'unknown'; entered_by?: string | null
}
type BaselineInfo = { id: string; name: string; default: boolean; archived: boolean; version: string }
type Status = 'control' | 'aside' | 'gap' | 'unseen'

const AREAS: [string, string][] = [['Identity', 'Identity'], ['Devices', 'Devices'], ['Network', 'Network'],
  ['Infrastructure', 'Infrastructure'], ['Data', 'Data'], ['SecOps', 'Security Operations'], ['AI', 'AI'], ['', 'No area given']]
const STATUS: Record<Status, { label: string; hint: string; color: string }> = {
  control: { label: 'In a control', hint: 'Used by at least one control of this baseline.', color: 'var(--good)' },
  aside: { label: 'Kept aside', hint: 'Deliberately left out of the controls, with a reason.', color: 'var(--neutral)' },
  gap: { label: 'Not in the baseline', hint: 'Microsoft runs it, but this baseline does not use it yet. Add it on the Baseline page if it matters.', color: 'var(--warning)' },
  unseen: { label: 'Expected, never seen', hint: 'The baseline uses this number, but no analysed assessment contained it (a newer, older or mistyped check).', color: 'var(--critical)' },
}
const ROLE: Record<Use['role'], string> = { direct: 'decides the result', unassessed: 'counts when it runs', related: 'for information only' }

const statusOf = (c: Check): Status => c.used_by.length ? (c.seen_in ? 'control' : 'unseen') : c.parked ? 'aside' : 'gap'
const areaKeys = (c: Check) => c.areas.length ? c.areas : ['']

export function ChecksPage({ nav }: { nav: (hash: string) => void }) {
  const [list, setList] = useState<BaselineInfo[] | null>(null)
  const [bid, setBid] = useState('')
  const [lib, setLib] = useState<Record<string, Check> | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [area, setArea] = useState<string | null>(null)
  const [status, setStatus] = useState<Status | null>(null)

  useEffect(() => {
    apiFetch('/api/baselines').then(r => { if (!r.ok) throw new Error(); return r.json() })
      .then((l: BaselineInfo[]) => { setList(l); setBid(l.find(b => b.default)?.id ?? l[0]?.id ?? '') })
      .catch(() => setErr('The baselines could not be loaded. Check that Oreta is still running.'))
  }, [])
  useEffect(() => {
    if (!bid) return
    setLib(null)
    apiFetch(`/api/baseline/checks?baseline=${encodeURIComponent(bid)}`).then(r => { if (!r.ok) throw new Error(); return r.json() })
      .then(setLib).catch(() => setErr('The Microsoft checks could not be loaded. Check that Oreta is still running.'))
  }, [bid])

  const checks = useMemo(() => Object.values(lib ?? {}), [lib])
  const counts = useMemo(() => {
    const m: Record<string, Record<Status, number>> = {}
    for (const [k] of AREAS) m[k] = { control: 0, aside: 0, gap: 0, unseen: 0 }
    for (const c of checks) for (const a of areaKeys(c)) (m[a] ?? (m[a] = { control: 0, aside: 0, gap: 0, unseen: 0 }))[statusOf(c)]++
    return m
  }, [checks])
  const shown = useMemo(() => {
    const w = q.toLowerCase().trim()
    return checks.filter(c => (area === null || areaKeys(c).includes(area)) && (!status || statusOf(c) === status)
      && (!w || `${c.id} ${c.title} ${c.category} ${c.used_by.map(u => u.name).join(' ')}`.toLowerCase().includes(w)))
  }, [checks, q, area, status])

  if (err) return <><PageHeader title="Microsoft checks" /><Empty title="Not available">{err}</Empty></>
  if (!list || !lib) return <p className="muted">Loading the Microsoft checks…</p>
  const total = (s: Status) => checks.filter(c => statusOf(c) === s).length
  const pick = (a: string | null, s: Status | null) => { setArea(a); setStatus(s) }
  const versions = [...new Set(checks.flatMap(c => c.zta_versions))].filter(v => v !== '?')

  return (
    <>
      <PageHeader title="Microsoft checks"
        subtitle="Every check from Microsoft's Zero Trust Assessment that Oreta has seen, by Microsoft's security area, and where each one sits in a baseline. A baseline only stores check numbers; the names come from the assessments analysed on this computer."
        actions={<label className="text-sm">Baseline{' '}
          <select className="field" value={bid} onChange={e => setBid(e.target.value)} aria-label="Baseline">
            {list.map(b => <option key={b.id} value={b.id}>{b.name}{b.default ? ' (default)' : ''}{b.archived ? ' · archived' : ''}</option>)}
          </select></label>} />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-5">
        <button className="card p-4 text-left" onClick={() => pick(null, null)}>
          <div className="text-xs muted">Checks known</div><div className="num text-2xl font-semibold">{checks.length}</div>
          <div className="text-xs muted">{versions.length ? `seen in Microsoft version ${versions.join(', ')}` : 'no assessment analysed yet'}</div></button>
        {(Object.keys(STATUS) as Status[]).map(s => (
          <button key={s} className="card p-4 text-left" onClick={() => pick(null, s)} title={STATUS[s].hint}
            style={status === s && area === null ? { borderColor: 'var(--accent)' } : {}}>
            <div className="flex items-center gap-1.5 text-xs muted"><span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: STATUS[s].color }} />{STATUS[s].label}</div>
            <div className="num text-2xl font-semibold">{total(s)}</div>
            <div className="text-xs muted">{STATUS[s].hint}</div></button>))}
      </div>

      <Card title="Map by security area" subtitle="Rows are Microsoft's security areas; click a number to list those checks. A check Microsoft files under two areas (for example Data and AI) appears in both rows.">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b hair text-left text-xs muted"><th className="py-1.5 pr-3">Microsoft area</th>
              {(Object.keys(STATUS) as Status[]).map(s => <th key={s} className="pr-3 text-right">{STATUS[s].label}</th>)}
              <th className="pr-3 text-right">All</th><th className="min-w-[10rem]">Share in a control</th></tr></thead>
            <tbody>{AREAS.filter(([k]) => Object.values(counts[k] ?? {}).some(Boolean)).map(([k, label]) => {
              const row = counts[k], all = row.control + row.aside + row.gap + row.unseen
              return <tr key={k || 'none'} className="border-b hair last:border-b-0">
                <td className="py-2 pr-3"><button className="font-medium hover:underline" onClick={() => pick(k, null)}>{label}</button></td>
                {(Object.keys(STATUS) as Status[]).map(s => <td key={s} className="num pr-3 text-right">
                  {row[s] ? <button className="hover:underline" style={s === 'gap' || s === 'unseen' ? { fontWeight: 600 } : {}} onClick={() => pick(k, s)}>{row[s]}</button> : <span className="muted">0</span>}</td>)}
                <td className="num pr-3 text-right"><button className="hover:underline" onClick={() => pick(k, null)}>{all}</button></td>
                <td><div className="flex h-2.5 overflow-hidden rounded" style={{ background: 'var(--surface-2)' }}>
                  {(Object.keys(STATUS) as Status[]).map(s => row[s] ? <div key={s} style={{ width: `${(row[s] / all) * 100}%`, background: STATUS[s].color }} title={`${STATUS[s].label}: ${row[s]}`} /> : null)}
                </div></td></tr>
            })}</tbody>
          </table>
        </div>
      </Card>

      <div className="mt-5">
        <Card title={`${shown.length} check${shown.length === 1 ? '' : 's'}${area !== null ? ` · ${AREAS.find(([k]) => k === area)?.[1] ?? area}` : ''}${status ? ` · ${STATUS[status].label}` : ''}`}
          actions={<div className="flex flex-wrap items-center gap-2">
            <input className="field" placeholder="Search number, name or control" value={q} onChange={e => setQ(e.target.value)} aria-label="Search checks" />
            {(area !== null || status) && <button className="btn btn-secondary text-xs" onClick={() => pick(null, null)}>Show all</button>}
            <button className="btn btn-secondary text-xs" onClick={() => nav('#/baseline')}>Open the Baseline page</button></div>}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b hair text-left text-xs muted"><th className="py-1.5 pr-3">Check</th><th className="pr-3">Name</th>
                <th className="pr-3">Microsoft area</th><th className="pr-3">Risk</th><th className="pr-3">Where it sits in this baseline</th><th>Seen in</th></tr></thead>
              <tbody>{shown.slice(0, 400).map(c => {
                const s = statusOf(c)
                return <tr key={c.id} className="border-b hair align-top last:border-b-0">
                  <td className="num py-2 pr-3">{c.id}</td>
                  <td className="py-2 pr-3"><div>{c.title}{c.name_source === 'entered' && <span className="text-xs muted"> (name entered by {c.entered_by ?? 'us'})</span>}</div>{c.about && <div className="text-xs muted">{c.about}</div>}</td>
                  <td className="py-2 pr-3 text-xs">{c.areas.map(a => AREAS.find(([k]) => k === a)?.[1] ?? a).join(', ') || '—'}</td>
                  <td className="py-2 pr-3 text-xs">{c.risk || '—'}</td>
                  <td className="py-2 pr-3 text-xs">
                    <span className="mb-1 inline-flex items-center gap-1.5"><span className="inline-block h-2 w-2 rounded-full" style={{ background: STATUS[s].color }} />{STATUS[s].label}</span>
                    {c.used_by.map(u => <div key={u.control + u.role}>{u.name} <span className="muted">({ROLE[u.role]})</span></div>)}
                    {c.parked && <div className="muted">{c.parked}</div>}</td>
                  <td className="py-2 text-xs">{c.seen_in ? <>{c.seen_in} assessment{c.seen_in === 1 ? '' : 's'}<div className="muted">version {c.zta_versions.join(', ')}</div></> : <Tag>never</Tag>}</td>
                </tr>
              })}</tbody>
            </table>
            {shown.length > 400 && <p className="py-2 text-xs muted">Showing the first 400. Search or click the map to narrow the list.</p>}
            {!shown.length && <p className="py-3 text-sm muted">No check matches.</p>}
          </div>
        </Card>
      </div>
      <p className="mt-4 text-xs muted">Oreta only knows checks that appear in an assessment analysed on this computer. When Microsoft adds checks,
        analyse an assessment made with the newer version of Microsoft's tool and they appear here as "Not in the baseline".</p>
    </>
  )
}
