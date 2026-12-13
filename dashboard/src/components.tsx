// Reusable building blocks of the user-facing MVP. No numerical scores are rendered here.
import { type ReactNode, useState } from 'react'
import {
  controlStatus, dataClassLabel, displayTitle, fmtDate, whyItMatters, GROUP_HELP, GROUP_TITLE, issueLabel, type FindingGroup, type Limitation,
  overviewCounts, pillars, plainStatus, STATUS, STATUS_ORDER, type StatusKey, tierLabel,
} from './model'
import type { Assessment, Control, Dashboard, Issue } from './types'

// ------------------------------------------------------------------ primitives
export function StatusBadge({ k, title }: { k: StatusKey; title?: string }) {
  const s = STATUS[k]
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium" title={title ?? s.help}>
      <span aria-hidden className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-bold"
        style={{ background: s.color, color: k === 'not_applicable' ? 'var(--ink)' : '#fff' }}>{s.icon}</span>
      {s.label}
    </span>
  )
}

export function Tag({ children, tone = 'neutral', title }: { children: ReactNode; tone?: 'neutral' | 'accent' | 'warn' | 'critical'; title?: string }) {
  const bg = { neutral: 'var(--surface-2)', accent: 'var(--accent-soft)', warn: 'color-mix(in srgb, var(--warning) 28%, transparent)',
    critical: 'color-mix(in srgb, var(--critical) 18%, transparent)' }[tone]
  return <span title={title} className="inline-block rounded px-1.5 py-0.5 text-[11px] font-medium" style={{ background: bg, color: 'var(--ink)' }}>{children}</span>
}

export function DataClassBadge({ value }: { value?: string }) {
  return <Tag tone={value === 'customer' ? 'accent' : value === 'unclassified' ? 'critical' : 'neutral'}
    title="Data classification declared when the assessment was created">{dataClassLabel(value)}</Tag>
}

export function Card({ title, subtitle, actions, children, id }: { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section id={id} className="card scroll-mt-20 p-5">
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>{title && <h2 className="text-base font-semibold">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-sm muted">{subtitle}</p>}</div>
          {actions}
        </div>)}
      {children}
    </section>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm muted">{subtitle}</p>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center gap-3 px-6 py-12 text-center">
      <div className="text-base font-semibold">{title}</div>
      {children && <div className="max-w-md text-sm muted">{children}</div>}
      {action}
    </div>
  )
}

// ------------------------------------------------------------------ status bar (stacked, one row)
export function StatusBar({ counts, total, label }: { counts: Partial<Record<StatusKey, number>>; total: number; label: string }) {
  const parts = STATUS_ORDER.filter(k => counts[k])
  if (!total) return <div className="h-3 rounded" style={{ background: 'var(--surface-2)' }} aria-label={`${label}: no controls`} />
  return (
    <div role="img" aria-label={`${label}: ` + parts.map(k => `${counts[k]} ${STATUS[k].label}`).join(', ')}
      className="flex h-3 w-full gap-[2px] overflow-hidden rounded">
      {parts.map(k => <div key={k} className="bar-seg h-full" title={`${STATUS[k].label}: ${counts[k]}`}
        style={{ width: `${(counts[k]! / total) * 100}%`, background: STATUS[k].color }} />)}
    </div>
  )
}

export function StatusLegend({ keys = STATUS_ORDER }: { keys?: StatusKey[] }) {
  return <div className="flex flex-wrap gap-x-4 gap-y-1.5">{keys.map(k => <StatusBadge key={k} k={k} />)}</div>
}

// ------------------------------------------------------------------ assessment overview
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt className="text-xs muted">{label}</dt><dd className="mt-0.5 text-sm font-medium">{children}</dd></div>
}
function Metric({ label, value, note, tone }: { label: string; value: ReactNode; note?: ReactNode; tone?: string }) {
  return (
    <div className="rounded-lg p-4" style={{ background: 'var(--surface-2)' }}>
      <div className="text-xs font-medium muted">{label}</div>
      <div className="num mt-1 text-3xl font-semibold" style={tone ? { color: tone } : undefined}>{value}</div>
      {note && <div className="mt-1 text-xs muted">{note}</div>}
    </div>
  )
}

