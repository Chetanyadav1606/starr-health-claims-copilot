import { AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, CircleHelp, Clock3, Inbox, Loader2, MinusCircle, X, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { label } from '../lib/format'

type Tone = 'ok' | 'warn' | 'bad' | 'info' | 'neutral' | 'violet'
const TONE: Record<Tone, string> = { ok: 'text-ok', warn: 'text-warn', bad: 'text-bad', info: 'text-blue-ink', neutral: 'text-ink-2', violet: 'text-violet' }
const STATUS: Record<string, [Tone, any]> = {
  approve: ['ok', CheckCircle2], approved: ['ok', CheckCircle2], confirmed: ['ok', CheckCircle2], ready: ['ok', CheckCircle2], done: ['ok', CheckCircle2], matched: ['ok', CheckCircle2], ok: ['ok', CheckCircle2], verified: ['ok', CheckCircle2], officer_verified: ['violet', CheckCircle2],
  partial: ['info', MinusCircle], reject: ['bad', XCircle], rejected: ['bad', XCircle], failed: ['bad', XCircle], mismatch: ['bad', XCircle], high: ['bad', AlertTriangle], conflict: ['bad', AlertTriangle],
  query: ['warn', CircleHelp], medium: ['warn', AlertTriangle], low_confidence: ['warn', AlertTriangle], open: ['warn', Clock3], pending: ['neutral', Clock3], queued: ['neutral', Clock3], single_source: ['neutral', MinusCircle], dismissed: ['neutral', MinusCircle],
  processing: ['info', Loader2], running: ['info', Loader2], sending: ['info', Loader2],
}
export function Status({ value, text }: { value?: string | null; text?: string }) {
  if (!value) return <span className="text-ink-3">–</span>
  const [tone, Icon] = STATUS[value] ?? ['neutral', MinusCircle]
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-[13px] font-medium ${TONE[tone]}`}>
    <Icon size={14} className={Icon === Loader2 ? 'animate-spin' : ''} aria-hidden />{text ?? label(value)}</span>
}
export function Tag({ children, tone = 'neutral', title }: { children: ReactNode; tone?: Tone; title?: string }) {
  return <span title={title} className={`inline-flex items-center gap-1 whitespace-nowrap rounded-[5px] border border-line bg-raised px-1.5 py-px text-xs ${TONE[tone]}`}>{children}</span>
}
export function Card({ title, action, children, className = '', pad = true }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return <section className={`card min-w-0 ${className}`}>
    {title && <header className="flex min-h-11 flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2"><h2>{title}</h2>{action}</header>}
    <div className={pad ? 'p-4' : ''}>{children}</div></section>
}
export function Page({ title, sub, actions, children }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return <div className="mx-auto max-w-[1560px] space-y-4 p-4 lg:p-6">
    <div className="flex flex-wrap items-end justify-between gap-3"><div className="min-w-0"><h1>{title}</h1>{sub && <p className="mt-0.5 max-w-3xl text-ink-2">{sub}</p>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}</div>{children}</div>
}
export const Skeleton = ({ rows = 6 }: { rows?: number }) => <div className="space-y-2 p-4" aria-label="Loading">{Array.from({ length: rows }, (_, i) => <div key={i} className="skel h-8" />)}</div>
export const Empty = ({ title, children }: { title: string; children?: ReactNode }) =>
  <div className="flex flex-col items-center gap-1 px-4 py-10 text-center"><Inbox size={22} className="text-ink-3" aria-hidden /><p className="font-medium">{title}</p>{children && <div className="max-w-md text-ink-2">{children}</div>}</div>
export const Problem = ({ error, retry }: { error: unknown; retry?: () => void }) =>
  <div role="alert" className="flex flex-wrap items-center gap-3 p-4 text-bad"><AlertTriangle size={16} /><span className="flex-1">{(error as Error).message}</span>{retry && <button className="btn btn-sm" onClick={retry}>Try again</button>}</div>
/** Shared loading / error / data switch for a query. */
export function Load<T>({ q, children, rows }: { q: { data?: T; error: unknown; isLoading: boolean; refetch: () => void }; children: (d: T) => ReactNode; rows?: number }) {
  if (q.data !== undefined) return <>{children(q.data)}</>
  if (q.error) return <Problem error={q.error} retry={q.refetch} />
  return <Skeleton rows={rows} />
}
export function Tabs({ tabs, value, onChange }: { tabs: [string, ReactNode][]; value: string; onChange: (v: string) => void }) {
  return <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-line px-2">{tabs.map(([k, t]) =>
    <button key={k} role="tab" aria-selected={k === value} onClick={() => onChange(k)}
      className={`-mb-px flex h-10 shrink-0 items-center gap-1.5 border-b-2 px-2.5 text-[13px] font-medium ${k === value ? 'border-blue text-ink' : 'border-transparent text-ink-2 hover:text-ink'}`}>{t}</button>)}</div>
}
export function Pager({ page, size, total, onPage }: { page: number; size: number; total: number; onPage: (p: number) => void }) {
  const last = Math.max(1, Math.ceil(total / size))
  return <div className="flex items-center justify-between gap-2 border-t border-line px-3 py-2 text-[13px] text-ink-2"><span className="num">{total ? `${(page - 1) * size + 1}–${Math.min(total, page * size)} of ${total}` : 'No results'}</span>
    <div className="flex items-center gap-1"><button className="btn btn-sm" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}><ChevronLeft size={14} /></button>
      <span className="num px-1">{page} / {last}</span><button className="btn btn-sm" aria-label="Next page" disabled={page >= last} onClick={() => onPage(page + 1)}><ChevronRight size={14} /></button></div></div>
}
export function Dialog({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { const d = ref.current!; if (open && !d.open) d.showModal(); if (!open && d.open) d.close() }, [open])
  return <dialog ref={ref} onClose={onClose} onClick={e => e.target === ref.current && onClose()}
    className={`m-auto w-[calc(100%-24px)] ${wide ? 'max-w-3xl' : 'max-w-lg'} rounded-xl border border-line-strong bg-panel p-0 text-ink shadow-2xl`}>
    {open && <><header className="flex items-center justify-between border-b border-line px-4 py-3"><h2>{title}</h2><button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close"><X size={16} /></button></header>
      <div className="max-h-[75vh] overflow-y-auto p-4">{children}</div></>}</dialog>
}
const ToastCtx = createContext<(m: string, bad?: boolean) => void>(() => {})
export const useToast = () => useContext(ToastCtx)
export function Toasts({ children }: { children: ReactNode }) {
  const [list, set] = useState<{ id: number; m: string; bad?: boolean }[]>([])
  const push = useCallback((m: string, bad?: boolean) => { const id = Date.now() + Math.random(); set(l => [...l, { id, m, bad }]); setTimeout(() => set(l => l.filter(t => t.id !== id)), bad ? 7000 : 3500) }, [])
  return <ToastCtx.Provider value={push}>{children}<div aria-live="polite" className="fixed bottom-4 right-4 z-50 flex max-w-sm flex-col gap-2">{list.map(t =>
    <div key={t.id} className="locate flex items-start gap-2 rounded-lg border border-line-strong bg-raised px-3 py-2.5 shadow-xl">{t.bad ? <XCircle size={16} className="mt-0.5 shrink-0 text-bad" /> : <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-ok" />}<span>{t.m}</span></div>)}</div></ToastCtx.Provider>
}
export const Fact = ({ k, children }: { k: ReactNode; children: ReactNode }) => <div className="flex items-baseline justify-between gap-4 py-1.5"><dt className="shrink-0 text-ink-2">{k}</dt><dd className="num min-w-0 break-words text-right">{children}</dd></div>
export const Select = ({ value, onChange, options, label: l }: { value: string; onChange: (v: string) => void; options: [string, string][]; label: string }) =>
  <select aria-label={l} className="input" value={value} onChange={e => onChange(e.target.value)}>{options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
