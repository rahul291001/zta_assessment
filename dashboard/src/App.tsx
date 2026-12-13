import { useCallback, useEffect, useState } from 'react'
import { apiFetch, captureSessionToken, hasSession } from './api'
import { DataClassBadge } from './components'
import { BaselinePage } from './baseline'
import { ChecksPage } from './checks'
import { AssessmentsPage, DashboardPage, FindingPage, NewAssessmentPage, ReportsPage, ResultsPage, TechnicalPage } from './pages'
import type { Assessment, Dashboard } from './types'

captureSessionToken()

// Hash routes: #/dashboard  #/assessments  #/new  #/reports
//              #/a/<run>  #/a/<run>/<section>[/<arg>]  #/a/<run>/finding/<issue>  #/a/<run>/technical/<tab>[/<arg>]
function parse(): string[] {
  const h = location.hash.replace(/^#\/?/, '')
  return h ? h.split('/').map(decodeURIComponent) : ['dashboard']
}
const NAV = [['dashboard', 'Dashboard'], ['assessments', 'Assessments'], ['new', 'New assessment'], ['reports', 'Reports'],
  ['baseline', 'Baseline'], ['checks', 'Microsoft checks']] as const
const CURRENT = 'oreta-current'

export default function App() {
  const [route, setRoute] = useState(parse)
  const [assessments, setAssessments] = useState<Assessment[]>([])
  const [loaded, setLoaded] = useState(() => !hasSession())
  const [current, setCurrent] = useState<string | null>(() => {
    const r = parse()
    return r[0] === 'a' && r[1] ? r[1] : sessionStorage.getItem(CURRENT)
  })
  const [cache, setCache] = useState<Record<string, Dashboard>>({})
  const [files, setFiles] = useState<Record<string, { name: string; bytes: number }[]>>({})
  const [err, setErr] = useState<string | null>(() => hasSession() ? null
    : 'No session. Open Oreta with the link printed by `oreta serve` (it contains #session=...).')
  const [theme, setTheme] = useState(() => (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  const select = useCallback((id: string) => { setCurrent(id); sessionStorage.setItem(CURRENT, id) }, [])

  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  useEffect(() => {
    const f = () => {
      const r = parse()
      setRoute(r)
      if (r[0] === 'a' && r[1]) select(r[1])        // opening an assessment makes it the current one
      window.scrollTo(0, 0)
    }
    addEventListener('hashchange', f)
    return () => removeEventListener('hashchange', f)
  }, [select])
  const nav = useCallback((path: string) => { location.hash = path }, [])

  const refresh = useCallback(async () => {
    if (!hasSession()) return
    try {
      const r = await apiFetch('/api/assessments')
      if (!r.ok) throw new Error(String(r.status))
      setAssessments(await r.json()); setErr(null)
    } catch { setErr('Oreta is not reachable or the session has expired. Restart it with `oreta serve` and open the new link.') }
    setLoaded(true)
  }, [])
  useEffect(() => { refresh() }, [refresh])

  // the assessment being viewed: from the URL, else the last one chosen, else the most recent completed one
  const completed = assessments.filter(a => a.status === 'completed')
  const routeRun = route[0] === 'a' ? route[1] : undefined
  const fallback = [...completed].sort((a, b) => (b.zta_executed_at ?? '').localeCompare(a.zta_executed_at ?? ''))
    .sort((a, b) => Number(a.run_id === 'default') - Number(b.run_id === 'default'))[0]?.run_id ?? null
  const active = routeRun ?? (current && completed.some(a => a.run_id === current) ? current : fallback)

  useEffect(() => {
    if (!active || cache[active] || !hasSession()) return
    apiFetch(`/api/runs/${encodeURIComponent(active)}/dashboard`).then(r => { if (!r.ok) throw new Error(); return r.json() })
      .then(d => setCache(c => ({ ...c, [active]: d }))).catch(() => setErr('This assessment has no completed, valid results.'))
    apiFetch(`/api/runs/${encodeURIComponent(active)}/exports`).then(r => r.json())
      .then(f => setFiles(x => ({ ...x, [active]: f }))).catch(() => undefined)
  }, [active, cache])

  const d = active ? cache[active] ?? null : null
  const a = assessments.find(x => x.run_id === active)
  const page = route[0]
  const section = page === 'a' ? route[2] : undefined
  const navKey = page === 'a' ? 'assessments' : page

  let body
  if (!loaded) body = <p className="muted">Loading…</p>
  else if (page === 'assessments') body = <AssessmentsPage assessments={assessments} nav={nav} onRefresh={refresh} />
  else if (page === 'new') body = <NewAssessmentPage onDone={async id => { await refresh(); setCache(c => { const n = { ...c }; delete n[id]; return n }); select(id); nav(`#/a/${encodeURIComponent(id)}`) }} />
  else if (page === 'baseline') body = <BaselinePage />
  else if (page === 'checks') body = <ChecksPage nav={nav} />
  else if (page === 'reports') body = <ReportsPage assessments={assessments} current={active} a={a} d={d} files={active ? files[active] ?? [] : []} onSelect={select} />
  else if (page === 'a' && active) {
    if (!d) body = <p className="muted">Loading assessment…</p>
    else if (section === 'finding') body = <FindingPage d={d} runId={active} issueId={route[3] ?? ''} nav={nav} />
    else if (section === 'technical') body = <TechnicalPage d={d} runId={active} tab={route[3] ?? 'prioritisation'} arg={route[4]} nav={nav} files={files[active] ?? []} />
    else body = <ResultsPage d={d} a={a} runId={active} nav={nav} focus={section} focusArg={route[3]} />
  } else body = <DashboardPage assessments={assessments} current={active} a={a} d={d} nav={nav} onSelect={select} />

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r hair p-4 md:flex" style={{ background: 'var(--surface)' }}>
        <button onClick={() => nav('#/dashboard')} className="mb-7 text-left">
          <div className="text-lg font-semibold tracking-tight">Oreta</div>
          <div className="text-xs muted">Microsoft 365 security check</div>
        </button>
        <nav aria-label="Main" className="space-y-0.5 text-sm">
          {NAV.map(([k, label]) => (
            <button key={k} onClick={() => nav(`#/${k}`)} aria-current={navKey === k ? 'page' : undefined}
              className="block w-full rounded-md px-2.5 py-2 text-left hover:bg-[var(--surface-2)]"
              style={navKey === k ? { background: 'var(--accent-soft)', fontWeight: 600 } : {}}>{label}</button>))}
        </nav>
        {a && a.status === 'completed' && (
          <div className="mt-6 rounded-lg border hair p-3 text-xs">
            <div className="muted">Current assessment</div>
            <div className="mt-0.5 font-medium">{a.organisation}</div>
            <div className="muted">{a.assessment}</div>
            <div className="mt-1.5"><DataClassBadge value={a.data_class} /></div>
            <div className="mt-2 flex flex-col gap-1">
              <button className="text-left hover:underline" style={{ color: 'var(--accent)' }} onClick={() => nav(`#/a/${encodeURIComponent(a.run_id)}`)}>Results</button>
              <button className="text-left hover:underline muted" onClick={() => nav(`#/a/${encodeURIComponent(a.run_id)}/technical/prioritisation`)}>Details for IT specialists</button>
            </div>
          </div>)}
        <div className="mt-auto space-y-2 text-xs">
          <button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} className="w-full rounded-md border hair px-2 py-1.5">
            {theme === 'dark' ? 'Light' : 'Dark'} theme</button>
          <p className="muted">Runs on this computer only · prototype</p>
        </div>
      </aside>

      <main className="min-w-0 flex-1 px-5 py-6 md:px-10 md:py-8">
        <nav aria-label="Main" className="mb-5 flex gap-2 overflow-x-auto text-sm md:hidden">
          {NAV.map(([k, label]) => <button key={k} onClick={() => nav(`#/${k}`)} className="whitespace-nowrap rounded border hair px-2 py-1"
            style={navKey === k ? { background: 'var(--accent-soft)' } : {}}>{label}</button>)}
        </nav>
        {err && <div role="alert" className="card mb-5 p-3 text-sm" style={{ borderColor: 'var(--critical)' }}>{err}</div>}
        <div className="mx-auto max-w-7xl">{body}</div>
      </main>
    </div>
  )
}