export function AssessmentOverview({ d, a }: { d: Dashboard; a?: Assessment }) {
  const c = overviewCounts(d)
  return (
    <Card title="Summary"
      subtitle="What we found when we compared this organisation's Microsoft 365 security settings with Oreta's list of security controls.">
      <dl className="mb-5 grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-3 xl:grid-cols-6">
        <Fact label="Organisation">{a?.organisation ?? '—'}</Fact>
        <Fact label="Assessment">{a?.assessment ?? '—'}</Fact>
        <Fact label="Date of the Microsoft assessment">{fmtDate(d.meta.zta_executed_at)}</Fact>
        <Fact label="Microsoft assessment version">{d.meta.zta_version ?? '—'}</Fact>
        <Fact label="Compared with">{d.meta.baseline_name ?? 'Oreta baseline'} <span className="text-xs muted">v{d.meta.catalogue_version}</span></Fact>
        <Fact label="Type of data"><DataClassBadge value={d.meta.data_class} /></Fact>
      </dl>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Metric label="Security controls" value={c.controls}
          note={`Things we expect to be set up. Microsoft ran ${c.testsEvaluated} of its ${c.testsTotal} checks.`} />
        <Metric label="Could be checked" value={c.evaluated} note={`of ${c.controls} security controls`} />
        <Metric label="Need fixing" value={c.confirmed} tone="var(--critical-ink)"
          note={<>{c.mandatoryDeviations} of them are required{c.unconfirmed ? ` · ${c.unconfirmed} more possible issue(s)` : ''}</>} />
        <Metric label="Could not be checked" value={c.notAssessed}
          note={c.notAssessed ? 'Not the same as OK' : 'Everything could be checked'} />
      </div>
    </Card>
  )
}

// ------------------------------------------------------------------ pillar breakdown
export function PillarBreakdown({ d, onOpen }: { d: Dashboard; onOpen?: (pillar: string) => void }) {
  const ps = pillars(d)
  return (
    <Card title="Results by security area"
      subtitle="Microsoft groups Zero Trust security into areas such as Identity (who can sign in) and Devices (laptops and phones). Each bar shows that area's security controls. Grey means it could not be checked, which is not the same as OK.">
      <div className="space-y-3">
        {ps.map(p => {
          const dev = (p.counts.deviation ?? 0) + (p.counts.unconfirmed ?? 0)
          const na = (p.counts.not_assessed ?? 0) + (p.counts.incomplete ?? 0) + (p.counts.unable ?? 0) + (p.counts.access_limited ?? 0)
          const ok = (p.counts.compliant ?? 0) + (p.counts.compliant_partial ?? 0) + (p.counts.compliant_unproven ?? 0)
          const Row = onOpen && p.controls.length ? 'button' : 'div'
          return (
            <Row key={p.id} onClick={onOpen && p.controls.length ? () => onOpen(p.id) : undefined}
              className="grid w-full grid-cols-[8.5rem_1fr] items-center gap-4 text-left text-sm md:grid-cols-[10rem_1fr_17rem]">
              <span className="font-medium">{p.name}</span>
              {p.controls.length ? <StatusBar counts={p.counts} total={p.controls.length} label={p.name} />
                : <span className="text-xs muted">{p.status === 'deferred' ? 'Not checked in this version of Oreta' : 'Oreta has no security controls for this area yet'}</span>}
              <span className="col-span-2 text-xs muted md:col-span-1 md:text-right">
                {p.controls.length ? <>{p.controls.length} controls · <b style={{ color: dev ? 'var(--critical-ink)' : undefined }}>{dev} need fixing</b> · {ok} OK · {na} not checked</> : ''}
              </span>
            </Row>)
        })}
      </div>
      <div className="mt-4 border-t hair pt-3"><StatusLegend /></div>
    </Card>
  )
}

// ------------------------------------------------------------------ findings
const ctlMap = (d: Dashboard) => Object.fromEntries(d.controls.map(c => [c.id, c])) as Record<string, Control>

export function FindingCard({ d, issue, onOpen, compact }: { d: Dashboard; issue: Issue; onOpen: () => void; compact?: boolean }) {
  const ctl = ctlMap(d)
  const first = ctl[issue.controls[0]]
  const rec = issue.recommendations[0]
  const what = issue.group_recommendation?.summary ?? rec?.observed_state[0]?.result ?? first?.result_reason
  const status = plainStatus(issue)
  return (
    <article className="card p-4">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Tag tone={issue.top_rank ? 'accent' : issue.confirmed ? 'neutral' : 'warn'}>{issueLabel(issue)}</Tag>
        <Tag title="How important this security control is: Required, Recommended or Optional">{tierLabel(issue.max_tier)}</Tag>
        {issue.controls.length > 1 && <Tag title="These settings are all changed on the same settings page, so they can be fixed together">{issue.controls.length} settings · fix together</Tag>}
        {!issue.confirmed && <Tag tone="warn">Weak proof</Tag>}
      </div>
      <h3 className="mt-2 text-[15px] font-semibold leading-snug">{displayTitle(issue)}</h3>
      {what && <p className="mt-1 line-clamp-2 text-sm">{what}</p>}
      {!compact && first && <p className="mt-1.5 line-clamp-2 text-sm muted"><b className="font-medium">Why it matters:</b> {whyItMatters(first)}</p>}
      {status && <p className="mt-1.5 text-xs muted">{status}</p>}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs muted">
          {issue.controls.length > 1 ? `Covers ${issue.controls.length} security controls` : (first?.name ?? '')}
        </div>
        <button onClick={onOpen} className="btn btn-secondary text-sm">View details →</button>
      </div>
    </article>
  )
}

