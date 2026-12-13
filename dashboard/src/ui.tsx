import {
  type ColumnDef, flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel,
  getSortedRowModel, type SortingState, useReactTable,
} from '@tanstack/react-table'
import { type ReactNode, useState } from 'react'

// ---------------------------------------------------------------- result states
// Status palette is reserved for states and always paired with icon + label.
export const RESULT_ORDER = ['Baseline deviation', 'Unable to determine', 'Insufficient evidence', 'Not applicable',
  'Compliant (partial evidence)', 'Baseline compliant']
export const RESULT_STYLE: Record<string, { color: string; icon: string; short: string }> = {
  'Baseline deviation': { color: 'var(--critical)', icon: '✕', short: 'Deviation' },
  'Unable to determine': { color: 'var(--serious)', icon: '!', short: 'Unable' },
  'Insufficient evidence': { color: 'var(--neutral)', icon: '?', short: 'Insufficient evidence' },
  'Not applicable': { color: 'var(--neutral-2)', icon: '–', short: 'N/A' },
  'Compliant (partial evidence)': { color: 'color-mix(in srgb, var(--good) 40%, var(--neutral-2))', icon: '◐', short: 'Compliant – partial evidence' },
  'Baseline compliant': { color: 'var(--good)', icon: '✓', short: 'Fully compliant' },
}

export function ResultBadge({ result, assurance, completeness }: { result: string; assurance?: string; completeness?: string }) {
  const shown = result === 'Baseline compliant' && assurance === 'partial' ? 'Compliant (partial evidence)' : result
  const s = RESULT_STYLE[shown] ?? { color: 'var(--neutral)', icon: '?', short: shown }
  result = shown
  const qual = (assurance === 'low_confidence' ? ' (low confidence)' : assurance === 'no_objects_in_scope' ? ' (unproven: nothing in scope)' : '')
    + (completeness ? ` · ${completeness}` : '')
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap">
      <span aria-hidden className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-bold"
        style={{ background: s.color, color: result === 'Not applicable' ? 'var(--ink)' : '#fff' }}>{s.icon}</span>
      {s.short}{qual}
    </span>
  )
}

export function Pill({ children, tone = 'neutral', title }: { children: ReactNode; tone?: 'neutral' | 'accent' | 'warn'; title?: string }) {
  const style = tone === 'accent' ? { background: 'var(--accent-soft)', color: 'var(--ink)' }
    : tone === 'warn' ? { background: 'color-mix(in srgb, var(--warning) 30%, transparent)', color: 'var(--ink)' }
    : { background: 'var(--surface-2)', color: 'var(--ink-2)' }
  return <span title={title} className="inline-block rounded px-1.5 py-0.5 text-[11px] font-medium" style={style}>{children}</span>
}

// ---------------------------------------------------------------- stat tile
export function StatTile({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="card p-4">
      <div className="text-xs font-medium muted uppercase tracking-wide">{label}</div>
      <div className="mt-1 text-3xl font-semibold">{value}</div>
      {sub && <div className="mt-1 text-xs muted">{sub}</div>}
    </div>
  )
}

// ---------------------------------------------------------------- 100% stacked result bar (one row)
export function ResultBar({ results, total, label }: { results: Record<string, number>; total: number; label: string }) {
  const [hover, setHover] = useState<string | null>(null)
  return (
    <div className="relative">
      <div role="img" aria-label={`${label}: ` + RESULT_ORDER.filter(r => results[r]).map(r => `${results[r]} ${r}`).join(', ')}
        className="flex h-4 w-full gap-[2px] overflow-hidden rounded" style={{ background: 'var(--surface)' }}>
        {RESULT_ORDER.filter(r => results[r]).map(r => (
          <div key={r} className="bar-seg h-full first:rounded-l last:rounded-r cursor-default"
            style={{ width: `${(results[r] / total) * 100}%`, background: RESULT_STYLE[r].color, opacity: hover && hover !== r ? 0.45 : 1 }}
            onMouseEnter={() => setHover(r)} onMouseLeave={() => setHover(null)} />
        ))}
      </div>
      {hover && (
        <div className="card absolute z-10 -top-9 left-0 px-2 py-1 text-xs shadow-sm pointer-events-none whitespace-nowrap">
          <b>{label}</b> · {RESULT_STYLE[hover].short}: <span className="num">{results[hover]}</span> of {total}
        </div>
      )}
    </div>
  )
}

export function ResultLegend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1">
      {RESULT_ORDER.map(r => <ResultBadge key={r} result={r} />)}
    </div>
  )
}

// ---------------------------------------------------------------- data table
export function DataTable<T>({ data, columns, pageSize = 25, globalFilter, initialSort }: {
  data: T[]; columns: ColumnDef<T, any>[]; pageSize?: number; globalFilter?: string; initialSort?: SortingState
}) {
  const [sorting, setSorting] = useState<SortingState>(initialSort ?? [])
  const table = useReactTable({
    data, columns, state: { sorting, globalFilter }, onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(), getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize } },
  })
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            {table.getHeaderGroups().map(hg => (
              <tr key={hg.id} className="border-b hair text-left">
                {hg.headers.map(h => (
                  <th key={h.id} className="px-2 py-2 text-xs font-semibold muted whitespace-nowrap">
                    {h.column.getCanSort() ? (
                      <button className="hover:underline" onClick={h.column.getToggleSortingHandler()}>
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {{ asc: ' ▲', desc: ' ▼' }[h.column.getIsSorted() as string] ?? ''}
                      </button>
                    ) : flexRender(h.column.columnDef.header, h.getContext())}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map(r => (
              <tr key={r.id} className="border-b hair align-top hover:bg-[var(--surface-2)]">
                {r.getVisibleCells().map(c => <td key={c.id} className="px-2 py-1.5">{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex items-center justify-between text-xs muted">
        <span className="num">{table.getFilteredRowModel().rows.length} rows</span>
        {table.getPageCount() > 1 && (
          <span className="flex items-center gap-2">
            <button disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()} className="px-2 disabled:opacity-40">‹ Prev</button>
            <span className="num">{table.getState().pagination.pageIndex + 1} / {table.getPageCount()}</span>
            <button disabled={!table.getCanNextPage()} onClick={() => table.nextPage()} className="px-2 disabled:opacity-40">Next ›</button>
          </span>
        )}
      </div>
    </div>
  )
}

export function Section({ title, subtitle, children, actions }: { title: string; subtitle?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card p-5">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm muted">{subtitle}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  )
}

export const pct = (x: number | null | undefined) => (x == null ? '—' : `${Math.round(x * 100)}%`)
export const human = (s: string | null | undefined) => (s ?? '—').replace(/_/g, ' ')
