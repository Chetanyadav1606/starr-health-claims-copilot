import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, Calculator, Crosshair, FileText, FileWarning, Network, Pencil, RefreshCw, ScanText, ShieldAlert, ShieldCheck, UserCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import DocViewer, { type Target } from '../components/DocViewer'
import { Count } from '../components/brand'
import { Rail, type Stop } from '../components/Rail'
import { Dialog, Fact, Load, Page, Status, Tabs, Tag, useToast } from '../components/ui'
import { Waterfall } from '../components/viz'
import { Can, useViewer } from '../components/Can'
import { api } from '../lib/api'
import { inr, label, pct, when, words } from '../lib/format'

const GROUPS: [string, [string, string][]][] = [
  ['Patient', [['patient_name', 'Name'], ['age', 'Age'], ['gender', 'Gender'], ['patient_id', 'IP number']]],
  ['Hospital stay', [['hospital', 'Hospital'], ['admission_date', 'Admitted'], ['discharge_date', 'Discharged'], ['diagnosis', 'Diagnosis'], ['icd_code', 'ICD code'], ['procedure', 'Procedure'], ['day_care', 'Day care'], ['treating_doctor', 'Doctor'], ['room', 'Room']]],
  ['Bill', [['bill_no', 'Bill number'], ['bill_date', 'Bill date'], ['total_billed', 'Total billed']]],
]
const EDITABLE = ['patient_name', 'admission_date', 'discharge_date', 'diagnosis', 'hospital', 'procedure']
const show = (k: string, v: any) => k === 'total_billed' ? inr(v) : k === 'room' ? `${v.label}, ${inr(v.rate)}/day${v.days ? ` × ${v.days}` : ''}` : k === 'treating_doctor' ? String(v).replace(/^Dr\.(?=\S)/, 'Dr. ') : String(v)

export default function Workspace() {
  const { id = '' } = useParams(), qc = useQueryClient(), toast = useToast()
  const q = useQuery({ queryKey: ['claim', id], queryFn: () => api(`/claims/${id}`), refetchInterval: s => ['queued', 'processing'].includes(s.state.data?.status) || s.state.data?.decisions?.some((d: any) => ['pending', 'sending'].includes(d.soap_state)) ? 1500 : false })
  const redo = useMutation({ mutationFn: () => api('/claims/bulk', { body: { ids: [id], action: 'reprocess' } }), onSuccess: r => { r.done.length ? toast('Queued for processing') : toast('A decided claim cannot be reprocessed', true); qc.invalidateQueries({ queryKey: ['claim', id] }) }, onError: e => toast(e.message, true) })
  return <Load q={q} rows={14}>{(c: any) => c.status !== 'ready' ? <NotReady c={c} retry={() => redo.mutate()} /> : <Ready key={c.id} c={c} redo={() => redo.mutate()} />}</Load>
}

/** This claim's own position on the rail, from its record. */
function claimStops(c: any, open?: (pane: string, tab?: string) => void): Stop[] {
  if (c.status !== 'ready') {
    const order = ['ocr', 'policy_lookup', 'extraction', 'fraud', 'adjudication'], at = c.stage === 'download' || c.stage === 'queued' ? -1 : order.indexOf(c.stage), failed = c.status === 'failed'
    return ([['Reading pages', ScanText], ['Core lookup', Network], ['Extraction', FileText], ['Fraud checks', ShieldCheck], ['Rules', Calculator]] as [string, any][]).map(([name, icon], i) => ({ name, icon, state: i < at ? 'done' : i === Math.max(at, 0) ? (failed ? 'bad' : 'active') : 'idle' }))
  }
  const x = c.extraction, d = c.decisions[0], decided = ['approved', 'partial', 'rejected'].includes(c.officer_status)
  const n = c.documents.length, sent = d?.soap_state
  return [
    { name: 'Documents', icon: FileText, state: 'done', value: `${n} file${n === 1 ? '' : 's'}`, onClick: () => open?.('docs') },
    { name: 'Extraction', icon: ScanText, state: x.missing.length ? 'warn' : 'done', value: x.missing.length ? `${x.missing.length} missing` : 'Complete', onClick: () => open?.('data') },
    { name: 'Rules', icon: Calculator, state: 'done', value: inr(c.adjudication.payable_amount), onClick: () => open?.('decide', 'decision') },
    { name: 'Fraud check', icon: c.fraud.length ? ShieldAlert : ShieldCheck, state: c.fraud.length ? 'bad' : 'done', value: c.fraud.length ? `${c.fraud.length} alert${c.fraud.length === 1 ? '' : 's'}` : 'No alerts', onClick: () => open?.('decide', 'fraud') },
    { name: 'Officer', icon: UserCheck, state: decided ? 'done' : c.officer_status === 'query' ? 'warn' : 'active', value: decided || c.officer_status === 'query' ? label(c.officer_status) : 'Awaiting decision', onClick: () => open?.('decide', 'decision') },
    { name: 'Core system', icon: Network, state: sent === 'confirmed' ? 'done' : sent === 'failed' ? 'bad' : sent ? 'active' : 'idle', value: sent ? { confirmed: 'Confirmed', failed: 'Failed', sending: 'Sending', pending: 'Waiting to send' }[sent as string] ?? words(sent) : 'Not sent', onClick: () => open?.('decide', 'history') },
  ]
}