export function FindingSection({ d, group, items, onOpen, id }: { d: Dashboard; group: FindingGroup; items: Issue[]; onOpen: (i: Issue) => void; id?: string }) {
  if (!items.length) return null
  return (
    <div id={id} className="scroll-mt-20">
      <h3 className="text-sm font-semibold">{GROUP_TITLE[group]} <span className="num muted font-normal">({items.length})</span></h3>
      <p className="mb-3 text-xs muted">{GROUP_HELP[group]}</p>
      <div className={group === 'priority' ? 'grid gap-3 xl:grid-cols-2' : 'space-y-2'}>
        {items.map(i => group === 'priority'
          ? <FindingCard key={i.issue_id} d={d} issue={i} onOpen={() => onOpen(i)} />
          : <CompactFinding key={i.issue_id} d={d} issue={i} onOpen={() => onOpen(i)} />)}
      </div>
    </div>
  )
}

function CompactFinding({ d, issue, onOpen }: { d: Dashboard; issue: Issue; onOpen: () => void }) {
  const ctl = ctlMap(d)
  return (
    <button onClick={onOpen} className="card grid w-full grid-cols-[1fr_auto] items-center gap-3 p-3 text-left hover:border-[var(--accent)]">
      <span>
        <span className="font-medium">{displayTitle(issue)}</span>
        <span className="ml-2 text-xs muted">{issue.controls.length > 1 ? `${issue.controls.length} security controls` : ctl[issue.controls[0]]?.name ?? ''}</span>
        <span className="block text-xs muted">{plainStatus(issue)}</span>
      </span>
      <span className="text-sm" style={{ color: 'var(--accent)' }}>Details →</span>
    </button>
  )
}

// ------------------------------------------------------------------ limitations
const LEVEL = { critical: { c: 'var(--critical)', i: '!' }, warning: { c: 'var(--warning)', i: '!' }, info: { c: 'var(--neutral)', i: 'i' } }
export function LimitationsList({ items, max, onMore }: { items: Limitation[]; max?: number; onMore?: () => void }) {
  const [all, setAll] = useState(false)
  const shown = max && !all ? items.slice(0, max) : items
  if (!items.length) return <p className="text-sm muted">Nothing limited this assessment.</p>
  return (
    <div>
      <ul className="space-y-2.5">{shown.map((l, i) => (
        <li key={i} className="flex gap-3 text-sm">
          <span aria-hidden className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold"
            style={{ background: LEVEL[l.level].c, color: l.level === 'warning' ? '#191919' : '#fff' }}>{LEVEL[l.level].i}</span>
          <span><b className="font-semibold">{l.title}.</b> <span className="muted">{l.text}</span></span>
        </li>))}</ul>
      {max && items.length > max && (
        <button className="mt-3 text-sm underline" style={{ color: 'var(--accent)' }}
          onClick={() => (onMore ? onMore() : setAll(!all))}>{all ? 'Show fewer' : `Show all ${items.length}`}</button>)}
    </div>
  )
}

// ------------------------------------------------------------------ controls by pillar (evidence browser)
export function ControlRow({ c, open, onToggle, children }: { c: Control; open: boolean; onToggle: () => void; children?: ReactNode }) {
  return (
    <div className="border-b hair last:border-b-0">
      <button onClick={onToggle} aria-expanded={open} title={c.id} className="grid w-full grid-cols-[1fr_auto] items-center gap-3 px-1 py-2.5 text-left text-sm md:grid-cols-[1fr_7rem_14rem]">
        <span className="font-medium">{c.name}</span>
        <span className="hidden text-xs muted md:inline">{tierLabel(c.tier)}</span>
        <StatusBadge k={controlStatus(c)} />
      </button>
      {open && children}
    </div>
  )
}
