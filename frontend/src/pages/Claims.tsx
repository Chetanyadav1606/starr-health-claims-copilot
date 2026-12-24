import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Columns3, Download, Plus, RefreshCw, UserPlus } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Dialog, Empty, Load, Page, Pager, Select, Status, Tabs, Tag, useToast } from '../components/ui'
import { Can } from '../components/Can'
import { api, qs } from '../lib/api'
import { inr, label, when } from '../lib/format'

const COLS: [string, string, string | null, (c: any) => ReactNode, boolean?][] = [
  ['patient', 'Patient', 'patient_name', c => <span className="whitespace-nowrap">{c.patient_name ?? '–'}</span>], ['hospital', 'Hospital', 'hospital', c => c.hospital ?? '–'], ['policy', 'Policy', 'policy_number', c => <>{c.policy_number}<span className="block text-xs text-ink-3">{label(c.plan)}</span></>],
  ['type', 'Claim type', null, c => c.diagnosis ? <>{c.diagnosis}<span className="block text-xs text-ink-3">{label(c.claim_type)}</span></> : '–'], ['billed', 'Billed', 'total_billed', c => inr(c.total_billed), true], ['payable', 'Payable', 'payable_amount', c => <b className="font-medium">{inr(c.payable_amount)}</b>, true],
  ['rec', 'Recommendation', 'recommendation', c => c.status === 'ready' ? <Status value={c.recommendation} /> : <Status value={c.status} text={c.status === 'processing' ? `${label(c.stage)} ${c.progress}%` : label(c.status)} />],
  ['risk', 'Risk', null, c => c.flags.length ? c.flags.map((f: any) => <Status key={f.flag} value={f.severity} text={label(f.flag)} />) : c.needs_review ? <Status value="low_confidence" text="Manual check" /> : <span className="text-ink-3">None</span>],
  ['decision', 'Decision', 'officer_status', c => <><Status value={c.officer_status} /><span className="block text-xs text-ink-3">{c.assigned_to ?? 'Unassigned'}</span></>], ['received', 'Received', 'received_at', c => <span className="num whitespace-nowrap">{when(c.received_at).split(', ').map((t, i) => <span key={i} className={i ? 'block text-xs text-ink-3' : 'block'}>{t}</span>)}</span>],
]
const FILTERS: [string, string, [string, string][]][] = [
  ['recommendation', 'Recommendation', ['approve', 'partial', 'query', 'reject'].map(k => [k, label(k)])], ['officer_status', 'Decision', [['pending', 'Awaiting decision'], ['approved', 'Approved'], ['partial', 'Paid in part'], ['query', 'Query raised'], ['rejected', 'Rejected']]],
  ['plan', 'Plan', ['SMART', 'FAMILY', 'SENIOR'].map(k => [k, label(k)])], ['claim_type', 'Claim type', [['daycare', 'Day-care'], ['medical', 'Medical'], ['surgical', 'Surgical'], ['cataract', 'Cataract']]],
  ['flag', 'Fraud alert', [['any', 'Any alert'], ...['duplicate_bill', 'impossible_dates', 'total_mismatch', 'name_age_mismatch'].map(k => [k, label(k)] as [string, string])]], ['status', 'Processing', [['ready', 'Ready'], ['queued,processing', 'In progress'], ['failed', 'Failed']]], ['source', 'Source', [['dataset', 'Dataset import'], ['upload', 'Uploaded'], ['eval', 'Evaluation API']]],
]
function Table({ fixed = {}, tools }: { fixed?: Record<string, string>; tools?: ReactNode }) {
  const [sp, setSp] = useSearchParams(), nav = useNavigate(), qc = useQueryClient(), toast = useToast()
  const p = Object.fromEntries(sp), [text, setText] = useState(p.q ?? ''), [sel, setSel] = useState<Set<string>>(new Set()), [cfg, setCfg] = useState(false)
  const [hidden, setHidden] = useState<string[]>(() => JSON.parse(localStorage.getItem('hiddenCols') ?? '[]'))
  const set = (o: Record<string, string>) => { const n = new URLSearchParams(sp); Object.entries({ page: '', ...o }).forEach(([k, v]) => v ? n.set(k, v) : n.delete(k)); setSp(n, { replace: true }) }
  useEffect(() => { if (text === (p.q ?? '')) return; const t = setTimeout(() => set({ q: text }), 250); return () => clearTimeout(t) }, [text])
  const { new: _, ...rest } = p, params = { ...rest, ...fixed }, sort = p.sort ?? 'id', page = Number(p.page ?? 1)
  const q = useQuery({ queryKey: ['claims', params], queryFn: () => api('/claims' + qs({ size: 20, ...params })), placeholderData: keepPreviousData, refetchInterval: s => s.state.data?.items.some((c: any) => ['queued', 'processing'].includes(c.status)) ? 3000 : false })
  const officers = useQuery({ queryKey: ['officers'], queryFn: () => api('/officers'), staleTime: 60000 })
  const bulk = useMutation({ mutationFn: (b: any) => api('/claims/bulk', { body: { ids: [...sel], ...b } }), onSuccess: r => { toast(`${r.done.length} updated${r.skipped.length ? `, ${r.skipped.length} skipped because they are decided or in progress` : ''}`); setSel(new Set()); qc.invalidateQueries({ queryKey: ['claims'] }) }, onError: e => toast(e.message, true) })
  const cols = COLS.filter(c => !hidden.includes(c[0])), active = FILTERS.some(([k]) => p[k]) || p.q || p.assigned || p.min_amount || p.max_amount || p.view
  return <div className="card overflow-hidden"><div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
    <input className="input w-full sm:w-64" placeholder="Search claims" aria-label="Search claims" value={text} onChange={e => setText(e.target.value)} />
    {FILTERS.filter(([k]) => !(k in fixed)).map(([k, l, o]) => <Select key={k} label={l} value={p[k] ?? ''} onChange={v => set({ [k]: v })} options={[['', l], ...o]} />)}
    <Select label="Officer" value={p.assigned ?? ''} onChange={v => set({ assigned: v })} options={[['', 'Officer'], ['me', 'Assigned to me'], ['none', 'Unassigned'], ...(officers.data ?? []).map((o: any) => [o.username, o.username] as [string, string])]} />
    <input className="input w-28" type="number" min={0} placeholder="Min billed" aria-label="Minimum billed" defaultValue={p.min_amount} onBlur={e => set({ min_amount: e.target.value })} />
    {active && <button className="btn btn-ghost" onClick={() => { setText(''); setSp({}, { replace: true }) }}>Clear</button>}
    <span className="ml-auto flex gap-2">{tools}<button className="btn" onClick={() => setCfg(true)}><Columns3 size={14} />Columns</button><Can><a className="btn" href={'/api/claims/export.csv' + qs({ ...params, page: '', size: '' })}><Download size={14} />Export</a></Can></span></div>
    {p.view === 'attention' && <p className="border-b border-line bg-raised px-4 py-2 text-ink-2">Showing undecided claims with an alert, a query recommendation or a processing failure.</p>}
    {sel.size > 0 && <div className="flex flex-wrap items-center gap-2 border-b border-line bg-hover px-4 py-2"><b className="num font-medium">{sel.size} selected</b><select className="input" aria-label="Assign to officer" value="" onChange={e => bulk.mutate({ action: 'assign', officer: e.target.value })}><option value="">Assign to</option>{(officers.data ?? []).map((o: any) => <option key={o.username}>{o.username}</option>)}</select>
      <Can><button className="btn" onClick={() => bulk.mutate({ action: 'assign' })}><UserPlus size={14} />Assign to me</button><button className="btn" onClick={() => bulk.mutate({ action: 'reprocess' })}><RefreshCw size={14} />Reprocess</button></Can><button className="btn btn-ghost" onClick={() => setSel(new Set())}>Clear selection</button></div>}
    <Load q={q} rows={10}>{(d: any) => <>{d.items.length ? <div className="overflow-x-auto"><table className="tbl"><thead><tr><th className="w-8"><input type="checkbox" aria-label="Select all on this page" checked={d.items.every((c: any) => sel.has(c.id))} onChange={e => setSel(new Set(e.target.checked ? d.items.map((c: any) => c.id) : []))} /></th>
      {[['id', 'Claim', 'id', null, false] as any, ...cols].map(([k, l, s, , r]: any) => <th key={k} className={r ? '!text-right' : ''} aria-sort={s && sort.replace('-', '') === s ? (sort[0] === '-' ? 'descending' : 'ascending') : undefined}>{s ? <button className="inline-flex items-center gap-1 hover:text-ink" onClick={() => set({ sort: sort === s ? '-' + s : s })}>{l}{sort.replace('-', '') === s && (sort[0] === '-' ? <ArrowDown size={12} /> : <ArrowUp size={12} />)}</button> : l}</th>)}</tr></thead>
      <tbody>{d.items.map((c: any) => <tr key={c.id} className="link" onClick={() => nav(`/claims/${c.id}`)}><td onClick={e => e.stopPropagation()}><input type="checkbox" aria-label={`Select ${c.id}`} checked={sel.has(c.id)} onChange={() => { const n = new Set(sel); n.has(c.id) ? n.delete(c.id) : n.add(c.id); setSel(n) }} /></td>
        <td><Link className="font-medium" to={`/claims/${c.id}`}>{c.id}</Link></td>{cols.map(([k, , , f, r]) => <td key={k} className={r ? 'num text-right' : ''}>{f(c)}</td>)}</tr>)}</tbody></table></div> : <Empty title="No claims match">{active ? 'Remove a filter to see more.' : 'Claims appear here after they are uploaded or imported.'}</Empty>}
      <Pager page={page} size={20} total={d.total} onPage={n => set({ page: String(n) })} /></>}</Load>
    <Dialog open={cfg} onClose={() => setCfg(false)} title="Columns"><div className="grid grid-cols-2 gap-2">{COLS.map(([k, l]) => <label key={k} className="flex items-center gap-2"><input type="checkbox" checked={!hidden.includes(k)} onChange={() => { const n = hidden.includes(k) ? hidden.filter(h => h !== k) : [...hidden, k]; setHidden(n); localStorage.setItem('hiddenCols', JSON.stringify(n)) }} />{l}</label>)}</div></Dialog></div>
}
export function Claims() {
  const [sp, setSp] = useSearchParams(), open = sp.get('new') === '1'
  const toggle = (v: boolean) => { const n = new URLSearchParams(sp); v ? n.set('new', '1') : n.delete('new'); setSp(n, { replace: true }) }
  return <Page title="Claims queue" actions={<Can><button className="btn btn-primary" onClick={() => toggle(true)}><Plus size={15} />New claim</button></Can>}><Table /><NewClaim open={open} close={() => toggle(false)} /></Page>
}
export function Review() {
  const [tab, setTab] = useState('all'), d = useQuery({ queryKey: ['dashboard'], queryFn: () => api('/dashboard') })
  return <Page title="Officer review" sub="Processed claims that still need a decision. The system recommends; an officer decides."><div className="card"><Tabs value={tab} onChange={setTab} tabs={[['all', <>All{d.data && <Tag>{d.data.counts.pending}</Tag>}</>], ['me', 'Assigned to me'], ['none', 'Unassigned'], ['any', 'With fraud alerts']]} /></div>
    <Table key={tab} fixed={{ view: 'review', ...(tab === 'me' || tab === 'none' ? { assigned: tab } : {}), ...(tab === 'any' ? { flag: 'any' } : {}) }} /></Page>
}
function NewClaim({ open, close }: { open: boolean; close: () => void }) {
  const nav = useNavigate(), [files, setFiles] = useState<File[]>([])
  const m = useMutation({ mutationFn: (f: FormData) => api('/claims', { form: f }), onSuccess: r => nav(`/claims/${r.id}`) })
  return <Dialog open={open} onClose={close} title="New claim"><form className="space-y-3" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); f.delete('files'); files.forEach(x => f.append('files', x)); m.mutate(f) }}>
    <div className="grid gap-3 sm:grid-cols-2"><label className="space-y-1"><span className="text-ink-2">Claim ID</span><input name="claim_id" className="input w-full" pattern="[A-Za-z0-9][A-Za-z0-9._\-]*" required /></label><label className="space-y-1"><span className="text-ink-2">Policy number</span><input name="policy_number" className="input w-full" placeholder="STH2400000" required /></label></div>
    <label className="block space-y-1"><span className="text-ink-2">Documents (PDF, JPG or PNG, up to 20 MB each)</span><input name="files" type="file" multiple required accept=".pdf,.jpg,.jpeg,.png" className="block w-full rounded-lg border border-dashed border-line-strong p-4 text-[13px]" onChange={e => setFiles([...(e.target.files ?? [])])} /></label>
    {files.length > 0 && <p className="text-ink-2">{files.length} file(s), {(files.reduce((s, f) => s + f.size, 0) / 1e6).toFixed(1)} MB</p>}{m.error && <p className="text-bad" role="alert">{m.error.message}</p>}<button className="btn btn-primary" disabled={m.isPending}>{m.isPending ? 'Uploading' : 'Upload and process'}</button></form></Dialog>
}