function NotReady({ c, retry }: any) {
  return <Page title={c.id} sub={`Policy ${c.policy_number}`}><div className="card"><Rail stops={claimStops(c)} /></div><div className="card max-w-xl space-y-3 p-5">
    <Status value={c.status} text={c.status === 'failed' ? 'Processing failed' : label(c.stage)} />
    {c.status === 'failed' ? <><p className="text-ink-2">{c.error}</p><Can><button className="btn btn-primary" onClick={retry}><RefreshCw size={14} />Process again</button></Can></> :
      <><div className="h-2 overflow-hidden rounded bg-raised" role="progressbar" aria-valuenow={c.progress} aria-valuemin={0} aria-valuemax={100}><div className="h-full bg-blue transition-[width] duration-500" style={{ width: `${c.progress}%` }} /></div><p className="text-ink-2">{c.documents.length} documents. This page updates by itself.{c.error && ` Last attempt: ${c.error}`}</p></>}</div></Page>
}

function Ready({ c, redo }: any) {
  const [target, setTarget] = useState<Target | null>(null), [tab, setTab] = useState('decision'), [pane, setPane] = useState('data'), nav = useNavigate(), viewer = useViewer()
  const locate = (s: any, note: string) => { if (s?.document_id && s.page) { setTarget({ documentId: s.document_id, page: s.page, box: s.box, note, nonce: Date.now() }); setPane('docs') } }
  const fields = c.extraction.fields, eva = c.source === 'eval'
  const col = (p: string) => `${pane === p ? 'flex' : 'hidden'} xl:flex card min-h-0 min-w-0 flex-col overflow-hidden`
  return <div className="flex h-full min-h-0 flex-col">
    <header className="flex flex-wrap items-center gap-x-5 gap-y-1.5 border-b border-line px-4 py-2.5">
      <h1>{c.id}</h1><span>{c.patient_name}</span><span className="text-ink-2">{c.hospital}</span><span className="text-ink-2">{c.policy_number}, {label(c.plan)}</span>
      <Tag tone={c.claim_type === 'daycare' ? 'info' : 'neutral'}>{c.adjudication.claim_type_label}</Tag><Status value={c.officer_status} text={c.officer_status === 'pending' ? 'Awaiting decision' : `Officer: ${label(c.officer_status)}`} />{eva && <Tag>Evaluation copy</Tag>}
      <span className="ml-auto flex gap-2"><Link className="btn btn-sm" to={`/adjudication/${c.id}`}>Full calculation</Link><Can><button className="btn btn-sm" onClick={redo}><RefreshCw size={13} />Reprocess</button></Can></span></header>
    {c.referenced_by.length > 0 && <p className="flex items-center gap-2 border-b border-line bg-raised px-4 py-2 text-warn"><ShieldAlert size={15} />A later claim uses this same bill: {c.referenced_by.map((r: string) => <Link key={r} className="underline" to={`/claims/${r}`}>{r}</Link>)}</p>}
    <nav className="border-b border-line px-3 py-1" aria-label="Claim progress"><Rail compact stops={claimStops(c, (p, t) => { setPane(p); if (t) setTab(t) })} /></nav>
    <div className="xl:hidden"><Tabs value={pane} onChange={setPane} tabs={[['docs', 'Documents'], ['data', 'Claim data'], ['decide', 'Decision']]} /></div>
    <div className="grid min-h-0 flex-1 gap-3 p-3 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)_minmax(0,1.05fr)]">
      <section className={col('docs')} aria-label="Documents"><DocViewer docs={c.documents} target={target} onSelect={setTarget} /></section>
      <section data-tour="data" className={col('data')} aria-label="Extracted claim data"><Extracted c={c} fields={fields} locate={locate} locked={viewer || eva || !['pending', 'query'].includes(c.officer_status)} /></section>
      <section data-tour="decide" className={col('decide')} aria-label="Decision">
        <Tabs value={tab} onChange={setTab} tabs={[['decision', 'Decision'], ['policy', 'Policy'], ['fraud', <>Fraud{c.fraud.length > 0 && <Tag tone="bad">{c.fraud.length}</Tag>}</>], ['ask', 'Assistant'], ['history', 'History']]} />
        <div className="min-h-0 flex-1 overflow-y-auto">{tab === 'decision' ? <Recommendation c={c} openPolicy={() => setTab('policy')} openFraud={() => setTab('fraud')} /> : tab === 'policy' ? <Policy c={c} /> : tab === 'fraud' ? <Fraud c={c} locate={locate} /> :
          tab === 'ask' ? <Assistant c={c} locate={locate} onClause={(p, cl) => nav(`/policies?plan=${p}&clause=${cl}`)} /> : <History c={c} />}</div>
        {!eva && <Can otherwise={<p className="border-t border-line bg-raised px-4 py-3 text-[13px] text-ink-2">You are using the demo account, which can only look. Officers approve, pay in part, reject or raise a query here.</p>}><Actions c={c} /></Can>}</section></div></div>
}

