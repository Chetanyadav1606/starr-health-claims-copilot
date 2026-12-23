import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import DocViewer, { type Target } from '../components/DocViewer'
import { Dialog, Empty, Load, Page, Pager, Select, Tag } from '../components/ui'
import { api, qs } from '../lib/api'
import { label, pct } from '../lib/format'
export default function Documents() {
  const [q, setQ] = useState(''), [type, setType] = useState(''), [page, setPage] = useState(1), [open, setOpen] = useState<any>(null), [t, setT] = useState<Target | null>(null)
  const r = useQuery({ queryKey: ['documents', q, type, page], queryFn: () => api('/documents' + qs({ q, doc_type: type, page })), placeholderData: keepPreviousData })
  return <Page title="Document intelligence" sub="Every page received, how it was classified and how well it was read."><div className="card"><div className="flex flex-wrap gap-2 border-b border-line p-3"><input className="input w-64" placeholder="Claim, patient or file name" aria-label="Search documents" value={q} onChange={e => { setQ(e.target.value); setPage(1) }} />
    <Select label="Document type" value={type} onChange={v => { setType(v); setPage(1) }} options={[['', 'All types'], ...Object.entries(r.data?.types ?? {}).filter(([k]) => k !== 'pending').map(([k, n]) => [k, `${label(k)} (${n})`] as [string, string])]} /></div>
    <Load q={r}>{(d: any) => <>{d.items.length ? <div className="grid grid-cols-2 gap-3 p-3 md:grid-cols-4 xl:grid-cols-6">{d.items.map((x: any) => <article key={x.id} className="overflow-hidden rounded-lg border border-line bg-raised"><button className="block w-full" onClick={() => { setOpen(x); setT({ documentId: x.id, page: 1 }) }} aria-label={`Open ${x.filename}`}><img src={`/api/documents/${x.id}/pages/1.jpg?w=240`} alt="" loading="lazy" className="h-36 w-full bg-white object-cover object-top" /></button>
      <div className="space-y-1 p-2.5"><p className="flex justify-between gap-2 font-medium"><span className="truncate">{label(x.doc_type)}</span><Link className="text-blue-ink hover:underline" to={`/claims/${x.claim_id}`}>{x.claim_id}</Link></p><p className="num flex justify-between text-xs text-ink-2"><span className="truncate">{x.filename}</span><span title="Mean text confidence">{pct(x.ocr_confidence)}</span></p>{x.duplicate_of && <Tag tone="warn">Repeat scan, not counted</Tag>}</div></article>)}</div> : <Empty title="No documents match" />}<Pager page={page} size={24} total={d.total} onPage={setPage} /></>}</Load></div>
    <Dialog wide open={!!open} onClose={() => setOpen(null)} title={open ? `${open.claim_id}: ${open.filename}` : ''}>{open && <div className="h-[66vh]"><DocViewer docs={[open]} target={t} onSelect={setT} /></div>}</Dialog></Page>
}
