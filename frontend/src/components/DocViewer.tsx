import { ChevronLeft, ChevronRight, Copy, Download, RotateCw, ScanText, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Can } from './Can'
import { api } from '../lib/api'
import { label, pct } from '../lib/format'

export interface Target { documentId: number; page: number; box?: number[] | null; note?: string; nonce?: number }

export default function DocViewer({ docs, target, onSelect }: { docs: any[]; target: Target | null; onSelect: (t: Target) => void }) {
  const doc = docs.find(d => d.id === target?.documentId) ?? docs[0]
  const page = target?.documentId === doc?.id ? target!.page : 1
  const pageType = doc?.pages?.find((p: any) => p.page === page)?.doc_type
  const [zoom, setZoom] = useState(1), [rot, setRot] = useState(0), [text, setText] = useState(false), [failed, setFailed] = useState(false)
  const mark = useRef<HTMLDivElement>(null), scroller = useRef<HTMLDivElement>(null)
  const ocr = useQuery({ queryKey: ['doctext', doc?.id], queryFn: () => api(`/documents/${doc.id}/text`), enabled: text && !!doc })
  useEffect(() => { setRot(0); setFailed(false) }, [doc?.id])
  const reveal = () => {
    const m = mark.current, s = scroller.current
    if (m && s) { const a = m.getBoundingClientRect(), b = s.getBoundingClientRect(); s.scrollTo({ top: s.scrollTop + a.top - b.top - b.height / 3, left: s.scrollLeft + a.left - b.left - 40, behavior: 'smooth' }) }
  }
  useEffect(reveal, [target?.nonce, target?.documentId, page, zoom])
  if (!doc) return <p className="p-6 text-ink-2">No documents are attached to this claim.</p>
  const box = target?.documentId === doc.id && rot === 0 ? target?.box : null
  const go = (p: number) => onSelect({ documentId: doc.id, page: p })
  const ToolBtn = ({ name, onClick, children, disabled, on }: any) => <button className={`btn btn-ghost btn-sm !px-1.5 ${on ? 'text-blue-ink' : ''}`} aria-label={name} title={name} aria-pressed={on} onClick={onClick} disabled={disabled}>{children}</button>
  return <div className="flex h-full min-h-0 flex-col">
    <div className="flex gap-2 overflow-x-auto border-b border-line p-2.5" role="listbox" aria-label="Documents">{docs.map(d =>
      <button key={d.id} role="option" aria-selected={d.id === doc.id} onClick={() => onSelect({ documentId: d.id, page: 1 })}
        className={`w-[92px] shrink-0 rounded-md border p-1 text-left ${d.id === doc.id ? 'border-blue bg-hover' : 'border-line hover:border-line-strong'}`}>
        <img src={`/api/documents/${d.id}/pages/1.jpg?w=240`} alt="" loading="lazy" className={`h-16 w-full rounded-[3px] bg-white object-cover object-top ${d.duplicate_of ? 'opacity-45' : ''}`} />
        <span className="mt-1 block truncate text-xs font-medium">{label(d.doc_type)}</span>
        <span className="flex items-center gap-1 truncate text-[11px] text-ink-3">{d.duplicate_of ? <><Copy size={10} />Repeat scan</> : d.filename}</span></button>)}</div>
    <div className="flex h-10 items-center gap-0.5 border-b border-line px-2">
      <ToolBtn name="Previous page" onClick={() => go(page - 1)} disabled={page <= 1}><ChevronLeft size={15} /></ToolBtn><span className="num px-1 text-[13px] text-ink-2">{page} / {doc.page_count}</span>{doc.page_count > 1 && pageType && <span className="truncate text-[13px] font-medium">{label(pageType)}</span>}
      <ToolBtn name="Next page" onClick={() => go(page + 1)} disabled={page >= doc.page_count}><ChevronRight size={15} /></ToolBtn><span className="mx-1 h-4 w-px bg-line" />
      <ToolBtn name="Zoom out" onClick={() => setZoom(z => Math.max(.5, z - .25))}><ZoomOut size={15} /></ToolBtn><button className="num w-11 text-[13px] text-ink-2" title="Reset zoom" onClick={() => setZoom(1)}>{zoom * 100}%</button>
      <ToolBtn name="Zoom in" onClick={() => setZoom(z => Math.min(4, z + .25))}><ZoomIn size={15} /></ToolBtn><ToolBtn name="Rotate" onClick={() => setRot(r => (r + 90) % 360)}><RotateCw size={15} /></ToolBtn>
      <ToolBtn name="Show recognised text" on={text} onClick={() => setText(!text)}><ScanText size={15} /></ToolBtn>
      <Can><a className="btn btn-ghost btn-sm ml-auto !px-1.5" href={`/api/documents/${doc.id}/original`} aria-label="Download original" title="Download original"><Download size={15} /></a></Can></div>
    <div ref={scroller} className="min-h-[320px] flex-1 overflow-auto bg-bg p-3">
      {failed ? <p className="p-6 text-bad">This page could not be displayed.</p> :
        <div className="relative mx-auto origin-center transition-transform" style={{ width: `${zoom * 100}%`, transform: `rotate(${rot}deg)` }}>
          <img src={`/api/documents/${doc.id}/pages/${page}.jpg?w=1300`} alt={`${label(doc.doc_type)}, ${doc.filename}, page ${page}`} className="w-full rounded-sm" onError={() => setFailed(true)} onLoad={reveal} />
          {text && ocr.data?.pages.find((p: any) => p.page === page)?.lines.map((l: any, i: number) => <div key={i} title={`${l.text} (${pct(l.conf)})`} className="absolute border border-blue/60 hover:bg-blue/25"
            style={{ left: `${l.box[0] * 100}%`, top: `${l.box[1] * 100}%`, width: `${(l.box[2] - l.box[0]) * 100}%`, height: `${(l.box[3] - l.box[1]) * 100}%` }} />)}
          {box && <div key={target!.nonce} ref={mark} className="locate pointer-events-none absolute rounded-[3px] border-2 border-cyan" style={{ background: 'var(--mark)', left: `calc(${box[0] * 100}% - 5px)`, top: `calc(${box[1] * 100}% - 4px)`, width: `calc(${(box[2] - box[0]) * 100}% + 10px)`, height: `calc(${(box[3] - box[1]) * 100}% + 8px)` }} />}</div>}
    </div>
    <p className="truncate border-t border-line px-3 py-2 text-xs text-ink-2">{target?.note && target.documentId === doc.id ? <><b className="font-medium text-cyan">{target.note}</b> on page {page} of {doc.filename}</> : <>{doc.filename}, classified as {label(doc.doc_type).toLowerCase().replace(' id ', ' ID ')}</>}</p></div>
}