function Extracted({ c, fields, locate, locked }: any) {
  const [edit, setEdit] = useState<string | null>(null), x = c.extraction
  return <div className="min-h-0 flex-1 overflow-y-auto"><p className="border-b border-line px-4 py-2 text-xs text-ink-2">Select a value to see where it was read.</p>
    {x.missing.length > 0 && <p className="flex gap-2 border-b border-line px-4 py-2.5 text-warn"><FileWarning size={16} className="mt-0.5 shrink-0" />Not found in the documents: {x.missing.map(words).join(', ')}</p>}
    {GROUPS.map(([g, keys]) => <div key={g} className="border-b border-line px-2 py-2"><h2 className="px-2 pb-1">{g}</h2>{keys.map(([k, name]) => {
      const f = fields[k]
      if (!f) return x.missing.includes(k) ? <div key={k} className="flex justify-between px-2 py-1.5"><span className="text-ink-2">{name}</span><span className="text-warn">Missing {!locked && EDITABLE.includes(k) && <button className="ml-1 underline" onClick={() => setEdit(k)}>Enter</button>}</span></div> : null
      return <div key={k} className="group flex items-start rounded-md hover:bg-hover"><button className="grid min-w-0 flex-1 grid-cols-[96px_minmax(0,1fr)_auto] items-start gap-2 px-2 py-1.5 text-left" onClick={() => locate(f, name)} disabled={!f.document_id}>
        <span className="text-ink-2">{name}</span><span className="num min-w-0 break-words font-medium">{show(k, f.value)}
          {f.normalised && <span className="block text-xs font-normal text-ink-3">{f.normalised}{f.raw && k !== 'total_billed' ? `. Read as “${f.raw}”` : ''}</span>}
          {f.origin === 'officer' && <span className="block text-xs font-normal text-violet">Entered by {f.entered_by}. Read as “{String(f.extracted_value ?? 'nothing')}”</span>}
          {f.conflicts?.map((r: any, i: number) => <span key={i} className="block text-xs font-normal text-bad">{label(r.doc_type)} says {show(k, r.value)}</span>)}</span>
        <Confidence f={f} /></button>
        {!locked && EDITABLE.includes(k) && <button className="p-2 text-ink-3 opacity-0 focus:opacity-100 group-hover:opacity-100" aria-label={`Correct ${name}`} title={`Correct ${name}`} onClick={() => setEdit(k)}><Pencil size={13} /></button>}{!locked && !EDITABLE.includes(k) && <span className="w-[29px] shrink-0" />}</div>
    })}</div>)}
    <div className="px-2 py-2"><h2 className="px-2 pb-1">Line items</h2>{x.line_items.map((it: any, i: number) => { const l = c.adjudication.lines[i]; return <button key={i} onClick={() => locate(it, words(it.name))} className="grid w-full grid-cols-[minmax(0,1fr)_84px_84px] gap-2 rounded-md px-2 py-1.5 text-left hover:bg-hover">
      <span className="min-w-0 truncate">{words(it.name)}{it.category === 'unknown' && <span className="ml-1.5 text-xs text-warn">Not recognised</span>}</span><span className="num text-right text-ink-2">{inr(it.amount)}</span><span className={`num text-right font-medium ${l?.deduction ? 'text-warn' : ''}`}>{inr(l?.allowed)}</span></button> })}
      <div className="grid grid-cols-[minmax(0,1fr)_84px_84px] gap-2 border-t border-line px-2 py-2 font-medium"><span>Total <span className="font-normal text-ink-3">billed / allowed</span></span><span className="num text-right">{inr(c.adjudication.summary.line_item_total)}</span><span className="num text-right">{inr(c.adjudication.lines.reduce((s: number, l: any) => s + l.allowed, 0))}</span></div></div>
    {x.medicines.length > 0 && <div className="border-t border-line px-2 py-2"><h2 className="px-2 pb-1">Prescription <span className="text-xs font-normal text-ink-3">handwriting, read as is, not used in the decision</span></h2>{x.medicines.map((m: any, i: number) => <button key={i} onClick={() => locate(m, 'Medicine')} className="flex w-full justify-between gap-2 rounded-md px-2 py-1 text-left hover:bg-hover"><span className="truncate">{m.value}</span><span className="num text-xs text-ink-3">{pct(m.confidence)}</span></button>)}</div>}
    <Correct c={c} field={edit} close={() => setEdit(null)} /></div>
}
const Confidence = ({ f }: any) => <span className="flex items-center gap-1.5 pt-0.5 text-xs" title={f.corroborated_by ? `Confirmed by ${f.corroborated_by} other document(s)` : 'Read from one document'}>
  <span className="num text-ink-3">{f.origin === 'officer' ? 'Officer' : pct(f.confidence)}</span><i aria-label={words(f.status)} className={`size-2 rounded-full ${f.status === 'conflict' ? 'bg-bad' : f.status === 'low_confidence' ? 'bg-warn' : f.status === 'single_source' ? 'border border-ink-3' : 'bg-ok'}`} /></span>

function Correct({ c, field, close }: any) {
  const qc = useQueryClient(), toast = useToast(), [value, setValue] = useState(''), [reason, setReason] = useState('')
  useEffect(() => { setValue(field ? String(c.extraction.fields[field]?.value ?? '') : ''); setReason('') }, [field])
  const m = useMutation({ mutationFn: () => api(`/claims/${c.id}/correct`, { body: { field, value, reason } }), onSuccess: () => { toast('Saved. The claim was calculated again.'); qc.invalidateQueries({ queryKey: ['claim', c.id] }); close() } })
  return <Dialog open={!!field} onClose={close} title={`Correct ${words(field).toLowerCase()}`}><form className="space-y-3" onSubmit={e => { e.preventDefault(); m.mutate() }}>
    <label className="block space-y-1"><span className="text-ink-2">Value</span><input className="input w-full" type={field?.endsWith('_date') ? 'date' : 'text'} value={value} onChange={e => setValue(e.target.value)} required /></label>
    <label className="block space-y-1"><span className="text-ink-2">Why is the reading wrong?</span><input className="input w-full" value={reason} onChange={e => setReason(e.target.value)} minLength={5} required /></label>
    <p className="text-ink-2">The original reading stays on record and the claim is recalculated.</p>{m.error && <p className="text-bad" role="alert">{m.error.message}</p>}<button className="btn btn-primary" disabled={m.isPending}>Save correction</button></form></Dialog>
}

function Recommendation({ c, openPolicy, openFraud }: any) {
  const a = c.adjudication
  return <div className="space-y-4 p-4"><div className="flex items-start justify-between gap-3"><div><p className="text-ink-2">Recommendation</p><div className="mt-0.5 [&>span]:text-lg"><Status value={a.decision} /></div></div>
    <div className="text-right"><p className="text-ink-2">Payable by policy rules</p><p className="num text-3xl font-bold tracking-tight"><Count value={a.payable_amount} format={inr} /></p></div></div>
    <ul className="space-y-1 text-ink-2">{(a.reasons.length ? a.reasons : ['The bill is payable in full']).map((r: string) => <li key={r} className="flex gap-2"><span className="mt-2 size-1 shrink-0 rounded-full bg-ink-3" />{r}</li>)}</ul>
    {c.fraud.length > 0 && <button onClick={openFraud} className="flex w-full items-start gap-2 rounded-lg border border-bad/50 px-3 py-2.5 text-left hover:bg-hover"><ShieldAlert size={16} className="mt-0.5 shrink-0 text-bad" /><span>{c.fraud[0].explanation}</span></button>}
    {a.network?.used && <Hospital c={c} />}
    {a.review.length > 0 && <div className="rounded-lg border border-warn/50 px-3 py-2.5"><p className="font-medium text-warn">Check before deciding</p><ul className="mt-1 list-disc space-y-1 pl-4 text-ink-2">{a.review.map((r: string) => <li key={r}>{r}</li>)}</ul></div>}
    <div className="border-t border-line pt-3"><h2 className="mb-1">From billed to payable</h2><Waterfall billed={a.summary.line_item_total} steps={a.steps} payable={a.payable_amount} onClause={openPolicy} /></div>
    <dl className="border-t border-line pt-2 text-[13px]"><Fact k="Sum insured">{inr(c.policy.sum_insured)}</Fact><Fact k="Policy started">{c.policy.first_policy_start_date}</Fact><Fact k="Age at admission">{a.age_at_admission ?? '–'}</Fact><Fact k="Claim type">{a.claim_type_label}</Fact><Fact k="Rules version">{a.rules_version}</Fact></dl></div>
}

/** Whether the hospital is in Starr's network decides the 15% co-pay for admissions from 1 January 2027. */
function Hospital({ c }: any) {
  const qc = useQueryClient(), toast = useToast(), known = c.adjudication.network.in_network, [edit, setEdit] = useState(false)
  const m = useMutation({ mutationFn: (in_network: boolean) => api(`/claims/${c.id}/network`, { body: { in_network } }), onSuccess: r => { const more = r.recalculated.filter((x: string) => x !== c.id).length; toast(`Saved for this hospital.${more ? ` ${more} other open claim${more === 1 ? ' was' : 's were'} calculated again.` : ''}`); setEdit(false); qc.invalidateQueries() }, onError: e => toast(e.message, true) })
  const open = c.source !== 'eval' && ['pending', 'query'].includes(c.officer_status), ask = known === null || edit
  return <div className={`rounded-lg border px-3 py-2.5 ${known === null ? 'border-warn/50' : 'border-line'}`}><div className="flex flex-wrap items-center justify-between gap-2">
    <p><span className="text-ink-2">Starr network: </span><b className="font-medium">{known === null ? 'Not known for this hospital' : known ? 'In the network' : 'Outside the network, 15% co-pay'}</b></p>
    {open && <Can>{ask ? <span className="flex gap-2"><button className="btn btn-sm" disabled={m.isPending} onClick={() => m.mutate(true)}>In network</button><button className="btn btn-sm" disabled={m.isPending} onClick={() => m.mutate(false)}>Outside</button>{edit && <button className="btn btn-sm btn-ghost" onClick={() => setEdit(false)}>Cancel</button>}</span> : <button className="btn btn-sm" onClick={() => setEdit(true)}>Change</button>}</Can>}</div>
    <p className="mt-1 text-xs text-ink-3">{c.source === 'eval' ? 'Sent with the evaluation request.' : ask ? 'Your answer is kept for this hospital and used for its other open and later claims.' : 'Taken from the hospital list.'}</p></div>
}

function Policy({ c }: any) {
  return <div className="divide-y divide-line">{[...c.interpretations].sort((a: any, b: any) => +b.applies - +a.applies).map((i: any, n: number) => <article key={n} className={`space-y-2 px-4 py-3 ${i.applies || i.needs_review ? '' : 'opacity-70'}`}>
    <div className="flex items-center justify-between gap-2"><h2>Clause {i.clause} <span className="font-normal text-ink-2">{i.section}</span></h2>{i.needs_review ? <Tag tone="warn">Needs review</Tag> : <Tag tone={i.applies ? 'info' : 'neutral'}>{i.applies ? 'Applies' : 'No effect'}</Tag>}</div>
    <p>{i.interpretation}</p><blockquote className="rounded-md bg-raised px-3 py-2 text-[13px] text-ink-2">“{i.text}”</blockquote>
    {i.model && <div className={`rounded-md border px-3 py-2 text-[13px] ${i.model.agrees === false ? 'border-warn/50' : 'border-line'}`}><p className="font-medium text-violet">{i.model.agrees === false ? 'Second reader disagrees with the rules' : i.model.agrees ? 'Second reader agrees with the rules' : 'Second reader is unsure'}</p>
      <p className="mt-0.5">{i.model.question} <b className="font-medium">{words(i.model.answer)}</b></p>
      <p className="mt-0.5 text-ink-2">It quotes “{i.model.quote}”</p>{i.model.agrees === false && i.model.why && <p className="mt-0.5 text-ink-2">Its reason, not checked: {i.model.why}</p>}<p className="mt-1 text-xs text-ink-3">Language model {i.model.name}. It cannot change the amount.</p></div>}
    <p className="flex flex-wrap justify-between gap-2 text-xs text-ink-3"><Link className="text-blue-ink hover:underline" to={`/policies?plan=${i.plan}&clause=${i.clause}`}>{i.document}, page {i.page}</Link><span>Input confidence {pct(i.confidence)}, by {i.source}</span></p></article>)}</div>
}

function Fraud({ c, locate }: any) {
  if (!c.fraud.length) return <div className="p-4 text-ink-2"><p className="font-medium text-ink">No alerts</p><p className="mt-1">Checked for duplicate bills in earlier claims, impossible dates, a total that differs from its line items, and patient name or age that differs from the policy.</p></div>
  return <div className="divide-y divide-line">{c.fraud.map((f: any) => <FlagCard key={f.id} f={f} locate={locate} claimId={c.id} />)}</div>
}
export function FlagCard({ f, locate, claimId }: any) {
  const qc = useQueryClient(), toast = useToast(), [note, setNote] = useState('')
  const m = useMutation({ mutationFn: (verification: string) => api(`/fraud/${f.id}/verify`, { body: { verification, note } }), onSuccess: () => { toast('Review recorded'); setNote(''); qc.invalidateQueries({ queryKey: ['claim', claimId] }); qc.invalidateQueries({ queryKey: ['fraud'] }) }, onError: e => toast(e.message, true) })
  return <article className="space-y-3 p-4"><div className="flex flex-wrap items-center gap-2"><Status value={f.severity} text={label(f.flag)} /><Tag>{label(f.category)}</Tag><Tag tone={f.verification === 'open' ? 'warn' : 'neutral'}>{words(f.verification)}</Tag></div><p>{f.explanation}</p>
    {f.related_claims.length > 0 && <p className="text-ink-2">Compare with {f.related_claims.map((r: string) => <Link key={r} to={`/claims/${r}`} className="mr-2 text-blue-ink underline">{r}</Link>)}</p>}
    <div className="rounded-md border border-line">{f.evidence.slice(0, 8).map((e: any, i: number) => <button key={i} disabled={!locate} onClick={() => locate?.(e, e.label)} className="flex w-full items-center justify-between gap-3 border-b border-line px-3 py-1.5 text-left text-[13px] last:border-0 enabled:hover:bg-hover disabled:cursor-default disabled:opacity-100">
      <span className="text-ink-2">{words(e.label)}</span><span className="num flex items-center gap-2">{typeof e.value === 'number' && e.value > 200 ? inr(e.value) : String(e.value)}<span className="text-xs text-ink-3">{e.document} p.{e.page}</span>{locate && <Crosshair size={12} className="text-cyan" />}</span></button>)}</div>
    {f.verification === 'open' ? <Can otherwise={<p className="text-ink-2">Not reviewed by an officer yet.</p>}><form className="flex flex-wrap gap-2" onSubmit={e => e.preventDefault()}><input className="input flex-1" aria-label="Investigation note" placeholder="What did you find?" value={note} onChange={e => setNote(e.target.value)} />
      <button className="btn" disabled={note.trim().length < 5 || m.isPending} onClick={() => m.mutate('confirmed')}>Confirm</button><button className="btn" disabled={note.trim().length < 5 || m.isPending} onClick={() => m.mutate('dismissed')}>Dismiss</button></form></Can> :
      <p className="text-ink-2">{words(f.verification)} by {f.verified_by}: {f.note}</p>}</article>
}

function Assistant({ c, locate, onClause }: { c: any; locate: any; onClause: (p: string, c: string) => void }) {
  const [log, setLog] = useState<any[]>([]), [q, setQ] = useState(''), end = useRef<HTMLDivElement>(null)
  const m = useMutation({ mutationFn: (question: string) => api(`/claims/${c.id}/assistant`, { body: { question } }), onSuccess: (r, question) => setLog(l => [...l, { question, ...r }]), onError: (e, question) => setLog(l => [...l, { question, answer: e.message, sources: [], uncertain: [] }]) })
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [log.length])
  const ask = (s: string) => { if (s.trim().length > 1 && !m.isPending) { m.mutate(s.trim()); setQ('') } }
  return <div className="flex min-h-full flex-col"><div className="flex-1 space-y-4 p-4">
    {!log.length && <div className="space-y-2"><p className="text-ink-2">Answers come only from this claim's documents, its calculation and the policy wording. The assistant cannot approve or reject.</p>{['How was the payable amount calculated?', 'Which policy clauses apply?', 'What documents are missing?', 'Why is this claim flagged?'].map(s => <button key={s} className="btn btn-sm mr-2" onClick={() => ask(s)}>{s}</button>)}</div>}
    {log.map((t, i) => <div key={i} className="space-y-2"><p className="ml-8 w-fit justify-self-end rounded-lg bg-hover px-3 py-1.5 font-medium">{t.question}</p><p className="whitespace-pre-line leading-relaxed">{t.answer}</p>
      {t.uncertain.length > 0 && <p className="text-warn">Uncertain: {t.uncertain.join(' ')}</p>}
      <ol className="space-y-0.5 text-xs">{t.sources.map((s: any, n: number) => <li key={n}><span className="num mr-1.5 text-ink-3">[{n + 1}]</span>{s.kind === 'calculation' ? <span className="text-ink-2">{s.label}</span> : <button className="text-blue-ink hover:underline" onClick={() => s.kind === 'document' ? locate(s, s.label.split(':')[0]) : onClause(s.plan, s.clause)}>{s.label}</button>}</li>)}</ol>
      {t.engine && <p className="text-xs text-ink-3">Answered from {t.engine}</p>}</div>)}{m.isPending && <div className="skel h-10" />}<div ref={end} /></div>
    <form className="sticky bottom-0 flex gap-2 border-t border-line bg-panel p-3" onSubmit={e => { e.preventDefault(); ask(q) }}><input className="input flex-1" aria-label="Question" placeholder="Ask about this claim, or compare with CLM004" value={q} onChange={e => setQ(e.target.value)} /><button className="btn btn-primary" aria-label="Ask" disabled={m.isPending}><ArrowUp size={15} /></button></form></div>
}

function History({ c }: any) {
  return <div>{c.decisions.map((d: any) => <div key={d.id} className="border-b border-line px-4 py-3"><p className="flex flex-wrap items-center gap-2"><Status value={d.action} /><b className="num font-semibold">{inr(d.amount)}</b><span className="text-ink-2">by {d.officer}, {when(d.created_at)}</span>{d.is_override && <Tag tone="violet">Override</Tag>}</p>
    <p className="mt-1 text-ink-2">System recommended {label(d.recommended).toLowerCase()} at {inr(d.recommended_amount)}{d.action !== 'query' && d.amount !== d.recommended_amount && `, a difference of ${inr(d.amount - d.recommended_amount)}`}.{d.reason && ` Reason: ${d.reason}`}</p>
    <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px]"><Status value={d.soap_state} text={{ confirmed: `Core confirmed, reference ${d.soap_reference}`, failed: `Core submission failed: ${d.soap_error}`, pending: 'Waiting to send to core', sending: 'Sending to core' }[d.soap_state as string]} />{d.soap_state === 'failed' && <Link className="text-blue-ink underline" to="/core">Open core integration</Link>}</p></div>)}
    <ol>{c.history.map((e: any) => <li key={e.id} className="flex justify-between gap-3 border-b border-line px-4 py-2 text-[13px]"><span>{words(e.action)}<span className="text-ink-3"> by {e.actor}</span>{e.reason && <span className="block text-ink-2">{e.reason}</span>}</span><time className="num shrink-0 text-ink-3">{when(e.at)}</time></li>)}</ol></div>
}

function Actions({ c }: any) {
  const qc = useQueryClient(), toast = useToast(), a = c.adjudication
  const [act, setAct] = useState<string | null>(null), [amount, setAmount] = useState(''), [reason, setReason] = useState('')
  const open = (k: string) => { setAct(k); setAmount(String(['approve', 'partial'].includes(k) ? a.payable_amount : 0)); setReason('') }
  const n = Number(amount), pays = act === 'approve' || act === 'partial', override = act !== a.decision || (pays && Math.abs(n - a.payable_amount) > .5)
  const needReason = override || act === 'reject' || act === 'query', closed = ['approved', 'partial', 'rejected'].includes(c.officer_status)
  const m = useMutation({ mutationFn: () => api(`/claims/${c.id}/decision`, { body: { action: act, amount: pays ? n : 0, reason } }), onSuccess: () => { toast('Decision saved. Sending it to the core system.'); setAct(null); qc.invalidateQueries() } })
  const NAMES: Record<string, string> = { approve: 'Approve', partial: 'Pay in part', reject: 'Reject', query: 'Raise query' }
  return <div className="border-t border-line bg-raised p-3">{closed && <p className="mb-2 text-[13px] text-ink-2">Decided by {c.decisions[0]?.officer}. Only a supervisor can change it.</p>}
    <div className="grid grid-cols-4 gap-2">{Object.entries(NAMES).map(([k, t]) => <button key={k} className={`btn !px-1 ${k === a.decision && !closed ? 'btn-primary' : ''}`} onClick={() => open(k)}>{t}</button>)}</div>
    <Dialog open={!!act} onClose={() => setAct(null)} title={`${NAMES[act ?? 'query']}: ${c.id}`}><form className="space-y-4" onSubmit={e => { e.preventDefault(); m.mutate() }}>
      <dl className="grid grid-cols-3 gap-2 rounded-lg bg-raised p-3 text-[13px]"><div><dt className="text-ink-2">Recommended</dt><dd className="mt-0.5"><Status value={a.decision} /><span className="num block font-medium">{inr(a.payable_amount)}</span></dd></div><div><dt className="text-ink-2">Your decision</dt><dd className="mt-0.5"><Status value={act} /><span className="num block font-medium">{inr(pays ? n : 0)}</span></dd></div><div><dt className="text-ink-2">Difference</dt><dd className="num mt-0.5 font-medium">{act === 'query' ? 'On hold' : inr((pays ? n : 0) - a.payable_amount)}</dd></div></dl>
      {pays && <label className="block space-y-1"><span className="text-ink-2">Amount to pay (₹)</span><input className="input num w-full" type="number" min={1} max={a.summary.line_item_total} step="1" value={amount} onChange={e => setAmount(e.target.value)} required /></label>}
      <label className="block space-y-1"><span className="text-ink-2">{override ? 'Reason for overriding the recommendation' : needReason ? (act === 'query' ? 'What should be clarified?' : 'Reason') : 'Note (optional)'}</span><textarea className="input w-full" rows={3} value={reason} onChange={e => setReason(e.target.value)} required={needReason} minLength={needReason ? 10 : undefined} /></label>
      <p className="text-ink-2">Clauses: {a.clauses.length ? a.clauses.join(', ') : 'none'}. This is recorded in the audit trail and sent to the core system. It cannot be withdrawn there.</p>
      {m.error && <p className="text-bad" role="alert">{m.error.message}</p>}<div className="flex justify-end gap-2"><button type="button" className="btn" onClick={() => setAct(null)}>Cancel</button><button className="btn btn-primary" disabled={m.isPending}>{override ? 'Confirm override' : 'Confirm decision'}</button></div></form></Dialog></div>
}
